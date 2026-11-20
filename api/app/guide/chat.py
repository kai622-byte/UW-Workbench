"""The clarification chat on an uploaded guide's draft (`m2h-appetite-upload`, second half).

After drafting, the model asks one question per passage it could not draft with
confidence (`ask`). The CUO answers, asks back, or asks for a rule in their own words
(`post`), and the model replies (`reply`), proposing new rules, notes and fields. Each
proposal cites the passage and the message behind it and arrives undecided: the model
never changes or decides a rule. A proposed rule is checked like a loaded one; one that
fails becomes a note saying why. A field the model proposes exists for triage only once
the CUO confirms a rule on it (`confirm_with_fields`); rejecting the field rejects its
rules (`reject_field`).

The conversation is one `config_thread` per version, kept with the version.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import activity, llm
from app.enums import (
    ActorType,
    ConfigKind,
    CustomFieldOrigin,
    CustomFieldScope,
    CustomFieldStatus,
    CustomFieldType,
    Decision,
    GuideNoteKind,
    Line,
    MessageAuthor,
    RuleOrigin,
    VersionStatus,
)
from app.guide import drafting, prompts
from app.models import (
    ActivityEvent,
    ConfigMessage,
    ConfigThread,
    ConfigVersion,
    CustomField,
    GuideNote,
    GuidePassage,
    IndustryType,
    Rule,
    User,
)
from app.rules import added_fields, versions
from app.rules.check import RuleRefused
from app.rules.vocabulary import ADDED_PREFIX, added_key, vocabulary
from app.rules.wording import word_rule

ASKED, ASK_FAILED, ASK_AGAIN = "guide.asked", "guide.asking_failed", "guide.ask_again"
REPLIED, REPLY_FAILED = "guide.replied", "guide.reply_failed"
MAX_CONVERSATION = 30
_KEY = re.compile(r"^[a-z][a-z0-9_]{1,79}$")


class ChatRefused(ValueError):
    """Why the conversation cannot take that now."""


# -- the thread ---------------------------------------------------------------------------


def _playbook(version: ConfigVersion) -> bool:
    return bool(version.kind == ConfigKind.PLAYBOOK)


def ask_version(version: ConfigVersion) -> str:
    return prompts.PLAYBOOK_ASK_VERSION if _playbook(version) else prompts.ASK_VERSION


def reply_version(version: ConfigVersion) -> str:
    return prompts.PLAYBOOK_REPLY_VERSION if _playbook(version) else prompts.REPLY_VERSION


def thread_of(db: Session, version: ConfigVersion) -> ConfigThread:
    found = db.scalar(
        select(ConfigThread).where(
            ConfigThread.organisation_id == version.organisation_id,
            ConfigThread.version_id == version.id,
        )
    )
    if found is None:
        found = ConfigThread(
            id=uuid.uuid4(), organisation_id=version.organisation_id, version_id=version.id
        )
        db.add(found)
        db.flush()
    return found


def messages(db: Session, version: ConfigVersion) -> list[ConfigMessage]:
    return list(
        db.scalars(
            select(ConfigMessage)
            .join(ConfigThread, ConfigThread.id == ConfigMessage.thread_id)
            .where(
                ConfigThread.organisation_id == version.organisation_id,
                ConfigThread.version_id == version.id,
            )
            .order_by(ConfigMessage.ordinal)
        )
    )


def _add(
    db: Session,
    version: ConfigVersion,
    author: MessageAuthor,
    body: str,
    passage_ids: list[uuid.UUID],
    user: User | None = None,
    model: str | None = None,
    prompt_version: str | None = None,
) -> ConfigMessage:
    thread = thread_of(db, version)
    ordinal = (
        db.scalar(
            select(func.max(ConfigMessage.ordinal)).where(ConfigMessage.thread_id == thread.id)
        )
        or 0
    ) + 1
    message = ConfigMessage(
        id=uuid.uuid4(),
        organisation_id=version.organisation_id,
        thread_id=thread.id,
        ordinal=ordinal,
        author=author,
        user_id=user.id if user else None,
        body=body,
        passage_ids=[str(p) for p in passage_ids],
        proposed={},
        model=model,
        prompt_version=prompt_version,
    )
    db.add(message)
    db.flush()
    return message


def _events(db: Session, version: ConfigVersion, actions: tuple[str, ...]) -> list[ActivityEvent]:
    return list(
        db.scalars(
            select(ActivityEvent)
            .where(
                ActivityEvent.organisation_id == version.organisation_id,
                ActivityEvent.subject_type == "config_version",
                ActivityEvent.subject_id == version.id,
                ActivityEvent.action.in_(actions),
            )
            .order_by(ActivityEvent.occurred_at)
        )
    )


def record(
    db: Session,
    version: ConfigVersion,
    action: str,
    summary: str,
    details: dict[str, Any],
    model: str | None = None,
) -> None:
    activity.record(
        db,
        organisation_id=version.organisation_id,
        action=action,
        subject_type="config_version",
        subject_id=version.id,
        summary=summary,
        actor_type=ActorType.MODEL if model else ActorType.SYSTEM,
        actor_label=(model or "guide assistant")[:100],
        details=details,
    )


@dataclass
class ChatState:
    state: Literal["idle", "asking", "replying", "failed"]
    failure: str | None = None
    # What failed: the questions after drafting, or a reply to a message.
    failed: Literal["ask", "reply"] | None = None


def _loaded(db: Session, version: ConfigVersion) -> bool:
    """Whether what drafting would write was loaded from a file instead: nobody asks."""
    done = _events(db, version, ("guide.drafted",))
    return bool(done) and bool((done[-1].details or {}).get("loaded"))


def state(db: Session, version: ConfigVersion, drafted: bool) -> ChatState:
    asked = _events(db, version, (ASKED, ASK_FAILED, ASK_AGAIN))
    if drafted and (not asked or asked[-1].action == ASK_AGAIN) and not _loaded(db, version):
        return ChatState("asking")
    said = messages(db, version)
    last = said[-1] if said else None
    if last is not None and last.author == MessageAuthor.USER:
        failures = [
            e
            for e in _events(db, version, (REPLY_FAILED,))
            if (e.details or {}).get("message_id") == str(last.id)
        ]
        if failures:
            return ChatState("failed", failures[-1].details.get("reason"), "reply")
        return ChatState("replying")
    if asked and asked[-1].action == ASK_FAILED:
        return ChatState("failed", (asked[-1].details or {}).get("reason"), "ask")
    return ChatState("idle")


def _still_a_draft(db: Session, version: ConfigVersion) -> bool:
    """Hold the version until this commits, and say whether it is still a draft."""
    locked = db.scalar(
        select(ConfigVersion)
        .where(ConfigVersion.id == version.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return locked is not None and locked.status == VersionStatus.DRAFT


def blockers(db: Session, version: ConfigVersion) -> list[str]:
    """Why a draft cannot be submitted while the assistant is still at work on it: what
    it is about to propose would arrive after the version was sent for approval."""
    drafted = bool(_events(db, version, ("guide.drafted",)))
    now = state(db, version, drafted=drafted)
    if now.state == "asking":
        return ["the assistant is still reading the draft for questions"]
    if now.state == "replying":
        return ["the assistant is still replying to your last message"]
    return []


# -- what the model is shown -----------------------------------------------------------------


def _passages(db: Session, version: ConfigVersion) -> list[GuidePassage]:
    return list(
        db.scalars(
            select(GuidePassage)
            .where(
                GuidePassage.organisation_id == version.organisation_id,
                GuidePassage.version_id == version.id,
            )
            .order_by(GuidePassage.ordinal)
        )
    )


def _rules(db: Session, version: ConfigVersion) -> list[Rule]:
    return list(
        db.scalars(
            select(Rule)
            .where(Rule.organisation_id == version.organisation_id, Rule.version_id == version.id)
            .order_by(Rule.ordinal)
        )
    )


def _notes(db: Session, version: ConfigVersion) -> list[GuideNote]:
    return list(
        db.scalars(
            select(GuideNote).where(
                GuideNote.organisation_id == version.organisation_id,
                GuideNote.version_id == version.id,
            )
        )
    )


def _ref(passage: GuidePassage) -> str:
    return f"P{passage.ordinal}"


def _drafted(
    db: Session, version: ConfigVersion
) -> tuple[dict[uuid.UUID, list[str]], dict[str, Rule]]:
    """What each passage has now, in plain words, and each rule by its number (R1, ...)."""
    vocab = vocabulary(db, version.organisation_id, version)
    said: dict[uuid.UUID, list[str]] = {}
    numbered: dict[str, Rule] = {}
    for rule in _rules(db, version):
        numbered[f"R{rule.ordinal}"] = rule
        if rule.passage_id:
            said.setdefault(rule.passage_id, []).append(
                f"R{rule.ordinal} ({rule.decision}): {word_rule(vocab, rule)}"
            )
    for note in _notes(db, version):
        if note.passage_id:
            what = "Look for" if note.kind == GuideNoteKind.LOOK_FOR else "Note"
            said.setdefault(note.passage_id, []).append(f"{what} ({note.decision}): {note.text}")
    return said, numbered


# -- questions after drafting ---------------------------------------------------------------


def ask(db: Session, version: ConfigVersion) -> int:
    """The model's questions on the draft, one model message each. Returns how many."""
    if _events(db, version, (ASKED,)):
        return 0
    passages = _passages(db, version)
    said, _ = _drafted(db, version)
    shown = [(_ref(p), p, said.get(p.id, [])) for p in passages]
    try:
        reply = llm.get_client().structured(
            task=prompts.ASK_TASK,
            prompt_version=ask_version(version),
            system=prompts.playbook_ask_system() if _playbook(version) else prompts.ask_system(),
            parts=[llm.Part.of_text(prompts.ask_text(shown))],
            schema=prompts.ASK_SCHEMA,
        )
    except (llm.ModelUnavailable, llm.ModelError) as exc:
        record(db, version, ASK_FAILED, f"The assistant could not ask: {exc}", {"reason": str(exc)})
        return 0
    if not _still_a_draft(db, version):
        record(
            db,
            version,
            ASK_FAILED,
            "The version stopped being a draft; the questions were not kept",
            {"reason": "The version is no longer a draft"},
        )
        return 0
    by_ref = {_ref(p): p for p in passages}
    asked = 0
    seen: set[str] = set()
    for item in (reply.data.get("questions") or [])[: prompts.MAX_QUESTIONS]:
        ref = str(item.get("passage") or "").strip()
        question = " ".join(str(item.get("question") or "").split())
        if ref not in by_ref or ref in seen or not question:
            continue
        seen.add(ref)
        _add(
            db,
            version,
            MessageAuthor.MODEL,
            question,
            [by_ref[ref].id],
            model=reply.model,
            prompt_version=ask_version(version),
        )
        asked += 1
    record(
        db,
        version,
        ASKED,
        f"The assistant asked {asked} questions on draft {version.number}",
        {"questions": asked, "model": reply.model, "prompt_version": ask_version(version)},
        model=reply.model,
    )
    return asked


