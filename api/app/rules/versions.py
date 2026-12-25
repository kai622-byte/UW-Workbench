"""Versions of the rules and what a draft's owner does with them (contract 4.2, P17).

A draft's rules are added, edited or removed by hand, and decided one at a time or all
at once. Submitting is refused while any rule, note or uncovered passage is undecided
(`blockers`); submitting, approving and returning are `app.approval`'s.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import activity
from app.enums import (
    ConfigKind,
    CustomFieldStatus,
    Decision,
    FlagColour,
    GuideNoteKind,
    PassageDisposition,
    RuleOrigin,
    RuleOutcome,
    RuleResultKind,
    VersionStatus,
)
from app.models import (
    ConfigVersion,
    Endorsement,
    GuideNote,
    GuidePassage,
    Rule,
    RuleEvaluation,
    RuleResult,
    User,
)
from app.rules.check import CheckedRule, RuleRefused, RuleSpec, check_rule
from app.rules.vocabulary import Vocabulary, vocabulary

RULE_KINDS = (ConfigKind.APPETITE_RULES, ConfigKind.ENDORSEMENT_RULES)


class NotADraft(ValueError):
    """Only a draft can be changed."""


def ensure_draft(version: ConfigVersion) -> None:
    if version.status != VersionStatus.DRAFT:
        raise NotADraft(f"Version {version.number} is {version.status}; only a draft changes")


def lock_draft(db: Session, version: ConfigVersion) -> None:
    """Hold the version until the transaction ends, read its status again and refuse
    unless it is still a draft. What is not yet saved is flushed first, so that reading
    it again keeps it."""
    db.flush()
    db.refresh(version, with_for_update=True)
    ensure_draft(version)


def _log(
    db: Session,
    user: User,
    action: str,
    subject_type: str,
    subject_id: uuid.UUID,
    summary: str,
    details: dict[str, Any] | None = None,
) -> None:
    db.flush()
    activity.record(
        db,
        organisation_id=user.organisation_id,
        action=action,
        subject_type=subject_type,
        subject_id=subject_id,
        summary=summary,
        user=user,
        details=details,
    )


def _checked(db: Session, version: ConfigVersion, spec: RuleSpec) -> tuple[CheckedRule, Vocabulary]:
    vocab = vocabulary(db, version.organisation_id, version)
    return check_rule(vocab, ConfigKind(version.kind), spec), vocab


def _endorsement(vocab: Vocabulary, rule: CheckedRule) -> uuid.UUID | None:
    if rule.endorsement_code is None:
        return None
    found: Endorsement | None = vocab.endorsements.get(rule.endorsement_code)
    if found is None:
        raise RuleRefused([f"no endorsement numbered {rule.endorsement_code}"])
    return found.id


def _passage(db: Session, version: ConfigVersion, passage_id: uuid.UUID | None) -> None:
    if passage_id is None:
        return
    passage = db.get(GuidePassage, passage_id)
    if passage is None or passage.version_id != version.id:
        raise RuleRefused(["that passage is not in this version"])


_FLAG_COLOURS = {RuleOutcome.FLAG: FlagColour.RED, RuleOutcome.PREFER: FlagColour.GREEN}


def colour_clash(
    db: Session,
    version: ConfigVersion,
    passage_id: uuid.UUID | None,
    colour: FlagColour | None,
    *,
    rule_id: uuid.UUID | None = None,
    note_id: uuid.UUID | None = None,
) -> str | None:
    """Why `colour` cannot go on a playbook passage that another of its rules or "look
    for" passages already gives the other colour (depth contract T13), or None."""
    if passage_id is None or colour is None or version.kind != ConfigKind.PLAYBOOK:
        return None
    held: set[FlagColour] = set()
    for rule in db.scalars(
        select(Rule).where(
            Rule.version_id == version.id,
            Rule.passage_id == passage_id,
            Rule.decision != Decision.REJECTED,
        )
    ):
        found = _FLAG_COLOURS.get(RuleOutcome(rule.outcome))
        if rule.id != rule_id and found is not None:
            held.add(found)
    for note in db.scalars(
        select(GuideNote).where(
            GuideNote.version_id == version.id,
            GuideNote.passage_id == passage_id,
            GuideNote.kind == GuideNoteKind.LOOK_FOR,
            GuideNote.decision != Decision.REJECTED,
        )
    ):
        if note.id != note_id:
            held.add(note.colour or FlagColour.RED)
    other = held - {colour}
    if not other:
        return None
    return f"its passage already raises a {other.pop().value} flag: a passage has one colour"


