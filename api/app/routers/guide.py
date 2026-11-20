"""The appetite guide's routes (`m2h-appetite-upload`): upload a guide as a new draft,
read its walk-through, mark a passage as needing no rule, keep a rule the new guide
dropped, draft again after a failure, and fetch the file as uploaded.

Reading needs `config:read`; everything that changes a draft needs `config:edit`. The
rules themselves are decided, edited and submitted through the CUO view's routes
(`app.routers.config`), which own them.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import activity
from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.enums import ConfigKind, PassageDisposition
from app.guide import changes, chat, shapes, upload, walkthrough
from app.guide.passages import Unreadable
from app.models import ConfigVersion, CustomField, GuideDocument, GuidePassage, Rule, User
from app.routers.common import no_store
from app.rules import versions
from app.schemas import CustomFieldOut, MessageIn, PassageOut, RuleOut
from app.storage import get_store, safe_name

router = APIRouter(prefix="/guide", tags=["guide"], dependencies=[Depends(no_store)])

Reader = Annotated[User, Depends(require(Permission.CONFIG_READ))]
Editor = Annotated[User, Depends(require(Permission.CONFIG_EDIT))]

MAX_FILE_BYTES = 10 * 1024 * 1024


class DispositionIn(BaseModel):
    disposition: Literal["no_rule_needed", "undecided"]


class KeepIn(BaseModel):
    rule_id: uuid.UUID


def _version(db: Session, user: User, version_id: uuid.UUID, lock: bool = False) -> ConfigVersion:
    """The version, or 404. With `lock`, held until the request commits, so it cannot be
    submitted or discarded between the checks and the change."""
    query = select(ConfigVersion).where(
        ConfigVersion.id == version_id,
        ConfigVersion.organisation_id == user.organisation_id,
        ConfigVersion.kind.in_(upload.UPLOADED_KINDS),
    )
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    found = db.scalar(query)
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such version")
    return found


def _draft(version: ConfigVersion) -> None:
    try:
        versions.ensure_draft(version)
    except versions.NotADraft as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc


Uploaded = Literal["appetite_rules", "playbook"]


@router.get("")
def list_guides(
    db: DbSession, user: Reader, kind: Uploaded = "appetite_rules"
) -> list[shapes.GuideVersionOut]:
    """The versions made from an uploaded appetite guide, or playbook, newest first."""
    return shapes.guide_versions(db, user, ConfigKind(kind))


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_guide(
    db: DbSession,
    user: Editor,
    scheduler: upload.GuideScheduler,
    file: Annotated[UploadFile, File()],
    kind: Uploaded = "appetite_rules",
) -> shapes.GuideVersionOut:
    """A new draft of the appetite rules from the guide, or of the playbook from the
    playbook, as a PDF or an Excel workbook. The model drafts after this answers."""
    data = await file.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "The file is larger than 10 MB")
    filename = file.filename or kind.replace("_", "-")
    try:
        version = upload.upload(db, user, filename, file.content_type, data, ConfigKind(kind))
    except Unreadable as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    upload.mark_started(db, version, user)
    out = shapes.uploaded(db, version)
    # Drafting runs in its own session, so what it reads is committed first.
    db.commit()
    scheduler.draft(version.id)
    return out


@router.get("/versions/{version_id}")
def get_guide(db: DbSession, user: Reader, version_id: uuid.UUID) -> walkthrough.GuideOut:
    return walkthrough.build(db, _version(db, user, version_id))


@router.post("/versions/{version_id}/draft")
def draft_again(
    db: DbSession, user: Editor, scheduler: upload.GuideScheduler, version_id: uuid.UUID
) -> walkthrough.GuideOut:
    """Draft the rules again, after drafting failed or stopped."""
    version = _version(db, user, version_id)
    try:
        upload.ensure_redraftable(db, version)
    except upload.NotRedraftable as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    upload.mark_started(db, version, user)
    out = walkthrough.build(db, version)
    db.commit()
    scheduler.draft(version.id)
    return out


@router.post("/passages/{passage_id}/disposition")
def set_disposition(
    db: DbSession, user: Editor, passage_id: uuid.UUID, body: DispositionIn
) -> PassageOut:
    """Mark a passage as needing no rule, or take that back."""
    passage = db.scalar(
        select(GuidePassage).where(
            GuidePassage.id == passage_id, GuidePassage.organisation_id == user.organisation_id
        )
    )
    if passage is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such passage")
    _draft(_version(db, user, passage.version_id, lock=True))
    passage.disposition = PassageDisposition(body.disposition)
    no_rule = passage.disposition == PassageDisposition.NO_RULE_NEEDED
    passage.disposition_by_user_id = user.id if no_rule else None
    passage.disposition_at = datetime.now(UTC) if no_rule else None
    db.flush()
    activity.record(
        db,
        organisation_id=user.organisation_id,
        action="passage.decided",
        subject_type="guide_passage",
        subject_id=passage.id,
        summary=(
            f"Marked a passage as needing no rule: “{passage.text[:120]}”"
            if no_rule
            else f"Took back “no rule needed” on a passage: “{passage.text[:120]}”"
        ),
        user=user,
        details={"version_id": str(passage.version_id), "disposition": body.disposition},
    )
    db.commit()
    return PassageOut.model_validate(passage)


@router.post("/versions/{version_id}/keep", status_code=status.HTTP_201_CREATED)
def keep_rule(db: DbSession, user: Editor, version_id: uuid.UUID, body: KeepIn) -> RuleOut:
    """Keep a rule of the base version that the new guide no longer has, unchanged."""
    version = _version(db, user, version_id, lock=True)
    _draft(version)
    if upload.state(db, version).state != "drafted":
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Not until the rules are drafted: nothing is dropped yet"
        )
    gone = {r.id: r for r in changes.removed(db, version)}
    old = gone.get(body.rule_id)
    if old is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "That rule is not one the new guide dropped")
    rule = changes.keep(db, user, version, old)
    out = shapes.rule_out(db, version, rule)
    db.commit()
    return out


@router.get("/documents/{document_id}/file")
def get_file(db: DbSession, user: Reader, document_id: uuid.UUID) -> Response:
    """The guide exactly as it was uploaded."""
    document = db.scalar(
        select(GuideDocument).where(
            GuideDocument.id == document_id, GuideDocument.organisation_id == user.organisation_id
        )
    )
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such file")
    data = get_store().get(document.storage_key)
    return Response(
        content=data,
        media_type=document.content_type,
        headers={"Content-Disposition": f'attachment; filename="{safe_name(document.filename)}"'},
    )


# -- the clarification chat (second half) ---------------------------------------------------


@router.get("/versions/{version_id}/thread")
def get_thread(db: DbSession, user: Reader, version_id: uuid.UUID) -> walkthrough.ChatOut:
    """The conversation on a draft, and whether the assistant is asking or replying."""
    return shapes.chat_out(db, _version(db, user, version_id))


@router.post("/versions/{version_id}/messages", status_code=status.HTTP_202_ACCEPTED)
def post_message(
    db: DbSession,
    user: Editor,
    scheduler: upload.GuideScheduler,
    version_id: uuid.UUID,
    body: MessageIn,
) -> walkthrough.ChatOut:
    """Answer the assistant, ask it back, or ask for a rule in your own words. It replies
    after this answers; what it proposes arrives undecided."""
    version = _version(db, user, version_id, lock=True)
    try:
        message = chat.post(db, user, version, body.body, list(body.passage_ids))
    except versions.NotADraft as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except chat.ChatRefused as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    out = shapes.chat_out(db, version)
    db.commit()
    scheduler.reply(version.id, message.id)
    return out


@router.post("/versions/{version_id}/ask")
def ask_again(
    db: DbSession, user: Editor, scheduler: upload.GuideScheduler, version_id: uuid.UUID
) -> walkthrough.ChatOut:
    """Ask the assistant for its questions again, after asking failed."""
    version = _version(db, user, version_id, lock=True)
    _draft(version)
    now = chat.state(db, version, drafted=upload.state(db, version).state == "drafted")
    if not (now.state == "failed" and now.failed == "ask"):
        raise HTTPException(status.HTTP_409_CONFLICT, "The assistant has not failed to ask")
    activity.record(
        db,
        organisation_id=user.organisation_id,
        action=chat.ASK_AGAIN,
        subject_type="config_version",
        subject_id=version.id,
        summary="Asked the assistant for its questions again",
        user=user,
    )
    db.commit()
    scheduler.ask(version.id)
    return shapes.chat_out(db, version)


def _draft_rule(db: Session, user: User, rule_id: uuid.UUID) -> Rule:
    rule = db.scalar(
        select(Rule).where(Rule.id == rule_id, Rule.organisation_id == user.organisation_id)
    )
    if rule is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such rule")
    _draft(_version(db, user, rule.version_id, lock=True))
    return rule


@router.post("/rules/{rule_id}/confirm")
def confirm_rule(db: DbSession, user: Editor, rule_id: uuid.UUID) -> RuleOut:
    """Confirm a rule, and with it any field proposed in this draft that it tests."""
    rule = _draft_rule(db, user, rule_id)
    chat.confirm_with_fields(db, user, rule)
    version = db.get_one(ConfigVersion, rule.version_id)
    out = shapes.rule_out(db, version, rule)
    db.commit()
    return out


@router.post("/fields/{field_id}/reject")
def reject_field(db: DbSession, user: Editor, field_id: uuid.UUID) -> CustomFieldOut:
    """Reject a field the assistant proposed, and the rules of the draft that test it."""
    field = db.scalar(
        select(CustomField).where(
            CustomField.id == field_id, CustomField.organisation_id == user.organisation_id
        )
    )
    if field is None or field.proposed_in_version_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such proposed field")
    _draft(_version(db, user, field.proposed_in_version_id, lock=True))
    try:
        chat.reject_field(db, user, field)
    except chat.ChatRefused as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    out = CustomFieldOut.model_validate(field)
    db.commit()
    return out