# -- the owner writes; the model replies ----------------------------------------------------


def post(
    db: Session, user: User, version: ConfigVersion, body: str, passage_ids: list[uuid.UUID]
) -> ConfigMessage:
    """The CUO's message: an answer, a question back, or a rule in their own words."""
    versions.ensure_draft(version)
    text = body.strip()
    if not text:
        raise ChatRefused("Write something first")
    if state(db, version, drafted=False).state == "replying":
        raise ChatRefused("The assistant is still replying to your last message")
    known = {p.id for p in _passages(db, version)}
    if any(p not in known for p in passage_ids):
        raise ChatRefused("That passage is not in this version")
    message = _add(db, version, MessageAuthor.USER, text, passage_ids, user=user)
    activity.record(
        db,
        organisation_id=version.organisation_id,
        action="guide.message",
        subject_type="config_version",
        subject_id=version.id,
        summary=f"Wrote to the assistant on draft {version.number}: {text[:160]}",
        user=user,
        details={"message_id": str(message.id)},
    )
    return message


def _context(
    db: Session, version: ConfigVersion, message: ConfigMessage, said: dict[uuid.UUID, list[str]]
) -> list[str]:
    cited = {uuid.UUID(p) for p in message.passage_ids}
    out = []
    for passage in _passages(db, version):
        if passage.id in cited:
            under = f" (under {passage.context})" if passage.context else ""
            out.append(f"{_ref(passage)}{under}: {passage.text}")
            out.extend(f"    - {d}" for d in said.get(passage.id, ["nothing drafted"]))
    if not out:
        out.append("No passage: the owner writes in their own words.")
    return out


