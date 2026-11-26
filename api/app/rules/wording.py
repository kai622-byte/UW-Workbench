"""A rule in plain words, written by code from the rule itself (contract section 5).

Used wherever a rule is shown. A model never words a rule a person confirms. An appetite
rule's outcome is the tier it gives, in the appetite guide's own words (Preferred,
Considered, N/A, Undesirable; depth contract T1), or a Note, and Decline suggested on the
submission; a playbook rule's is a red or a green flag (T13).
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from app.enums import ConfigKind, Line, RuleOutcome, RuleSubject
from app.money_words import dollars
from app.rules.catalogue import COMPARISON_WORDS, SUBJECT_LINE
from app.rules.values import LINE_LABELS, words
from app.rules.vocabulary import Vocabulary

# What an outcome is called on screen.
OUTCOME_WORDS: dict[RuleOutcome, str] = {
    RuleOutcome.PREFER: "Preferred",
    RuleOutcome.CONSIDER: "Considered",
    RuleOutcome.NA: "N/A",
    RuleOutcome.DECLINE: "Undesirable",
    RuleOutcome.FLAG: "Red flag",
    RuleOutcome.COMMENT: "Note",
    RuleOutcome.RECOMMEND: "Recommend",
}
PLAYBOOK_WORDS: dict[RuleOutcome, str] = {
    RuleOutcome.FLAG: "Red flag",
    RuleOutcome.PREFER: "Green flag",
    RuleOutcome.COMMENT: "Note",
}


def line_words(line: Line | str) -> str:
    return LINE_LABELS[Line(line).value].lower()


def outcome_label(
    outcome: RuleOutcome | str,
    applies_to: RuleSubject | str,
    kind: ConfigKind | str | None = None,
) -> str:
    """The outcome's word: a decline rule on the submission is "Decline suggested"; a
    playbook rule's is its flag's colour."""
    outcome = RuleOutcome(outcome)
    if kind is not None and ConfigKind(kind) == ConfigKind.PLAYBOOK and outcome in PLAYBOOK_WORDS:
        return PLAYBOOK_WORDS[outcome]
    if outcome == RuleOutcome.DECLINE and RuleSubject(applies_to) == RuleSubject.SUBMISSION:
        return "Decline suggested"
    return OUTCOME_WORDS[outcome]


def _label(text: str) -> str:
    """A field's label inside a sentence: lower case, unless it starts with an acronym."""
    if len(text) > 1 and text[1].isupper():
        return text
    return text[:1].lower() + text[1:]


def value_words(vocab: Vocabulary, field_key: str, value: Any) -> str:
    found = vocab.fields.get(field_key)
    kind = found.kind if found else "text"
    if value is None:
        return "nothing"
    if field_key == "industry_type":
        return vocab.industry_name(str(value)) or str(value)
    if field_key == "line" and str(value) in LINE_LABELS:
        return line_words(str(value))
    if kind == "money":
        return dollars(Decimal(str(value)))
    if kind == "number":
        # Without separators: a year built of 1950 reads as 1950.
        number = Decimal(str(value))
        return str(number.quantize(Decimal(1)) if number == number.to_integral_value() else number)
    if kind == "date":
        day = value if isinstance(value, date) else date.fromisoformat(str(value))
        return f"{day.day} {day:%B %Y}"
    if kind == "yes_no":
        return "yes" if value else "no"
    if kind == "choice" and found and found.choices:
        return words(str(value))
    return str(value)


def _join(items: list[str], last: str) -> str:
    if len(items) <= 1:
        return "".join(items)
    return f"{', '.join(items[:-1])} {last} {items[-1]}"


def condition_words(vocab: Vocabulary, condition: dict[str, Any]) -> str:
    key, comparison, value = condition["field"], condition["is"], condition.get("value")
    found = vocab.fields.get(key)
    label = f"the {_label(found.label)}" if found else key
    said = dict(COMPARISON_WORDS).get(comparison, comparison)
    if comparison == "is_missing":
        return f"{label} {said}"
    if comparison in ("is_one_of", "is_not_one_of"):
        items = [value_words(vocab, key, v) for v in (value or [])]
        return f"{label} {said} {_join(items, 'or')}"
    return f"{label} {said} {value_words(vocab, key, value)}"


