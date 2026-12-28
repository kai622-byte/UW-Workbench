"""Ingestion as one replaceable stage: the delivery route, sender keys,
landing through the same checks and writer, and the seed's deliveries."""

from __future__ import annotations

import base64
import hashlib
import json
import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Any

import pytest
import time_machine
from app import storage
from app.enums import DeliveryStatus, DocumentType, Evidence, FactSource, Stage
from app.ingestion.keys import KEY_HEADER
from app.models import (
    Building,
    Document,
    Fact,
    IngestionDelivery,
    Location,
    Submission,
    VehicleGroup,
)
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session
from uw_synth import Dataset
from uw_synth.deliver import (
    _PLANTED_FIELD,
    PRODUCT,
    dataset_for,
    deliveries,
    pick,
)

SignIn = Callable[[str], dict[str, str]]


@pytest.fixture(scope="module")
def batch(dataset: Dataset) -> dict[str, dict[str, Any]]:
    """A fresh batch (the seed delivered batch 0): one delivery in each line."""
    return dict(deliveries(dataset.seed, dataset.as_of, batch=1))


@pytest.fixture(scope="module")
def truth(dataset: Dataset) -> Dataset:
    return dataset_for(dataset.seed, dataset.as_of, 1)


@pytest.fixture
def key(client: TestClient, sign_in: SignIn) -> str:
    response = client.post(
        "/api/ingestion/senders",
        headers=sign_in("rowan"),
        json={"name": "Test sender", "product": PRODUCT},
    )
    assert response.status_code == 201, response.text
    issued: str = response.json()["key"]
    assert issued.startswith(response.json()["key_prefix"] + "_")
    return issued


def _post(client: TestClient, key: str | None, body: Any) -> Any:
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    headers = {"Content-Type": "application/json"}
    if key is not None:
        headers[KEY_HEADER] = key
    return client.post("/api/ingestion/deliveries", content=raw, headers=headers)


def _submission(db: Session, delivery: dict[str, Any]) -> Submission:
    return db.get_one(Submission, delivery["submission_id"])


def _fact(db: Session, submission: Submission, path: str) -> Fact:
    return db.scalars(
        select(Fact).where(Fact.submission_id == submission.id, Fact.source_path == path)
    ).one()


# -- keys -------------------------------------------------------------------------------


def test_no_key_a_wrong_key_and_a_revoked_key_are_refused(
    client: TestClient, sign_in: SignIn, db: Session, key: str, batch: dict[str, Any]
) -> None:
    body = batch["general_liability"]
    before = db.scalar(select(func.count()).select_from(IngestionDelivery))
    assert _post(client, None, body).status_code == 401
    assert _post(client, key[:-4] + "abcd", body).status_code == 401
    assert _post(client, "not-a-key", body).status_code == 401

    admin = sign_in("rowan")
    sender = client.get("/api/ingestion/senders", headers=admin).json()[-1]
    assert "key" not in sender or sender["key"] is None, "a key is shown only when issued"
    revoked = client.post(f"/api/ingestion/senders/{sender['id']}/revoke", headers=admin)
    assert revoked.json()["active"] is False
    assert _post(client, key, body).status_code == 401
    assert db.scalar(select(func.count()).select_from(IngestionDelivery)) == before

    # A new key works again; the revoked one still does not.
    fresh = client.post(f"/api/ingestion/senders/{sender['id']}/key", headers=admin).json()
    assert fresh["active"] is True and fresh["key"] != key
    assert _post(client, key, body).status_code == 401
    assert _post(client, fresh["key"], body).status_code == 201


def test_the_key_is_stored_only_as_a_hash(db: Session, key: str) -> None:
    from app.models import IngestionSender

    sender = db.scalars(select(IngestionSender).where(IngestionSender.name == "Test sender")).one()
    assert sender.key_hash == hashlib.sha256(key.encode()).hexdigest()
    assert key not in json.dumps(
        {c.name: str(getattr(sender, c.name)) for c in sender.__table__.columns}
    ).replace(sender.key_hash, "")


