"""Whether a rule says something the workbench can run (contract section 5).

One check for every way a rule arrives: a row of a rules file, the rule form, and later
a rule the model drafts. It refuses a field the catalogue does not have for that kind of
record and line, a comparison the field's type does not take, and a value of the wrong
type; and it turns what it accepts into the stored form, with values typed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from app.enums import ConfigKind, Line, RuleOutcome, RuleSubject
from app.extraction import fields as schema
from app.rules.catalogue import SUBJECT_LINE, CatalogueField, lines_for
from app.rules.vocabulary import Vocabulary

COMPARISONS = (
    "equals",
    "is_not",
    "is_one_of",
    "is_not_one_of",
    "greater_than",
    "less_than",
    "is_missing",
)
LIST_COMPARISONS = ("is_one_of", "is_not_one_of")

OUTCOMES: dict[ConfigKind, tuple[RuleOutcome, ...]] = {
    # An appetite rule gives a line its tier (depth contract T2, T3).
    ConfigKind.APPETITE_RULES: (
        RuleOutcome.PREFER,
        RuleOutcome.CONSIDER,
        RuleOutcome.NA,
        RuleOutcome.DECLINE,
        RuleOutcome.COMMENT,
    ),
    ConfigKind.ENDORSEMENT_RULES: (RuleOutcome.RECOMMEND,),
    # A playbook rule raises a red flag, a green flag, or comments (T13).
    ConfigKind.PLAYBOOK: (RuleOutcome.FLAG, RuleOutcome.PREFER, RuleOutcome.COMMENT),
}

# Kinds whose values are numbers, read the way extraction reads money.
_SCHEMA_TYPE: dict[str, schema.FieldType] = {
    "number": "money",
    "money": "money",
    "date": "date",
    "yes_no": "boolean",
    "text": "text",
    "choice": "choice",
}


class RuleRefused(ValueError):
    """Why a rule cannot be taken, each reason in words for the person who wrote it."""

    def __init__(self, reasons: list[str]) -> None:
        super().__init__("; ".join(reasons))
        self.reasons = reasons


@dataclass
class RuleSpec:
    """A rule as written, before it is checked."""

    name: str
    rule_set: str
    applies_to: str
    line: str | None
    conditions: list[tuple[str, str, Any]]
    outcome: str
    message: str
    points: Any = None
    endorsement_code: str | None = None


@dataclass
class CheckedRule:
    name: str
    rule_set: str
    applies_to: RuleSubject
    line: Line | None
    conditions: list[dict[str, Any]]
    outcome: RuleOutcome
    message: str
    points: Decimal | None
    endorsement_code: str | None
    # Added fields a condition tests that are not active yet.
    inactive_fields: list[str] = field(default_factory=list)


def _blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def typed_value(found: CatalogueField, raw: Any, vocab: Vocabulary) -> Any:
    """`raw` read as the field's type, in its stored (JSON) form. Raises ValueError."""
    if found.key == "industry_type":
        return _industry(raw, vocab)
    if found.key == "industry_segment":
        text = str(raw).strip()
        segments = vocab.segments()
        if segments:
            match = next((s for s in segments if s.casefold() == text.casefold()), None)
            if match is None:
                raise ValueError(f"not a segment of the appetite guide: {text!r}")
            return match
        return text
    kind = _SCHEMA_TYPE[found.kind]
    if kind == "choice" and not found.choices:
        kind = "text"
    spec = schema.FieldSpec(
        found.key.removeprefix("custom."), kind, found.label, choices=found.choices
    )
    value = schema.coerce(spec, raw)
    if found.kind == "number" and isinstance(value, Decimal):
        value = value.normalize()
    return schema.to_json(value)


def _industry(raw: Any, vocab: Vocabulary) -> str:
    text = str(raw).strip()
    if vocab.industries is None:
        return text
    if text in vocab.industries:
        return text
    by_name = {i.name.casefold(): key for key, i in vocab.industries.items()}
    if text.casefold() in by_name:
        return by_name[text.casefold()]
    raise ValueError(f"not an industry type of the appetite guide: {text!r}")


def _list(raw: Any) -> list[Any]:
    if isinstance(raw, list | tuple):
        return [x for x in raw if not _blank(x)]
    return [x.strip() for x in re.split(r"[,;\n]", str(raw)) if x.strip()]


