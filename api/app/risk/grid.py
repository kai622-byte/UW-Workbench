"""The loss grid: each line by policy year for the five policy years before the
effective date (contract sections 4.2 and 5, plan section 10).

A year a loss run covers and that had no claims is zero. A year no loss run covers is
"no loss run", never zero. A total that takes in a claim without a paid or reserved
amount is "unknown", and so is a year a claim with no date of loss or no line may fall
in. Excluded claims are listed in the claims table but left out of
every figure here.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from app.enums import Line, LossStatus
from app.models import Loss, Submission
from app.rules.values import periods_cover  # the one test of coverage the rules use
from app.schemas import LossGridCell, LossGridOut

YEARS = 5
CENT = Decimal("0.01")


def years_before(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year - years)
    except ValueError:  # 29 February
        return day.replace(year=day.year - years, day=28)


@dataclass(frozen=True)
class PolicyYear:
    """One policy year: from `start` up to, not including, `end`. Named by its first year."""

    start: date
    end: date

    @property
    def label(self) -> int:
        return self.start.year


def policy_years(effective: date) -> list[PolicyYear]:
    """The five policy years before `effective`, oldest first."""
    return [
        PolicyYear(years_before(effective, YEARS - i), years_before(effective, YEARS - i - 1))
        for i in range(YEARS)
    ]


def lines_shown(submission: Submission) -> list[Line]:
    """The requested lines, then any other line a loss run or a claim names."""
    order = list(Line)
    requested = [Line(x) for x in submission.lines]
    others = {p.line for p in submission.loss_periods} | {
        c.line for c in submission.losses if c.line is not None
    }
    extra = sorted((Line(x) for x in others if Line(x) not in requested), key=order.index)
    return sorted(requested, key=order.index) + extra


def _sum(values: list[Decimal | None]) -> Decimal | None:
    if any(v is None for v in values):
        return None
    return sum((v for v in values if v is not None), Decimal(0)).quantize(CENT)


def open_count(claims: list[Loss]) -> int | None:
    """The claims open or reopened; None when any claim's status is not stated."""
    if any(c.status is None for c in claims):
        return None
    return sum(1 for c in claims if c.status in (LossStatus.OPEN, LossStatus.REOPENED))


def cell(covered: bool, claims: list[Loss], uncertain: bool = False) -> LossGridCell:
    """One line in one policy year. `claims` are the counted claims that fall in it;
    `uncertain` when a claim with no date of loss or no line may fall in it too, so
    neither the count nor the amounts are known."""
    if covered and uncertain:
        return LossGridCell(
            count=None, open=None, paid=None, reserved=None, incurred=None, state="unknown"
        )
    if not covered:
        # Claims may be listed for a year no loss run covers (a claim added by hand, a
        # loss run that does not state its periods): they are counted, never totalled.
        return LossGridCell(
            count=len(claims) or None,
            open=open_count(claims) if claims else None,
            paid=None,
            reserved=None,
            incurred=None,
            state="no_loss_run",
        )
    paid = _sum([c.paid for c in claims])
    reserved = _sum([c.reserved for c in claims])
    incurred = _sum([c.incurred for c in claims])
    state: Literal["known", "unknown"] = (
        "known" if paid is not None and reserved is not None else "unknown"
    )
    return LossGridCell(
        count=len(claims),
        open=open_count(claims),
        paid=paid,
        reserved=reserved,
        incurred=incurred,
        state=state,
    )


@dataclass(frozen=True)
class Grid:
    out: LossGridOut
    years: list[PolicyYear]
    # Per line, the five-year total: None when a year has no loss run.
    totals: dict[str, LossGridCell]
    # The counted claims that fall in each year, by line and year.
    claims: dict[tuple[str, int], list[Loss]]
    # Counted claims the grid could not place: no date of loss, or no line.
    unplaced: list[Loss]
    # Counted claims dated outside the five years.
    outside: list[Loss]


def loss_grid(submission: Submission) -> Grid | None:
    """The grid, or None when the effective date is missing (there are no policy years)."""
    effective = submission.effective_date
    if effective is None:
        return None
    years = policy_years(effective)
    lines = lines_shown(submission)
    counted = [c for c in submission.losses if not c.excluded]
    unplaced = [c for c in counted if c.date_of_loss is None or c.line is None]
    first, last = years[0].start, years[-1].end
    outside = [
        c
        for c in counted
        if c.date_of_loss is not None and c.line is not None
        and not first <= c.date_of_loss < last
    ]  # fmt: skip
    cells: dict[str, dict[str, LossGridCell]] = {}
    totals: dict[str, LossGridCell] = {}
    placed: dict[tuple[str, int], list[Loss]] = {}

    def may_fall_in(claim: Loss, line: Line, start: date, end: date) -> bool:
        """A claim not placed for sure that could belong to `line` between the dates."""
        if claim.line is not None and claim.date_of_loss is not None:
            return False
        line_fits = claim.line is None or claim.line == line
        day_fits = claim.date_of_loss is None or start <= claim.date_of_loss < end
        return line_fits and day_fits

    for line in lines:
        periods = [
            (p.period_start, p.period_end) for p in submission.loss_periods if p.line == line
        ]
        row: dict[str, LossGridCell] = {}
        every_year = True
        in_line: list[Loss] = []
        for year in years:
            covered = periods_cover(periods, year.start, year.end)
            every_year = every_year and covered
            claims = [
                c
                for c in counted
                if c.line == line
                and c.date_of_loss is not None
                and year.start <= c.date_of_loss < year.end
            ]
            in_line += claims
            placed[line.value, year.label] = claims
            uncertain = any(may_fall_in(c, line, year.start, year.end) for c in unplaced)
            row[str(year.label)] = cell(covered, claims, uncertain)
        cells[line.value] = row
        uncertain = any(may_fall_in(c, line, first, last) for c in unplaced)
        totals[line.value] = cell(every_year, in_line, uncertain)
    out = LossGridOut(years=[y.label for y in years], lines=lines, cells=cells)
    return Grid(
        out=out, years=years, totals=totals, claims=placed, unplaced=unplaced, outside=outside
    )
