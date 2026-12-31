"""Which ask items are due for a follow-up, and at which step (depth contract 15, F7).

An open item falls due for its first follow-up `follow_up_days` after `asked_on`, and for
the next `follow_up_days` after the last copied follow-up naming it. A copied follow-up is
a `follow_up` whose `follow_up_file.items` name the item (a removed one included: its
copy still happened) or a copied `draft` of template `follow_up` that names it, whoever
wrote it. Neither falls due before the day after the date the broker was given, when the
file waits on the broker with one. After `follow_up_limit` copies none is due; once
`follow_up_days` have passed since the last, the item is unanswered.

Every step counts from the copy (F10): nothing is sent, so nothing else is known. A
prepared follow-up that was never copied is no step and brings no second one.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.enums import DraftTemplate, EventKind, WaitingParty
from app.followups import records
from app.followups.contact import Contact, follow_ups_at, submissions_at
from app.models import (
    AskItem,
    Draft,
    Event,
    FollowUp,
    FollowUpFile,
    Submission,
    TickSettings,
)


@dataclass
class ItemStep:
    """One open ask item: the days its follow-ups were copied, and what is due today."""

    item: AskItem
    copies: list[date] = field(default_factory=list)  # oldest first
    # The step it is due for today, or None.
    due: int | None = None
    # The day it falls due, or goes unanswered.
    since: date | None = None
    # Every follow-up allowed was copied, and the days to wait after the last have passed.
    unanswered: bool = False

    @property
    def last_copy(self) -> date | None:
        return self.copies[-1] if self.copies else None


@dataclass
class FileSteps:
    """A file's open ask items, with their steps."""

    submission: Submission
    items: list[ItemStep]

    @property
    def due(self) -> list[ItemStep]:
        return [i for i in self.items if i.due is not None]

    @property
    def step(self) -> int | None:
        """The file's step in a follow-up written today: the highest of its items'."""
        due = [i.due for i in self.items if i.due is not None]
        return max(due) if due else None

    @property
    def copied(self) -> int:
        """How many copied follow-ups name one of its items, at most."""
        return max((len(i.copies) for i in self.items), default=0)

    @property
    def last_copy(self) -> date | None:
        days = [i.last_copy for i in self.items if i.last_copy is not None]
        return max(days) if days else None

    @property
    def unanswered(self) -> bool:
        return any(i.unanswered for i in self.items)


def day_of(moment: datetime, zone: ZoneInfo) -> date:
    return moment.astimezone(zone).date()


def open_items(db: Session, submission_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[AskItem]]:
    found: dict[uuid.UUID, list[AskItem]] = defaultdict(list)
    if not submission_ids:
        return found
    for item in db.scalars(
        select(AskItem)
        .where(AskItem.submission_id.in_(submission_ids), AskItem.received_on.is_(None))
        .order_by(AskItem.created_at, AskItem.label)
    ):
        found[item.submission_id].append(item)
    return found


def copies(db: Session, submission_ids: list[uuid.UUID], zone: ZoneInfo) -> dict[str, list[date]]:
    """For each ask item id, the days of the copied follow-ups and follow-up drafts that
    name it, oldest first."""
    days: dict[str, list[date]] = defaultdict(list)
    if not submission_ids:
        return days
    named = db.execute(
        select(FollowUpFile.items, FollowUp.copied_at)
        .join(FollowUp, FollowUp.id == FollowUpFile.follow_up_id)
        .where(FollowUpFile.submission_id.in_(submission_ids), FollowUp.copied_at.is_not(None))
    ).all()
    drafted = db.execute(
        select(Draft.items, Draft.copied_at).where(
            Draft.submission_id.in_(submission_ids),
            Draft.template == DraftTemplate.FOLLOW_UP,
            Draft.copied_at.is_not(None),
        )
    ).all()
    for items, copied_at in [*named, *drafted]:
        if copied_at is None:
            continue
        for item_id in items or []:
            days[str(item_id)].append(day_of(copied_at, zone))
    for item_days in days.values():
        item_days.sort()
    return days


