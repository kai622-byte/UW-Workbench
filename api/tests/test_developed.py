"""Losses developed and trended (exposure research 6.7, decisions E7 and E8)."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from app.enums import ExposurePeriodKind, Line, LossStatus, RoleKey, Stage
from app.models import (
    Broker,
    ExposurePeriod,
    FactorRow,
    Insured,
    Loss,
    LossPeriod,
    Submission,
    User,
)
from app.risk import developed, factors
from app.risk.grid import loss_grid
from app.risk.schemas import DevelopedCellOut, DevelopedOut
from sqlalchemy import select
from sqlalchemy.orm import Session

EFFECTIVE = date(2027, 1, 1)
FACTORS = (
    b"line,kind,maturity_months,measure,factor,annual_rate\n"
    b"general_liability,development,12,,2.0,\n"
    b"general_liability,development,24,,1.5,\n"
    b"general_liability,development,36,,1.2,\n"
    b"general_liability,loss_trend,,,,0.05\n"
    b"general_liability,exposure_trend,,sales,,0.03\n"
)


def _rows(*maturities: tuple[int, str]) -> list[FactorRow]:
    return [
        FactorRow(kind="development", maturity_months=m, factor=Decimal(f)) for m, f in maturities
    ]


@pytest.mark.parametrize(
    ("age", "factor", "months"),
    [(6, "2.0", 12), (12, "2.0", 12), (18, "2.0", 12), (24, "1.5", 24), (40, "1.2", 36)],
)
def test_the_factor_for_the_years_age(age: int, factor: str, months: int) -> None:
    rows = _rows((12, "2.0"), (24, "1.5"), (36, "1.2"))
    assert developed.factor_for(rows, age) == (Decimal(factor), months)


def test_no_rows_no_factor() -> None:
    assert developed.factor_for([], 18) is None


def test_periods_agree_within_31_days_and_not_32() -> None:
    start, end = date(2024, 1, 1), date(2025, 1, 1)
    assert developed.agree(date(2024, 2, 1), date(2025, 2, 1), start, end)  # 31 days
    assert not developed.agree(date(2024, 2, 2), date(2025, 1, 1), start, end)  # 32 days


def test_months_between() -> None:
    assert developed.months_between(date(2024, 1, 1), date(2025, 7, 1)) == 18
    assert developed.months_between(date(2024, 1, 15), date(2025, 7, 14)) == 17


# -- the view on a submission ----------------------------------------------------------------


def _submission(db: Session) -> Submission:
    broker = db.scalars(select(Broker).order_by(Broker.name).limit(1)).one()
    insured = Insured(
        organisation_id=broker.organisation_id,
        legal_name=f"Developed test {uuid.uuid4().hex[:6]} LLC",
        sic_code="1711",
        state="TX",
    )
    db.add(insured)
    db.flush()
    s = Submission(
        organisation_id=broker.organisation_id,
        reference=f"T-{uuid.uuid4().hex[:8]}",
        insured_id=insured.id,
        broker_id=broker.id,
        lines=["general_liability"],
        effective_date=EFFECTIVE,
        stage=Stage.IN_REVIEW,
        received_at=datetime(2026, 11, 1, tzinfo=UTC),
        requested_coverage={},
    )
    db.add(s)
    db.flush()
    return s


def _year(db: Session, s: Submission, valued: date | None, exposure_start: date | None) -> None:
    org = s.organisation_id
    db.add(
        LossPeriod(
            organisation_id=org, submission_id=s.id, line=Line.GENERAL_LIABILITY,
            period_start=date(2024, 1, 1), period_end=date(2025, 1, 1), valuation_date=valued,
        )
    )  # fmt: skip
    db.add(
        Loss(
            id=uuid.uuid4(), organisation_id=org, submission_id=s.id, line=Line.GENERAL_LIABILITY,
            claim_number="C-1", date_of_loss=date(2024, 6, 1), paid=Decimal(4000),
            reserved=Decimal(6000),
        )
    )  # fmt: skip
    if exposure_start is not None:
        db.add(
            ExposurePeriod(
                organisation_id=org, submission_id=s.id, line=Line.GENERAL_LIABILITY,
                measure="sales", period_start=exposure_start, period_end=date(2025, 1, 1),
                amount=Decimal(2_000_000), kind=ExposurePeriodKind.AUDITED,
            )
        )  # fmt: skip
    db.flush()
    db.expire(s)


@pytest.fixture
def loaded(db: Session, person: Callable[[RoleKey], User]) -> None:
    actuary = person(RoleKey.PRICING_ACTUARY)
    factors.load(db, actuary.organisation_id, FACTORS, "test.csv", note=None, synthetic=False,
                 user=actuary)  # fmt: skip


def _cell(db: Session, s: Submission) -> DevelopedCellOut:
    view = developed.view(db, s)
    line = next(x for x in view.lines if x.line == "general_liability")
    return next(c for c in line.cells if c.year == 2024)


def test_a_year_developed_trended_and_set_against_its_exposure(db: Session, loaded: None) -> None:
    s = _submission(db)
    _year(db, s, date(2025, 7, 1), date(2024, 1, 31))  # 30 days apart: they agree
    cell = _cell(db, s)
    assert cell.missing == []
    assert cell.incurred == Decimal("10000.00")  # as reported
    assert (cell.paid, cell.reserved) == (Decimal("4000.00"), Decimal("6000.00"))
    assert cell.count == 1 and cell.open is None  # the claim's status is not stated
    assert cell.age_months == 18 and cell.development_factor == Decimal("2.0")
    multiplier, years = developed.trend(
        Decimal("0.05"), date(2024, 1, 1), date(2025, 1, 1), EFFECTIVE
    )
    assert years == Decimal("2.50")
    assert cell.developed_trended == (
        Decimal(10000) * 2 * multiplier.quantize(Decimal("0.0001"))
    ).quantize(Decimal("0.01"))
    assert cell.exposure is not None and cell.exposure.trend_rate == Decimal("0.03")
    assert cell.exposure.trended > cell.exposure.amount
    assert cell.per_unit == (
        Decimal(cell.developed_trended or 0) / cell.exposure.trended * 1_000_000
    ).quantize(Decimal("0.01"))
    # The first view is unchanged: undeveloped, untrended.
    grid = loss_grid(s)
    assert grid is not None and grid.out.cells["general_liability"]["2024"].incurred == Decimal(
        "10000.00"
    )


def test_periods_32_days_apart_give_no_rate(db: Session, loaded: None) -> None:
    s = _submission(db)
    _year(db, s, date(2025, 7, 1), date(2024, 2, 2))
    cell = _cell(db, s)
    assert "periods differ" in cell.missing
    assert cell.per_unit is None and cell.developed_trended is not None


def test_a_missing_valuation_date_factor_or_exposure_each_says_so(
    db: Session, person: Callable[[RoleKey], User]
) -> None:
    actuary = person(RoleKey.PRICING_ACTUARY)
    # A current load with nothing for general liability.
    factors.load(
        db, actuary.organisation_id,
        b"line,kind,maturity_months,measure,factor,annual_rate\nproperty,development,12,,1.1,\n",
        "property-only.csv", note=None, synthetic=False, user=actuary,
    )  # fmt: skip
    s = _submission(db)
    _year(db, s, None, None)
    cell = _cell(db, s)
    # No valuation date, no loss trend for the line, no exposure.
    assert "no valuation date" in cell.missing
    assert "no loss trend" in cell.missing
    assert cell.developed_trended is None
    line = developed.view(db, s).lines[0]
    assert line.measure is None  # no earlier year of any measure: nothing to set it against
    no_run = next(c for c in line.cells if c.year == 2022)
    assert no_run.missing == ["no loss run"]


def test_no_development_factor_for_the_line(db: Session, loaded: None) -> None:
    s = _submission(db)
    s.lines = ["general_liability", "property"]
    _year(db, s, date(2025, 7, 1), None)
    db.add(
        LossPeriod(
            organisation_id=s.organisation_id, submission_id=s.id, line=Line.PROPERTY,
            period_start=date(2024, 1, 1), period_end=date(2025, 1, 1),
            valuation_date=date(2025, 7, 1),
        )
    )  # fmt: skip
    db.flush()
    db.expire(s)
    view = developed.view(db, s)
    prop = next(x for x in view.lines if x.line == "property")
    cell = next(c for c in prop.cells if c.year == 2024)
    assert "no development factor" in cell.missing and "no loss trend" in cell.missing
    gl = next(c for c in _line_cells(view, "general_liability") if c.year == 2024)
    assert "exposure unknown" in gl.missing


def _line_cells(view: DevelopedOut, line: str) -> list[DevelopedCellOut]:
    return next(x for x in view.lines if x.line == line).cells


def test_the_five_year_total_of_a_line(db: Session, loaded: None) -> None:
    s = _submission(db)
    org = s.organisation_id
    db.add(
        LossPeriod(
            organisation_id=org, submission_id=s.id, line=Line.GENERAL_LIABILITY,
            period_start=date(2022, 1, 1), period_end=date(2027, 1, 1),
            valuation_date=date(2026, 7, 1),
        )
    )  # fmt: skip
    for day, paid, status in ((date(2023, 3, 1), 1000, "closed"), (date(2025, 9, 1), 2500, "open")):
        db.add(
            Loss(
                id=uuid.uuid4(), organisation_id=org, submission_id=s.id,
                line=Line.GENERAL_LIABILITY, claim_number=f"C-{day.year}", date_of_loss=day,
                paid=Decimal(paid), reserved=Decimal(500), status=status,
            )
        )  # fmt: skip
    db.flush()
    db.expire(s)
    line = developed.view(db, s).lines[0]
    total = line.total
    assert (total.count, total.open, total.state) == (2, 1, "known")
    assert (total.paid, total.reserved, total.incurred) == (
        Decimal("3500.00"), Decimal("1000.00"), Decimal("4500.00"),
    )  # fmt: skip
    years = [c.developed_trended for c in line.cells]
    assert all(v is not None for v in years)
    assert line.developed_total == sum((v for v in years if v is not None), Decimal(0))


def test_a_total_with_a_year_no_loss_run_covers_is_unknown(db: Session, loaded: None) -> None:
    s = _submission(db)
    _year(db, s, date(2025, 7, 1), None)
    line = developed.view(db, s).lines[0]
    assert line.total.state == "no_loss_run" and line.total.incurred is None
    assert line.developed_total is None


def _five_years_of_exposure(db: Session, s: Submission, missing: int | None = None) -> None:
    """A loss run for each of the five policy years, and sales and payroll for each year but
    `missing`: sales 1M, 2M, 3M, 4M, 5M and payroll 10, 20, 30, 40, 50 from 2022."""
    org = s.organisation_id
    for i, year in enumerate(range(2022, 2027), start=1):
        db.add(
            LossPeriod(
                organisation_id=org, submission_id=s.id, line=Line.GENERAL_LIABILITY,
                period_start=date(year, 1, 1), period_end=date(year + 1, 1, 1),
                valuation_date=date(2026, 7, 1),
            )
        )  # fmt: skip
        if year == missing:
            continue
        for measure, amount in (("sales", 1_000_000 * i), ("payroll", 10 * i)):
            db.add(
                ExposurePeriod(
                    organisation_id=org, submission_id=s.id, line=Line.GENERAL_LIABILITY,
                    measure=measure, period_start=date(year, 1, 1),
                    period_end=date(year + 1, 1, 1), amount=Decimal(amount),
                    kind=ExposurePeriodKind.AUDITED,
                )
            )  # fmt: skip
    db.flush()
    db.expire(s)


def test_the_five_years_exposure_as_reported_is_added_up(db: Session, loaded: None) -> None:
    s = _submission(db)
    _five_years_of_exposure(db, s)
    line = developed.view(db, s).lines[0]
    assert line.measure == "sales"
    assert line.exposure_years_known == 5
    # As reported: the amounts as given, not the trended figures the developed view shows.
    assert line.reported_exposure_total == Decimal("15000000.00")
    assert all(c.exposure and c.exposure.trended > c.exposure.amount for c in line.cells)


def test_the_exposure_total_follows_the_chosen_measure(db: Session, loaded: None) -> None:
    s = _submission(db)
    _five_years_of_exposure(db, s)
    line = developed.view(db, s, {"general_liability": "payroll"}).lines[0]
    assert line.measure == "payroll"
    assert line.reported_exposure_total == Decimal("150.00")


def test_an_exposure_total_missing_a_year_is_unknown_and_counts_the_years_known(
    db: Session, loaded: None
) -> None:
    s = _submission(db)
    _five_years_of_exposure(db, s, missing=2024)
    line = developed.view(db, s).lines[0]
    assert line.reported_exposure_total is None  # never the sum of the four years known
    assert line.exposure_years_known == 4


def test_an_exposure_total_over_a_year_no_loss_run_covers_is_unknown(
    db: Session, loaded: None
) -> None:
    s = _submission(db)
    _year(db, s, date(2025, 7, 1), date(2024, 1, 1))
    line = developed.view(db, s).lines[0]
    assert line.reported_exposure_total is None
    assert line.exposure_years_known == 1


def test_a_factor_file_out_of_range_names_its_rows() -> None:
    bad = (
        b"line,kind,maturity_months,measure,factor,annual_rate\n"
        b"general_liability,development,12,,1e30,\n"
        b"general_liability,development,\xc2\xb2,,1.5,\n"
        b"general_liability,development,24,,0.00004,\n"
        b"general_liability,loss_trend,,,,-0.99995\n"
    )
    with pytest.raises(factors.LoadRefused) as refused:
        factors.parse(bad)
    assert len(refused.value.problems) == 4


# -- a policy year that more than one loss run covers ----------------------------------------
#
# The policy starts on January 1, 2027. The factors are 3.15 at 12 months and 1.92 at 24, and
# the loss trend is 6% a year. Every claim is 100,000 paid. A claim is developed by the factor
# for its loss run's age, from the run's start to its loss evaluation date, and trended from
# the middle of the run's own period to January 1, 2027.

NEW_YEAR, SPRING, YEAR_END = date(2024, 1, 1), date(2024, 4, 1), date(2025, 1, 1)
OLD, NEW = date(2025, 1, 1), date(2026, 12, 1)  # the two loss evaluation dates
SHARED = (
    b"line,kind,maturity_months,measure,factor,annual_rate\n"
    b"general_liability,development,12,,3.15,\n"
    b"general_liability,development,24,,1.92,\n"
    b"general_liability,loss_trend,,,,0.06\n"
    b"general_liability,exposure_trend,,sales,,0.03\n"
)
# Loss runs of 2024, each (start, end, loss evaluation date), and what a claim of each comes to.
WINTER = (NEW_YEAR, SPRING, OLD)  # 12 months old, 2.88 years: 3.15 x 1.1827 = 372,550.50
AUTUMN = (SPRING, YEAR_END, NEW)  # 32 months old, 2.38 years: 1.92 x 1.1488 = 220,569.60
FULL = (NEW_YEAR, YEAR_END, OLD)  # 12 months old, 2.50 years: 3.15 x 1.1568 = 364,392.00
# Winter as a loss run that prints its last day, not the day after.
LAST_DAY = (NEW_YEAR, date(2024, 3, 31), OLD)
# Winter from the day after the year begins (one day's gap still covers the year).
DAY_LATE = (date(2024, 1, 2), SPRING, OLD)
# A change on April 1 to a carrier whose first policy was a short one, to July 1.
SHORT_FIRST = (SPRING, date(2024, 7, 1), NEW)
# A change on October 1, both loss runs valued on the same day. The first comes to 35 months
# old and 2.63 years: 1.92 x 1.1656 = 223,795.20.
NINE_MONTHS = (NEW_YEAR, date(2024, 10, 1), NEW)
LAST_QUARTER = (date(2024, 10, 1), YEAR_END, NEW)


def _load_shared(db: Session, person: Callable[[RoleKey], User], more: bytes = b"") -> None:
    actuary = person(RoleKey.PRICING_ACTUARY)
    factors.load(db, actuary.organisation_id, SHARED + more, "t.csv", note=None, synthetic=False,
                 user=actuary)  # fmt: skip


@pytest.fixture
def shared(db: Session, person: Callable[[RoleKey], User]) -> Submission:
    """A submission with a full loss run for 2022, 2023, 2025 and 2026, without claims."""
    _load_shared(db, person)
    s = _submission(db)
    for year in (2022, 2023, 2025, 2026):
        _run(db, s, date(year, 1, 1), date(year + 1, 1, 1), NEW)
    return s


def _run(
    db: Session, s: Submission, start: date, end: date, valued: date | None,
    line: Line = Line.GENERAL_LIABILITY,
) -> LossPeriod:  # fmt: skip
    run = LossPeriod(
        organisation_id=s.organisation_id, submission_id=s.id, line=line,
        period_start=start, period_end=end, valuation_date=valued,
    )  # fmt: skip
    db.add(run)
    db.flush()
    db.expire(s)
    return run


def _claim(
    db: Session, s: Submission, day: date | None, names: date | None = None,
    line: Line = Line.GENERAL_LIABILITY, paid: int = 100_000, reserved: int = 0,
) -> Loss:  # fmt: skip
    """A claim, of 100,000 paid unless told otherwise. `names` is the start of the policy period
    it names. Its record has a valuation date of its own, which is not the loss run's."""
    claim = Loss(
        id=uuid.uuid4(), organisation_id=s.organisation_id, submission_id=s.id, line=line,
        claim_number=uuid.uuid4().hex[:8], date_of_loss=day, policy_period_start=names,
        paid=Decimal(paid), reserved=Decimal(reserved), valuation_date=date(2026, 6, 30),
    )  # fmt: skip
    db.add(claim)
    db.flush()
    db.expire(s)
    return claim


