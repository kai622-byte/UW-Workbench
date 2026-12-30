"""An internal referral: a colleague's email carrying the broker's email as a file.

The broker's own attachments are taken out of the attached email as documents of the
referral, so a person can place it and the documents are read like any others.
"""

from __future__ import annotations

import email as email_package
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from email import policy
from email.message import EmailMessage
from email.utils import format_datetime
from pathlib import Path
from typing import Any

import pytest
from app import storage
from app.config import get_settings
from app.enums import DocumentType, EmailKind, EmailLinkRole, EmailSource, Stage
from app.intake import pipeline
from app.intake.emails import SIMULATED_HEADER, NotAnEmail, parse_eml
from app.models import (
    ActivityEvent,
    Broker,
    Document,
    EmailSubmission,
    InboundEmail,
    Producer,
    Submission,
    User,
)
from app.seed import EMAIL_DOMAIN
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from uw_evals.answer_key_model import AnswerKeyModel
from uw_evals.dataset import SampleInbox as Inbox

SignIn = Callable[[str], dict[str, str]]

COLLEAGUE = "priya"
ATTACHED_NAME = "broker-email.eml"
_FULL_NAMES = {"priya": "priya.venkataraman", "dexter": "dexter.lindgren"}


def address_of(first_name: str) -> str:
    """A seeded user's address, as `conftest.email` gives it."""
    return f"{_FULL_NAMES[first_name]}@{EMAIL_DOMAIN}"


def _referral(broker_email: bytes, *, nested: int = 0) -> bytes:
    """A colleague's email, its subject not a forward's, with the broker's email attached
    as message/rfc822; `nested` wraps that many more referrals around it first."""
    attached = email_package.message_from_bytes(broker_email, policy=policy.default)
    for depth in range(nested + 1):
        message = EmailMessage()
        message["From"] = f"Priya Venkataraman <{address_of(COLLEAGUE)}>"
        message["To"] = address_of("dexter")
        message["Subject"] = f"Referral: a new account from a broker ({depth})"
        message["Date"] = format_datetime(datetime(2026, 11, 12, 9, depth, tzinfo=UTC))
        message["Message-ID"] = f"<referral-{depth}@quillfeather.example>"
        message.set_content("Dexter, the broker sent me this one. Could you set it up?")
        message.add_attachment(
            attached, filename=ATTACHED_NAME if depth == 0 else f"fwd-{depth}.eml"
        )
        attached = message
    return attached.as_bytes()


def _upload(client: TestClient, sign_in: SignIn, raw: bytes) -> dict[str, Any]:
    response = client.post(
        "/api/intake/emails",
        headers=sign_in("dexter"),
        files={"file": ("referral.eml", raw, "message/rfc822")},
    )
    assert response.status_code == 201, response.text
    shown = client.get(f"/api/intake/emails/{response.json()['id']}", headers=sign_in("dexter"))
    assert shown.status_code == 200, shown.text
    return shown.json()  # type: ignore[no-any-return]


def _read_as(kind: str, submissions: list[dict[str, Any]]) -> Callable[..., dict[str, Any]]:
    """The answer key does not know the referral, so its reading is given here."""

    def answer(task: str, data: dict[str, Any]) -> dict[str, Any]:
        if task == "email.read":
            return {
                "kind": kind,
                "confidence": 0.95,
                "reason": "A colleague passes on a broker's email",
                "submissions": submissions,
            }
        return data

    return answer


def _opened_events(db: Session, email_id: uuid.UUID) -> list[ActivityEvent]:
    return list(
        db.scalars(
            select(ActivityEvent).where(
                ActivityEvent.action == "email.attachment_opened",
                ActivityEvent.subject_id == email_id,
            )
        )
    )


