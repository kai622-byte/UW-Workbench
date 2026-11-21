"""Who the file waits on, for what and by when (depth contract 4.2, `waiting_on`; work order
`m5d-risk`): `set_waiting_on` with a party, the thing and a date, or clearing it. It takes
the place of m2d-risk's two marks, "waiting on the broker" and "replied"; "Waiting on
broker" stays the queue's tab for party `broker`. A follow-up email from the broker still
ends a wait on the broker by itself (`app.intake.pipeline`). The workbench sends nothing:
the person asks in their own mail.
"""

from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock, waiting
from app.enums import RoleKey, WaitingEndedBy, WaitingParty
from app.models import Role, Submission, User

Refused = waiting.Refused

# A party that is a role is named by its role's title, which is data (AGENTS.md, API).
_PARTY_ROLES = {
    WaitingParty.UNDERWRITER: RoleKey.UNDERWRITER,
    WaitingParty.MANAGER: RoleKey.UNDERWRITING_MANAGER,
    WaitingParty.CONFIGURATION_OWNER: RoleKey.CONFIGURATION_OWNER,
}
_OTHER_WORDS = {WaitingParty.BROKER: "the broker", WaitingParty.OUTSIDE_SOURCE: "an outside source"}


def party_words(db: Session, organisation_id: uuid.UUID, party: WaitingParty | str) -> str:
    """Who a party is, in words: the broker, an outside source, or a role's own title."""
    party = WaitingParty(party)
    if party in _OTHER_WORDS:
        return _OTHER_WORDS[party]
    title = db.scalar(
        select(Role.name).where(
            Role.organisation_id == organisation_id, Role.key == _PARTY_ROLES[party]
        )
    )
    return f"the {title.lower()}" if title else party.value.replace("_", " ")


def parties(db: Session, organisation_id: uuid.UUID) -> list[dict[str, str]]:
    return [{"value": p.value, "label": party_words(db, organisation_id, p)} for p in WaitingParty]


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
    if due_on is not None and due_on < clock.today(db, submission.organisation_id):
        raise Refused("The date it is due by has passed: give a later one")
    if submission.waiting is not None:
        waiting.end_waiting(
            db,
            submission,
            WaitingEndedBy.PERSON,
            user,
            summary="The wait was replaced by another",
            details={"replaced": True},
        )
    who = party_words(db, submission.organisation_id, party)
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
    who = party_words(db, submission.organisation_id, current.party)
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
