"""The prompts of the appetite guide's model tasks, each with its version.

Change the wording, change the version: a recorded answer is found by the prompt's
version among other things, so an old recording no longer matches a new prompt.
"""

from __future__ import annotations

from typing import Any

from app.enums import Line, RuleSubject
from app.rules.catalogue import FIELDS, SUBJECT_LINE

DRAFT_TASK = "guide.draft"
DRAFT_VERSION = "guide-draft-2"


def _catalogue() -> str:
    """The fields a rule can test, as the drafting prompt lists them."""
    out = []
    for f in FIELDS:
        where = ", ".join(s.value for s in f.subjects)
        if f.subjects == tuple(RuleSubject):
            where = "any record (it is the submission's)"
        line = ""
        if RuleSubject.LINE in f.subjects and set(f.lines) != set(Line):
            line = f"; only on lines: {', '.join(x.value for x in f.lines)}"
        choices = f"; choices: {', '.join(f.choices)}" if f.choices else ""
        note = f" ({f.description})" if f.description else ""
        out.append(f"- {f.key}: {f.label}{note}. Type {f.kind}; tested on {where}{line}{choices}")
    return "\n".join(out)


def _records() -> str:
    lines = [
        "- submission: the whole submission (no line).",
        "- line: one requested line of business; name the line, or leave it empty for every "
        "requested line.",
    ]
    for subject, line in SUBJECT_LINE.items():
        lines.append(f"- {subject.value}: each such record; it belongs to the {line.value} line.")
    lines.append("- claim: each claim of the loss history.")
    return "\n".join(lines)


def draft_system(added_fields: str = "") -> str:
    added = (
        f"\nFields the configuration owner added (test them as written):\n{added_fields}\n"
        if added_fields
        else ""
    )
    return f"""You turn a commercial insurance carrier's appetite guide into rules for an \
underwriting workbench. The guide has been split into numbered passages (P1, P2, ...). \
For each passage, draft the rules it states, using only the fields listed below. A person \
reviews every rule you draft; nothing you return applies until they confirm it.

A rule is data, never code:
- applies_to: the record it tests. One of:
{_records()}
- line: for applies_to "line", the line it is about: one of {", ".join(x.value for x in Line)}, \
or "" for every requested line. For any other record, "".
- conditions: one to four conditions, all of which must hold. Each is a field, a \
comparison and a value. Comparisons: equals, is_not, is_one_of, is_not_one_of, \
greater_than, less_than, is_missing. Text and choice fields take equals, is_not, \
is_one_of, is_not_one_of and is_missing; number, money and date fields take equals, \
is_not, greater_than, less_than and is_missing; yes_no fields take equals, is_not and \
is_missing. There is no "or": write two rules citing the same passage. Values: one value \
as text; for is_one_of and is_not_one_of, the list in `values`; for is_missing, nothing. \
An industry type is named exactly as the guide names it.
- outcome: prefer (the carrier wants this business), flag (caution), decline (suggest \
declining: on a line, that line; on the submission, the whole submission), or comment \
(information that does not move the score, such as a class that is only considered, or a \
line that does not apply to the class).
- message: what the guide says, short. When the carrier's current rules are listed, \
word the message as they word the same statement (a grid label included); otherwise use \
the guide's own words, and for a single word or label in a grid cell, the label as written.
- name: a short name for the rule, such as "<industry type>: <line>".
- rule_set: the named set it is listed under, such as "Appetite grid" for the cells of a \
grid of industry by line, or "Class commentary" for commentary about a class.

Fields a rule can test:
{_catalogue()}
{added}
The industry type of a submission is found from its SIC code. Return every industry type \
the guide names, with its segment, and every SIC code the guide lists with the industry \
type it belongs to and its description if the guide gives one.

When a passage states something about appetite that no rule can express with these \
fields, return a note for it instead: the statement in plain words, for an underwriter \
to read. When a passage states nothing about appetite (a title, a disclaimer, how the \
guide is laid out), return nothing for it: the configuration owner marks it as needing \
no rule. Never invent a field, a value or a passage. Cite the passage of every rule and \
note by its number."""


def draft_text(passages: list[tuple[str, Any]], references: list[str], examples: list[str]) -> str:
    """The guide as the model is shown it: the passages, then what else the file holds."""
    lines = ["The passages of the guide, in order:"]
    for ref, passage in passages:
        where = (
            f"cell {passage.locator}"
            if passage.locator and "!" in passage.locator
            else (passage.locator or "")
        )
        under = f"under {passage.context}" if passage.context else ""
        place = "; ".join(x for x in (passage.kind.replace("_", " "), where, under) if x)
        lines.append(f"{ref} ({place}): {passage.text}")
    if references:
        lines.append("")
        lines.append("Also in the file (not passages: titles, legends and reference tables):")
        lines.extend(references)
    if examples:
        lines.append("")
        lines.append(
            "The carrier's current rules, drafted from the previous guide, for how rules are "
            "named, grouped and worded, messages included. The guide above is the authority "
            "for what each rule says: where it differs, follow the guide."
        )
        lines.extend(examples)
    return "\n".join(lines)


_CONDITION = {
    "type": "object",
    "properties": {
        "field": {"type": "string"},
        "is": {
            "type": "string",
            "enum": [
                "equals",
                "is_not",
                "is_one_of",
                "is_not_one_of",
                "greater_than",
                "less_than",
                "is_missing",
            ],
        },
        "value": {"type": "string"},
        "values": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["field", "is", "value", "values"],
    "additionalProperties": False,
}

DRAFT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "industry_types": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"name": {"type": "string"}, "segment": {"type": "string"}},
                "required": ["name", "segment"],
                "additionalProperties": False,
            },
        },
        "sic_codes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "sic_code": {"type": "string"},
                    "description": {"type": "string"},
                    "industry_type": {"type": "string"},
                },
                "required": ["sic_code", "description", "industry_type"],
                "additionalProperties": False,
            },
        },
        "rules": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "passage": {"type": "string"},
                    "name": {"type": "string"},
                    "rule_set": {"type": "string"},
                    "applies_to": {"type": "string", "enum": [s.value for s in RuleSubject]},
                    "line": {"type": "string", "enum": ["", *(x.value for x in Line)]},
                    "conditions": {"type": "array", "items": _CONDITION},
                    "outcome": {
                        "type": "string",
                        "enum": ["prefer", "flag", "decline", "comment"],
                    },
                    "message": {"type": "string"},
                },
                "required": [
                    "passage",
                    "name",
                    "rule_set",
                    "applies_to",
                    "line",
                    "conditions",
                    "outcome",
                    "message",
                ],
                "additionalProperties": False,
            },
        },
        "notes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"passage": {"type": "string"}, "text": {"type": "string"}},
                "required": ["passage", "text"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["industry_types", "sic_codes", "rules", "notes"],
    "additionalProperties": False,
}
