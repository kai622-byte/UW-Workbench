"""What an email said, and what could not be seen inside it, is not lost when a person sorts
the email or tries it again."""

from __future__ import annotations

import contextlib
import uuid
from collections.abc import Callable
from datetime import timedelta
from decimal import Decimal
from email.message import EmailMessage
from typing import Any

import pytest
from app import facts
from app.enums import EmailKind, EmailSource, EmailStatus, FactSource, Line
from app.intake import jobs, pipeline
from app.models import Broker, Fact, InboundEmail, Submission, User
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_attached_msg import OUTLOOK, PARTLY_READ, _partly_readable
from uw_evals.answer_key_model import AnswerKeyModel
from uw_evals.dataset import SampleInbox as Inbox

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


def test_a_note_on_what_was_not_seen_stays_after_trying_again(
    use_model: UseModel, send: Send, db: Session, client: TestClient, sign_in: SignIn
) -> None:
    use_model(_reads(_entry("Alder Fabrication LLC")))
    email = _sort(client, sign_in, db, send((MSG_NAME, OUTLOOK, _partly_readable())))
    assert len(email["submissions"]) == 1

    def noted(shown: dict[str, Any]) -> list[str]:
        return sorted(a["message"] for a in shown["attention"] if a["message"] in PARTLY_READ)

    assert (email["status"], noted(email)) == ("needs_review", sorted(PARTLY_READ))
    for _ in range(2):
        again = client.post(f"/api/intake/emails/{email['id']}/retry", headers=sign_in("dexter"))
        assert again.status_code == 200, again.text
        shown = _shown(client, sign_in, email["id"])
        assert (shown["status"], noted(shown)) == ("needs_review", sorted(PARTLY_READ))


A_FILE = ("site plans.txt", "text/plain", b"The plans")


@pytest.mark.parametrize(
    ("source", "sender", "file", "ends"),
    [
        (EmailSource.UPLOAD, OURS, A_FILE, True),
        (EmailSource.UPLOAD, BROKERS, A_FILE, True),
        (EmailSource.MAILBOX, OURS, A_FILE, True),
        (EmailSource.MAILBOX, "forward", A_FILE, True),
        (EmailSource.MAILBOX, BROKERS, A_FILE, False),
        # Nothing is brought, or only another file that nobody could open.
        (EmailSource.UPLOAD, OURS, None, False),
        (EmailSource.UPLOAD, OURS, (MSG_NAME, OUTLOOK, _partly_readable()), False),
    ],
)
def test_a_note_on_what_was_not_seen_ends_when_the_office_brings_the_files(
    use_model: UseModel,
    send: Send,
    db: Session,
    client: TestClient,
    sign_in: SignIn,
    source: EmailSource,
    sender: str,
    file: tuple[str, str, bytes] | None,
    ends: bool,
) -> None:
    use_model(_reads(_entry("Alder Fabrication LLC")))
    first = _sort(client, sign_in, db, send((MSG_NAME, OUTLOOK, _partly_readable())))

    if sender == "forward":
        later = _written(OURS, "FW: The files", A_FILE).replace(
            b"Please quote the attached.",
            f"From: {BROKERS}\nSubject: The files\n\nSite plans attached.".encode(),
        )
    else:
        later = _written(sender, "The files", *([file] if file else []))
    submission = _opened(db, first)[0]
    organisation_id, uploader = submission.organisation_id, None
    if source == EmailSource.UPLOAD:
        uploader = db.scalars(select(User).where(User.name == "Dexter Lindgren")).one()
    email, _ = pipeline.receive_email(db, organisation_id, later, source, uploader)
    # Both were received in this test's one transaction, at one time to the database.
    email.created_at = db.get_one(InboundEmail, uuid.UUID(first["id"])).created_at + timedelta(
        hours=1
    )
    email.kind = EmailKind.FOLLOW_UP
    email.reading = {"by": "header", "submission_ids": [str(submission.id)]}
    pipeline.process_email(db, email)

    shown = _shown(client, sign_in, first["id"])
    left = [a["message"] for a in shown["attention"]]
    assert (shown["status"], sorted(left)) == (
        ("processed", []) if ends else ("needs_review", sorted(PARTLY_READ))
    )
    assert (first["status"], first["can_retry"]) == ("needs_review", False)
    if sender == "forward":
        assert email.forwarded_by == "dexter.lindgren@quillfeather.example"
    # Worked once more, the first email says the same.
    pipeline.process_email(db, db.get_one(InboundEmail, uuid.UUID(first["id"])))
    assert _shown(client, sign_in, first["id"])["attention"] == shown["attention"]


