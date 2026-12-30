"""What an email said, and what could not be seen inside it, is not lost when a person sorts
the email or tries it again."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from decimal import Decimal
from email.message import EmailMessage
from typing import Any

import pytest
from app.enums import FactSource, Line
from app.intake import pipeline
from app.models import Broker, Fact, InboundEmail, Submission
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from uw_evals.answer_key_model import AnswerKeyModel

SignIn = Callable[[str], dict[str, str]]
Send = Callable[..., dict[str, Any]]
UseModel = Callable[..., AnswerKeyModel]
MSG_NAME = "broker-email.msg"
BROKERS = "Rowan Pell <rowan@unknown-agency.example>"
OURS = "Dexter Lindgren <dexter.lindgren@quillfeather.example>"


def _entry(name: str, **more: Any) -> dict[str, Any]:
    return {
        "insured_name": name,
        "lines": ["general_liability"],
        "effective_date": "2027-02-01",
        "attachments": [],
        "existing_reference": "",
        "expiring_premiums": [],
        **more,
    }


def _reads(*entries: dict[str, Any], kind: str = "new_submission") -> Callable[..., dict[str, Any]]:
    def answer(task: str, data: dict[str, Any]) -> dict[str, Any]:
        if task != "email.read":
            return data
        return {
            "kind": kind,
            "confidence": 0.9,
            "reason": "A broker asks for a quote",
            "submissions": list(entries),
        }

    return answer


def _written(sender: str, subject: str, *files: tuple[str, str, bytes]) -> bytes:
    message = EmailMessage()
    message["From"] = sender
    message["To"] = "submissions@quillfeather.example"
    message["Subject"] = subject
    message["Date"] = "Mon, 14 Dec 2026 10:00:00 +0000"
    message.set_content("Please quote the attached.")
    for name, kind, data in files:
        main, _, sub = kind.partition("/")
        message.add_attachment(data, maintype=main, subtype=sub, filename=name)
    return message.as_bytes()


@pytest.fixture
def send(client: TestClient, sign_in: SignIn) -> Send:
    """Upload an email of a sender nobody knows, with these files; returns it as shown."""

    def _send(*files: tuple[str, str, bytes]) -> dict[str, Any]:
        response = client.post(
            "/api/intake/emails",
            headers=sign_in("dexter"),
            files={
                "file": ("m.eml", _written(BROKERS, "A quote please", *files), "message/rfc822")
            },
        )
        assert response.status_code == 201, response.text
        return _shown(client, sign_in, response.json()["id"])

    return _send


def _shown(client: TestClient, sign_in: SignIn, email_id: str) -> dict[str, Any]:
    found = client.get(f"/api/intake/emails/{email_id}", headers=sign_in("dexter"))
    assert found.status_code == 200, found.text
    return found.json()  # type: ignore[no-any-return]


def _sort(
    client: TestClient, sign_in: SignIn, db: Session, email: dict[str, Any], **given: Any
) -> dict[str, Any]:
    broker = db.scalars(select(Broker).order_by(Broker.name).limit(1)).one()
    response = client.post(
        f"/api/intake/emails/{email['id']}/resolve",
        headers=sign_in("dexter"),
        json={"kind": "new_submission", "broker_id": str(broker.id), **given},
    )
    assert response.status_code == 200, response.text
    return _shown(client, sign_in, email["id"])


def _opened(db: Session, email: dict[str, Any]) -> list[Submission]:
    found = [db.get_one(Submission, uuid.UUID(s["id"])) for s in email["submissions"]]
    return sorted(found, key=lambda s: s.insured.legal_name)


def _facts(db: Session, submission: Submission) -> dict[str, Fact]:
    return {f.field: f for f in db.scalars(select(Fact).where(Fact.submission_id == submission.id))}


PREMIUM = "requested_coverage.general_liability.expiring_premium"


def test_a_premium_the_email_states_is_still_there_after_a_person_sorted_it(
    use_model: UseModel, send: Send, db: Session, client: TestClient, sign_in: SignIn
) -> None:
    premiums = [{"line": "general_liability", "amount": "$48,000"}]
    use_model(_reads(_entry("Alder Fabrication LLC", expiring_premiums=premiums)))
    email = send()
    assert [a["code"] for a in email["attention"]] == ["unknown_sender"]

    (submission,) = _opened(db, _sort(client, sign_in, db, email))
    assert submission.requested_coverage == {"general_liability": {"expiring_premium": "48000"}}
    premium = _facts(db, submission)[PREMIUM]
    assert (premium.value, premium.provider) == ("48000", pipeline.EMAIL_READING_PROVIDER)


def test_only_what_the_person_typed_is_stored_as_theirs(
    use_model: UseModel, send: Send, db: Session, client: TestClient, sign_in: SignIn
) -> None:
    use_model(_reads(_entry("Alder Fabrication")))
    email = send()
    sorted_email = _sort(client, sign_in, db, email, insured_name="Alder Fabrication LLC")
    (submission,) = _opened(db, sorted_email)
    found = _facts(db, submission)
    dexter = db.get_one(InboundEmail, uuid.UUID(email["id"])).uploaded_by_user_id

    name = found["legal_name"]
    assert (name.value, name.source_type, name.source_user_id, name.confidence) == (
        "Alder Fabrication LLC",
        FactSource.USER,
        dexter,
        Decimal(1),
    )
    for field in ("lines", "effective_date"):
        read = found[field]
        assert (read.source_type, read.source_user_id) == (FactSource.PROVIDER, None), field
        assert float(read.confidence) == 0.9, field


def test_every_insured_the_email_names_gets_its_submission_when_a_person_sorts_it(
    use_model: UseModel, send: Send, db: Session, client: TestClient, sign_in: SignIn
) -> None:
    use_model(
        _reads(
            _entry("Alder Fabrication", attachments=["alder.txt"]),
            _entry("Birch Haulage Inc", lines=["commercial_auto"], attachments=["birch.txt"]),
        )
    )
    email = send(("alder.txt", "text/plain", b"Alder"), ("birch.txt", "text/plain", b"Birch"))
    assert email["submissions"] == []

    done = _sort(client, sign_in, db, email, insured_name="Alder Fabrication LLC")
    alder, birch = _opened(db, done)
    # The person's word is for the first; the second is as the email names it.
    assert (alder.insured.legal_name, birch.insured.legal_name) == (
        "Alder Fabrication LLC",
        "Birch Haulage Inc",
    )
    assert birch.lines == [Line.COMMERCIAL_AUTO.value]
    assert _facts(db, birch)["legal_name"].source_type == FactSource.PROVIDER
    assert [d.filename for d in alder.documents] == ["alder.txt"]
    assert [d.filename for d in birch.documents] == ["birch.txt"]


def test_the_date_and_lines_a_person_gives_replace_only_those_entries(
    use_model: UseModel, send: Send, db: Session, client: TestClient, sign_in: SignIn
) -> None:
    use_model(_reads(_entry("Alder Fabrication LLC")))
    email = send()
    done = _sort(client, sign_in, db, email, lines=["property"], effective_date="2027-03-01")
    (submission,) = _opened(db, done)
    found = _facts(db, submission)
    assert found["lines"].value == ["property"]
    assert found["effective_date"].value == "2027-03-01"
    assert found["legal_name"].source_type == FactSource.PROVIDER
    assert all(found[k].source_type == FactSource.USER for k in ("lines", "effective_date"))
