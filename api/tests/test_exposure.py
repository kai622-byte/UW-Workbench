"""The Exposure and Named insureds topics, class tables and the factor table."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from app import rows, vin
from app.enums import ClassTableSource, Line, RoleKey, Stage
from app.models import Broker, ClassTable, Insured, Submission, User, Vehicle
from app.risk import class_tables, exposure, factors, named_insureds
from app.risk import findings as risk_findings
from app.risk import summary as summaries
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

EFFECTIVE = date(2027, 1, 1)


def _submission(db: Session, lines: list[str]) -> Submission:
    broker = db.scalars(select(Broker).order_by(Broker.name).limit(1)).one()
    insured = Insured(
        organisation_id=broker.organisation_id,
        legal_name=f"Exposure test {uuid.uuid4().hex[:6]} LLC",
        sic_code="1711",
        state="TX",
    )
    db.add(insured)
    db.flush()
    submission = Submission(
        organisation_id=broker.organisation_id,
        reference=f"T-{uuid.uuid4().hex[:8]}",
        insured_id=insured.id,
        broker_id=broker.id,
        lines=lines,
        effective_date=EFFECTIVE,
        stage=Stage.IN_REVIEW,
        received_at=datetime(2026, 11, 1, tzinfo=UTC),
        requested_coverage={},
    )
    db.add(submission)
    db.flush()
    db.refresh(submission)
    return submission


@pytest.fixture
def underwriter(person: Callable[[RoleKey], User]) -> User:
    return person(RoleKey.UNDERWRITER)


def _add(db: Session, submission: Submission, user: User, kind: str, **values: object) -> object:
    record = rows.add(db, submission, kind, dict(values), user)
    db.flush()
    db.expire(submission)
    return record


def _line(view: object, line: Line) -> object:
    return next(x for x in view.lines if x.line == line)  # type: ignore[attr-defined]


def _total(line_view: object, measure: str) -> object:
    return next(t for t in line_view.totals if t.measure == measure).total  # type: ignore[attr-defined]


# -- totals ---------------------------------------------------------------------------------


def test_one_measure_on_one_line_is_totalled_with_its_parts(db: Session, underwriter: User) -> None:
    s = _submission(db, ["general_liability"])
    _add(db, s, underwriter, "exposures", line="general_liability", class_code="A1",
         measure="sales", state="TX", amount="300")  # fmt: skip
    _add(db, s, underwriter, "exposures", line="general_liability", class_code="A2",
         measure="sales", state="OK", amount="100")  # fmt: skip
    view = exposure.view(db, s)
    gl = _line(view, Line.GENERAL_LIABILITY)
    sales = next(t for t in gl.totals if t.measure == "sales")  # type: ignore[attr-defined]
    assert sales.total.value == Decimal("400") and sales.total.unknown == 0
    assert [p.key for p in sales.by_class] == ["A1", "A2"]
    assert [p.key for p in sales.by_state] == ["TX", "OK"]
    assert sales.largest_class.value == Decimal("0.75")


def test_an_unknown_amount_makes_at_least(db: Session, underwriter: User) -> None:
    s = _submission(db, ["general_liability"])
    _add(db, s, underwriter, "exposures", line="general_liability", class_code="A1",
         measure="area", amount="5000")  # fmt: skip
    _add(db, s, underwriter, "exposures", line="general_liability", class_code="A2",
         measure="area")  # fmt: skip
    total = _total(_line(exposure.view(db, s), Line.GENERAL_LIABILITY), "area")
    assert total.value is None  # type: ignore[attr-defined]
    assert total.known == Decimal("5000") and total.unknown == 1  # type: ignore[attr-defined]
    assert _line(exposure.view(db, s), Line.GENERAL_LIABILITY).classes_unknown == 1  # type: ignore[attr-defined]


def test_general_liability_and_workers_compensation_payroll_are_never_added(
    db: Session, underwriter: User
) -> None:
    s = _submission(db, ["general_liability", "workers_compensation"])
    _add(db, s, underwriter, "exposures", line="general_liability", measure="payroll",
         amount="1000")  # fmt: skip
    _add(db, s, underwriter, "exposures", line="workers_compensation", class_code="W1",
         measure="payroll", amount="2000")  # fmt: skip
    _add(db, s, underwriter, "exposures", line="general_liability", measure="sales",
         amount="9000")  # fmt: skip
    view = exposure.view(db, s)
    assert _total(_line(view, Line.GENERAL_LIABILITY), "payroll").value == Decimal("1000")  # type: ignore[attr-defined]
    assert _total(_line(view, Line.WORKERS_COMPENSATION), "payroll").value == Decimal("2000")  # type: ignore[attr-defined]
    # Sales and payroll stand side by side, never summed.
    assert [t.measure for t in _line(view, Line.GENERAL_LIABILITY).totals] == ["payroll", "sales"]  # type: ignore[attr-defined]


def test_a_removed_row_leaves_the_total_and_stays_listed(db: Session, underwriter: User) -> None:
    s = _submission(db, ["general_liability"])
    keep = _add(db, s, underwriter, "exposures", line="general_liability", class_code="A1",
                measure="sales", amount="100")  # fmt: skip
    gone = _add(db, s, underwriter, "exposures", line="general_liability", class_code="A2",
                measure="sales")  # fmt: skip
    rows.remove(db, s, "exposures", gone, underwriter, "Not this insured's class")
    db.flush()
    db.expire(s)
    gl = _line(exposure.view(db, s), Line.GENERAL_LIABILITY)
    assert _total(gl, "sales").value == Decimal("100")  # type: ignore[attr-defined]
    listed = {r.id: r for r in gl.rows}  # type: ignore[attr-defined]
    assert listed[gone.id].removed_reason == "Not this insured's class"  # type: ignore[attr-defined]
    assert listed[keep.id].removed_at is None  # type: ignore[attr-defined]


def test_each_is_totalled_only_inside_its_class(db: Session, underwriter: User) -> None:
    s = _submission(db, ["general_liability"])
    _add(db, s, underwriter, "exposures", line="general_liability", class_code="C1",
         measure="each", unit_label="pools", amount="3")  # fmt: skip
    _add(db, s, underwriter, "exposures", line="general_liability", class_code="C2",
         measure="each", unit_label="kiosks", amount="5")  # fmt: skip
    totals = _line(exposure.view(db, s), Line.GENERAL_LIABILITY).totals  # type: ignore[attr-defined]
    assert sorted((t.class_code, t.total.value) for t in totals) == [
        ("C1", Decimal("3")), ("C2", Decimal("5")),
    ]  # fmt: skip


def test_payroll_a_head_rests_on_both_figures(db: Session, underwriter: User) -> None:
    s = _submission(db, ["workers_compensation"])
    _add(db, s, underwriter, "exposures", line="workers_compensation", class_code="W1",
         measure="payroll", amount="900000")  # fmt: skip
    _add(db, s, underwriter, "exposures", line="workers_compensation", class_code="W1",
         measure="employees", amount="20")  # fmt: skip
    figures = _line(exposure.view(db, s), Line.WORKERS_COMPENSATION).figures  # type: ignore[attr-defined]
    assert figures[0].key == "payroll_per_employee" and figures[0].value == Decimal("45000")


# -- vehicles and the tower ---------------------------------------------------------------


def _vin(prefix: str, year_code: str) -> str:
    body = f"{prefix}0{year_code}A123456"
    return body[:8] + vin.check_digit(body) + body[9:]


def test_vehicle_ages_from_numbers_and_how_many_have_none(db: Session, underwriter: User) -> None:
    s = _submission(db, ["commercial_auto"])
    _add(db, s, underwriter, "vehicles", vehicle_type="private_passenger", count=3)
    _add(db, s, underwriter, "vehicle_list", vin=_vin("1ZXTEST1", "L"), make="Toyota")  # 2020
    bad = _vin("1ZXTEST2", "L")
    bad = bad[:8] + ("0" if bad[8] != "0" else "1") + bad[9:]
    _add(db, s, underwriter, "vehicle_list", vin=bad)
    vehicles = exposure.view(db, s).vehicles
    assert vehicles is not None
    assert vehicles.stated == 3 and vehicles.listed == 2
    # The bad number has no age, and one stated vehicle is not on the list.
    assert vehicles.without_age == 2
    ages = {v.vin: v.age for v in vehicles.vehicles}
    assert ages[_vin("1ZXTEST1", "L")] == 7
    assert next(v for v in vehicles.vehicles if v.vin == bad).checks  # the finding, kept
    # The make as given, the model unknown (depth contract 14).
    first = next(v for v in vehicles.vehicles if v.vin == _vin("1ZXTEST1", "L"))
    assert (first.make, first.model) == ("Toyota", None)
    # Missing is counted: of the two listed, one has no make, neither a model.
    assert (vehicles.without_make, vehicles.without_model) == (1, 2)
    # Shown, never summarised (V3): no make or model among the summary's sources.
    from app.risk import summary

    cited = list(summary.gather(db, s).items.values())
    assert not [c for c in cited if c.ref.get("field") in ("make", "model")]
    # The number is still a source, named for its vehicle.
    vin_sources = [c for c in cited if c.ref.get("field") == "vin"]
    assert len(vin_sources) == 2 and all(c.label.startswith("Vehicle ") for c in vin_sources)
    # A removed vehicle leaves the counts.
    rows.remove(db, s, "vehicle_list", db.get_one(Vehicle, first.id), underwriter, "Sold")
    after = exposure.view(db, s).vehicles
    assert after is not None and (after.without_make, after.without_model) == (1, 1)
    assert vehicles.power_units.value == Decimal(3) and vehicles.fleet is False


@pytest.mark.parametrize(
    ("drivers", "units", "value", "out_of_line"),
    [
        ("13", 12, Decimal("1.1"), "13 drivers on 12 power units"),
        ("201", 200, Decimal("1.0"), "201 drivers on 200 power units"),
        ("2", 1, Decimal("2.0"), "2 drivers on 1 power unit"),
        ("12", 12, Decimal("1.0"), None),
        ("5", 12, Decimal("0.4"), None),
        (None, 12, None, None),
    ],
    ids=[
        "above one",
        "above one, rounded to one",
        "one power unit",
        "exactly one",
        "below one",
        "drivers unknown",
    ],
)
def test_drivers_per_power_unit_is_out_of_line_only_above_one(
    db: Session, underwriter: User, drivers: str | None, units: int, value: Decimal | None,
    out_of_line: str | None,
) -> None:  # fmt: skip
    s = _submission(db, ["commercial_auto"])
    _add(db, s, underwriter, "vehicles", vehicle_type="private_passenger", count=units)
    _add(db, s, underwriter, "exposures", line="commercial_auto", measure="drivers",
         **({"amount": drivers} if drivers else {}))  # fmt: skip
    figures = _line(exposure.view(db, s), Line.COMMERCIAL_AUTO).figures  # type: ignore[attr-defined]
    figure = next(f for f in figures if f.key == "drivers_per_power_unit")
    assert figure.label == "Drivers per power unit"
    assert (figure.value, figure.out_of_line) == (value, out_of_line)


def test_drivers_on_unknown_power_units_are_never_out_of_line(
    db: Session, underwriter: User
) -> None:
    s = _submission(db, ["commercial_auto"])
    _add(db, s, underwriter, "vehicles", vehicle_type="trucks_tractors_trailers", count=4)
    _add(db, s, underwriter, "exposures", line="commercial_auto", measure="drivers", amount="9")
    figures = _line(exposure.view(db, s), Line.COMMERCIAL_AUTO).figures  # type: ignore[attr-defined]
    figure = next(f for f in figures if f.key == "drivers_per_power_unit")
    assert figure.value is None and figure.out_of_line is None


def test_vehicles_that_need_a_look_come_first_with_their_reasons(
    db: Session, underwriter: User
) -> None:
    s = _submission(db, ["commercial_auto"])
    trucks = {"vehicle_type": "trucks_tractors_trailers", "unit": "truck"}
    _add(db, s, underwriter, "vehicles", **trucks, truck_size="extra_heavy", count=1)
    _add(db, s, underwriter, "vehicles", **trucks, truck_size="heavy", count=1)
    _add(db, s, underwriter, "vehicles", vehicle_type="private_passenger", count=2)
    plain = _vin("1ZXTEST1", "L")
    gone = _vin("2ZXTEST2", "L")
    flagged = _vin("3ZXTEST3", "L")
    flagged = flagged[:8] + ("0" if flagged[8] != "0" else "1") + flagged[9:]
    benz = _vin("4ZXTEST4", "L")
    ferrari = _vin("5ZXTEST5", "L")
    heavy = _vin("6ZXTEST6", "L")
    extra = _vin("7ZXTEST7", "L")
    _add(db, s, underwriter, "vehicle_list", vin=plain, make="Toyota", model="Camry")
    sold = _add(db, s, underwriter, "vehicle_list", vin=gone, make="Ferrari", model="Roma")
    _add(db, s, underwriter, "vehicle_list", vin=flagged, make="Ford", model="F-150")
    _add(db, s, underwriter, "vehicle_list", vin=benz, make="Mercedes-Benz", model="S 580",
         vehicle_type="private_passenger")  # fmt: skip
    # In no group: no size is known, so it is not taken for a truck.
    _add(db, s, underwriter, "vehicle_list", vin=ferrari, make="FERRARI", model="296 GTB")
    _add(db, s, underwriter, "vehicle_list", vin=heavy, make="Kenworth", model="T680",
         **trucks, truck_size="heavy")  # fmt: skip
    _add(db, s, underwriter, "vehicle_list", vin=extra, make="Mercedes-Benz", model="G 63",
         **trucks, truck_size="extra_heavy")  # fmt: skip
    rows.remove(db, s, "vehicle_list", sold, underwriter, "Sold")
    db.flush()
    db.expire(s)
    vehicles = exposure.view(db, s).vehicles
    assert vehicles is not None
    order = [(v.vin, v.attention) for v in vehicles.vehicles]
    assert order == [
        (extra, ["Extra heavy truck", "High-value make or model"]),
        (heavy, ["Heavy truck"]),
        (benz, ["High-value make or model"]),
        (ferrari, ["High-value make or model"]),
        (flagged, []),
        (plain, []),
        (gone, []),
    ]
    assert next(v for v in vehicles.vehicles if v.vin == flagged).checks
    # The order of the list changes nothing it counts.
    assert vehicles.listed == 6 and vehicles.power_units.value == Decimal(4)
    assert [(p.key, p.amount.value) for p in vehicles.by_age] == [
        ("7", Decimal(5)), ("unknown", Decimal(1)),
    ]  # fmt: skip


def test_the_tower_shows_each_underlying_premium_as_reported(
    db: Session, underwriter: User
) -> None:
    s = _submission(db, ["general_liability", "excess"])
    s.requested_coverage = {"excess": {"limit": "5000000", "attachment_point": "1000000"}}
    _add(db, s, underwriter, "underlying", line="general_liability", limit_each="1000000",
         premium="41200")  # fmt: skip
    _add(db, s, underwriter, "underlying", line="commercial_auto", limit_each="1000000")
    tower = exposure.view(db, s).tower
    assert tower is not None and tower.attachment_point == Decimal("1000000")
    premiums = {u.line: (u.premium, u.premium_source) for u in tower.underlying}
    assert premiums["general_liability"][0] == Decimal("41200")
    assert premiums["general_liability"][1] is not None
    assert premiums["general_liability"][1].kind == "person"
    assert premiums["commercial_auto"] == (None, None)  # unknown, never zero


# -- named insureds ---------------------------------------------------------------------------


def test_named_insureds_sit_under_the_first_and_say_not_supplied(
    db: Session, underwriter: User
) -> None:
    s = _submission(db, ["general_liability"])
    first = _add(db, s, underwriter, "named_insureds", name=s.insured.legal_name,
                 relation="first_named")  # fmt: skip
    view = named_insureds.view(db, s)
    assert view.supplied is False and view.count == 1
    found = risk_findings.findings(db, s, None, None)
    assert "named_insured_schedule" in {m.field for m in found.documents}

    sub = _add(db, s, underwriter, "named_insureds", name="Exposure Sub LLC",
               relation="subsidiary", operations="catering")  # fmt: skip
    view = named_insureds.view(db, s)
    assert view.supplied is True
    nodes = {n.id: n for n in view.nodes}
    assert nodes[sub.id].under == first.id and nodes[sub.id].depth == 1  # type: ignore[attr-defined]
    assert nodes[sub.id].source.kind == "person"  # type: ignore[attr-defined]
    found = risk_findings.findings(db, s, None, None)
    assert "named_insured_schedule" not in {m.field for m in found.documents}


# -- class tables and factors -----------------------------------------------------------------


CLASSES = b"code,description,measure,group\nZ-1,Test offices,area,Offices\nZ-2,Test shops,sales,\n"


def test_a_class_table_replaces_the_current_one_for_its_states(
    db: Session, person: Callable[[RoleKey], User]
) -> None:
    owner = person(RoleKey.CONFIGURATION_OWNER)
    org = owner.organisation_id
    before = db.scalar(
        select(ClassTable).where(
            ClassTable.organisation_id == org,
            ClassTable.line == Line.GENERAL_LIABILITY,
            ClassTable.is_current.is_(True),
        )
    )
    georgia = class_tables.load(
        db, org, CLASSES, "ga.csv", line=Line.GENERAL_LIABILITY, name="Georgia classes",
        states=["ga"], source=ClassTableSource.OWN, user=owner,
    )  # fmt: skip
    assert georgia.states == ["GA"] and georgia.row_count == 2
    if before is not None:
        assert before.is_current  # the table for every state stays for the others
    with pytest.raises(class_tables.LoadRefused) as refused:
        class_tables.load(
            db, org, b"code,description,measure\nZ-1,,feet\nZ-1,Again,\n", "bad.csv",
            line=Line.GENERAL_LIABILITY, name="Bad", states=[], source=ClassTableSource.OWN,
            user=owner,
        )  # fmt: skip
    assert len(refused.value.problems) == 1 and "Row 2" in refused.value.problems[0]


def test_a_class_code_reads_its_description_from_the_current_table(
    db: Session, underwriter: User, person: Callable[[RoleKey], User]
) -> None:
    owner = person(RoleKey.CONFIGURATION_OWNER)
    class_tables.load(
        db, owner.organisation_id, CLASSES, "tx.csv", line=Line.GENERAL_LIABILITY,
        name="Texas classes", states=["TX"], source=ClassTableSource.OWN, user=owner,
    )  # fmt: skip
    s = _submission(db, ["general_liability"])
    _add(db, s, underwriter, "exposures", line="general_liability", class_code="Z-1",
         state="TX", measure="area", amount="10")  # fmt: skip
    _add(db, s, underwriter, "exposures", line="general_liability", class_code="Z-9",
         state="TX", measure="area")  # fmt: skip
    listed = {r.class_code: r for r in _line(exposure.view(db, s), Line.GENERAL_LIABILITY).rows}  # type: ignore[attr-defined]
    assert listed["Z-1"].class_info.description == "Test offices"
    assert listed["Z-1"].class_info.group == "Offices"
    assert listed["Z-9"].class_info.in_table is False


FACTORS = (
    b"line,kind,maturity_months,measure,factor,annual_rate\n"
    b"general_liability,development,12,,2.0,\n"
    b"general_liability,development,24,,1.5,\n"
    b"general_liability,loss_trend,,,,0.05\n"
    b"general_liability,exposure_trend,,sales,,0.03\n"
)


def test_factor_loads_are_numbered_and_only_the_actuary_loads_them(
    db: Session, client: TestClient, sign_in: Callable[[str], dict[str, str]],
    person: Callable[[RoleKey], User],
) -> None:  # fmt: skip
    actuary = person(RoleKey.PRICING_ACTUARY)
    first = factors.load(db, actuary.organisation_id, FACTORS, "f.csv", note=None,
                         synthetic=False, user=actuary)  # fmt: skip
    second = factors.load(db, actuary.organisation_id, FACTORS, "g.csv", note="Q4",
                          synthetic=False, user=actuary)  # fmt: skip
    assert second.number == first.number + 1
    assert second.is_current and not first.is_current
    with pytest.raises(factors.LoadRefused):
        factors.load(
            db, actuary.organisation_id,
            b"line,kind,maturity_months,measure,factor,annual_rate\n"
            b"general_liability,exposure_trend,,employees,,0.03\n",
            "bad.csv", note=None, synthetic=False, user=actuary,
        )  # fmt: skip
    refused = client.post(
        "/api/risk/factors",
        headers=sign_in("priya"),
        files={"file": ("f.csv", FACTORS, "text/csv")},
    )
    assert refused.status_code == 403


# -- the summary leaves a removed row -----------------------------------------------------


def test_the_summarys_sources_leave_a_removed_row(db: Session, underwriter: User) -> None:
    s = _submission(db, ["general_liability"])
    row = _add(db, s, underwriter, "exposures", line="general_liability", class_code="S1",
               measure="sales", amount="777")  # fmt: skip
    texts = [x.text for x in summaries.gather(db, s).items.values()]
    assert any("777" in t for t in texts)
    rows.remove(db, s, "exposures", row, underwriter, "Wrong")
    db.flush()
    db.expire(s)
    texts = [x.text for x in summaries.gather(db, s).items.values()]
    assert not any("777" in t for t in texts)


def test_an_earlier_years_change_is_only_against_the_year_just_before(
    db: Session, underwriter: User
) -> None:
    s = _submission(db, ["general_liability"])
    for start, end, amount in (
        ("2022-01-01", "2023-01-01", "100"),
        ("2023-01-01", "2024-01-01", "110"),
        ("2025-01-01", "2026-01-01", "200"),  # 2024 is missing
    ):
        _add(db, s, underwriter, "exposure_periods", line="general_liability", measure="sales",
             period_start=start, period_end=end, amount=amount)  # fmt: skip
    years = _line(exposure.view(db, s), Line.GENERAL_LIABILITY).years  # type: ignore[attr-defined]
    assert [y.change for y in years] == [None, Decimal("0.1000"), None]


def test_class_checks_follow_the_table_current_now_and_classes_count_once(
    db: Session, underwriter: User, person: Callable[[RoleKey], User]
) -> None:
    s = _submission(db, ["general_liability"])
    s.insured.state = "TX"
    _add(db, s, underwriter, "exposures", line="general_liability", class_code="Q-1",
         state="NV", measure="sales")  # fmt: skip
    _add(db, s, underwriter, "exposures", line="general_liability", class_code="Q-1",
         state="NV", measure="payroll")  # fmt: skip
    line = _line(exposure.view(db, s), Line.GENERAL_LIABILITY)
    assert line.classes == 1 and line.classes_unknown == 1  # type: ignore[attr-defined]
    owner = person(RoleKey.CONFIGURATION_OWNER)
    class_tables.load(
        db, owner.organisation_id, b"code,description,measure\nQ-1,Test quarries,payroll\n",
        "nv.csv", line=Line.GENERAL_LIABILITY, name="Nevada classes", states=["NV"],
        source=ClassTableSource.OWN, user=owner,
    )  # fmt: skip
    rows_now = {r.measure: r for r in _line(exposure.view(db, s), Line.GENERAL_LIABILITY).rows}  # type: ignore[attr-defined]
    assert rows_now["payroll"].checks == []
    assert "measured by payroll in Nevada classes" in rows_now["sales"].checks[0]
