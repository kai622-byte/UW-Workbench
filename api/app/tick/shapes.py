"""What the routes of time and the brief answer, built from records."""

from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock
from app.auth.permissions import Permission, has_permission
from app.config import get_settings
from app.models import Brief, Event, Organisation, Submission, User
from app.tick.schemas import BriefItemOut, BriefOut, ClockOut, EventOut


def clock_out(db: Session, user: User) -> ClockOut:
    """The organisation's today, and whether this person may move it."""
    organisation = db.get_one(Organisation, user.organisation_id)
    return ClockOut(
        today=clock.today(db, organisation),
        real_today=clock.real_today(db, organisation),
        timezone=organisation.timezone,
        can_set=get_settings().allow_set_date
        and has_permission(user.role_keys, Permission.CLOCK_SET),
    )


def brief_out(db: Session, user: User, for_date: date, brief: Brief | None) -> BriefOut:
    """A person's brief for a day (None if not written), with their earlier dates."""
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
        standing=(brief.standing or {}) if brief else {},
    )


def own_brief(db: Session, user: User, for_date: date) -> Brief | None:
    """The person's own brief for the day, or None."""
    return db.scalar(select(Brief).where(Brief.user_id == user.id, Brief.for_date == for_date))


def submission_events(db: Session, user: User, submission: Submission) -> list[EventOut]:
    """The submission's event record, oldest first."""
    rows = db.scalars(
        select(Event)
        .where(Event.organisation_id == user.organisation_id, Event.submission_id == submission.id)
        .order_by(Event.occurred_at, Event.id)
    ).all()
    return [EventOut.model_validate(r, from_attributes=True) for r in rows]
