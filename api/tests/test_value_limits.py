"""Values the workbench can hold (depth contract 13): what cannot be read or held is
refused where it is read, never a 500; what is readable but out of range is refused from
a person and kept, flagged, from a reader; a negative loss amount is flagged, never
refused."""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest
from app import facts, rows
from app import vin as vin_module
from app.enums import RoleKey, Stage
from app.extraction import fields
from app.extraction.interface import ExtractedValue, ExtractionResult
from app.intake import checks
from app.models import (
    ActivityEvent,
    Broker,
    Building,
    Exposure,
    Fact,
    Insured,
    Location,
    Loss,
    LossPeriod,
    NamedInsured,
    Submission,
    UnderlyingPolicy,
    User,
    Vehicle,
    VehicleGroup,
)
from fastapi.testclient import TestClient
from sqlalchemy import Integer, Numeric, String, func, inspect, select
from sqlalchemy.orm import Session
from uw_evals.answer_key_model import AnswerKeyModel
from uw_evals.dataset import SampleInbox as Inbox

Upload = Callable[..., dict[str, Any]]
SignIn = Callable[[str], dict[str, str]]

BUILDING_VALUE = fields.BUILDINGS.field("building_value")
STATE = fields.INSURED.field("state")
EMPLOYEES = fields.INSURED.field("employees")
PAID = fields.CLAIMS.field("paid")


# -- reading a value as its type -------------------------------------------------------


@pytest.mark.parametrize(
    ("spec", "value"),
    [
        (BUILDING_VALUE, "NaN"),
        (BUILDING_VALUE, "sNaN"),
        (BUILDING_VALUE, "Infinity"),
        (BUILDING_VALUE, "-Infinity"),
        (BUILDING_VALUE, float("nan")),
        (BUILDING_VALUE, float("inf")),
        (BUILDING_VALUE, "1e20"),
        (BUILDING_VALUE, "1e26"),
        (BUILDING_VALUE, "100000000000000"),
        (BUILDING_VALUE, "1e1000000"),
        (BUILDING_VALUE, "1e1000000000000000000"),
        (BUILDING_VALUE, "99999999999999.995"),  # rounds up past the column
        (BUILDING_VALUE, "1_000"),
        (BUILDING_VALUE, "١٢٣"),
        (EMPLOYEES, 2147483648),
        (EMPLOYEES, "NaN"),
        (STATE, "Colorado"),
        (STATE, "ZZ"),
        (STATE, "PR"),
        (STATE, "\u017fc"),  # upper-cases to SC
        (fields.INSURED.field("legal_name"), "Nul\x00 Bakery"),
        (fields.INSURED.field("legal_name"), "Lone \ud800 Bakery"),
        (fields.INSURED.field("sic_code"), "17311"),
    ],
)
def test_what_cannot_be_read_or_held_is_refused_as_a_value_error(
    spec: fields.FieldSpec | None, value: Any
) -> None:
    assert spec is not None
    with pytest.raises(ValueError):
        fields.coerce(spec, value)


def test_a_long_string_of_digits_is_refused_at_once() -> None:
    started = time.monotonic()
    for spec in (BUILDING_VALUE, EMPLOYEES):
        assert spec is not None
        with pytest.raises(ValueError):
            fields.coerce(spec, "1" * 50_000 + "x")
        # Under the length cap too: the pattern matches each digit one way only.
        for text in ("1" * 63 + "x", "1." + "1" * 61 + "x", "1e" + "1" * 61 + "x"):
            with pytest.raises(ValueError):
                fields.coerce(spec, text)
    assert time.monotonic() - started < 0.5


