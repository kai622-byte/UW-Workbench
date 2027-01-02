"""Findings: what the appetite rules found, the guide's notes that need a person, what
is missing, and which documents have not arrived.

The rule results are read as triage stored them with the current score
(`score.factors`) and the run of the rules behind it. This
module evaluates nothing.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, load_only

from app.enums import DocumentType, EvaluationKind, FactSource, FactStatus, Line, RuleOutcome
from app.extraction import fields
from app.intake import notes
from app.models import DecisionBasis, Document, Fact, RuleResult, Score, Submission
from app.risk.grid import Grid
from app.rules.evaluate import current_evaluation
from app.rules.values import LINE_LABELS
from app.schemas import MissingItemOut

# What a submission normally carries for each line it asks for.
# The application and the loss runs for every line; a statement of values for property.
EXPECTED_DOCUMENTS: dict[Line, tuple[DocumentType, ...]] = {
    Line.GENERAL_LIABILITY: (DocumentType.APPLICATION, DocumentType.LOSS_RUN),
    Line.COMMERCIAL_AUTO: (DocumentType.APPLICATION, DocumentType.LOSS_RUN),
    Line.WORKERS_COMPENSATION: (DocumentType.APPLICATION, DocumentType.LOSS_RUN),
    Line.EXCESS: (DocumentType.APPLICATION, DocumentType.LOSS_RUN),
    Line.PROPERTY: (
        DocumentType.APPLICATION,
        DocumentType.LOSS_RUN,
        DocumentType.STATEMENT_OF_VALUES,
    ),
}
DOCUMENT_WORDS = {
    DocumentType.APPLICATION: "Application",
    DocumentType.LOSS_RUN: "Loss runs",
    DocumentType.STATEMENT_OF_VALUES: "Statement of values",
    DocumentType.NAMED_INSURED_SCHEDULE: "Schedule of named insureds",
    DocumentType.VEHICLE_SCHEDULE: "Schedule of vehicles",
    DocumentType.BROKER_OF_RECORD_LETTER: "Broker of record letter",
}


def line_label(line: Line | str) -> str:
    return LINE_LABELS[Line(line).value]


def field_label(subject_type: str, name: str) -> str:
    """A value's name in words, from the field schema."""
    if name.startswith("requested_coverage."):
        _, line, key = name.split(".", 2)
        group = fields.GROUPS.get(f"coverage.{line}")
        spec = group.field(key) if group else None
        return f"{line_label(line)}: {(spec.label if spec else key).lower()}"
    group = {
        "insured": fields.INSURED,
        "submission": fields.SUBMISSION,
        "loss": fields.CLAIMS,
        "loss_period": fields.LOSS_PERIODS,
    }.get(subject_type)
    spec = group.field(name) if group else None
    return spec.label if spec else name.replace("_", " ").capitalize()


@dataclass
class Findings:
    triaged: bool
    state: str | None = None
    appetite_version: int | None = None
    rules: list[dict[str, Any]] = field(default_factory=list)
    comments: list[dict[str, Any]] = field(default_factory=list)
    unevaluated: list[dict[str, Any]] = field(default_factory=list)
    notes: list[dict[str, Any]] = field(default_factory=list)
    missing: list[MissingItemOut] = field(default_factory=list)
    documents: list[MissingItemOut] = field(default_factory=list)
    proposed_total: int = 0

    @property
    def needs_attention(self) -> int:
        return len(self.unevaluated) + len(self.notes) + len(self.missing) + len(self.documents)


# A fired rule that suggests nothing: the guide's commentary, and the Considered and N/A
# a line's tier shows already (depth contract T2).
_SAYS_ONLY = (RuleOutcome.COMMENT.value, RuleOutcome.CONSIDER.value, RuleOutcome.NA.value)


