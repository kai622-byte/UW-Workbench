"""The shapes the appetite guide's routes answer with (`app.routers.guide`), built from
the records: the versions made from an uploaded guide, the clarification chat, and a
rule worded by code."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import ConfigKind, VersionStatus
from app.guide import chat, upload, walkthrough
from app.models import ConfigVersion, GuideDocument, Rule, User
from app.rules.vocabulary import vocabulary
from app.rules.wording import word_rule
from app.schemas import MessageOut, RuleOut, UserSummary


class GuideVersionOut(BaseModel):
    version_id: uuid.UUID
    kind: ConfigKind = ConfigKind.APPETITE_RULES
    number: int
    status: VersionStatus
    filename: str
    document_id: uuid.UUID
    uploaded_at: datetime


def guide_version(version: ConfigVersion, document: GuideDocument) -> GuideVersionOut:
    """A version made from an uploaded guide, with the file it came from."""
    return GuideVersionOut(
        version_id=version.id,
        kind=ConfigKind(version.kind),
        number=version.number,
        status=version.status,
        filename=document.filename,
        document_id=document.id,
        uploaded_at=document.created_at,
    )


def guide_versions(
    db: Session, user: User, kind: ConfigKind = ConfigKind.APPETITE_RULES
) -> list[GuideVersionOut]:
    """The versions of `kind` made from an uploaded document, newest first."""
    rows = db.execute(
        select(ConfigVersion, GuideDocument)
        .join(GuideDocument, GuideDocument.version_id == ConfigVersion.id)
        .where(ConfigVersion.organisation_id == user.organisation_id, ConfigVersion.kind == kind)
        .order_by(ConfigVersion.number.desc())
    ).all()
    return [guide_version(v, d) for v, d in rows]


def uploaded(db: Session, version: ConfigVersion) -> GuideVersionOut:
    """A version just made from an upload, with its file."""
    document = db.scalar(select(GuideDocument).where(GuideDocument.version_id == version.id))
    assert document is not None
    return guide_version(version, document)


def chat_out(db: Session, version: ConfigVersion) -> walkthrough.ChatOut:
    """The conversation on a draft, and whether the assistant is asking or replying."""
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


def rule_out(db: Session, version: ConfigVersion, rule: Rule) -> RuleOut:
    """A rule of the version, worded by code."""
    vocab = vocabulary(db, version.organisation_id, version)
    out = RuleOut.model_validate(rule)
    out.wording = word_rule(vocab, rule)
    return out