def test_what_can_be_held_is_read_as_before() -> None:
    assert STATE is not None and BUILDING_VALUE is not None and PAID is not None
    assert EMPLOYEES is not None
    assert fields.coerce(STATE, " co ") == "CO"
    assert fields.coerce(STATE, "DC") == "DC"
    assert fields.coerce(BUILDING_VALUE, "$99,999,999,999,999.99") == Decimal("99999999999999.99")
    assert fields.coerce(BUILDING_VALUE, 1.5e6) == Decimal("1500000.00")
    assert fields.coerce(BUILDING_VALUE, "99999999999999.994") == Decimal("99999999999999.99")
    assert fields.coerce(BUILDING_VALUE, "1.5e6") == Decimal("1500000.00")
    assert str(fields.coerce(BUILDING_VALUE, "(0)")) == "0.00"
    assert fields.coerce(EMPLOYEES, "0e5000") == 0
    assert fields.is_out_of_range_flag(fields.out_of_range_flag("buildings[0].stories", -1, "x"))
    assert not fields.is_out_of_range_flag("The quote 'a is out of range (b)' does not show this")
    # Read as the type, range aside: a reader's -5 is kept and flagged, not refused here.
    assert fields.coerce(BUILDING_VALUE, "-5") == Decimal("-5.00")
    assert fields.coerce(PAID, "(5,000)") == Decimal("-5000.00")


def test_out_of_range_and_doubts() -> None:
    assert BUILDING_VALUE is not None and EMPLOYEES is not None and PAID is not None
    protection = fields.BUILDINGS.field("protection_class")
    assert protection is not None
    assert fields.out_of_range(BUILDING_VALUE, Decimal(-5)) is not None
    assert fields.out_of_range(BUILDING_VALUE, Decimal(0)) is None
    assert fields.out_of_range(protection, 11) == "Protection class is 1 to 10"
    assert fields.out_of_range(protection, 0) == "Protection class is 1 to 10"
    # A negative paid amount is allowed and flagged.
    assert fields.out_of_range(PAID, Decimal(-5000)) is None
    assert fields.doubts(PAID, Decimal(-5000)) == [fields.negative_flag(PAID)]
    assert fields.doubts(PAID, Decimal(5000)) == []
    assert fields.doubts(BUILDING_VALUE, Decimal(-5)) == []
    with pytest.raises(ValueError, match="cannot be less than 0"):
        fields.entered(EMPLOYEES, "-5")


# -- the limits agree with the columns ------------------------------------------------

# The record each stored group is written to.
_MODELS: dict[str, type] = {
    "insured": Insured,
    "submission": Submission,
    "locations": Location,
    "buildings": Building,
    "exposures": Exposure,
    "underlying": UnderlyingPolicy,
    "named_insureds": NamedInsured,
    "vehicles": VehicleGroup,
    "vehicle_list": Vehicle,
    "loss_periods": LossPeriod,
    "claims": Loss,
}

# Money that may be below zero: loss amounts, flagged when negative; and the premium of a
# policy under an excess submission, held exactly as reported.
_MAY_BE_NEGATIVE = {
    "claims.paid",
    "claims.reserved",
    "loss_run.total_paid",
    "loss_run.total_reserved",
    "loss_run.total_incurred",
    "underlying.premium",
    # A line's expiring premium has the underlying premium's limits (depth contract 20.2).
    *(f"coverage.{line}.expiring_premium" for line in (
        "general_liability", "commercial_auto", "workers_compensation", "excess", "property",
    )),
}  # fmt: skip


def test_every_stored_field_is_limited_to_what_its_column_holds() -> None:
    checked = 0
    for prefix, model in _MODELS.items():
        group = fields.GROUPS[prefix]
        columns: Any = inspect(model).columns
        for spec in group.fields:
            column = columns.get(spec.name)
            if column is None:
                continue  # placing values (a vehicle's type), or the premises' address
            checked += 1
            where = f"{prefix}.{spec.name}"
            if spec.type == "text" and spec.name != "vin":
                # A vehicle's number is normalised before its length is checked.
                assert spec.max_length == column.type.length or spec.codes, where
            if spec.codes:
                assert isinstance(column.type, String) and column.type.length == 2, where
            if isinstance(column.type, Numeric):
                assert (column.type.precision, column.type.scale) == (16, 2), where
                assert spec.type in ("money", "number"), where
            if isinstance(column.type, Integer):
                assert spec.type == "integer", where
    assert checked > 50


