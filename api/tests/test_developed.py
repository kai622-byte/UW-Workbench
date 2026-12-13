"""Losses developed and trended (exposure research 6.7, decisions E7 and E8)."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from app.enums import ExposurePeriodKind, Line, RoleKey, Stage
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


def test_a_split_year_never_borrows_another_periods_valuation_or_exposure(
    db: Session, loaded: None
) -> None:
    s = _submission(db)
    split = date(2024, 7, 1)
    _year(db, s, date(2025, 1, 1), split)
    s.loss_periods[0].period_start = split
    s.loss_periods.append(
        LossPeriod(
            organisation_id=s.organisation_id,
            line=Line.GENERAL_LIABILITY,
            period_start=date(2024, 1, 1),
            period_end=split,
        )
    )
    db.flush()
    cell = _cell(db, s)
    assert cell.incurred == Decimal(10000)
    assert cell.developed_trended is None and cell.per_unit is None
    assert cell.valuation_date is None and cell.exposure is None
    assert "multiple loss periods" in cell.missing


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
