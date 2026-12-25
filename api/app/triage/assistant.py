"""The triage design assistant (plan Step 5).

In the CUO view, the CUO or the head of the profit centre discusses what triage should
rest on, and may upload supporting files. The conversation is a `config_thread` on a
draft of the appetite rules, started as a copy of the approved version. The model
proposes appetite rules and notes (undecided, citing the message behind them, through
the guide chat's own `store_reply`) and changes to the score settings' numbers (kept as a
draft score settings version). After each reply the draft is replayed over the closed
history, so the effect on the ranking can be judged.

The draft is decided, submitted and approved like any other: the model never decides,
submits or approves, and a draft with anything undecided cannot be submitted. The model
proposes no new component and no formula for the score: it may change only the numbers
the score settings already hold, tick or untick a component the check allows, and weigh
it (depth contract T15).
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from typing import Annotated, Any

from fastapi import BackgroundTasks, Depends
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from app import activity, llm
from app.background import after_response
from app.db import get_sessionmaker
from app.enums import (
    ConfigKind,
    MessageAuthor,
    ReplayScope,
    ScoreComponent,
    VersionOrigin,
    VersionStatus,
)
from app.guide import chat, prompts
from app.models import (
    ConfigMessage,
    ConfigThread,
    ConfigVersion,
    GuideNote,
    GuidePassage,
    IndustryType,
    Rule,
    SicMapping,
    User,
)
from app.rules import versions
from app.rules.loader import current_version, next_number
from app.rules.vocabulary import vocabulary
from app.rules.wording import word_rule
from app.storage import get_store, safe_name, verified
from app.triage import replay, tiers
from app.triage import settings as score_settings

log = logging.getLogger(__name__)

TASK = "triage.assistant"
PROMPT_VERSION = "triage-assistant-4"  # 4: the third reading named "likelihood to bind"
STARTED = "assistant.started"
MAX_FILES = 5
MAX_FILE_BYTES = 10 * 1024 * 1024
TEXT_TYPES = (".txt", ".csv", ".md")
MAX_TEXT_CHARS = 60_000


class Refused(ValueError):
    """Why the assistant cannot take that now, in words."""


# -- the draft the conversation sits on -------------------------------------------------


def _copy(db: Session, row: Any, **changes: Any) -> Any:
    """A new row of the same record with the same values, but a new id and `changes`."""
    mapper = inspect(type(row))
    values = {
        c.key: getattr(row, c.key)
        for c in mapper.column_attrs
        if c.key not in ("id", "created_at", "updated_at")
    }
    values.update(changes)
    copied = type(row)(id=uuid.uuid4(), **values)
    db.add(copied)
    return copied


def _assistants(db: Session, organisation_id: uuid.UUID) -> list[ConfigVersion]:
    """Appetite drafts the assistant's conversations sit on: started by hand, with a thread."""
    return list(
        db.scalars(
            select(ConfigVersion)
            .join(ConfigThread, ConfigThread.version_id == ConfigVersion.id)
            .where(
                ConfigVersion.organisation_id == organisation_id,
                ConfigVersion.kind == ConfigKind.APPETITE_RULES,
                ConfigVersion.origin == VersionOrigin.MANUAL,
            )
            .order_by(ConfigVersion.number.desc())
        )
    )


def current_draft(db: Session, organisation_id: uuid.UUID) -> ConfigVersion | None:
    """The assistant's draft still being worked on (draft or submitted), if any."""
    return next(
        (
            v
            for v in _assistants(db, organisation_id)
            if v.status in (VersionStatus.DRAFT, VersionStatus.SUBMITTED)
        ),
        None,
    )