def _rules(factors: dict[str, Any]) -> list[dict[str, Any]]:
    """Each appetite rule that fired, once, with the lines it fired on."""
    seen: dict[str, dict[str, Any]] = {}
    for entry in factors.get("submission_rules", []):
        seen.setdefault(entry["rule_id"], {**entry, "lines": []})
    for row in factors.get("lines", []):
        for entry in row.get("rules", []):
            found = seen.setdefault(entry["rule_id"], {**entry, "lines": []})
            found["lines"].append(row["label"])
    return list(seen.values())


def _proposed_read(db: Session, submission: Submission) -> list[Fact]:
    """Values the current run of the appetite rules read that no person has confirmed."""
    evaluation = current_evaluation(db, submission, EvaluationKind.APPETITE_RULES)
    if evaluation is None:
        return []
    ids: set[uuid.UUID] = set()
    for cited in db.scalars(
        select(RuleResult.facts_read).where(
            RuleResult.organisation_id == submission.organisation_id,
            RuleResult.evaluation_id == evaluation.id,
        )
    ):
        for read in cited or []:
            if read.get("fact_id"):
                ids.add(uuid.UUID(read["fact_id"]))
    if not ids:
        return []
    return list(
        db.scalars(
            select(Fact)
            .options(load_only(Fact.field, Fact.subject_type))
            .where(
                Fact.organisation_id == submission.organisation_id,
                Fact.submission_id == submission.id,
                Fact.id.in_(ids),
                Fact.status == FactStatus.PROPOSED,
            )
            .order_by(Fact.subject_type, Fact.field)
        )
    )


def _contradicted_read(db: Session, submission: Submission) -> list[notes.Key]:
    """Values of the file itself and its insured that a person had settled, a later paper gives
    otherwise and a decision that stands read, in the order of the paper's line. Not those of a
    list, such as the buildings: nobody is led through them one by one."""
    reads = db.scalars(
        select(DecisionBasis.facts).where(
            DecisionBasis.organisation_id == submission.organisation_id,
            DecisionBasis.submission_id == submission.id,
            DecisionBasis.current,
        )
    )
    read = {notes.key_of(r) for facts in reads for r in facts}
    found = [k for k in notes.contradicted(db, submission) & read if k[0] in notes.OWN]
    return sorted(found, key=lambda k: (notes.order(k), k))


def _missing_documents(
    db: Session, submission: Submission, lines: list[Line], *, for_display: bool
) -> list[MissingItemOut]:
    arrived = set(
        db.scalars(
            select(Document.type).where(
                Document.organisation_id == submission.organisation_id,
                Document.submission_id == submission.id,
            )
        )
    )
    # A loss run counts for a line once it says which periods it covers for that line,
    # or lists a claim on it; a loss run that names no line covers none of them. A claim
    # a person added by hand is not a loss run.
    by_hand = set(
        db.scalars(
            select(Fact.subject_id).where(
                Fact.organisation_id == submission.organisation_id,
                Fact.submission_id == submission.id,
                Fact.subject_type == "loss",
                Fact.field == "claim_number",
                Fact.source_type == FactSource.USER,
            )
        )
    )
    with_loss_runs = {p.line for p in submission.loss_periods} | {
        c.line for c in submission.losses if c.line is not None and c.id not in by_hand
    }
    found: list[MissingItemOut] = []
    # One application serves every line: say so once.
    if lines and DocumentType.APPLICATION not in arrived:
        found.append(
            MissingItemOut(
                kind="document",
                label="Application for all requested lines"
                if for_display
                else "Application, for every line asked for",
                field=DocumentType.APPLICATION.value,
            )
        )
    for line in lines:
        for kind in EXPECTED_DOCUMENTS[line]:
            if kind == DocumentType.APPLICATION:
                continue
            if kind == DocumentType.LOSS_RUN:
                if line in with_loss_runs:
                    continue
            elif kind in arrived:
                continue
            found.append(
                MissingItemOut(
                    kind="document",
                    label=f"{line_label(line)}: {DOCUMENT_WORDS[kind].lower()}",
                    line=line,
                    field=kind.value,
                )
            )
    # The list of named insureds, when none was supplied (screens.md section 12).
    from app.risk import named_insureds

    if lines and not named_insureds.supplied(db, submission):
        found.append(
            MissingItemOut(
                kind="document",
                label="List of named insureds"
                if for_display
                else "Schedule of named insureds, or the broker's list of them",
                field=DocumentType.NAMED_INSURED_SCHEDULE.value,
            )
        )
    return found


