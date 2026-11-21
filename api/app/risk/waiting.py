"""Who the file waits on, for what and by when (depth contract 4.2, `waiting_on`; work order
`m5d-risk`): `set_waiting_on` with a party, the thing and a date, or clearing it. It takes
the place of m2d-risk's two marks, "waiting on the broker" and "replied"; "Waiting on
broker" stays the queue's tab for party `broker`. A follow-up email from the broker still
ends a wait on the broker by itself (`app.intake.pipeline`). The workbench sends nothing:
the person asks in their own mail.
"""

from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session

from app import waiting
from app.enums import WaitingEndedBy, WaitingParty
from app.models import Submission, User

Refused = waiting.Refused

PARTY_WORDS = {
    WaitingParty.BROKER: "the broker",
    WaitingParty.UNDERWRITER: "the underwriter",
    WaitingParty.MANAGER: "the underwriting manager",
    WaitingParty.CONFIGURATION_OWNER: "the configuration owner",
    WaitingParty.OUTSIDE_SOURCE: "an outside source",
}


def set_waiting_on(
    db: Session,
    submission: Submission,
    user: User,
    party: WaitingParty,
    thing: str | None,
    due_on: date | None,
) -> None:
    """Say who the file waits on, for what and by when. A wait already open ends first,
    as the person's doing, so there is one at a time."""
    text = (thing or "").strip()
    if not text:
        raise Refused("Say what the file waits for")
    if submission.waiting is not None:
        waiting.end_waiting(
            db,
            submission,
            WaitingEndedBy.PERSON,
            user,
            summary="The wait was replaced by another",
            details={"replaced": True},
        )
    who = PARTY_WORDS[WaitingParty(party)]
    by = f", by {due_on.day} {due_on.strftime('%B %Y')}" if due_on else ""
    waiting.set_waiting(
        db,
        submission,
        WaitingParty(party),
        text,
        due_on,
        user,
        summary=f"Waiting on {who} for {text}{by}",
        details={"reason": text},
    )


def clear(db: Session, submission: Submission, user: User, note: str | None = None) -> None:
    """The file no longer waits: what it waited for came, or is no longer needed."""
    text = (note or "").strip() or None
    current = submission.waiting
    if current is None:
        raise Refused("The file is not waiting on anyone")
    who = PARTY_WORDS[WaitingParty(current.party)]
    waiting.end_waiting(
        db,
        submission,
        WaitingEndedBy.PERSON,
        user,
        summary=f"No longer waiting on {who}" + (f": {text}" if text else ""),
        details={"note": text},
    )


# The seed and earlier callers: waiting on the broker for a thing asked.
def mark_waiting(db: Session, submission: Submission, user: User, reason: str | None) -> None:
    set_waiting_on(db, submission, user, WaitingParty.BROKER, reason, None)