def test_a_shared_year_takes_each_claim_from_its_own_loss_run(
    db: Session, shared: Submission
) -> None:
    _run(db, shared, *WINTER)
    _run(db, shared, *AUTUMN)
    _run(db, shared, SPRING, YEAR_END, date(2025, 7, 1), line=Line.COMMERCIAL_AUTO)
    _claim(db, shared, date(2024, 2, 10))
    _claim(db, shared, date(2024, 8, 20))
    _claim(db, shared, date(2024, 8, 21), line=Line.COMMERCIAL_AUTO)
    # Sales for the newer period only: for the whole year the page would say "periods differ",
    # and a figure per unit could not be noticed.
    db.add(
        ExposurePeriod(
            organisation_id=shared.organisation_id, submission_id=shared.id,
            line=Line.GENERAL_LIABILITY, measure="sales", period_start=SPRING,
            period_end=YEAR_END, amount=Decimal(2_000_000), kind=ExposurePeriodKind.AUDITED,
        )
    )  # fmt: skip
    db.flush()
    db.expire(shared)
    cell = _cell(db, shared)
    assert cell.developed_trended == Decimal("593120.10")  # 372,550.50 and 220,569.60
    line = developed.view(db, shared).lines[0]
    assert line.developed_total == Decimal("593120.10")  # the other four years have no claim
    assert [
        (r.valuation_date, r.incurred, r.age_months, r.trend_years, r.developed_trended)
        for r in cell.loss_runs
    ] == [
        (NEW, Decimal(100_000), 32, Decimal("2.38"), Decimal("220569.60")),
        (OLD, Decimal(100_000), 12, Decimal("2.88"), Decimal("372550.50")),
    ]
    assert cell.incurred == Decimal(200_000)  # as reported
    assert cell.exposure is not None and cell.exposure.amount == Decimal(2_000_000)
    assert cell.per_unit is None and cell.missing == []


