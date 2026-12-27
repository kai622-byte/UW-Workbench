"""An uploaded appetite guide becomes a new draft version, and the model drafts its rules.

The file is stored once, unchanged, and split into passages by code. Drafting runs after
the upload has answered, in its own session (`draft_in_new_session`); where it stands is
read from the activity log: started, drafted or failed.
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import partial
from typing import Annotated, Literal

from fastapi import BackgroundTasks, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import activity, llm
from app.background import after_response
from app.db import get_sessionmaker
from app.enums import (
    ActorType,
    ConfigKind,
    PassageDisposition,
    RuleOrigin,
    VersionOrigin,
    VersionStatus,
)
from app.guide import chat, drafting, passages
from app.models import (
    ActivityEvent,
    ConfigVersion,
    GuideDocument,
    GuideNote,
    GuidePassage,
    Rule,
    User,
)
from app.rules.loader import current_version, next_number
from app.storage import get_store, safe_name

log = logging.getLogger(__name__)

STARTED, DRAFTED, FAILED = "guide.drafting", "guide.drafted", "guide.drafting_failed"
# Drafting that has said nothing for this long has stopped (the process ended).
STALLED_AFTER = timedelta(minutes=20)


class NotRedraftable(ValueError):
    """Drafting again is for a draft whose drafting failed or stopped."""


# What can be uploaded as a document to draft from: the appetite guide and the playbook.
UPLOADED_KINDS = (ConfigKind.APPETITE_RULES, ConfigKind.PLAYBOOK)
DOCUMENT_WORDS = {ConfigKind.APPETITE_RULES: "appetite guide", ConfigKind.PLAYBOOK: "playbook"}
VERSION_WORDS = {ConfigKind.APPETITE_RULES: "appetite rules", ConfigKind.PLAYBOOK: "playbook"}


def upload(
    db: Session,
    user: User,
    filename: str,
    content_type: str | None,
    data: bytes,
    kind: ConfigKind = ConfigKind.APPETITE_RULES,
) -> ConfigVersion:
    """Store the file, split it and make a draft version of `kind`, the appetite rules or
    the playbook. Raises `passages.Unreadable`."""
    if kind not in UPLOADED_KINDS:
        raise ValueError(f"a {kind} version is not drafted from a document")
    split = passages.split(filename, content_type, data)
    organisation_id = user.organisation_id
    based_on = current_version(db, organisation_id, kind)
    version = ConfigVersion(
        id=uuid.uuid4(),
        organisation_id=organisation_id,
        kind=kind,
        number=next_number(db, organisation_id, kind),
        status=VersionStatus.DRAFT,
        origin=VersionOrigin.UPLOAD,
        based_on_version_id=based_on.id if based_on else None,
        created_by_user_id=user.id,
    )
    db.add(version)
    db.flush()

    document_id = uuid.uuid4()
    content = passages.PDF_TYPE if split.kind == "pdf" else passages.XLSX_TYPE
    folder = "playbooks" if kind == ConfigKind.PLAYBOOK else "guides"
    key = f"{organisation_id}/{folder}/{document_id}/{safe_name(filename)}"
    get_store().put(key, data, content)
    document = GuideDocument(
        id=document_id,
        organisation_id=organisation_id,
        version_id=version.id,
        filename=filename[:300],
        content_type=content,
        storage_key=key,
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        page_count=split.pages,
        uploaded_by_user_id=user.id,
    )
    db.add(document)
    db.flush()
    for ordinal, passage in enumerate(split.passages, start=1):
        db.add(
            GuidePassage(
                organisation_id=organisation_id,
                version_id=version.id,
                document_id=document.id,
                ordinal=ordinal,
                kind=passage.kind,
                page=passage.page,
                locator=(passage.locator or "")[:120] or None,
                text=passage.text,
                context=passage.context,
                disposition=PassageDisposition.UNDECIDED,
            )
        )
    db.flush()
    activity.record(
        db,
        organisation_id=organisation_id,
        action="guide.uploaded",
        subject_type="config_version",
        subject_id=version.id,
        summary=(
            f"Uploaded {filename} as draft {version.number} of the {VERSION_WORDS[kind]}: "
            f"{len(split.passages)} passages"
        ),
        user=user,
        details={
            "document_id": str(document.id),
            "filename": filename,
            "passages": len(split.passages),
            "references": split.references,
        },
    )
    return version


# -- where drafting stands -------------------------------------------------------------


@dataclass
class DraftingState:
    state: Literal["not_started", "running", "drafted", "failed"]
    at: datetime | None = None
    message: str | None = None
    model: str | None = None
    prompt_version: str | None = None
    counts: dict[str, int] | None = None
    problems: list[str] | None = None


_RANK = {STARTED: 0, FAILED: 1, DRAFTED: 1}


def state(db: Session, version: ConfigVersion) -> DraftingState:
    events = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.organisation_id == version.organisation_id,
            ActivityEvent.subject_type == "config_version",
            ActivityEvent.subject_id == version.id,
            ActivityEvent.action.in_((STARTED, DRAFTED, FAILED)),
        )
    ).all()
    if not events:
        return DraftingState("not_started")
    last = max(events, key=lambda e: (e.occurred_at, _RANK[e.action]))
    details = last.details or {}
    if last.action == STARTED:
        return DraftingState("running", last.occurred_at, last.summary)
    if last.action == FAILED:
        return DraftingState("failed", last.occurred_at, details.get("reason") or last.summary)
    return DraftingState(
        "drafted",
        last.occurred_at,
        last.summary,
        details.get("model"),
        details.get("prompt_version"),
        details.get("counts"),
        details.get("problems"),
    )


def ensure_redraftable(db: Session, version: ConfigVersion) -> None:
    if version.status != VersionStatus.DRAFT:
        raise NotRedraftable(
            f"Version {version.number} is {version.status}; only a draft is drafted"
        )
    if (
        db.scalar(
            select(func.count())
            .select_from(GuideDocument)
            .where(GuideDocument.version_id == version.id)
        )
        == 0
    ):
        raise NotRedraftable("This version was not uploaded as a document")
    now = state(db, version)
    if now.state == "drafted":
        raise NotRedraftable("Its rules are drafted already")
    if now.state == "running" and now.at and datetime.now(UTC) - now.at < STALLED_AFTER:
        raise NotRedraftable("Its rules are being drafted now")
    drafted = db.scalar(
        select(func.count())
        .select_from(Rule)
        .where(
            Rule.version_id == version.id, Rule.origin.in_((RuleOrigin.DRAFTED, RuleOrigin.CARRIED))
        )
    )
    notes = db.scalar(
        select(func.count())
        .select_from(GuideNote)
        .where(GuideNote.version_id == version.id, GuideNote.origin != RuleOrigin.MANUAL)
    )
    if drafted or notes:
        raise NotRedraftable("It has drafted rules already")


def mark_started(db: Session, version: ConfigVersion, user: User | None) -> None:
    activity.record(
        db,
        organisation_id=version.organisation_id,
        action=STARTED,
        subject_type="config_version",
        subject_id=version.id,
        summary=(
            f"Drafting the rules of draft {version.number} from the "
            f"{DOCUMENT_WORDS[ConfigKind(version.kind)]}"
        ),
        user=user,
        actor_type=None if user else ActorType.SYSTEM,
        actor_label=None if user else "guide drafting",
    )


def draft(db: Session, version: ConfigVersion) -> None:
    """Ask the model for the rules and store them; on failure, say why. Commits nothing."""
    rows = db.scalars(
        select(GuidePassage)
        .where(GuidePassage.version_id == version.id, GuidePassage.document_id.is_not(None))
        .order_by(GuidePassage.ordinal)
    ).all()
    uploaded = db.scalar(
        select(ActivityEvent).where(
            ActivityEvent.organisation_id == version.organisation_id,
            ActivityEvent.subject_id == version.id,
            ActivityEvent.action == "guide.uploaded",
        )
    )
    file_references = list((uploaded.details or {}).get("references") or []) if uploaded else []
    refs = drafting.references(list(rows))
    kind = ConfigKind(version.kind)
    vocab = drafting.base_vocabulary(db, version)
    try:
        reply = drafting.request(
            list(rows),
            file_references,
            drafting.examples(db, version),
            drafting.added_for_prompt(db, version),
            kind,
            drafting.industry_names(vocab) if kind == ConfigKind.PLAYBOOK else "",
        )
    except (llm.ModelUnavailable, llm.ModelError) as exc:
        _failed(db, version, str(exc))
        return
    # The model took a while: the version may have been submitted, discarded or drafted
    # meanwhile. Hold it until this commits, and store nothing unless it is still waiting.
    locked = db.scalar(
        select(ConfigVersion)
        .where(ConfigVersion.id == version.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if locked is None or locked.status != VersionStatus.DRAFT:
        _failed(
            db,
            version,
            "The version stopped being a draft while it was drafted; nothing was stored",
        )
        return
    if state(db, version).state == "drafted":
        return
    result = drafting.read(reply.data, {ref for ref, _ in refs}, vocab, reply.model, kind)
    counts = drafting.store(db, version, result, {ref: p.id for ref, p in refs})
    words = DOCUMENT_WORDS[kind]
    looked = f", {counts['look_fors']} to look for" if kind == ConfigKind.PLAYBOOK else ""
    activity.record(
        db,
        organisation_id=version.organisation_id,
        action=DRAFTED,
        subject_type="config_version",
        subject_id=version.id,
        summary=(
            f"Drafted {counts['rules']} rules from the {words}: {counts['carried']} "
            f"unchanged from the current version, {counts['changed']} changed, "
            f"{counts['new']} new; {counts['notes']} notes{looked}"
        ),
        actor_type=ActorType.MODEL,
        actor_label=reply.model[:100],
        details={
            "model": reply.model,
            "prompt_version": result.prompt_version,
            "counts": counts,
            "problems": result.problems,
            "usage": reply.usage,
            "sic_codes": len(result.mapping),
            "industry_types": len(result.industries),
        },
    )


def _failed(db: Session, version: ConfigVersion, reason: str) -> None:
    activity.record(
        db,
        organisation_id=version.organisation_id,
        action=FAILED,
        subject_type="config_version",
        subject_id=version.id,
        summary=f"The rules could not be drafted: {reason}",
        actor_type=ActorType.SYSTEM,
        actor_label="guide drafting",
        details={"reason": reason},
    )


def _ask_failed(db: Session, version: ConfigVersion, reason: str) -> None:
    chat.record(
        db,
        version,
        chat.ASK_FAILED,
        "The assistant could not ask its questions",
        {"reason": reason},
    )


def _reply_failed(db: Session, version: ConfigVersion, reason: str, message_id: uuid.UUID) -> None:
    chat.record(
        db,
        version,
        chat.REPLY_FAILED,
        "The assistant could not reply",
        {"reason": reason, "message_id": str(message_id)},
    )


def _saved(
    db: Session,
    version: ConfigVersion,
    doing: str,
    work: Callable[[Session, ConfigVersion], object],
    failed: Callable[[Session, ConfigVersion, str], None],
) -> bool:
    """Do a job's `work` on a version, save it, and say whether it was saved.

    The job checks first that the version is still a draft, and `work` saves nothing itself.
    A failure that `work` notes, such as a missing model, is saved like the rest. If `work`
    breaks instead, or the save does, all of it is undone. What stays is a line in the
    operator's log and the reason that `failed` records, both naming the job by `doing`.
    That note goes on the same session: the pool has no connection to spare for a second."""
    version_id = version.id
    try:
        work(db, version)
        db.commit()
    except Exception as exc:
        log.exception("%s failed for version %s", doing, version_id)
        db.rollback()
        again = db.get(ConfigVersion, version_id)
        if again is not None:
            failed(db, again, f"{doing.capitalize()} stopped unexpectedly: {type(exc).__name__}")
            db.commit()
        return False
    return True


def draft_in_new_session(version_id: uuid.UUID) -> None:
    """The drafting job: its own session, its start committed before the model is asked."""
    with get_sessionmaker()() as db:
        version = db.get(ConfigVersion, version_id)
        if version is None or version.status != VersionStatus.DRAFT:
            return
        if _saved(db, version, "drafting", draft, _failed):
            ask_in_session(db, version_id)


def ask_in_session(db: Session, version_id: uuid.UUID) -> None:
    """The assistant's questions on a drafted version, committed on their own."""
    version = db.get(ConfigVersion, version_id)
    if version is None or version.status != VersionStatus.DRAFT:
        return
    if state(db, version).state != "drafted":
        return
    _saved(db, version, "asking", chat.ask, _ask_failed)


