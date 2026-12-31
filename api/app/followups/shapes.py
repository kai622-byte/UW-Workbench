"""What the follow-up routes answer (depth contract 15, routes)."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.followups import contact as contacts
from app.followups import job, numbers, records, switch
from app.followups.job import ordinal
from app.models import (
    ActivityEvent,
    AskItem,
    FollowUp,
    Organisation,
    Submission,
    TickSettings,
    User,
)
from app.risk import ask


class FollowUpItemOut(BaseModel):
    id: uuid.UUID
    label: str
    asked_on: date | None


class FollowUpFileOut(BaseModel):
    submission_id: uuid.UUID
    reference: str | None
    insured: str | None
    step: int
    step_words: str
    items: list[FollowUpItemOut]


class FollowUpOut(BaseModel):
    id: uuid.UUID
    contact: str
    written_for: str | None
    # Empty once a deleted email took one of its files (`removed`).
    body: str
    written_at: datetime
    copied_at: datetime | None
    copied_by: str | None
    removed: bool
    # The highest step among its files: 1 for a first follow-up.
    step: int
    files: list[FollowUpFileOut]


class FollowUpsOut(BaseModel):
    ready: list[FollowUpOut]
    copied: list[FollowUpOut]


class FileFollowUpOut(BaseModel):
    """For the Drafts panel of one file: its contact, the prepared follow-up that names
    it (only for the person it was written for), and when the last to the contact was
    copied."""

    contact: str | None
    follow_up: FollowUpOut | None
    last_copied_at: datetime | None
    held_until: date | None = None
    days_between: int | None = None


class TickSettingOut(BaseModel):
    key: str
    label: str
    help: str
    unit: str
    value: int
    default: int
    minimum: int
    maximum: int
    # One of the five that pace follow-ups and mark files: no effect while file status
    # and follow-ups are switched off (depth contract 18).
    switched: bool


class TickSettingsOut(BaseModel):
    settings: list[TickSettingOut]
    changed_by: str | None
    changed_at: datetime | None
    can_edit: bool
    # Whether file status and follow-ups are on (depth contract 18).
    standing_and_follow_ups: bool


class SwitchOut(BaseModel):
    """File status and follow-ups, for the top bar (depth contract 18)."""

    label: str
    on: bool
    # Whether this person may change it (`config:edit`).
    can_change: bool
    organisation: str


class SwitchIn(BaseModel):
    on: bool


class TickSettingsIn(BaseModel):
    follow_up_days: int | None = None
    broker_contact_days: int | None = None
    follow_up_limit: int | None = None
    quiet_days: int | None = None
    effective_soon_days: int | None = None
    quote_no_outcome_days: int | None = None
    brief_hour: int | None = None


def _name(db: Session, user_id: uuid.UUID | None) -> str | None:
    if user_id is None:
        return None
    user = db.get(User, user_id)
    return user.name if user else None


def ready_out(db: Session, follow_up: FollowUp) -> FollowUpOut | None:
    if follow_up.copied_at or follow_up.removed_at:
        return follow_up_out(db, follow_up)
    planned = job.due_now(db, follow_up)
    if not planned:
        return None
    return follow_up_out(db, follow_up, planned)


def follow_up_out(
    db: Session, follow_up: FollowUp, planned: list[records.Planned] | None = None
) -> FollowUpOut:
    files = records.rows(follow_up, planned) if planned else records.files_of(db, follow_up)
    ids = [uuid.UUID(str(i)) for f in files for i in f.items or []]
    items = (
        {
            i.id: i
            for i in db.scalars(
                select(AskItem).where(
                    AskItem.organisation_id == follow_up.organisation_id, AskItem.id.in_(ids)
                )
            )
        }
        if ids
        else {}
    )
    out_files = []
    for row in files:
        submission = db.get(Submission, row.submission_id)
        out_files.append(
            FollowUpFileOut(
                submission_id=row.submission_id,
                reference=submission.reference if submission else None,
                insured=submission.insured.legal_name
                if submission and submission.insured
                else None,
                step=row.step,
                step_words=ordinal(row.step),
                items=[
                    FollowUpItemOut(
                        id=item.id,
                        label=ask.words(submission, item) if planned and submission else item.label,
                        asked_on=item.asked_on,
                    )
                    for i in row.items or []
                    if (item := items.get(uuid.UUID(str(i)))) is not None
                    and item.submission_id == row.submission_id
                ],
            )
        )
    out_files.sort(key=lambda f: f.reference or "")
    contact = contacts.of_follow_up(follow_up)
    text = (
        job.body(db, db.get(User, follow_up.user_id), contact, planned)
        if planned
        else follow_up.body
    )
    return FollowUpOut(
        id=follow_up.id,
        contact=contacts.words(db, contact),
        written_for=_name(db, follow_up.user_id),
        body=text,
        written_at=follow_up.written_at,
        copied_at=follow_up.copied_at,
        copied_by=_name(db, follow_up.copied_by_user_id),
        removed=follow_up.removed_at is not None,
        step=max((f.step for f in files), default=1),
        files=out_files,
    )


def settings_out(db: Session, user: User, can_edit: bool) -> TickSettingsOut:
    settings: TickSettings = numbers.current(db, user.organisation_id)
    values = numbers.values(settings)
    # When the numbers last changed, from the log: the switch changes the same row.
    changed_at = db.scalar(
        select(ActivityEvent.occurred_at)
        .where(
            ActivityEvent.organisation_id == user.organisation_id,
            ActivityEvent.action == "tick.settings_changed",
        )
        .order_by(ActivityEvent.occurred_at.desc())
        .limit(1)
    )
    return TickSettingsOut(
        settings=[
            TickSettingOut(
                key=key,
                label=numbers.LABELS[key],
                help=numbers.HELP[key],
                unit=numbers.UNITS[key],
                value=values[key],
                default=default,
                minimum=numbers.BOUNDS[key][0],
                maximum=numbers.BOUNDS[key][1],
                switched=key in switch.NUMBERS_IT_SWITCHES,
            )
            for key, default in numbers.DEFAULTS.items()
        ],
        changed_by=_name(db, settings.changed_by_user_id),
        changed_at=changed_at if settings.changed_by_user_id is not None else None,
        can_edit=can_edit,
        standing_and_follow_ups=switch.is_on(db, user.organisation_id),
    )


def switch_out(db: Session, user: User, can_change: bool) -> SwitchOut:
    organisation = db.get(Organisation, user.organisation_id)
    return SwitchOut(
        label=switch.LABEL,
        on=switch.is_on(db, user.organisation_id),
        can_change=can_change,
        organisation=organisation.name if organisation else "",
    )