def test_a_referral_gives_up_the_broker_email_and_its_documents(
    inbox: Inbox,
    use_model: Callable[..., AnswerKeyModel],
    db: Session,
    client: TestClient,
    sign_in: SignIn,
) -> None:
    use_model(_read_as("unrelated", []))
    broker_email = parse_eml(inbox.standard.data)
    assert len(broker_email.attachments) == 3
    email = _upload(client, sign_in, _referral(inbox.standard.data))

    assert email["status"] == "unrelated"
    assert email["sender"] == address_of(COLLEAGUE)
    assert email["sender_internal"] is True and email["sender_broker"] is None
    documents = {d["filename"]: d for d in email["documents"]}
    assert set(documents) == {ATTACHED_NAME, *(a.filename for a in broker_email.attachments)}
    for attachment in broker_email.attachments:
        row = db.get_one(Document, uuid.UUID(documents[attachment.filename]["id"]))
        assert row.sha256 == attachment.sha256
        assert storage.get_store().get(row.storage_key) == attachment.data
        assert row.inbound_email_id == uuid.UUID(email["id"])
        assert row.type == DocumentType.UNKNOWN

    # The attached email itself is typed by code and shows who wrote it.
    attached = db.get_one(Document, uuid.UUID(documents[ATTACHED_NAME]["id"]))
    assert attached.type == DocumentType.OTHER and attached.classified_as is None
    assert attached.classification is not None and attached.classification["by"] == "code"
    assert attached.page_count == 1 and len(attached.pages) == 1
    assert f"From: {broker_email.sender_name} <{broker_email.sender}>" in attached.pages[0].text
    assert f"Subject: {broker_email.subject}" in attached.pages[0].text
    assert broker_email.dated
    assert f"Date: {format_datetime(broker_email.received_at)}" in attached.pages[0].text
    stored = db.get_one(InboundEmail, uuid.UUID(email["id"]))
    assert len({d.storage_key for d in stored.documents}) == 4

    events = _opened_events(db, stored.id)
    assert len(events) == 1
    assert events[0].details["sender"] == broker_email.sender
    assert len(events[0].details["document_ids"]) == 3
    assert broker_email.sender in events[0].summary

    # Working the email again takes nothing twice and logs nothing more.
    pipeline.process_email(db, stored)
    db.expire_all()
    stored = db.get_one(InboundEmail, stored.id)
    assert len(stored.documents) == 4
    assert len(_opened_events(db, stored.id)) == 1

    # A person places it: a new submission for the broker they name.
    truth, insured = inbox.truth(inbox.standard.submission_references[0])
    url = f"/api/intake/emails/{email['id']}/resolve"
    response = client.post(
        url,
        headers=sign_in("dexter"),
        json={
            "kind": "new_submission",
            "broker_id": str(truth.broker_id),
            "insured_name": insured.legal_name,
        },
    )
    assert response.status_code == 200, response.text
    done = client.get(f"/api/intake/emails/{email['id']}", headers=sign_in("dexter")).json()
    assert done["status"] == "processed", done["attention"]
    assert len(done["submissions"]) == 1
    submission = db.get_one(Submission, uuid.UUID(done["submissions"][0]["id"]))
    assert submission.broker_id == truth.broker_id
    assert submission.insured.legal_name == insured.legal_name
    assert submission.stage == Stage.EXTRACTED
    assert submission.simulated is False
    assert {d["type"] for d in done["documents"]} == {
        "application",
        "statement_of_values",
        "loss_run",
        "other",
    }
    read = [d for d in done["documents"] if d["type"] != "other"]
    assert all(d["latest_run"]["status"] == "succeeded" for d in read)
    assert len(submission.losses) == len(truth.losses)

    # Placed, it is not opened again.
    pipeline.process_email(db, db.get_one(InboundEmail, stored.id))
    assert (
        db.scalar(
            select(func.count()).select_from(Document).where(Document.inbound_email_id == stored.id)
        )
        == 4
    )


def test_a_referral_read_as_a_new_submission_waits_for_the_broker(
    inbox: Inbox,
    use_model: Callable[..., AnswerKeyModel],
    db: Session,
    client: TestClient,
    sign_in: SignIn,
) -> None:
    truth, insured = inbox.truth(inbox.standard.submission_references[0])
    broker_email = parse_eml(inbox.standard.data)
    use_model(
        _read_as(
            "new_submission",
            [
                {
                    "insured_name": insured.legal_name,
                    "lines": list(truth.lines),
                    "effective_date": truth.effective_date.isoformat(),
                    "attachments": [a.filename for a in broker_email.attachments],
                    "existing_reference": "",
                }
            ],
        )
    )
    email = _upload(client, sign_in, _referral(inbox.standard.data))
    assert email["status"] == "needs_review"
    assert [a["code"] for a in email["attention"]] == ["unknown_sender"]
    assert email["sender_internal"] is True and email["sender_broker"] is None
    # The attached email's own sender is a contact of a known broker: suggested, not acted on.
    contact = db.scalars(
        select(Producer).where(func.lower(Producer.email) == broker_email.sender)
    ).one()
    assert contact.broker_id == truth.broker_id and contact.office_id is not None
    broker = {"id": str(truth.broker_id), "name": contact.broker.name}
    attached_id = next(d["id"] for d in email["documents"] if d["filename"] == ATTACHED_NAME)
    assert email["attached_emails"] == [
        {
            "document_id": attached_id,
            "filename": ATTACHED_NAME,
            "sender": broker_email.sender,
            "sender_name": broker_email.sender_name,
            "internal": False,
            "broker": broker,
        }
    ]
    assert email["suggested_broker"] == broker
    record = pipeline.opened_record(db.get_one(Document, uuid.UUID(attached_id)))
    assert record is not None and record["attached_email"] == {
        "sender": broker_email.sender,
        "sender_name": broker_email.sender_name,
        "subject": broker_email.subject,
    }
    # The broker's documents were classified while it waits; the attached email was not.
    types = {d["filename"]: d["type"] for d in email["documents"]}
    assert types[ATTACHED_NAME] == "other"
    assert {types[a.filename] for a in broker_email.attachments} == {
        "application",
        "statement_of_values",
        "loss_run",
    }

    # The colleague is not a broker's contact, and the organisation's domain no broker's.
    office = {"name": "Head office", "city": "Columbus", "state": "OH"}
    colleague = address_of(COLLEAGUE)
    for refused in (
        {
            "name": "Referral Partners",
            "office": office,
            "contact": {"name": "P", "email": colleague},
        },
        {"name": "Referral Partners", "office": office, "email_domain": colleague.split("@")[1]},
    ):
        response = client.post("/api/intake/brokers", headers=sign_in("dexter"), json=refused)
        assert response.status_code == 422, response.text
        assert "the organisation's own" in response.json()["detail"]

    url = f"/api/intake/emails/{email['id']}/resolve"
    no_broker = client.post(url, headers=sign_in("dexter"), json={"kind": "new_submission"})
    assert no_broker.status_code == 422
    assert no_broker.json()["detail"] == (
        f"Choose the broker: {colleague} is not a known broker contact"
    )

    response = client.post(
        url,
        headers=sign_in("dexter"),
        json={"kind": "new_submission", "broker_id": str(truth.broker_id)},
    )
    assert response.status_code == 200, response.text
    done = client.get(f"/api/intake/emails/{email['id']}", headers=sign_in("dexter")).json()
    assert done["status"] == "processed", done["attention"]
    submission = db.get_one(Submission, uuid.UUID(done["submissions"][0]["id"]))
    assert submission.broker_id == truth.broker_id
    assert submission.insured.legal_name == insured.legal_name
    assert len(submission.documents) == 4
    # Placed with that broker, it takes the contact who wrote the attached email, and so
    # the contact's office.
    assert submission.producer_id == contact.id
    assert submission.office_id == contact.office_id