Run = tuple[date, date, date]


@pytest.mark.parametrize(
    ("runs", "day", "names", "expected", "main"),
    [
        # Neither names a run of the year: the run that covers the date of loss.
        ((WINTER, AUTUMN), date(2024, 2, 10), None,
         [(AUTUMN, "0.00"), (WINTER, "372550.50")], AUTUMN),
        # Both cover the date: the one that began last.
        ((FULL, AUTUMN), date(2024, 8, 20), None,
         [(AUTUMN, "220569.60"), (FULL, "0.00")], FULL),
        # The claim names its loss run, which comes before the date.
        ((FULL, AUTUMN), date(2024, 8, 20), NEW_YEAR,
         [(AUTUMN, "0.00"), (FULL, "364392.00")], FULL),
        ((WINTER, AUTUMN), date(2024, 8, 20), NEW_YEAR,
         [(AUTUMN, "0.00"), (WINTER, "372550.50")], AUTUMN),
        # It names a policy period of 2023: the date decides.
        ((WINTER, AUTUMN), date(2024, 2, 10), date(2023, 1, 1),
         [(AUTUMN, "0.00"), (WINTER, "372550.50")], AUTUMN),
        # On the day of the change: the run that begins.
        ((WINTER, AUTUMN), SPRING, None,
         [(AUTUMN, "220569.60"), (WINTER, "0.00")], AUTUMN),
        # On a printed last day that no other run covers: that run's.
        ((LAST_DAY, AUTUMN), date(2024, 3, 31), None,
         [(AUTUMN, "0.00"), (LAST_DAY, "372550.50")], AUTUMN),
        # The day a run ends is not in it: the old carrier's loss run, which prints its whole
        # term, still covers that day.
        ((FULL, SHORT_FIRST), date(2024, 7, 1), None,
         [(SHORT_FIRST, "0.00"), (FULL, "364392.00")], FULL),
        # Dated before any run of the year began: the one that covers most of the year.
        ((DAY_LATE, AUTUMN), NEW_YEAR, None,
         [(AUTUMN, "220569.60"), (DAY_LATE, "0.00")], AUTUMN),
        # Both valued on the same day: the later period first, whichever covers more.
        ((NINE_MONTHS, LAST_QUARTER), date(2024, 2, 10), None,
         [(LAST_QUARTER, "0.00"), (NINE_MONTHS, "223795.20")], NINE_MONTHS),
    ],
)  # fmt: skip
def test_a_claim_goes_to_the_loss_run_it_names_and_then_to_its_date(
    db: Session, shared: Submission, runs: tuple[Run, ...], day: date, names: date | None,
    expected: list[tuple[Run, str]], main: Run,
) -> None:  # fmt: skip
    for run in runs:
        _run(db, shared, *run)
    _claim(db, shared, day, names)
    cell = _cell(db, shared)
    assert cell.developed_trended == sum(Decimal(figure) for _, figure in expected)
    assert [(r.period_start, r.valuation_date, r.developed_trended) for r in cell.loss_runs] == [
        (start, valued, Decimal(figure)) for (start, _, valued), figure in expected
    ]
    # The year's own fields stay those of the run that covers most of it.
    assert (cell.period_start, cell.valuation_date) == (main[0], main[2])