def rule_colour(outcome: RuleOutcome | str) -> FlagColour | None:
    return _FLAG_COLOURS.get(RuleOutcome(outcome))


def add_rule(
    db: Session,
    user: User,
    version: ConfigVersion,
    spec: RuleSpec,
    passage_id: uuid.UUID | None = None,
) -> Rule:
    """A rule written by hand in a draft: `manual` and undecided, checked like a loaded
    one. Raises `RuleRefused` or `NotADraft`."""
    lock_draft(db, version)
    checked, vocab = _checked(db, version, spec)
    _passage(db, version, passage_id)
    clash = colour_clash(db, version, passage_id, rule_colour(checked.outcome))
    if clash:
        raise RuleRefused([clash])
    ordinal = (
        db.scalar(select(func.max(Rule.ordinal)).where(Rule.version_id == version.id)) or 0
    ) + 1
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
        endorsement_id=_endorsement(vocab, checked),
        origin=RuleOrigin.MANUAL,
        decision=Decision.UNDECIDED,
    )
    db.add(rule)
    _log(
        db,
        user,
        "rule.added",
        "rule",
        rule.id,
        f"Added the rule {rule.name!r} by hand",
        {"version_id": str(version.id)},
    )
    return rule


def edit_rule(
    db: Session, user: User, rule: Rule, spec: RuleSpec, passage_id: uuid.UUID | None = None
) -> Rule:
    """Change a draft's rule. It is undecided again, and marked edited."""
    version = db.get_one(ConfigVersion, rule.version_id)
    lock_draft(db, version)
    checked, vocab = _checked(db, version, spec)
    _passage(db, version, passage_id)
    clash = colour_clash(db, version, passage_id, rule_colour(checked.outcome), rule_id=rule.id)
    if clash:
        raise RuleRefused([clash])
    before = _snapshot(rule)
    rule.name = checked.name
    rule.rule_set = checked.rule_set
    rule.applies_to = checked.applies_to
    rule.line = checked.line
    rule.conditions = checked.conditions
    rule.outcome = checked.outcome
    rule.message = checked.message
    rule.endorsement_id = _endorsement(vocab, checked)
    rule.passage_id = passage_id
    if _snapshot(rule) != before:
        rule.edited = True
        rule.decision = Decision.UNDECIDED
        rule.decided_by_user_id = None
        rule.decided_at = None
        if rule.origin == RuleOrigin.CARRIED:
            rule.origin = RuleOrigin.MANUAL
    _log(
        db,
        user,
        "rule.edited",
        "rule",
        rule.id,
        f"Edited the rule {rule.name!r}",
        {"before": before, "after": _snapshot(rule)},
    )
    return rule


def _snapshot(rule: Rule) -> dict[str, Any]:
    return {
        "name": rule.name,
        "rule_set": rule.rule_set,
        "applies_to": str(rule.applies_to),
        "line": str(rule.line) if rule.line else None,
        "conditions": rule.conditions,
        "outcome": str(rule.outcome),
        "message": rule.message,
        "points": str(rule.points) if rule.points is not None else None,
        "endorsement_id": str(rule.endorsement_id) if rule.endorsement_id else None,
        "passage_id": str(rule.passage_id) if rule.passage_id else None,
    }


def remove_rule(db: Session, user: User, rule: Rule) -> None:
    version = db.get_one(ConfigVersion, rule.version_id)
    lock_draft(db, version)
    _log(
        db,
        user,
        "rule.removed",
        "rule",
        rule.id,
        f"Removed the rule {rule.name!r}",
        {"version_id": str(version.id), "rule": _snapshot(rule)},
    )
    db.delete(rule)
    db.flush()