def test_only_loss_amounts_and_the_premiums_as_reported_may_be_negative() -> None:
    negative = {
        f"{group.prefix}.{spec.name}"
        for group in fields.GROUPS.values()
        for spec in group.fields
        if spec.type in ("money", "number", "integer") and spec.minimum is None
    }
    assert negative == _MAY_BE_NEGATIVE
    flagged = {
        f"{group.prefix}.{spec.name}"
        for group in fields.GROUPS.values()
        for spec in group.fields
        if spec.flag_negative
    }
    # A premium as reported is never flagged.
    assert flagged == {f for f in _MAY_BE_NEGATIVE if not f.endswith("premium")}


def _check(model: type, name: str) -> str:
    table: Any = model.__table__  # type: ignore[attr-defined]
    return next(str(c.sqltext) for c in table.constraints if str(c.name).endswith(name))


def test_the_column_checks_are_the_fields_ranges() -> None:
    protection = fields.BUILDINGS.field("protection_class")
    count = fields.VEHICLES.field("count")
    assert protection is not None and count is not None
    assert _check(Building, "protection_class_range") == (
        f"protection_class BETWEEN {protection.minimum} AND {protection.maximum}"
    )
    assert _check(VehicleGroup, "count_positive") == f"count > {count.minimum - 1}"  # type: ignore[operator]


def test_every_state_field_takes_the_fifty_states_and_dc() -> None:
    assert len(fields.STATES) == 51 and len(set(fields.STATES)) == 51
    states = [
        f"{group.prefix}.{spec.name}"
        for group in fields.GROUPS.values()
        for spec in group.fields
        if spec.name.endswith("state")
    ]
    assert states and all(
        fields.GROUPS[path.rsplit(".", 1)[0]].field(path.rsplit(".", 1)[1]).codes  # type: ignore[union-attr]
        == fields.STATES
        for path in states
    )


# -- a person's value ------------------------------------------------------------------


def _submission(db: Session, lines: list[str]) -> Submission:
    broker = db.scalars(select(Broker).order_by(Broker.name).limit(1)).one()
    insured = Insured(
        organisation_id=broker.organisation_id,
        legal_name=f"Limits test {uuid.uuid4().hex[:6]} LLC",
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
        effective_date=date(2027, 1, 1),
        stage=Stage.IN_REVIEW,
        received_at=datetime(2026, 11, 1, tzinfo=UTC),
        requested_coverage={},
    )
    db.add(submission)
    db.flush()
    db.refresh(submission)
    return submission


def _counts(db: Session, submission: Submission) -> tuple[int, int]:
    return (
        db.scalar(select(func.count()).select_from(Fact).where(Fact.submission_id == submission.id))
        or 0,
        db.scalar(
            select(func.count())
            .select_from(ActivityEvent)
            .where(ActivityEvent.submission_id == submission.id)
        )
        or 0,
    )


