"""Who a submission waits on, for what and by when (depth contract 4.2, `waiting_on`).

The only writer of `waiting_on`. At most one row per submission is open. m2d-risk's
"waiting on the broker" (`app.risk.waiting`) and intake's follow-up email call these with
party `broker`; the fuller `set_waiting_on` action is the risk depth lane's.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy.orm import Session

from app import activity
from app.enums import ActorType, WaitingEndedBy, WaitingParty
from app.models import Submission, User, WaitingOn

# The activity actions, by whether the party is the broker (m2d-risk's words) or not.
STARTED = {True: "submission.waiting_on_broker", False: "submission.waiting_on"}
ENDED = {True: "submission.broker_replied", False: "submission.waiting_ended"}


class Refused(ValueError):
    """Why the wait cannot be changed, in words for the person."""


def current(submission: Submission) -> WaitingOn | None:
    return submission.waiting


def set_waiting(
    db: Session,
    submission: Submission,
    party: WaitingParty,
    thing: str | None,
    due_on: date | None,
    user: User | None,
    *,
    summary: str,
    details: dict[str, Any] | None = None,
    actor_label: str | None = None,
) -> WaitingOn:
    """Start waiting on `party` for `thing`, by `due_on`; logged as `user`'s doing or,
    with no user, the system's under `actor_label`. Refused while it already waits."""
    if submission.waiting is not None:
        raise Refused(
            "Already waiting on the broker"
            if submission.waiting.party == WaitingParty.BROKER
            else "Already waiting"
        )
    row = WaitingOn(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        party=party,
        thing=thing,
        due_on=due_on,
        since=datetime.now(UTC),
        set_by_user_id=user.id if user else None,
    )
    db.add(row)
    db.flush()
    db.expire(submission, ["waiting"])
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action=STARTED[party == WaitingParty.BROKER],
        subject_type="submission",
        subject_id=submission.id,
        submission_id=submission.id,
        summary=summary,
        user=user,
        actor_type=None if user else ActorType.SYSTEM,
        actor_label=None if user else (actor_label or "waiting"),
        details={
            "party": party.value,
            "due_on": due_on.isoformat() if due_on else None,
            **(details or {}),
        },
    )
    return row


def end_waiting(
    db: Session,
    submission: Submission,
    ended_by: WaitingEndedBy,
    user: User | None = None,
    *,
    summary: str,
    details: dict[str, Any] | None = None,
    actor_label: str | None = None,
) -> WaitingOn:
    """End the open wait. Refused when the submission waits on nobody."""
    row = submission.waiting
    if row is None:
        raise Refused("Not waiting on the broker")
    row.ended_at = datetime.now(UTC)
    row.ended_by = ended_by
    db.flush()
    db.expire(submission, ["waiting"])
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action=ENDED[row.party == WaitingParty.BROKER],
        subject_type="submission",
        subject_id=submission.id,
        submission_id=submission.id,
        summary=summary,
        user=user,
        actor_type=None if user else ActorType.SYSTEM,
        actor_label=None if user else (actor_label or "waiting"),
        details={
            "party": row.party.value,
            "ended_by": ended_by.value,
            "asked": row.thing,
            **(details or {}),
        },
    )
    return row