def _conversation(db: Session, version: ConfigVersion, before: ConfigMessage) -> list[str]:
    ordinals = {str(p.id): _ref(p) for p in _passages(db, version)}
    earlier = [m for m in messages(db, version) if m.ordinal < before.ordinal]
    out = []
    for m in earlier[-MAX_CONVERSATION:]:
        who = "Assistant" if m.author == MessageAuthor.MODEL else "Owner"
        about = ", ".join(ordinals.get(p, "?") for p in m.passage_ids)
        out.append(f"{who}{f' (about {about})' if about else ''}: {m.body}")
    return out


def _field(
    db: Session, version: ConfigVersion, item: dict[str, Any], source: ConfigMessage
) -> tuple[CustomField | None, str | None]:
    """A field the model proposed: an existing one of the same key, a new proposed one,
    or why not."""
    key = str(item.get("key") or "").strip().removeprefix(ADDED_PREFIX)
    label = " ".join(str(item.get("label") or "").split())
    if not _KEY.match(key) or not label:
        return None, f"a proposed field needs a key of lower case letters and a label ({key!r})"
    existing = db.scalar(
        select(CustomField).where(
            CustomField.organisation_id == version.organisation_id, CustomField.key == key
        )
    )
    if existing is not None:
        if existing.status == CustomFieldStatus.ACTIVE or (
            existing.status == CustomFieldStatus.PROPOSED
            and existing.proposed_in_version_id == version.id
        ):
            return existing, None
        return None, f"the field {key} exists already and cannot be proposed again"
    try:
        type_ = CustomFieldType(str(item.get("type") or ""))
        scope = CustomFieldScope(str(item.get("scope") or ""))
        line = Line(item["line"]) if item.get("line") else None
    except ValueError:
        return None, f"the field {key} has a type, scope or line the workbench does not have"
    if scope == CustomFieldScope.SUBMISSION:
        line = None
    choices = list(dict.fromkeys(str(c).strip() for c in item.get("choices") or [] if c))
    if type_ == CustomFieldType.CHOICE and len(choices) < 2:
        return None, f"the field {key} is a choice but has fewer than two choices"
    if type_ != CustomFieldType.CHOICE:
        choices = []
    field = CustomField(
        id=uuid.uuid4(),
        organisation_id=version.organisation_id,
        key=key,
        label=label[:200],
        type=type_,
        choices=choices,
        scope=scope,
        line=line,
        status=CustomFieldStatus.PROPOSED,
        origin=CustomFieldOrigin.MODEL,
        proposed_in_version_id=version.id,
        source_message_id=source.id,
    )
    db.add(field)
    db.flush()
    return field, None


