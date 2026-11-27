"""Reading a submission for the playbook's "look for" passages (depth contract D4, plan
design decision 19): one model task, `playbook.spot`, with its own prompt version.

The model is given the "look for" passages of a playbook version that apply to the
submission (its industry type and requested lines, `app.guide.playbook`), and the
submission's documents, page by page, and outside findings. For each thing it finds it
returns the passage, the source, the page and the exact words. Code checks every quote
against its page as `app.intake.checks` checks a value's: a quote that is not there is
kept, marked "source not found", and counts for nothing. Each is stored as a
`spotted_flag`, `recorded`, which counts from that moment, shown as not yet confirmed.
The model returns no points, no tier and no advice; anything else in its answer is not
read.

Flags are tied to the version they were read under. Reading again because a document or
finding arrived keeps the version of the last reading; only a person's request, or a
re-score against current versions, reads under the current version (`read`'s `version`).
"""

from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app import activity, decisions, llm
from app.enums import ActorType, Evidence, FlagColour, OutsideSource, SpottedFlagStatus, Stage
from app.extraction.interface import ExtractedValue
from app.guide import playbook, prompts
from app.intake import checks
from app.intake.extraction_runs import load_stored
from app.models import (
    ActivityEvent,
    ConfigVersion,
    Document,
    OutsideDataResult,
    OutsideFinding,
    SpottedFlag,
    Submission,
    User,
)

if TYPE_CHECKING:
    from app.workflow import moves

log = logging.getLogger(__name__)

ACTOR = "playbook reading"
READ, READ_FAILED, SPOTTED = "playbook.read", "playbook.read_failed", "flag.spotted"
RETIRED = "flag.retired"
READ_STAGES = (Stage.TRIAGED, Stage.IN_REVIEW)

# What the model is shown of a page, and of a submission, at most.
MAX_PAGE_CHARS = 8000
MAX_CHARS = 200_000
MAX_QUOTE = 1000
MAX_STATEMENT = 600
# A quote shorter than this, spaces aside, is on almost any page: it evidences nothing.
MIN_QUOTE = 12
MAX_PAGE = 10_000


class NotRead(ValueError):
    """Why a submission cannot be read for the playbook now."""


@dataclass
class Reading:
    version: ConfigVersion
    look_fors: int = 0
    found: int = 0
    kept: int = 0
    not_found: int = 0
    already: int = 0
    # Flags read under another version, no longer current after this reading.
    retired: int = 0
    ignored: list[str] = field(default_factory=list)
    # The documents were read and the reading recorded (not only flags retired).
    completed: bool = False

    @property
    def changed(self) -> bool:
        """Whether the score must be worked out again: what counts for it may have changed,
        or a completed reading changes when the file was read (depth contract T20), one
        that spotted nothing included."""
        return bool(self.completed or self.kept or self.not_found or self.retired)


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", text).lower()


def documents(db: Session, submission: Submission) -> list[Document]:
    """The submission's documents that have page text, oldest first."""
    return list(
        db.scalars(
            select(Document)
            .where(
                Document.organisation_id == submission.organisation_id,
                Document.submission_id == submission.id,
            )
            .order_by(Document.created_at, Document.id)
        )
    )


def findings(db: Session, submission: Submission) -> list[OutsideFinding]:
    """The submission's outside findings a person has not hidden. Of the hazard grades'
    findings (flood zone, elevation, seismic values; depth contract 16), only the last
    answer that returned is read: an earlier fetch's are for addresses or premises that
    may since have changed, and would be read twice."""
    from app.property.grades import latest  # the property lane's; imported late

    grades = latest(db, submission)
    hazards = (
        OutsideDataResult.source != OutsideSource.LOCATION_GRADES
        if grades is None
        else or_(
            OutsideDataResult.source != OutsideSource.LOCATION_GRADES,
            OutsideDataResult.id == grades.id,
        )
    )
    # The web's (depth contract 17, A15): only those of a run that is still current, and
    # only those whose words were found on the page read; a source not found counts for
    # nothing. Never an agent's own findings.
    from app.outside import web  # the agent lane's

    current_web = web.current_result_ids(db, submission.id)
    webs = or_(
        OutsideDataResult.source != OutsideSource.WEB,
        and_(
            OutsideDataResult.id.in_(current_web),
            OutsideFinding.details["evidence"].astext == Evidence.VERIFIED.value,
        ),
    )
    return list(
        db.scalars(
            select(OutsideFinding)
            .join(OutsideDataResult, OutsideDataResult.id == OutsideFinding.result_id)
            .where(
                OutsideFinding.organisation_id == submission.organisation_id,
                OutsideDataResult.submission_id == submission.id,
                OutsideFinding.hidden.is_(False),
                OutsideDataResult.source != OutsideSource.SANCTIONS,  # for clearance only
                hazards,
                webs,
            )
            .order_by(OutsideFinding.id)
        )
    )


