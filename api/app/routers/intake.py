"""Intake: upload broker emails, and the queue of those that need a person."""

from __future__ import annotations

import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app import llm, storage, workflow
from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.config import get_settings
from app.enums import EmailKind, EmailSource, EmailStatus, ExtractionSlot
from app.extraction import registry
from app.intake import deletion, pipeline
from app.intake.emails import NotAnEmail
from app.intake.jobs import IntakeScheduler
from app.models import (
    Broker,
    EmailSubmission,
    InboundEmail,
    MailboxStatus,
    Submission,
    User,
)
from app.routers.documents import document_out
from app.schemas import (
    DeleteEmailRequest,
    EmailDeleted,
    EmailDeletion,
    EmailDetail,
    EmailListItem,
    EmailPage,
    EmailSubmissionOut,
    FindingOut,
    IntakeConfig,
    MailboxOut,
    ResolveEmailRequest,
    SlotConfig,
    SubmissionRef,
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


def _list_item(email: InboundEmail) -> EmailListItem:
    return EmailListItem(
        id=email.id,
        source=email.source,
        sender=email.sender,
        sender_name=email.sender_name,
        forwarded_by=email.forwarded_by,
        subject=email.subject,
        received_at=email.received_at,
        status=email.status,
        kind=email.kind,
        attention=[FindingOut(**note) for note in email.attention],
        attachment_count=len(email.documents),
        submissions=[
            EmailSubmissionOut(
                id=link.submission.id,
                reference=link.submission.reference,
                insured_name=link.submission.insured.legal_name,
                role=link.role,
                stage=link.submission.stage,
                stage_label=workflow.STAGE_LABELS[link.submission.stage],
            )
            for link in email.links
        ],
    )


def _deletion(db: Session, user: User, email: InboundEmail) -> EmailDeletion:
    removal = deletion.plan(db, email)

    def refs(submissions: list[Submission]) -> list[SubmissionRef]:
        return [
            SubmissionRef(id=s.id, reference=s.reference, insured_name=s.insured.legal_name)
            for s in submissions
        ]

    reason = deletion.refusal(user, email)
    return EmailDeletion(
        allowed=reason is None,
        reason=reason,
        submissions_deleted=refs(removal.opened),
        submissions_changed=refs(removal.followed_up),
        documents=len(removal.documents) + len(removal.other_documents),
        other_emails=len(removal.other_email_ids),
    )


def _detail(db: Session, user: User, email: InboundEmail, duplicate: bool = False) -> EmailDetail:
    return EmailDetail(
        **_list_item(email).model_dump(),
        body=email.body,
        reading=email.reading,
        uploaded_by=email.uploaded_by.name if email.uploaded_by else None,
        documents=[document_out(d) for d in email.documents],
        deletion=_deletion(db, user, email),
        duplicate=duplicate,
    )


def _mailbox(db: Session, user: User) -> MailboxOut | None:
    configured = get_settings().intake_mailbox
    query = select(MailboxStatus).where(MailboxStatus.organisation_id == user.organisation_id)
    if configured:
        query = query.where(MailboxStatus.address == configured)
    status = db.scalars(query.order_by(MailboxStatus.checked_at.desc())).first()
    if status is None:
        if not configured:
            return None
        return MailboxOut(
            address=configured, checked_at=None, taken=0, last_taken_at=None, error=None
        )
    return MailboxOut(
        address=status.address,
        checked_at=status.checked_at,
        taken=status.taken,
        last_taken_at=status.last_taken_at,
        error=status.error,
    )


@router.get("/config")
def intake_config(db: DbSession, user: Reader) -> IntakeConfig:
    """Which provider fills each extraction slot, whether a model is configured, and the
    mailbox intake watches."""
    return IntakeConfig(
        mailbox=_mailbox(db, user),
        slots=[
            SlotConfig(
                slot=slot,
                provider=registry.configured_name(slot),
                available=sorted(registry.PROVIDERS[slot]),
            )
            for slot in ExtractionSlot
        ],
        model=llm.status(),
        model_name=get_settings().model_name,
    )


@router.post("/emails", status_code=status.HTTP_201_CREATED)
async def upload_email(
    db: DbSession, user: Manager, schedule: IntakeScheduler, file: UploadFile
) -> EmailDetail:
    """Upload a broker's email as an .eml file. The email and its attachments are stored
    unchanged; reading, classifying and extracting carry on after this answers."""
    raw = await file.read(MAX_EMAIL_BYTES + 1)
    if len(raw) > MAX_EMAIL_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "The email is larger than 40 MB")
    try:
        email, created = pipeline.receive_email(
            db, user.organisation_id, raw, EmailSource.UPLOAD, user
        )
    except NotAnEmail as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    if created:
        db.commit()
        schedule.email(email.id)
    return _detail(db, user, email, duplicate=not created)


@router.get("/emails")
def list_emails(
    db: DbSession,
    user: Reader,
    status_filter: Annotated[list[EmailStatus] | None, Query(alias="status")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> EmailPage:
    """Emails received, newest first. Filter by status for the intake queue."""
    conditions = [InboundEmail.organisation_id == user.organisation_id]
    if status_filter:
        conditions.append(InboundEmail.status.in_(status_filter))
    total = db.scalar(select(func.count()).select_from(InboundEmail).where(*conditions)) or 0
    needs_review = (
        db.scalar(
            select(func.count())
            .select_from(InboundEmail)
            .where(
                InboundEmail.organisation_id == user.organisation_id,
                InboundEmail.status.in_([EmailStatus.NEEDS_REVIEW, EmailStatus.FAILED]),
            )
        )
        or 0
    )
    emails = db.scalars(
        select(InboundEmail)
        .where(*conditions)
        .options(
            selectinload(InboundEmail.documents),
            selectinload(InboundEmail.links).selectinload(EmailSubmission.submission),
        )
        .order_by(InboundEmail.received_at.desc(), InboundEmail.id)
        .limit(page_size)
        .offset((page - 1) * page_size)
    ).all()
    return EmailPage(
        items=[_list_item(e) for e in emails],
        total=total,
        page=page,
        page_size=page_size,
        needs_review=needs_review,
    )


@router.get("/emails/{email_id}")
def get_email(db: DbSession, user: Reader, email_id: uuid.UUID) -> EmailDetail:
    return _detail(db, user, _get_email(db, user, email_id))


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
    return _detail(db, user, email)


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
    return _detail(db, user, email)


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
    removal = deletion.plan(db, email)
    result = EmailDeleted(
        submissions_deleted=[s.reference for s in removal.opened],
        submissions_changed=[s.reference for s in removal.followed_up],
        documents_deleted=len(removal.documents) + len(removal.other_documents),
    )
    keys = deletion.delete_email(db, email, user, body.reason.strip())
    db.commit()
    # Files go once the records are gone; one that fails to go is reported, not retried.
    store = storage.get_store()
    for key in keys:
        try:
            store.delete(key)
        except Exception:
            log.exception("could not delete stored file %s", key)
    return result