def start(db: Session, user: User) -> ConfigVersion:
    """Open a conversation on a new draft: a copy of the approved appetite rules, with
    their industry types, SIC codes, passages, rules and notes as decided."""
    org = user.organisation_id
    found = current_draft(db, org)
    if found is not None:
        return found
    waiting = db.scalar(
        select(ConfigVersion).where(
            ConfigVersion.organisation_id == org,
            ConfigVersion.kind == ConfigKind.APPETITE_RULES,
            ConfigVersion.status.in_((VersionStatus.DRAFT, VersionStatus.SUBMITTED)),
        )
    )
    if waiting is not None:
        raise Refused(
            f"Appetite rules version {waiting.number} is {waiting.status}: finish or discard "
            "it before starting a conversation"
        )
    source = current_version(db, org, ConfigKind.APPETITE_RULES)
    if source is None:
        raise Refused("The assistant starts from approved appetite rules, and there are none")
    version = ConfigVersion(
        id=uuid.uuid4(),
        organisation_id=org,
        kind=ConfigKind.APPETITE_RULES,
        number=next_number(db, org, ConfigKind.APPETITE_RULES),
        status=VersionStatus.DRAFT,
        origin=VersionOrigin.MANUAL,
        based_on_version_id=source.id,
        created_by_user_id=user.id,
    )
    db.add(version)
    db.flush()
    where = {"organisation_id": org}
    for model in (IndustryType, SicMapping):
        for row in db.scalars(select(model).filter_by(version_id=source.id, **where)):
            _copy(db, row, version_id=version.id)
    passages: dict[uuid.UUID, uuid.UUID] = {}
    for passage in db.scalars(
        select(GuidePassage).filter_by(version_id=source.id, **where).order_by(GuidePassage.ordinal)
    ):
        passages[passage.id] = _copy(db, passage, version_id=version.id).id
    db.flush()
    for rule in db.scalars(select(Rule).filter_by(version_id=source.id, **where)):
        _copy(
            db,
            rule,
            version_id=version.id,
            passage_id=passages.get(rule.passage_id) if rule.passage_id else None,
            source_message_id=None,
        )
    for note in db.scalars(select(GuideNote).filter_by(version_id=source.id, **where)):
        _copy(
            db,
            note,
            version_id=version.id,
            passage_id=passages.get(note.passage_id) if note.passage_id else None,
            source_message_id=None,
        )
    db.flush()
    chat.thread_of(db, version)
    activity.record(
        db,
        organisation_id=org,
        action=STARTED,
        subject_type="config_version",
        subject_id=version.id,
        summary=(
            f"Started a conversation with the triage design assistant on appetite rules "
            f"version {version.number}, a draft copied from version {source.number}"
        ),
        user=user,
        details={"based_on": str(source.id)},
    )
    return version


# -- a message and its files ------------------------------------------------------------


def post(
    db: Session, user: User, version: ConfigVersion, text: str, files: list[tuple[str, bytes]]
) -> ConfigMessage:
    """The person's message, with any supporting files kept unchanged beside it."""
    if version not in _assistants(db, version.organisation_id):
        raise Refused("That draft is not the assistant's")
    if len(files) > MAX_FILES:
        raise Refused(f"At most {MAX_FILES} files with one message")
    for name, data in files:
        lower = name.lower()
        if not (lower.endswith(".pdf") or lower.endswith(TEXT_TYPES)):
            raise Refused(f"{name}: send a PDF or a text file (.txt, .csv, .md)")
        if len(data) > MAX_FILE_BYTES:
            raise Refused(f"{name} is larger than 10 MB")
    try:
        message = chat.post(db, user, version, text, [])
    except (chat.ChatRefused, versions.NotADraft) as exc:
        raise Refused(str(exc)) from None
    # Written once the message is accepted, so a refused one leaves no file behind.
    kept = []
    for name, data in files:
        key = f"{version.organisation_id}/assistant/{version.id}/{uuid.uuid4()}/{safe_name(name)}"
        pdf = name.lower().endswith(".pdf")
        get_store().put(key, data, "application/pdf" if pdf else "text/plain")
        kept.append(
            {
                "name": name,
                "key": key,
                "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        )
    message.proposed = {"files": kept}
    db.flush()
    return message


# -- what the model is shown --------------------------------------------------------------

_SETTINGS_KEYS = (*score_settings.NUMBERS, "components", "tier_values")
SETTINGS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        **{k: {"type": ["number", "null"]} for k in score_settings.NUMBERS},
        # Lists, not maps: neither vendor's structured output takes a map with open keys.
        "components": {
            "type": ["array", "null"],
            "items": {
                "type": "object",
                "properties": {
                    "key": {"type": "string", "enum": [c.value for c in ScoreComponent]},
                    "on": {"type": "boolean"},
                    "weight": {"type": "number"},
                },
                "required": ["key", "on", "weight"],
                "additionalProperties": False,
            },
        },
        "tier_values": {
            "type": ["array", "null"],
            "items": {
                "type": "object",
                "properties": {
                    "tier": {"type": "string", "enum": [t.value for t in tiers.VALUED]},
                    "value": {"type": "number"},
                },
                "required": ["tier", "value"],
                "additionalProperties": False,
            },
        },
    },
    "required": list(_SETTINGS_KEYS),
    "additionalProperties": False,
}
SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "reply": {"type": "string"},
        "rules": prompts.REPLY_SCHEMA["properties"]["rules"],
        "notes": prompts.REPLY_SCHEMA["properties"]["notes"],
        "settings": SETTINGS_SCHEMA,
    },
    "required": ["reply", "rules", "notes", "settings"],
    "additionalProperties": False,
}


