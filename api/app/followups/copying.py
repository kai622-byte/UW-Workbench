"""Copying a follow-up (depth contract 15, routes; F10): the only thing the workbench
knows of one. Only the person it was written for copies it. What arrived since it was
written is ticked off first; if the items it names are no longer the ones due, it is
refused ("this follow-up has changed since it was written"), written again and given back
to be read again, as DP18 refuses an action on a changed file.

Marking writes `copied_at`, in the organisation's time, since every step and every week
counts from it, and on every file named an activity entry `draft.copied` (the event
`draft_copied`, with the follow-up and the step in its measures). There is no sent time.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import activity, clock
from app.followups import contact as contacts
from app.followups import numbers, records
from app.followups.job import due_now, ordinal, prepare
from app.models import FollowUp, User
from app.risk import ask

CHANGED = "this follow-up has changed since it was written"


class NotFound(LookupError):
    """No follow-up of this person's with that id."""


class Refused(ValueError):
    """Why the follow-up cannot be copied, in words for the person."""


class Changed(Exception):
    """The follow-up was written again (or withdrawn, when `follow_up` is None)."""

    def __init__(self, follow_up: FollowUp | None) -> None:
        super().__init__(CHANGED)
        self.follow_up = follow_up


def own(db: Session, user: User, follow_up_id: uuid.UUID, *, lock: bool = False) -> FollowUp:
    """The person's own follow-up; `NotFound` for anyone else's, as for another
    organisation's record."""
    query = select(FollowUp).where(
        FollowUp.id == follow_up_id,
        records.readable(user.organisation_id),
        FollowUp.organisation_id == user.organisation_id,
        FollowUp.user_id == user.id,
    )
    found = db.scalar(query.with_for_update() if lock else query)
    if found is None:
        raise NotFound(follow_up_id)
    return found


def copy(db: Session, user: User, follow_up_id: uuid.UUID, read: str | None = None) -> FollowUp:
    """Compare what the reader saw with the text prepared under the lock. With no
    text supplied, the reader has only seen the previously stored draft."""
    records.lock(db, user.organisation_id)
    follow_up = own(db, user, follow_up_id, lock=True)
    if follow_up.copied_at is not None:
        if read is not None and read != follow_up.body:
            raise Changed(follow_up)  # copied in another window, with a text not read here
        return follow_up  # copied already: once is all there is to know
    if follow_up.removed_at is not None:
        raise Refused("This follow-up was removed")
    seen = follow_up.body if read is None else read
    # Every file the text will cover, those that joined since it was written included.
    for covered in due_now(db, follow_up):
        ask.tick_off(db, covered.submission)
    settings = numbers.current(db, user.organisation_id)
    zone = clock.zone(db, user.organisation_id)
    today = clock.today(db, user.organisation_id)
    contact = contacts.of_follow_up(follow_up)
    _, current = prepare(db, user.organisation_id, user.id, contact, today, settings, zone)
    if current is None or current.body != seen:
        raise Changed(current)
    named = records.files_of(db, current)
    records.mark_copied(db, follow_up, user.id, clock.now(db, user.organisation_id))
    words = contacts.words(db, contact)
    count = len(named)
    for row in named:
        activity.record(
            db,
            organisation_id=user.organisation_id,
            action="draft.copied",
            subject_type="follow_up",
            subject_id=follow_up.id,
            submission_id=row.submission_id,
            summary=(
                f"The {ordinal(row.step)} follow-up to {words} copied, covering "
                f"{count} {'file' if count == 1 else 'files'}"
            ),
            user=user,
            details={
                "template": "follow_up",
                "follow_up_id": str(follow_up.id),
                "step": row.step,
                "files": count,
                "items": len(row.items or []),
            },
        )
    return follow_up
