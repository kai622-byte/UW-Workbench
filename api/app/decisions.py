"""Decisions and the values they rested on (contract decision P19, plan section 10).

A lane calls `record_basis` when its decision completes (clearance, triage, the
endorsement selection, the hand-off), naming the values it read. Whenever a fact is
written afterwards, `fact_changed` runs: if a value a current decision rested on now
says something else, the submission gets an attention item naming the decision.
Nothing is reversed: a person decides. A confirmation that leaves the value as it was
raises nothing, but still tells the lanes in `FACT_LISTENERS`, so they can run again
and show the value as confirmed.

`fact_changed` is called for every fact written through the ORM, by a session hook,
so no writer can forget it.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import event, inspect, select
from sqlalchemy.orm import Session

from app import listeners
from app.enums import DecisionKind
from app.extraction import fields
from app.fact_reads import SubmissionFacts
from app.models import DecisionBasis, Fact, Submission, User

# Work a lane does when facts on a submission change, as "module:function"; each is
# called as function(db, submission, changes) after the change has committed, with
# `changes` a list of `FactChange`. A lane adds its listener with one line.
FACT_LISTENERS: tuple[str, ...] = (
    "app.clearance.engine:on_facts",  # the insured's name, tax ID or address changed
    "app.triage.run:on_facts",  # a value triage read was entered, corrected or confirmed
    "app.risk.summary:on_facts",  # a value the summary cites changed: it is marked stale
    "app.risk.ask:on_facts",  # a changed value may bring what an ask item asked for
    "app.property.grades:on_facts",  # a premises' address changed: its grades are fetched again
    "app.agent.findings:on_facts",  # a fact an agent's finding cites changed: out of date
)

DECISION_LABELS = {
    DecisionKind.CLEARANCE: "clearance",
    DecisionKind.TRIAGE: "triage",
    DecisionKind.ENDORSEMENT_SELECTION: "the endorsement selection",
    DecisionKind.HAND_OFF: "the hand-off",
    DecisionKind.LINE_DROPPED: "a line was dropped",
}

# Attention items that are not the checks' own, so intake keeps them when it rewrites
# the checks' findings on a submission.
KEPT_ATTENTION = {
    "decision_may_not_hold",
    "listener_failed",
    "delivery_conflict",
    "not_qualifying",  # what a submission lacks to be cleared
    "sanctions_match",  # a possible or confirmed sanctions match
    "triage_waiting",  # no approved appetite rules or score settings yet
    "endorsements_waiting",  # no approved endorsement rules yet
    "endorsement_unplaced",  # a recommendation that names no line
    "delivery_unreadable",  # something a delivery sent that was not stored
    # a broker's office or retailer that matched no single known one.
    "office_not_matched",
    "retailer_not_matched",
    # an expiring premium the opening email left unclear, until its line has a figure
    "premium_unclear",
    "lines_assumed",
}


def settle_assumed_lines(submission: Submission) -> None:
    submission.attention = [a for a in submission.attention if a.get("code") != "lines_assumed"]


def conflicts(attention: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep the order of the review page. A loss run without lines is a request for a paper."""
    return [
        note
        for note in attention
        if note.get("code") not in KEPT_ATTENTION and note.get("code") != "loss_run_not_by_line"
    ]


def settle_premium_attention(submission: Submission) -> None:
    """An unclear expiring premium stays on the submission until its line has a figure
    (depth contract T7); then it goes."""
    coverage = submission.requested_coverage or {}
    kept = [
        a
        for a in submission.attention or []
        if a.get("code") != "premium_unclear"
        or not any(
            (coverage.get(field.split(".")[1]) or {}).get("expiring_premium") not in (None, "")
            for field in a.get("fields") or []
            if field.count(".") == 2
        )
    ]
    if kept != (submission.attention or []):
        submission.attention = kept


@dataclass(frozen=True)
class FactChange:
    subject_type: str
    subject_id: uuid.UUID
    field: str
    previous: Any
    value: Any
    status: str
    value_changed: bool


