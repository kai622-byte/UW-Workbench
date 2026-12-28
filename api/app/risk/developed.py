"""Losses developed and trended (exposure research 6.7, decisions E7 and E8; depth contract
DP13): the Loss runs topic's per-line tables, in both of its views. Each year also carries
its figures as reported (claims, open, paid, reserved, incurred), and each line the loss
grid's five-year total with the developed and trended losses added up, and the five years'
exposure as reported added up.

For each line and policy year of the loss grid: the year's incurred losses, as reported,
times the development factor for the year's age at its loss run's valuation date, times
the loss trend from the middle of the policy period to the effective date. Set against the
year's exposure, itself trended for a money measure, only when an `exposure_period` of the
line starts and ends within 31 days of the loss run's period. No proration.

In a year that several loss runs share, each claim is developed and trended from its own loss
run and the year is their sum, set against no figure per unit (plan section 14, point 78).

A year with no loss run, no valuation date or no factor says which is missing, and so does
one whose periods differ or whose exposure is unknown. The factors are the current load of
the pricing actuary's table, which the view names. Nothing here is a premium, nothing is
stored, and no rule or score reads it (design decision 6). The view as reported stays
"undeveloped, untrended".
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, Overflow, localcontext

from sqlalchemy.orm import Session

from app import measures
from app.enums import MEASURE_KINDS, ExposureMeasure, FactorKind, Line
from app.models import ExposurePeriod, FactorLoad, FactorRow, Loss, LossPeriod, Submission
from app.risk import factors
from app.risk.grid import Grid, PolicyYear, cell, loss_grid
from app.risk.schemas import (
    DevelopedCellOut,
    DevelopedExposureOut,
    DevelopedLineOut,
    DevelopedOut,
)
from app.schemas import LossGridCell

# Periods "agree" when each end is within this many days of the other's (decision E7).
AGREE_DAYS = 31
CENT = Decimal("0.01")
YEAR_DAYS = Decimal("365.25")

# The measure a line's losses are set against, by default, in order of preference (6.7).
DEFAULT_MEASURES: dict[Line, tuple[ExposureMeasure, ...]] = {
    Line.GENERAL_LIABILITY: (ExposureMeasure.SALES, ExposureMeasure.PAYROLL, ExposureMeasure.AREA),
    Line.WORKERS_COMPENSATION: (ExposureMeasure.PAYROLL, ExposureMeasure.EMPLOYEES),
    Line.COMMERCIAL_AUTO: (ExposureMeasure.POWER_UNITS,),
    Line.PROPERTY: (ExposureMeasure.INSURED_VALUE,),
    Line.EXCESS: (),  # excess shows none of its own
}


def scale_of(measure: ExposureMeasure) -> tuple[Decimal, str]:
    """The screen's scale (6.7): not a bureau's rating unit, and nothing is rated."""
    kind = MEASURE_KINDS[measure]
    words = measure.value.replace("_", " ")
    if kind == "money":
        return Decimal(1_000_000), f"per 1M of {words}"
    if measure == ExposureMeasure.EMPLOYEES:
        return Decimal(100), "per 100 employees"
    if kind == "area":
        return Decimal(1_000), "per 1,000 sq ft"
    if measure == ExposureMeasure.POWER_UNITS:
        return Decimal(1), "per power unit"
    return Decimal(1), f"per {words.rstrip('s')}"


@dataclass(frozen=True)
class Table:
    """The current factor load, by line."""

    load: FactorLoad | None
    development: dict[str, list[FactorRow]]
    loss_trend: dict[str, Decimal]
    exposure_trend: dict[tuple[str, str], Decimal]

    @classmethod
    def current(cls, db: Session, submission: Submission) -> Table:
        load = factors.current(db, submission.organisation_id)
        development: dict[str, list[FactorRow]] = {}
        loss_trend: dict[str, Decimal] = {}
        exposure_trend: dict[tuple[str, str], Decimal] = {}
        for row in factors.rows_of(db, load) if load else []:
            if row.kind == FactorKind.DEVELOPMENT:
                development.setdefault(str(row.line), []).append(row)
            elif row.kind == FactorKind.LOSS_TREND and row.annual_rate is not None:
                loss_trend[str(row.line)] = row.annual_rate
            elif row.annual_rate is not None and row.measure is not None:
                exposure_trend[(str(row.line), str(row.measure))] = row.annual_rate
        for rows in development.values():
            rows.sort(key=lambda r: r.maturity_months or 0)
        return cls(load, development, loss_trend, exposure_trend)


def months_between(start: date, end: date) -> int:
    """Whole months from `start` to `end`."""
    months = (end.year - start.year) * 12 + end.month - start.month
    return months - 1 if end.day < start.day else months


def factor_for(rows: list[FactorRow], age: int) -> tuple[Decimal, int] | None:
    """The development factor for an age in months: the row of the largest maturity not
    above it, or the youngest row for an age below every maturity. None with no rows."""
    if not rows:
        return None
    chosen = rows[0]
    for row in rows:
        if (row.maturity_months or 0) <= age:
            chosen = row
    assert chosen.factor is not None and chosen.maturity_months is not None
    return chosen.factor, chosen.maturity_months


def _middle(start: date, end: date) -> date:
    return start + timedelta(days=(end - start).days // 2)


def trend(rate: Decimal, start: date, end: date, effective: date) -> tuple[Decimal, Decimal]:
    """The trend multiplier from the middle of the period to `effective`, and the years."""
    years = (Decimal((effective - _middle(start, end)).days) / YEAR_DAYS).quantize(Decimal("0.01"))
    return (Decimal(1) + rate) ** years, years


def agree(a_start: date, a_end: date, b_start: date, b_end: date) -> bool:
    return abs((a_start - b_start).days) <= AGREE_DAYS and abs((a_end - b_end).days) <= AGREE_DAYS


def _run_of(claim: Loss, runs: list[LossPeriod]) -> LossPeriod:
    """The loss run a claim comes from: the one that starts on the day the claim's own policy
    period starts; else the last to begin of those that cover its date of loss. Where none
    covers the day, the last that began on or before it (a loss run may print its last day,
    not the day after), else the first of `runs`."""
    for run in runs:
        if run.period_start == claim.policy_period_start:
            return run
    day = claim.date_of_loss
    assert day is not None  # the grid places only dated claims in a year
    begun = [r for r in runs if r.period_start <= day]
    covering = [r for r in begun if day < r.period_end]
    return max(covering or begun, key=lambda r: r.period_start, default=runs[0])


def _runs_of(
    submission: Submission, line: Line, year: PolicyYear, claims: list[Loss]
) -> list[tuple[LossPeriod, list[Loss]]]:
    """The year's loss runs, each with its claims of the year, the one that covers most of the
    year first. Another counts when it covers more than AGREE_DAYS of the year or holds a claim."""

    def days(run: LossPeriod) -> int:
        return (min(run.period_end, year.end) - max(run.period_start, year.start)).days

    runs = [p for p in submission.loss_periods if Line(p.line) == line and days(p) > 0]
    if not runs:
        return []
    runs.sort(key=days, reverse=True)
    held: dict[LossPeriod, list[Loss]] = {run: [] for run in runs}
    for claim in claims:
        held[_run_of(claim, runs)].append(claim)
    main, *others = held.items()
    return [main, *((r, own) for r, own in others if own or days(r) > AGREE_DAYS)]


def _measure(
    submission: Submission, line: Line, chosen: str | None
) -> tuple[ExposureMeasure | None, list[str]]:
    """The measure to set the line's losses against, and those the line has years of."""
    held = sorted(
        {
            str(p.measure)
            for p in measures.present(submission.exposure_periods)
            if Line(p.line) == line
        }
    )
    if chosen and chosen in held:
        return ExposureMeasure(chosen), held
    for measure in DEFAULT_MEASURES.get(line, ()):
        if measure.value in held:
            return measure, held
    return (ExposureMeasure(held[0]) if held and line != Line.EXCESS else None), held


