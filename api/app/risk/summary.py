"""The summary a model writes (plan section 9, contract P29, design decision 13).

The model is given the submission's sources, each with an identifier: its values (the
facts), the rule results and score, the loss grid, the claims, the outside findings and
what is missing. It returns sentences, each citing the identifiers it rests on. Code
keeps a sentence only if every citation resolves and every figure in it equals a value
in a cited source; anything else is dropped and counted. The model decides nothing and
is never asked for a recommendation.

It is written when a submission enters review (`on_stage`) and when a person asks
(`write_summary`). When a value it cites changes (`on_facts`), it is marked as written
before the change; it is never rewritten by itself.

This module gathers the sources, asks the model, stores what is kept and marks it stale.
The sources' own shape and the checks (which sentence is kept, and where its numbers
stand) are in `app.risk.summary_check`, which reads no database and calls no model; they
are imported here under their names, so a caller finds them where they always were.
"""

from __future__ import annotations

import json
import uuid
from collections import defaultdict
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import activity, llm
from app.config import get_settings
from app.decisions import FactChange
from app.enums import ActorType, FactStatus, Line, OutsideSource, Stage
from app.extraction import fields
from app.guide.flags import counts as flag_counts
from app.models import Fact, OutsideFinding, Submission, SubmissionSummary, User
from app.risk import findings as risk_findings
from app.risk import outside
from app.risk.grid import loss_grid
from app.risk.prompts import PROMPT_VERSION, SCHEMA, SYSTEM, TASK

# The sources' shape and the checks, under the names callers and tests use here.
from app.risk.summary_check import LIMITS as LIMITS
from app.risk.summary_check import SECTIONS as SECTIONS
from app.risk.summary_check import Checked as Checked
from app.risk.summary_check import Figure as Figure
from app.risk.summary_check import Source as Source
from app.risk.summary_check import Sources as Sources
from app.risk.summary_check import _line as _line
from app.risk.summary_check import check as check
from app.risk.summary_check import clean_text as clean_text
from app.risk.summary_check import figures as figures
from app.risk.summary_check import in_millions_text as in_millions_text
from app.risk.summary_check import numbers as numbers
from app.risk.summary_check import why_dropped as why_dropped
from app.risk.summary_check import with_numbers as with_numbers
from app.rules.values import LINE_LABELS
from app.triage import tiers
from app.triage.score import current_score
from app.workflow.moves import Move

ACTOR = "summary"
# The limits (`LIMITS`) came with summary-4. A summary kept under an earlier prompt stays until a
# person writes it again (K12) and was kept under no limit: the screen must not say it was.
BEFORE_LIMITS = frozenset({"summary-1", "summary-2", "summary-3"})


def kept_within_limits(prompt_version: str) -> bool:
    """Whether a summary written under this prompt was kept within `LIMITS`."""
    return prompt_version not in BEFORE_LIMITS


# -- how values are written in the sources -----------------------------------------------


def money(value: Decimal | str | int | float | None) -> str:
    if value is None:
        return "unknown"
    amount = Decimal(str(value))
    sign, amount = ("-", -amount) if amount < 0 else ("", amount)
    if amount == amount.to_integral_value():
        return f"{sign}${amount:,.0f}"
    return f"{sign}${amount:,.2f}"


def day(value: date | str | None) -> str:
    if value is None:
        return "unknown"
    found = value if isinstance(value, date) else date.fromisoformat(str(value)[:10])
    return f"{found.day} {found:%B %Y}"


_GROUPS: dict[str, fields.Group] = {
    "insured": fields.INSURED,
    "submission": fields.SUBMISSION,
    "location": fields.LOCATIONS,
    "building": fields.BUILDINGS,
    "exposure": fields.EXPOSURES,
    "vehicle_group": fields.VEHICLES,
}


def _spec(subject_type: str, name: str) -> fields.FieldSpec | None:
    if name.startswith("requested_coverage."):
        _, line, key = name.split(".", 2)
        group = fields.GROUPS.get(f"coverage.{line}")
        return group.field(key) if group else None
    group = _GROUPS.get(subject_type)
    return group.field(name) if group else None


def _value_words(spec: fields.FieldSpec | None, value: Any) -> str:
    if value is None or value == "" or value == []:
        return "unknown"
    kind = spec.type if spec else "text"
    if isinstance(value, list):
        return ", ".join(str(v).replace("_", " ") for v in value)
    if isinstance(value, bool):
        return "yes" if value else "no"
    if kind == "money":
        try:
            return money(value)
        except InvalidOperation:
            return str(value)
    if kind == "date":
        try:
            return day(str(value))
        except ValueError:
            return str(value)
    if kind == "choice":
        return str(value).replace("_", " ")
    return str(value)


