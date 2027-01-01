"""What removing a premises or a building means for property (depth contract DP12).

Premises and buildings are added, removed and restored through the shared rows
(`app.rows`, the routes in `app.routers.rows`). A removal tells the decisions and the
listeners that the row's own facts are gone, so a decision that read one of them is
flagged there, and the rules run again. Two things are property's own:

- a removed premises takes its buildings out of every total, count and chart with it
  (`app.property.values`, `app.property.premises`);
- a grade is outside data, not a fact, so a completed decision that read a grade of the
  removed premises, or of the premises of a removed building (a rule on a building reads
  its premises' grades, contract 4.4), is flagged here, from the grades listener
  (`app.property.grades.on_facts`). Nothing is reversed.
"""

from __future__ import annotations

import re
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.decisions import DECISION_LABELS
from app.enums import DecisionKind
from app.models import Building, DecisionBasis, Location, LocationGrade, Submission
from app.property.values import address


def label(record: Location | Building) -> str:
    if isinstance(record, Location):
        return f"Premises {record.number} ({address(record)})"
    return f"Building {record.number} of premises {record.location.number}"


def without_address(message: str) -> str:
    """The warning that a premises was removed, with the number of the premises alone."""
    return re.sub(r"^(Premises \d+) \(.*\)(?= was removed since )", r"\1", message, flags=re.S)


def may_not_hold(
    items: list[dict[str, Any]], basis: DecisionBasis, message: str, fields: list[str], **more: str
) -> None:
    """Add the attention item saying a completed decision may no longer hold, once."""
    if any(i.get("code") == "decision_may_not_hold" and i.get("message") == message for i in items):
        return
    items.append(
        {
            "code": "decision_may_not_hold",
            "severity": "warning",
            "message": message,
            "fields": fields,
            "decision": str(basis.decision),
            **more,
        }
    )


def removed_rows(submission: Submission, ids: set[uuid.UUID]) -> list[Location | Building]:
    """The premises and buildings among `ids` that are removed now."""
    found: list[Location | Building] = []
    for location in submission.locations:
        if location.id in ids and location.removed_at is not None:
            found.append(location)
        for building in location.buildings:
            if building.id in ids and building.removed_at is not None:
                found.append(building)
    return found


def flag_grade_decisions(
    db: Session, submission: Submission, removed: list[Location | Building]
) -> None:
    """An attention item naming each completed decision that read a grade of a removed
    premises, or of a removed building's premises: it may no longer hold."""
    by_location: dict[uuid.UUID, list[Location | Building]] = {}
    for record in removed:
        key = record.id if isinstance(record, Location) else record.location_id
        by_location.setdefault(key, []).append(record)
    if not by_location:
        return
    grades = {
        str(g.id): g.location_id
        for g in db.scalars(
            select(LocationGrade).where(
                LocationGrade.organisation_id == submission.organisation_id,
                LocationGrade.location_id.in_(list(by_location)),
            )
        )
    }
    if not grades:
        return
    items = list(submission.attention or [])
    for basis in db.scalars(
        select(DecisionBasis).where(
            DecisionBasis.organisation_id == submission.organisation_id,
            DecisionBasis.submission_id == submission.id,
            DecisionBasis.current.is_(True),
        )
    ):
        decision = DECISION_LABELS[DecisionKind(basis.decision)]
        for location_id, records in by_location.items():
            read = [
                r
                for r in basis.facts
                if r["subject_type"] == "location_grade"
                and grades.get(r["subject_id"]) == location_id
            ]
            if not read:
                continue
            for record in records:
                may_not_hold(
                    items,
                    basis,
                    f"{label(record)} was removed since {decision}:"
                    " the decision may no longer hold",
                    sorted({r["field"] for r in read}),
                    removed="premises" if isinstance(record, Location) else "building",
                )
    if items != (submission.attention or []):
        submission.attention = items