def check_condition(
    vocab: Vocabulary,
    subject: RuleSubject,
    line: Line | None,
    field_key: str,
    comparison: str,
    raw: Any,
) -> tuple[dict[str, Any] | None, str | None]:
    """A condition in its stored form, or why it is refused."""
    field_key = (field_key or "").strip()
    comparison = (comparison or "").strip()
    found = vocab.field(subject, field_key, line)
    if found is None:
        if field_key not in vocab.fields:
            return None, f"no field called {field_key!r}"
        where = f"a rule on {subject.value.replace('_', ' ')}"
        if subject == RuleSubject.LINE:
            where += f" about {line.value.replace('_', ' ')}" if line else " about every line"
        return None, f"{vocab.fields[field_key].label} cannot be tested by {where}"
    if comparison not in COMPARISONS:
        return None, f"no comparison called {comparison!r}"
    if not found.takes(comparison):
        return None, f"{found.label} cannot be compared with {comparison.replace('_', ' ')}"
    if comparison == "is_missing":
        return {"field": field_key, "is": comparison, "value": None}, None
    if _blank(raw) or (isinstance(raw, list) and not raw):
        return None, f"{found.label} {comparison.replace('_', ' ')} needs a value"
    try:
        if comparison in LIST_COMPARISONS:
            items = _list(raw)
            if not items:
                raise ValueError("no values")
            value: Any = [typed_value(found, item, vocab) for item in items]
        else:
            value = typed_value(found, raw, vocab)
    except ValueError as exc:
        return None, f"{found.label}: {exc}"
    return {"field": field_key, "is": comparison, "value": value}, None


def check_rule(vocab: Vocabulary, kind: ConfigKind, spec: RuleSpec) -> CheckedRule:
    """The rule in its stored form. Raises `RuleRefused` with every reason at once."""
    reasons: list[str] = []
    name = (spec.name or "").strip()
    rule_set = (spec.rule_set or "").strip()
    message = (spec.message or "").strip()
    if not name:
        reasons.append("it has no name")
    if not rule_set:
        reasons.append("it has no set")
    if not message:
        reasons.append("it has no message")

    try:
        subject = RuleSubject((spec.applies_to or "").strip())
    except ValueError:
        raise RuleRefused([*reasons, f"it cannot apply to {spec.applies_to!r}"]) from None
    line: Line | None = None
    if not _blank(spec.line):
        try:
            line = Line(str(spec.line).strip())
        except ValueError:
            raise RuleRefused([*reasons, f"no line called {spec.line!r}"]) from None
    if subject == RuleSubject.SUBMISSION and line is not None:
        reasons.append("a rule on the submission is not about one line")
    implied = SUBJECT_LINE.get(subject)
    if implied is not None:
        allowed = lines_for(subject)
        if line is not None and line not in allowed:
            reasons.append(
                f"a rule on {subject.value.replace('_', ' ')} is about "
                + " or ".join(x.value.replace("_", " ") for x in allowed)
            )
        line = line if line in allowed else implied
    elif subject == RuleSubject.NAMED_INSURED and line is not None:
        reasons.append("a rule on a named insured is not about one line")

    try:
        outcome = RuleOutcome((spec.outcome or "").strip())
    except ValueError:
        outcome = None
        reasons.append(f"no outcome called {spec.outcome!r}")
    if outcome is not None and outcome not in OUTCOMES.get(kind, ()):
        kind_words = kind.value.replace("_", " ")
        article = "an" if kind_words[0] in "aeiou" else "a"
        reasons.append(f"{article} {kind_words} version cannot hold a {outcome} rule")

    endorsement_code = None if _blank(spec.endorsement_code) else str(spec.endorsement_code)
    if endorsement_code is not None:
        endorsement_code = endorsement_code.strip().removesuffix(".0")
    if outcome == RuleOutcome.RECOMMEND and endorsement_code is None:
        reasons.append("a recommendation names an endorsement")
    if outcome not in (None, RuleOutcome.RECOMMEND) and endorsement_code is not None:
        reasons.append("only a recommendation names an endorsement")

    points: Decimal | None = None
    if not _blank(spec.points):
        try:
            points = schema.coerce(schema.FieldSpec("points", "money", "Points"), spec.points)
        except ValueError:
            reasons.append(f"points must be a number, not {spec.points!r}")
        else:
            if points < 0:
                reasons.append("points are a positive number; the outcome gives the sign")
            if outcome in (RuleOutcome.COMMENT, RuleOutcome.RECOMMEND):
                reasons.append(f"a {outcome} rule does not move the score, so it has no points")
            elif kind == ConfigKind.PLAYBOOK:
                reasons.append(
                    "a playbook flag takes the points the score settings set for its colour"
                )
            else:
                reasons.append("an appetite rule gives a tier, not points")

    conditions: list[dict[str, Any]] = []
    if not spec.conditions:
        reasons.append("it has no condition")
    for number, (field_key, comparison, raw) in enumerate(spec.conditions, start=1):
        condition, why = check_condition(vocab, subject, line, field_key, comparison, raw)
        if why:
            reasons.append(f"condition {number}: {why}")
        elif condition is not None:
            conditions.append(condition)

    if reasons:
        raise RuleRefused(reasons)
    assert outcome is not None
    return CheckedRule(
        name=name,
        rule_set=rule_set,
        applies_to=subject,
        line=line,
        conditions=conditions,
        outcome=outcome,
        message=message,
        points=points,
        endorsement_code=endorsement_code,
        inactive_fields=[c["field"] for c in conditions if not vocab.is_active(c["field"])],
    )
