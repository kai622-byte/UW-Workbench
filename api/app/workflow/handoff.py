"""Actions at the hand-off (contract section 3): add or remove an endorsement, with a
reason; hand off ready for rating; record indicated, quoted, bound, lost or withdrawn.

Asking for the recommendations to run again is part of adjusting the endorsements: the
same people, the same stage, and it keeps every change a person made.
"""

from __future__ import annotations

from datetime import date, time
from decimal import Decimal

from sqlalchemy.orm import Session

from app.auth.permissions import Permission
from app.enums import Line, OutcomeKind, Stage
from app.models import EndorsementSelection, Outcome, Submission, User
from app.workflow.core import Action
from app.workflow.ownership import after_hand_off, assigned_to_you

ADJUST_ENDORSEMENTS = Action(
    "adjust_endorsements",
    "Add or remove an endorsement, with a reason",
    Permission.HANDOFF_DECIDE,
    needs_person=True,
    refuse=assigned_to_you,
)


def _held_or_not_yours(submission: Submission, user: User) -> str | None:
    """Why the hand-off is refused: what clearance holds, before whose submission it is."""
    from app.clearance import holds  # a match, a flag or a lapse holds it

    return holds.reason(submission, user) or assigned_to_you(submission, user)


HAND_OFF = Action(
    "hand_off",
    "Hand off ready for rating",
    Permission.HANDOFF_DECIDE,
    needs_person=True,
    refuse=_held_or_not_yours,
)
RECORD_OUTCOME = Action(
    "record_outcome",
    "Record indicated, quoted, bound, lost or withdrawn",
    Permission.OUTCOME_RECORD,
    needs_person=True,
    refuse=after_hand_off,
)


def actions(submission: Submission) -> list[Action]:
    if submission.stage == Stage.IN_REVIEW:
        return [ADJUST_ENDORSEMENTS, HAND_OFF]
    if submission.stage == Stage.READY_FOR_RATING:
        return [RECORD_OUTCOME]
    return []


def adjust_endorsements(
    db: Session,
    submission: Submission,
    user: User,
    *,
    line: Line,
    code: str,
    selected: bool,
    reason: str | None,
) -> EndorsementSelection:
    from app.handoff import endorsements

    return endorsements.adjust(
        db, submission, user, line=line, code=code, selected=selected, reason=reason
    )


def hand_off(db: Session, submission: Submission, user: User, note: str | None = None) -> None:
    from app.handoff import handoff

    handoff.hand_off(db, submission, user, note)


def record_outcome(
    db: Session,
    submission: Submission,
    user: User,
    *,
    kind: OutcomeKind,
    occurred_on: date,
    occurred_at: time | None = None,
    premium: Decimal | None = None,
    line_premiums: dict[Line, Decimal] | None = None,
    note: str | None = None,
    today: date | None = None,
) -> list[Outcome]:
    from app.handoff import outcomes

    return outcomes.record(
        db,
        submission,
        user,
        kind=kind,
        occurred_on=occurred_on,
        occurred_at=occurred_at,
        premium=premium,
        line_premiums=line_premiums,
        note=note,
        today=today,
    )