def test_when_a_second_loss_run_counts(db: Session, shared: Submission) -> None:
    first = _run(db, shared, NEW_YEAR, date(2024, 2, 1), OLD)  # 31 days of 2024
    _run(db, shared, date(2024, 2, 1), YEAR_END, NEW)
    _claim(db, shared, date(2024, 8, 20))
    # The one claim: 34 months old, 1.92; 2.46 years, 1.1541: 221,587.20.
    alone = _cell(db, shared)
    assert (alone.loss_runs, alone.valuation_date) == ([], NEW)  # 31 days, no claim
    assert alone.developed_trended == Decimal("221587.20")
    first.period_end = date(2024, 2, 2)  # 32 days, no claim
    db.flush()
    db.expire(shared)
    empty = _cell(db, shared)
    assert [(r.valuation_date, r.incurred) for r in empty.loss_runs] == [
        (NEW, Decimal(100_000)),
        (OLD, Decimal(0)),
    ]
    assert empty.developed_trended == Decimal("221587.20")
    first.period_end = date(2024, 2, 1)
    early = _claim(db, shared, date(2024, 1, 20))
    held = _cell(db, shared)
    assert [r.valuation_date for r in held.loss_runs] == [NEW, OLD]  # 31 days and a claim
    # The early claim: 12 months, 3.15; 2.96 years, 1.1882: 374,283.00. With 221,587.20:
    assert held.developed_trended == Decimal("595870.20")
    early.excluded = True
    db.flush()
    db.expire(shared)
    assert _cell(db, shared) == alone