# -- landing ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "line",
    ["general_liability", "commercial_auto", "workers_compensation", "excess", "property"],
)
def test_a_delivery_in_each_line_lands_as_a_submission(
    client: TestClient, db: Session, key: str, batch: dict[str, Any], line: str
) -> None:
    response = _post(client, key, batch[line])
    assert response.status_code == 201, response.text
    out = response.json()
    assert out["status"] == "processed", out
    assert out["value_count"] > 10
    submission = _submission(db, out)
    assert submission.stage == Stage.EXTRACTED
    assert line in submission.lines
    assert submission.simulated is False  # a delivery never marks one (depth contract A20)
    assert submission.broker is not None and submission.producer is not None

    # Facts name the delivery and the product, through the same writer as a reading.
    delivered = db.scalars(select(Fact).where(Fact.submission_id == submission.id)).all()
    assert delivered and all(
        f.source_type == FactSource.DELIVERY
        and str(f.delivery_id) == out["id"]
        and f.provider == PRODUCT
        and f.provider_version == batch[line]["product_version"]
        for f in delivered
    )
    # The documents it carried are stored as originals, and typed by what they hold.
    documents = db.scalars(select(Document).where(Document.submission_id == submission.id)).all()
    assert {str(d.delivery_id) for d in documents} == {out["id"]}
    assert DocumentType.APPLICATION in {d.type for d in documents}
    assert DocumentType.LOSS_RUN in {d.type for d in documents}
    for document in documents:
        sent = next(d for d in batch[line]["documents"] if d["name"] == document.filename)
        assert storage.get_store().get(document.storage_key) == base64.b64decode(
            sent["content_base64"]
        )
        assert document.inbound_email_id is None


@pytest.mark.parametrize(
    ("received", "year"),
    [
        ("2026-12-16T17:00Z", 2026),
        # In UTC it is the new year, and in the office December 31, 19:00 and 23:59.
        ("2027-01-01T00:00Z", 2026),
        ("2027-01-01T04:59Z", 2026),
        ("2027-01-01T05:00Z", 2027),
    ],
)
def test_a_delivery_is_numbered_in_the_office_s_year(
    client: TestClient, db: Session, key: str, batch: dict[str, Any], received: str, year: int
) -> None:
    db.execute(text("set local timezone to 'UTC'"))  # as on Azure, whatever this server has
    with time_machine.travel(datetime.fromisoformat(received)):
        out = _post(client, key, batch["property"]).json()
    assert _submission(db, out).reference.startswith(f"SUB-{year}-")


def test_a_delivered_document_came_with_its_values_and_is_not_read_again(
    client: TestClient,
    db: Session,
    key: str,
    batch: dict[str, Any],
    sign_in: Callable[[str], dict[str, str]],
) -> None:
    out = _post(client, key, batch["general_liability"]).json()
    submission = _submission(db, out)
    document = next(
        d
        for d in db.scalars(select(Document).where(Document.submission_id == submission.id))
        if d.type == DocumentType.APPLICATION
    )
    headers = sign_in("dexter")
    typed = client.post(
        f"/api/documents/{document.id}/type", headers=headers, json={"type": "loss_run"}
    )
    assert typed.status_code == 409
    assert client.post(f"/api/documents/{document.id}/extract", headers=headers).status_code == 409
    db.expire_all()
    assert db.get_one(Document, document.id).type == DocumentType.APPLICATION
    assert db.get_one(Document, document.id).runs == []