def _exposure(
    submission: Submission, line: Line, measure: ExposureMeasure, period: LossPeriod,
    table: Table, effective: date,
) -> tuple[DevelopedExposureOut | None, str | None]:  # fmt: skip
    """The year's exposure where its period agrees with the loss run's, trended for a
    money measure; else why there is none."""
    rows: list[ExposurePeriod] = [
        p
        for p in measures.present(submission.exposure_periods)
        if Line(p.line) == line and ExposureMeasure(p.measure) == measure
    ]
    match = next(
        (
            p
            for p in rows
            if agree(p.period_start, p.period_end, period.period_start, period.period_end)
        ),
        None,
    )
    if match is None:
        overlapping = any(
            p.period_start < period.period_end and period.period_start < p.period_end for p in rows
        )
        return None, "periods differ" if overlapping else "exposure unknown"
    kind = MEASURE_KINDS[measure]
    rate = table.exposure_trend.get((line.value, measure.value)) if kind == "money" else None
    trended = match.amount
    years = None
    if rate is not None:
        multiplier, years = trend(rate, match.period_start, match.period_end, effective)
        trended = (match.amount * multiplier).quantize(CENT)
    return (
        DevelopedExposureOut(
            measure=measure.value,
            kind=kind,
            period_start=match.period_start,
            period_end=match.period_end,
            amount=match.amount,
            stated_as=str(match.kind),
            trend_rate=rate,
            trend_years=years,
            trended=trended,
            as_reported=rate is None,
        ),
        None,
    )