def _broker_date(submission: Submission) -> date | None:
    wait = submission.waiting
    if wait is not None and wait.party == WaitingParty.BROKER:
        return wait.due_on
    return None


def file_steps(
    db: Session,
    submissions: list[Submission],
    as_of: date,
    settings: TickSettings,
    zone: ZoneInfo,
) -> dict[uuid.UUID, FileSteps]:
    """Each file's open ask items with their steps on `as_of`."""
    ids = [s.id for s in submissions]
    items = open_items(db, ids)
    copied = copies(db, ids, zone)
    days = timedelta(days=settings.follow_up_days)
    out: dict[uuid.UUID, FileSteps] = {}
    for submission in submissions:
        broker_date = _broker_date(submission)
        steps: list[ItemStep] = []
        for item in items.get(submission.id, []):
            state = ItemStep(item, copies=copied.get(str(item.id), []))
            done = len(state.copies)
            start = state.last_copy if done else item.asked_on
            state.since = start + days if start else None
            passed = state.since is not None and as_of >= state.since
            if done >= settings.follow_up_limit:
                state.unanswered = passed
            elif passed and not (broker_date is not None and as_of <= broker_date):
                state.due = done + 1
                if broker_date and state.since and state.since <= broker_date:
                    state.since = broker_date + timedelta(days=1)
            steps.append(state)
        out[submission.id] = FileSteps(submission, steps)
    return out


def last_copy_to(
    db: Session, organisation_id: uuid.UUID, user_id: uuid.UUID, contact: Contact, zone: ZoneInfo
) -> date | None:
    """The day that underwriter last copied a follow-up to the contact: a `follow_up`, or
    a `draft` of template `follow_up` on any of the contact's files (F8)."""
    prepared = db.scalar(
        select(func.max(FollowUp.copied_at)).where(
            FollowUp.organisation_id == organisation_id,
            FollowUp.user_id == user_id,
            FollowUp.copied_at.is_not(None),
            follow_ups_at(contact),
        )
    )
    # Who copied a draft is in the event its copy wrote.
    drafted = db.scalar(
        select(func.max(Draft.copied_at))
        .join(Submission, Submission.id == Draft.submission_id)
        .join(
            Event,
            # By the draft's file first, which the event's index on submission serves.
            (Event.submission_id == Draft.submission_id)
            & (Event.organisation_id == organisation_id)
            & (Event.subject_id == Draft.id)
            & (Event.kind == EventKind.DRAFT_COPIED)
            & (Event.actor_user_id == user_id),
        )
        .where(
            Draft.organisation_id == organisation_id,
            Draft.template == DraftTemplate.FOLLOW_UP,
            Draft.copied_at.is_not(None),
            submissions_at(contact),
        )
    )
    moments = [m for m in (prepared, drafted) if m is not None]
    return day_of(max(moments), zone) if moments else None


def last_copied_at(db: Session, organisation_id: uuid.UUID, contact: Contact) -> datetime | None:
    """When a follow-up to the contact was last copied, by anyone: for the Drafts panel."""
    prepared = db.scalar(
        select(func.max(FollowUp.copied_at)).where(
            FollowUp.organisation_id == organisation_id,
            records.readable(organisation_id),
            FollowUp.copied_at.is_not(None),
            follow_ups_at(contact),
        )
    )
    drafted = db.scalar(
        select(func.max(Draft.copied_at))
        .join(Submission, Submission.id == Draft.submission_id)
        .where(
            Draft.organisation_id == organisation_id,
            Draft.template == DraftTemplate.FOLLOW_UP,
            Draft.copied_at.is_not(None),
            submissions_at(contact),
        )
    )
    moments = [m for m in (prepared, drafted) if m is not None]
    return max(moments) if moments else None
