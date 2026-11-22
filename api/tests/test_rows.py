"""Rows added, removed and restored by hand (depth contract DP12): every kind, through the
contract's `app.rows` and its routes."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from app import measures, rows, vin
from app.enums import Line, NamedInsuredRelation, RoleKey, Stage
from app.models import (
    ActivityEvent,
    Broker,
    Exposure,
    Fact,
    Insured,
    Location,
    NamedInsured,
    Submission,
    User,
    Vehicle,
    VehicleGroup,
)
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

EFFECTIVE = date(2027, 1, 1)


def _submission(db: Session, lines: list[str], stage: Stage = Stage.IN_REVIEW) -> Submission:
    broker = db.scalars(select(Broker).order_by(Broker.name).limit(1)).one()
    insured = Insured(
        organisation_id=broker.organisation_id,
        legal_name=f"Rows test {uuid.uuid4().hex[:6]} LLC",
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
        stage=stage,
        received_at=datetime(2026, 11, 1, tzinfo=UTC),
        requested_coverage={},
    )
    db.add(submission)
    db.flush()
    db.refresh(submission)
    return submission


def _vin(prefix: str, year_code: str, serial: str = "123456") -> str:
    body = f"{prefix}0{year_code}A{serial}"
    return body[:8] + vin.check_digit(body) + body[9:]


def _facts(db: Session, record: object) -> dict[str, Fact]:
    return {
        f.field: f
        for f in db.scalars(select(Fact).where(Fact.subject_id == record.id))  # type: ignore[attr-defined]
    }


@pytest.fixture
def underwriter(person: Callable[[RoleKey], User]) -> User:
    return person(RoleKey.UNDERWRITER)


def test_an_exposure_row_added_by_hand_is_facts_naming_the_person(
    db: Session, underwriter: User
) -> None:
    submission = _submission(db, ["general_liability"])
    row = rows.add(
        db,
        submission,
        "exposures",
        {"line": "general_liability", "class_code": "G-101", "measure": "sales",
         "amount": "1200000"},
        underwriter,
    )  # fmt: skip
    facts = _facts(db, row)
    assert set(facts) == {"line", "class_code", "measure", "amount"}
    assert all(f.source_user_id == underwriter.id for f in facts.values())
    assert row.amount == Decimal("1200000")
    with pytest.raises(rows.Refused, match="already has that measure"):
        rows.add(
            db, submission, "exposures",
            {"line": "general_liability", "class_code": "G-101", "measure": "sales"},
            underwriter,
        )  # fmt: skip
    with pytest.raises(rows.Refused, match="needs measured by"):
        rows.add(db, submission, "exposures", {"line": "general_liability"}, underwriter)


def test_a_removed_row_leaves_the_total_and_comes_back_when_restored(
    db: Session, underwriter: User
) -> None:
    submission = _submission(db, ["general_liability"])
    for code, amount in (("G-101", "100"), ("G-102", "250")):
        rows.add(
            db, submission, "exposures",
            {"line": "general_liability", "class_code": code, "measure": "payroll",
             "amount": amount},
            underwriter,
        )  # fmt: skip
    db.flush()
    db.expire(submission)
    assert measures.line_total(submission, Line.GENERAL_LIABILITY, "payroll").value == 350
    second = next(e for e in submission.exposures if e.class_code == "G-102")
    with pytest.raises(rows.Refused, match="reason"):
        rows.remove(db, submission, "exposures", second, underwriter, "  ")
    rows.remove(db, submission, "exposures", second, underwriter, "Counted twice")
    db.flush()
    db.expire(submission)
    assert measures.line_total(submission, Line.GENERAL_LIABILITY, "payroll").value == 100
    assert second.removed_reason == "Counted twice"
    with pytest.raises(rows.Refused, match="already removed"):
        rows.remove(db, submission, "exposures", second, underwriter, "again")
    with pytest.raises(rows.Refused, match="restore it instead"):
        rows.add(
            db, submission, "exposures",
            {"line": "general_liability", "class_code": "G-102", "measure": "payroll"},
            underwriter,
        )  # fmt: skip
    rows.restore(db, submission, "exposures", second, underwriter)
    db.flush()
    db.expire(submission)
    assert measures.line_total(submission, Line.GENERAL_LIABILITY, "payroll").value == 350
    logged = db.scalars(
        select(ActivityEvent.action).where(ActivityEvent.subject_id == second.id)
    ).all()
    assert {"record.added", "record.removed", "record.restored"} <= set(logged)


def test_an_exposure_on_a_premises_names_the_premises(db: Session, underwriter: User) -> None:
    submission = _submission(db, ["general_liability"])
    with pytest.raises(rows.Refused, match="no premises numbered 1"):
        rows.add(
            db, submission, "exposures",
            {"line": "general_liability", "measure": "area", "location_number": 1},
            underwriter,
        )  # fmt: skip
    premises = rows.add(
        db, submission, "locations",
        {"street": "1 Test St", "city": "Austin", "state": "TX", "postal_code": "78701"},
        underwriter,
    )  # fmt: skip
    assert premises.number == 1
    row = rows.add(
        db, submission, "exposures",
        {"line": "general_liability", "measure": "area", "location_number": 1, "amount": 5000},
        underwriter,
    )  # fmt: skip
    assert row.location_id == premises.id
    assert _facts(db, row)["location_number"].value == 1


def test_a_vehicle_takes_its_model_year_from_a_well_formed_number(
    db: Session, underwriter: User
) -> None:
    submission = _submission(db, ["commercial_auto"])
    good = rows.add(
        db, submission, "vehicle_list", {"vin": _vin("5ZXTEST1", "L"), "model_year": 2019},
        underwriter,
    )  # fmt: skip
    assert good.model_year == 2020
    assert str(good.model_year_from) == "vin"
    assert "2019" in _facts(db, good)["model_year"].flags[0]
    bad_number = _vin("5ZXTEST2", "L")
    bad_number = bad_number[:8] + ("0" if bad_number[8] != "0" else "1") + bad_number[9:]
    bad = rows.add(
        db, submission, "vehicle_list", {"vin": bad_number, "model_year": 2018}, underwriter
    )
    assert bad.model_year == 2018  # kept, with the check as a flag
    assert "well-formed" in _facts(db, bad)["vin"].flags[0]
    with pytest.raises(rows.Refused, match="already on the list"):
        rows.add(db, submission, "vehicle_list", {"vin": bad_number}, underwriter)
    with pytest.raises(rows.Refused, match="17 characters"):
        rows.add(db, submission, "vehicle_list", {"vin": "SHORT"}, underwriter)


def test_a_vehicle_is_placed_in_the_one_group_that_fits(db: Session, underwriter: User) -> None:
    submission = _submission(db, ["commercial_auto"])
    group = rows.add(
        db, submission, "vehicles", {"vehicle_type": "private_passenger", "count": 3}, underwriter
    )
    assert isinstance(group, VehicleGroup)
    vehicle = rows.add(
        db, submission, "vehicle_list",
        {"vin": _vin("5ZXTEST3", "M"), "vehicle_type": "private_passenger"},
        underwriter,
    )  # fmt: skip
    assert isinstance(vehicle, Vehicle)
    assert vehicle.vehicle_group_id == group.id
    assert "vehicle_type" not in _facts(db, vehicle)
    # A make and model by hand are facts naming the person (depth contract 14, V4).
    named = rows.add(
        db, submission, "vehicle_list",
        {"vin": _vin("5ZXTEST4", "M"), "make": "Ford", "model": "Transit"},
        underwriter,
    )  # fmt: skip
    assert (named.make, named.model) == ("Ford", "Transit")
    assert {"make", "model"} <= set(_facts(db, named))
    assert _facts(db, named)["make"].source_user_id == underwriter.id


def test_named_insureds_keep_one_first_named_which_cannot_be_removed(
    db: Session, underwriter: User
) -> None:
    submission = _submission(db, ["general_liability"])
    first = rows.add(
        db, submission, "named_insureds",
        {"name": submission.insured.legal_name, "relation": "first_named"}, underwriter,
    )  # fmt: skip
    with pytest.raises(rows.Refused, match="already a first named insured"):
        rows.add(
            db, submission, "named_insureds", {"name": "Other LLC", "relation": "first_named"},
            underwriter,
        )  # fmt: skip
    with pytest.raises(rows.Refused, match="needs relation"):
        rows.add(db, submission, "named_insureds", {"name": "Other LLC"}, underwriter)
    sub = rows.add(
        db, submission, "named_insureds",
        {"name": "Rows Sub LLC", "relation": "subsidiary", "state": "TX"}, underwriter,
    )  # fmt: skip
    assert isinstance(sub, NamedInsured)
    assert sub.relation == NamedInsuredRelation.SUBSIDIARY
    with pytest.raises(rows.Refused, match="already a named insured"):
        rows.add(
            db, submission, "named_insureds", {"name": "rows sub llc", "relation": "affiliate"},
            underwriter,
        )  # fmt: skip
    with pytest.raises(rows.Refused, match="cannot be removed"):
        rows.remove(db, submission, "named_insureds", first, underwriter, "Not them")
    rows.remove(db, submission, "named_insureds", sub, underwriter, "Sold in 2025")
    db.flush()
    db.expire(submission)
    assert measures.named_insured_count(submission).value == 1


def test_a_building_takes_its_premises_and_waits_on_it_to_be_restored(
    db: Session, underwriter: User
) -> None:
    submission = _submission(db, ["property"])
    premises = rows.add(
        db, submission, "locations",
        {"street": "2 Test St", "city": "Austin", "state": "TX", "postal_code": "78701"},
        underwriter,
    )  # fmt: skip
    with pytest.raises(rows.Refused, match="premises' address"):
        rows.add(
            db, submission, "buildings", {"location_number": 1, "street": "Elsewhere"},
            underwriter,
        )  # fmt: skip
    building = rows.add(
        db, submission, "buildings", {"location_number": 1, "building_value": "900000"},
        underwriter,
    )  # fmt: skip
    assert building.location_id == premises.id and building.number == 1
    assert set(_facts(db, building)) == {"building_value"}
    rows.remove(db, submission, "buildings", building, underwriter, "Demolished")
    rows.remove(db, submission, "locations", premises, underwriter, "Sold")
    with pytest.raises(rows.Refused, match="restore the premises first"):
        rows.restore(db, submission, "buildings", building, underwriter)
    rows.restore(db, submission, "locations", premises, underwriter)
    rows.restore(db, submission, "buildings", building, underwriter)


def test_an_earlier_year_must_end_after_it_starts(db: Session, underwriter: User) -> None:
    submission = _submission(db, ["workers_compensation"])
    values = {
        "line": "workers_compensation", "measure": "payroll", "period_start": "2025-01-01",
        "period_end": "2024-12-31", "amount": "800000",
    }  # fmt: skip
    with pytest.raises(rows.Refused, match="end after it starts"):
        rows.add(db, submission, "exposure_periods", values, underwriter)
    rows.add(
        db, submission, "exposure_periods", {**values, "period_end": "2026-01-01"}, underwriter
    )


def test_a_row_of_another_submission_is_not_found(db: Session, underwriter: User) -> None:
    one = _submission(db, ["general_liability"])
    other = _submission(db, ["general_liability"])
    row = rows.add(
        db, one, "exposures", {"line": "general_liability", "measure": "sales"}, underwriter
    )
    assert rows.row_of(db, other, "exposures", row.id) is None
    assert rows.row_of(db, one, "exposures", row.id) is row


def test_the_routes_add_remove_and_restore(
    client: TestClient,
    db: Session,
    sign_in: Callable[[str], dict[str, str]],
) -> None:
    submission = _submission(db, ["general_liability"])
    headers = sign_in("priya")
    base = f"/api/submissions/{submission.id}/rows/exposures"
    added = client.post(
        base, headers=headers,
        json={"values": {"line": "general_liability", "measure": "sales", "amount": "10"}},
    )  # fmt: skip
    assert added.status_code == 201, added.text
    row_id = added.json()["id"]
    refused = client.post(f"{base}/{row_id}/remove", headers=headers, json={"reason": ""})
    assert refused.status_code == 409
    removed = client.post(f"{base}/{row_id}/remove", headers=headers, json={"reason": "Wrong"})
    assert removed.json()["removed_reason"] == "Wrong"
    restored = client.post(f"{base}/{row_id}/restore", headers=headers)
    assert restored.json()["removed_at"] is None
    bad = client.post(base, headers=headers, json={"values": {"line": "general_liability"}})
    assert bad.status_code == 422
    other = client.post(
        f"/api/submissions/{submission.id}/rows/claims", headers=headers, json={"values": {}}
    )
    assert other.status_code == 422  # not a kind of row
    db.expire_all()
    assert db.get(Exposure, uuid.UUID(row_id)) is not None
    assert db.scalar(select(Location).where(Location.submission_id == submission.id)) is None


def test_rows_are_not_offered_once_handed_off(db: Session) -> None:
    from app.workflow import rows as row_actions

    ready = _submission(db, ["general_liability"], Stage.READY_FOR_RATING)
    assert row_actions.actions(ready) == []
    extracted = _submission(db, ["general_liability"], Stage.EXTRACTED)
    assert [a.name for a in row_actions.actions(extracted)] == [
        "add_row", "remove_row", "restore_row",
    ]  # fmt: skip


def test_a_held_or_removed_group_policy_or_name_is_not_added_twice(
    db: Session, underwriter: User
) -> None:
    submission = _submission(db, ["commercial_auto", "excess"])
    group = {"vehicle_type": "private_passenger", "count": 2}
    rows.add(db, submission, "vehicles", group, underwriter)
    with pytest.raises(rows.Refused, match="already holds that group"):
        rows.add(db, submission, "vehicles", {**group, "count": 5}, underwriter)
    policy = {"line": "general_liability", "carrier": "Test Mutual", "limit_each": "1000000"}
    added = rows.add(db, submission, "underlying", policy, underwriter)
    with pytest.raises(rows.Refused, match="already held"):
        rows.add(db, submission, "underlying", policy, underwriter)
    rows.remove(db, submission, "underlying", added, underwriter, "Duplicate")
    with pytest.raises(rows.Refused, match="restore it instead"):
        rows.add(db, submission, "underlying", policy, underwriter)
    named = rows.add(
        db, submission, "named_insureds", {"name": "Gone LLC", "relation": "affiliate"},
        underwriter,
    )  # fmt: skip
    rows.remove(db, submission, "named_insureds", named, underwriter, "Sold")
    with pytest.raises(rows.Refused, match="restore it instead"):
        rows.add(
            db, submission, "named_insureds", {"name": "Gone LLC", "relation": "affiliate"},
            underwriter,
        )  # fmt: skip


def test_a_building_needs_a_value_and_a_protection_class_of_one_to_ten(
    db: Session, underwriter: User
) -> None:
    submission = _submission(db, ["property"])
    rows.add(
        db, submission, "locations",
        {"street": "3 Test St", "city": "Austin", "state": "TX", "postal_code": "78701"},
        underwriter,
    )  # fmt: skip
    with pytest.raises(rows.Refused, match="at least one"):
        rows.add(db, submission, "buildings", {"location_number": 1}, underwriter)
    with pytest.raises(rows.Refused, match="1 to 10"):
        rows.add(
            db, submission, "buildings", {"location_number": 1, "protection_class": 11},
            underwriter,
        )  # fmt: skip
