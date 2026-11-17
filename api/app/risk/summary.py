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
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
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
from app.models import Fact, OutsideFinding, Submission, SubmissionSummary, User
from app.risk import findings as risk_findings
from app.risk import outside
from app.risk.grid import loss_grid
from app.risk.prompts import PROMPT_VERSION, SCHEMA, SYSTEM, TASK
from app.rules.values import LINE_LABELS
from app.triage.score import current_score
from app.workflow.moves import Move

ACTOR = "summary"
SECTIONS = ("exposure", "financials", "claims", "flags")

# -- how values are written in the sources -----------------------------------------------


def money(value: Decimal | str | int | float | None) -> str:
    if value is None:
        return "unknown"
    amount = Decimal(str(value))
    if amount == amount.to_integral_value():
        return f"${amount:,.0f}"
    return f"${amount:,.2f}"


def day(value: date | str | None) -> str:
    if value is None:
        return "unknown"
    found = value if isinstance(value, date) else date.fromisoformat(str(value)[:10])
    return f"{found.day} {found:%B %Y}"


def _line(line: Line | str) -> str:
    return LINE_LABELS[Line(line).value]


_GROUPS: dict[str, fields.Group] = {
    "insured": fields.INSURED,
    "submission": fields.SUBMISSION,
    "location": fields.LOCATIONS,
    "building": fields.BUILDINGS,
    "liability_exposure": fields.EXPOSURES,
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


# -- the sources -----------------------------------------------------------------------------


@dataclass
class Source:
    id: str
    kind: str  # fact, score, rule, note, grid, claim, finding, missing
    label: str
    text: str
    # What the screen opens for it, and what tells a later change apart.
    ref: dict[str, Any] = field(default_factory=dict)

    def line(self) -> str:
        return f"[{self.id}] {self.label}: {self.text}"

    def as_json(self) -> dict[str, Any]:
        return {"kind": self.kind, "label": self.label, "text": self.text, "ref": self.ref}


@dataclass
class Sources:
    items: dict[str, Source] = field(default_factory=dict)
    _counts: dict[str, int] = field(default_factory=dict)

    def add(self, prefix: str, kind: str, label: str, text: str, **ref: Any) -> Source:
        n = self._counts.get(prefix, 0) + 1
        self._counts[prefix] = n
        source = Source(f"{prefix}{n}", kind, label, text, ref)
        self.items[source.id] = source
        return source


def _subject_labels(submission: Submission) -> dict[uuid.UUID, str]:
    labels: dict[uuid.UUID, str] = {}
    for location in submission.locations:
        labels[location.id] = f"Location {location.number}"
        for building in location.buildings:
            labels[building.id] = f"Location {location.number}, building {building.number}"
    for i, exposure in enumerate(submission.liability_exposures, start=1):
        labels[exposure.id] = f"Liability class {exposure.class_code or i}"
    for i, group in enumerate(submission.vehicle_groups, start=1):
        labels[group.id] = f"Vehicle group {i}"
    return labels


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
        )
        .order_by(Fact.subject_type, Fact.field)
    ).all()
    order = {"insured": 0, "submission": 1}
    for fact in sorted(
        facts,
        key=lambda f: (order.get(f.subject_type, 2), labels.get(f.subject_id, ""), f.field),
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
        tier = str(score.tier).replace("_", " ")
        found.add("S", "score", "Triage", f"{value}, tier {tier}", score_id=str(score.id))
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
        for row in factors.get("lines", []):
            p = row.get("profitability") or {}
            words = f"tier {p['tier']}" if p.get("tier") else (p.get("why_none") or "no tier")
            found.add("S", "score", f"{row['label']}: profitability", str(words), line=row["line"])
        likelihood = factors.get("likelihood") or {}
        if likelihood.get("words"):
            found.add("S", "score", "Likelihood to bind", str(likelihood["words"]))
        seen: set[str] = set()
        entries = [(e, "") for e in factors.get("submission_rules", [])] + [
            (e, row["label"]) for row in factors.get("lines", []) for e in row.get("rules", [])
        ]
        for entry, on in entries:
            if entry["rule_id"] in seen:
                continue
            seen.add(entry["rule_id"])
            where = f" on {on.lower()}" if on else ""
            found.add(
                "R",
                "rule",
                f"Appetite rule {entry['name']}",
                f"{entry['word']}{where}: {entry.get('message') or ''}".strip(": "),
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
                f"{_line(line)}, the 5 policy years before {day(submission.effective_date)}",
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

    gaps = risk_findings.findings(db, submission, score, grid)
    for item in [*gaps.missing, *gaps.documents]:
        prefix = "Document not received" if item.kind == "document" else "Missing"
        found.add("M", "missing", prefix, item.label)
    return found


def _cell_words(state: str, count: int | None, paid: Decimal | None,
                reserved: Decimal | None, incurred: Decimal | None) -> str:  # fmt: skip
    if state == "no_loss_run":
        listed = f"; {count} claim{'s' if count != 1 else ''} listed" if count else ""
        return f"no loss run covers it{listed}"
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


# -- the checks ------------------------------------------------------------------------------

_IDS = re.compile(r"\[[A-Z]\d+\]")
_FIGURE = re.compile(
    r"(?<![A-Za-z0-9])\$?(\d[\d,]*(?:\.\d+)?)(?:\s*(million|thousand|billion|bn|[kKmM])(?![A-Za-z]))?"
)
_SCALE = {
    "k": Decimal(1000),
    "thousand": Decimal(1000),
    "m": Decimal(1000000),
    "million": Decimal(1000000),
    "bn": Decimal(1000000000),
    "billion": Decimal(1000000000),
}


@dataclass(frozen=True)
class Figure:
    value: Decimal
    # Half a unit of the last digit shown: how far a rounded figure may be from its source.
    tolerance: Decimal


def figures(text: str) -> list[Figure]:
    found = []
    for match in _FIGURE.finditer(_IDS.sub(" ", text)):
        digits = match.group(1).rstrip(",").replace(",", "")
        try:
            value = Decimal(digits)
        except InvalidOperation:
            continue
        suffix = (match.group(2) or "").lower()
        scale = _SCALE.get(suffix, Decimal(1))
        decimals = len(digits.split(".")[1]) if "." in digits else 0
        tolerance = (scale * Decimal(5) / Decimal(10) ** (decimals + 1)) if suffix else Decimal(0)
        found.append(Figure(value * scale, tolerance))
    return found


def why_dropped(sentence: dict[str, Any], sources: Sources) -> str | None:
    """Why a sentence cannot be kept, or None if it can."""
    text = str(sentence.get("text") or "").strip()
    cites = [str(c).strip().strip("[]") for c in sentence.get("cites") or []]
    if not text:
        return "empty"
    if not cites:
        return "cites nothing"
    unresolved = [c for c in cites if c not in sources.items]
    if unresolved:
        return f"cites {', '.join(unresolved)}, which is not a source"
    cited = [
        f.value for c in cites for f in figures(f"{sources.items[c].label} {sources.items[c].text}")
    ]
    for figure in figures(text):
        if not any(abs(figure.value - value) <= figure.tolerance for value in cited):
            return f"the figure {figure.value.normalize():f} is not in a cited source"
    return None


@dataclass
class Checked:
    sections: dict[str, Any]
    kept: int
    dropped: int


def check(data: dict[str, Any], submission: Submission, sources: Sources) -> Checked:
    kept = 0
    reasons: list[str] = []
    cited: set[str] = set()

    def keep(sentences: Any) -> list[dict[str, Any]]:
        nonlocal kept
        result = []
        for sentence in sentences or []:
            reason = why_dropped(sentence, sources)
            if reason is not None:
                reasons.append(reason)
                continue
            cites = list(dict.fromkeys(str(c).strip().strip("[]") for c in sentence["cites"]))
            cited.update(cites)
            result.append({"text": str(sentence["text"]).strip(), "cites": cites})
            kept += 1
        return result

    opening = keep(data.get("opening"))
    lines: list[dict[str, Any]] = []
    requested = set(submission.lines)
    for entry in data.get("lines") or []:
        line = str(entry.get("line") or "").strip().lower().replace(" ", "_")
        line = next(
            (x for x in requested if x == line or _line(x).lower() == line.replace("_", " ")), ""
        )
        if not line:
            count = sum(len(entry.get(s) or []) for s in SECTIONS)
            reasons += ["names a line that was not requested"] * count
            continue
        lines.append({"line": line, **{s: keep(entry.get(s)) for s in SECTIONS}})
    missing = keep(data.get("missing"))
    order = [x.value for x in Line]
    lines.sort(key=lambda e: order.index(str(e["line"])))
    return Checked(
        sections={
            "opening": opening,
            "lines": lines,
            "missing": missing,
            "sources": {k: sources.items[k].as_json() for k in sorted(cited, key=_id_order)},
            "dropped": len(reasons),
            "dropped_reasons": reasons,
        },
        kept=kept,
        dropped=len(reasons),
    )


def _id_order(source_id: str) -> tuple[str, int]:
    return (source_id[0], int(source_id[1:]))


# -- writing it ------------------------------------------------------------------------------


class NothingKept(ValueError):
    """The model answered, but no sentence passed the checks."""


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
    if checked.kept == 0:
        raise NothingKept(
            f"No sentence of the summary passed the checks ({checked.dropped} dropped)"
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
            f" {checked.dropped} dropped by the checks"
        ),
        user=user,
        actor_type=None if user else ActorType.MODEL,
        actor_label=None if user else reply.model,
        details={
            "requested_by": "a person" if user else "entering review",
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
    current summary is already there. With no model configured, nothing is written."""
    if move.moved_to != Stage.IN_REVIEW or current(db, submission) is not None:
        return
    try:
        write(db, submission)
    except llm.ModelUnavailable:
        return


def is_stale_after(summary: SubmissionSummary, changes: list[FactChange]) -> bool:
    """Whether a changed value is one the summary cites, or changes the loss history it
    cites."""
    sources = (summary.sections or {}).get("sources", {})
    facts = {
        (s["ref"].get("subject_type"), s["ref"].get("subject_id"), s["ref"].get("field"))
        for s in sources.values()
        if s["kind"] == "fact"
    }
    claims = {s["ref"].get("loss_id") for s in sources.values() if s["kind"] == "claim"}
    cites_history = any(s["kind"] in ("grid", "claim") for s in sources.values())
    for change in changes:
        if not change.value_changed:
            continue
        key = (change.subject_type, str(change.subject_id), change.field)
        if key in facts:
            return True
        if change.subject_type == "loss" and str(change.subject_id) in claims:
            return True
        if change.subject_type in ("loss", "loss_period") and cites_history:
            return True
    return False


def on_facts(db: Session, submission: Submission, changes: list[FactChange]) -> None:
    """Listener (`FACT_LISTENERS`): a cited value changed, so the summary is marked as
    written before the change. It is not rewritten."""
    summary = current(db, submission)
    if summary is None or summary.stale_since is not None:
        return
    if is_stale_after(summary, changes):
        summary.stale_since = datetime.now(UTC)
        activity.record(
            db,
            organisation_id=submission.organisation_id,
            action="summary.stale",
            subject_type="submission_summary",
            subject_id=summary.id,
            submission_id=submission.id,
            summary="A value the summary cites has changed since it was written",
            actor_type=ActorType.SYSTEM,
            actor_label=ACTOR,
        )


def write_for_seed(db: Session, submission: Submission) -> SubmissionSummary | None:
    """The seed writes summaries only from recorded responses, never by calling a model."""
    settings = get_settings()
    client = llm.RecordedModelClient(Path(settings.model_recordings_dir), settings.model_name)
    try:
        return write(db, submission, client=client)
    except (llm.ModelUnavailable, llm.ModelError, NothingKept):
        return None
