"""The review screen's API: facts with their source, confirm, override with a reason."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest
from app.enums import FactStatus, Stage
from app.models import ActivityEvent, Building, Fact, Submission
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from uw_evals.answer_key_model import AnswerKeyModel
from uw_evals.dataset import SampleInbox as Inbox

Upload = Callable[..., dict[str, Any]]
SignIn = Callable[[str], dict[str, str]]


@pytest.fixture
def submission_id(upload: Upload, model: AnswerKeyModel, inbox: Inbox) -> str:
    return str(upload(inbox.standard)["submissions"][0]["id"])


def _facts(client: TestClient, headers: dict[str, str], submission_id: str) -> dict[str, Any]:
    response = client.get(f"/api/submissions/{submission_id}/facts", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def _find(body: dict[str, Any], subject: str, field: str) -> dict[str, Any]:
    return next(f for f in body["facts"] if f["subject_type"] == subject and f["field"] == field)


def test_facts_are_listed_with_their_source(
    client: TestClient, sign_in: SignIn, submission_id: str, inbox: Inbox
) -> None:
    body = _facts(client, sign_in("ignatius"), submission_id)  # anyone who can read
    assert body["counts"] == {"proposed": len(body["facts"]), "confirmed": 0, "overridden": 0}
    assert body["needs_attention"] == 0
    # One confidence figure per kind of reading, over the values it read.
    sure = {c["slot"]: c for c in body["confidence"]}
    assert set(sure) == {"submission_documents", "loss_runs"}
    for summary in sure.values():
        assert 0 < Decimal(summary["confidence"]) <= 1
        assert 0 <= summary["low"] <= summary["values"]
    read = [f for f in body["facts"] if f["provider"] == "builtin"]
    assert sum(c["values"] for c in sure.values()) == len(read)

    documents = client.get(
        f"/api/submissions/{submission_id}/documents", headers=sign_in("ignatius")
    ).json()
    by_id = {d["id"]: d for d in documents}

    name = _find(body, "insured", "legal_name")
    _, insured = inbox.truth(inbox.standard.submission_references[0])
    assert name["value"] == insured.legal_name
    assert name["label"] == "Legal name" and name["subject_label"] == "Insured"
    assert by_id[name["document_id"]]["type"] == "application"
    assert name["page"] == 1 and name["quote"] == insured.legal_name
    assert name["provider"] == "builtin" and name["provider_version"]
    assert name["evidence"] == "verified" and name["status"] == "proposed"

    # Records are named the way a person would name them, and listed in reading order.
    labels = [f["subject_label"] for f in body["facts"]]
    assert labels[0] == "Insured"
    assert "Location 1, building 1" in labels
    assert any(label.startswith("Claim ") for label in labels) or not any(
        f["subject_type"] == "loss" for f in body["facts"]
    )
    building = _find(body, "building", "construction_type")
    assert building["value_type"] == "choice" and "frame" in building["choices"]
    assert by_id[building["document_id"]]["type"] == "statement_of_values"

    detail = client.get(f"/api/submissions/{submission_id}", headers=sign_in("ignatius")).json()
    assert detail["fact_counts"]["proposed"] == len(body["facts"])
    assert detail["document_count"] == 3 and detail["attention"] == []


def test_review_is_allowed_by_role_and_reported_in_allowed_actions(
    client: TestClient, sign_in: SignIn, submission_id: str
) -> None:
    def may(who: str) -> bool:
        detail = client.get(f"/api/submissions/{submission_id}", headers=sign_in(who)).json()
        action = next(a for a in detail["allowed_actions"] if a["name"] == "review_facts")
        assert action["needs_person"] is True
        return bool(action["allowed"])

    fact = _find(_facts(client, sign_in("priya"), submission_id), "insured", "tax_id")
    for who, allowed in [
        ("priya", True),
        ("dexter", True),
        ("constance", True),
        ("ignatius", False),
        ("rowan", False),
    ]:
        assert may(who) is allowed
        if not allowed:
            for url, body in [
                (f"/api/facts/{fact['id']}/confirm", None),
                (f"/api/facts/{fact['id']}/override", {"value": "00-1", "reason": "typo"}),
                (
                    f"/api/submissions/{submission_id}/facts/confirm",
                    {"fact_ids": [fact["id"]]},
                ),
            ]:
                response = client.post(url, headers=sign_in(who), json=body)
                assert response.status_code == 403, (who, url)


def test_confirming_a_fact_records_who_and_when(
    client: TestClient, sign_in: SignIn, submission_id: str, db: Session
) -> None:
    headers = sign_in("priya")
    fact = _find(_facts(client, headers, submission_id), "insured", "legal_name")
    response = client.post(f"/api/facts/{fact['id']}/confirm", headers=headers)
    assert response.status_code == 200
    confirmed = _find(response.json(), "insured", "legal_name")
    assert confirmed["status"] == "confirmed"
    assert confirmed["reviewed_by"] == "Priya Venkataraman" and confirmed["reviewed_at"]
    assert confirmed["value"] == fact["value"]
    assert response.json()["counts"]["confirmed"] == 1

    # It cannot be confirmed twice.
    assert client.post(f"/api/facts/{fact['id']}/confirm", headers=headers).status_code == 409
    event = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.submission_id == uuid.UUID(submission_id),
            ActivityEvent.action == "fact.confirmed",
        )
    ).one()
    assert event.actor_user_id is not None and event.details["fact_ids"] == [fact["id"]]


def test_overriding_needs_a_reason_keeps_the_original_and_updates_the_record(
    client: TestClient, sign_in: SignIn, submission_id: str, db: Session
) -> None:
    headers = sign_in("dexter")
    fact = _find(_facts(client, headers, submission_id), "building", "building_value")
    url = f"/api/facts/{fact['id']}/override"

    assert client.post(url, headers=headers, json={"value": "2500000"}).status_code == 422
    no_reason = client.post(url, headers=headers, json={"value": "2500000", "reason": " "})
    assert no_reason.status_code == 422
    not_money = client.post(url, headers=headers, json={"value": "lots", "reason": "typo"})
    assert not_money.status_code == 422
    same = client.post(url, headers=headers, json={"value": fact["value"], "reason": "same"})
    assert same.status_code == 409

    reason = "Broker confirmed by phone that the schedule was out of date"
    response = client.post(url, headers=headers, json={"value": "$2,500,000", "reason": reason})
    assert response.status_code == 200, response.text
    changed = next(f for f in response.json()["facts"] if f["id"] == fact["id"])
    assert changed["status"] == "overridden"
    assert changed["value"] == "2500000"
    assert changed["original_value"] == fact["value"]
    assert changed["override_reason"] == reason
    assert changed["reviewed_by"] == "Dexter Lindgren"
    # Where it was read from is still on the record.
    assert changed["document_id"] == fact["document_id"] and changed["quote"] == fact["quote"]

    building = db.get_one(Building, uuid.UUID(fact["subject_id"]))
    db.refresh(building)
    assert building.building_value == Decimal("2500000")

    # A second correction keeps the value that was first proposed.
    again = client.post(url, headers=headers, json={"value": 2600000, "reason": "Re-checked"})
    changed = next(f for f in again.json()["facts"] if f["id"] == fact["id"])
    assert changed["value"] == "2600000" and changed["original_value"] == fact["value"]

    events = db.scalars(
        select(ActivityEvent)
        .where(ActivityEvent.action == "fact.overridden")
        .order_by(ActivityEvent.occurred_at)
    ).all()
    assert [e.details["to"] for e in events] == ["2500000", "2600000"]
    assert events[0].details["from"] == fact["value"] and events[0].details["reason"] == reason
    assert events[0].details["provider"] == "builtin"


def test_overrides_reach_every_kind_of_record(
    client: TestClient, sign_in: SignIn, submission_id: str, db: Session
) -> None:
    headers = sign_in("constance")
    body = _facts(client, headers, submission_id)
    submission = db.get_one(Submission, uuid.UUID(submission_id))

    date_fact = _find(body, "submission", "effective_date")
    response = client.post(
        f"/api/facts/{date_fact['id']}/override",
        headers=headers,
        json={"value": "03/01/2027", "reason": "Broker moved the date"},
    )
    assert response.status_code == 200, response.text
    db.refresh(submission)
    assert submission.effective_date is not None
    assert submission.effective_date.isoformat() == "2027-03-01"

    coverage = next(f for f in body["facts"] if f["field"].startswith("requested_coverage."))
    assert coverage["subject_label"] == "Coverage requested"
    _, line, name = coverage["field"].split(".")
    response = client.post(
        f"/api/facts/{coverage['id']}/override",
        headers=headers,
        json={"value": "7500", "reason": "Per the broker's email"},
    )
    assert response.status_code == 200, response.text
    db.refresh(submission)
    assert submission.requested_coverage[line][name] == "7500"

    choice = _find(body, "building", "construction_type")
    bad = client.post(
        f"/api/facts/{choice['id']}/override",
        headers=headers,
        json={"value": "straw", "reason": "testing"},
    )
    assert bad.status_code == 422


def test_many_facts_are_confirmed_at_once(
    client: TestClient, sign_in: SignIn, submission_id: str, db: Session
) -> None:
    headers = sign_in("priya")
    body = _facts(client, headers, submission_id)
    ids = [f["id"] for f in body["facts"]]
    first = client.post(f"/api/facts/{ids[0]}/confirm", headers=headers)
    assert first.status_code == 200

    response = client.post(
        f"/api/submissions/{submission_id}/facts/confirm", headers=headers, json={"fact_ids": ids}
    )
    assert response.status_code == 200
    assert response.json()["counts"] == {"proposed": 0, "confirmed": len(ids), "overridden": 0}
    statuses = set(
        db.scalars(select(Fact.status).where(Fact.submission_id == uuid.UUID(submission_id)))
    )
    assert statuses == {FactStatus.CONFIRMED}
    events = db.scalars(select(ActivityEvent).where(ActivityEvent.action == "fact.confirmed")).all()
    assert sorted(len(e.details["fact_ids"]) for e in events) == [1, len(ids) - 1]


def test_seeded_facts_can_be_reviewed_too_but_not_on_an_ended_submission(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    headers = sign_in("priya")
    submission = db.scalars(
        select(Submission).where(Submission.stage == Stage.EXTRACTED).limit(1)
    ).one()
    body = _facts(client, headers, str(submission.id))
    fact = body["facts"][0]
    assert fact["provider"] == "synthetic-seed" and fact["document_id"] is None

    submission.stage = Stage.DECLINED
    db.flush()
    response = client.post(f"/api/facts/{fact['id']}/confirm", headers=headers)
    assert response.status_code == 409
    assert "declined" in response.json()["detail"]
