"""Deleting a received email, with everything read from it, and redacting the log."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from app import storage
from app.intake import jobs
from app.models import (
    ActivityEvent,
    Document,
    Fact,
    InboundEmail,
    Insured,
    Loss,
    Submission,
)
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from uw_evals.answer_key_model import AnswerKeyModel
from uw_evals.dataset import SampleInbox as Inbox

Upload = Callable[..., dict[str, Any]]
SignIn = Callable[[str], dict[str, str]]


def _delete(
    client: TestClient, headers: dict[str, str], email_id: str, reason: str = "Real data"
) -> Any:
    return client.post(
        f"/api/intake/emails/{email_id}/delete", headers=headers, json={"reason": reason}
    )


def _log_mentions(db: Session, needle: str) -> list[str]:
    """Activity rows whose summary or details still contain `needle`."""
    rows = db.execute(
        text("SELECT action FROM activity_event WHERE summary ILIKE :n OR details::text ILIKE :n"),
        {"n": f"%{needle}%"},
    ).all()
    return [row.action for row in rows]


def _stored(key: str) -> bool:
    try:
        storage.get_store().get(key)
    except FileNotFoundError:
        return False
    return True


def _count(db: Session, model: type) -> int:
    return db.scalar(select(func.count()).select_from(model)) or 0


@pytest.fixture
def unrelated(use_model: Callable[..., AnswerKeyModel]) -> AnswerKeyModel:
    """A model that reads every email as unrelated, as with an internal message."""

    def read_as_unrelated(task: str, data: dict[str, Any]) -> dict[str, Any]:
        if task == "email.read":
            return {
                "kind": "unrelated",
                "confidence": 0.95,
                "reason": "Internal",
                "submissions": [],
            }
        return data

    return use_model(read_as_unrelated)


def test_the_uploader_deletes_an_email_and_its_files(
    upload: Upload,
    unrelated: AnswerKeyModel,
    inbox: Inbox,
    db: Session,
    client: TestClient,
    sign_in: SignIn,
) -> None:
    rendered = inbox.standard
    email = upload(rendered, who="dexter")
    assert email["status"] == "unrelated"
    stored = db.get_one(InboundEmail, uuid.UUID(email["id"]))
    keys = [stored.storage_key, *(d.storage_key for d in stored.documents)]
    subject = stored.subject
    assert all(_stored(k) for k in keys)
    assert _log_mentions(db, subject)  # the log names it, until it is deleted

    # Shown to the uploader as allowed, with what it would remove.
    assert email["deletion"] == {
        "allowed": True,
        "reason": None,
        "submissions_deleted": [],
        "submissions_changed": [],
        "documents": 3,
        "other_emails": 0,
    }
    response = _delete(client, sign_in("dexter"), email["id"], "Uploaded a real email by mistake")
    assert response.status_code == 200, response.text
    assert response.json() == {
        "submissions_deleted": [],
        "submissions_changed": [],
        "documents_deleted": 3,
    }

    db.expire_all()
    assert db.get(InboundEmail, uuid.UUID(email["id"])) is None
    # Only the email's own documents: the seed's deliveries carry documents of their own.
    assert not db.scalars(select(Document).where(Document.storage_key.in_(keys))).all()
    assert not any(_stored(k) for k in keys)
    assert (
        client.get(f"/api/intake/emails/{email['id']}", headers=sign_in("dexter")).status_code
        == 404
    )

    # The trail stays, without what the email said.
    assert _log_mentions(db, subject) == []
    # The sender also sent seeded submissions, whose history rightly names them; none of
    # this email's own events does any more.
    own = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.subject_type == "inbound_email",
            ActivityEvent.subject_id == stored.id,
            ActivityEvent.action != "email.deleted",
        )
    ).all()
    assert own and all(stored.sender not in (e.summary + str(e.details)) for e in own)
    received = db.scalars(
        select(ActivityEvent).where(ActivityEvent.action == "email.received")
    ).one()
    assert received.summary == "Removed when the email it concerned was deleted"
    assert received.details["redacted"] is True
    deleted = db.scalars(select(ActivityEvent).where(ActivityEvent.action == "email.deleted")).one()
    assert deleted.actor_user is not None and deleted.actor_user.name == "Dexter Lindgren"
    assert deleted.details["reason"] == "Uploaded a real email by mistake"
    assert received.details["deletion_event_id"] == str(deleted.id)


def test_held_mail_and_interrupted_erasure(
    upload: Upload,
    unrelated: AnswerKeyModel,
    inbox: Inbox,
    db: Session,
    client: TestClient,
    sign_in: SignIn,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.intake import erasure
    from app.models import Erasure

    email = upload(inbox.standard, who="dexter")
    stored = db.get_one(InboundEmail, uuid.UUID(email["id"]))
    org, key = stored.organisation_id, stored.storage_key
    stored.retention_hold = True
    db.commit()
    headers = sign_in("dexter")
    assert _delete(client, headers, email["id"]).status_code == 403
    assert _stored(key)
    stored.retention_hold = False
    db.commit()

    def outage(row: Erasure) -> None:
        raise OSError("private storage exception")

    with monkeypatch.context() as patch:
        patch.setattr(erasure, "_remove", outage)
        result = _delete(client, headers, email["id"])
        assert result.status_code == 503 and "private storage" not in result.text
    assert _stored(key)
    assert client.get("/api/intake/emails/" + email["id"], headers=headers).status_code == 404
    rows = db.scalars(select(Erasure).where(Erasure.organisation_id == org)).all()
    assert len(rows) == 5 and all(r.attempts == 1 and r.target for r in rows)
    from app.config import get_settings

    with pytest.raises(ValueError):
        erasure.retry(db, uuid.uuid4(), uuid.UUID(email["id"]))
    with monkeypatch.context() as patch:
        patch.setattr(get_settings(), "installed_org", str(org))
        with pytest.raises(ValueError):
            erasure.retry(db, org, uuid.UUID(email["id"]))
    assert _stored(key)
    storage.get_store().delete(key)
    assert erasure.retry(db, org, uuid.UUID(email["id"])) == 0
    assert erasure.retry(db, org, uuid.UUID(email["id"])) == 0
    assert all(r.attempts == 2 and not r.target and r.completed_at for r in rows)


def test_only_the_uploader_or_a_manager_may_delete(
    upload: Upload,
    unrelated: AnswerKeyModel,
    inbox: Inbox,
    client: TestClient,
    sign_in: SignIn,
) -> None:
    email = upload(inbox.standard, who="dexter")
    for who in ("priya", "ignatius", "rowan"):
        detail = client.get(f"/api/intake/emails/{email['id']}", headers=sign_in(who)).json()
        assert detail["deletion"]["allowed"] is False
        assert _delete(client, sign_in(who), email["id"]).status_code == 403, who
    priya = client.get(f"/api/intake/emails/{email['id']}", headers=sign_in("priya")).json()
    assert priya["uploaded_by"] == "Dexter Lindgren"
    assert priya["deletion"]["reason"] == (
        "Only Dexter Lindgren, who uploaded this email, or an underwriting manager can delete it"
    )
    no_reason = client.post(
        f"/api/intake/emails/{email['id']}/delete", headers=sign_in("dexter"), json={"reason": ""}
    )
    assert no_reason.status_code == 422
    assert _delete(client, sign_in("constance"), email["id"]).status_code == 200


def test_deleting_an_email_deletes_the_submission_it_opened(
    upload: Upload,
    model: AnswerKeyModel,
    inbox: Inbox,
    db: Session,
    client: TestClient,
    sign_in: SignIn,
) -> None:
    before = {m: _count(db, m) for m in (Submission, Insured, Loss, Fact)}
    email = upload(inbox.standard, who="priya")
    submission = db.get_one(Submission, uuid.UUID(email["submissions"][0]["id"]))
    name, reference = submission.insured.legal_name, submission.reference
    assert _log_mentions(db, name)

    detail = client.get(f"/api/intake/emails/{email['id']}", headers=sign_in("constance")).json()
    assert [s["reference"] for s in detail["deletion"]["submissions_deleted"]] == [reference]

    response = _delete(client, sign_in("constance"), email["id"])
    assert response.status_code == 200, response.text
    assert response.json()["submissions_deleted"] == [reference]
    db.expire_all()
    # Back to the seeded book exactly.
    assert {m: _count(db, m) for m in before} == before
    assert db.get(Submission, submission.id) is None
    assert _log_mentions(db, name) == []
    # Its history is kept, redacted and detached from the deleted submission.
    kept = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.subject_type == "submission", ActivityEvent.subject_id == submission.id
        )
    ).all()
    assert kept and all(e.submission_id is None and e.details["redacted"] for e in kept)
    deleted = db.scalars(select(ActivityEvent).where(ActivityEvent.action == "email.deleted")).one()
    assert deleted.details["submissions_deleted"] == [reference]


def test_deleting_a_follow_up_takes_out_only_what_it_brought(
    upload: Upload,
    model: AnswerKeyModel,
    inbox: Inbox,
    db: Session,
    client: TestClient,
    sign_in: SignIn,
) -> None:
    first, follow_up = inbox.late_pair
    opened = upload(first, who="dexter")
    submission_id = uuid.UUID(opened["submissions"][0]["id"])
    earlier = {
        f.id: f.value for f in db.scalars(select(Fact).where(Fact.submission_id == submission_id))
    }
    late = upload(follow_up, who="dexter")
    assert db.scalar(
        select(func.count()).select_from(Loss).where(Loss.submission_id == submission_id)
    )
    loss_run = next(d for d in late["documents"] if d["type"] == "loss_run")

    detail = client.get(f"/api/intake/emails/{late['id']}", headers=sign_in("dexter")).json()
    assert [s["id"] for s in detail["deletion"]["submissions_changed"]] == [str(submission_id)]
    assert detail["deletion"]["submissions_deleted"] == []
    assert _delete(client, sign_in("dexter"), late["id"]).status_code == 200

    db.expire_all()
    submission = db.get_one(Submission, submission_id)
    assert submission.losses == []
    assert len(submission.documents) == 2
    assert db.get(Document, uuid.UUID(loss_run["id"])) is None
    remaining = {
        f.id: f.value for f in db.scalars(select(Fact).where(Fact.submission_id == submission_id))
    }
    assert remaining == earlier
    assert _log_mentions(db, loss_run["filename"]) == []
    # The submission's own history says something was removed, and why.
    activity = client.get(
        f"/api/submissions/{submission_id}/activity", headers=sign_in("dexter")
    ).json()
    assert activity[0]["action"] == "email.deleted"
    assert activity[0]["details"]["submissions_changed"] == [submission.reference]


def test_deleting_the_first_email_also_clears_its_follow_ups_documents(
    upload: Upload,
    model: AnswerKeyModel,
    inbox: Inbox,
    db: Session,
    client: TestClient,
    sign_in: SignIn,
) -> None:
    first, follow_up = inbox.late_pair
    opened = upload(first, who="dexter")
    late = upload(follow_up, who="dexter")
    later = db.get_one(InboundEmail, uuid.UUID(late["id"]))
    late_keys = [d.storage_key for d in later.documents]
    later.retention_hold = True
    db.commit()
    assert _delete(client, sign_in("dexter"), opened["id"]).status_code == 409
    assert all(_stored(k) for k in late_keys)
    later.retention_hold = False
    db.commit()

    detail = client.get(f"/api/intake/emails/{opened['id']}", headers=sign_in("dexter")).json()
    assert detail["deletion"]["other_emails"] == 1
    assert detail["deletion"]["documents"] == 3
    assert _delete(client, sign_in("dexter"), opened["id"]).status_code == 200

    db.expire_all()
    remaining = db.get_one(InboundEmail, uuid.UUID(late["id"]))
    assert remaining.documents == [] and remaining.links == []
    assert [a["code"] for a in remaining.attention] == ["submission_deleted"]
    assert not any(_stored(k) for k in late_keys)


def test_the_log_exception_is_only_redaction_during_a_deletion(db: Session) -> None:
    event_id = db.scalars(select(ActivityEvent.id).limit(1)).one()
    marked = '{"redacted": true}'
    attempts = [
        # Without the switch, nothing changes.
        ("off", f"UPDATE activity_event SET details = '{marked}' WHERE id = :id"),
        # With it, only a redaction marked as such is allowed...
        ("on", "UPDATE activity_event SET summary = 'rewritten' WHERE id = :id"),
        # ...and never a change to who did what.
        ("on", f"UPDATE activity_event SET action = 'x', details = '{marked}' WHERE id = :id"),
        ("on", f"UPDATE activity_event SET actor_label = 'x', details = '{marked}' WHERE id = :id"),
        ("on", "DELETE FROM activity_event WHERE id = :id"),
    ]
    for switch, statement in attempts:
        with pytest.raises(DBAPIError, match="append-only"), db.begin_nested():
            db.execute(text("SELECT set_config('workbench.redacting', :s, true)"), {"s": switch})
            db.execute(text(statement), {"id": event_id})
    with pytest.raises(DBAPIError, match="append-only"), db.begin_nested():
        db.execute(text("SELECT set_config('workbench.redacting', 'on', true)"))
        db.execute(
            text(
                f"UPDATE activity_event SET summary = 'gone', details = '{marked}' WHERE id = :id"
            ),
            {"id": event_id},
        )
        db.execute(text("SELECT set_config('workbench.redacting', 'off', true)"))


def test_background_work_on_a_deleted_email_or_document_does_nothing() -> None:
    jobs.process_in_new_session(uuid.uuid4())
    jobs.reread_in_new_session(uuid.uuid4())


def test_held_link_without_documents_protects_origin(
    upload: Upload,
    model: AnswerKeyModel,
    inbox: Inbox,
    db: Session,
    client: TestClient,
    sign_in: SignIn,
) -> None:
    from app.models import Erasure

    first, follow_up = inbox.late_pair
    origin = upload(first, who="dexter")
    late = upload(follow_up, who="dexter")
    later = db.get_one(InboundEmail, uuid.UUID(late["id"]))
    assert later.links and later.documents
    for document in later.documents:
        document.submission_id = None
    later.retention_hold = True
    db.commit()
    headers = sign_in("dexter")
    before = _count(db, ActivityEvent)
    assert _delete(client, headers, origin["id"]).status_code == 409
    assert _count(db, ActivityEvent) == before
    assert later.links and _stored(later.storage_key) and _count(db, Erasure) == 0
    later.retention_hold = False
    db.commit()
    assert _delete(client, headers, origin["id"]).status_code == 200
    db.refresh(later)
    assert not later.links and later.attention[0]["code"] == "submission_deleted"


def test_concurrent_hold_on_documentless_link_serializes_with_removal(
    upload: Upload,
    model: AnswerKeyModel,
    inbox: Inbox,
    db: Session,
) -> None:
    from app.enums import EmailLinkRole, EmailSource
    from app.intake import deletion
    from app.models import EmailSubmission, User
    from sqlalchemy import delete, update

    first = upload(inbox.late_pair[0], who="dexter")
    origin = db.get_one(InboundEmail, uuid.UUID(first["id"]))
    user = db.get_one(User, origin.uploaded_by_user_id)
    org = origin.organisation_id
    identifier = uuid.uuid4()
    engine = db.connection().engine
    with Session(engine) as setup:
        setup.add(
            InboundEmail(
                id=identifier,
                organisation_id=org,
                source=EmailSource.MAILBOX,
                sender="nobody@broker.example",
                subject="Reply",
                body="Pending",
                received_at=origin.received_at,
                storage_key=str(identifier),
                size_bytes=7,
                sha256=identifier.hex * 2,
            )
        )
        setup.commit()
    save = db.begin_nested()
    try:
        db.add(
            EmailSubmission(
                organisation_id=org,
                inbound_email_id=identifier,
                submission_id=origin.links[0].submission_id,
                role=EmailLinkRole.FOLLOW_UP,
            )
        )
        db.flush()
        with engine.begin() as concurrent:
            concurrent.execute(
                update(InboundEmail)
                .where(InboundEmail.id == identifier)
                .values(retention_hold=True)
            )
            with pytest.raises(DBAPIError, match="lock timeout"), db.begin_nested():
                db.execute(text("SET LOCAL lock_timeout = '100ms'"))
                deletion.delete_email(db, origin, user, "Synthetic")
        with pytest.raises(deletion.Protected):
            deletion.delete_email(db, origin, user, "Synthetic")
    finally:
        save.rollback()
        with engine.begin() as cleanup:
            cleanup.execute(delete(InboundEmail).where(InboundEmail.id == identifier))