def test_commercial_auto_brings_its_vehicles_state_and_limit_unevidenced(
    client: TestClient, db: Session, key: str, batch: dict[str, Any], truth: Dataset
) -> None:
    out = _post(client, key, batch["commercial_auto"]).json()
    submission = _submission(db, out)
    source = pick(truth, 1)["commercial_auto"]
    auto = source.requested_coverage.commercial_auto
    assert auto is not None
    assert submission.requested_coverage["commercial_auto"] == {
        "governing_state": auto.governing_state,
        "liability_limit": str(auto.liability_limit),
    }
    groups = db.scalars(
        select(VehicleGroup).where(VehicleGroup.submission_id == submission.id)
    ).all()
    assert sorted((g.vehicle_type, g.truck_size, g.radius, g.count) for g in groups) == sorted(
        (g.vehicle_type, g.truck_size, g.radius, g.count) for g in source.vehicle_groups
    )
    state = _fact(db, submission, "coverage.commercial_auto.governing_state")
    assert state.evidence == Evidence.UNEVIDENCED and state.document_id is None
    assert "The provider gave no page, cell or quote for this value" in state.flags
    # A value read from a delivered document is checked against its page, and verified.
    name = _fact(db, submission, "insured.legal_name")
    assert name.evidence == Evidence.VERIFIED and name.document_id is not None
    assert name.page == 1 and name.quote == submission.insured.legal_name
    codes = [f["code"] for f in out["findings"]]
    assert "unevidenced" in codes


def test_property_brings_its_locations_and_buildings(
    client: TestClient, db: Session, key: str, batch: dict[str, Any], truth: Dataset
) -> None:
    out = _post(client, key, batch["property"]).json()
    submission = _submission(db, out)
    source = pick(truth, 1)["property"]
    locations = db.scalars(select(Location).where(Location.submission_id == submission.id)).all()
    assert len(locations) == len(source.locations)
    buildings = db.scalars(
        select(Building).where(Building.location_id.in_([loc.id for loc in locations]))
    ).all()
    assert len(buildings) == sum(len(loc.buildings) for loc in source.locations)
    expected = {
        (loc.number, b.number): b.building_value for loc in source.locations for b in loc.buildings
    }
    by_id = {loc.id: loc.number for loc in locations}
    assert {(by_id[b.location_id], b.number): b.building_value for b in buildings} == expected
    # A statement of values' cell is checked like a document's.
    value = _fact(db, submission, "buildings[0].building_value")
    assert value.evidence == Evidence.VERIFIED and value.cell is not None


def test_a_failed_check_is_a_finding_and_a_flag_and_the_value_is_kept(
    client: TestClient, db: Session, key: str, batch: dict[str, Any], truth: Dataset
) -> None:
    out = _post(client, key, batch["general_liability"]).json()
    submission = _submission(db, out)
    planted = _fact(db, submission, _PLANTED_FIELD)
    assert planted.evidence == Evidence.NOT_FOUND
    assert any("was not found" in flag for flag in planted.flags)
    source = pick(truth, 1)["general_liability"]
    insured = next(i for i in truth.insureds if i.id == source.insured_id)
    assert submission.insured.annual_revenue == insured.annual_revenue
    found = [f for f in out["findings"] if f["code"] == "evidence_not_found"]
    assert found and found[0]["fields"] == [_PLANTED_FIELD]
    assert found[0]["document"].endswith("_application.pdf")


def test_the_same_external_id_twice_makes_one_submission(
    client: TestClient, db: Session, key: str, batch: dict[str, Any]
) -> None:
    first = _post(client, key, batch["excess"])
    again = _post(client, key, batch["excess"])
    assert (first.status_code, again.status_code) == (201, 200)
    first_out, again_out = first.json(), again.json()
    assert datetime.fromisoformat(first_out.pop("received_at")) == datetime.fromisoformat(
        again_out.pop("received_at")
    )
    assert again_out == first_out
    assert (
        db.scalar(
            select(func.count())
            .select_from(IngestionDelivery)
            .where(IngestionDelivery.external_id == batch["excess"]["external_id"])
        )
        == 1
    )