def test_a_shared_year_that_cannot_be_worked_out(db: Session, shared: Submission) -> None:
    winter = _run(db, shared, NEW_YEAR, SPRING, None)
    rest = _run(db, shared, date(2024, 4, 10), YEAR_END, NEW)
    _claim(db, shared, date(2024, 8, 20))
    assert _cell(db, shared).missing == ["no loss run"]  # nine days no loss run covers
    rest.period_start = SPRING
    db.flush()
    db.expire(shared)
    cell = _cell(db, shared)
    assert [r.valuation_date for r in cell.loss_runs] == [NEW, None]  # a missing date last
    assert [r.missing for r in cell.loss_runs] == [[], ["no valuation date"]]
    assert cell.missing == ["no valuation date", "exposure unknown"]
    assert cell.developed_trended is None
    assert developed.view(db, shared).lines[0].developed_total is None
    # Now the run that covers most of the year lacks its date: said once, not twice.
    winter.valuation_date, rest.valuation_date = OLD, None
    db.flush()
    db.expire(shared)
    cell = _cell(db, shared)
    assert [r.valuation_date for r in cell.loss_runs] == [OLD, None]
    assert cell.missing == ["no valuation date", "exposure unknown"]
    rest.valuation_date = NEW
    _claim(db, shared, None)  # a claim without a date of loss may fall in the year
    cell = _cell(db, shared)
    assert [r.valuation_date for r in cell.loss_runs] == [NEW, OLD]
    assert cell.developed_trended is None
    assert cell.missing == ["incurred unknown", "exposure unknown"]


