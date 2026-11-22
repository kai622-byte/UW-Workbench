"""Working days between two dates (depth contract 15): Monday to Friday, no holidays."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from app.clearance import business_days

# 16 November 2026 is a Monday.
MONDAY = date(2026, 11, 16)


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        pytest.param(MONDAY, MONDAY + timedelta(days=7), 5, id="a week"),
        pytest.param(MONDAY, MONDAY + timedelta(days=4), 4, id="monday to friday"),
        pytest.param(
            MONDAY + timedelta(days=4), MONDAY + timedelta(days=7), 1, id="across a weekend"
        ),
        pytest.param(
            MONDAY + timedelta(days=3), MONDAY + timedelta(days=10), 5, id="thursday to thursday"
        ),
        pytest.param(MONDAY, MONDAY, 0, id="the same day"),
        pytest.param(
            MONDAY + timedelta(days=5), MONDAY + timedelta(days=7), 1, id="a saturday start"
        ),
        pytest.param(
            MONDAY + timedelta(days=5), MONDAY + timedelta(days=6), 0, id="saturday to sunday"
        ),
        pytest.param(
            MONDAY + timedelta(days=5), MONDAY + timedelta(days=12), 5, id="saturday to saturday"
        ),
        pytest.param(MONDAY, MONDAY + timedelta(days=6), 4, id="monday to sunday"),
        pytest.param(MONDAY, MONDAY + timedelta(days=7 * 52), 260, id="a year of weeks"),
        pytest.param(MONDAY + timedelta(days=7), MONDAY, 0, id="end before start"),
    ],
)
def test_between_counts_working_days_after_the_start(start: date, end: date, expected: int) -> None:
    assert business_days.between(start, end) == expected


def test_between_undoes_add() -> None:
    for offset in range(7):
        start = MONDAY + timedelta(days=offset)
        for count in range(15):
            assert business_days.between(start, business_days.add(start, count)) == count
