"""Documents: the stored files, their type, and the extraction runs on them."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import storage
from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.extraction import sheets
from app.intake import pipeline, text
from app.intake.extraction_runs import is_extractable, latest_run
from app.intake.jobs import IntakeScheduler
from app.models import Document, Submission, User
from app.routers.common import check_allowed, get_submission_or_404
from app.schemas import DocumentOut, RunOut, SetDocumentTypeRequest, SheetOut
from app.workflow import intake as intake_actions

router = APIRouter(tags=["documents"])

Reader = Annotated[User, Depends(require(Permission.SUBMISSION_READ))]
Manager = Annotated[User, Depends(require(Permission.INTAKE_MANAGE))]


def document_out(document: Document) -> DocumentOut:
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
        latest_run=RunOut.model_validate(run) if run else None,
    )


def _get_document(db: Session, user: User, document_id: uuid.UUID) -> Document:
    document = db.scalar(
        select(Document).where(
            Document.id == document_id, Document.organisation_id == user.organisation_id
        )
    )
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    return document


def _check_manage(db: Session, user: User, document: Document) -> None:
    """A document on a submission follows that submission's allowed actions."""
    if document.submission_id is None:
        return
    submission = db.get_one(Submission, document.submission_id)
    check_allowed(submission, user, intake_actions.MANAGE_DOCUMENTS)


@router.get("/submissions/{submission_id}/documents")
def list_documents(db: DbSession, user: Reader, submission_id: uuid.UUID) -> list[DocumentOut]:
    """The submission's documents, each with its latest extraction run and what the
    checks found."""
    submission = get_submission_or_404(db, user, submission_id)
    return [document_out(d) for d in submission.documents]


@router.get("/documents/{document_id}")
def get_document(db: DbSession, user: Reader, document_id: uuid.UUID) -> DocumentOut:
    return document_out(_get_document(db, user, document_id))


@router.get("/documents/{document_id}/content")
def document_content(db: DbSession, user: Reader, document_id: uuid.UUID) -> Response:
    """The original file, byte for byte as it was received."""
    document = _get_document(db, user, document_id)
    try:
        data = storage.get_store().get(document.storage_key)
    except Exception as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "The stored file could not be read"
        ) from exc
    name = storage.safe_name(document.filename)
    return Response(
        content=data,
        media_type=document.content_type or "application/octet-stream",
        headers={
            "Content-Disposition": f'inline; filename="{name}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, max-age=3600",
        },
    )


@router.get("/documents/{document_id}/sheets")
def document_sheets(db: DbSession, user: Reader, document_id: uuid.UUID) -> list[SheetOut]:
    """A workbook's sheets as rows of text, for showing a cell beside its extracted value."""
    document = _get_document(db, user, document_id)
    if not text.is_spreadsheet(document.filename):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Not a spreadsheet")
    workbook = sheets.open_workbook(storage.get_store().get(document.storage_key))
    return [SheetOut(name=s.title, rows=sheets.grid(s)) for s in workbook.worksheets]


@router.post("/documents/{document_id}/type")
def set_document_type(
    db: DbSession,
    user: Manager,
    schedule: IntakeScheduler,
    document_id: uuid.UUID,
    body: SetDocumentTypeRequest,
) -> DocumentOut:
    """A person says what a document is. One not read yet is then read by the provider for
    that type; one already read is not read again (409), so no model call is spent twice."""
    document = _get_document(db, user, document_id)
    _check_manage(db, user, document)
    if body.type != document.type:
        try:
            pipeline.set_document_type(db, document, body.type, user)
        except pipeline.AlreadyRead as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
        db.flush()
        if document.submission_id is not None and is_extractable(document):
            db.commit()
            schedule.document(document.id)
        elif document.inbound_email_id is not None:
            db.commit()
            schedule.email(document.inbound_email_id)
    return document_out(document)


@router.post("/documents/{document_id}/extract", status_code=status.HTTP_202_ACCEPTED)
def reread_document(
    db: DbSession, user: Manager, schedule: IntakeScheduler, document_id: uuid.UUID
) -> DocumentOut:
    """Try reading the document again after a read that failed. One already read is not."""
    document = _get_document(db, user, document_id)
    _check_manage(db, user, document)
    if not is_extractable(document):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Documents of this type are not read for values"
        )
    if pipeline.has_been_read(document):
        # Read once already: no model call is spent on it twice (DP20 as the owner changed
        # it). A read that failed may be tried again.
        raise HTTPException(status.HTTP_409_CONFLICT, pipeline.ALREADY_READ_AGAIN_MESSAGE)
    db.commit()
    schedule.document(document.id)
    return document_out(document)