# -- gathering the sources -------------------------------------------------------------------


def _subject_labels(submission: Submission) -> dict[uuid.UUID, str]:
    labels: dict[uuid.UUID, str] = {}
    for location in submission.locations:
        labels[location.id] = f"Location {location.number}"
        for building in location.buildings:
            labels[building.id] = f"Location {location.number}, building {building.number}"
    for i, exposure in enumerate(submission.exposures, start=1):
        # Worded as before the depth contract for general liability, so recorded summaries
        # of those submissions still match.
        kind = (
            "Liability"
            if exposure.line == Line.GENERAL_LIABILITY
            else LINE_LABELS.get(str(exposure.line), str(exposure.line))
        )
        labels[exposure.id] = f"{kind} class {exposure.class_code or i}"
    for i, group in enumerate(submission.vehicle_groups, start=1):
        labels[group.id] = f"Vehicle group {i}"
    # By its number, so each vehicle's values are cited as its own and sort the same way
    # on every run (depth contract 14).
    for vehicle in submission.vehicles:
        labels[vehicle.id] = f"Vehicle {vehicle.vin}"
    for named in submission.named_insureds:
        labels[named.id] = f"Named insured {named.name}"
    return labels


def _removed_rows(submission: Submission) -> set[uuid.UUID]:
    """The ids of the rows a person removed (DP12), whose values leave every source."""
    rows: list[Any] = [
        *submission.exposures,
        *submission.exposure_periods,
        *submission.underlying_policies,
        *submission.named_insureds,
        *submission.vehicles,
        *submission.vehicle_groups,
        *submission.locations,
        *(b for loc in submission.locations for b in loc.buildings),
    ]
    removed = {r.id for r in rows if r.removed_at is not None}
    # A removed premises takes its buildings with it.
    removed |= {
        b.id for loc in submission.locations if loc.removed_at is not None for b in loc.buildings
    }
    return removed


def _depth_sources(db: Session, submission: Submission, found: Sources) -> None:
    """Each line's total of each measure (never added across measures), and the
    flags a model spotted for the playbook that a person has not dismissed."""
    from app.models import SpottedFlag
    from app.risk import exposure

    view = exposure.view(db, submission)
    for line in view.lines:
        for total in line.totals:
            words = total.measure.replace("_", " ")
            if total.class_code:
                words = f"{total.unit_label or words} in class {total.class_code}"
            amount = total.total
            unit = "money" if total.kind == "money" else total.kind
            if amount.value is not None:
                text = _amount_words(amount.value, unit)
            elif amount.known is not None:
                text = (
                    f"at least {_amount_words(amount.known, unit)}; "
                    f"{amount.unknown} amount(s) unknown"
                )
            else:
                text = "unknown"
            found.add(
                "E",
                "exposure",
                f"{_line(line.line)}: {words}, the term asked for",
                text,
                line=line.line,
                measure=total.measure,
                class_code=total.class_code,
                unit_label=total.unit_label,
            )
    flags = [
        flag
        for flag in db.scalars(
            select(SpottedFlag)
            .where(
                SpottedFlag.organisation_id == submission.organisation_id,
                SpottedFlag.submission_id == submission.id,
                SpottedFlag.is_current.is_(True),
            )
            .order_by(SpottedFlag.created_at)
        )
        if flag_counts(flag)
    ]
    for flag in flags:
        state = "confirmed by a person" if flag.status == "confirmed" else "not yet confirmed"
        colour = "Green" if flag.colour == "green" else "Red"
        found.add(
            "P",
            "flag",
            f"{colour} playbook flag a model spotted ({state})",
            flag.statement,
            spotted_flag_id=str(flag.id),
        )


def _amount_words(value: Decimal, unit: str) -> str:
    if unit == "money":
        return money(value)
    if unit == "area":
        return f"{int(value):,} sq ft"
    if unit == "distance":
        return f"{int(value):,} miles"
    return f"{int(value):,}"


