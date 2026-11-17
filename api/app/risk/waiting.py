"""Waiting on the broker (contract C14): a person marks a submission as waiting, with
what was asked for, and marks it as replied. A follow-up email from the broker also
clears the mark; intake does that (`app.intake.pipeline`). The workbench sends nothing
to the broker: the person asks in their own mail.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app import activity
from app.models import Submission, User


class Refused(ValueError):
    """Why the mark cannot be changed, in words for the person."""


def mark_waiting(db: Session, submission: Submission, user: User, reason: str | None) -> None:
    text = (reason or "").strip()
    if not text:
        raise Refused("Say what was asked of the broker")
    if submission.waiting_on_broker_since is not None:
        raise Refused("Already waiting on the broker")
    submission.waiting_on_broker_since = datetime.now(UTC)
    submission.waiting_reason = text
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="submission.waiting_on_broker",
        subject_type="submission",
        subject_id=submission.id,
        submission_id=submission.id,
        summary=f"Waiting on the broker: {text}",
        user=user,
        details={"reason": text},
    )


def mark_replied(db: Session, submission: Submission, user: User, note: str | None = None) -> None:
    if submission.waiting_on_broker_since is None:
        raise Refused("Not waiting on the broker")
    asked = submission.waiting_reason
    submission.waiting_on_broker_since = None
    submission.waiting_reason = None
    text = (note or "").strip() or None
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="submission.broker_replied",
        subject_type="submission",
        subject_id=submission.id,
        submission_id=submission.id,
        summary="The broker replied" + (f": {text}" if text else ""),
        user=user,
        details={"asked": asked, "note": text},
    )