def _of_run(
    year: PolicyYear,
    reported: LossGridCell,
    line: Line,
    period: LossPeriod,
    table: Table,
    effective: date,
) -> DevelopedCellOut:
    """The losses as reported, developed and trended from one loss run's own period and loss
    evaluation date."""
    out = _as_reported(year, reported, [])
    missing = out.missing  # the cell's own list: pydantic copied the one it was given
    out.period_start, out.period_end = period.period_start, period.period_end
    out.valuation_date = period.valuation_date
    if reported.state == "unknown" or reported.incurred is None:
        missing.append("incurred unknown")
    if period.valuation_date is None:
        missing.append("no valuation date")
    else:
        out.age_months = months_between(period.period_start, period.valuation_date)
        found = factor_for(table.development.get(line.value, []), out.age_months)
        if found is None:
            missing.append("no development factor")
        else:
            out.development_factor, out.factor_months = found
    rate = table.loss_trend.get(line.value)
    if rate is None:
        missing.append("no loss trend")
    else:
        out.trend_rate = rate
        multiplier, out.trend_years = trend(rate, period.period_start, period.period_end, effective)
        out.trend_factor = multiplier.quantize(Decimal("0.0001"))
    if (
        reported.incurred is not None
        and reported.state != "unknown"
        and out.development_factor is not None
        and out.trend_factor is not None
    ):
        # The trend as shown, so the figures on screen multiply out to the result.
        out.developed_trended = (
            reported.incurred * out.development_factor * out.trend_factor
        ).quantize(CENT)
    return out


def _cell(
    submission: Submission,
    grid: Grid,
    line: Line,
    year: PolicyYear,
    measure: ExposureMeasure | None,
    table: Table,
    effective: date,
) -> DevelopedCellOut:
    reported = grid.out.cells[line.value][str(year.label)]
    runs = _runs_of(submission, line, year, grid.claims[line.value, year.label])
    if reported.state == "no_loss_run" or not runs:
        return _as_reported(year, reported, ["no loss run"])
    period = runs[0][0]  # covers most of the year: its dates and exposure stand for the year
    out = _of_run(year, reported, line, period, table, effective)
    missing = out.missing
    if len(runs) > 1:
        newest_first = sorted(
            runs,
            key=lambda r: (r[0].valuation_date or date.min, r[0].period_start),
            reverse=True,
        )
        out.loss_runs = [
            _of_run(year, cell(True, own), line, run, table, effective) for run, own in newest_first
        ]
        # A claim that may fall in the year leaves it unknown, whatever the parts give.
        if reported.state == "known":
            out.developed_trended = _developed_total(out.loss_runs)
        undated = any(run.valuation_date is None for run, _ in runs)
        if undated and "no valuation date" not in missing:
            missing.append("no valuation date")
    if measure is None:
        if line != Line.EXCESS:  # excess sets its losses against none of its own
            missing.append("exposure unknown")
    else:
        exposure, why = _exposure(submission, line, measure, period, table, effective)
        out.exposure = exposure
        if why:
            missing.append(why)
        elif (
            exposure is not None
            and out.developed_trended is not None
            and exposure.trended
            and not out.loss_runs  # the exposure is one loss run's, the losses are several's
        ):
            scale, _ = scale_of(measure)
            out.per_unit = (out.developed_trended / exposure.trended * scale).quantize(CENT)
    return out


