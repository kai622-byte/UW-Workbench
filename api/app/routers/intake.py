"""Intake: upload broker emails, and the queue of those that need a person."""

from __future__ import annotations

import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.config import get_settings
from app.enums import EmailKind, EmailSource, EmailStatus
from app.intake import brokers, deletion, erasure, isolation, pipeline, shapes
from app.intake.emails import NotAnEmail
from app.intake.jobs import IntakeScheduler
from app.models import Broker, InboundEmail, Submission, User
from app.schemas import (
    AddBrokerRequest,
    DeleteEmailRequest,
    EmailDeleted,
    EmailDetail,
    EmailPage,
    IntakeBroker,
    IntakeConfig,
    ResolveEmailRequest,
)

log = logging.getLogger(__name__)

router = APIRouter(prefix="/intake", tags=["intake"])

Reader = Annotated[User, Depends(require(Permission.SUBMISSION_READ))]
Manager = Annotated[User, Depends(require(Permission.INTAKE_MANAGE))]

MAX_EMAIL_BYTES = 40 * 1024 * 1024


def _get_email(db: Session, user: User, email_id: uuid.UUID) -> InboundEmail:
    email = db.scalar(
        select(InboundEmail).where(
            InboundEmail.id == email_id, InboundEmail.organisation_id == user.organisation_id
        )
    )
    if email is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Email not found")
    return email


@router.get("/config")
def intake_config(db: DbSession, user: Reader) -> IntakeConfig:
    """Which provider fills each extraction slot, whether a model is configured, and the
    mailbox intake watches."""
    return shapes.intake_config(db, user)


@router.post("/emails", status_code=status.HTTP_201_CREATED)
async def upload_email(
    db: DbSession, user: Manager, schedule: IntakeScheduler, file: UploadFile, request: Request
) -> EmailDetail:
    """Upload a broker's email as an .eml file. The email and its attachments are stored
    unchanged; reading, classifying and extracting carry on after this answers."""
    raw = await file.read(MAX_EMAIL_BYTES + 1)
    if len(raw) > MAX_EMAIL_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "The email is larger than 40 MB")
    if get_settings().auth_mode in ("gateway", "databricks"):
        receipts = request.headers.getlist("x-workbench-clearance")
        if len(receipts) != 1 or not isolation.cleared(raw, str(user.organisation_id), receipts[0]):
            raise HTTPException(403, "The email needs clearance before upload")
    try:
        email, created = pipeline.receive_email(
            db, user.organisation_id, raw, EmailSource.UPLOAD, user
        )
    except NotAnEmail as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    if created:
        db.commit()
        schedule.email(email.id)
    return shapes.email_detail(db, user, email, duplicate=not created)