def test_the_stored_body_is_byte_for_byte_what_was_sent(
    client: TestClient, db: Session, key: str, batch: dict[str, Any]
) -> None:
    # Spacing and key order as an outside product happened to send them.
    raw = json.dumps(batch["workers_compensation"], indent=3, sort_keys=True).encode()
    out = _post(client, key, raw).json()
    delivery = db.get_one(IngestionDelivery, out["id"])
    assert storage.get_store().get(delivery.storage_key) == raw
    assert delivery.sha256 == hashlib.sha256(raw).hexdigest()


def test_a_body_not_in_the_published_shape_is_refused_and_not_stored(
    client: TestClient, db: Session, key: str
) -> None:
    before = db.scalar(select(func.count()).select_from(IngestionDelivery))
    assert _post(client, key, b"not json").status_code == 422
    response = _post(client, key, {"external_id": "x-1", "product": "P", "values": []})
    assert response.status_code == 422
    assert "broker" in response.json()["detail"]
    assert db.scalar(select(func.count()).select_from(IngestionDelivery)) == before


# -- what waits for a person --------------------------------------------------------------


def _small(external_id: str, email: str, values: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "external_id": external_id,
        "product": PRODUCT,
        "product_version": "2.1",
        "broker": {"name": "Somebody", "email": email},
        "values": values,
    }


def test_an_unknown_broker_waits_for_a_person_who_names_the_broker(
    client: TestClient, sign_in: SignIn, db: Session, key: str
) -> None:
    body = _small(
        "unknown-1",
        "someone@nowhere-brokers.example",
        [
            {"path": "insured.legal_name", "value": "Quarrymoor Bakeries LLC"},
            {"path": "submission.lines", "value": ["workers_compensation"]},
            {"path": "coverage.workers_compensation.governing_state", "value": "OH"},
        ],
    )
    out = _post(client, key, body).json()
    assert out["status"] == "received" and out["submission_id"] is None
    assert "not a known broker contact" in out["error"]
    assert [f["code"] for f in out["findings"]] == ["unknown_broker"]

    admin = sign_in("rowan")
    listed = client.get("/api/ingestion/deliveries", headers=admin, params={"q": "unknown-1"})
    assert listed.json()["items"][0]["waiting"] is True
    assert listed.json()["waiting"] >= 1

    broker = client.get("/api/ingestion/brokers", headers=admin).json()[0]
    taken = client.post(
        f"/api/ingestion/deliveries/{out['id']}/retry",
        headers=admin,
        json={"broker_id": broker["id"]},
    )
    assert taken.status_code == 200, taken.text
    row = taken.json()
    assert row["status"] == "processed" and row["insured_name"] == "Quarrymoor Bakeries LLC"
    submission = db.get_one(Submission, row["submission_id"])
    assert str(submission.broker_id) == broker["id"]
    assert submission.lines == ["workers_compensation"]
    assert submission.requested_coverage == {"workers_compensation": {"governing_state": "OH"}}
    # Taken in once is enough.
    again = client.post(f"/api/ingestion/deliveries/{out['id']}/retry", headers=admin, json={})
    assert again.status_code == 409


def test_an_unreadable_value_waits_for_a_person_with_the_reason(
    client: TestClient, db: Session, key: str, dataset: Dataset
) -> None:
    producer = dataset.brokers[0].producers[0]
    body = _small(
        "unreadable-1",
        producer.email,
        [
            {"path": "insured.legal_name", "value": "Tollgate Joinery Co"},
            {"path": "coverage.excess.limit", "value": "five million"},
            {"path": "coverage.excess.governing_state", "value": "PA"},
            {"path": "vehicles[0].vehicle_type", "value": "trucks"},
        ],
    )
    out = _post(client, key, body).json()
    assert out["status"] == "processed"
    submission = _submission(db, out)
    reasons = [a for a in submission.attention if a["code"] == "delivery_unreadable"]
    assert {r["fields"][0] for r in reasons} == {
        "coverage.excess.limit",
        "vehicles[0].vehicle_type",
    }
    assert all(r["message"].startswith(f"{PRODUCT} 2.1 delivered something") for r in reasons)
    # The lines its values speak of; the excess line, as its limit was not read.
    assert submission.lines == ["commercial_auto", "excess"]
    assert submission.requested_coverage == {"excess": {"governing_state": "PA"}}


