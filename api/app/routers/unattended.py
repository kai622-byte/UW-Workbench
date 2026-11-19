"""Time and the brief (depth contract, Part 1): the settable date on a review link, each
person's brief, a person opening a file, and a file's events.

The brief is a person's own: there is no route to read another's. The events are for
tests and the owner until the portfolio's depth lane builds the operations views.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select

from app import activity, clock, events, tick
from app.auth.deps import CurrentUser, DbSession, require
from app.auth.permissions import Permission, has_permission
from app.config import get_settings
from app.enums import EventActor, EventKind, Line, Stage
from app.models import Brief, Event, Organisation, User
from app.routers.submissions import get_submission_or_404

router = APIRouter(tags=["unattended"])

# Moving "today" runs the tick for each day passed; a long jump is refused.
MOST_DAYS = 60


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


def _clock(db: DbSession, user: User) -> ClockOut:
    organisation = db.get_one(Organisation, user.organisation_id)
    return ClockOut(
        today=clock.today(db, organisation),
        real_today=clock.real_today(db, organisation),
        timezone=organisation.timezone,
        can_set=get_settings().allow_set_date
        and has_permission(user.role_keys, Permission.CLOCK_SET),
    )


@router.get("/clock")
def read_clock(db: DbSession, user: CurrentUser) -> ClockOut:
    """The organisation's today, and whether this person may move it."""
    return _clock(db, user)


@router.post("/clock")
def set_clock(
    db: DbSession,
    user: Annotated[User, Depends(require(Permission.CLOCK_SET))],
    body: ClockIn,
) -> ClockOut:
    """Move "today" forward on a review link (DP17), then run the scheduled work for each
    day passed. Refused where setting the date is off, which is everywhere but a link."""
    if not get_settings().allow_set_date:
        raise HTTPException(status.HTTP_409_CONFLICT, "Setting the date is not available here")
    organisation = db.get_one(Organisation, user.organisation_id)
    before = clock.today(db, organisation)
    if body.today <= before:
        raise HTTPException(status.HTTP_409_CONFLICT, "Today can only move forward")
    if (body.today - before).days > MOST_DAYS:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Move today forward at most {MOST_DAYS} days at a time"
        )
    organisation.today_override = body.today
    activity.record(
        db,
        organisation_id=organisation.id,
        action="clock.set",
        subject_type="organisation",
        subject_id=organisation.id,
        summary=f"Moved today from {before.isoformat()} to {body.today.isoformat()}",
        user=user,
        details={"from": before.isoformat(), "to": body.today.isoformat()},
    )
    db.commit()
    day = before
    while day < body.today:
        day += timedelta(days=1)
        tick.run(db, organisation, day)
    return _clock(db, user)


def _brief_out(db: DbSession, user: User, for_date: date, brief: Brief | None) -> BriefOut:
    earlier = db.scalars(
        select(Brief.for_date)
        .where(Brief.user_id == user.id, Brief.for_date < for_date)
        .order_by(Brief.for_date.desc())
        .limit(30)
    ).all()
    return BriefOut(
        for_date=for_date,
        written=brief is not None,
        working_day=for_date.weekday() < 5,
        items=[BriefItemOut.model_validate(i) for i in (brief.items if brief else [])],
        written_at=brief.written_at if brief else None,
        opened_at=brief.opened_at if brief else None,
        earlier=list(earlier),
    )


def _own(db: DbSession, user: User, for_date: date) -> Brief | None:
    return db.scalar(select(Brief).where(Brief.user_id == user.id, Brief.for_date == for_date))


@router.get("/brief")
def todays_brief(db: DbSession, user: CurrentUser) -> BriefOut:
    """Your brief for today, once the scheduled work has written it."""
    today = clock.today(db, user.organisation_id)
    return _brief_out(db, user, today, _own(db, user, today))


@router.get("/brief/{for_date}")
def brief_on(db: DbSession, user: CurrentUser, for_date: date) -> BriefOut:
    """Your brief for another day."""
    brief = _own(db, user, for_date)
    if brief is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No brief for that day")
    return _brief_out(db, user, for_date, brief)


@router.post("/brief/{for_date}/opened")
def brief_opened(db: DbSession, user: CurrentUser, for_date: date) -> BriefOut:
    """Mark your brief as read: the menu's dot goes. Not an activity entry."""
    brief = _own(db, user, for_date)
    if brief is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No brief for that day")
    if brief.opened_at is None:
        brief.opened_at = datetime.now(UTC)
    return _brief_out(db, user, for_date, brief)


@router.post("/submissions/{submission_id}/opened", status_code=status.HTTP_204_NO_CONTENT)
def file_opened(
    db: DbSession,
    user: Annotated[User, Depends(require(Permission.SUBMISSION_READ))],
    submission_id: uuid.UUID,
) -> None:
    """A person opened this submission file (DP4): an event, and nothing in the activity
    log. Called once per opening, not on each refetch. The file's version does not move."""
    submission = get_submission_or_404(db, user, submission_id)
    events.file_opened(
        db,
        organisation_id=user.organisation_id,
        submission_id=submission.id,
        user_id=user.id,
    )


@router.get("/submissions/{submission_id}/events")
def submission_events(
    db: DbSession,
    user: Annotated[User, Depends(require(Permission.OPERATIONS_READ))],
    submission_id: uuid.UUID,
) -> list[EventOut]:
    """The submission's event record, oldest first."""
    submission = get_submission_or_404(db, user, submission_id)
    rows = db.scalars(
        select(Event)
        .where(Event.organisation_id == user.organisation_id, Event.submission_id == submission.id)
        .order_by(Event.occurred_at, Event.id)
    ).all()
    return [EventOut.model_validate(r, from_attributes=True) for r in rows]