def _decide(target: Rule | GuideNote, user: User, decision: Decision) -> None:
    target.decision = decision
    if decision == Decision.UNDECIDED:
        target.decided_by_user_id = None
        target.decided_at = None
    else:
        target.decided_by_user_id = user.id
        target.decided_at = datetime.now(UTC)


def decide_rule(db: Session, user: User, rule: Rule, decision: Decision) -> Rule:
    """Decide a rule of a draft. Confirming one that would give its passage a second
    colour of flag is refused (depth contract T13)."""
    version = db.get_one(ConfigVersion, rule.version_id)
    lock_draft(db, version)
    if decision == Decision.CONFIRMED:
        clash = colour_clash(
            db, version, rule.passage_id, rule_colour(rule.outcome), rule_id=rule.id
        )
        if clash:
            raise RuleRefused([clash])
    _decide(rule, user, decision)
    _log(db, user, "rule.decided", "rule", rule.id, f"{_said(decision)} the rule {rule.name!r}")
    return rule


class NotALookFor(ValueError):
    """Only a playbook's "look for" takes a colour, and only one its passage allows."""


def decide_note(
    db: Session,
    user: User,
    note: GuideNote,
    decision: Decision,
    colour: FlagColour | None = None,
) -> GuideNote:
    """Decide a note of a draft, and give a "look for" the colour of the flag it raises
    (depth contract T13): the configuration owner's choice, never a model's. A colour
    changed alone is logged as that, and leaves the decision and who made it as they
    were."""
    version = db.get_one(ConfigVersion, note.version_id)
    lock_draft(db, version)
    if colour is not None and note.kind != GuideNoteKind.LOOK_FOR:
        raise NotALookFor('Only a "look for" takes a colour')
    recoloured = colour is not None and (note.colour or FlagColour.RED) != colour
    if colour is not None and recoloured:
        clash = colour_clash(db, version, note.passage_id, colour, note_id=note.id)
        if clash:
            raise NotALookFor(f"This look for cannot be {colour.value}: {clash}")
        note.colour = colour
        _log(
            db,
            user,
            "note.coloured",
            "guide_note",
            note.id,
            f"Gave a look for the colour {colour.value}",
            {"colour": colour.value},
        )
    if recoloured and decision == note.decision:
        return note
    if decision == Decision.CONFIRMED and note.kind == GuideNoteKind.LOOK_FOR:
        clash = colour_clash(
            db, version, note.passage_id, note.colour or FlagColour.RED, note_id=note.id
        )
        if clash:
            raise NotALookFor(f"This look for cannot be confirmed: {clash}")
    _decide(note, user, decision)
    _log(db, user, "note.decided", "guide_note", note.id, f"{_said(decision)} a note")
    return note


def decide_all(db: Session, user: User, version: ConfigVersion, decision: Decision) -> int:
    """Decide every undecided rule and note of a draft at once. Returns how many."""
    lock_draft(db, version)
    targets: list[Rule | GuideNote] = [
        *db.scalars(
            select(Rule).where(Rule.version_id == version.id, Rule.decision == Decision.UNDECIDED)
        ),
        *db.scalars(
            select(GuideNote).where(
                GuideNote.version_id == version.id, GuideNote.decision == Decision.UNDECIDED
            )
        ),
    ]
    for target in targets:
        _decide(target, user, decision)
    _log(
        db,
        user,
        "rules.decided",
        "config_version",
        version.id,
        f"{_said(decision)} {len(targets)} undecided rules and notes of version {version.number}",
        {"count": len(targets)},
    )
    return len(targets)


def _said(decision: Decision) -> str:
    return {"confirmed": "Confirmed", "rejected": "Rejected", "undecided": "Reopened"}[decision]


def discard(db: Session, user: User, version: ConfigVersion) -> None:
    lock_draft(db, version)
    version.status = VersionStatus.DISCARDED
    _log(
        db,
        user,
        "config.discarded",
        "config_version",
        version.id,
        f"Discarded draft {version.number}",
    )