def gather(db: Session, submission: Submission) -> Sources:
    """Everything the summary may rest on, each with an identifier. No identifier holds
    a time of day or a database id, so the same submission gives the same sources."""
    found = Sources()
    org = submission.organisation_id
    found.add(
        "F",
        "fact",
        "Lines requested",
        ", ".join(_line(x) for x in submission.lines) or "none",
        subject_type="submission",
        subject_id=str(submission.id),
        field="lines",
    )
    labels = _subject_labels(submission)
    facts = db.scalars(
        select(Fact)
        .where(
            Fact.organisation_id == org,
            Fact.submission_id == submission.id,
            Fact.subject_type.not_in(("loss", "loss_period")),
            Fact.field != "lines",
            # A vehicle's make and model are shown, never summarised (depth contract 14, V3).
            ~((Fact.subject_type == "vehicle") & Fact.field.in_(("make", "model"))),
            # A line's expiring premium weighs its tier and is never cited (20.5, T7).
            ~Fact.field.endswith(".expiring_premium"),
        )
        .order_by(Fact.subject_type, Fact.field)
    ).all()
    # One fact per value: a person's word over a proposal, then the latest.
    latest: dict[tuple[str, uuid.UUID, str], Fact] = {}
    for fact in sorted(
        facts, key=lambda f: (f.status != FactStatus.PROPOSED, f.updated_at or f.created_at)
    ):
        latest[(fact.subject_type, fact.subject_id, fact.field)] = fact
    # A removed row (DP12) leaves the sources, so a summary that cited it reads as changed.
    removed = _removed_rows(submission)
    facts = [f for f in latest.values() if f.subject_id not in removed]
    order = {"insured": 0, "submission": 1}
    # Records with no label (an exposure's periods, the underlying policies) tie on the key
    # above, so they are told apart by what they hold: a period's start, then every value
    # in field order. Never by an id or a time, so the prompt, and the recording it is
    # replayed from, do not depend on where the database keeps the rows.
    held: dict[uuid.UUID, list[tuple[str, str, bool]]] = defaultdict(list)
    for fact in facts:
        held[fact.subject_id].append(
            (
                fact.field,
                json.dumps(fact.value, sort_keys=True, default=str),
                fact.status != FactStatus.PROPOSED,
            )
        )
    record = {
        subject: (
            next((v for f, v, _ in values if f == "period_start"), ""),
            tuple(sorted(values)),
        )
        for subject, values in held.items()
    }
    for fact in sorted(
        facts,
        key=lambda f: (
            order.get(f.subject_type, 2),
            labels.get(f.subject_id, ""),
            f.field,
            record[f.subject_id],
        ),
    ):
        spec = _spec(fact.subject_type, fact.field)
        name = risk_findings.field_label(fact.subject_type, fact.field)
        if fact.subject_id in labels:
            name = f"{labels[fact.subject_id]}: {name.lower()}"
        status = "confirmed" if fact.status != FactStatus.PROPOSED else "proposed"
        found.add(
            "F",
            "fact",
            name,
            f"{_value_words(spec, fact.value)} ({status})",
            subject_type=fact.subject_type,
            subject_id=str(fact.subject_id),
            field=fact.field,
            fact_id=str(fact.id),
        )

    score = current_score(db, submission)
    if score is not None:
        factors = score.factors or {}
        state = str(score.state).replace("_", " ")
        value = f"score {round(score.value)}" if score.value is not None else state
        found.add(
            "S",
            "score",
            "Triage",
            f"{value}, tier {tiers.word(score.tier)}",
            score_id=str(score.id),
        )
        industry = factors.get("industry") or {}
        if industry.get("name"):
            found.add(
                "S",
                "score",
                "Industry type",
                f"{industry['name']} (segment {industry.get('segment') or 'unknown'})",
            )
        elif industry.get("words"):
            found.add("S", "score", "Industry type", f"unknown: {industry['words']}")
        if score.structure == 2:
            for row in factors.get("lines", []):
                found.add(
                    "S", "score", f"{row['label']}: appetite tier", row["word"], line=row["line"]
                )
            flags = factors.get("flags") or {}
            if flags.get("words"):
                found.add("S", "score", "Flag score", str(flags["words"]))
            likelihood_to_bind = factors.get("likelihood_to_bind") or {}
            if likelihood_to_bind.get("words"):
                found.add(
                    "S",
                    "score",
                    "Likelihood to bind",
                    f"{likelihood_to_bind['level_words']}: {likelihood_to_bind['words']}",
                )
        seen: set[tuple[str, str]] = set()
        entries = [(e, "") for e in factors.get("submission_rules", [])] + [
            (e, row["label"]) for row in factors.get("lines", []) for e in row.get("rules", [])
        ]
        for entry, on in entries:
            # One source per rule and line it fired on, so each line's finding has one.
            if (entry["rule_id"], on) in seen:
                continue
            seen.add((entry["rule_id"], on))
            where = f" on {on.lower()}" if on else ""
            found.add(
                "R",
                "rule",
                f"Appetite rule {entry['name']}{where}",
                f"{entry['word']}: {entry.get('message') or ''}".strip(": "),
                rule_id=entry["rule_id"],
            )
        for item in factors.get("unevaluated", []):
            found.add(
                "R",
                "rule",
                f"Appetite rule {item['name']}",
                f"could not be evaluated; missing {', '.join(item['missing_fields'])}",
                rule_id=item["rule_id"],
            )
        for note in factors.get("notes", []):
            found.add("R", "note", "Appetite guide note, needs a person", note["text"])

    grid = loss_grid(submission)
    if grid is not None:
        for line in grid.out.lines:
            for year in grid.years:
                cell = grid.out.cells[line.value][str(year.label)]
                found.add(
                    "L",
                    "grid",
                    f"{_line(line)}, policy year from {day(year.start)}",
                    _cell_words(cell.state, cell.count, cell.paid, cell.reserved, cell.incurred),
                    line=line.value,
                    year=year.label,
                )
            total = grid.totals[line.value]
            found.add(
                "L",
                "grid",
                f"{_line(line)}, the five policy years before {day(submission.effective_date)}",
                _cell_words(total.state, total.count, total.paid, total.reserved, total.incurred),
                line=line.value,
            )
    for claim in submission.losses:
        parts = [
            _line(claim.line).lower() if claim.line else "line unknown",
            f"date of loss {day(claim.date_of_loss)}",
            str(claim.status.value) if claim.status else "status unknown",
            f"paid {money(claim.paid)}",
            f"reserved {money(claim.reserved)}",
            f"incurred {money(claim.incurred)}",
        ]
        text = ", ".join(parts)
        if claim.description:
            text += f": {claim.description}"
        if claim.excluded:
            text += f" (excluded from the loss history by a person: {claim.excluded_reason})"
        found.add(
            "C",
            "claim",
            f"Claim {claim.claim_number or '(no number)'}",
            text,
            loss_id=str(claim.id),
        )

    result = outside.latest(db, submission, OutsideSource.WORKPLACE_SAFETY)
    if result is not None:
        shown: list[OutsideFinding] = [
            f for f in outside.results_findings(db, result) if not f.hidden
        ]
        synthetic = " (synthetic)" if result.synthetic else ""
        if not shown:
            found.add(
                "O",
                "finding",
                f"Workplace safety inspections{synthetic}",
                "no match for the insured"
                if result.status == "no_match"
                else "no inspection listed",
            )
        for finding in shown:
            match = "" if finding.matched_is_insured else ", a similar name"
            found.add(
                "O",
                "finding",
                f"Workplace safety inspection{synthetic} on {day(finding.occurred_on)}",
                f"{finding.summary}; matched to {finding.matched_name}{match}",
                finding_id=str(finding.id),
            )

    _depth_sources(db, submission, found)
    gaps = risk_findings.findings(db, submission, score, grid)
    for item in [*gaps.missing, *gaps.documents]:
        prefix = "Not received" if item.kind == "document" else "Missing"
        found.add("M", "missing", item.label, prefix.lower())
    return found