def system() -> str:
    return f"""You help the chief underwriting officer of a commercial insurance carrier \
decide what the triage of submissions in an underwriting workbench should rest on. You \
talk with them, or with the head of the profit centre, about the appetite rules and the \
numbers of the priority score, and propose changes as a draft that they decide. Reply \
briefly. Every rule or note you propose arrives undecided: a person confirms or rejects \
it, then submits the draft, and someone else approves it. You never decide, submit or \
approve anything, and you never recommend declining or accepting a particular business.

Triage gives three readings, each worked out by itself by code you cannot change. The \
appetite tier of a line comes from the appetite rules; the submission's tier is the \
average of its lines' tiers, each tier valued by the score settings (tier_values: \
preferred, considered and undesirable, best highest; N/A has no value). The score is the \
weighted average of the components the settings tick: the flag score (always ticked, \
50 moved by the playbook's flags: points_prefer for a passage with a green flag, \
points_flag off for one with a red flag) and the broker's hit ratio (adjusted toward the \
book average with hit_ratio_k extra quotes, not enough history below \
hit_ratio_min_quotes); likelihood to bind and profitability are not available yet and cannot be \
ticked. The likelihood to bind is shown beside the score. You may propose new values for the \
numbers the score settings hold, and only those: {", ".join(score_settings.NUMBERS)}; \
components, as a list of every component with whether it is ticked and its weight; and \
tier_values, as a list of the three tiers with their values. Give null for anything you \
leave as it is. Never propose a new component or a formula. The workbench never rates: \
never use or propose a premium, rate or price.

When a value a rule tests is not supplied on a submission, the rule cannot be evaluated \
there and a person is told what is missing; it is never treated as false or as zero.

{prompts.rule_format()}

Cite a passage (P1, P2, ...) when a rule follows from one, or "" when it comes from what \
the person wrote. To change an existing rule, propose its replacement and name the rule \
it replaces (R1, R2, ... as listed), or "" for a new rule."""


def _rules_text(db: Session, version: ConfigVersion) -> tuple[list[str], dict[str, Rule]]:
    vocab = vocabulary(db, version.organisation_id, version)
    rules = db.scalars(
        select(Rule).where(Rule.version_id == version.id).order_by(Rule.ordinal)
    ).all()
    numbered = {f"R{n}": r for n, r in enumerate(rules, start=1)}
    lines = [f"{ref} ({r.decision}): {word_rule(vocab, r)}" for ref, r in numbered.items()]
    return lines, numbered


def _context(db: Session, version: ConfigVersion) -> list[str]:
    org = version.organisation_id
    settings = score_settings.current(db, org)
    out = ["The score settings now:", *(score_settings.words(settings) if settings else ["none"])]
    rules, _ = _rules_text(db, version)
    out += ["", "The rules of the draft:", *rules]
    passages = chat._passages(db, version)
    if passages:
        out += ["", "The passages of the appetite guide behind them:"]
        out += [f"{chat._ref(p)}: {p.text}" for p in passages]
    last = replay.latest(db, org, limit=5)
    closed = next((r for r in last if r.scope == ReplayScope.CLOSED_HISTORY and r.counts), None)
    if closed is not None:
        out += ["", f"The last replay over the closed history: {closed.counts}"]
    return out