def _passages_of_two_colours(rules: Any, notes: Any) -> int:
    """How many passages the active rules and "look for" passages give two colours."""
    colours: dict[uuid.UUID, set[FlagColour]] = {}
    for rule in rules:
        found = rule_colour(rule.outcome)
        if rule.decision != Decision.REJECTED and rule.passage_id and found is not None:
            colours.setdefault(rule.passage_id, set()).add(found)
    for note in notes:
        if (
            note.kind == GuideNoteKind.LOOK_FOR
            and note.decision != Decision.REJECTED
            and note.passage_id
        ):
            colours.setdefault(note.passage_id, set()).add(note.colour or FlagColour.RED)
    return sum(1 for held in colours.values() if len(held) > 1)


def blockers(db: Session, version: ConfigVersion) -> list[str]:
    """Why a draft of rules cannot be submitted yet, in words; empty when it can."""
    reasons: list[str] = []
    rules = db.scalars(select(Rule).where(Rule.version_id == version.id)).all()
    undecided = sum(1 for r in rules if r.decision == Decision.UNDECIDED)
    if undecided:
        reasons.append(f"{undecided} rules are undecided")
    notes = db.scalars(select(GuideNote).where(GuideNote.version_id == version.id)).all()
    # A playbook may hold only things to look for, which a model reads documents for (D4).
    look_fors = version.kind == ConfigKind.PLAYBOOK and any(
        n.kind == GuideNoteKind.LOOK_FOR and n.decision != Decision.REJECTED for n in notes
    )
    if not any(r.decision != Decision.REJECTED for r in rules) and not look_fors:
        reasons.append("it has no rule to apply")
    open_notes = sum(1 for n in notes if n.decision == Decision.UNDECIDED)
    if open_notes:
        reasons.append(f"{open_notes} notes are undecided")
    covered = {r.passage_id for r in rules if r.decision != Decision.REJECTED} | {
        n.passage_id for n in notes if n.decision != Decision.REJECTED
    }
    uncovered = db.scalar(
        select(func.count())
        .select_from(GuidePassage)
        .where(
            GuidePassage.version_id == version.id,
            GuidePassage.disposition == PassageDisposition.UNDECIDED,
            GuidePassage.id.not_in([p for p in covered if p is not None] or [uuid.UUID(int=0)]),
        )
    )
    if uncovered:
        reasons.append(f"{uncovered} passages are not covered and not marked as needing no rule")
    if version.kind == ConfigKind.PLAYBOOK:
        two = _passages_of_two_colours(rules, notes)
        if two:
            reasons.append(
                f"{two} passage{'' if two == 1 else 's'} would raise both a red and a green flag"
            )
    vocab = vocabulary(db, version.organisation_id, version)
    inactive = sorted(
        {
            vocab.fields[c["field"]].label
            for r in rules
            if r.decision != Decision.REJECTED
            for c in r.conditions
            if c["field"] in vocab.added
            and vocab.added[c["field"]].status != CustomFieldStatus.ACTIVE
        }
    )
    if inactive:
        reasons.append(f"rules test fields that are not active yet: {', '.join(inactive)}")
    return reasons


def fired_counts(db: Session, version: ConfigVersion) -> dict[uuid.UUID, int]:
    """For each rule of `version`, how many submissions it fired on in their current run."""
    rows = db.execute(
        select(RuleResult.rule_id, func.count(func.distinct(RuleEvaluation.submission_id)))
        .join(RuleEvaluation, RuleEvaluation.id == RuleResult.evaluation_id)
        .where(
            RuleEvaluation.version_id == version.id,
            RuleEvaluation.is_current.is_(True),
            RuleResult.result == RuleResultKind.FIRED,
        )
        .group_by(RuleResult.rule_id)
    ).all()
    return {rule_id: count for rule_id, count in rows}  # noqa: C416


def spec_from(body: Any) -> RuleSpec:
    """A `RuleIn` as a rule to check."""
    return RuleSpec(
        name=body.name,
        rule_set=body.rule_set,
        applies_to=body.applies_to.value if hasattr(body.applies_to, "value") else body.applies_to,
        line=body.line.value if body.line is not None else None,
        conditions=[(c.field, c.is_, c.value) for c in body.conditions],
        outcome=body.outcome.value if hasattr(body.outcome, "value") else body.outcome,
        message=body.message,
        points=body.points,
        endorsement_code=body.endorsement_code,
    )
