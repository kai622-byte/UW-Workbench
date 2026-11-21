"""Whose submission it is (depth contract section 11): who may assign it to themselves,
and who may decide on it."""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from app.enums import EmailLinkRole, EmailSource, Stage
from app.models import EmailSubmission, InboundEmail, Submission, User
from app.workflow import ownership
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

SignIn = Callable[[str], dict[str, str]]


def _user(db: Session, first_name: str) -> User:
    found = db.scalar(select(User).where(User.email.startswith(f"{first_name}.")))
    assert found is not None
    return found


def email(db: Session, first_name: str) -> str:
    return _user(db, first_name).email


def _submission(db: Session, stage: Stage) -> Submission:
    found = db.scalars(
        select(Submission).where(Submission.stage == stage).order_by(Submission.reference)
    ).first()
    assert found is not None, f"no seeded submission at {stage}"
    return found


def _email_on(
    db: Session, submission: Submission, role: EmailLinkRole = EmailLinkRole.ORIGIN, **fields: Any
) -> InboundEmail:
    """An email linked to the submission, as intake would have linked it."""
    digest = hashlib.sha256(uuid.uuid4().bytes).hexdigest()
    message = InboundEmail(
        organisation_id=submission.organisation_id,
        source=fields.pop("source", EmailSource.MAILBOX),
        sender="broker@harbour-brokers.example",
        subject="New submission",
        body="Please quote.",
        received_at=datetime.now(UTC),
        storage_key=f"test/{digest}.eml",
        size_bytes=1,
        sha256=digest,
        **fields,
    )
    db.add(message)
    db.flush()
    db.add(
        EmailSubmission(
            organisation_id=submission.organisation_id,
            inbound_email_id=message.id,
            submission_id=submission.id,
            role=role,
        )
    )
    db.flush()
    return message


def _action(client: TestClient, headers: dict[str, str], sid: uuid.UUID, name: str) -> dict:  # type: ignore[type-arg]
    body = client.get(f"/api/submissions/{sid}", headers=headers).json()
    return next(a for a in body["allowed_actions"] if a["name"] == name)


# -- Assign to me (W1) -------------------------------------------------------------------


def test_no_one_claims_a_submission_no_email_started(
    db: Session, client: TestClient, sign_in: SignIn
) -> None:
    submission = _submission(db, Stage.EXTRACTED)
    submission.assigned_underwriter_id = None
    db.flush()
    headers = sign_in("priya")
    claim = _action(client, headers, submission.id, "claim")
    assert claim["allowed"] is False
    assert claim["role_allows"] is True
    assert claim["reason"] == ownership.NO_ORIGIN
    response = client.post(f"/api/submissions/{submission.id}/claim", headers=headers)
    assert response.status_code == 409
    assert response.json()["detail"] == ownership.NO_ORIGIN


def test_the_forwarder_claims_and_another_underwriter_may_not(
    db: Session, client: TestClient, sign_in: SignIn
) -> None:
    submission = _submission(db, Stage.EXTRACTED)
    submission.assigned_underwriter_id = None
    _email_on(
        db,
        submission,
        forwarded_by=email(db, "priya").upper(),  # addresses compare without case
        recipient="submissions@quillfeather.example",
    )
    other = sign_in("tobias")
    assert _action(client, other, submission.id, "claim")["reason"] == ownership.NOT_BROUGHT_IN
    assert client.post(f"/api/submissions/{submission.id}/claim", headers=other).status_code == 409

    mine = sign_in("priya")
    response = client.post(f"/api/submissions/{submission.id}/claim", headers=mine)
    assert response.status_code == 200, response.text
    assert response.json()["assigned_underwriter"]["name"] == "Priya Venkataraman"
    assert _action(client, mine, submission.id, "claim")["reason"] == ownership.ALREADY_YOURS


def test_the_person_the_broker_wrote_to_claims(
    db: Session, client: TestClient, sign_in: SignIn
) -> None:
    submission = _submission(db, Stage.EXTRACTED)
    submission.assigned_underwriter_id = None
    _email_on(db, submission, source=EmailSource.UPLOAD, recipient=email(db, "tobias"))
    assert _action(client, sign_in("tobias"), submission.id, "claim")["allowed"] is True
    assert _action(client, sign_in("priya"), submission.id, "claim")["allowed"] is False


def test_the_uploader_claims(db: Session, client: TestClient, sign_in: SignIn) -> None:
    submission = _submission(db, Stage.EXTRACTED)
    submission.assigned_underwriter_id = None
    _email_on(
        db,
        submission,
        source=EmailSource.UPLOAD,
        recipient="someone.else@harbour-brokers.example",
        uploaded_by_user_id=_user(db, "priya").id,
    )
    assert _action(client, sign_in("priya"), submission.id, "claim")["allowed"] is True


def test_a_later_email_does_not_count(db: Session, client: TestClient, sign_in: SignIn) -> None:
    submission = _submission(db, Stage.EXTRACTED)
    submission.assigned_underwriter_id = None
    _email_on(db, submission, recipient="submissions@quillfeather.example")
    _email_on(db, submission, role=EmailLinkRole.FOLLOW_UP, forwarded_by=email(db, "priya"))
    claim = _action(client, sign_in("priya"), submission.id, "claim")
    assert claim["reason"] == ownership.NOT_BROUGHT_IN


# -- Deciding (W2) -----------------------------------------------------------------------


def test_only_the_assignee_or_an_assigner_decides(
    db: Session, client: TestClient, sign_in: SignIn
) -> None:
    submission = _submission(db, Stage.TRIAGED)
    submission.assigned_underwriter_id = _user(db, "tobias").id
    db.flush()
    sid = submission.id

    other = sign_in("priya")
    decline = _action(client, other, sid, "decline")
    assert (decline["allowed"], decline["role_allows"]) == (False, True)
    assert decline["reason"] == ownership.NOT_ASSIGNED
    refused = client.post(
        f"/api/submissions/{sid}/triage/decline", headers=other, json={"reason": "Not for us"}
    )
    assert refused.status_code == 409
    assert refused.json()["detail"] == ownership.NOT_ASSIGNED

    assert _action(client, sign_in("tobias"), sid, "decline")["allowed"] is True
    assert _action(client, sign_in("constance"), sid, "decline")["allowed"] is True


def test_an_unassigned_submission_is_assigned_before_anyone_decides(
    db: Session, client: TestClient, sign_in: SignIn
) -> None:
    submission = _submission(db, Stage.TRIAGED)
    submission.assigned_underwriter_id = None
    db.flush()
    headers = sign_in("priya")
    for name in ("decline", "withdraw"):
        assert _action(client, headers, submission.id, name)["reason"] == ownership.UNASSIGNED


def test_the_hand_off_is_the_assignees(db: Session, client: TestClient, sign_in: SignIn) -> None:
    submission = _submission(db, Stage.IN_REVIEW)
    submission.assigned_underwriter_id = _user(db, "tobias").id
    db.flush()
    for name in ("hand_off", "adjust_endorsements"):
        assert _action(client, sign_in("priya"), submission.id, name)["reason"] == (
            ownership.NOT_ASSIGNED
        )
        assert _action(client, sign_in("tobias"), submission.id, name)["allowed"] is True