def scope_words(applies_to: RuleSubject | str, line: Line | str | None) -> str:
    """Where a rule looks, as the start of its sentence ("On general liability")."""
    subject = RuleSubject(applies_to)
    if subject == RuleSubject.SUBMISSION:
        return ""
    if subject == RuleSubject.LINE:
        return f"On {line_words(line)}" if line else "On every requested line"
    if subject == RuleSubject.CLAIM:
        return f"On any {line_words(line)} claim" if line else "On any claim"
    if subject == RuleSubject.NAMED_INSURED:
        return "On any named insured"
    on = {
        RuleSubject.VEHICLE_GROUP: "On any group of vehicles",
        RuleSubject.VEHICLE: "On any vehicle on the list",
        RuleSubject.EXPOSURE: "On any exposure",
        RuleSubject.LOCATION: "At any location",
        RuleSubject.BUILDING: "On any building",
        RuleSubject.UNDERLYING_POLICY: "On any underlying policy",
    }[subject]
    return f"{on} ({line_words(line or SUBJECT_LINE[subject])})"


def then_words(
    vocab: Vocabulary,
    outcome: RuleOutcome | str,
    applies_to: RuleSubject | str,
    message: str,
    endorsement_id: Any = None,
    endorsement_code: str | None = None,
    kind: ConfigKind | str | None = None,
) -> str:
    outcome = RuleOutcome(outcome)
    subject = RuleSubject(applies_to)
    if (
        kind is not None
        and ConfigKind(kind) == ConfigKind.PLAYBOOK
        and outcome != RuleOutcome.COMMENT
    ):
        return outcome_label(outcome, applies_to, kind)
    if outcome == RuleOutcome.DECLINE:
        if subject == RuleSubject.SUBMISSION:
            return "Decline suggested (suggest declining the submission)"
        if subject == RuleSubject.LINE:
            return "Undesirable (suggest declining this line)"
        return "Undesirable (suggest declining the line)"
    if outcome == RuleOutcome.COMMENT:
        return f'Note, "{message}"'
    if outcome == RuleOutcome.RECOMMEND:
        found = vocab.endorsement_by_id(endorsement_id)
        if found is None and endorsement_code:
            found = vocab.endorsements.get(endorsement_code)
        code = found.code if found else endorsement_code
        name = f"Endorsement {code}"
        if found is not None and found.title:
            name += f" ({found.title})"
        return f"recommend {name}"
    return OUTCOME_WORDS[outcome]


def rule_words(
    vocab: Vocabulary,
    *,
    applies_to: RuleSubject | str,
    line: Line | str | None,
    conditions: list[dict[str, Any]],
    outcome: RuleOutcome | str,
    message: str,
    endorsement_id: Any = None,
    endorsement_code: str | None = None,
) -> str:
    """For example: "On general liability, when the industry type is HVAC: Undesirable
    (suggest declining this line)."""
    scope = scope_words(applies_to, line)
    when = " and ".join(condition_words(vocab, c) for c in conditions)
    then = then_words(
        vocab, outcome, applies_to, message, endorsement_id, endorsement_code, vocab.kind
    )
    if scope and when:
        head = f"{scope}, when {when}"
    elif when:
        head = f"When {when}"
    else:
        head = scope or "Always"
    return f"{head}: {then}."


def word_rule(vocab: Vocabulary, rule: Any) -> str:
    """Any stored rule in plain words."""
    return rule_words(
        vocab,
        applies_to=rule.applies_to,
        line=rule.line,
        conditions=list(rule.conditions or []),
        outcome=rule.outcome,
        message=rule.message,
        endorsement_id=rule.endorsement_id,
    )