@pytest.mark.parametrize(
    ("kind", "values"),
    [
        ("buildings", {"location_number": 1, "building_value": "NaN"}),
        ("buildings", {"location_number": 1, "building_value": "-5"}),
        ("buildings", {"location_number": 1, "building_value": "1e20"}),
        ("buildings", {"location_number": 1, "building_value": "Infinity"}),
        ("buildings", {"location_number": 1, "protection_class": "11"}),
        (
            "locations",
            {"street": "1 Main St", "city": "Austin", "state": "Colorado", "postal_code": "1"},
        ),
        (
            "locations",
            {"street": "1 Main St", "city": "Austin", "state": "TX", "postal_code": "7" * 11},
        ),
        ("exposures", {"line": "general_liability", "measure": "sales", "amount": "-5"}),
    ],
)
def test_a_row_by_hand_that_cannot_be_held_answers_422_naming_the_field(
    client: TestClient,
    db: Session,
    sign_in: SignIn,
    person: Callable[[RoleKey], User],
    kind: str,
    values: dict[str, Any],
) -> None:
    submission = _submission(db, ["property", "general_liability"])
    rows.add(
        db, submission, "locations",
        {"street": "2 Test St", "city": "Austin", "state": "TX", "postal_code": "78701"},
        person(RoleKey.UNDERWRITER),
    )  # fmt: skip
    db.commit()
    before = _counts(db, submission)
    response = client.post(
        f"/api/submissions/{submission.id}/rows/{kind}",
        headers=sign_in("priya"),
        json={"values": values},
    )
    assert response.status_code == 422, response.text
    assert response.json()["detail"].startswith("Not a valid ")
    db.expire_all()
    assert _counts(db, submission) == before


def test_a_value_entered_or_a_record_added_by_hand_is_refused_the_same_way(
    db: Session, person: Callable[[RoleKey], User]
) -> None:
    user = person(RoleKey.UNDERWRITER)
    submission = _submission(db, ["commercial_auto"])
    for path, value in (
        ("insured.employees", "-5"),
        ("insured.annual_revenue", "NaN"),
        ("insured.annual_payroll", "1e20"),
        ("coverage.commercial_auto.governing_state", "Colorado"),
    ):
        with pytest.raises(facts.ValueRefused, match="Not a valid"):
            facts.enter_value(db, submission, path, value, user)
    with pytest.raises(facts.ValueRefused, match=r"less than 1"):
        facts.add_record(
            db, submission, "vehicles", {"vehicle_type": "private_passenger", "count": "0"}, user
        )
    with pytest.raises(facts.ValueRefused, match="Not a valid"):
        facts.add_record(db, submission, "claims", {"claim_number": "C-1", "paid": "NaN"}, user)


def test_a_negative_paid_amount_by_hand_is_kept_and_flagged(
    db: Session, person: Callable[[RoleKey], User]
) -> None:
    user = person(RoleKey.UNDERWRITER)
    submission = _submission(db, ["general_liability"])
    claim = facts.add_record(
        db, submission, "claims", {"claim_number": "C-2", "paid": "(1,250)", "reserved": "0"}, user
    )
    assert claim.paid == Decimal("-1250.00")
    by_field = {
        f.field: f for f in db.scalars(select(Fact).where(Fact.subject_id == claim.id)).all()
    }
    assert by_field["paid"].flags == [fields.negative_flag(PAID)]  # type: ignore[arg-type]
    assert by_field["reserved"].flags == []


# -- a reader's or a delivery's value ----------------------------------------------------


def test_a_reader_keeps_what_is_out_of_range_flagged_and_drops_what_cannot_be_held() -> None:
    result = ExtractionResult(
        provider="Ingestor",
        version="2.1",
        values=[
            ExtractedValue(field="insured.legal_name", value="Limits Bakery LLC"),
            ExtractedValue(field="insured.annual_revenue", value="NaN"),
            ExtractedValue(field="insured.annual_payroll", value="1e20"),
            ExtractedValue(field="insured.state", value="Colorado"),
            ExtractedValue(field="insured.employees", value="-5"),
            ExtractedValue(field="claims[0].claim_number", value="C-3"),
            ExtractedValue(field="claims[0].paid", value="(5,000)"),
            ExtractedValue(field="claims[0].reserved", value="2500"),
        ],
    )
    values, findings = checks.check_result(None, None, result)
    by_path = {v.path.text: v for v in values}
    invalid = {f.fields[0] for f in findings if f.code == "invalid_value"}
    assert invalid == {"insured.annual_revenue", "insured.annual_payroll", "insured.state"}
    assert not invalid & set(by_path)

    employees = by_path["insured.employees"]
    assert employees.value == -5
    assert [f.code for f in findings if f.fields == ["insured.employees"]] == ["out_of_range"]
    assert any("out of range" in flag for flag in employees.flags)

    paid = by_path["claims[0].paid"]
    assert paid.value == Decimal("-5000.00")
    assert fields.negative_flag(PAID) in paid.flags  # type: ignore[arg-type]
    assert [f.code for f in findings if f.fields == ["claims[0].paid"]] == ["negative_value"]
    reserved = by_path["claims[0].reserved"]
    assert not [flag for flag in reserved.flags if "negative" in flag]