def _parts(db: Session, version: ConfigVersion, message: ConfigMessage) -> list[llm.Part]:
    said = []
    for m in chat.messages(db, version):
        if m.ordinal >= message.ordinal:
            break
        who = "Assistant" if m.author == MessageAuthor.MODEL else "Person"
        said.append(f"{who}: {m.body}")
    parts = [
        llm.Part.of_text(
            "\n".join(
                [
                    *_context(db, version),
                    "",
                    "The conversation so far:",
                    *(said[-chat.MAX_CONVERSATION :] or ["(nothing yet)"]),
                    "",
                    f"The person now writes: {message.body}",
                ]
            )
        )
    ]
    for f in (message.proposed or {}).get("files", []):
        data = verified(get_store(), f["key"], f.get("sha256", ""))
        if f["name"].lower().endswith(".pdf"):
            parts.append(llm.Part.of_text(f"A file they sent: {f['name']}"))
            parts.append(llm.Part.of_pdf(data))
        else:
            text = data.decode("utf-8", errors="replace")[:MAX_TEXT_CHARS]
            parts.append(llm.Part.of_text(f"A file they sent, {f['name']}:\n{text}"))
    return parts


# -- the reply ----------------------------------------------------------------------------


def _own_settings(db: Session, version: ConfigVersion) -> set[str]:
    """The score settings drafts this conversation's replies made."""
    return {
        str((m.proposed or {}).get("settings_version_id"))
        for m in chat.messages(db, version)
        if (m.proposed or {}).get("settings_version_id")
    }


def blockers(db: Session, version: ConfigVersion) -> list[str]:
    """Why the numbers of a score settings draft cannot be sent or saved now: the
    conversation that made the draft is being answered, and the reply may change them."""
    for conversation in _assistants(db, version.organisation_id):
        if str(version.id) in _own_settings(db, conversation):
            return chat.blockers(db, conversation)
    return []


def _listed(proposed: Any, key: str, value: str, what: str) -> tuple[dict[str, Any], str | None]:
    """The model's list as a map by `key`, or why not: an entry given twice is refused,
    never merged."""
    if not isinstance(proposed, list) or not all(isinstance(i, dict) for i in proposed):
        return {}, f"{what} did not come as a list"
    found: dict[str, Any] = {}
    twice: set[str] = set()
    for item in proposed:
        name = str(item.get(key, "")).strip()
        if name in found:
            twice.add(name)
        found[name] = item if value == "*" else item.get(value)
    if twice:
        return {}, f"{', '.join(sorted(twice))} given more than once in the {what}"
    return found, None


def _settings(
    db: Session, user: User, version: ConfigVersion, proposed: dict[str, Any] | None
) -> dict[str, Any]:
    """Keep the numbers the model proposed as a draft score settings version; only the
    numbers the settings hold. Returns what was kept, or why not: every value is read by
    the settings' own check, so a malformed one is a problem, never a failure."""
    if not proposed:
        return {}
    org = version.organisation_id
    changes = {k: v for k, v in proposed.items() if k in _SETTINGS_KEYS and v is not None}
    if not changes:
        return {}
    components: dict[str, Any] = {}
    values_given: dict[str, Any] = {}
    if "components" in changes:
        components, problem = _listed(changes["components"], "key", "*", "components")
        if problem:
            return {"settings_problem": problem}
    if "tier_values" in changes:
        values_given, problem = _listed(changes["tier_values"], "tier", "value", "tier values")
        if problem:
            return {"settings_problem": problem}
    waiting = score_settings.draft_version(db, org)
    if waiting is not None and str(waiting.id) not in _own_settings(db, version):
        # A person's own draft is theirs: the model's numbers never overwrite it.
        return {
            "settings_problem": f"score settings version {waiting.number} is a person's "
            f"{waiting.status} draft; finish or discard it to see the assistant's numbers"
        }
    base_version = waiting or current_version(db, org, ConfigKind.SCORE_SETTINGS)
    base = score_settings.settings_of(db, base_version) if base_version else None
    values: dict[str, Any] = score_settings.start_values(base)
    for key in score_settings.NUMBERS:
        if key in changes:
            values[key] = changes[key]
    if components:
        held = {c["key"] for c in values["components"]}
        if set(components) - held:
            return {"settings_problem": f"{', '.join(sorted(set(components) - held))}: not a "
                    "component the score settings hold"}  # fmt: skip
        values["components"] = [
            {**c, **{k: components[c["key"]].get(k) for k in ("on", "weight")}}
            if c["key"] in components
            else c
            for c in values["components"]
        ]
    if values_given:
        values["tier_values"] = {
            **values["tier_values"],
            **values_given,
        }
    try:
        if waiting is not None:
            if waiting.status != VersionStatus.DRAFT:
                return {"settings_problem": f"score settings version {waiting.number} is submitted"}
            score_settings.edit_draft(db, user, waiting, values)
            draft = waiting
        else:
            draft = score_settings.create_draft(db, user, values)
    except score_settings.SettingsRefused as exc:
        return {"settings_problem": "; ".join(exc.problems)}
    except versions.NotADraft as exc:  # submitted or discarded since it was read above
        return {"settings_problem": str(exc)}
    shown: dict[str, str] = {k: str(v) for k, v in changes.items() if k in score_settings.NUMBERS}
    for key, item in components.items():
        shown[f"component {key}"] = (
            f"{'ticked' if item.get('on') else 'not ticked'}, weight {item.get('weight')}"
        )
    for key, value in values_given.items():
        shown[f"value of {key}"] = str(value)
    return {"settings_version_id": str(draft.id), "settings": shown}