def reply(db: Session, version: ConfigVersion, message_id: uuid.UUID) -> None:
    """Answer the CUO's message and store what it proposes. Commits nothing."""
    message = db.get(ConfigMessage, message_id)
    if message is None or message.author != MessageAuthor.USER:
        return
    said, numbered = _drafted(db, version)
    names = sorted(
        i.name
        for i in db.scalars(
            select(IndustryType).where(
                IndustryType.organisation_id == version.organisation_id,
                IndustryType.version_id == version.id,
            )
        )
    )
    if _playbook(version):
        # A playbook names the current appetite guide's industry types.
        vocab = vocabulary(db, version.organisation_id, version)
        names = sorted(i.name for i in (vocab.industries or {}).values())
    system = prompts.playbook_reply_system if _playbook(version) else prompts.reply_system
    active = db.scalars(
        select(CustomField).where(
            CustomField.organisation_id == version.organisation_id,
            CustomField.status == CustomFieldStatus.ACTIVE,
        )
    ).all()
    proposed_here = db.scalars(
        select(CustomField).where(
            CustomField.organisation_id == version.organisation_id,
            CustomField.status == CustomFieldStatus.PROPOSED,
            CustomField.proposed_in_version_id == version.id,
        )
    ).all()
    try:
        answer = llm.get_client().structured(
            task=prompts.REPLY_TASK,
            prompt_version=reply_version(version),
            system=system(drafting.added_fields_text([*active, *proposed_here]), "; ".join(names)),
            parts=[
                llm.Part.of_text(
                    prompts.reply_text(
                        [
                            *_context(db, version, message, said),
                            "",
                            "The rules of the draft by number, for a replacement:",
                            *[f"{n}: {r.name}" for n, r in numbered.items()],
                        ],
                        _conversation(db, version, message),
                        message.body,
                    )
                )
            ],
            schema=prompts.PLAYBOOK_REPLY_SCHEMA if _playbook(version) else prompts.REPLY_SCHEMA,
        )
    except (llm.ModelUnavailable, llm.ModelError) as exc:
        record(
            db,
            version,
            REPLY_FAILED,
            f"The assistant could not reply: {exc}",
            {"reason": str(exc), "message_id": str(message.id)},
        )
        return

    # Store nothing into a version that stopped being a draft while the model answered.
    if not _still_a_draft(db, version):
        record(
            db,
            version,
            REPLY_FAILED,
            "The version stopped being a draft; the reply was not kept",
            {"reason": "The version is no longer a draft", "message_id": str(message.id)},
        )
        return
    store_reply(db, version, message, answer.data, answer.model, numbered)