def test_a_loss_run_some_days_off_the_policy_year_changes_nothing(
    db: Session, person: Callable[[RoleKey], User]
) -> None:
    _load_shared(db, person)
    s = _submission(db)
    for year in range(2021, 2027):
        _run(db, s, date(year, 1, 4), date(year + 1, 1, 4), date(2026, 12, year - 2020))
        _claim(db, s, date(year, 6, 1), date(year, 1, 4))
    cells = developed.view(db, s).lines[0].cells
    assert [c.valuation_date for c in cells] == [date(2026, 12, day) for day in range(2, 7)]
    # 2022 to 2026: 58, 46, 35, 23 and 11 months old (1.92, 1.92, 1.92, 3.15, 3.15), trended
    # over 4.49, 3.49, 2.49, 1.49 and 0.49 years (1.2990, 1.2255, 1.1561, 1.0907, 1.0290).
    assert [c.developed_trended for c in cells] == [
        Decimal(figure)
        for figure in ("249408.00", "235296.00", "221971.20", "343570.50", "324135.00")
    ]
    assert [c.loss_runs for c in cells] == [[]] * 5
    # A claim dated in the days the shift leaves is still in the 2024 loss run, which then
    # counts in 2025 too: 343,570.50 and 221,971.20.
    _claim(db, s, date(2025, 1, 2))
    cell = developed.view(db, s).lines[0].cells[3]
    assert [r.valuation_date for r in cell.loss_runs] == [date(2026, 12, 5), date(2026, 12, 4)]
    assert cell.developed_trended == Decimal("565541.70")