def test_trying_again_is_offered_beside_a_note_it_can_change(
    use_model: UseModel, send: Send, db: Session, client: TestClient, sign_in: SignIn
) -> None:
    use_model(_reads(_entry("Alder Fabrication LLC")))
    email = send((MSG_NAME, OUTLOOK, _partly_readable()))
    assert (email["submissions"], email["can_retry"]) == ([], True)
    placed = _sort(client, sign_in, db, email)
    stored = db.get_one(InboundEmail, uuid.UUID(placed["id"]))
    stored.attention = [*stored.attention, {"code": "extraction_failed", "message": "not read"}]
    db.flush()
    assert _shown(client, sign_in, placed["id"])["can_retry"] is True


def test_a_note_on_what_was_not_seen_outlasts_a_pass_that_stops_with_an_error(
    use_model: UseModel,
    send: Send,
    db: Session,
    client: TestClient,
    sign_in: SignIn,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_model(_reads(_entry("Alder Fabrication LLC")))
    email = _sort(client, sign_in, db, send((MSG_NAME, OUTLOOK, _partly_readable())))
    stored = db.get_one(InboundEmail, uuid.UUID(email["id"]))
    db.commit()

    def stops(*_: Any) -> None:
        raise RuntimeError

    monkeypatch.setattr(jobs, "get_sessionmaker", lambda: lambda: contextlib.nullcontext(db))
    with monkeypatch.context() as during:
        during.setattr(pipeline, "process_email", stops)
        jobs.process_in_new_session(stored.id)
    assert stored.status == EmailStatus.FAILED
    assert {*PARTLY_READ, "Intake stopped unexpectedly: RuntimeError"} <= {
        n["message"] for n in stored.attention
    }
    # The next pass gets through: only what is still so is left.
    jobs.process_in_new_session(stored.id)
    messages = {n["message"] for n in stored.attention}
    assert _shown(client, sign_in, email["id"])["status"] == "needs_review"
    assert set(PARTLY_READ) <= messages and not any("stopped" in m for m in messages)


@pytest.mark.parametrize("elapsed", [-1, 1])
def test_notes_when_the_earlier_email_is_placed_last(
    use_model: UseModel,
    send: Send,
    db: Session,
    client: TestClient,
    sign_in: SignIn,
    elapsed: int,
) -> None:
    use_model(_reads(_entry("Alder Fabrication LLC")))
    missing = send((MSG_NAME, OUTLOOK, _partly_readable()))
    original = db.get_one(InboundEmail, uuid.UUID(missing["id"]))
    brought = _sort(client, sign_in, db, send(A_FILE))
    (submission,) = brought["submissions"]
    original.created_at = db.get_one(InboundEmail, uuid.UUID(brought["id"])).created_at + timedelta(
        hours=elapsed
    )
    db.flush()
    response = client.post(
        f"/api/intake/emails/{missing['id']}/resolve",
        headers=sign_in("dexter"),
        json={"kind": "follow_up", "submission_id": submission["id"]},
    )
    assert response.status_code == 200, response.text
    shown = _shown(client, sign_in, missing["id"])
    assert [n["code"] for n in shown["attention"]] == (
        [] if elapsed < 0 else ["attached_email_partly_read"] * 3
    )


def test_the_note_on_an_assumed_line_stays_until_a_person_says_the_lines(
    use_model: UseModel, send: Send, db: Session, client: TestClient, sign_in: SignIn
) -> None:
    use_model(_reads(_entry("Alder Fabrication LLC", lines=[])))
    (submission,) = _opened(db, _sort(client, sign_in, db, send()))
    assert submission.lines == [Line.GENERAL_LIABILITY.value]
    assert [a["message"] for a in submission.attention if a["code"] == "lines_assumed"] == [
        "The email does not say which lines are wanted: general liability is assumed until a "
        "document says which"
    ]

    dexter = db.scalars(select(User).where(User.name == "Dexter Lindgren")).one()
    facts.enter_value(db, submission, "submission.lines", "GL & WC", dexter)
    assert submission.lines == [Line.GENERAL_LIABILITY.value, Line.WORKERS_COMPENSATION.value]
    assert "lines_assumed" not in {a["code"] for a in submission.attention}


@pytest.mark.parametrize("extra", ["", ", Inland Marine"])
def test_the_note_on_an_assumed_line_goes_when_the_application_names_the_lines(
    use_model: UseModel, upload: Send, inbox: Inbox, db: Session, extra: str
) -> None:
    def silent(task: str, data: dict[str, Any]) -> dict[str, Any]:
        if task == "email.read":
            for entry in data["submissions"]:
                entry["lines"] = []
        for item in data.get("values", []):
            if item["field"] == "submission.lines":
                item["value"] += extra
        return data

    use_model(silent)
    (submission,) = _opened(db, upload(inbox.standard))
    truth, _ = inbox.truth(inbox.standard.submission_references[0])
    assert set(submission.lines) == set(truth.lines)
    assert "lines_assumed" not in {a["code"] for a in submission.attention}
    lines = _facts(db, submission)["lines"]
    assert any("Inland Marine" in flag for flag in lines.flags) == bool(extra)