def store_reply(
    db: Session,
    version: ConfigVersion,
    question: ConfigMessage,
    data: dict[str, Any],
    model: str,
    numbered: dict[str, Rule],
) -> ConfigMessage:
    """The model's reply as a message, and its proposals as undecided rules, notes and
    proposed fields that cite the passage and the message."""
    by_ref = {_ref(p): p for p in _passages(db, version)}
    cited = [uuid.UUID(p) for p in question.passage_ids]
    message = _add(
        db,
        version,
        MessageAuthor.MODEL,
        " ".join(str(data.get("reply") or "").split()) or "(no reply)",
        cited,
        model=model,
        prompt_version=reply_version(version),
    )
    proposed: dict[str, Any] = {"rules": [], "notes": [], "fields": [], "problems": []}
    for item in data.get("fields") or []:
        found, why = _field(db, version, item, message)
        if found is not None and str(found.id) not in proposed["fields"]:
            if found.proposed_in_version_id == version.id:
                proposed["fields"].append(str(found.id))
        elif why:
            proposed["problems"].append(why)

    vocab = vocabulary(db, version.organisation_id, version)
    ordinal = db.scalar(select(func.max(Rule.ordinal)).where(Rule.version_id == version.id)) or 0
    stamp = {"model": model, "prompt_version": reply_version(version)}

    def passage_for(ref: str) -> tuple[uuid.UUID | None, str | None]:
        ref = ref.strip()
        if not ref:
            # From the owner's own words: the passage being discussed, if one.
            return (cited[0] if len(cited) == 1 else None), None
        found = by_ref.get(ref)
        return (found.id, None) if found else (None, f"it cites {ref}, which is not a passage")

    def note(
        passage_id: uuid.UUID | None, text: str, kind: GuideNoteKind = GuideNoteKind.NOTE
    ) -> None:
        added = GuideNote(
            id=uuid.uuid4(),
            organisation_id=version.organisation_id,
            version_id=version.id,
            passage_id=passage_id,
            text=text,
            kind=kind,
            origin=RuleOrigin.CLARIFIED,
            source_message_id=message.id,
            decision=Decision.UNDECIDED,
        )
        db.add(added)
        db.flush()
        proposed["notes"].append(str(added.id))

    for item in data.get("rules") or []:
        passage_id, bad = passage_for(str(item.get("passage") or ""))
        if bad:
            note(None, f"Proposed as a rule but not kept, because {bad}: {drafting.said(item)}")
            continue
        try:
            checked = drafting.check_item(item, vocab, ConfigKind(version.kind))
        except RuleRefused as refused:
            note(
                passage_id,
                "Proposed as a rule but not kept, because "
                + "; ".join(refused.reasons)
                + f": {drafting.said(item)}",
            )
            continue
        replaces = numbered.get(str(item.get("replaces") or "").strip())
        ordinal += 1
        rule = Rule(
            id=uuid.uuid4(),
            organisation_id=version.organisation_id,
            version_id=version.id,
            passage_id=passage_id,
            ordinal=ordinal,
            name=checked.name,
            rule_set=checked.rule_set,
            applies_to=checked.applies_to,
            line=checked.line,
            conditions=checked.conditions,
            outcome=checked.outcome,
            message=checked.message,
            points=checked.points,
            origin=RuleOrigin.CLARIFIED,
            source_message_id=message.id,
            decision=Decision.UNDECIDED,
            drafting={**stamp, **({"replaces": str(replaces.id)} if replaces else {})},
        )
        db.add(rule)
        db.flush()
        proposed["rules"].append(str(rule.id))

    for item in data.get("notes") or []:
        text = " ".join(str(item.get("text") or "").split())
        if not text:
            continue
        passage_id, bad = passage_for(str(item.get("passage") or ""))
        note(passage_id, text if not bad else f"Proposed as a note, but {bad}: {text}")

    # A playbook's "look for": what to read a submission's documents for (D4).
    for item in (data.get("look_fors") or []) if _playbook(version) else []:
        text = " ".join(str(item.get("text") or "").split())
        if not text:
            continue
        passage_id, bad = passage_for(str(item.get("passage") or ""))
        if bad:
            note(None, f"Proposed as a look for, but {bad}: {text}")
        else:
            note(passage_id, text, GuideNoteKind.LOOK_FOR)

    message.proposed = proposed
    db.flush()
    record(
        db,
        version,
        REPLIED,
        f"The assistant replied, proposing {len(proposed['rules'])} rules, "
        f"{len(proposed['notes'])} notes and {len(proposed['fields'])} fields",
        {"message_id": str(message.id), "answers": str(question.id), **proposed},
        model=model,
    )
    return message


