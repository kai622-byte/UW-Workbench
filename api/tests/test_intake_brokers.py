"""The list of brokers on intake, adding a broker that is not in it, and placing an
email from that broker's contact once it is."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from app.models import ActivityEvent, Broker, BrokerOffice, Organisation, Producer, Submission
from app.seed import EMAIL_DOMAIN
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session
from uw_evals.answer_key_model import AnswerKeyModel
from uw_evals.dataset import SampleInbox as Inbox

Upload = Callable[..., dict[str, Any]]
SignIn = Callable[[str], dict[str, str]]

URL = "/api/intake/brokers"
STRANGER = "someone@unknown-agency.example"


def _new(**changes: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "name": "Harrowgate Risk Partners",
        "kind": "wholesaler",
        "appointed": True,
        "email_domain": " @Harrowgate.Example ",
        "office": {"name": "Columbus", "city": " Columbus ", "state": "oh"},
        "contact": {"name": "Imogen Vale", "email": "Imogen.Vale@Harrowgate.example"},
    }
    body.update(changes)
    return body


def _seeded_broker(db: Session) -> Broker:
    """A seeded broker that has an email domain and a contact."""
    broker = db.scalars(
        select(Broker)
        .join(Producer, Producer.broker_id == Broker.id)
        .where(Broker.email_domain.is_not(None))
        .order_by(Broker.name)
        .limit(1)
    ).first()
    assert broker is not None, "the seed has no broker with an email domain and a contact"
    return broker


def test_a_broker_is_added_with_its_office_and_contact(
    db: Session, client: TestClient, sign_in: SignIn
) -> None:
    headers = sign_in("dexter")
    response = client.post(URL, headers=headers, json=_new())
    assert response.status_code == 201, response.text
    added = response.json()
    assert added["name"] == "Harrowgate Risk Partners"
    assert added["kind"] == "wholesaler" and added["appointed"] is True
    assert added["email_domain"] == "harrowgate.example"
    assert [(o["name"], o["city"], o["state"]) for o in added["offices"]] == [
        ("Columbus", "Columbus", "OH")
    ]

    listed = client.get(URL, headers=headers)
    assert listed.status_code == 200
    names = [b["name"] for b in listed.json()]
    assert names == sorted(names, key=str.lower)
    assert next(b for b in listed.json() if b["id"] == added["id"]) == added
    # Every broker of the organisation, not only those with a submission.
    assert len(names) == len(db.scalars(select(Broker)).all())

    broker = db.get_one(Broker, uuid.UUID(added["id"]))
    assert (broker.street, broker.city, broker.state, broker.postal_code) == (
        "",
        "Columbus",
        "OH",
        "",
    )
    producer = db.scalars(select(Producer).where(Producer.broker_id == broker.id)).one()
    assert producer.email == "imogen.vale@harrowgate.example" and producer.phone is None
    assert producer.office_id == uuid.UUID(added["offices"][0]["id"])

    event = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.action == "broker.added", ActivityEvent.subject_id == broker.id
        )
    ).one()
    assert event.subject_type == "broker"
    assert event.actor_user is not None and event.actor_user.name == "Dexter Lindgren"
    assert "Harrowgate Risk Partners" in event.summary and "Imogen Vale" in event.summary
    assert event.details["email_domain"] == "harrowgate.example"
    assert event.details["contact"]["email"] == "imogen.vale@harrowgate.example"


def test_a_broker_without_a_contact_or_domain(
    db: Session, client: TestClient, sign_in: SignIn
) -> None:
    response = client.post(URL, headers=sign_in("priya"), json=_new(email_domain="", contact=None))
    assert response.status_code == 201, response.text
    assert response.json()["email_domain"] is None
    broker_id = uuid.UUID(response.json()["id"])
    assert db.scalars(select(Producer).where(Producer.broker_id == broker_id)).all() == []


def test_a_broker_already_in_the_list_is_refused(
    db: Session, client: TestClient, sign_in: SignIn
) -> None:
    headers = sign_in("dexter")
    assert client.post(URL, headers=headers, json=_new()).status_code == 201

    same_name = client.post(
        URL,
        headers=headers,
        json=_new(name="  harrowgate RISK partners ", email_domain=None, contact=None),
    )
    assert same_name.status_code == 409
    assert (
        same_name.json()["detail"] == "Harrowgate Risk Partners is already in the list of brokers"
    )

    seeded = _seeded_broker(db)
    same_domain = client.post(
        URL,
        headers=headers,
        json=_new(name="Other", email_domain=seeded.email_domain, contact=None),
    )
    assert same_domain.status_code == 409
    assert same_domain.json()["detail"] == (
        f"{seeded.email_domain} is already the email domain of {seeded.name}"
    )

    contact = seeded.producers[0]
    same_contact = client.post(
        URL,
        headers=headers,
        json=_new(
            name="Other",
            email_domain=None,
            contact={"name": "Someone", "email": contact.email.upper()},
        ),
    )
    assert same_contact.status_code == 409
    assert same_contact.json()["detail"] == (
        f"{contact.email.lower()} is already a contact of {seeded.name}"
    )


def test_an_address_of_the_organisation_is_never_a_brokers(
    db: Session, client: TestClient, sign_in: SignIn
) -> None:
    headers = sign_in("dexter")
    own_domain = client.post(URL, headers=headers, json=_new(email_domain=EMAIL_DOMAIN))
    assert own_domain.status_code == 422
    assert own_domain.json()["detail"] == (
        f"{EMAIL_DOMAIN} is the organisation's own email domain, not a broker's"
    )
    for address in (f"priya.venkataraman@{EMAIL_DOMAIN}", f"not.a.user@{EMAIL_DOMAIN}"):
        own_contact = client.post(
            URL, headers=headers, json=_new(contact={"name": "Priya", "email": address})
        )
        assert own_contact.status_code == 422
        assert own_contact.json()["detail"] == (
            f"{address} is the organisation's own address, not a broker's"
        )
    assert db.scalars(select(Broker).where(Broker.name == "Harrowgate Risk Partners")).all() == []


@pytest.mark.parametrize(
    ("changes", "words"),
    [
        ({"name": "   "}, "Give the broker's name"),
        ({"office": {"name": " ", "city": "Columbus", "state": "OH"}}, "Give the office's name"),
        ({"office": {"name": "Main", "city": "", "state": "OH"}}, "Give the office's city"),
        (
            {"office": {"name": "Main", "city": "Columbus", "state": "Ohio"}},
            "Give the office's state as its two letters, such as OH",
        ),
        (
            {"contact": {"name": "Imogen", "email": "imogen at harrowgate"}},
            "Give the contact's email address",
        ),
        ({"contact": {"name": "  ", "email": "imogen@x.example"}}, "Give the contact's name"),
    ],
)
def test_what_a_person_types_wrongly_is_refused_in_words(
    client: TestClient, sign_in: SignIn, changes: dict[str, Any], words: str
) -> None:
    response = client.post(URL, headers=sign_in("dexter"), json=_new(**changes))
    assert response.status_code == 422
    detail = response.json()["detail"]
    # The screen shows a refusal only when it is words, not a validator's list.
    assert isinstance(detail, str) and detail.startswith(words)


def _not_a_domain(shown: str) -> str:
    return (
        f'"{shown}" is not an email domain. Enter the part after the "@" in the broker\'s '
        "addresses, such as agency.example, or leave the field empty."
    )


@pytest.mark.parametrize(
    ("typed", "detail"),
    [
        (
            " Imogen.Vale@Harrowgate.Example ",
            '"Imogen.Vale@Harrowgate.Example" is an address, not a domain. The email domain '
            'is the part after the "@": enter harrowgate.example, or leave the field empty.',
        ),
        ("imogen@harrowgate", _not_a_domain("imogen@harrowgate")),
        ("imogen@-harrowgate.example", _not_a_domain("imogen@-harrowgate.example")),
        ("https://harrowgate.example", _not_a_domain("https://harrowgate.example")),
        ("harrowgate.example/contact", _not_a_domain("harrowgate.example/contact")),
        ("harrowgate", _not_a_domain("harrowgate")),
        ("harrow gate.example", _not_a_domain("harrow gate.example")),
        ("-harrowgate.example", _not_a_domain("-harrowgate.example")),
        ("harrowgate-.example", _not_a_domain("harrowgate-.example")),
        ("harrowgate..example", _not_a_domain("harrowgate..example")),
        ("x" * 70, _not_a_domain("x" * 59 + "…")),
    ],
)
def test_what_is_not_an_email_domain_is_refused_with_what_to_enter(
    db: Session, client: TestClient, sign_in: SignIn, typed: str, detail: str
) -> None:
    response = client.post(
        URL, headers=sign_in("dexter"), json=_new(email_domain=typed, contact=None)
    )
    assert response.status_code == 422
    assert response.json()["detail"] == detail
    assert db.scalars(select(Broker).where(Broker.name == "Harrowgate Risk Partners")).all() == []


@pytest.mark.parametrize(
    "typed", ["harrowgate.example", "mail.harrow-gate2.example", "@a1.example"]
)
def test_a_well_formed_domain_is_taken(client: TestClient, sign_in: SignIn, typed: str) -> None:
    response = client.post(
        URL, headers=sign_in("dexter"), json=_new(email_domain=typed, contact=None)
    )
    assert response.status_code == 201, response.text
    assert response.json()["email_domain"] == typed.removeprefix("@")


def test_who_may_list_and_add_brokers(client: TestClient, sign_in: SignIn) -> None:
    for who in ("ignatius", "rowan"):
        assert client.get(URL, headers=sign_in(who)).status_code == 403
        assert client.post(URL, headers=sign_in(who), json=_new()).status_code == 403
    assert client.get(URL, headers=sign_in("constance")).status_code == 200


def test_another_organisations_brokers_are_invisible_and_do_not_clash(
    db: Session, client: TestClient, sign_in: SignIn
) -> None:
    headers = sign_in("dexter")
    added = client.post(URL, headers=headers, json=_new()).json()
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

    assert added["id"] not in {b["id"] for b in client.get(URL, headers=headers).json()}
    again = client.post(URL, headers=headers, json=_new())
    assert again.status_code == 201, again.text
    assert again.json()["id"] != added["id"]
    office = db.scalars(
        select(BrokerOffice).where(BrokerOffice.broker_id == uuid.UUID(added["id"]))
    ).one()
    assert office.organisation_id == other.id


def test_an_email_from_an_unknown_sender_is_placed_once_its_broker_is_added(
    upload: Upload,
    model: AnswerKeyModel,
    inbox: Inbox,
    db: Session,
    client: TestClient,
    sign_in: SignIn,
) -> None:
    rendered = inbox.standard
    truth, insured = inbox.truth(rendered.submission_references[0])
    producer = next(
        p for b in inbox.dataset.brokers for p in b.producers if p.id == truth.producer_id
    )
    stranger = rendered.model_copy(
        update={"data": rendered.data.replace(producer.email.encode(), STRANGER.encode())}
    )
    email = upload(stranger)
    assert email["status"] == "needs_review"
    assert [a["code"] for a in email["attention"]] == ["unknown_sender"]
    assert email["sender"] == STRANGER
    assert email["sender_broker"] is None and email["sender_internal"] is False

    headers = sign_in("dexter")
    resolve = f"/api/intake/emails/{email['id']}/resolve"
    refused = client.post(resolve, headers=headers, json={"kind": "new_submission"})
    assert refused.status_code == 422
    assert refused.json()["detail"] == (
        f"Choose the broker: {STRANGER} is not a known broker contact"
    )

    added = client.post(
        URL,
        headers=headers,
        json=_new(
            name="Unknown Agency",
            email_domain=None,
            office={"name": "Dayton", "city": "Dayton", "state": "OH"},
            contact={"name": "Some One", "email": STRANGER, "phone": "555-0177"},
        ),
    )
    assert added.status_code == 201, added.text
    broker_id = uuid.UUID(added.json()["id"])
    office_id = uuid.UUID(added.json()["offices"][0]["id"])
    shown = client.get(f"/api/intake/emails/{email['id']}", headers=headers).json()
    assert shown["sender_broker"] == {"id": str(broker_id), "name": "Unknown Agency"}

    response = client.post(resolve, headers=headers, json={"kind": "new_submission"})
    assert response.status_code == 200, response.text
    done = client.get(f"/api/intake/emails/{email['id']}", headers=headers).json()
    assert done["status"] == "processed", done["attention"]
    submission = db.get_one(Submission, uuid.UUID(done["submissions"][0]["id"]))
    contact = db.scalars(select(Producer).where(Producer.broker_id == broker_id)).one()
    assert contact.phone == "555-0177"
    assert submission.broker_id == broker_id
    assert submission.producer_id == contact.id
    assert submission.office_id == office_id
    assert submission.insured.legal_name == insured.legal_name


def test_a_name_that_differs_only_in_punctuation_is_the_same_broker(
    client: TestClient, sign_in: SignIn
) -> None:
    headers = sign_in("dexter")
    first = _new(name="Hollowell Insurance Agency, Inc.", email_domain=None, contact=None)
    assert client.post(URL, headers=headers, json=first).status_code == 201
    again = client.post(
        URL,
        headers=headers,
        json=_new(name="hollowell insurance agency inc", email_domain=None, contact=None),
    )
    assert again.status_code == 409
    assert again.json()["detail"] == (
        "Hollowell Insurance Agency, Inc. is already in the list of brokers"
    )


@pytest.mark.parametrize(
    ("first", "again"),
    [("O'Neill Risk Partners", "ONeill Risk Partners"), ("Ash-Grove Brokers", "Ashgrove Brokers")],
)
def test_a_name_that_differs_only_by_a_mark_inside_a_word_is_the_same_broker(
    client: TestClient, sign_in: SignIn, first: str, again: str
) -> None:
    headers = sign_in("dexter")
    added = client.post(
        URL, headers=headers, json=_new(name=first, email_domain=None, contact=None)
    )
    assert added.status_code == 201, added.text
    clash = client.post(
        URL, headers=headers, json=_new(name=again, email_domain=None, contact=None)
    )
    assert clash.status_code == 409
    assert clash.json()["detail"] == f"{first} is already in the list of brokers"


def test_a_contact_at_another_brokers_domain_is_refused(
    db: Session, client: TestClient, sign_in: SignIn
) -> None:
    seeded = _seeded_broker(db)
    address = f"new.person@{seeded.email_domain}"
    response = client.post(
        URL,
        headers=sign_in("dexter"),
        json=_new(name="Other", email_domain=None, contact={"name": "New", "email": address}),
    )
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert isinstance(detail, str)
    assert (
        detail == f"{address} is at {seeded.name}'s email domain: choose {seeded.name} in the list"
    )


def test_a_domain_another_brokers_contacts_write_from_is_refused(
    client: TestClient, sign_in: SignIn
) -> None:
    headers = sign_in("dexter")
    first = _new(
        name="Freelance Placements",
        email_domain=None,
        contact={"name": "Ada", "email": "ada@freelance-agency.example"},
    )
    assert client.post(URL, headers=headers, json=first).status_code == 201
    response = client.post(
        URL,
        headers=headers,
        json=_new(name="Second Agency", email_domain="freelance-agency.example", contact=None),
    )
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert isinstance(detail, str)
    assert detail == "freelance-agency.example is where Freelance Placements's contacts write from"


def test_a_public_mail_service_is_never_a_brokers_domain(
    db: Session, client: TestClient, sign_in: SignIn
) -> None:
    headers = sign_in("dexter")
    response = client.post(URL, headers=headers, json=_new(email_domain="@Gmail.com", contact=None))
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert isinstance(detail, str)
    assert detail == (
        "gmail.com is a public mail service: leave the domain empty and give the contact's "
        "own address"
    )
    # A contact who writes from one is still a broker's contact.
    allowed = client.post(
        URL,
        headers=headers,
        json=_new(email_domain=None, contact={"name": "Imogen", "email": "imogen.vale@gmail.com"}),
    )
    assert allowed.status_code == 201, allowed.text


def test_adding_a_broker_holds_the_organisations_broker_lock(
    db: Session, engine: Engine, client: TestClient, sign_in: SignIn
) -> None:
    assert client.post(URL, headers=sign_in("dexter"), json=_new()).status_code == 201
    organisation_id = db.scalars(select(Broker.organisation_id).limit(1)).one()
    probe = text("SELECT pg_try_advisory_xact_lock(hashtext(:key))")
    with engine.connect() as other:
        # Another transaction cannot take this organisation's lock while the first is open,
        # and can take another organisation's.
        assert other.scalar(probe, {"key": f"brokers:{organisation_id}"}) is False
        assert other.scalar(probe, {"key": f"brokers:{uuid.uuid4()}"}) is True
        other.rollback()