def test_values_that_cannot_be_held_wait_for_a_person_and_the_rest_lands(
    client: TestClient, db: Session, key: str, dataset: Dataset
) -> None:
    """Depth contract 13: no value a delivery sends answers 500 or fails the delivery."""
    producer = dataset.brokers[0].producers[0]
    body = _small(
        "limits-1",
        producer.email,
        [
            {"path": "insured.legal_name", "value": "Limekiln Glassworks LLC"},
            {"path": "insured.annual_revenue", "value": "NaN"},
            {"path": "insured.annual_payroll", "value": "1e20"},
            {"path": "insured.state", "value": "Colorado"},
            {"path": "insured.employees", "value": "-5"},
            {"path": "coverage.excess.limit", "value": float("nan")},
            {"path": "coverage.excess.governing_state", "value": "pa"},
        ],
    )
    response = _post(client, key, body)  # json.dumps writes the bare token NaN
    assert response.status_code < 500, response.text
    out = response.json()
    assert out["status"] == "processed", out
    submission = _submission(db, out)
    waiting = {a["fields"][0] for a in submission.attention if a["code"] == "delivery_unreadable"}
    assert waiting == {
        "insured.annual_revenue",
        "insured.annual_payroll",
        "insured.state",
        "coverage.excess.limit",
    }
    assert submission.insured.annual_revenue is None and submission.insured.state is None
    assert submission.insured.employees == -5
    assert any("out of range" in flag for flag in _fact(db, submission, "insured.employees").flags)
    assert submission.requested_coverage == {"excess": {"governing_state": "PA"}}


def test_a_range_its_column_cannot_hold_and_a_long_name_still_land(
    client: TestClient, db: Session, key: str, dataset: Dataset
) -> None:
    producer = dataset.brokers[0].producers[0]
    long_name = "Limekiln " + "Glassworks " * 30 + "LLC"
    body = _small(
        "limits-2",
        producer.email,
        [
            {"path": "insured.legal_name", "value": long_name},
            {"path": "submission.lines", "value": ["property", "commercial_auto"]},
            {"path": "locations[0].number", "value": 1},
            {"path": "locations[0].street", "value": "1 Kiln Row"},
            {"path": "locations[0].city", "value": "Dayton"},
            {"path": "locations[0].state", "value": "OH"},
            {"path": "locations[0].postal_code", "value": "45402"},
            {"path": "buildings[0].location_number", "value": 1},
            {"path": "buildings[0].protection_class", "value": 11},
            {"path": "buildings[0].building_value", "value": "900000"},
            {"path": "vehicles[0].vehicle_type", "value": "private passenger"},
            {"path": "vehicles[0].count", "value": 0},
        ],
    )
    response = _post(client, key, body)
    assert response.status_code < 500, response.text
    out = response.json()
    assert out["status"] == "processed", out
    submission = _submission(db, out)
    assert submission.insured.legal_name == long_name.strip()[:300]
    waiting = {a["fields"][0] for a in submission.attention if a["code"] == "delivery_unreadable"}
    assert {
        "insured.legal_name",
        "buildings[0].protection_class",
        "vehicles[0].count",
    } <= waiting


def test_a_delivery_without_an_insured_is_rejected(
    client: TestClient, key: str, dataset: Dataset
) -> None:
    body = _small(
        "no-insured-1",
        dataset.brokers[0].producers[0].email,
        [{"path": "coverage.excess.governing_state", "value": "PA"}],
    )
    out = _post(client, key, body).json()
    assert out["status"] == "rejected" and out["submission_id"] is None
    assert out["findings"][0]["code"] == "no_insured"


