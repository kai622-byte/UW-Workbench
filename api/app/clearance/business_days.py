"""Business days: Monday to Friday, with no holiday calendar (the owner, 19 November 2026;
whole-path 10.1, A-P6). The one module working days are counted by: a broker of record
letter's rescission window, and how long a file has stood (depth contract 15)."""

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


def between(start: date, end: date) -> int:
    """The business days after `start` up to and including `end`: the inverse of `add`,
    so `between(day, add(day, n)) == n`. Monday to the next Monday is five; Friday to
    Monday is one; a Saturday to the Monday after is one. Zero when `end` is not after
    `start`."""
    if end <= start:
        return 0
    weeks, rest = divmod((end - start).days, 7)
    count = weeks * 5
    day = start + timedelta(days=weeks * 7)
    for _ in range(rest):
        day += timedelta(days=1)
        if day.weekday() < 5:
            count += 1
    return count