def reply(db: Session, version: ConfigVersion, message_id: uuid.UUID) -> ConfigMessage | None:
    """Answer the person's message: keep the proposals, then replay the draft over the
    closed history. Commits nothing."""
    message = db.get(ConfigMessage, message_id)
    if message is None or message.author != MessageAuthor.USER:
        return None
    person = db.get(User, message.user_id) if message.user_id else None
    try:
        answer = llm.get_client().structured(
            task=TASK,
            prompt_version=PROMPT_VERSION,
            system=system(),
            parts=_parts(db, version, message),
            schema=SCHEMA,
        )
    except (llm.ModelUnavailable, llm.ModelError) as exc:
        chat.record(
            db,
            version,
            chat.REPLY_FAILED,
            f"The assistant could not reply: {exc}",
            {"reason": str(exc), "message_id": str(message.id)},
        )
        return None
    if version.status != VersionStatus.DRAFT:
        chat.record(
            db,
            version,
            chat.REPLY_FAILED,
            "The version stopped being a draft; the reply was not kept",
            {"reason": "The version is no longer a draft", "message_id": str(message.id)},
        )
        return None
    data = answer.data
    _, numbered = _rules_text(db, version)
    stored = chat.store_reply(
        db,
        version,
        message,
        {**data, "fields": []},
        answer.model,
        numbered,
    )
    owner = person or db.get(User, version.created_by_user_id)
    kept = _settings(db, owner, version, data.get("settings")) if owner else {}
    chosen: dict[str, Any] = {ConfigKind.APPETITE_RULES.value: str(version.id)}
    if kept.get("settings_version_id"):
        chosen[ConfigKind.SCORE_SETTINGS.value] = kept["settings_version_id"]
    try:
        run = replay.start(db, person, version.organisation_id, chosen, ReplayScope.CLOSED_HISTORY)
        replay.execute(db, run)
        kept["replay_id"] = str(run.id)
    except replay.Refused as exc:
        kept["replay_problem"] = str(exc)
    stored.proposed = {**(stored.proposed or {}), **kept}
    db.flush()
    return stored


def reply_in_new_session(version_id: uuid.UUID, message_id: uuid.UUID) -> None:
    with get_sessionmaker()() as db:
        version = db.get(ConfigVersion, version_id)
        if version is None:
            return
        try:
            reply(db, version, message_id)
            db.commit()
        except Exception as exc:
            log.exception("the triage design assistant failed on %s", message_id)
            db.rollback()
            version = db.get(ConfigVersion, version_id)
            if version is not None:
                chat.record(
                    db,
                    version,
                    chat.REPLY_FAILED,
                    f"The assistant stopped unexpectedly: {type(exc).__name__}",
                    {"reason": type(exc).__name__, "message_id": str(message_id)},
                )
                db.commit()


class Scheduler:
    """Runs the reply after the response. Tests replace it to run at once."""

    def __init__(self, background: BackgroundTasks) -> None:
        self._background = background

    def reply(self, version_id: uuid.UUID, message_id: uuid.UUID) -> None:
        after_response(self._background, reply_in_new_session, version_id, message_id)


def get_scheduler(background: BackgroundTasks) -> Scheduler:
    return Scheduler(background)


AssistantScheduler = Annotated[Scheduler, Depends(get_scheduler)]
