"""The response shapes of time and the brief: the clock, a person's brief, a file's events."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel

from app.enums import EventActor, EventKind, Line, Stage


class ClockOut(BaseModel):
    today: date
    real_today: date
    timezone: str
    # Whether "today" may be set here (a review link) and by this person.
    can_set: bool


class ClockIn(BaseModel):
    today: date


class BriefItemOut(BaseModel):
    kind: str
    text: str
    source: str | None = None
    submission_id: uuid.UUID | None = None
    reference: str | None = None
    insured: str | None = None
    version_id: uuid.UUID | None = None
    at: datetime | None = None
    # A follow-up ready to copy (depth contract 15, F9): which, and its step.
    follow_up_id: uuid.UUID | None = None
    step: int | None = None


class BriefOut(BaseModel):
    for_date: date
    # Empty until the tick has written it; an empty list is a brief with nothing in it.
    written: bool
    # Briefs are written Monday to Friday (DP16); on a weekend there is none to wait for.
    working_day: bool
    items: list[BriefItemOut]
    written_at: datetime | None
    opened_at: datetime | None
    # The person's earlier briefs, newest first, to open by date.
    earlier: list[date]
    # Where the person's files stood that day (depth contract 15, F2 to F4): `files`,
    # `counts`, and for a person who assigns `team`. Empty on a brief written before.
    standing: dict[str, Any]


class EventOut(BaseModel):
    id: uuid.UUID
    kind: EventKind
    occurred_at: datetime
    line: Line | None
    actor_type: EventActor
    actor_user_id: uuid.UUID | None
    stage_from: Stage | None
    stage_to: Stage | None
    subject_type: str | None
    subject_id: uuid.UUID | None
    measures: dict[str, Any]


class ChangedValue(BaseModel):
    field: str
    subject_id: uuid.UUID
    label: str
    was: str
    now: str
    by: str | None  # nobody when a document gave it


class OpenedOut(BaseModel):
    """What a file's underwriter now sees for the first time: the broker's answer, with how
    many documents it brought, unknown once its email was deleted; any other emails; and
    what somebody else changed after the hand-off."""

    replied: bool = False
    documents: int | None = None
    emails: int = 0
    email_documents: int = 0
    changed: list[ChangedValue] = []
