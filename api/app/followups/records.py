"""The one place a `follow_up` and its files are written (depth contract 15, F8 to F10).

Nothing in the database freezes a copied follow-up, so it is kept here: a follow-up not
yet copied may be written, written again or withdrawn; once copied it never changes, but
for one exception, a deleted email that took one of its files (`blank`), which blanks its
text and marks it removed, as `app.activity.redact` does for the log. Every other module
goes through these functions, and each refuses a follow-up that is copied or removed.

Writers take the organisation's follow-up lock first (`lock`): the tick, a copy and a
deleted email never write one person's follow-up to one contact at the same time, so two
ticks at once cannot both write the one follow-up the partial unique index allows.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session
from sqlalchemy.sql import ColumnElement

from app.followups.contact import Contact
from app.models import AskItem, FollowUp, FollowUpFile, Submission, User


class Frozen(RuntimeError):
    """A copied or removed follow-up was about to change: a bug, never a person's error."""


@dataclass
class Planned:
    """One file as a follow-up names it: the step and the ask items due."""

    submission: Submission
    step: int
    items: list[AskItem]


Signature = dict[str, tuple[int, tuple[str, ...]]]


def lock(db: Session, organisation_id: uuid.UUID) -> None:
    """The organisation's follow-up lock, held to the end of the transaction."""
    db.execute(select(func.pg_advisory_xact_lock(func.hashtext(f"follow-ups:{organisation_id}"))))


def _open(follow_up: FollowUp) -> None:
    if follow_up.copied_at is not None or follow_up.removed_at is not None:
        raise Frozen(f"follow-up {follow_up.id} is copied or removed and never changes")


def readable(org: uuid.UUID) -> ColumnElement[bool]:
    """A draft's text covers all its files, even if only one led to this request."""
    visible = select(Submission.id).where(Submission.organisation_id == org).correlate(None)
    files = (
        select(FollowUpFile.follow_up_id)
        .where(FollowUpFile.follow_up_id == FollowUp.id)
        .correlate(FollowUp)
    )
    hidden = files.where(
        (FollowUpFile.organisation_id != org) | FollowUpFile.submission_id.not_in(visible)
    )
    whole = ~hidden.exists() & (files.exists() | FollowUp.removed_at.is_not(None))
    return (FollowUp.organisation_id == org) & whole


def hidden_references(db: Session, user: User, ids: set[uuid.UUID]) -> set[uuid.UUID]:
    """Keep the copy on the visible file's timeline without exposing a shared draft."""
    if not ids or not db.info.get("case_restricted"):
        return set()
    visible = db.scalars(
        select(FollowUp.id).where(
            FollowUp.id.in_(ids),
            FollowUp.organisation_id == user.organisation_id,
            FollowUp.user_id == user.id,
            readable(user.organisation_id),
        )
    )
    return ids.difference(visible)


def files_of(db: Session, follow_up: FollowUp) -> list[FollowUpFile]:
    return list(
        db.scalars(
            select(FollowUpFile)
            .where(
                FollowUpFile.follow_up_id == follow_up.id,
                FollowUpFile.organisation_id == follow_up.organisation_id,
            )
            .order_by(FollowUpFile.id)
        )
    )


def signature_of(db: Session, follow_up: FollowUp) -> Signature:
    """What a follow-up names: for each file, its step and its items."""
    return {
        str(f.submission_id): (f.step, tuple(sorted(str(i) for i in f.items or [])))
        for f in files_of(db, follow_up)
    }


def signature(planned: list[Planned]) -> Signature:
    return {
        str(p.submission.id): (p.step, tuple(sorted(str(i.id) for i in p.items))) for p in planned
    }


def rows(follow_up: FollowUp, planned: list[Planned]) -> list[FollowUpFile]:
    """The files a follow-up names. Reading it leaves these rows outside the session."""
    return [
        FollowUpFile(
            organisation_id=follow_up.organisation_id,
            follow_up_id=follow_up.id,
            submission_id=p.submission.id,
            step=p.step,
            items=[str(i.id) for i in p.items],
        )
        for p in planned
    ]


def write(
    db: Session,
    organisation_id: uuid.UUID,
    user_id: uuid.UUID,
    contact: Contact,
    planned: list[Planned],
    body: str,
) -> FollowUp:
    follow_up = FollowUp(
        id=uuid.uuid4(),
        organisation_id=organisation_id,
        user_id=user_id,
        broker_id=contact.broker_id,
        office_id=contact.office_id,
        producer_id=contact.producer_id,
        body=body,
        written_at=datetime.now(UTC),
    )
    db.add(follow_up)
    db.flush()
    db.add_all(rows(follow_up, planned))
    db.flush()
    return follow_up


def rewrite(db: Session, follow_up: FollowUp, planned: list[Planned], body: str) -> None:
    """Write a follow-up not yet copied again, with what it should say now."""
    _open(follow_up)
    db.execute(delete(FollowUpFile).where(FollowUpFile.follow_up_id == follow_up.id))
    follow_up.body = body
    follow_up.written_at = datetime.now(UTC)
    db.add_all(rows(follow_up, planned))
    db.flush()


def withdraw(db: Session, follow_up: FollowUp) -> None:
    """Take away a follow-up not yet copied that nothing is due for any more. It was never
    copied, so it is no step for anything and leaves nothing to count."""
    _open(follow_up)
    db.execute(delete(FollowUpFile).where(FollowUpFile.follow_up_id == follow_up.id))
    db.delete(follow_up)
    db.flush()


def mark_copied(db: Session, follow_up: FollowUp, user_id: uuid.UUID, at: datetime) -> None:
    _open(follow_up)
    follow_up.copied_at = at
    follow_up.copied_by_user_id = user_id
    db.flush()


def blank(db: Session, follow_up: FollowUp) -> None:
    """A deleted email took a file a copied follow-up named: its text goes and it is
    marked removed. Its rows for the other files stay, so their steps still count; the
    deleted file's row goes with its submission."""
    if follow_up.copied_at is None:
        raise Frozen(f"follow-up {follow_up.id} is not copied: write it again instead")
    follow_up.body = ""
    if follow_up.removed_at is None:
        follow_up.removed_at = datetime.now(UTC)
    db.flush()
