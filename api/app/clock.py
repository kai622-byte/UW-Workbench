"""What day it is for an organisation (depth contract DP17).

Everything that decides behaviour by the date (windows, days to the effective date, the
hit ratio's 24 months, the outcome date check, the scheduled work, the brief) asks here.
On a review link an administrator may move "today" forward (`POST /api/clock`); it is
read only when the setting ALLOW_SET_DATE is on, and is never available at work.

Timestamps that record when something was written stay real time (`datetime.now(UTC)`).
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Organisation


def _organisation(db: Session, organisation: Organisation | uuid.UUID) -> Organisation:
    if isinstance(organisation, Organisation):
        return organisation
    return db.get_one(Organisation, organisation)


def zone(db: Session, organisation: Organisation | uuid.UUID) -> ZoneInfo:
    return ZoneInfo(_organisation(db, organisation).timezone)


def real_today(db: Session, organisation: Organisation | uuid.UUID) -> date:
    """The real date in the organisation's time zone."""
    return datetime.now(zone(db, organisation)).date()


def override(db: Session, organisation: Organisation | uuid.UUID) -> date | None:
    """The date an administrator set, when setting it is allowed here and the real date
    has not reached it. Today only moves forward: once real time passes a set date, the
    real date is today again, and a step or window never counts from a day gone by."""
    if not get_settings().allow_set_date:
        return None
    org = _organisation(db, organisation)
    day = org.today_override
    if day is None or day <= real_today(db, org):
        return None
    return day


def today(db: Session, organisation: Organisation | uuid.UUID) -> date:
    """The organisation's today: the date set on a review link while the real date has
    not reached it, else the real date."""
    return override(db, organisation) or real_today(db, organisation)


def now(db: Session, organisation: Organisation | uuid.UUID) -> datetime:
    """The organisation's now, in UTC: today's date at the present time of day."""
    org = _organisation(db, organisation)
    tz = zone(db, org)
    real = datetime.now(tz)
    day = override(db, org)
    if day is None:
        return real.astimezone(UTC)
    return real.replace(year=day.year, month=day.month, day=day.day).astimezone(UTC)
