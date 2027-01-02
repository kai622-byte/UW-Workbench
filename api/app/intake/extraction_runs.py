"""Run the configured extraction provider on one document, check the result, write facts.

This is the only place a provider is called. It is looked up by slot in the
registry, so the pipeline works the same whichever function fills the slot.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app import activity, decisions, storage, vin
from app.enums import ActorType, DocumentType, EmailLinkRole, Line, RunStatus, Stage
from app.extraction import confidence, fields, registry
from app.extraction.interface import (
    ExtractionResult,
    PageText,
    ProviderUnavailable,
    StoredDocument,
)
from app.intake import apply, checks, notes, reading
from app.intake.checks import CROSS_DOCUMENT_PREFIX, DocumentValues, Finding
from app.models import Document, EmailSubmission, ExtractionRun, Fact, Submission
from app.workflow import moves

log = logging.getLogger(__name__)


def load_stored(document: Document) -> StoredDocument:
    """The document as a provider receives it: the unchanged file and its page text."""
    return StoredDocument(
        id=document.id,
        filename=document.filename,
        content_type=document.content_type,
        sha256=document.sha256,
        data=storage.verified(storage.get_store(), document.storage_key, document.sha256),
        pages=[PageText(number=p.page_number, text=p.text) for p in document.pages],
    )


def latest_run(document: Document, status: RunStatus | None = None) -> ExtractionRun | None:
    runs = [r for r in document.runs if status is None or r.status == status]
    return runs[-1] if runs else None


def is_extractable(document: Document) -> bool:
    return document.type in registry.SLOT_FOR_TYPE


def run_extraction(
    db: Session, document: Document, email_body: str | None = None
) -> ExtractionRun | None:
    """Extract one classified document. Returns the run, or None if its type is not read."""
    slot = registry.SLOT_FOR_TYPE.get(document.type)
    if slot is None:
        return None
    name, provider = registry.provider_for(slot)
    started = datetime.now(UTC)
    run = ExtractionRun(
        organisation_id=document.organisation_id,
        document_id=document.id,
        submission_id=document.submission_id,
        slot=slot,
        provider=name,
        status=RunStatus.FAILED,
        started_at=started,
        finished_at=started,
        findings=[],
    )
    stored = load_stored(document)
    result: ExtractionResult | None = None
    try:
        result = provider(stored, document.type)
    except ProviderUnavailable as exc:
        run.status = RunStatus.UNAVAILABLE
        run.error = str(exc)
    except Exception as exc:  # a provider is outside code: whatever it raises is a failed run
        log.exception("extraction provider %s failed on %s", name, document.filename)
        run.error = f"{type(exc).__name__}: {exc}"
    db.add(run)
    document.runs.append(run)
    db.flush()
    # From here on the file waits for this reading. Who held it until now has not seen it.
    run.finished_at = datetime.now(UTC)

    findings: list[Finding] = []
    written = None
    if result is not None:
        # Kept as received, before any check touches it; only characters the database
        # cannot hold (NUL, a lone surrogate) are replaced, so the run is not lost.
        run.raw_output = fields.json_safe(result.model_dump(mode="json"))
        run.provider_version = result.version
        run.status = RunStatus.SUCCEEDED
        values, findings = checks.check_result(stored, document.type, result)
        if values:
            findings.extend(reading.judge(stored, document.type, values, email_body))
        run.value_count = len(values)
        # After the checks and the judging pass, which lower doubtful values.
        if sure := confidence.summarise(v.confidence for v in values):
            run.confidence = sure.average
            run.low_confidence_count = sure.low
        if document.submission_id is not None:
            submission = db.get_one(Submission, document.submission_id)
            written = apply.apply(db, submission, apply.Source.reading(document, run), values)
            findings.extend(written.findings)
        run.findings = [f.as_dict() for f in findings]

    problems = sum(1 for f in findings if f.severity == "error")
    summary = {
        RunStatus.SUCCEEDED: f"Read {run.value_count} value(s) from {document.filename}"
        + (f"; {problems} check(s) failed" if problems else ""),
        RunStatus.UNAVAILABLE: f"Could not read {document.filename}: {run.error}",
        RunStatus.FAILED: f"Reading {document.filename} failed: {run.error}",
    }[run.status]
    activity.record(
        db,
        organisation_id=document.organisation_id,
        action="document.extracted" if result is not None else "document.extraction_failed",
        subject_type="document",
        subject_id=document.id,
        submission_id=document.submission_id,
        summary=summary,
        actor_type=ActorType.SYSTEM,
        actor_label=f"extraction:{name}",
        details={
            "provider": name,
            "provider_version": run.provider_version,
            "slot": slot.value,
            "run_id": str(run.id),
            "status": run.status.value,
            "values": run.value_count,
            "facts_created": written.created if written else 0,
            "facts_updated": written.updated if written else 0,
            "findings": [f.code for f in findings],
        },
    )
    db.flush()
    return run


def typed_values(run: ExtractionRun, kind: DocumentType) -> dict[str, Any]:
    values: dict[str, Any] = {}
    for item in (run.raw_output or {}).get("values", []):
        path = fields.parse_path(str(item.get("field", "")), kind)
        if path is None or path.text in values:
            continue
        try:
            values[path.text], _ = fields.read(path.spec, item.get("value"))
        except ValueError:
            continue
    return values


def read_from(db: Session, submission: Submission) -> Iterator[tuple[Document, ExtractionRun]]:
    for document in db.scalars(
        select(Document)
        .where(
            Document.organisation_id == submission.organisation_id,
            Document.submission_id == submission.id,
        )
        .options(selectinload(Document.runs))
        .order_by(Document.created_at, Document.filename)
    ):
        if run := latest_run(document, RunStatus.SUCCEEDED):
            yield document, run


def described_by(document: Document, run: ExtractionRun) -> dict[str, tuple[Any, ...]]:
    """The record each path describes. Premises and buildings can supply each other's address."""
    values = typed_values(run, document.type)
    keys = {}
    for name in values:
        path = fields.parse_path(name, document.type)
        assert path is not None
        group, index = path.group, path.index
        row = {k: values.get(f"{group.prefix}[{index}].{k}") for k in group.key}
        key: tuple[Any, ...] = (name,)
        if group is fields.BUILDINGS:
            key = ("premises", row["location_number"] or 1)
        elif group is fields.LOCATIONS:
            key = ("premises", row["number"] or (index or 0) + 1)
        elif group is fields.VEHICLE_LIST:
            key = ("vin", vin.normalise(row["vin"] or ""))
        elif group is fields.NAMED_INSUREDS:
            relation = values.get(f"named_insureds[{index}].relation")
            key = (
                ("insured.legal_name",)
                if relation in (None, "first_named")
                else ("name", fields.match_key(row["name"] or ""))
            )
        elif group.repeated:
            if group is fields.EXPOSURES and not row["line"]:
                row["line"] = Line.GENERAL_LIABILITY.value
            key = (group.prefix, *row.values())
        keys[name] = key
    return keys