def _sources(db: Session, submission: Submission) -> dict[str, list[str]]:
    return {
        "documents": sorted(str(d.id) for d in documents(db, submission) if d.pages),
        "findings": sorted(str(f.id) for f in findings(db, submission)),
    }


def last_reading(
    db: Session, submission: Submission, version_id: uuid.UUID | None = None
) -> ActivityEvent | None:
    """The last time the submission was read for the playbook, or for that version of it."""
    query = select(ActivityEvent).where(
        ActivityEvent.organisation_id == submission.organisation_id,
        ActivityEvent.submission_id == submission.id,
        ActivityEvent.action == READ,
    )
    if version_id is not None:
        query = query.where(ActivityEvent.details["version_id"].astext == str(version_id))
    found: ActivityEvent | None = db.scalar(
        query.order_by(ActivityEvent.occurred_at.desc()).limit(1)
    )
    return found


def version_to_read_again(db: Session, submission: Submission) -> ConfigVersion | None:
    """The version to read the submission under again because its documents or findings
    changed: the version of its last reading, or the current one if never read. None when
    nothing has changed since, or there is no playbook."""
    last = last_reading(db, submission)
    now = _sources(db, submission)
    failed = _last_failure(db, submission)
    # A reading that failed on these same sources is not tried again by itself: a person
    # asks, or a document or finding arrives.
    if (
        failed is not None
        and (failed.details or {}).get("sources") == now
        and (last is None or failed.occurred_at > last.occurred_at)
    ):
        return None
    if last is None:
        return playbook.current(db, submission.organisation_id)
    details = last.details or {}
    version_id = details.get("version_id")
    if not version_id:
        return None
    found: ConfigVersion | None = db.scalar(
        select(ConfigVersion).where(
            ConfigVersion.id == uuid.UUID(version_id),
            ConfigVersion.organisation_id == submission.organisation_id,
        )
    )
    if found is None:
        return None
    # The same sources, read for the same passages (its industry type and lines as they
    # were): nothing to read again.
    same_sources = {k: details.get(k) for k in ("documents", "findings")} == now
    if same_sources and details.get("look_fors") == _scope(db, submission, found):
        return None
    return found


def _scope(db: Session, submission: Submission, version: ConfigVersion) -> list[str]:
    """The "look for" passages a submission is read for under a version, as ids."""
    return sorted(str(x.note.id) for x in playbook.for_submission(db, submission, version))


def _last_failure(db: Session, submission: Submission) -> ActivityEvent | None:
    found: ActivityEvent | None = db.scalar(
        select(ActivityEvent)
        .where(
            ActivityEvent.organisation_id == submission.organisation_id,
            ActivityEvent.submission_id == submission.id,
            ActivityEvent.action == READ_FAILED,
        )
        .order_by(ActivityEvent.occurred_at.desc())
        .limit(1)
    )
    return found


def _verified(found: OutsideFinding, quote: str) -> Evidence:
    if found.kind == "web":
        # Only the words checked on its page; never the agent's sentence, its title or its
        # question (depth contract 17, A15).
        said = _words_of(found) if (found.details or {}).get("quote") else ""
    else:
        said = " ".join([found.summary, *(str(v) for v in (found.details or {}).values())])
    return Evidence.VERIFIED if _squash(quote) in _squash(said) else Evidence.NOT_FOUND


