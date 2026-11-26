"""Rules drafted from the appetite guide's passages by a model (one task, through
`app.llm` only), each checked by the same check as a rule loaded from a file.

`request` asks the model; `read` turns its answer into checked rules, notes and the SIC
mapping, with no database; `store` writes them into the draft version, against the
version it is based on (`changes`). A drafted rule that fails the check is not stored
as a rule: it becomes a note saying why, so nothing the model said is lost or applied
unseen. The model never decides anything: every rule it drafts arrives undecided,
unless it is the same as a rule already confirmed in the current version.
"""

from __future__ import annotations

import copy
import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import llm
from app.enums import ConfigKind, CustomFieldStatus, Decision, GuideNoteKind, RuleOrigin
from app.guide import changes, prompts
from app.models import (
    ConfigVersion,
    CustomField,
    GuideNote,
    GuidePassage,
    IndustryType,
    Rule,
    SicMapping,
)
from app.rules.check import LIST_COMPARISONS, CheckedRule, RuleRefused, RuleSpec, check_rule
from app.rules.loader import industry_key
from app.rules.vocabulary import Vocabulary, added_key, vocabulary
from app.rules.wording import word_rule

MAX_OUTPUT_TOKENS = 64000


@dataclass
class DraftedRule:
    ref: str
    rule: CheckedRule


@dataclass
class DraftedNote:
    ref: str | None
    text: str
    # A rule the model drafted that the check refused, kept as a note saying why.
    refused: bool = False


@dataclass
class Draft:
    model: str
    prompt_version: str
    industries: dict[str, tuple[str, str]] = field(default_factory=dict)  # key: name, segment
    mapping: list[tuple[str, str | None, str]] = field(default_factory=list)
    rules: list[DraftedRule] = field(default_factory=list)
    notes: list[DraftedNote] = field(default_factory=list)
    # In a playbook: what only reading the documents can find, one sentence each (D4).
    look_fors: list[DraftedNote] = field(default_factory=list)
    # What was not taken from the answer, in words (a SIC code given twice, say).
    problems: list[str] = field(default_factory=list)


def references(passages: list[Any]) -> list[tuple[str, Any]]:
    """Each passage with the short name the model cites it by: P1, P2, ..."""
    return [(f"P{index}", passage) for index, passage in enumerate(passages, start=1)]


def added_fields_text(fields: list[CustomField]) -> str:
    return "\n".join(
        f"- {added_key(f.key)}: {f.label}. Type {f.type}; tested on "
        + (f"line ({f.line})" if f.scope == "line" and f.line else str(f.scope))
        + (f"; choices: {', '.join(f.choices)}" if f.choices else "")
        for f in fields
    )


def request(
    passages: list[Any],
    file_references: list[str],
    examples: list[str] | None = None,
    added: str = "",
    kind: ConfigKind = ConfigKind.APPETITE_RULES,
    industries: str = "",
    *,
    client: llm.ModelClient | None = None,
) -> llm.Reply:
    """Ask the model to draft the rules of a version of `kind` (the appetite rules or a
    playbook). The one place the request is put together: the upload asks the configured
    model, and a measurement may hand in its own `client` to ask the same thing of it.
    Raises `llm.ModelUnavailable` or `llm.ModelError`."""
    text = prompts.draft_text(references(passages), file_references, examples or [])
    client = client or llm.get_client()
    if kind == ConfigKind.PLAYBOOK:
        return client.structured(
            task=prompts.PLAYBOOK_DRAFT_TASK,
            prompt_version=prompts.PLAYBOOK_DRAFT_VERSION,
            system=prompts.playbook_draft_system(industries, added),
            parts=[llm.Part.of_text(text)],
            schema=prompts.PLAYBOOK_DRAFT_SCHEMA,
            max_tokens=MAX_OUTPUT_TOKENS,
        )
    return client.structured(
        task=prompts.DRAFT_TASK,
        prompt_version=prompts.DRAFT_VERSION,
        system=prompts.draft_system(added),
        parts=[llm.Part.of_text(text)],
        schema=prompts.DRAFT_SCHEMA,
        max_tokens=MAX_OUTPUT_TOKENS,
    )