def test_an_email_already_placed_is_not_opened(
    inbox: Inbox, db: Session, use_model: Callable[..., AnswerKeyModel]
) -> None:
    model = use_model()
    dexter = db.scalars(select(User).where(User.email == address_of("dexter"))).one()
    email, created = pipeline.receive_email(
        db, dexter.organisation_id, _referral(inbox.standard.data), EmailSource.UPLOAD, dexter
    )
    assert created and [d.filename for d in email.documents] == [ATTACHED_NAME]
    # As if it had been placed before attached emails were opened.
    submission = db.scalars(
        select(Submission)
        .where(Submission.organisation_id == dexter.organisation_id)
        .order_by(Submission.reference)
        .limit(1)
    ).one()
    db.add(
        EmailSubmission(
            organisation_id=email.organisation_id,
            inbound_email_id=email.id,
            submission_id=submission.id,
            role=EmailLinkRole.FOLLOW_UP,
        )
    )
    email.kind = EmailKind.UNRELATED
    db.flush()

    pipeline.process_email(db, email)
    db.expire_all()
    assert [d.filename for d in db.get_one(InboundEmail, email.id).documents] == [ATTACHED_NAME]
    assert _opened_events(db, email.id) == []
    assert model.calls == []


def test_an_email_inside_an_attached_email_is_opened_to_a_bound(
    inbox: Inbox, db: Session, use_model: Callable[..., AnswerKeyModel]
) -> None:
    use_model(_read_as("unrelated", []))
    dexter = db.scalars(select(User).where(User.email == address_of("dexter"))).one()
    broker_email = parse_eml(inbox.standard.data)

    def take_in(nested: int) -> InboundEmail:
        email, _ = pipeline.receive_email(
            db,
            dexter.organisation_id,
            _referral(inbox.standard.data, nested=nested),
            EmailSource.UPLOAD,
            dexter,
        )
        pipeline.process_email(db, email)
        db.expire_all()
        return db.get_one(InboundEmail, email.id)

    # Two attached emails deep: the broker's documents are reached.
    within = take_in(nested=1)
    names = {d.filename for d in within.documents}
    assert {a.filename for a in broker_email.attachments} <= names
    assert {"fwd-1.eml", ATTACHED_NAME} <= names
    assert len(_opened_events(db, within.id)) == 2

    # Four deep: three are opened, and the fourth, the broker's, is kept as a document
    # and not opened, on this run or any later one.
    beyond = take_in(nested=3)
    assert pipeline.ATTACHED_EMAIL_DEPTH == 3
    names = {d.filename for d in beyond.documents}
    assert names == {"fwd-3.eml", "fwd-2.eml", "fwd-1.eml", ATTACHED_NAME}
    assert len(_opened_events(db, beyond.id)) == 3
    pipeline.process_email(db, beyond)
    db.expire_all()
    assert len(db.get_one(InboundEmail, beyond.id).documents) == 4
    assert len(_opened_events(db, beyond.id)) == 3