# -- deciding a rule on a proposed field ----------------------------------------------------


def proposed_fields(db: Session, version: ConfigVersion) -> list[CustomField]:
    return list(
        db.scalars(
            select(CustomField)
            .where(
                CustomField.organisation_id == version.organisation_id,
                CustomField.proposed_in_version_id == version.id,
            )
            .order_by(CustomField.created_at)
        )
    )


def _tests(rule: Rule, field: CustomField) -> bool:
    return any(c.get("field") == added_key(field.key) for c in rule.conditions or [])


def confirm_with_fields(db: Session, user: User, rule: Rule) -> list[CustomField]:
    """Confirm a rule, and with it the fields proposed in this draft that it tests."""
    version = db.get_one(ConfigVersion, rule.version_id)
    versions.ensure_draft(version)
    activated = []
    for field in proposed_fields(db, version):
        if field.status == CustomFieldStatus.PROPOSED and _tests(rule, field):
            added_fields.change(
                db, user, field, label=field.label, choices=list(field.choices), activate=True
            )
            activated.append(field)
    versions.decide_rule(db, user, rule, Decision.CONFIRMED)
    return activated


def reject_field(db: Session, user: User, field: CustomField) -> list[Rule]:
    """Reject a field the model proposed: it is retired, and this draft's rules on it are
    rejected with it."""
    if field.status != CustomFieldStatus.PROPOSED or field.proposed_in_version_id is None:
        raise ChatRefused("Only a field still proposed can be rejected")
    version = db.get_one(ConfigVersion, field.proposed_in_version_id)
    versions.ensure_draft(version)
    field.status = CustomFieldStatus.RETIRED
    db.flush()
    activity.record(
        db,
        organisation_id=version.organisation_id,
        action="field.rejected",
        subject_type="custom_field",
        subject_id=field.id,
        summary=f"Rejected the proposed field {field.label!r} and the rules on it",
        user=user,
        details={"version_id": str(version.id)},
    )
    rejected = []
    for rule in _rules(db, version):
        if rule.decision != Decision.REJECTED and _tests(rule, field):
            versions.decide_rule(db, user, rule, Decision.REJECTED)
            rejected.append(rule)
    return rejected