def ask_in_new_session(version_id: uuid.UUID) -> None:
    with get_sessionmaker()() as db:
        ask_in_session(db, version_id)


def reply_in_new_session(version_id: uuid.UUID, message_id: uuid.UUID) -> None:
    """The assistant's reply to a message, in its own session."""
    with get_sessionmaker()() as db:
        version = db.get(ConfigVersion, version_id)
        if version is None or version.status != VersionStatus.DRAFT:
            return
        _saved(
            db,
            version,
            "replying",
            partial(chat.reply, message_id=message_id),
            partial(_reply_failed, message_id=message_id),
        )


class Scheduler:
    """Runs drafting, questions and replies after the response. Tests replace it to run
    at once."""

    def __init__(self, background: BackgroundTasks) -> None:
        self._background = background

    def draft(self, version_id: uuid.UUID) -> None:
        after_response(self._background, draft_in_new_session, version_id)

    def ask(self, version_id: uuid.UUID) -> None:
        after_response(self._background, ask_in_new_session, version_id)

    def reply(self, version_id: uuid.UUID, message_id: uuid.UUID) -> None:
        after_response(self._background, reply_in_new_session, version_id, message_id)


def get_scheduler(background: BackgroundTasks) -> Scheduler:
    return Scheduler(background)


GuideScheduler = Annotated[Scheduler, Depends(get_scheduler)]