def prompt_version(kind: ConfigKind) -> str:
    return prompts.PLAYBOOK_DRAFT_VERSION if kind == ConfigKind.PLAYBOOK else prompts.DRAFT_VERSION


def industry_names(vocab: Vocabulary) -> str:
    """The industry types a playbook's rules may name, for its prompts."""
    return "; ".join(sorted(i.name for i in (vocab.industries or {}).values()))


def _code(raw: str) -> str | None:
    text = re.sub(r"\s", "", raw or "")
    if text.isdigit() and 1 <= len(text) <= 4:
        return text.zfill(4)
    return None


def _said(rule: dict[str, Any]) -> str:
    """A refused rule as the model gave it, for the note that keeps it."""
    conditions = " and ".join(
        f"{c.get('field')} {str(c.get('is', '')).replace('_', ' ')} "
        + (", ".join(c.get("values") or []) if c.get("values") else str(c.get("value") or ""))
        for c in rule.get("conditions") or []
    ).strip()
    line = f" on {rule['line'].replace('_', ' ')}" if rule.get("line") else ""
    return (
        f"“{rule.get('name', '')}”: {rule.get('applies_to', '')}{line}"
        + (f", when {conditions}" if conditions else "")
        + f": {rule.get('outcome', '')}, “{rule.get('message', '')}”"
    )


def spec_of(item: dict[str, Any]) -> RuleSpec:
    """A rule as the model returned it, as a rule to check."""
    conditions = []
    for c in item.get("conditions") or []:
        comparison = str(c.get("is") or "")
        if comparison == "is_missing":
            value: Any = None
        elif comparison in LIST_COMPARISONS:
            value = list(c.get("values") or []) or c.get("value")
        else:
            value = c.get("value")
        conditions.append((str(c.get("field") or ""), comparison, value))
    return RuleSpec(
        name=str(item.get("name") or ""),
        rule_set=str(item.get("rule_set") or ""),
        applies_to=str(item.get("applies_to") or ""),
        line=str(item.get("line") or "") or None,
        conditions=conditions,
        outcome=str(item.get("outcome") or ""),
        message=str(item.get("message") or ""),
    )


def check_item(
    item: dict[str, Any], vocab: Vocabulary, kind: ConfigKind = ConfigKind.APPETITE_RULES
) -> CheckedRule:
    """Check a rule the model returned, as a loaded one is checked: a playbook's rule
    returns a flag or a comment only. Raises `RuleRefused`."""
    return check_rule(vocab, kind, spec_of(item))


def said(item: dict[str, Any]) -> str:
    return _said(item)


def read(
    data: dict[str, Any],
    refs: set[str],
    base: Vocabulary,
    model: str,
    kind: ConfigKind = ConfigKind.APPETITE_RULES,
) -> Draft:
    """The model's answer as checked rules, notes and the mapping (for a playbook, rules,
    look fors and notes, against the current appetite guide's industry types). No
    database."""
    draft = Draft(model=model, prompt_version=prompt_version(kind))
    if kind == ConfigKind.PLAYBOOK:
        _rules_and_notes(draft, data, refs, base, kind)
        for item in data.get("look_fors") or []:
            ref = str(item.get("passage") or "").strip()
            text = " ".join(str(item.get("text") or "").split())
            if not text:
                continue
            if ref in refs:
                draft.look_fors.append(DraftedNote(ref, text))
            else:
                draft.notes.append(
                    DraftedNote(
                        None,
                        f"Drafted as a look for but cites {ref or 'no passage'}, which is not "
                        f"a passage of the playbook: {text}",
                        refused=True,
                    )
                )
        return draft
    by_name: dict[str, str] = {}
    for item in data.get("industry_types") or []:
        name = " ".join(str(item.get("name") or "").split())
        segment = " ".join(str(item.get("segment") or "").split())
        key = industry_key(name)
        if not key:
            continue
        if not segment:
            draft.problems.append(f"The industry type {name!r} was given without its segment")
            continue
        known = draft.industries.get(key)
        if known is not None and known != (name, segment):
            draft.problems.append(f"The industry type {name!r} was given twice, differently")
            continue
        draft.industries[key] = (name, segment)
        by_name[name.casefold()] = key
        by_name[key] = key

    seen: set[str] = set()
    for item in data.get("sic_codes") or []:
        raw = str(item.get("sic_code") or "")
        code = _code(raw)
        named = " ".join(str(item.get("industry_type") or "").split())
        industry = by_name.get(named.casefold()) or by_name.get(industry_key(named))
        if code is None:
            draft.problems.append(f"{raw!r} is not a SIC code")
        elif code in seen:
            draft.problems.append(f"SIC code {code} was given twice")
        elif industry is None:
            draft.problems.append(f"SIC code {code} names {named!r}, which is not listed")
        else:
            seen.add(code)
            description = " ".join(str(item.get("description") or "").split()) or None
            draft.mapping.append((code, description, industry))

    vocab = copy.copy(base)
    vocab.industries = {
        key: IndustryType(key=key, name=name, segment=segment)
        for key, (name, segment) in draft.industries.items()
    }
    _rules_and_notes(draft, data, refs, vocab, kind)
    return draft


