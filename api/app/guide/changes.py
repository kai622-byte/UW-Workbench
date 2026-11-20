"""A draft of the appetite rules against the version it is based on.

Two rules are the same rule when they test the same record and line, with the same
conditions, to the same outcome, points and message. A drafted rule the same as one in
the base version is `carried`: confirmed there, so already confirmed here. One that tests
the same record, line and conditions to another end is `changed`; anything else is
`new`. A rule of the base version that the draft has no counterpart for is `removed`.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import activity
from app.enums import Decision, GuideNoteKind, RuleOrigin
from app.models import (
    ConfigVersion,
    GuideNote,
    GuidePassage,
    IndustryType,
    Rule,
    SicMapping,
    User,
)

Change = Literal["new", "changed", "carried"]


def _conditions(conditions: list[dict[str, Any]]) -> str:
    ordered = sorted(
        conditions, key=lambda c: (c["field"], c["is"], json.dumps(c.get("value"), default=str))
    )
    return json.dumps(
        [
            {
                "field": c["field"],
                "is": c["is"],
                "value": sorted(c["value"], key=str)
                if isinstance(c.get("value"), list)
                else c.get("value"),
            }
            for c in ordered
        ],
        sort_keys=True,
        default=str,
    )


def slot(applies_to: Any, line: Any, conditions: list[dict[str, Any]]) -> tuple[str, ...]:
    """What a rule tests: its record, its line and its conditions."""
    return (str(applies_to), str(line or ""), _conditions(conditions))


def fingerprint(
    applies_to: Any,
    line: Any,
    conditions: list[dict[str, Any]],
    outcome: Any,
    points: Decimal | None,
    message: str,
    endorsement_id: uuid.UUID | None = None,
) -> tuple[str, ...]:
    """Everything that makes a rule the rule it is (its name and set are labels)."""
    return (
        *slot(applies_to, line, conditions),
        str(outcome),
        "" if points is None else str(Decimal(points).normalize()),
        " ".join(message.split()).casefold(),
        str(endorsement_id or ""),
    )


def rule_fingerprint(rule: Rule) -> tuple[str, ...]:
    return fingerprint(
        rule.applies_to,
        rule.line,
        list(rule.conditions or []),
        rule.outcome,
        rule.points,
        rule.message,
        rule.endorsement_id,
    )


def rule_slot(rule: Rule) -> tuple[str, ...]:
    return slot(rule.applies_to, rule.line, list(rule.conditions or []))


@dataclass
class Base:
    """The confirmed rules and notes of the version a draft is based on, to match against.
    Each is matched at most once."""

    by_fingerprint: dict[tuple[str, ...], list[Rule]] = field(default_factory=dict)
    by_slot: dict[tuple[str, ...], list[Rule]] = field(default_factory=dict)
    notes: dict[str, list[GuideNote]] = field(default_factory=dict)

    def take(self, rule: Rule) -> None:
        for index in (self.by_fingerprint, self.by_slot):
            for rules in index.values():
                if rule in rules:
                    rules.remove(rule)

    def same(self, key: tuple[str, ...]) -> Rule | None:
        found = self.by_fingerprint.get(key)
        return found[0] if found else None

    def like(self, key: tuple[str, ...]) -> Rule | None:
        found = self.by_slot.get(key)
        return found[0] if found else None

    def same_note(
        self, text: str, kind: GuideNoteKind = GuideNoteKind.NOTE, locator: str | None = None
    ) -> GuideNote | None:
        found = self.notes.get(note_key(text, kind, locator))
        return found.pop(0) if found else None


def note_key(text: str, kind: GuideNoteKind | str, locator: str | None = None) -> str:
    """A note, or a playbook's "look for", the same however it is spaced or cased. A "look
    for" is about the industry type and line of its cell, so it is the same only in the
    same cell."""
    where = f"{locator}:" if kind == GuideNoteKind.LOOK_FOR else ""
    return f"{kind}:{where}" + " ".join(text.split()).casefold()


def base_rules(db: Session, version: ConfigVersion) -> list[Rule]:
    if version.based_on_version_id is None:
        return []
    return list(
        db.scalars(
            select(Rule)
            .where(
                Rule.organisation_id == version.organisation_id,
                Rule.version_id == version.based_on_version_id,
                Rule.decision == Decision.CONFIRMED,
            )
            .order_by(Rule.ordinal)
        )
    )


def load_base(db: Session, version: ConfigVersion) -> Base:
    base = Base()
    for rule in base_rules(db, version):
        base.by_fingerprint.setdefault(rule_fingerprint(rule), []).append(rule)
        base.by_slot.setdefault(rule_slot(rule), []).append(rule)
    if version.based_on_version_id is not None:
        for note in db.scalars(
            select(GuideNote).where(
                GuideNote.organisation_id == version.organisation_id,
                GuideNote.version_id == version.based_on_version_id,
                GuideNote.decision == Decision.CONFIRMED,
            )
        ):
            passage = db.get(GuidePassage, note.passage_id) if note.passage_id else None
            locator = passage.locator if passage else None
            base.notes.setdefault(note_key(note.text, note.kind, locator), []).append(note)
    return base


def removed(db: Session, version: ConfigVersion) -> list[Rule]:
    """The base version's confirmed rules this draft has nothing for: no rule the same,
    carried from it, or testing the same thing."""
    rules = db.scalars(
        select(Rule).where(
            Rule.organisation_id == version.organisation_id, Rule.version_id == version.id
        )
    ).all()
    carried = {r.carried_from_rule_id for r in rules if r.carried_from_rule_id}
    fingerprints = {rule_fingerprint(r) for r in rules}
    slots = {rule_slot(r) for r in rules}
    return [
        r
        for r in base_rules(db, version)
        if r.id not in carried
        and rule_fingerprint(r) not in fingerprints
        and rule_slot(r) not in slots
    ]


@dataclass
class CodeChange:
    sic_code: str
    change: Literal["new", "changed", "removed"]
    description: str | None
    was: str | None  # the industry type's name before
    now: str | None


def mapping_changes(db: Session, version: ConfigVersion) -> list[CodeChange]:
    """SIC codes added, gone, or changed against the base: another industry type, another
    description, or their industry type named or grouped differently."""

    def read(version_id: uuid.UUID | None) -> dict[str, tuple[str, str | None]]:
        """Each code as it reads: its industry type (name, segment) and its description."""
        if version_id is None:
            return {}
        industries = {
            i.key: f"{i.name} ({i.segment})"
            for i in db.scalars(
                select(IndustryType).where(
                    IndustryType.organisation_id == version.organisation_id,
                    IndustryType.version_id == version_id,
                )
            )
        }
        return {
            m.sic_code: (industries.get(m.industry_type_key, m.industry_type_key), m.description)
            for m in db.scalars(
                select(SicMapping).where(
                    SicMapping.organisation_id == version.organisation_id,
                    SicMapping.version_id == version_id,
                )
            )
        }

    if version.based_on_version_id is None:
        return []
    now = read(version.id)
    before = read(version.based_on_version_id)
    out: list[CodeChange] = []
    for code in sorted(set(now) | set(before)):
        new, old = now.get(code), before.get(code)
        if new and not old:
            out.append(CodeChange(code, "new", new[1], None, new[0]))
        elif old and not new:
            out.append(CodeChange(code, "removed", old[1], old[0], None))
        elif new and old:
            # A description the new guide does not give is not stated, not changed.
            described = new[1] is not None and new[1] != old[1]
            if new[0] == old[0] and not described:
                continue
            description = f"{old[1] or 'none'} → {new[1]}" if described else (new[1] or old[1])
            out.append(CodeChange(code, "changed", description, old[0], new[0]))
    return out


def keep(db: Session, user: User, version: ConfigVersion, old: Rule) -> Rule:
    """Keep a rule of the base version that the new guide no longer has, unchanged: a
    confirmed copy in the draft, on the passage at the same place in the new guide."""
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
    return rule