def apply_again(db: Session, submission: Submission, removed: set[uuid.UUID]) -> set[uuid.UUID]:
    """Replay just the affected records. Only the original judge can tell us its doubts."""
    readings = [(d, r, described_by(d, r)) for d, r in read_from(db, submission)]
    touched: set[tuple[Any, ...]] = set()
    placed: set[tuple[Any, ...]] = set()
    names = {d.filename for d in submission.documents if d.id in removed}
    for document, _, paths in readings:
        if document.filename in names:  # the remarks of another one with that name went too
            touched.update(paths.values())
        if document.id in removed:
            placed.update(key for path, key in paths.items() if path.endswith(".vehicle_type"))
    if placed:
        for vehicle in submission.vehicles:
            if ("vin", vehicle.vin) in placed:
                vehicle.vehicle_group_id = None
    described: set[uuid.UUID] = set()
    for document, run, paths in readings:
        if document.id in removed or touched.isdisjoint(paths.values()):
            continue
        result = ExtractionResult.model_validate(run.raw_output)
        checked, _ = checks.check_result(load_stored(document), document.type, result)
        values = [
            v
            for v in checked
            if paths.get(v.path.text) in touched or v.path.group is fields.LOSS_RUN
        ]
        for finding in run.findings:
            if finding["code"] == "judge_disagrees":
                for v in values:
                    if v.path.text in finding["fields"]:
                        reading.doubt_again(v, finding["message"])
        apply.apply(db, submission, apply.Source.reading(document, run), values, again=described)
    return described


def opening_email(
    db: Session, submission: Submission
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """What the originating email's reading said about this submission."""
    link = db.scalar(
        select(EmailSubmission).where(
            EmailSubmission.organisation_id == submission.organisation_id,
            EmailSubmission.submission_id == submission.id,
            EmailSubmission.role == EmailLinkRole.ORIGIN,
        )
    )
    decision = (link.inbound_email.reading or {}) if link else {}
    for entry in decision.get("submissions", []):
        if entry.get("submission_id") == str(submission.id):
            return decision, dict(entry)
    return decision, None


def refresh_submission(db: Session, submission: Submission) -> None:
    """Re-run the checks across the submission's documents, and move it to "extracted"
    once every document that can be read has been."""
    db.refresh(submission, ["documents"])
    read = list(read_from(db, submission))
    documents = [
        DocumentValues(
            document.id, document.filename, document.type, typed_values(run, document.type)
        )
        for document, run in read
    ]
    _, entry = opening_email(db, submission)
    findings = checks.cross_document(documents, entry)
    # The checks' findings are rewritten each time; items others raised are kept.
    others = [a for a in submission.attention if a.get("code") in decisions.KEPT_ATTENTION]
    facts = db.scalars(select(Fact).where(Fact.submission_id == submission.id)).all()
    papers = notes.papers(db, submission)
    came = {"": submission.received_at} | {str(d.id): run.finished_at for d, run in read}
    across = [notes.across(submission, f, facts, came) for f in findings]
    submission.attention = others + papers + across
    decisions.settle_premium_attention(submission)
    if any("submission.lines" in d.values for d in documents):
        decisions.settle_assumed_lines(submission)

    # What a paper's line says otherwise stands at the value already, but not a sentence that
    # the file's own pages say beside that line.
    named: dict[bool, set[notes.Key]] = {True: set(), False: set()}
    for note in notes.of(db, submission):
        named[note["code"] == notes.DIFFERS].update(map(notes.key_of, note.get("values", [])))
    for fact in facts:
        kept = [flag for flag in fact.flags if not flag.startswith(CROSS_DOCUMENT_PREFIX)]
        key = notes.key_of_fact(fact)
        added = [
            note["message"]
            for note in across
            if key not in named[True] - named[False]
            and any(notes.key_of(v) == key for v in note.get("values", []))
        ]
        if kept + added != fact.flags:
            fact.flags = kept + added

    readable = [d for d in submission.documents if is_extractable(d)]
    done = [
        d
        for d in readable
        if (run := latest_run(d)) and run.status == RunStatus.SUCCEEDED and run.value_count
    ]
    if submission.stage == Stage.RECEIVED and readable and len(done) == len(readable):
        moves.move_stage(db, submission, Stage.EXTRACTED, actor_label="intake")
    db.flush()