def test_a_negative_override_is_flagged_and_a_corrected_one_is_not(
    client: TestClient,
    sign_in: SignIn,
    db: Session,
    upload: Upload,
    model: AnswerKeyModel,
    inbox: Inbox,
) -> None:
    submission_id = str(upload(inbox.standard)["submissions"][0]["id"])
    headers = sign_in("priya")
    body = client.get(f"/api/submissions/{submission_id}/facts", headers=headers).json()

    def find(subject: str, field: str) -> dict[str, Any]:
        return next(
            f for f in body["facts"] if f["subject_type"] == subject and f["field"] == field
        )

    for subject, field, value in (
        ("building", "building_value", "NaN"),
        ("building", "building_value", "1e20"),
        ("building", "building_value", "-5"),
        ("building", "protection_class", "11"),
        ("insured", "state", "Colorado"),
    ):
        fact = find(subject, field)
        response = client.post(
            f"/api/facts/{fact['id']}/override",
            headers=headers,
            json={"value": value, "reason": "testing"},
        )
        assert response.status_code == 422, (field, value, response.text)
        assert response.json()["detail"].startswith("Not a valid ")

    # A reader's out-of-range flag goes when a person corrects the value into range.
    stories = db.get_one(Fact, uuid.UUID(find("building", "stories")["id"]))
    flag = fields.out_of_range_flag("buildings[0].stories", -1, "Stories cannot be less than 0")
    stories.flags = [*stories.flags, flag]
    db.commit()
    corrected_stories = client.post(
        f"/api/facts/{stories.id}/override",
        headers=headers,
        json={"value": "2", "reason": "Two stories"},
    )
    assert corrected_stories.status_code == 200, corrected_stories.text
    db.expire_all()
    assert flag not in db.get_one(Fact, stories.id).flags

    paid = find("loss", "paid")
    negative = client.post(
        f"/api/facts/{paid['id']}/override",
        headers=headers,
        json={"value": "-750", "reason": "A recovery"},
    )
    assert negative.status_code == 200, negative.text
    db.expire_all()
    stored = db.get_one(Fact, uuid.UUID(paid["id"]))
    assert fields.negative_flag(PAID) in stored.flags  # type: ignore[arg-type]
    corrected = client.post(
        f"/api/facts/{paid['id']}/override",
        headers=headers,
        json={"value": "750", "reason": "Not a recovery"},
    )
    assert corrected.status_code == 200, corrected.text
    db.expire_all()
    stored = db.get_one(Fact, uuid.UUID(paid["id"]))
    assert fields.negative_flag(PAID) not in stored.flags  # type: ignore[arg-type]


def test_the_synthetic_book_holds_only_values_the_fields_accept(db: Session) -> None:
    """Every value the seed wrote reads again as its type and is in range or flagged."""
    seen = 0
    for fact in db.scalars(select(Fact).where(Fact.value.is_not(None)).limit(20000)):
        found = fields.spec_for_fact(fact.subject_type, fact.field)
        if found is None or fact.value in (None, "") or isinstance(fact.value, list | dict | bool):
            continue
        spec = found[1]
        typed = fields.coerce(spec, fact.value)
        assert fields.out_of_range(spec, typed) is None, (fact.subject_type, fact.field, typed)
        seen += 1
    assert seen > 100