def _pieces(text: str) -> list[str]:
    """A page in pieces of at most `MAX_PAGE_CHARS`, cut between lines, so a line (a claim,
    a table row) is never split from its words. A single line longer than that is cut."""
    pieces: list[str] = []
    current = ""
    for line in text.splitlines(keepends=True) or [""]:
        while len(line) > MAX_PAGE_CHARS:
            if current:
                pieces.append(current)
                current = ""
            pieces.append(line[:MAX_PAGE_CHARS])
            line = line[MAX_PAGE_CHARS:]
        if current and len(current) + len(line) > MAX_PAGE_CHARS:
            pieces.append(current)
            current = ""
        current += line
    pieces.append(current)
    return pieces


def _say(text: str) -> str:
    return " ".join(str(text or "").split())


def _words_of(finding: OutsideFinding) -> str:
    """What a finding says, as read: for a web finding the words checked on its page, never
    the agent's own sentence (depth contract 17, A15)."""
    details = finding.details if isinstance(finding.details, dict) else {}
    if finding.kind == "web" and details.get("quote"):
        return str(details["quote"])
    return finding.summary


def read(
    db: Session,
    submission: Submission,
    version: ConfigVersion | None = None,
    *,
    user: User | None = None,
    client: llm.ModelClient | None = None,
) -> Reading | None:
    """Read a submission for the "look for" passages of `version` (the current playbook
    when none is given) and store what is found. Returns None when there is nothing to
    read for or nothing to read. Raises `llm.ModelUnavailable` with no model; on a model
    error, records the failure and returns None. Commits nothing."""
    version = version or playbook.current(db, submission.organisation_id)
    if version is None:
        return None
    wanted = playbook.for_submission(db, submission, version)
    held = [d for d in documents(db, submission) if d.pages]
    outside = findings(db, submission)
    if not wanted or not (held or outside):
        # Nothing to read, but what no longer applies stops counting.
        retired = _reconcile(db, submission, version, wanted, held, outside)
        return Reading(version, retired=retired) if retired else None

    look_refs = {f"L{n}": x for n, x in enumerate(wanted, start=1)}
    doc_refs = {f"D{n}": d for n, d in enumerate(held, start=1)}
    finding_refs = {f"F{n}": f for n, f in enumerate(outside, start=1)}
    # Every page is shown whole: a long one in pieces under its own page number, and a
    # large submission in several requests, so no text goes unread.
    batches: list[list[tuple[str, str, list[tuple[int, str]]]]] = [[]]
    size = 0
    for ref, document in doc_refs.items():
        title = f"{document.filename} ({str(document.type).replace('_', ' ')})"
        for page in document.pages:
            for piece in _pieces(page.text or ""):
                if size and size + len(piece) > MAX_CHARS:
                    batches.append([])
                    size = 0
                batch = batches[-1]
                if not batch or batch[-1][0] != ref:
                    batch.append((ref, title, []))
                batch[-1][2].append((page.page_number, piece))
                size += len(piece)
    replies: list[llm.Reply] = []
    try:
        for number, batch in enumerate(batches):
            text = prompts.spot_text(
                [(ref, x.note.text) for ref, x in look_refs.items()],
                batch,
                # The findings go with the first request only.
                [(ref, _say(_words_of(f))) for ref, f in finding_refs.items()]
                if number == 0
                else [],
            )
            replies.append(
                (client or llm.get_client()).structured(
                    task=prompts.SPOT_TASK,
                    prompt_version=prompts.SPOT_VERSION,
                    system=prompts.spot_system(),
                    parts=[llm.Part.of_text(text)],
                    schema=prompts.SPOT_SCHEMA,
                )
            )
    except llm.ModelError as exc:
        activity.record(
            db,
            organisation_id=submission.organisation_id,
            action=READ_FAILED,
            subject_type="submission",
            subject_id=submission.id,
            submission_id=submission.id,
            summary=f"The documents could not be read for the playbook: {exc}",
            actor_type=ActorType.SYSTEM,
            actor_label=ACTOR,
            details={
                "reason": str(exc),
                "version_id": str(version.id),
                "sources": _sources(db, submission),
            },
        )
        return None
    usage: dict[str, int] = {}
    for one in replies:
        for key, value in one.usage.items():
            usage[key] = usage.get(key, 0) + value
    reply = llm.Reply(
        data={"found": [x for one in replies for x in (one.data.get("found") or [])]},
        model=replies[-1].model,
        usage={**usage, "requests": len(replies)},
    )
    return store(db, submission, version, reply, look_refs, doc_refs, finding_refs, user=user)