@router.get("/emails")
def list_emails(
    db: DbSession,
    user: Reader,
    status_filter: Annotated[list[EmailStatus] | None, Query(alias="status")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> EmailPage:
    """Emails received, newest first. Filter by status for the intake queue."""
    return shapes.email_page(db, user, status_filter, page, page_size)


@router.get("/emails/{email_id}")
def get_email(db: DbSession, user: Reader, email_id: uuid.UUID) -> EmailDetail:
    return shapes.email_detail(db, user, _get_email(db, user, email_id))


@router.post("/emails/{email_id}/retry")
def retry_email(
    db: DbSession, user: Manager, schedule: IntakeScheduler, email_id: uuid.UUID
) -> EmailDetail:
    """Work the email again from where it stopped, for example once a model is configured."""
    email = _get_email(db, user, email_id)
    email.status = EmailStatus.RECEIVED
    db.flush()
    db.commit()
    schedule.email(email.id)
    return shapes.email_detail(db, user, email)


@router.post("/emails/{email_id}/resolve")
def resolve_email(
    db: DbSession,
    user: Manager,
    schedule: IntakeScheduler,
    email_id: uuid.UUID,
    body: ResolveEmailRequest,
) -> EmailDetail:
    """A person decides what an email is when the pipeline could not."""
    email = _get_email(db, user, email_id)
    if email.links:
        raise HTTPException(status.HTTP_409_CONFLICT, "This email already belongs to a submission")
    if body.kind == EmailKind.UNKNOWN:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Choose what the email is")

    broker = None
    submission = None
    if body.kind == EmailKind.NEW_SUBMISSION:
        if body.broker_id is not None:
            broker = db.scalar(
                select(Broker).where(
                    Broker.id == body.broker_id, Broker.organisation_id == user.organisation_id
                )
            )
            if broker is None:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown broker")
        elif pipeline.match_sender(db, email)[0] is None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"Choose the broker: {email.sender} is not a known broker contact",
            )
        suggested = ((email.reading or {}).get("submissions") or [{}])[0]
        if not (body.insured_name or suggested.get("insured_name")):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Give the insured's name for the submission"
            )
    elif body.kind == EmailKind.FOLLOW_UP:
        submission = db.scalar(
            select(Submission).where(
                Submission.id == body.submission_id,
                Submission.organisation_id == user.organisation_id,
            )
        )
        if submission is None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Choose the submission this follows up"
            )

    pipeline.resolve_email(
        db,
        email,
        user,
        kind=body.kind,
        broker=broker,
        insured_name=body.insured_name,
        lines=body.lines,
        effective_date=body.effective_date,
        submission=submission,
    )
    email.status = EmailStatus.RECEIVED
    db.flush()
    db.commit()
    schedule.email(email.id)
    return shapes.email_detail(db, user, email)


@router.post("/emails/{email_id}/delete")
def delete_email(
    db: DbSession, user: Manager, email_id: uuid.UUID, body: DeleteEmailRequest
) -> EmailDeleted:
    """Delete an email and everything read from it, for example one that carried real
    data. Whoever uploaded it may, and a manager may delete any. What the activity log
    says about it is redacted; the deletion itself is logged with its reason."""
    email = _get_email(db, user, email_id)
    refused = deletion.refusal(user, email)
    if refused is not None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, refused)
    if not deletion.try_lock(db, user.organisation_id):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Intake is reading an email right now. Try again in a minute.",
        )
    from app.installation import recovery

    record_change = recovery.writer(db)
    removal = deletion.plan(db, email)
    change: dict[str, object] = {
        "kind": "remove",
        "uploader": str(email.uploaded_by_user_id) if email.uploaded_by_user_id else None,
        "target": str(email.id),
        "digest": email.sha256,
        "actor": str(user.id),
    }
    result = shapes.email_deleted(removal)
    org = user.organisation_id
    try:
        proof: dict[str, str | None] = {}
        deletion.delete_email(db, email, user, body.reason.strip(), proof=proof)
        change["objects"] = proof
    except deletion.Protected as exc:
        raise HTTPException(409, str(exc)) from exc
    record_change(change)
    db.commit()
    if erasure.drain(db, org, email_id):
        raise HTTPException(503, "Records removed. File cleanup is pending an operator retry.")
    return result


@router.get("/brokers")
def list_brokers(db: DbSession, user: Manager) -> list[IntakeBroker]:
    """Every broker of the organisation by name, to name who sent an email."""
    return [IntakeBroker.model_validate(b) for b in brokers.list_brokers(db, user.organisation_id)]


@router.post("/brokers", status_code=status.HTTP_201_CREATED)
def add_broker(db: DbSession, user: Manager, body: AddBrokerRequest) -> IntakeBroker:
    """Add a broker that is not in the list yet, with its office and, when given, the
    contact who writes from it, so an email from it can be placed."""
    try:
        broker = brokers.add_broker(db, user, body)
    except brokers.Refused as exc:
        raise HTTPException(exc.status_code, exc.message) from exc
    db.commit()
    return IntakeBroker.model_validate(broker)
