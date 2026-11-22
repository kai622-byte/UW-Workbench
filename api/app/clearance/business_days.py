"""Business days: Monday to Friday, with no holiday calendar (the owner, 19 November 2026;
whole-path 10.1, A-P6). The one function a broker of record letter's rescission window
is worked out with."""

from __future__ import annotations

from datetime import date, timedelta


def add(day: date, count: int) -> date:
    """The day `count` business days after `day`. A letter received on a Thursday with
    five days is effective the next Thursday; one received on a Saturday, the Friday after.
    """
    if count < 0:
        raise ValueError("count must not be negative")
    while count:
        day += timedelta(days=1)
        if day.weekday() < 5:
            count -= 1
    return day