def store(
    db: Session,
    submission: Submission,
    version: ConfigVersion,
    reply: llm.Reply,
    look_refs: dict[str, playbook.LookFor],
    doc_refs: dict[str, Document],
    finding_refs: dict[str, OutsideFinding],
    user: User | None = None,
) -> Reading:
    """Check the model's answer and store each thing found as a `spotted_flag`."""
    reading = Reading(version, look_fors=len(look_refs), completed=True)
    # One reading at a time per submission: a second waits here, then sees the first's flags.
    db.execute(select(Submission.id).where(Submission.id == submission.id).with_for_update())
    existing = db.scalars(
        select(SpottedFlag).where(
            SpottedFlag.organisation_id == submission.organisation_id,
            SpottedFlag.submission_id == submission.id,
        )
    ).all()
    reading.retired = _reconcile(
        db,
        submission,
        version,
        list(look_refs.values()),
        list(doc_refs.values()),
        list(finding_refs.values()),
    )
    seen = {
        (f.passage_id, f.document_id, f.outside_finding_id, f.page, _squash(f.quote))
        for f in existing
        if f.version_id == version.id and f.is_current
    }
    evidence_of: dict[uuid.UUID, checks._Evidence] = {}
    for item in reply.data.get("found") or []:
        if not isinstance(item, dict):
            continue
        reading.found += 1
        look_for = look_refs.get(_say(item.get("look_for", "")))
        source = _say(item.get("source", ""))
        quote = _say(item.get("quote", ""))[:MAX_QUOTE]
        statement = _say(item.get("statement", ""))[:MAX_STATEMENT]
        raw_page = item.get("page")
        page = (
            raw_page
            if isinstance(raw_page, int)
            and not isinstance(raw_page, bool)
            and 0 < raw_page <= MAX_PAGE
            else None
        )
        if look_for is None or look_for.note.passage_id is None:
            reading.ignored.append(f"it names {item.get('look_for')!r}, which was not asked")
            continue
        if not statement:
            reading.ignored.append("it says nothing of what was found")
            continue
        document = doc_refs.get(source)
        finding = finding_refs.get(source)
        if document is None and finding is None:
            reading.ignored.append(f"it cites {source!r}, which is not a source")
            continue
        if document is not None:
            if document.id not in evidence_of:
                evidence_of[document.id] = checks._Evidence(load_stored(document))
            evidence = (
                evidence_of[document.id].verify(
                    ExtractedValue(field="playbook", value=None, page=page, quote=quote)
                )
                if len(_squash(quote)) >= MIN_QUOTE
                else Evidence.UNEVIDENCED
            )
        else:
            assert finding is not None
            page = None
            evidence = (
                _verified(finding, quote)
                if len(_squash(quote)) >= MIN_QUOTE
                else Evidence.UNEVIDENCED
            )
        key = (
            look_for.note.passage_id,
            document.id if document else None,
            finding.id if finding else None,
            page,
            _squash(quote),
        )
        if key in seen:
            reading.already += 1
            continue
        seen.add(key)
        flag = SpottedFlag(
            id=uuid.uuid4(),
            organisation_id=submission.organisation_id,
            submission_id=submission.id,
            version_id=version.id,
            passage_id=look_for.note.passage_id,
            document_id=document.id if document else None,
            outside_finding_id=finding.id if finding else None,
            page=page,
            quote=quote,
            evidence=evidence,
            statement=statement,
            # The passage's colour, the configuration owner's; never the model's (T13).
            colour=look_for.note.colour or FlagColour.RED,
            model=reply.model[:100],
            prompt_version=prompts.SPOT_VERSION,
            is_current=True,
        )
        db.add(flag)
        db.flush()
        if evidence == Evidence.VERIFIED:
            reading.kept += 1
        else:
            reading.not_found += 1
        where = f"page {page} of {document.filename}" if document else "an outside finding"
        activity.record(
            db,
            organisation_id=submission.organisation_id,
            action=SPOTTED,
            subject_type="spotted_flag",
            subject_id=flag.id,
            submission_id=submission.id,
            summary=(
                f"Spotted for the playbook on {where}: {statement}"
                + ("" if evidence == Evidence.VERIFIED else " (source not found)")
            ),
            actor_type=ActorType.MODEL,
            actor_label=reply.model[:100],
            details={
                "version_id": str(version.id),
                "passage_id": str(flag.passage_id),
                "evidence": str(evidence),
            },
        )
    sources = {
        "documents": sorted(str(d.id) for d in doc_refs.values()),
        "findings": sorted(str(f.id) for f in finding_refs.values()),
    }
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action=READ,
        subject_type="submission",
        subject_id=submission.id,
        submission_id=submission.id,
        summary=(
            f"Read for {reading.look_fors} things the playbook looks for: "
            f"{reading.kept} found on their page"
            + (f", {reading.not_found} whose words were not found" if reading.not_found else "")
        ),
        user=user,
        actor_type=None if user else ActorType.MODEL,
        actor_label=None if user else reply.model[:100],
        details={
            "version_id": str(version.id),
            **sources,
            "look_fors": sorted(str(x.note.id) for x in look_refs.values()),
            "model": reply.model,
            "prompt_version": prompts.SPOT_VERSION,
            "found": reading.found,
            "kept": reading.kept,
            "not_found": reading.not_found,
            "already": reading.already,
            "ignored": reading.ignored,
            "usage": reply.usage,
        },
    )
    db.flush()
    return reading


