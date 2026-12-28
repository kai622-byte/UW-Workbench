"""The week every run stands in (`_stands_on` in conftest.py)."""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from app.models import ActivityEvent
from sqlalchemy import func, select
from sqlalchemy.orm import Session

OFFICE = ZoneInfo("America/New_York")


def _in_the_office(moment: str) -> datetime:
    return datetime.fromisoformat(moment).replace(tzinfo=OFFICE)


@pytest.mark.parametrize(
    ("real", "named", "stands"),
    [
        ("2026-12-31T20:00", "", "2026-12-17T20:00"),  # a Thursday
        ("2027-01-02T12:00", "", "2026-12-19T12:00"),  # a Saturday
        ("2027-01-03T23:30", "", "2026-12-20T23:30"),  # a Sunday, and in UTC already Monday
        ("2027-01-03T23:30", "2027-03-14T20:30", "2027-03-14T20:30"),  # a named moment
    ],
)
def test_the_weekday_and_the_time_of_day_stay_the_real_ones(
    stands_on: Callable[[float], datetime],
    monkeypatch: pytest.MonkeyPatch,
    real: str,
    named: str,
    stands: str,
) -> None:
    monkeypatch.setenv("TESTS_STAND_ON", named)
    assert stands_on(_in_the_office(real).timestamp()) == _in_the_office(stands)


def test_this_run_counts_from_one_start_and_its_clock_moves(
    stands_on: Callable[[float], datetime], db: Session
) -> None:
    start = stands_on(float(os.environ["TESTS_STARTED"]))
    seeded = db.scalar(select(func.max(ActivityEvent.occurred_at)))
    now = datetime.now(UTC)
    assert seeded is not None
    # The main process seeds before the workers start. A worker that counted from a start of
    # its own would find the seed's entries behind it.
    assert start < seeded < now < start + timedelta(days=1)
    time.sleep(0.001)
    assert datetime.now(UTC) > now
    zone = os.environ.get("TZ")  # apart: a failed comparison would print the whole environment
    assert zone != OFFICE.key, "the tool has moved the computer to the office's time zone"