def test_deleting_a_referral_removes_the_documents_taken_from_it(
    inbox: Inbox,
    use_model: Callable[..., AnswerKeyModel],
    db: Session,
    client: TestClient,
    sign_in: SignIn,
) -> None:
    use_model(_read_as("unrelated", []))
    email = _upload(client, sign_in, _referral(inbox.standard.data))
    stored = db.get_one(InboundEmail, uuid.UUID(email["id"]))
    keys = [stored.storage_key, *(d.storage_key for d in stored.documents)]
    assert len(keys) == 5
    assert all(_stored(key) for key in keys)
    assert email["deletion"]["documents"] == 4

    response = client.post(
        f"/api/intake/emails/{email['id']}/delete",
        headers=sign_in("dexter"),
        json={"reason": "Uploaded by mistake"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["documents_deleted"] == 4
    db.expire_all()
    assert db.get(InboundEmail, stored.id) is None
    assert not db.scalars(select(Document).where(Document.storage_key.in_(keys))).all()
    assert not any(_stored(key) for key in keys)


def _stored(key: str) -> bool:
    try:
        storage.get_store().get(key)
    except FileNotFoundError:
        return False
    return True


# -- what cannot be opened, and is said to a person -------------------------------------


def _referral_with(*files: tuple[str, str, bytes]) -> bytes:
    """A colleague's referral carrying the given files, (name, content type, bytes), each
    as a plain attachment, so the referral itself parses whatever the files hold."""
    message = EmailMessage()
    message["From"] = f"Priya Venkataraman <{address_of(COLLEAGUE)}>"
    message["To"] = address_of("dexter")
    message["Subject"] = "Referral: see attached"
    message["Date"] = format_datetime(datetime(2026, 11, 12, 10, 0, tzinfo=UTC))
    message.set_content("Dexter, the broker sent me this one.")
    for name, content_type, data in files:
        maintype, subtype = content_type.split("/")
        message.add_attachment(data, maintype=maintype, subtype=subtype, filename=name)
    return message.as_bytes()


def _entry(inbox: Inbox) -> dict[str, Any]:
    truth, insured = inbox.truth(inbox.standard.submission_references[0])
    return {
        "insured_name": insured.legal_name,
        "lines": list(truth.lines),
        "effective_date": truth.effective_date.isoformat(),
        "attachments": [],
        "existing_reference": "",
    }


def _too_nested(levels: int) -> bytes:
    """An email holding an email holding an email, `levels` deep: more than the parser
    can follow."""
    raw = b"From: a@deep.example\r\nSubject: end\r\n\r\nThe end.\r\n"
    for level in range(levels):
        boundary = f"b{level}".encode()
        raw = (
            b"From: a@deep.example\r\nSubject: x\r\nMIME-Version: 1.0\r\n"
            b'Content-Type: multipart/mixed; boundary="' + boundary + b'"\r\n\r\n'
            b"--"
            + boundary
            + b"\r\nContent-Type: message/rfc822\r\n\r\n"
            + raw
            + b"\r\n--"
            + boundary
            + b"--\r\n"
        )
    return raw


@pytest.mark.parametrize(
    ("data", "why"),
    [
        (b"Just some notes about the account, not an email.", "not an email"),
        (_too_nested(300), "nested past what the parser follows"),
    ],
)
def test_an_attached_file_that_cannot_be_opened_stays_a_document_and_is_said(
    inbox: Inbox,
    use_model: Callable[..., AnswerKeyModel],
    db: Session,
    client: TestClient,
    sign_in: SignIn,
    data: bytes,
    why: str,
) -> None:
    if why != "not an email":
        with pytest.raises(NotAnEmail, match="too many emails or parts inside one another"):
            parse_eml(data)
    use_model(_read_as("new_submission", [_entry(inbox)]))
    email = _upload(
        client,
        sign_in,
        _referral_with(
            ("notes.eml", "application/octet-stream", data),
            ("application.pdf", "application/pdf", b"%PDF-1.4 x"),
        ),
    )
    assert email["status"] == "needs_review", why
    assert (
        "attached_email_unreadable",
        "notes.eml could not be opened as an email; it is kept as a document",
    ) in {(a["code"], a["message"]) for a in email["attention"]}
    assert sorted(d["filename"] for d in email["documents"]) == ["application.pdf", "notes.eml"]
    notes = db.get_one(
        Document,
        uuid.UUID(next(d["id"] for d in email["documents"] if d["filename"] == "notes.eml")),
    )
    assert not pipeline.was_opened(notes)
    assert notes.pages == []
    assert _opened_events(db, notes.inbound_email_id) == []  # type: ignore[arg-type]


def test_an_attached_email_past_the_bound_is_said(
    inbox: Inbox, db: Session, use_model: Callable[..., AnswerKeyModel]
) -> None:
    use_model(_read_as("new_submission", [_entry(inbox)]))
    dexter = db.scalars(select(User).where(User.email == address_of("dexter"))).one()
    email, _ = pipeline.receive_email(
        db,
        dexter.organisation_id,
        _referral(inbox.standard.data, nested=3),
        EmailSource.UPLOAD,
        dexter,
    )
    pipeline.process_email(db, email)
    note = {
        "code": "attached_email_too_deep",
        "message": f"{ATTACHED_NAME} was not opened: it sits more than three emails deep",
    }
    assert note in email.attention
    pipeline.process_email(db, email)
    assert note in email.attention


def test_nul_in_an_attached_emails_headers_is_not_stored(
    inbox: Inbox,
    use_model: Callable[..., AnswerKeyModel],
    db: Session,
    client: TestClient,
    sign_in: SignIn,
) -> None:
    inner = (
        b"From: =?utf-8?q?ab=00c=40agency.example?=\r\n"
        b"To: priya.venkataraman@quillfeather.example\r\n"
        b"Subject: =?utf-8?q?New=00account?=\r\n"
        b"MIME-Version: 1.0\r\n"
        b'Content-Type: multipart/mixed; boundary="nul"\r\n\r\n'
        b"--nul\r\nContent-Type: text/plain\r\n\r\nPlease quote.\r\n"
        b"--nul\r\nContent-Type: application/pdf\r\nContent-Disposition: attachment; "
        b'filename="application.pdf"\r\nContent-Transfer-Encoding: base64\r\n\r\n'
        b"JVBERi0xLjQgeA==\r\n--nul--\r\n"
    )
    parsed = parse_eml(inner)
    assert "\x00" in parsed.sender and "\x00" in parsed.subject
    use_model(_read_as("unrelated", []))
    email = _upload(client, sign_in, _referral(inner))
    assert "application.pdf" in {d["filename"] for d in email["documents"]}
    (event,) = _opened_events(db, uuid.UUID(email["id"]))
    assert event.details["sender"] == "abc@agency.example"
    assert event.details["subject"] == "Newaccount"
    assert "\x00" not in event.summary


def test_an_attached_email_without_a_date_says_its_date_is_unknown(
    db: Session, client: TestClient, sign_in: SignIn, use_model: Callable[..., AnswerKeyModel]
) -> None:
    inner = (
        b"From: Tamsin Ure <tamsin.ure@hollowell-brokers.example>\r\n"
        b"To: priya.venkataraman@quillfeather.example\r\nSubject: Undated\r\n\r\nHello.\r\n"
    )
    assert parse_eml(inner).dated is False
    use_model(_read_as("unrelated", []))
    email = _upload(client, sign_in, _referral(inner))
    attached = db.get_one(
        Document,
        uuid.UUID(next(d["id"] for d in email["documents"] if d["filename"] == ATTACHED_NAME)),
    )
    page = attached.pages[0].text
    assert "Date: unknown" in page
    assert page.count("Date:") == 1


# -- the simulated mark (depth contract A20) ---------------------------------------------


def _simulated(broker_email: bytes) -> bytes:
    message = email_package.message_from_bytes(broker_email, policy=policy.default)
    message[SIMULATED_HEADER] = "yes"
    return message.as_bytes()


@pytest.mark.parametrize(
    ("attached_is_simulated", "source", "marked"),
    [
        (True, EmailSource.UPLOAD, True),
        (False, EmailSource.UPLOAD, False),
        (True, EmailSource.MAILBOX, False),
    ],
)
def test_a_referral_carrying_a_simulated_case_opens_a_simulated_submission(
    inbox: Inbox,
    db: Session,
    use_model: Callable[..., AnswerKeyModel],
    attached_is_simulated: bool,
    source: EmailSource,
    marked: bool,
) -> None:
    use_model(_read_as("unrelated", []))
    dexter = db.scalars(select(User).where(User.email == address_of("dexter"))).one()
    broker_email = inbox.standard.data
    if attached_is_simulated:
        broker_email = _simulated(broker_email)
        assert parse_eml(broker_email).simulated
    raw = _referral(broker_email)
    assert not parse_eml(raw).simulated
    email, _ = pipeline.receive_email(
        db, dexter.organisation_id, raw, source, dexter if source == EmailSource.UPLOAD else None
    )
    pipeline.process_email(db, email)
    truth, insured = inbox.truth(inbox.standard.submission_references[0])
    pipeline.resolve_email(
        db,
        email,
        dexter,
        kind=EmailKind.NEW_SUBMISSION,
        broker=db.get_one(Broker, truth.broker_id),
        insured_name=insured.legal_name,
    )
    pipeline.process_email(db, email)
    (link,) = email.links
    assert link.submission.simulated is marked


# -- files a pass stored before it was rolled back -------------------------------------------


def test_deleting_an_email_removes_files_a_failed_pass_left(
    inbox: Inbox,
    db: Session,
    client: TestClient,
    sign_in: SignIn,
    use_model: Callable[..., AnswerKeyModel],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_model()
    dexter = db.scalars(select(User).where(User.email == address_of("dexter"))).one()
    email, _ = pipeline.receive_email(
        db, dexter.organisation_id, _referral(inbox.standard.data), EmailSource.UPLOAD, dexter
    )
    email_id = email.id
    folder = Path(get_settings().local_storage_dir) / storage.email_prefix(
        dexter.organisation_id, email_id
    )

    def fail(*args: Any) -> None:
        raise RuntimeError("the pass stops after the attached email was opened")

    monkeypatch.setattr(pipeline, "_read", fail)
    savepoint = db.begin_nested()
    with pytest.raises(RuntimeError):
        pipeline.process_email(db, email)
    savepoint.rollback()
    db.expire_all()
    # The opened files are stored, and no row names them.
    rows = {d.storage_key for d in db.get_one(InboundEmail, email_id).documents}
    files = {str(p.relative_to(folder.parents[2])) for p in folder.iterdir()}
    assert len(rows) == 1 and len(files) == 5
    assert files - rows - {db.get_one(InboundEmail, email_id).storage_key}

    response = client.post(
        f"/api/intake/emails/{email_id}/delete",
        headers=sign_in("dexter"),
        json={"reason": "It carried real data"},
    )
    assert response.status_code == 200, response.text
    assert not folder.exists()


def test_a_local_store_deletes_one_folder_and_nothing_beside_it(tmp_path: Path) -> None:
    store = storage.LocalStore(tmp_path)
    one, other = uuid.uuid4(), uuid.uuid4()
    organisation = uuid.uuid4()
    prefix = storage.email_prefix(organisation, one)
    beside = storage.email_prefix(organisation, other)
    store.put(prefix + "message.eml", b"a", "message/rfc822")
    store.put(prefix + "01-file.pdf", b"b", "application/pdf")
    store.put(beside + "message.eml", b"c", "message/rfc822")
    # A folder whose name starts the same is another folder.
    store.put(prefix.rstrip("/") + "0/message.eml", b"d", "message/rfc822")

    store.delete_prefix(prefix)
    assert not (tmp_path / prefix).exists()
    assert store.get(beside + "message.eml") == b"c"
    assert store.get(prefix.rstrip("/") + "0/message.eml") == b"d"
    store.delete_prefix(prefix)  # nothing left is no error

    for unsafe in ("", "/", f"{organisation}/emails/{other}", "../", f"{organisation}/../../"):
        with pytest.raises(ValueError):
            store.delete_prefix(unsafe)
    assert store.get(beside + "message.eml") == b"c"


class _Unreachable(Exception):
    """Storage that does not answer for a moment."""


def test_a_storage_read_that_fails_stops_the_pass_and_a_retry_opens_the_email(
    inbox: Inbox,
    db: Session,
    use_model: Callable[..., AnswerKeyModel],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_model(_read_as("new_submission", [_entry(inbox)]))
    dexter = db.scalars(select(User).where(User.email == address_of("dexter"))).one()
    email, _ = pipeline.receive_email(
        db, dexter.organisation_id, _referral(inbox.standard.data), EmailSource.UPLOAD, dexter
    )
    (attached,) = email.documents
    real = storage.get_store()

    class Failing:
        def __getattr__(self, name: str) -> Any:
            return getattr(real, name)

        def get(self, key: str) -> bytes:
            if key == attached.storage_key:
                raise _Unreachable(key)
            return real.get(key)

    monkeypatch.setattr(storage, "get_store", lambda: Failing())
    savepoint = db.begin_nested()
    with pytest.raises(_Unreachable):
        pipeline.process_email(db, email)
    savepoint.rollback()
    db.expire_all()
    email = db.get_one(InboundEmail, email.id)
    assert [d.filename for d in email.documents] == [ATTACHED_NAME]
    assert email.links == []

    # Storage answers again: working the email again opens it and takes its documents.
    monkeypatch.setattr(storage, "get_store", lambda: real)
    pipeline.process_email(db, email)
    names = {d.filename for d in email.documents}
    assert names == {
        ATTACHED_NAME,
        *(a.filename for a in parse_eml(inbox.standard.data).attachments),
    }
    assert len(_opened_events(db, email.id)) == 1
    assert "attached_email_unreadable" not in {n["code"] for n in email.attention}


def test_an_attached_email_without_attachments_is_logged_once_when_opened(
    db: Session, client: TestClient, sign_in: SignIn, use_model: Callable[..., AnswerKeyModel]
) -> None:
    inner = (
        b"From: Tamsin Ure <tamsin.ure@hollowell-brokers.example>\r\n"
        b"To: priya.venkataraman@quillfeather.example\r\nSubject: A note\r\n"
        b"Date: Mon, 09 Nov 2026 09:00:00 +0000\r\n\r\nNothing attached.\r\n"
    )
    assert parse_eml(inner).attachments == []
    use_model(_read_as("unrelated", []))
    email = _upload(client, sign_in, _referral(inner))
    stored = db.get_one(InboundEmail, uuid.UUID(email["id"]))
    (attached,) = stored.documents
    assert pipeline.was_opened(attached) and attached.page_count == 1
    (event,) = _opened_events(db, stored.id)
    assert event.summary == (
        f"Opened {ATTACHED_NAME}, an email from tamsin.ure@hollowell-brokers.example: "
        "no documents were taken from it: it has no attachments"
    )
    assert event.details["document_ids"] == []

    pipeline.process_email(db, stored)
    assert len(_opened_events(db, stored.id)) == 1


# -- what is stored of an attachment's name and type ------------------------------------------

_NUL_NAMED = (
    b"From: Tamsin Ure <tamsin.ure@hollowell-brokers.example>\r\n"
    b"To: priya.venkataraman@quillfeather.example\r\nSubject: Forms\r\n"
    b"Date: Mon, 09 Nov 2026 09:00:00 +0000\r\nMIME-Version: 1.0\r\n"
    b'Content-Type: multipart/mixed; boundary="nul"\r\n\r\n'
    b"--nul\r\nContent-Type: text/plain\r\n\r\nThe forms.\r\n"
    b"--nul\r\nContent-Type: application/pdf\r\nContent-Disposition: attachment; "
    b"filename*=utf-8''a%00b.pdf\r\nContent-Transfer-Encoding: base64\r\n\r\n"
    b"JVBERi0xLjQgeA==\r\n--nul--\r\n"
)


def test_a_nul_in_an_uploaded_emails_attachment_name_is_not_stored(
    db: Session, client: TestClient, sign_in: SignIn, use_model: Callable[..., AnswerKeyModel]
) -> None:
    assert parse_eml(_NUL_NAMED).attachments[0].filename == "a\x00b.pdf"
    use_model(_read_as("unrelated", []))
    email = _upload(client, sign_in, _NUL_NAMED)
    assert [(d["filename"], d["content_type"]) for d in email["documents"]] == [
        ("ab.pdf", "application/pdf")
    ]


def test_a_nul_in_an_attached_emails_attachment_name_is_not_stored(
    db: Session, client: TestClient, sign_in: SignIn, use_model: Callable[..., AnswerKeyModel]
) -> None:
    use_model(_read_as("unrelated", []))
    email = _upload(client, sign_in, _referral(_NUL_NAMED))
    assert {d["filename"] for d in email["documents"]} == {ATTACHED_NAME, "ab.pdf"}
    assert email["status"] == "unrelated"


# -- an email read as unrelated that could not be seen whole ----------------------------------


def test_an_unrelated_reading_of_an_email_not_seen_whole_waits_for_a_person(
    db: Session, client: TestClient, sign_in: SignIn, use_model: Callable[..., AnswerKeyModel]
) -> None:
    use_model(_read_as("unrelated", []))
    note = {
        "code": "attached_email_unreadable",
        "message": "notes.eml could not be opened as an email; it is kept as a document",
    }
    email = _upload(
        client,
        sign_in,
        _referral_with(("notes.eml", "application/octet-stream", b"Not an email at all.")),
    )
    assert (email["kind"], email["status"]) == ("unrelated", "needs_review")
    assert [{"code": a["code"], "message": a["message"]} for a in email["attention"]] == [note]
    stored = db.get_one(InboundEmail, uuid.UUID(email["id"]))
    pipeline.process_email(db, stored)
    assert stored.status == "needs_review" and stored.attention == [note]

    # A person decides it is not a submission: it is unrelated, quietly, from then on.
    response = client.post(
        f"/api/intake/emails/{email['id']}/resolve",
        headers=sign_in("dexter"),
        json={"kind": "unrelated"},
    )
    assert response.status_code == 200, response.text
    done = client.get(f"/api/intake/emails/{email['id']}", headers=sign_in("dexter")).json()
    assert (done["kind"], done["status"], done["attention"]) == ("unrelated", "unrelated", [])
    db.expire_all()
    stored = db.get_one(InboundEmail, stored.id)
    pipeline.process_email(db, stored)
    assert (stored.status, stored.attention) == ("unrelated", [])


# -- whose the attached email is ---------------------------------------------------------------


def _written_by(sender: str, subject: str = "A new account") -> bytes:
    """An attached email from `sender` (a From header's value), with no attachments."""
    return (
        f"From: {sender}\r\nTo: {address_of(COLLEAGUE)}\r\nSubject: {subject}\r\n"
        "Date: Mon, 09 Nov 2026 09:00:00 +0000\r\n\r\nPlease quote.\r\n"
    ).encode()


def _attached_eml(name: str, data: bytes) -> tuple[str, str, bytes]:
    return (name, "application/octet-stream", data)


def _by_file(email: dict[str, Any]) -> dict[str, tuple[str | None, bool, str | None]]:
    return {
        a["filename"]: (a["sender"], a["internal"], a["broker"]["id"] if a["broker"] else None)
        for a in email["attached_emails"]
    }


def test_an_attached_email_from_no_broker_or_a_colleague_suggests_none(
    inbox: Inbox,
    use_model: Callable[..., AnswerKeyModel],
    client: TestClient,
    sign_in: SignIn,
) -> None:
    use_model(_read_as("new_submission", [_entry(inbox)]))
    stranger = "ada.quint@unlisted-agency.example"
    email = _upload(
        client,
        sign_in,
        _referral_with(
            _attached_eml("stranger.eml", _written_by(f"Ada Quint <{stranger.upper()}>")),
            _attached_eml("colleague.eml", _written_by(f"Dexter <{address_of('dexter')}>")),
        ),
    )
    assert [a["code"] for a in email["attention"]] == ["unknown_sender"]
    assert _by_file(email) == {
        "stranger.eml": (stranger, False, None),
        "colleague.eml": (address_of("dexter"), True, None),
    }
    assert {a["filename"]: a["sender_name"] for a in email["attached_emails"]} == {
        "stranger.eml": "Ada Quint",
        "colleague.eml": "Dexter",
    }
    assert email["sender_broker"] is None and email["suggested_broker"] is None


def _two_contacts(db: Session, *, same_broker: bool) -> tuple[Producer, Producer]:
    producers = db.scalars(
        select(Producer)
        .join(User, User.organisation_id == Producer.organisation_id)
        .where(User.email == address_of("dexter"))
        .order_by(Producer.email)
    ).all()
    first = producers[0]
    second = next(p for p in producers[1:] if (p.broker_id == first.broker_id) is same_broker)
    return first, second


@pytest.mark.parametrize("same_broker", [False, True])
def test_two_attached_emails_suggest_a_broker_only_when_both_are_its(
    inbox: Inbox,
    use_model: Callable[..., AnswerKeyModel],
    db: Session,
    client: TestClient,
    sign_in: SignIn,
    same_broker: bool,
) -> None:
    use_model(_read_as("new_submission", [_entry(inbox)]))
    one, other = _two_contacts(db, same_broker=same_broker)
    email = _upload(
        client,
        sign_in,
        _referral_with(
            _attached_eml("one.eml", _written_by(f"{one.name} <{one.email}>")),
            _attached_eml("other.eml", _written_by(f"{other.name} <{other.email}>")),
            _attached_eml("stranger.eml", _written_by("ada.quint@unlisted-agency.example")),
        ),
    )
    assert _by_file(email) == {
        "one.eml": (one.email.lower(), False, str(one.broker_id)),
        "other.eml": (other.email.lower(), False, str(other.broker_id)),
        "stranger.eml": ("ada.quint@unlisted-agency.example", False, None),
    }
    if not same_broker:
        assert email["suggested_broker"] is None
        return
    assert email["suggested_broker"] == {"id": str(one.broker_id), "name": one.broker.name}

    # Placed with that broker, two of its contacts wrote: neither is taken.
    response = client.post(
        f"/api/intake/emails/{email['id']}/resolve",
        headers=sign_in("dexter"),
        json={"kind": "new_submission", "broker_id": str(one.broker_id)},
    )
    assert response.status_code == 200, response.text
    done = client.get(f"/api/intake/emails/{email['id']}", headers=sign_in("dexter")).json()
    submission = db.get_one(Submission, uuid.UUID(done["submissions"][0]["id"]))
    assert submission.broker_id == one.broker_id
    assert submission.producer_id is None and submission.office_id is None


def test_who_wrote_an_attached_email_opened_before_it_was_kept_is_filled_in_on_the_next_pass(
    inbox: Inbox,
    use_model: Callable[..., AnswerKeyModel],
    db: Session,
    client: TestClient,
    sign_in: SignIn,
) -> None:
    use_model(_read_as("new_submission", [_entry(inbox)]))
    dexter = db.scalars(select(User).where(User.email == address_of("dexter"))).one()
    email, _ = pipeline.receive_email(
        db, dexter.organisation_id, _referral(inbox.standard.data), EmailSource.UPLOAD, dexter
    )
    pipeline.process_email(db, email)
    attached = next(d for d in email.documents if d.filename == ATTACHED_NAME)
    assert attached.classification is not None
    kept = attached.classification["attached_email"]
    # As intake wrote it before who wrote the attached email was kept; then a person
    # sets its type, which keeps the code's record under `previous`.
    older = {k: v for k, v in attached.classification.items() if k != "attached_email"}
    attached.classification = older
    pipeline.set_document_type(db, attached, DocumentType.BROKER_EMAIL, dexter)
    person = dict(attached.classification)
    pages = [p.text for p in attached.pages]
    db.flush()
    url = f"/api/intake/emails/{email.id}"
    before = client.get(url, headers=sign_in("dexter")).json()
    assert [(a["filename"], a["sender"], a["broker"]) for a in before["attached_emails"]] == [
        (ATTACHED_NAME, None, None)
    ]
    assert before["suggested_broker"] is None
    opened = len(_opened_events(db, email.id))
    documents = len(email.documents)

    pipeline.process_email(db, email)
    db.flush()
    db.expire_all()
    attached = db.get_one(Document, attached.id)
    assert attached.classification == {**person, "previous": {**older, "attached_email": kept}}
    assert attached.type == DocumentType.BROKER_EMAIL
    assert [p.text for p in attached.pages] == pages
    assert len(_opened_events(db, email.id)) == opened == 1
    assert len(db.get_one(InboundEmail, email.id).documents) == documents

    # The person's type stands, and the broker is still suggested from the attached email.
    truth, _insured = inbox.truth(inbox.standard.submission_references[0])
    after = client.get(url, headers=sign_in("dexter")).json()
    assert after["suggested_broker"]["id"] == str(truth.broker_id)
    assert after["attached_emails"][0]["sender"] == parse_eml(inbox.standard.data).sender


def test_the_email_detail_reads_no_stored_file_and_parses_no_email(
    inbox: Inbox,
    use_model: Callable[..., AnswerKeyModel],
    client: TestClient,
    sign_in: SignIn,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_model(_read_as("new_submission", [_entry(inbox)]))
    email = _upload(client, sign_in, _referral(inbox.standard.data))
    real = storage.get_store()

    class NoReads:
        def __getattr__(self, name: str) -> Any:
            return getattr(real, name)

        def get(self, key: str) -> bytes:
            raise AssertionError(f"the detail read {key}")

    def no_parsing(*args: Any) -> None:
        raise AssertionError("the detail parsed an email")

    monkeypatch.setattr(storage, "get_store", lambda: NoReads())
    for name in ("parse_eml", "parse_msg", "_parse_email_file"):
        monkeypatch.setattr(pipeline, name, no_parsing)
    shown = client.get(f"/api/intake/emails/{email['id']}", headers=sign_in("dexter"))
    assert shown.status_code == 200, shown.text
    truth, _insured = inbox.truth(inbox.standard.submission_references[0])
    assert shown.json()["suggested_broker"]["id"] == str(truth.broker_id)


@pytest.mark.parametrize("limit", ["count", "bytes"])
def test_combined_limit_keeps_current_and_queued_bodies(
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
    limit: str,
) -> None:
    from app.intake import isolation

    nested = _written_by("note@broker.example", "Queued note")
    parent = _referral_with(
        _attached_eml("inner.eml", nested),
        ("large.txt", "text/plain", b"Over budget"),
    )
    org = db.scalars(select(User)).first()
    assert org
    mail, _ = pipeline.receive_email(
        db,
        org.organisation_id,
        _referral_with(_attached_eml("parent.eml", parent)),
        EmailSource.UPLOAD,
    )
    if limit == "count":
        monkeypatch.setattr(isolation, "MAX_ATTACHMENTS", 2)
    else:
        monkeypatch.setattr(isolation, "MAX_EXPANDED", len(parent) + len(nested))
    for _attempt in range(2):
        notes: list[dict[str, str]] = []
        pipeline._open_attached_emails(db, mail, notes)
        assert [note["code"] for note in notes] == [pipeline.PARTLY_READ]
        docs = {d.filename: d for d in mail.documents}
        assert sorted(docs) == ["inner.eml", "parent.eml"]
        assert all(pipeline.was_opened(d) and d.page_count == 1 for d in docs.values())
        assert "Queued note" in docs["inner.eml"].pages[0].text
        assert "Dexter" in docs["parent.eml"].pages[0].text
    events = _opened_events(db, mail.id)
    assert len(events) == 2 and any(e.details.get("omitted") == 1 for e in events)