def findings(
    db: Session,
    submission: Submission,
    score: Score | None,
    grid: Grid | None,
    *,
    for_display: bool = False,
) -> Findings:
    """Keep source labels stable for summary citations and existing broker requests.
    The screen can use shorter names for the same gaps without changing those sources.
    """
    factors = (score.factors or {}) if score else {}
    result = Findings(triaged=score is not None)
    if score is not None:
        result.state = str(score.state)
        version = factors.get("appetite_version") or {}
        result.appetite_version = version.get("number")
        fired = _rules(factors)
        result.rules = [r for r in fired if r["outcome"] not in _SAYS_ONLY]
        result.comments = [r for r in fired if r["outcome"] in _SAYS_ONLY]
        result.unevaluated = list(factors.get("unevaluated", []))
        result.notes = list(factors.get("notes", []))

    missing: list[MissingItemOut] = []
    # Fields the rules needed and did not find.
    for item in factors.get("missing", []):
        if item["field"] == "score":
            continue
        missing.append(MissingItemOut(kind="field", label=item["label"], field=item["field"]))
    # Dropped lines stay on the file and in the loss grid, but leave the missing list (DP10).
    dropped = submission.dropped
    lines = [line for line in Line if line.value in submission.lines and line.value not in dropped]
    coverage = submission.requested_coverage or {}
    for line in lines:
        state = (coverage.get(line.value) or {}).get("governing_state")
        if not state or not str(state).strip():
            missing.append(
                MissingItemOut(
                    kind="governing_state",
                    label=f"{line_label(line)}: governing state",
                    line=line,
                    field=f"requested_coverage.{line.value}.governing_state",
                )
            )
    # Policy years no loss run covers, for the lines asked for.
    if grid is None:
        if submission.effective_date is None:
            missing.append(
                MissingItemOut(kind="field", label="Effective date", field="effective_date")
            )
    else:
        for line in grid.out.lines:
            if line not in lines:
                continue
            for year in grid.years:
                if grid.out.cells[line.value][str(year.label)].state == "no_loss_run":
                    missing.append(
                        MissingItemOut(
                            kind="loss_run_year",
                            label=f"{line_label(line)}: no loss run for {year.label}",
                            line=line,
                        )
                    )
    for kind, record, name in _contradicted_read(db, submission) if for_display else []:
        missing.append(
            MissingItemOut(
                kind="contradicted_value",
                label=f"{field_label(kind, name)} differs in a later document",
                field=name,
                subject_id=uuid.UUID(record),
            )
        )
    # Values the rules read that are still proposed.
    dropped_fields = tuple(f"requested_coverage.{line}." for line in dropped)
    for fact in _proposed_read(db, submission):
        if fact.field.startswith(dropped_fields):
            continue
        status = "unconfirmed" if for_display else "proposed, not confirmed"
        missing.append(
            MissingItemOut(
                kind="proposed_value",
                label=f"{field_label(fact.subject_type, fact.field)} is {status}",
                field=fact.field,
            )
        )
    result.missing = missing
    result.documents = _missing_documents(db, submission, lines, for_display=for_display)
    result.proposed_total = (
        db.scalar(
            select(func.count())
            .select_from(Fact)
            .where(
                Fact.organisation_id == submission.organisation_id,
                Fact.submission_id == submission.id,
                Fact.status == FactStatus.PROPOSED,
            )
        )
        or 0
    )
    return result
