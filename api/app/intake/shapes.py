"""What the intake answers show: an email, the intake queue, a document, the mailbox and
which provider fills each extraction slot, built from the records."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app import llm, storage, workflow
from app.config import get_settings
from app.enums import EmailStatus, ExtractionSlot
from app.extraction import registry, sheets
from app.intake import brokers, deletion, pipeline, text
from app.intake.extraction_runs import latest_run
from app.models import (
    AgentFinding,
    AiCheck,
    Document,
    Draft,
    EmailSubmission,
    InboundEmail,
    MailboxStatus,
    Submission,
    SubmissionSummary,
    User,
)
from app.schemas import (
    AttachedEmailOut,
    BrokerSummary,
    ChangedSubmission,
    DocumentOut,
    EmailDeleted,
    EmailDeletion,
    EmailDetail,
    EmailListItem,
    EmailPage,
    EmailSubmissionOut,
    FindingOut,
    IntakeConfig,
    MailboxOut,
    RunOut,
    SheetOut,
    SlotConfig,
    SubmissionRef,
)


def document_out(document: Document, received: str | None = None) -> DocumentOut:
    """A stored document with its type, how it is shown and its latest extraction run."""
    run = latest_run(document)
    if document.content_type == "application/pdf" or document.filename.lower().endswith(".pdf"):
        shown = "pdf"
    elif text.is_spreadsheet(document.filename):
        shown = "spreadsheet"
    else:
        shown = "other"
    return DocumentOut(
        id=document.id,
        filename=document.filename,
        content_type=document.content_type,
        type=document.type,
        format=shown,
        size_bytes=document.size_bytes,
        page_count=document.page_count,
        classification=document.classification,
        classified_as=document.classified_as,
        type_set_by_user_id=document.type_set_by_user_id,
        already_read=pipeline.has_been_read(document),
        submission_id=document.submission_id,
        inbound_email_id=document.inbound_email_id,
        received=received,
        latest_run=RunOut.model_validate(run) if run else None,
    )


def document_sheets(document: Document) -> list[SheetOut]:
    """A stored workbook's sheets as rows of text."""
    workbook = sheets.open_workbook(
        storage.verified(storage.get_store(), document.storage_key, document.sha256)
    )
    return [SheetOut(name=s.title, rows=sheets.grid(s)) for s in workbook.worksheets]


def list_item(email: InboundEmail) -> EmailListItem:
    """An email as a row of the intake queue, with the submissions it belongs to."""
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
        can_retry=email.status in (EmailStatus.NEEDS_REVIEW, EmailStatus.FAILED)
        and (not email.links or len(pipeline.unseen_notes(email)) < len(email.attention)),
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


def email_deletion(db: Session, user: User, email: InboundEmail) -> EmailDeletion:
    """Whether the person may delete the email, and what deleting it would take with it."""
    removal = deletion.plan(db, email)

    def refs(submissions: list[Submission]) -> list[SubmissionRef]:
        return [
            SubmissionRef(id=s.id, reference=s.reference, insured_name=s.insured.legal_name)
            for s in submissions
        ]

    def changed(s: Submission) -> ChangedSubmission:
        effect = deletion.score_effect(s)

        def has(model: Any) -> bool:
            query = select(model.id).where(
                model.organisation_id == s.organisation_id, model.submission_id == s.id
            )
            if model is AiCheck and effect == "stays":
                query = query.where(AiCheck.finished_at.is_(None))
            return bool(db.scalar(select(query.exists())))

        written = [("summary", SubmissionSummary), ("all drafts", Draft)]
        written.append(("AI check", AiCheck))
        written.append(("agent findings", AgentFinding))
        documents = {d.id for d in removal.documents}
        gone, kept = deletion.affected_facts(db, s, documents)
        return ChangedSubmission(
            id=s.id,
            reference=s.reference,
            insured_name=s.insured.legal_name,
            name_after=deletion.name_after(db, s, gone, documents),
            reviewed=deletion.reviewed(s, gone, kept),
            written=[name for name, model in written if has(model)],
            score=effect,
        )

    reason = deletion.refusal(user, email)
    return EmailDeletion(
        allowed=reason is None,
        reason=reason,
        submissions_deleted=refs(removal.opened),
        submissions_changed=[changed(s) for s in removal.changed],
        documents=len(removal.documents) + len(removal.other_documents),
        other_emails=len(removal.other_email_ids),
    )


def email_deleted(removal: deletion.Plan) -> EmailDeleted:
    """What deleting an email took with it, from the plan made before deleting."""
    return EmailDeleted(
        submissions_deleted=[s.reference for s in removal.opened],
        submissions_changed=[s.reference for s in removal.changed],
        documents_deleted=len(removal.documents) + len(removal.other_documents),
    )


def email_detail(
    db: Session, user: User, email: InboundEmail, duplicate: bool = False
) -> EmailDetail:
    """An email in full: its body, reading, documents, who the sender is and what deleting
    it would take."""
    sender_broker, _ = pipeline.match_sender(db, email)
    attached = attached_emails(db, email)
    matched = {a.broker.id: a.broker for a in attached if a.broker is not None}
    suggested = (
        next(iter(matched.values())) if sender_broker is None and len(matched) == 1 else None
    )
    return EmailDetail(
        **list_item(email).model_dump(),
        body=email.body,
        reading=email.reading,
        uploaded_by=email.uploaded_by.name if email.uploaded_by else None,
        documents=[document_out(d) for d in email.documents],
        deletion=email_deletion(db, user, email),
        duplicate=duplicate,
        sender_broker=BrokerSummary.model_validate(sender_broker) if sender_broker else None,
        sender_internal=brokers.is_own_address(db, email.organisation_id, email.sender),
        attached_emails=attached,
        suggested_broker=suggested,
    )


def attached_emails(db: Session, email: InboundEmail) -> list[AttachedEmailOut]:
    """The attached emails intake opened and whose each is, from the records alone: the
    email's detail is asked for every few seconds while it is worked."""
    shown = []
    for document, written in pipeline.attached_senders(email):
        address: str = written.get("sender") or ""
        broker, _ = pipeline.match_address(db, email.organisation_id, address)
        shown.append(
            AttachedEmailOut(
                document_id=document.id,
                filename=document.filename,
                sender=address or None,
                sender_name=written.get("sender_name"),
                internal=bool(address)
                and brokers.is_own_address(db, email.organisation_id, address),
                broker=BrokerSummary.model_validate(broker) if broker else None,
            )
        )
    return shown


def email_page(
    db: Session,
    user: User,
    status_filter: list[EmailStatus] | None,
    page: int,
    page_size: int,
) -> EmailPage:
    """A page of the organisation's emails, newest first, with how many need a person."""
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
        items=[list_item(e) for e in emails],
        total=total,
        page=page,
        page_size=page_size,
        needs_review=needs_review,
    )


def mailbox_out(db: Session, user: User) -> MailboxOut | None:
    """The mailbox intake watches and when it was last checked; None when there is none."""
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


def intake_config(db: Session, user: User) -> IntakeConfig:
    """Which provider fills each extraction slot, whether a model is configured, and the
    mailbox intake watches."""
    return IntakeConfig(
        mailbox=mailbox_out(db, user),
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
        model_route=llm.route(),
    )