def _rules_and_notes(
    draft: Draft, data: dict[str, Any], refs: set[str], vocab: Vocabulary, kind: ConfigKind
) -> None:
    for item in data.get("rules") or []:
        ref = str(item.get("passage") or "").strip()
        if ref not in refs:
            draft.notes.append(
                DraftedNote(
                    None,
                    f"Drafted as a rule but not kept, because it cites {ref or 'no passage'}, "
                    f"which is not a passage of the guide: {_said(item)}",
                    refused=True,
                )
            )
            continue
        try:
            checked = check_item(item, vocab, kind)
        except RuleRefused as refused:
            draft.notes.append(
                DraftedNote(
                    ref,
                    "Drafted as a rule but not kept, because "
                    + "; ".join(refused.reasons)
                    + f": {_said(item)}",
                    refused=True,
                )
            )
            continue
        draft.rules.append(DraftedRule(ref, checked))

    for item in data.get("notes") or []:
        ref = str(item.get("passage") or "").strip()
        text = " ".join(str(item.get("text") or "").split())
        if not text:
            continue
        if ref in refs:
            draft.notes.append(DraftedNote(ref, text))
        else:
            draft.notes.append(
                DraftedNote(
                    None,
                    f"Drafted as a note but cites {ref or 'no passage'}, which is not a passage "
                    f"of the guide: {text}",
                    refused=True,
                )
            )


def examples(db: Session, version: ConfigVersion) -> list[str]:
    """The base version's confirmed rules, one line each, for how rules are named."""
    rules = changes.base_rules(db, version)
    if not rules:
        return []
    base = db.get_one(ConfigVersion, version.based_on_version_id)
    vocab = vocabulary(db, version.organisation_id, base)
    passages = {
        p.id: p for p in db.scalars(select(GuidePassage).where(GuidePassage.version_id == base.id))
    }
    out = []
    for rule in rules:
        passage = passages.get(rule.passage_id) if rule.passage_id else None
        cited = f" [{passage.locator or passage.text[:60]}]" if passage else ""
        out.append(
            f"- “{rule.name}” in “{rule.rule_set}”{cited}: applies_to {rule.applies_to}"
            + (f", line {rule.line}" if rule.line else "")
            + f"; outcome {rule.outcome}; message “{rule.message}”. In words: "
            + word_rule(vocab, rule)
        )
    return out