def _reconcile(
    db: Session,
    submission: Submission,
    version: ConfigVersion,
    wanted: list[playbook.LookFor],
    held: list[Document],
    outside: list[OutsideFinding],
) -> int:
    """After a reading, a flag stops being current when it was read under another version
    (it stays with that version), when its passage no longer applies to the submission
    (its industry type or lines changed), or when its source is gone (a finding hidden).
    Its decision is kept with it. Returns how many stopped."""
    passages = {x.note.passage_id for x in wanted}
    documents_held = {d.id for d in held}
    findings_shown = {f.id for f in outside}
    retired = 0
    for flag in db.scalars(
        select(SpottedFlag).where(
            SpottedFlag.organisation_id == submission.organisation_id,
            SpottedFlag.submission_id == submission.id,
            SpottedFlag.is_current.is_(True),
        )
    ):
        if (
            flag.version_id != version.id
            or flag.passage_id not in passages
            or (flag.document_id is not None and flag.document_id not in documents_held)
            or (
                flag.outside_finding_id is not None
                and flag.outside_finding_id not in findings_shown
            )
        ):
            retired += 1
            why = (
                "it was read under another playbook version"
                if flag.version_id != version.id
                else "its passage no longer applies to the submission"
                if flag.passage_id not in passages
                else SOURCE_GONE
            )
            _retire(db, submission, flag, why, version.id)
    db.flush()
    return retired


SOURCE_GONE = "its source is no longer shown"


def _retire(
    db: Session, submission: Submission, flag: SpottedFlag, why: str, version_id: uuid.UUID
) -> None:
    """A flag stops counting, said in the activity log; its decision is kept with it."""
    flag.is_current = False
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action=RETIRED,
        subject_type="spotted_flag",
        subject_id=flag.id,
        submission_id=submission.id,
        summary=f"A flag from the playbook no longer counts, as {why}: {flag.statement}",
        actor_type=ActorType.SYSTEM,
        actor_label=ACTOR,
        details={"version_id": str(version_id), "reason": why},
    )


def drop_unshown(db: Session, submission: Submission, user: User | None = None) -> int:
    """With no reading and no model: a current flag that
    rests on an outside finding the reading no longer reads (hidden by a person, a web
    finding of a run no longer current, words that did not check) stops counting, and the
    submission is scored again. Code alone; nothing is read again. Returns how many."""
    db.flush()
    shown = {f.id for f in findings(db, submission)}
    retired = 0
    for flag in db.scalars(
        select(SpottedFlag).where(
            SpottedFlag.organisation_id == submission.organisation_id,
            SpottedFlag.submission_id == submission.id,
            SpottedFlag.is_current.is_(True),
            SpottedFlag.outside_finding_id.is_not(None),
        )
    ):
        if flag.outside_finding_id not in shown:
            _retire(db, submission, flag, SOURCE_GONE, flag.version_id)
            retired += 1
    if retired:
        db.flush()
        rescore(db, submission, user)
    return retired


