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
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import activity
from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.enums import ConfigKind, Decision, PassageDisposition, RuleOrigin, VersionStatus
from app.guide import changes, chat, upload, walkthrough
from app.guide.passages import Unreadable
from app.models import ConfigVersion, CustomField, GuideDocument, GuidePassage, Rule, User
from app.rules import versions
from app.rules.vocabulary import vocabulary
from app.rules.wording import word_rule
from app.schemas import CustomFieldOut, MessageIn, MessageOut, PassageOut, RuleOut, UserSummary
from app.storage import get_store, safe_name


def _not_cached(response: Response) -> None:
    """A draft changes under the same address while it is drafted and decided."""
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/guide", tags=["guide"], dependencies=[Depends(_not_cached)])

Reader = Annotated[User, Depends(require(Permission.CONFIG_READ))]
Editor = Annotated[User, Depends(require(Permission.CONFIG_EDIT))]

MAX_FILE_BYTES = 10 * 1024 * 1024


class GuideVersionOut(BaseModel):
    version_id: uuid.UUID
    number: int
    status: VersionStatus
    filename: str
    document_id: uuid.UUID
    uploaded_at: datetime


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
        ConfigVersion.kind == ConfigKind.APPETITE_RULES,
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


@router.get("")
def list_guides(db: DbSession, user: Reader) -> list[GuideVersionOut]:
    """The versions made from an uploaded guide, newest first."""
    rows = db.execute(
        select(ConfigVersion, GuideDocument)
        .join(GuideDocument, GuideDocument.version_id == ConfigVersion.id)
        .where(ConfigVersion.organisation_id == user.organisation_id)
        .order_by(ConfigVersion.number.desc())
    ).all()
    return [
        GuideVersionOut(
            version_id=v.id,
            number=v.number,
            status=v.status,
            filename=d.filename,
            document_id=d.id,
            uploaded_at=d.created_at,
        )
        for v, d in rows
    ]


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_guide(
    db: DbSession,
    user: Editor,
    scheduler: upload.GuideScheduler,
    file: Annotated[UploadFile, File()],
) -> GuideVersionOut:
    """A new draft of the appetite rules from the guide as a PDF or an Excel workbook.
    The model drafts its rules after this answers."""
    data = await file.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "The file is larger than 10 MB")
    filename = file.filename or "appetite-guide"
    try:
        version = upload.upload(db, user, filename, file.content_type, data)
    except Unreadable as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    upload.mark_started(db, version, user)
    document = db.scalar(select(GuideDocument).where(GuideDocument.version_id == version.id))
    assert document is not None
    out = GuideVersionOut(
        version_id=version.id,
        number=version.number,
        status=version.status,
        filename=document.filename,
        document_id=document.id,
        uploaded_at=document.created_at,
    )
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
    passage_id = None
    if old.passage_id:
        before = db.get(GuidePassage, old.passage_id)
        if before is not None and before.locator:
            passage_id = db.scalar(
                select(GuidePassage.id)
                .where(
                    GuidePassage.version_id == version.id, GuidePassage.locator == before.locator
                )
                .limit(1)
            )
    ordinal = (
        db.scalar(select(func.max(Rule.ordinal)).where(Rule.version_id == version.id)) or 0
    ) + 1
    rule = Rule(
        id=uuid.uuid4(),
        organisation_id=version.organisation_id,
        version_id=version.id,
        passage_id=passage_id,
        ordinal=ordinal,
        name=old.name,
        rule_set=old.rule_set,
        applies_to=old.applies_to,
        line=old.line,
        conditions=old.conditions,
        outcome=old.outcome,
        message=old.message,
        points=old.points,
        endorsement_id=old.endorsement_id,
        origin=RuleOrigin.CARRIED,
        carried_from_rule_id=old.id,
        drafting={"change": "kept"},
        decision=Decision.CONFIRMED,
        decided_by_user_id=user.id,
        decided_at=datetime.now(UTC),
    )
    db.add(rule)
    db.flush()
    activity.record(
        db,
        organisation_id=user.organisation_id,
        action="rule.kept",
        subject_type="rule",
        subject_id=rule.id,
        summary=f"Kept the rule {rule.name!r}, which the new guide no longer has",
        user=user,
        details={"version_id": str(version.id), "carried_from_rule_id": str(old.id)},
    )
    vocab = vocabulary(db, version.organisation_id, version)
    out = RuleOut.model_validate(rule)
    out.wording = word_rule(vocab, rule)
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


def _chat_out(db: Session, version: ConfigVersion) -> walkthrough.ChatOut:
    now = chat.state(db, version, drafted=upload.state(db, version).state == "drafted")
    said = chat.messages(db, version)
    people = {
        u.id: UserSummary.model_validate(u)
        for u in db.scalars(
            select(User).where(
                User.organisation_id == version.organisation_id,
                User.id.in_({m.user_id for m in said if m.user_id}),
            )
        )
    }
    return walkthrough.ChatOut(
        state=now.state,
        failure=now.failure,
        failed=now.failed,
        messages=[
            MessageOut(
                id=m.id,
                ordinal=m.ordinal,
                author=m.author,
                user=people.get(m.user_id) if m.user_id else None,
                body=m.body,
                passage_ids=m.passage_ids,
                proposed=m.proposed or {},
                model=m.model,
                created_at=m.created_at,
            )
            for m in said
        ],
    )


@router.get("/versions/{version_id}/thread")
def get_thread(db: DbSession, user: Reader, version_id: uuid.UUID) -> walkthrough.ChatOut:
    """The conversation on a draft, and whether the assistant is asking or replying."""
    return _chat_out(db, _version(db, user, version_id))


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
    out = _chat_out(db, version)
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
        action="guide.ask_again",
        subject_type="config_version",
        subject_id=version.id,
        summary="Asked the assistant for its questions again",
        user=user,
    )
    db.commit()
    scheduler.ask(version.id)
    return _chat_out(db, version)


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
    out = RuleOut.model_validate(rule)
    out.wording = word_rule(vocabulary(db, version.organisation_id, version), rule)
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