def store(
    db: Session, version: ConfigVersion, draft: Draft, passage_ids: dict[str, uuid.UUID]
) -> dict[str, int]:
    """Write a draft into the draft version: its industry types and SIC codes, its rules
    (carried, changed or new against the base version) and its notes. Returns counts."""
    organisation_id = version.organisation_id
    for key, (name, segment) in draft.industries.items():
        db.add(
            IndustryType(
                organisation_id=organisation_id,
                version_id=version.id,
                key=key,
                name=name,
                segment=segment,
            )
        )
    for code, description, key in draft.mapping:
        db.add(
            SicMapping(
                organisation_id=organisation_id,
                version_id=version.id,
                sic_code=code,
                description=description,
                industry_type_key=key,
            )
        )
    db.flush()

    base = changes.load_base(db, version)
    counts = {"rules": 0, "carried": 0, "changed": 0, "new": 0, "notes": 0, "refused": 0}
    ordinal = db.scalar(select(func.max(Rule.ordinal)).where(Rule.version_id == version.id)) or 0
    drafting = {"model": draft.model, "prompt_version": draft.prompt_version}
    for drafted in draft.rules:
        checked = drafted.rule
        ordinal += 1
        same = base.same(
            changes.fingerprint(
                checked.applies_to,
                checked.line,
                checked.conditions,
                checked.outcome,
                checked.points,
                checked.message,
            )
        )
        rule = Rule(
            id=uuid.uuid4(),
            organisation_id=organisation_id,
            version_id=version.id,
            passage_id=passage_ids[drafted.ref],
            ordinal=ordinal,
            name=checked.name,
            rule_set=checked.rule_set,
            applies_to=checked.applies_to,
            line=checked.line,
            conditions=checked.conditions,
            outcome=checked.outcome,
            message=checked.message,
            points=checked.points,
            origin=RuleOrigin.DRAFTED,
            decision=Decision.UNDECIDED,
            drafting={**drafting, "change": "new"},
        )
        if same is not None:
            # Unchanged from the current version, where it was confirmed: carried as it is.
            base.take(same)
            rule.name, rule.rule_set = same.name, same.rule_set
            rule.message = same.message
            rule.origin = RuleOrigin.CARRIED
            rule.carried_from_rule_id = same.id
            rule.decision = Decision.CONFIRMED
            rule.decided_by_user_id = same.decided_by_user_id
            rule.decided_at = same.decided_at or datetime.now(UTC)
            rule.drafting = {**drafting, "change": "carried"}
            counts["carried"] += 1
        else:
            like = base.like(changes.slot(checked.applies_to, checked.line, checked.conditions))
            if like is not None:
                base.take(like)
                rule.drafting = {**drafting, "change": "changed", "was_rule_id": str(like.id)}
                counts["changed"] += 1
            else:
                counts["new"] += 1
        db.add(rule)
        counts["rules"] += 1

    counts["look_fors"] = 0
    kinds = [(n, GuideNoteKind.NOTE) for n in draft.notes] + [
        (n, GuideNoteKind.LOOK_FOR) for n in draft.look_fors
    ]
    for note, note_kind in kinds:
        cell = db.get(GuidePassage, passage_ids[note.ref]) if note.ref in passage_ids else None
        same_note = (
            None
            if note.refused
            else base.same_note(note.text, note_kind, cell.locator if cell else None)
        )
        db.add(
            GuideNote(
                organisation_id=organisation_id,
                version_id=version.id,
                passage_id=passage_ids.get(note.ref) if note.ref else None,
                text=note.text,
                kind=note_kind,
                # A carried "look for" keeps the colour the configuration owner gave it:
                # empty reads as red, so dropping it would turn a green one red unasked.
                colour=same_note.colour if same_note else None,
                origin=RuleOrigin.CARRIED if same_note else RuleOrigin.DRAFTED,
                decision=Decision.CONFIRMED if same_note else Decision.UNDECIDED,
                decided_by_user_id=same_note.decided_by_user_id if same_note else None,
                decided_at=(same_note.decided_at or datetime.now(UTC)) if same_note else None,
            )
        )
        counts["look_fors" if note_kind == GuideNoteKind.LOOK_FOR else "notes"] += 1
        counts["refused"] += int(note.refused)
    db.flush()
    return counts


def base_vocabulary(db: Session, version: ConfigVersion) -> Vocabulary:
    """The words a draft's rules may use before its own industry types are stored."""
    return vocabulary(db, version.organisation_id, version)


def added_for_prompt(db: Session, version: ConfigVersion) -> str:
    fields = db.scalars(
        select(CustomField).where(
            CustomField.organisation_id == version.organisation_id,
            CustomField.status == CustomFieldStatus.ACTIVE,
        )
    ).all()
    return added_fields_text(list(fields))