def _cell_words(state: str, count: int | None, paid: Decimal | None,
                reserved: Decimal | None, incurred: Decimal | None) -> str:  # fmt: skip
    if state == "no_loss_run":
        listed = f"; {count} claim{'s' if count != 1 else ''} listed" if count else ""
        return f"no loss run covers it{listed}"
    if count is None:
        return "number of claims and amounts unknown: a claim has no date of loss or no line"
    claims = f"{count} claim{'s' if count != 1 else ''}"
    if count == 0:
        return "0 claims"
    return f"{claims}, paid {money(paid)}, reserved {money(reserved)}, incurred {money(incurred)}"


def prompt(submission: Submission, sources: Sources) -> str:
    head = [
        f"Submission {submission.reference} for {submission.insured.legal_name}.",
        f"Lines requested: {', '.join(_line(x) for x in submission.lines) or 'none'}.",
        "",
        "Sources:",
    ]
    return "\n".join(head + [s.line() for s in sources.items.values()])


# -- writing it ------------------------------------------------------------------------------


class NothingKept(ValueError):
    """The model answered, but no opening sentence passed the checks."""


def current(db: Session, submission: Submission) -> SubmissionSummary | None:
    found: SubmissionSummary | None = db.scalar(
        select(SubmissionSummary).where(
            SubmissionSummary.organisation_id == submission.organisation_id,
            SubmissionSummary.submission_id == submission.id,
            SubmissionSummary.is_current.is_(True),
        )
    )
    return found