def clear_stale(submission: Submission, decision: DecisionKind) -> None:
    """A person has reconsidered this decision on this file."""
    submission.attention = [
        a
        for a in submission.attention
        if not (a.get("code") == "decision_may_not_hold" and a.get("decision") == decision.value)
    ]


def record_basis(
    db: Session,
    submission: Submission,
    decision: DecisionKind,
    reads: list[tuple[str, uuid.UUID, str]],
    user: User | None = None,
    *,
    source: SubmissionFacts | None = None,
) -> DecisionBasis:
    """Record that `decision` completed, resting on the current values of `reads`
    (subject type, subject id, field). A value with no fact is recorded as missing."""
    for earlier in db.scalars(
        select(DecisionBasis).where(
            DecisionBasis.submission_id == submission.id,
            DecisionBasis.decision == decision,
            DecisionBasis.current,
        )
    ):
        earlier.current = False
    facts = {
        (f.subject_type, f.subject_id, f.field): f.value
        for f in (source or SubmissionFacts.load(db, submission, Fact.value)).for_submission(
            submission
        )
    }
    basis = DecisionBasis(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        decision=decision,
        decided_by_user_id=user.id if user else None,
        facts=[
            {
                "subject_type": subject_type,
                "subject_id": str(subject_id),
                "field": field,
                "value": facts.get((subject_type, subject_id, field)),
            }
            for subject_type, subject_id, field in reads
        ],
    )
    db.add(basis)
    return basis


def fact_changed(db: Session, changes: list[tuple[Fact, Any, bool]]) -> None:
    """React to facts having been written: flag the decisions whose values changed, and
    queue the lanes' listeners. Each change is (fact, previous value or None if there
    was none, whether its status changed)."""
    by_submission: dict[uuid.UUID, list[FactChange]] = {}
    changed_facts: dict[uuid.UUID, list[tuple[Fact, Any]]] = {}
    for fact, previous, status_changed in changes:
        value_changed = previous != fact.value
        if not value_changed and not status_changed:
            continue
        by_submission.setdefault(fact.submission_id, []).append(
            FactChange(
                fact.subject_type,
                fact.subject_id,
                fact.field,
                previous,
                fact.value,
                str(fact.status),
                value_changed,
            )
        )
        if value_changed:
            changed_facts.setdefault(fact.submission_id, []).append((fact, previous))
    if not by_submission:
        return
    with db.no_autoflush:
        bases: dict[uuid.UUID, list[DecisionBasis]] = {}
        if changed_facts:
            for basis in db.scalars(
                select(DecisionBasis).where(
                    DecisionBasis.submission_id.in_(changed_facts), DecisionBasis.current
                )
            ):
                bases.setdefault(basis.submission_id, []).append(basis)
        for submission_id, facts in changed_facts.items():
            if submission_id in bases:
                submission = db.get(Submission, submission_id)
                if submission is not None:
                    _flag_decisions(db, submission, bases[submission_id], facts)
        if FACT_LISTENERS:
            for submission_id, submission_changes in by_submission.items():
                submission = db.get(Submission, submission_id)
                if submission is None:
                    continue
                listeners.queue(
                    db,
                    [
                        listeners.Pending(
                            target, submission.id, submission.organisation_id, submission_changes
                        )
                        for target in FACT_LISTENERS
                    ],
                )


def _last_change(db: Session, fact: Fact, read: Any, previous: Any) -> dict[str, Any]:
    """When, by whom, and from what to what, with what the decision read. Nobody is named when
    a document gave the value, and no figure when it is a premium: that stands only on its own
    line, with its source."""
    by = fact.reviewed_by_user_id or fact.source_user_id
    person = db.get(User, by) if by else None
    found = fields.spec_for_fact(fact.subject_type, fact.field)
    values = (read, previous, fact.value)
    first, was, now = (
        fields.words(found[1], v) if found else "unknown" if v is None else str(v) for v in values
    )
    if fact.field.endswith("premium"):
        first = was = "one figure"
        now = "unknown" if fact.value is None else "another"
    return {
        "at": datetime.now(UTC).isoformat(),
        "user_id": str(by) if by else None,
        "by": person.name if person else None,
        "label": found[1].label if found else fact.field.replace("_", " ").capitalize(),
        "field": fact.field,
        "subject_id": str(fact.subject_id),
        "read": first,
        "was": was,
        "now": now,
    }


