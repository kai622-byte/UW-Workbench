"""Removing a broker nothing refers to from the list of brokers."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any

import pytest
from app import brokers
from app.enums import LetterStatus, RoleKey
from app.models import (
    ActivityEvent,
    Base,
    Broker,
    BrokerOffice,
    BrokerOfRecordLetter,
    Insured,
    Organisation,
    Producer,
    Submission,
    User,
)
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select, text
from sqlalchemy.orm import Session

SignIn = Callable[[str], dict[str, str]]
Person = Callable[[RoleKey], User]

LIST = "/api/brokers"
INTAKE_LIST = "/api/intake/brokers"
CONTACT = "imogen.vale@harrowgate.example"


def _remove(broker_id: Any) -> str:
    return f"/api/brokers/{broker_id}/remove"


def _added(client: TestClient, sign_in: SignIn, name: str = "Harrowgate Risk Partners") -> Any:
    response = client.post(
        INTAKE_LIST,
        headers=sign_in("dexter"),
        json={
            "name": name,
            "kind": "wholesaler",
            "appointed": True,
            "email_domain": "harrowgate.example",
            "office": {"name": "Columbus", "city": "Columbus", "state": "OH"},
            "contact": {"name": "Imogen Vale", "email": CONTACT, "phone": "555-0177"},
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _listed(client: TestClient, headers: dict[str, str], broker_id: str) -> dict[str, Any]:
    listed = client.get(LIST, headers=headers)
    assert listed.status_code == 200, listed.text
    return next(b for b in listed.json() if b["id"] == broker_id)


def test_a_broker_nothing_refers_to_is_removed_with_its_office_and_contact(
    db: Session, client: TestClient, sign_in: SignIn
) -> None:
    added = _added(client, sign_in)
    headers = sign_in("margarethe")

    listed = client.get(LIST, headers=headers).json()
    names = [b["name"] for b in listed]
    assert names == sorted(names, key=str.lower)
    assert len(listed) == db.scalar(select(func.count()).select_from(Broker))
    entry = next(b for b in listed if b["id"] == added["id"])
    assert entry["removable"] is True and entry["refusal"] is None
    assert entry["kind"] == "wholesaler" and entry["appointed"] is True
    assert entry["email_domain"] == "harrowgate.example"
    assert [(o["name"], o["city"], o["state"]) for o in entry["offices"]] == [
        ("Columbus", "Columbus", "OH")
    ]
    assert [(c["name"], c["email"]) for c in entry["contacts"]] == [("Imogen Vale", CONTACT)]
    assert entry["added_at"]

    response = client.post(
        _remove(added["id"]), headers=headers, json={"reason": "  Added by mistake  "}
    )
    assert response.status_code == 200, response.text
    assert response.json() == {
        "id": added["id"],
        "name": "Harrowgate Risk Partners",
        "offices_removed": 1,
        "contacts_removed": 1,
    }

    broker_id = uuid.UUID(added["id"])
    db.expire_all()
    assert db.get(Broker, broker_id) is None
    assert db.scalars(select(BrokerOffice).where(BrokerOffice.broker_id == broker_id)).all() == []
    assert db.scalars(select(Producer).where(func.lower(Producer.email) == CONTACT)).all() == []
    assert added["id"] not in {b["id"] for b in client.get(LIST, headers=headers).json()}
    intake = client.get(INTAKE_LIST, headers=sign_in("dexter")).json()
    assert added["id"] not in {b["id"] for b in intake}

    entry_logged = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.action == "broker.removed", ActivityEvent.subject_id == broker_id
        )
    ).one()
    assert entry_logged.subject_type == "broker"
    assert entry_logged.details == {
        "name": "Harrowgate Risk Partners",
        "reason": "Added by mistake",
        "offices_removed": 1,
        "contacts_removed": 1,
    }
    assert entry_logged.summary == (
        "Removed Harrowgate Risk Partners from the brokers, with 1 office and 1 contact"
    )
    written = f"{entry_logged.summary} {entry_logged.details}".lower()
    assert CONTACT not in written and "imogen" not in written and "555-0177" not in written
    # The entry of its addition stays as it was: the log is append-only.
    assert (
        db.scalars(
            select(ActivityEvent).where(
                ActivityEvent.action == "broker.added", ActivityEvent.subject_id == broker_id
            )
        )
        .one()
        .details["contact"]["email"]
        == CONTACT
    )


def test_a_broker_with_submissions_is_refused_in_words(
    db: Session, client: TestClient, sign_in: SignIn
) -> None:
    broker = db.scalars(
        select(Broker).join(Submission, Submission.broker_id == Broker.id).limit(1)
    ).first()
    assert broker is not None, "the seed has no broker with a submission"
    count = db.scalar(
        select(func.count(Submission.id.distinct())).where(
            (Submission.broker_id == broker.id)
            | (Submission.retail_broker_id == broker.id)
            | Submission.office_id.in_(
                select(BrokerOffice.id).where(BrokerOffice.broker_id == broker.id)
            )
            | Submission.producer_id.in_(select(Producer.id).where(Producer.broker_id == broker.id))
        )
    )
    assert count
    headers = sign_in("silas")
    entry = _listed(client, headers, str(broker.id))
    assert entry["removable"] is False
    assert entry["refusal"].startswith(
        f"{broker.name} has {count} submission{'' if count == 1 else 's'}"
    )
    assert entry["refusal"].endswith("; it cannot be removed")

    response = client.post(_remove(broker.id), headers=headers, json={"reason": "Not wanted"})
    assert response.status_code == 409
    assert response.json()["detail"] == entry["refusal"]
    db.expire_all()
    assert db.get(Broker, broker.id) is not None


def test_a_broker_of_record_letter_alone_keeps_a_broker(
    db: Session, client: TestClient, sign_in: SignIn, person: Person
) -> None:
    added = _added(client, sign_in)
    insured = db.scalars(select(Insured).limit(1)).one()
    another = db.scalars(
        select(Broker.id).where(Broker.id != uuid.UUID(added["id"])).limit(1)
    ).one()
    db.add(
        BrokerOfRecordLetter(
            organisation_id=insured.organisation_id,
            insured_id=insured.id,
            from_broker_id=uuid.UUID(added["id"]),
            to_broker_id=another,
            on_letterhead=True,
            received_at=datetime(2026, 11, 2, tzinfo=UTC),
            effective_on=date(2026, 11, 9),
            status=LetterStatus.PENDING,
            recorded_by_user_id=person(RoleKey.UNDERWRITER).id,
        )
    )
    db.flush()
    headers = sign_in("margarethe")
    words = "Harrowgate Risk Partners has 1 broker of record letter; it cannot be removed"
    assert _listed(client, headers, added["id"])["refusal"] == words
    response = client.post(_remove(added["id"]), headers=headers, json={"reason": "Not wanted"})
    assert response.status_code == 409
    assert response.json()["detail"] == words


def test_a_closed_submission_at_its_office_keeps_a_broker(
    db: Session, client: TestClient, sign_in: SignIn
) -> None:
    added = _added(client, sign_in)
    closed = db.scalars(
        select(Submission).where(Submission.closed_at.is_not(None)).limit(1)
    ).first()
    assert closed is not None, "the seed has no closed submission"
    closed.office_id = uuid.UUID(added["offices"][0]["id"])
    db.flush()
    headers = sign_in("margarethe")
    words = "Harrowgate Risk Partners has 1 submission; it cannot be removed"
    assert _listed(client, headers, added["id"])["refusal"] == words
    response = client.post(_remove(added["id"]), headers=headers, json={"reason": "Not wanted"})
    assert response.status_code == 409
    assert response.json()["detail"] == words


def test_several_kinds_of_reference_are_named_together() -> None:
    submission, letter, follow_up, rule, other_contacts = brokers.REFERENCES
    assert brokers.refusal("Aldergate Insurance Agency", {submission: 12, letter: 1}) == (
        "Aldergate Insurance Agency has 12 submissions and 1 broker of record letter; "
        "it cannot be removed"
    )
    assert brokers.refusal("A", {rule: 2, submission: 1, follow_up: 3}) == (
        "A has 1 submission, 3 follow-ups and 2 assignment rules; it cannot be removed"
    )
    assert brokers.refusal("A", {submission: 0}) is None
    assert brokers.refusal("A", {other_contacts: 2}) == (
        "A has 2 contacts of another broker at its offices; it cannot be removed"
    )


@pytest.mark.parametrize(
    ("who", "allowed"),
    [
        ("margarethe", True),
        ("silas", True),
        ("priya", False),
        ("constance", False),
        ("dexter", False),
    ],
)
def test_only_the_configuration_owner_and_approver_may_remove(
    client: TestClient, sign_in: SignIn, who: str, allowed: bool
) -> None:
    added = _added(client, sign_in)
    headers = sign_in(who)
    listed = client.get(LIST, headers=headers)
    response = client.post(_remove(added["id"]), headers=headers, json={"reason": "Not wanted"})
    if allowed:
        assert listed.status_code == 200
        assert response.status_code == 200, response.text
    else:
        assert listed.status_code == 403
        assert response.status_code == 403


def test_another_organisations_broker_is_not_found_and_not_listed(
    db: Session, client: TestClient, sign_in: SignIn
) -> None:
    added = _added(client, sign_in)
    other = Organisation(name="Second tenant", slug="second-tenant")
    db.add(other)
    db.flush()
    for table, column in (
        ("broker", "id"),
        ("broker_office", "broker_id"),
        ("producer", "broker_id"),
    ):
        db.execute(
            text(f"UPDATE {table} SET organisation_id = :other WHERE {column} = :broker"),
            {"other": other.id, "broker": added["id"]},
        )
    db.expire_all()
    headers = sign_in("margarethe")
    assert added["id"] not in {b["id"] for b in client.get(LIST, headers=headers).json()}
    response = client.post(_remove(added["id"]), headers=headers, json={"reason": "Not wanted"})
    assert response.status_code == 404
    assert response.json()["detail"] == "Broker not found"
    assert db.get(Broker, uuid.UUID(added["id"])) is not None


@pytest.mark.parametrize("body", [None, {}, {"reason": None}, {"reason": "  ab  "}])
def test_a_missing_or_short_reason_is_refused_in_words(
    db: Session, client: TestClient, sign_in: SignIn, body: dict[str, Any] | None
) -> None:
    added = _added(client, sign_in)
    response = client.post(_remove(added["id"]), headers=sign_in("margarethe"), json=body)
    assert response.status_code == 422
    assert response.json()["detail"] == (
        "Give the reason for removing the broker, in at least 3 characters"
    )
    assert db.get(Broker, uuid.UUID(added["id"])) is not None


def test_a_reason_too_long_is_refused_in_words(client: TestClient, sign_in: SignIn) -> None:
    added = _added(client, sign_in)
    response = client.post(
        _remove(added["id"]), headers=sign_in("margarethe"), json={"reason": "x" * 2001}
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "Keep the reason to 2000 characters"


def test_removal_waits_for_no_one_while_intake_holds_its_lock(
    db: Session, engine: Engine, client: TestClient, sign_in: SignIn
) -> None:
    added = _added(client, sign_in)
    organisation_id = db.scalars(select(Broker.organisation_id).limit(1)).one()
    with engine.connect() as other:
        other.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
            {"key": f"intake:{organisation_id}"},
        )
        response = client.post(
            _remove(added["id"]), headers=sign_in("margarethe"), json={"reason": "Not wanted"}
        )
        other.rollback()
    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Intake is reading an email right now. Try again in a minute."
    )
    assert db.get(Broker, uuid.UUID(added["id"])) is not None


def test_removal_holds_the_organisations_broker_lock(
    db: Session, engine: Engine, client: TestClient, sign_in: SignIn
) -> None:
    added = _added(client, sign_in)
    response = client.post(
        _remove(added["id"]), headers=sign_in("margarethe"), json={"reason": "Not wanted"}
    )
    assert response.status_code == 200, response.text
    organisation_id = db.scalars(select(Broker.organisation_id).limit(1)).one()
    probe = text("SELECT pg_try_advisory_xact_lock(hashtext(:key))")
    with engine.connect() as other:
        assert other.scalar(probe, {"key": f"brokers:{organisation_id}"}) is False
        assert other.scalar(probe, {"key": f"intake:{organisation_id}"}) is False
        other.rollback()


def test_every_foreign_key_to_a_broker_its_offices_or_contacts_is_checked() -> None:
    covered = {
        (reference.model.__tablename__, column)
        for reference in brokers.REFERENCES
        for column in reference.columns
    }
    found = {
        (table.name, key.parent.name)
        for table in Base.metadata.tables.values()
        for key in table.foreign_keys
        if key.column.table.name in {"broker", "broker_office", "producer"}
    }
    assert found - brokers.REMOVED_WITH_IT - covered == set(), (
        "a record refers to a broker, an office or a contact that removing a broker does "
        "not check: add it to app.brokers.REFERENCES"
    )
    assert covered | brokers.REMOVED_WITH_IT <= found
    # A column both removed with the broker and checked is one whose rows belong to a
    # broker: its own go with it, another broker's are counted.
    assert (
        covered & brokers.REMOVED_WITH_IT
        == {
            (reference.model.__tablename__, column)
            for reference in brokers.REFERENCES
            if reference.of_another_broker
            for column in reference.columns
        }
        == {("producer", "office_id")}
    )


def test_another_brokers_contact_at_its_office_keeps_a_broker(
    db: Session, client: TestClient, sign_in: SignIn
) -> None:
    added = _added(client, sign_in)
    other = client.post(
        INTAKE_LIST,
        headers=sign_in("dexter"),
        json={
            "name": "Fenwick Marsh Brokerage",
            "kind": "retailer",
            "appointed": True,
            "email_domain": "fenwickmarsh.example",
            "office": {"name": "Dayton", "city": "Dayton", "state": "OH"},
            "contact": {"name": "Rosalind Teague", "email": "rosalind.teague@fenwickmarsh.example"},
        },
    )
    assert other.status_code == 201, other.text
    office_id = uuid.UUID(added["offices"][0]["id"])
    contact = db.scalars(
        select(Producer).where(Producer.broker_id == uuid.UUID(other.json()["id"]))
    ).one()
    # No code writes such a row; the schema allows it.
    db.execute(
        text("UPDATE producer SET office_id = :office WHERE id = :contact"),
        {"office": office_id, "contact": contact.id},
    )
    db.expire_all()
    headers = sign_in("margarethe")
    words = (
        "Harrowgate Risk Partners has 1 contact of another broker at its offices; "
        "it cannot be removed"
    )
    assert _listed(client, headers, added["id"])["refusal"] == words
    response = client.post(_remove(added["id"]), headers=headers, json={"reason": "Not wanted"})
    assert response.status_code == 409
    assert response.json()["detail"] == words
    assert db.get(BrokerOffice, office_id) is not None

    # Its own contact at its own office does not keep it; with the other broker gone,
    # it is removed.
    assert _listed(client, headers, other.json()["id"])["refusal"] is None
    gone = client.post(_remove(other.json()["id"]), headers=headers, json={"reason": "Not wanted"})
    assert gone.status_code == 200, gone.text
    removed = client.post(_remove(added["id"]), headers=headers, json={"reason": "Not wanted"})
    assert removed.status_code == 200, removed.text