def write(
    db: Session,
    submission: Submission,
    user: User | None = None,
    client: llm.ModelClient | None = None,
    requested_by: str = "entering review",
) -> SubmissionSummary:
    """Ask the model for the summary, keep what passes the checks, and store it as the
    current summary. Raises `llm.ModelUnavailable` with no model, `llm.ModelError` when
    the answer is unusable, `NothingKept` when no sentence passed."""
    client = client or llm.get_client()
    sources = gather(db, submission)
    reply = client.structured(
        task=TASK,
        prompt_version=PROMPT_VERSION,
        system=SYSTEM,
        parts=[llm.Part.of_text(prompt(submission, sources))],
        schema=SCHEMA,
        max_tokens=16000,
    )
    checked = check(reply.data, submission, sources)
    if not checked.sections["opening"]:
        raise NothingKept(
            "No opening sentence of the summary passed the checks"
            f" ({checked.kept} other sentences kept, {checked.dropped} dropped)"
        )
    earlier = current(db, submission)
    if earlier is not None:
        earlier.is_current = False
        db.flush()
    summary = SubmissionSummary(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        sections=checked.sections,
        model=reply.model,
        prompt_version=PROMPT_VERSION,
        written_at=datetime.now(UTC),
        requested_by_user_id=user.id if user else None,
        is_current=True,
    )
    db.add(summary)
    db.flush()
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="summary.written",
        subject_type="submission_summary",
        subject_id=summary.id,
        submission_id=submission.id,
        summary=(
            f"Summary written by {reply.model}: {checked.kept} sentences kept,"
            f" {checked.dropped} dropped by the checks or past a part's limit"
        ),
        user=user,
        actor_type=None if user else ActorType.MODEL,
        actor_label=None if user else reply.model,
        details={
            "requested_by": "a person" if user else requested_by,
            "model": reply.model,
            "prompt_version": PROMPT_VERSION,
            "kept": checked.kept,
            "dropped": checked.dropped,
            "reasons": checked.sections["dropped_reasons"],
        },
    )
    return summary


# -- when it is written, and when it goes stale ----------------------------------------------


def on_stage(db: Session, submission: Submission, move: Move) -> None:
    """Listener (`STAGE_LISTENERS`): written when a submission enters review, unless a
    current summary is already there. With no model configured, nothing is written; when
    the model's answer is unusable, the log says so and a person can ask again."""
    if move.moved_to != Stage.IN_REVIEW or current(db, submission) is not None:
        return
    try:
        write(db, submission)
    except llm.ModelUnavailable:
        return
    except (llm.ModelError, NothingKept) as exc:
        activity.record(
            db,
            organisation_id=submission.organisation_id,
            action="summary.not_written",
            subject_type="submission",
            subject_id=submission.id,
            submission_id=submission.id,
            summary=f"The summary was not written: {exc}",
            actor_type=ActorType.SYSTEM,
            actor_label=ACTOR,
        )


def _source_key(source: dict[str, Any] | Source) -> tuple[Any, ...]:
    """What a source is about, the same however the identifiers are numbered."""
    kind, label, ref = (
        (source.kind, source.label, source.ref)
        if isinstance(source, Source)
        else (source["kind"], source["label"], source.get("ref") or {})
    )
    if kind == "fact":
        return (kind, ref.get("subject_type"), ref.get("subject_id"), ref.get("field"))
    if kind == "claim":
        return (kind, ref.get("loss_id"))
    if kind == "finding" and ref.get("finding_id"):
        return (kind, ref.get("finding_id"))
    if kind == "exposure":
        return (
            kind,
            ref.get("line"),
            ref.get("measure"),
            ref.get("class_code"),
            ref.get("unit_label"),
        )
    if kind == "flag":
        return (kind, ref.get("spotted_flag_id"))
    return (kind, label)