def _flag_decisions(
    db: Session,
    submission: Submission,
    bases: list[DecisionBasis],
    facts: list[tuple[Fact, Any]],
) -> None:
    current = None
    items = list(submission.attention or [])
    for fact, previous in facts:
        for basis in bases:
            read = next(
                (
                    r
                    for r in basis.facts
                    if r["subject_type"] == fact.subject_type
                    and r["subject_id"] == str(fact.subject_id)
                    and r["field"] == fact.field
                ),
                None,
            )
            if read is None:
                continue
            about = {
                "code": "decision_may_not_hold",
                "fields": [fact.field],
                "decision": str(basis.decision),
            }
            earlier = [i for i in items if i.items() >= about.items()]
            # The last change of each other place where a value of this name stands.
            changed = [c for i in earlier for c in i.get("changed") or []]
            changed = [c for c in changed if c["subject_id"] != str(fact.subject_id)]
            if read["value"] == fact.value:
                others = [r for r in basis.facts if r["field"] == fact.field and r is not read]
                if others and current is None:
                    # Before flush, the changes in this batch outrank the stored values.
                    stored = SubmissionFacts.load(db, submission, Fact.value)
                    current = {
                        (f.subject_type, str(f.subject_id), f.field): f.value
                        for f in [*stored.rows, *(changed for changed, _ in facts)]
                    }
                if current and any(
                    current.get((r["subject_type"], r["subject_id"], fact.field)) != r["value"]
                    for r in others
                ):
                    items = [i | {"changed": changed} if i in earlier else i for i in items]
                else:
                    items = [i for i in items if i not in earlier]
                continue
            label = DECISION_LABELS[DecisionKind(basis.decision)]
            message = (
                f"{fact.field.replace('_', ' ').capitalize()} has changed since {label}:"
                f" the decision may no longer hold"
            )
            # The sentence reads the same when the value changes again: what comes after a
            # hand-off is told by the changes (`app.tick.returned`).
            changed.append(_last_change(db, fact, read["value"], previous))
            note = {**about, "severity": "warning", "message": message, "changed": changed}
            items = [*(i for i in items if i not in earlier), note]
    if items != (submission.attention or []):
        submission.attention = items


class _Removed:
    """A deleted fact, seen as its value becoming None."""

    def __init__(self, fact: Fact) -> None:
        self.submission_id = fact.submission_id
        self.subject_type = fact.subject_type
        self.subject_id = fact.subject_id
        self.field = fact.field
        self.status = fact.status
        self.value = None
        self.reviewed_by_user_id = self.source_user_id = None


def facts_removed(db: Session, facts: list[Fact]) -> None:
    """Call before deleting facts in bulk (outside the ORM's unit of work), so decisions
    that rested on them are flagged as for any other change."""
    fact_changed(db, [(_Removed(f), f.value, False) for f in facts])  # type: ignore[misc]


@event.listens_for(Session, "before_flush")
def _watch_facts(session: Session, _context: Any, _instances: Any) -> None:
    changes: list[tuple[Fact, Any, bool]] = []
    for fact in session.deleted:
        if isinstance(fact, Fact):
            changes.append((_Removed(fact), fact.value, False))  # type: ignore[arg-type]
    for fact in [*session.new, *session.dirty]:
        if not isinstance(fact, Fact):
            continue
        if fact in session.new:
            changes.append((fact, None, False))
            continue
        state = inspect(fact)
        value = state.attrs.value.history
        status = state.attrs.status.history
        # The estimated mark weighs as the tier's count of estimates (depth contract T9).
        estimated = state.attrs.estimated.history
        if not value.has_changes() and not status.has_changes() and not estimated.has_changes():
            continue
        previous = value.deleted[0] if value.deleted else fact.value
        changes.append((fact, previous, status.has_changes() or estimated.has_changes()))
    if changes:
        fact_changed(session, changes)