def _vin(prefix: str, year_code: str) -> str:
    body = f"{prefix}0{year_code}A123456"
    return body[:8] + vin_module.check_digit(body) + body[9:]


def test_a_corrected_identification_number_is_taken_as_rows_by_hand_take_one(
    client: TestClient, db: Session, sign_in: SignIn, person: Callable[[RoleKey], User]
) -> None:
    user = person(RoleKey.UNDERWRITER)
    submission = _submission(db, ["commercial_auto"])
    first = rows.add(db, submission, "vehicle_list", {"vin": _vin("5ZXLAMB1", "L")}, user)
    second = rows.add(db, submission, "vehicle_list", {"vin": _vin("5ZXLAMB2", "L")}, user)
    fact = db.scalars(select(Fact).where(Fact.subject_id == first.id, Fact.field == "vin")).one()
    db.commit()
    headers = sign_in("priya")

    def override(value: str) -> Any:
        return client.post(
            f"/api/facts/{fact.id}/override",
            headers=headers,
            json={"value": value, "reason": "Per the schedule"},
        )

    assert override("1" * 18).status_code == 422
    assert override(second.vin).status_code == 409
    fixed = _vin("5ZXLAMB3", "M")
    spaced = f"{fixed[:3]}-{fixed[3:]}".lower()
    response = override(spaced)
    assert response.status_code == 200, response.text
    db.expire_all()
    assert db.get_one(Vehicle, first.id).vin == fixed


# -- what a model sent, kept as raw JSON -------------------------------------------------


def test_raw_output_keeps_what_the_database_can_hold() -> None:
    raw = {"values": [{"field": "insured.legal_name", "value": "A\x00B \ud800C", "page": 1}]}
    safe = fields.json_safe(raw)
    assert safe == {"values": [{"field": "insured.legal_name", "value": "A�B �C", "page": 1}]}
    assert fields.json_safe({"plain": ["text", 3, None]}) == {"plain": ["text", 3, None]}


def test_a_safe_value_is_stored_where_the_raw_one_is_not(
    db: Session, person: Callable[[RoleKey], User]
) -> None:
    submission = _submission(db, ["general_liability"])
    fact = facts.person_fact(
        db, submission, "insured", submission.insured_id, "dba",
        fields.json_safe("Nul\x00 Bakery"), person(RoleKey.UNDERWRITER),
    )  # fmt: skip
    db.flush()
    db.refresh(fact)
    assert fact.value == "Nul� Bakery"


def test_an_email_name_the_column_cannot_hold_is_cut_and_flagged(db: Session) -> None:
    from app.enums import EmailSource
    from app.intake import pipeline
    from app.models import InboundEmail, Producer

    broker = db.scalars(select(Broker).order_by(Broker.name).limit(1)).one()
    producer = db.scalars(select(Producer).where(Producer.broker_id == broker.id)).first()
    email = InboundEmail(
        organisation_id=broker.organisation_id,
        source=EmailSource.MAILBOX,
        sender="broker@harbour-brokers.example",
        subject="New submission",
        body="Please quote.",
        received_at=datetime.now(UTC),
        storage_key="test/limits.eml",
        size_bytes=1,
        sha256="1" * 64,
        reading={"by": "model", "prompt_version": "email-1", "model": "m", "confidence": 0.9},
    )
    db.add(email)
    db.flush()
    given = "Kiln\x00 " + "Glassworks " * 40
    submission = pipeline._create_submission(
        db, email, broker, producer, {"insured_name": given, "lines": []}, simulated=False
    )
    db.flush()
    name = submission.insured.legal_name
    assert len(name) <= 300 and "\x00" not in name
    fact = db.scalars(
        select(Fact).where(Fact.subject_id == submission.insured_id, Fact.field == "legal_name")
    ).one()
    assert fact.value == name and fact.flags