def _safe_cell(
    submission: Submission,
    grid: Grid,
    line: Line,
    year: PolicyYear,
    measure: ExposureMeasure | None,
    table: Table,
    effective: date,
) -> DevelopedCellOut:
    """One cell, worked out with room to spare; a figure too large to work out says so for
    that year alone, and the rest of the view stands."""
    try:
        with localcontext() as context:
            context.prec = 50
            return _cell(submission, grid, line, year, measure, table, effective)
    except (InvalidOperation, Overflow):
        reported = grid.out.cells[line.value][str(year.label)]
        return _as_reported(year, reported, ["could not be worked out: a figure is out of range"])


def _as_reported(year: PolicyYear, reported: LossGridCell, missing: list[str]) -> DevelopedCellOut:
    return DevelopedCellOut(
        year=year.label,
        count=reported.count,
        open=reported.open,
        paid=reported.paid,
        reserved=reported.reserved,
        incurred=reported.incurred,
        missing=missing,
    )


def _developed_total(cells: list[DevelopedCellOut]) -> Decimal | None:
    values = [c.developed_trended for c in cells]
    if any(v is None for v in values):
        return None
    try:
        with localcontext() as context:
            context.prec = 50
            return sum((v for v in values if v is not None), Decimal(0)).quantize(CENT)
    except (InvalidOperation, Overflow):
        return None


def _reported_exposure_total(cells: list[DevelopedCellOut]) -> Decimal | None:
    amounts = [c.exposure.amount if c.exposure else None for c in cells]
    if any(a is None for a in amounts):
        return None
    return sum((a for a in amounts if a is not None), Decimal(0))


def view(db: Session, submission: Submission, chosen: dict[str, str] | None = None) -> DevelopedOut:
    """The developed and trended view; `chosen` names a measure for a line."""
    table = Table.current(db, submission)
    grid = loss_grid(submission)
    load = table.load
    if grid is None or submission.effective_date is None:
        return DevelopedOut(
            load_number=load.number if load else None,
            load_synthetic=bool(load and load.synthetic),
            load_filename=load.filename if load else None,
            load_id=load.id if load else None,
            effective_date=None,
            years=[],
            lines=[],
        )
    effective = submission.effective_date
    lines = []
    for line in grid.out.lines:
        measure, held = _measure(submission, line, (chosen or {}).get(line.value))
        cells = [
            _safe_cell(submission, grid, line, y, measure, table, effective) for y in grid.years
        ]
        lines.append(
            DevelopedLineOut(
                line=line.value,
                measure=measure.value if measure else None,
                measures=held,
                scale=scale_of(measure)[1] if measure else None,
                cells=cells,
                total=grid.totals[line.value],
                developed_total=_developed_total(cells),
                reported_exposure_total=_reported_exposure_total(cells),
                exposure_years_known=sum(1 for c in cells if c.exposure is not None),
            )
        )
    return DevelopedOut(
        load_number=load.number if load else None,
        load_synthetic=bool(load and load.synthetic),
        load_filename=load.filename if load else None,
        load_id=load.id if load else None,
        effective_date=effective,
        years=[y.label for y in grid.years],
        lines=lines,
    )
