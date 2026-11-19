"""Waiting on the broker (contract C14): a person marks a submission as waiting, with
what was asked for, and marks it as replied. A follow-up email from the broker also
clears the mark; intake does that (`app.intake.pipeline`). The workbench sends nothing
to the broker: the person asks in their own mail.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app import waiting
from app.enums import WaitingEndedBy, WaitingParty
from app.models import Submission, User

Refused = waiting.Refused


def mark_waiting(db: Session, submission: Submission, user: User, reason: str | None) -> None:
    text = (reason or "").strip()
    if not text:
        raise Refused("Say what was asked of the broker")
    waiting.set_waiting(
        db,
        submission,
        WaitingParty.BROKER,
        text,
        None,
        user,
        summary=f"Waiting on the broker: {text}",
        details={"reason": text},
    )


def mark_replied(db: Session, submission: Submission, user: User, note: str | None = None) -> None:
    text = (note or "").strip() or None
    waiting.end_waiting(
        db,
        submission,
        WaitingEndedBy.PERSON,
        user,
        summary="The broker replied" + (f": {text}" if text else ""),
        details={"note": text},
    )