def changed_sources(db: Session, submission: Submission, summary: SubmissionSummary) -> list[str]:
    """The cited sources that no longer say what they said when the summary was written:
    a value, a rule result or score, the loss history, a finding hidden or fetched again,
    or something missing that has since arrived."""
    now = {_source_key(s): (s.label, s.text) for s in gather(db, submission).items.values()}
    cited = (summary.sections or {}).get("sources", {})
    return [
        source_id
        for source_id, source in cited.items()
        if now.get(_source_key(source)) != (source["label"], source["text"])
    ]


def mark_if_changed(db: Session, submission: Submission) -> bool:
    """Mark the current summary as written before a change, once. Never rewrites it."""
    summary = current(db, submission)
    if summary is None or summary.stale_since is not None:
        return False
    moved = changed_sources(db, submission, summary)
    if not moved:
        return False
    summary.stale_since = datetime.now(UTC)
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="summary.stale",
        subject_type="submission_summary",
        subject_id=summary.id,
        submission_id=submission.id,
        summary="A source the summary cites has changed since it was written",
        actor_type=ActorType.SYSTEM,
        actor_label=ACTOR,
        details={"sources": moved},
    )
    return True


def on_facts(db: Session, submission: Submission, changes: list[FactChange]) -> None:
    """Listener (`FACT_LISTENERS`): when a cited source has changed, the summary is
    marked as written before the change. It is not rewritten. (Triage may re-score in
    its own listener after this one: the summary card checks again when it is read.)"""
    if any(c.value_changed for c in changes):
        mark_if_changed(db, submission)


def write_for_seed(db: Session, submission: Submission) -> SubmissionSummary | None:
    """The seed writes summaries only from recorded responses, never by calling a model."""
    settings = get_settings()
    client = llm.RecordedModelClient(Path(settings.model_recordings_dir), settings.model_name)
    try:
        return write(db, submission, client=client)
    except (llm.ModelUnavailable, llm.ModelError, NothingKept):
        return None


# -- the tick: summaries a changed value made stale -----------------------------


def rewrite_stale(db: Session, organisation: Any, as_of: Any) -> dict[str, int]:
    """Tick job (`JOBS`): each summary in review that a changed value made stale is written
    again, and marked as rewritten, so it never changes silently. With no model configured,
    nothing is written and the summary stays marked."""
    client = llm.get_client()
    rewritten = failed = 0
    # A rewrite on a day with no brief (a weekend) is told in the next brief there is.
    for submission in db.scalars(
        select(Submission).where(
            Submission.organisation_id == organisation.id, Submission.stage == Stage.IN_REVIEW
        )
    ):
        done = current(db, submission)
        if done is not None and (done.sections or {}).get("rewritten"):
            _tell_rewritten(db, submission, as_of, done)
    for submission in db.scalars(
        select(Submission).where(
            Submission.organisation_id == organisation.id, Submission.stage == Stage.IN_REVIEW
        )
    ):
        earlier = current(db, submission)
        if earlier is None or earlier.stale_since is None:
            continue
        stale_since = earlier.stale_since
        try:
            summary = write(
                db, submission, client=client, requested_by="the scheduled work, after a change"
            )
        except llm.ModelUnavailable:
            return {"rewritten": rewritten, "failed": failed, "no_model": 1}
        except (llm.ModelError, NothingKept):
            failed += 1
            continue
        summary.sections = {
            **summary.sections,
            "rewritten": {"after": stale_since.isoformat(), "by": "the scheduled work"},
        }
        rewritten += 1
        _tell_rewritten(db, submission, as_of, summary)
    db.flush()
    return {"rewritten": rewritten, "failed": failed}


def _tell_rewritten(
    db: Session, submission: Submission, as_of: Any, summary: SubmissionSummary
) -> None:
    """A line in the assignee's brief: the file's summary was written again. Once per
    summary, in the first brief there is (a weekend has none)."""
    from app.models import Brief

    user_id = submission.assigned_underwriter_id
    if user_id is None:
        return
    told = db.scalar(
        select(Brief.id)
        .where(Brief.user_id == user_id, Brief.items.contains([{"summary_id": str(summary.id)}]))
        .limit(1)
    )
    brief = db.scalar(select(Brief).where(Brief.user_id == user_id, Brief.for_date == as_of))
    if told is not None or brief is None:
        return
    brief.items = [
        *(brief.items or []),
        {
            "kind": "summary_rewritten",
            "text": "The summary was written again: a value it cited had changed",
            "source": "summary",
            "summary_id": str(summary.id),
            "submission_id": str(submission.id),
            "reference": submission.reference,
            "insured": submission.insured.legal_name,
        },
    ]