# -- the list and the seed -------------------------------------------------------------


def test_the_list_sorts_filters_and_searches(client: TestClient, sign_in: SignIn) -> None:
    admin = sign_in("rowan")
    page = client.get(
        "/api/ingestion/deliveries",
        headers=admin,
        params={"status": "processed", "sort": "external_id", "order": "asc"},
    ).json()
    ids = [row["external_id"] for row in page["items"]]
    assert ids == sorted(ids) and page["total"] == len(ids) >= 5
    row = page["items"][0]
    assert row["sender_name"] and row["submission_reference"] and row["insured_name"]
    found = client.get(
        "/api/ingestion/deliveries", headers=admin, params={"q": row["submission_reference"]}
    ).json()
    assert [r["id"] for r in found["items"]] == [row["id"]]


def test_the_seed_delivered_one_submission_in_each_line(db: Session) -> None:
    seeded = db.scalars(select(IngestionDelivery)).all()
    assert len(seeded) == 5
    assert {d.status for d in seeded} == {DeliveryStatus.PROCESSED}
    submissions = [db.get_one(Submission, d.submission_id) for d in seeded]
    lines = {line for s in submissions for line in s.lines}
    assert lines >= {
        "general_liability",
        "commercial_auto",
        "workers_compensation",
        "excess",
        "property",
    }
    # The later seed steps took them on from "extracted", like any other.
    assert all(s.stage != Stage.RECEIVED for s in submissions)


def test_a_key_speaks_for_its_own_product_only(
    client: TestClient, db: Session, key: str, batch: dict[str, Any]
) -> None:
    before = db.scalar(select(func.count()).select_from(IngestionDelivery))
    body = {**batch["excess"], "product": "Another ingestor"}
    response = _post(client, key, body)
    assert response.status_code == 422
    assert "issued for" in response.json()["detail"]
    too_long = {**batch["excess"], "product_version": "9" * 101}
    assert _post(client, key, too_long).status_code == 422
    assert db.scalar(select(func.count()).select_from(IngestionDelivery)) == before


def test_a_contact_that_fits_two_brokers_waits_for_a_person(
    client: TestClient, db: Session, key: str
) -> None:
    from app.models import Broker

    first, second = db.scalars(select(Broker).order_by(Broker.name).limit(2)).all()
    second.email_domain = first.email_domain
    db.flush()
    body = _small(
        "two-brokers-1",
        f"somebody.new@{first.email_domain}",
        [{"path": "insured.legal_name", "value": "Brackenholt Dairy Co"}],
    )
    out = _post(client, key, body).json()
    assert out["status"] == "received" and out["submission_id"] is None
    assert "more than one broker" in out["error"]


def test_a_delivery_cannot_mark_an_estimate(
    client: TestClient, db: Session, key: str, batch: dict[str, Any]
) -> None:
    """Only a person marks an estimate (depth contract T8): a value sent marked lands
    unmarked, and the delivery says so."""
    body = json.loads(json.dumps(batch["general_liability"]))
    path = "coverage.general_liability.expiring_premium"
    body["values"] = [v for v in body["values"] if v["path"] != path]
    body["values"].append({"path": path, "value": "41000", "estimated": True})
    response = _post(client, key, body)
    assert response.status_code == 201, response.text
    out = response.json()
    submission = _submission(db, out)
    fact = db.scalars(
        select(Fact).where(
            Fact.submission_id == submission.id,
            Fact.field == "requested_coverage.general_liability.expiring_premium",
        )
    ).one()
    assert fact.estimated is False and fact.source_type == FactSource.DELIVERY
    delivery = db.get_one(IngestionDelivery, uuid.UUID(out["id"]))
    assert [f["code"] for f in delivery.findings if f["code"] == "estimated_not_taken"] == [
        "estimated_not_taken"
    ]