# Commercial auto's factors, added to the table above.
CAR = (
    b"commercial_auto,development,12,,1.50,\n"
    b"commercial_auto,development,24,,1.20,\n"
    b"commercial_auto,loss_trend,,,,0.05\n"
)


def _figures(cell: DevelopedCellOut) -> list[tuple[int | None, Decimal | None, Decimal | None]]:
    """The year, then each of its loss runs: reported claims, incurred, developed and trended."""
    return [(c.count, c.incurred, c.developed_trended) for c in (cell, *cell.loss_runs)]


def test_a_shared_year_adds_up_every_claim_of_every_loss_run(
    db: Session, person: Callable[[RoleKey], User]
) -> None:
    """Policy years run July to July. A loss run's development factor goes by its age in whole
    months at its evaluation date. Trend runs from the middle of its period to July 1, 2027, in
    years of 365.25 days to two places, and the multiplier is taken to four. Each loss run is
    its claims' paid plus reserved x factor x multiplier.

    General liability, 6% a year:
      2023  Jul 2023 to Jan 2024: 18 months 3.15, 3.75 years 1.2442,  30,000 = 117,576.90
            Jan to Jul 2024:      35 months 1.92, 3.25 years 1.2085,  65,000 = 150,820.80
            year: 95,000 and 268,397.70
      2024  Jul to Oct 2024:       6 months 3.15, 2.87 years 1.1820,   8,000 =  29,786.40
            Oct 2024 to Jan 2025: 26 months 1.92, 2.62 years 1.1649,  12,000 =  26,839.30
            Jan to Jul 2025:      23 months 3.15, 2.25 years 1.1401,  50,000 = 179,565.75
            year: 70,000 and 236,191.45
      2025  one loss run:         17 months 3.15, 1.50 years 1.0913,  10,000 =  34,375.95
      five years: 175,000 and 538,965.10
    Commercial auto, 5% a year, 2024 only:
            Jul 2024 to Mar 2025: 29 months 1.20, 2.67 years 1.1391,  40,000 =  54,676.80
            Mar to Jul 2025:      21 months 1.50, 2.17 years 1.1117,  10,000 =  16,675.50
            year and five years: 50,000 and 71,352.30
    """
    _load_shared(db, person, more=CAR)
    s = _submission(db)
    s.effective_date = date(2027, 7, 1)
    gl, car = Line.GENERAL_LIABILITY, Line.COMMERCIAL_AUTO

    def run(
        start: date, end: date, valued: date, *claims: tuple[date, int, int], line: Line = gl
    ) -> None:
        """A loss run with its claims, each a date of loss, paid and reserved. A claim with a
        reserve, or with nothing paid yet, is open."""
        _run(db, s, start, end, valued, line)
        for day, paid, reserved in claims:
            claim = _claim(db, s, day, line=line, paid=paid, reserved=reserved)
            claim.status = LossStatus.OPEN if reserved or not paid else LossStatus.CLOSED

    run(date(2022, 7, 1), date(2023, 7, 1), OLD)
    run(
        date(2023, 7, 1),
        date(2024, 1, 1),
        OLD,
        (date(2023, 8, 1), 10_000, 0),
        (date(2023, 11, 1), 4_000, 16_000),
    )
    run(
        date(2024, 1, 1),
        date(2024, 7, 1),
        NEW,
        (date(2024, 2, 1), 25_000, 0),
        (date(2024, 5, 1), 15_000, 25_000),
        (date(2024, 5, 2), 0, 0),
    )
    run(
        date(2024, 7, 1),
        date(2024, 10, 1),
        OLD,
        (date(2024, 7, 15), 1_000, 0),
        (date(2024, 9, 1), 2_000, 5_000),
    )
    run(
        date(2024, 10, 1),
        date(2025, 1, 1),
        NEW,
        (date(2024, 10, 15), 3_000, 0),
        (date(2024, 12, 1), 4_000, 5_000),
    )
    run(
        date(2025, 1, 1),
        date(2025, 7, 1),
        NEW,
        (date(2025, 2, 1), 6_000, 0),
        (date(2025, 5, 1), 9_000, 35_000),
    )
    run(date(2025, 7, 1), date(2026, 7, 1), NEW, (date(2025, 9, 1), 10_000, 0))
    run(date(2026, 7, 1), date(2027, 7, 1), NEW)
    for year in (2022, 2023, 2025, 2026):
        run(date(year, 7, 1), date(year + 1, 7, 1), NEW, line=car)
    run(
        date(2024, 7, 1),
        date(2025, 3, 1),
        NEW,
        (date(2024, 8, 1), 20_000, 0),
        (date(2025, 1, 15), 5_000, 15_000),
        line=car,
    )
    run(
        date(2025, 3, 1),
        date(2025, 7, 1),
        NEW,
        (date(2025, 4, 1), 1_000, 0),
        (date(2025, 6, 1), 2_000, 7_000),
        line=car,
    )
    # Sales for the period of the loss run that covers most of 2024.
    db.add(
        ExposurePeriod(
            organisation_id=s.organisation_id, submission_id=s.id, line=gl, measure="sales",
            period_start=date(2025, 1, 1), period_end=date(2025, 7, 1),
            amount=Decimal(2_000_000), kind=ExposurePeriodKind.AUDITED,
        )
    )  # fmt: skip
    # Left out by a person: in no figure, though its loss run holds other claims.
    _claim(db, s, date(2024, 6, 1), paid=500_000).excluded = True
    db.flush()
    db.expire(s)

    lines = {line.line: line for line in developed.view(db, s).lines}
    cells = {(name, c.year): c for name, line in lines.items() for c in line.cells}
    # Each year, then its loss runs, newest evaluation date and then later period first.
    assert _figures(cells["general_liability", 2023]) == [
        (5, Decimal(95_000), Decimal("268397.70")),
        (3, Decimal(65_000), Decimal("150820.80")),
        (2, Decimal(30_000), Decimal("117576.90")),
    ]
    # All that a loss run's entry holds. It has no exposure and no rate of its own.
    assert [r.model_dump() for r in cells["general_liability", 2023].loss_runs] == [
        {
            "year": 2023, "count": 3, "open": 2,
            "paid": 40_000, "reserved": 25_000, "incurred": 65_000,
            "period_start": date(2024, 1, 1), "period_end": date(2024, 7, 1),
            "valuation_date": NEW, "age_months": 35,
            "development_factor": Decimal("1.92"), "factor_months": 24,
            "trend_rate": Decimal("0.06"), "trend_years": Decimal("3.25"),
            "trend_factor": Decimal("1.2085"), "developed_trended": Decimal("150820.80"),
            "exposure": None, "per_unit": None, "missing": [], "loss_runs": [],
        },
        {
            "year": 2023, "count": 2, "open": 1,
            "paid": 14_000, "reserved": 16_000, "incurred": 30_000,
            "period_start": date(2023, 7, 1), "period_end": date(2024, 1, 1),
            "valuation_date": OLD, "age_months": 18,
            "development_factor": Decimal("3.15"), "factor_months": 12,
            "trend_rate": Decimal("0.06"), "trend_years": Decimal("3.75"),
            "trend_factor": Decimal("1.2442"), "developed_trended": Decimal("117576.90"),
            "exposure": None, "per_unit": None, "missing": [], "loss_runs": [],
        },
    ]  # fmt: skip
    assert _figures(cells["general_liability", 2024]) == [
        (6, Decimal(70_000), Decimal("236191.45")),
        (2, Decimal(50_000), Decimal("179565.75")),
        (2, Decimal(12_000), Decimal("26839.30")),
        (2, Decimal(8_000), Decimal("29786.40")),
    ]
    year_2024 = cells["general_liability", 2024]
    assert year_2024.exposure is not None
    assert [r.exposure for r in year_2024.loss_runs] == [None, None, None]
    assert _figures(cells["commercial_auto", 2024]) == [
        (4, Decimal(50_000), Decimal("71352.30")),
        (2, Decimal(10_000), Decimal("16675.50")),
        (2, Decimal(40_000), Decimal("54676.80")),
    ]
    assert [
        (line.total.count, line.total.incurred, line.developed_total)
        for line in (lines["general_liability"], lines["commercial_auto"])
    ] == [(12, Decimal(175_000), Decimal("538965.10")), (4, Decimal(50_000), Decimal("71352.30"))]