def rescore(db: Session, submission: Submission, user: User | None = None) -> None:
    """Score the submission again, so the flags count: one
    call, under the versions it was scored under."""
    from app.triage import run

    run.rerun_kept(db, submission, user)


# -- a person decides ----------------------------------------------------------------------


DECIDED = "flag.decided"


class NotDecidable(ValueError):
    """Why a spotted flag cannot be decided."""


def decide(
    db: Session, user: User, flag: SpottedFlag, confirm: bool, reason: str | None = None
) -> SpottedFlag:
    """Confirm a flag a model spotted, or dismiss it with a reason; then score again. A
    dismissed flag moves nothing. Raises `NotDecidable`."""
    said = _say(reason or "")
    if not confirm and not said:
        raise NotDecidable("Say why the flag is dismissed")
    if not flag.is_current:
        raise NotDecidable("This flag was read under an earlier playbook version")
    submission = db.get_one(Submission, flag.submission_id)
    flag.status = SpottedFlagStatus.CONFIRMED if confirm else SpottedFlagStatus.DISMISSED
    flag.decided_by_user_id = user.id
    flag.decided_at = datetime.now(UTC)
    flag.reason = said or None
    db.flush()
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action=DECIDED,
        subject_type="spotted_flag",
        subject_id=flag.id,
        submission_id=submission.id,
        summary=(
            f"Confirmed a flag the playbook reading spotted: {flag.statement}"
            if confirm
            else f"Dismissed a flag the playbook reading spotted: {flag.statement}. {said}"
        ),
        user=user,
        details={"status": str(flag.status), "reason": flag.reason},
    )
    rescore(db, submission, user)
    return flag


# -- when it is read ---------------------------------------------------------------------------


def on_stage(db: Session, submission: Submission, move: moves.Move) -> None:
    """Listener (`STAGE_LISTENERS`): read on entering review, under the current playbook.
    With no model configured, nothing is read; the tick tries again."""
    if move.moved_to != Stage.IN_REVIEW or last_reading(db, submission) is not None:
        return
    _read_and_score(db, submission, playbook.current(db, submission.organisation_id))


def on_facts(db: Session, submission: Submission, changes: list[decisions.FactChange]) -> None:
    """Listener (`FACT_LISTENERS`): a document was read on a submission in review (its
    values arrived); read it again if its documents or findings changed since."""
    if submission.stage != Stage.IN_REVIEW:
        return
    version = version_to_read_again(db, submission)
    if version is not None:
        _read_and_score(db, submission, version)


def _read_and_score(db: Session, submission: Submission, version: ConfigVersion | None) -> None:
    if version is None:
        return
    try:
        reading = read(db, submission, version)
    except llm.ModelUnavailable:
        return
    if reading is not None and reading.changed:
        rescore(db, submission)


def read_changed(db: Session, organisation: Any, as_of: Any) -> dict[str, Any]:
    """Tick job: read again the submissions in review whose documents or findings changed
    since their last reading (or that were never read), each under the version of its
    last reading. Safe to run again: one with nothing new is left alone."""
    counts = {"read": 0, "flags": 0, "unavailable": 0}
    for submission in db.scalars(
        select(Submission)
        .where(Submission.organisation_id == organisation.id, Submission.stage == Stage.IN_REVIEW)
        .order_by(Submission.reference)
    ):
        version = version_to_read_again(db, submission)
        if version is None:
            continue
        # Each submission on its own: one that fails leaves the others' readings kept.
        try:
            with db.begin_nested():
                reading = read(db, submission, version)
                if reading is not None and reading.changed:
                    rescore(db, submission)
        except llm.ModelUnavailable:
            counts["unavailable"] += 1
            continue
        except Exception:
            log.exception("reading for the playbook failed for %s", submission.id)
            counts["failed"] = counts.get("failed", 0) + 1
            continue
        if reading is None:
            continue
        counts["read"] += 1
        counts["flags"] += reading.kept + reading.not_found
    return counts
