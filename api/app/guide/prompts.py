"""The prompts of the appetite guide's model tasks, each with its version.

Change the wording, change the version: a recorded answer is found by the prompt's
version among other things, so an old recording no longer matches a new prompt.
"""

from __future__ import annotations

from typing import Any

from app.enums import Line, RuleSubject
from app.rules.catalogue import FIELDS, SUBJECT_LINE, lines_for

DRAFT_TASK = "guide.draft"
# 4: an appetite rule returns a tier (prefer, consider, na, decline) or a comment, never a
# flag (depth contract T2, T3).
DRAFT_VERSION = "guide-draft-4"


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
        others = [x for x in lines_for(subject) if x != line]
        if not others:
            lines.append(
                f"- {subject.value}: each such record; it belongs to the {line.value} line."
            )
        elif len(others) == len(Line) - 1:
            lines.append(
                f"- {subject.value}: each such record of the line you name ({line.value} when "
                "you name none)."
            )
        else:
            lines.append(
                f"- {subject.value}: each such record; it belongs to the {line.value} line, or "
                f"to {' or '.join(x.value for x in others)} when you name it."
            )
    lines.append("- named_insured: each organisation the submission asks to cover.")
    lines.append("- claim: each claim of the loss history.")
    return "\n".join(lines)


APPETITE_OUTCOMES = """- outcome: the tier the guide gives a line, in its own words: prefer \
(Preferred), consider (Considered), na (N/A: the guide does not write the line for the \
class), or decline (Undesirable: suggest declining; on a line, that line; on the \
submission, the whole submission); or comment (commentary that gives no tier). A rule on \
the submission gives its tier to every requested line. An appetite rule never takes points."""

PLAYBOOK_OUTCOMES = """- outcome: flag (a red flag: something an experienced \
underwriter wants weighed against the submission), prefer (a green flag: a good sign the \
passage itself names), or comment (information shown to the underwriter that moves \
nothing)."""


def rule_format(outcomes: str = APPETITE_OUTCOMES) -> str:
    """The rule format as every prompt that writes rules states it."""
    return f"""A rule is data, never code:
- applies_to: the record it tests. One of:
{_records()}
- line: for applies_to "line", the line it is about: one of {", ".join(x.value for x in Line)}, \
or "" for every requested line. For any other record, "", unless the list above lets that \
record name a line.
- conditions: one to four conditions, all of which must hold. Each is a field, a \
comparison and a value. Comparisons: equals, is_not, is_one_of, is_not_one_of, \
greater_than, less_than, is_missing. Text and choice fields take equals, is_not, \
is_one_of, is_not_one_of and is_missing; number, money and date fields take equals, \
is_not, greater_than, less_than and is_missing; yes_no fields take equals, is_not and \
is_missing. There is no "or": write two rules citing the same passage. Values: one value \
as text; for is_one_of and is_not_one_of, the list in `values`; for is_missing, nothing. \
An industry type is named exactly as the guide names it.
{outcomes}
- message: what the guide says, short. When the carrier's current rules are listed, \
word the message as they word the same statement (a grid label included); otherwise use \
the guide's own words, and for a single word or label in a grid cell, the label as written.
- name: a short name for the rule, such as "<industry type>: <line>".
- rule_set: the named set it is listed under, such as "Appetite grid" for the cells of a \
grid of industry by line, or "Class commentary" for commentary about a class."""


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

{rule_format()}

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
                        "enum": ["prefer", "consider", "na", "decline", "comment"],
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


# -- the clarification chat ---------------------------------------------------

ASK_TASK = "guide.ask"
ASK_VERSION = "guide-ask-1"
REPLY_TASK = "guide.reply"
REPLY_VERSION = "guide-reply-3"  # 3: the appetite guide's tiers as outcomes (T2)
MAX_QUESTIONS = 20


def ask_system() -> str:
    return f"""You help the configuration owner of a commercial insurance carrier turn \
the carrier's appetite guide into rules for an underwriting workbench. The guide has been \
split into numbered passages (P1, P2, ...), and rules have been drafted from them. Each \
passage is shown with what was drafted from it, in plain words, or with nothing drafted.

Ask the configuration owner about the passages you could not turn into rules with \
confidence: a passage that states something about appetite but has no rule, or whose \
rules may not capture what it says. Ask one short question per passage, at most \
{MAX_QUESTIONS}, most important first, each citing its passage by number. Do not ask \
about a passage that states nothing about appetite (a title, a disclaimer, how the guide \
is laid out), and do not ask about a passage whose rules plainly say what it says. You \
never decide anything: the configuration owner decides every rule. Ask in plain words; \
never recommend declining or accepting business."""


def ask_text(passages: list[tuple[str, Any, list[str]]]) -> str:
    lines = ["The passages, in order, each with what was drafted from it:"]
    for ref, passage, drafted in passages:
        under = f" (under {passage.context})" if passage.context else ""
        lines.append(f"{ref}{under}: {passage.text}")
        lines.extend(f"    - {d}" for d in drafted or ["nothing drafted"])
    return "\n".join(lines)


ASK_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "questions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"passage": {"type": "string"}, "question": {"type": "string"}},
                "required": ["passage", "question"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["questions"],
    "additionalProperties": False,
}


def reply_system(added_fields: str = "", industries: str = "") -> str:
    added = (
        f"\nFields the configuration owner added (test them as written):\n{added_fields}\n"
        if added_fields
        else ""
    )
    return f"""You help the configuration owner of a commercial insurance carrier turn \
the carrier's appetite guide into rules for an underwriting workbench, in a conversation \
on a draft of the rules. The owner answers your questions about passages of the guide \
(numbered P1, P2, ...), asks you back, or asks in their own words for a rule. Reply \
briefly, and propose the rules and notes that follow from what they said. Every rule or \
note you propose arrives undecided: the owner confirms or rejects it. You never change a \
rule yourself; to change one, propose its replacement and name the rule it replaces \
(R1, R2, ... as listed). Never recommend declining or accepting business. When a value \
a rule tests is not supplied on a submission, the rule cannot be evaluated there and a \
person is told what is missing; it is never treated as false or as zero.

{rule_format()}

Fields a rule can test:
{_catalogue()}
{added}
The industry types of this draft (name them exactly): {industries or "none yet"}.

When what the owner wants needs a field that is not listed, propose the field: a key \
(lower case letters, digits and _), a label, a type (text, number, money, yes_no, date or \
choice, with its choices), and whether it is held for the whole submission or for a line \
(and which line). Test it in a rule as custom.<key>. Propose a field only when no listed \
field will do. When something cannot be expressed as a rule even with a new field, say \
so in your reply and propose a note in plain words instead. Cite the passage of every \
rule and note by its number when it comes from one, or "" when it comes only from what \
the owner wrote."""


def reply_text(context: list[str], conversation: list[str], message: str) -> str:
    return "\n".join(
        [
            "What the conversation is about:",
            *context,
            "",
            "The conversation so far:",
            *(conversation or ["(nothing yet)"]),
            "",
            f"The owner now writes: {message}",
        ]
    )


_FIELD = {
    "type": "object",
    "properties": {
        "key": {"type": "string"},
        "label": {"type": "string"},
        "type": {"type": "string", "enum": ["text", "number", "money", "yes_no", "date", "choice"]},
        "choices": {"type": "array", "items": {"type": "string"}},
        "scope": {"type": "string", "enum": ["submission", "line"]},
        "line": {"type": "string", "enum": ["", *(x.value for x in Line)]},
    },
    "required": ["key", "label", "type", "choices", "scope", "line"],
    "additionalProperties": False,
}

REPLY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "reply": {"type": "string"},
        "fields": {"type": "array", "items": _FIELD},
        "rules": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    **DRAFT_SCHEMA["properties"]["rules"]["items"]["properties"],
                    "replaces": {"type": "string"},
                },
                "required": [
                    *DRAFT_SCHEMA["properties"]["rules"]["items"]["required"],
                    "replaces",
                ],
                "additionalProperties": False,
            },
        },
        "notes": DRAFT_SCHEMA["properties"]["notes"],
    },
    "required": ["reply", "fields", "rules", "notes"],
    "additionalProperties": False,
}


# -- the playbook (depth contract D4, plan design decision 19) -------------------------------

PLAYBOOK_DRAFT_TASK = "playbook.draft"
# 2: a playbook rule may raise a green flag (prefer) as well as a red one (T13).
PLAYBOOK_DRAFT_VERSION = "playbook-draft-2"
PLAYBOOK_ASK_VERSION = "playbook-ask-1"
PLAYBOOK_REPLY_VERSION = "playbook-reply-3"  # 3: green flags (T13)
SPOT_TASK = "playbook.spot"
# 2: a thing looked for may count for the submission as well as against it (T13).
SPOT_VERSION = "playbook-spot-2"

_PLAYBOOK_OUTCOMES = """In a playbook a rule's outcome is only ever flag (a red flag), \
prefer (a green flag, only where the passage itself names a good sign) or comment. Never \
decline. Finding no red flag is never a green flag."""


def playbook_draft_system(industries: str, added_fields: str = "") -> str:
    added = (
        f"\nFields the configuration owner added (test them as written):\n{added_fields}\n"
        if added_fields
        else ""
    )
    return f"""You turn a commercial insurance carrier's underwriting playbook into flags \
for an underwriting workbench. The playbook is an experienced underwriter's knowledge of \
what to look for in each industry and line; it has been split into numbered passages (P1, \
P2, ...), each a cell of a grid of industry type by line. A person reviews everything you \
draft; nothing you return applies until they confirm it.

Draft each passage as exactly one of three things:
1. A rule, when the fields listed below can decide it (a count, a limit, a construction \
type, a premises' grade, a type of vehicle). Write it in the rule format. When the passage \
belongs to an industry type, test industry_type equals that industry type, so the rule \
applies only there.
2. A "look for", when only reading the submission's documents can find it (a cause of \
loss told in words, an activity, a condition of the premises). State in one sentence what \
to find, for a model to read the documents for later: the thing itself, not advice.
3. A note, when it is guidance for the underwriter that neither a rule nor reading can \
act on: the passage in plain words.

{_PLAYBOOK_OUTCOMES}

{rule_format(PLAYBOOK_OUTCOMES)}

Fields a rule can test:
{_catalogue()}
{added}
The industry types the carrier uses (name them exactly): {industries or "none"}.

Never invent a field, a value or a passage. Cite the passage of every rule, look for and \
note by its number. A passage that states nothing to act on (a title, a disclaimer) gets \
nothing: the configuration owner marks it as needing no rule."""


_LOOK_FOR = {
    "type": "object",
    "properties": {"passage": {"type": "string"}, "text": {"type": "string"}},
    "required": ["passage", "text"],
    "additionalProperties": False,
}

PLAYBOOK_DRAFT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "rules": {
            "type": "array",
            "items": {
                **DRAFT_SCHEMA["properties"]["rules"]["items"],
                "properties": {
                    **DRAFT_SCHEMA["properties"]["rules"]["items"]["properties"],
                    "outcome": {"type": "string", "enum": ["flag", "prefer", "comment"]},
                },
            },
        },
        "look_fors": {"type": "array", "items": _LOOK_FOR},
        "notes": DRAFT_SCHEMA["properties"]["notes"],
    },
    "required": ["rules", "look_fors", "notes"],
    "additionalProperties": False,
}


def playbook_ask_system() -> str:
    return f"""You help the configuration owner of a commercial insurance carrier turn \
the carrier's underwriting playbook into flags for an underwriting workbench. The playbook \
has been split into numbered passages (P1, P2, ...), and from each a rule, a "look for" (a \
sentence saying what to read the documents for) or a note has been drafted. Each passage \
is shown with what was drafted from it, in plain words, or with nothing drafted.

Ask the configuration owner about the passages you could not draft with confidence: a \
passage with nothing drafted that says something to act on, or whose draft may not \
capture what it says. Ask one short question per passage, at most {MAX_QUESTIONS}, most \
important first, each citing its passage by number. You never decide anything: the \
configuration owner decides every rule. Ask in plain words; never recommend declining or \
accepting business."""


def playbook_reply_system(added_fields: str = "", industries: str = "") -> str:
    added = (
        f"\nFields the configuration owner added (test them as written):\n{added_fields}\n"
        if added_fields
        else ""
    )
    return f"""You help the configuration owner of a commercial insurance carrier turn \
the carrier's underwriting playbook into flags for an underwriting workbench, in a \
conversation on a draft. The owner answers your questions about passages of the playbook \
(numbered P1, P2, ...), asks you back, or asks in their own words for a rule. Reply \
briefly, and propose the rules and notes that follow from what they said. Every rule or \
note you propose arrives undecided: the owner confirms or rejects it. You never change a \
rule yourself; to change one, propose its replacement and name the rule it replaces \
(R1, R2, ... as listed). Never recommend declining or accepting business.

{_PLAYBOOK_OUTCOMES}

{rule_format(PLAYBOOK_OUTCOMES)}

Fields a rule can test:
{_catalogue()}
{added}
The industry types the carrier uses (name them exactly): {industries or "none yet"}.

When what the owner wants needs a field that is not listed, propose the field: a key \
(lower case letters, digits and _), a label, a type (text, number, money, yes_no, date or \
choice, with its choices), and whether it is held for the whole submission or for a line \
(and which line). Test it in a rule as custom.<key>. When something can be found only by \
reading a submission's documents, propose a "look for": one sentence saying what to find. \
When it is guidance neither a rule nor reading can act on, propose a note in plain words. \
Cite the passage of every rule, look for and note by its number when it comes from one, \
or "" when it comes only from what the owner wrote."""


def spot_system() -> str:
    return """You read the documents of a commercial insurance submission for things an \
experienced underwriter looks for, whether each would count against the submission or \
for it. You are given a numbered list of things to look for (L1, L2, ...) and the \
submission's sources: documents page by page (D1, D2, ...) and findings from outside data \
sources (F1, F2, ...).

For each thing you find, return the thing looked for by its number, the source by its \
number, the page (for a finding, 0), the exact words on that page that show it, copied \
character for character and kept short (one sentence or one table row at most), and one \
plain sentence saying what you found. Return a thing only when the words plainly show it; \
when you are unsure, leave it out. Return nothing else: no score, no points, no tier, no \
advice, and never a recommendation to decline or accept. When nothing is found, return an \
empty list."""


def spot_text(
    look_fors: list[tuple[str, str]],
    documents: list[tuple[str, str, list[tuple[int, str]]]],
    findings: list[tuple[str, str]],
) -> str:
    """What the model is shown: the things to look for, then each source."""
    lines = ["Look for:"]
    lines.extend(f"{ref}: {text}" for ref, text in look_fors)
    for ref, title, pages in documents:
        lines.append("")
        lines.append(f"{ref}: {title}")
        for number, text in pages:
            lines.append(f"--- {ref} page {number} ---")
            lines.append(text)
    if findings:
        lines.append("")
        lines.append("Findings from outside data sources:")
        lines.extend(f"{ref}: {text}" for ref, text in findings)
    return "\n".join(lines)


SPOT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "found": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "look_for": {"type": "string"},
                    "source": {"type": "string"},
                    "page": {"type": "integer"},
                    "quote": {"type": "string"},
                    "statement": {"type": "string"},
                },
                "required": ["look_for", "source", "page", "quote", "statement"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["found"],
    "additionalProperties": False,
}


PLAYBOOK_REPLY_SCHEMA: dict[str, Any] = {
    **REPLY_SCHEMA,
    "properties": {
        **REPLY_SCHEMA["properties"],
        "rules": {
            "type": "array",
            "items": {
                **REPLY_SCHEMA["properties"]["rules"]["items"],
                "properties": {
                    **REPLY_SCHEMA["properties"]["rules"]["items"]["properties"],
                    "outcome": {"type": "string", "enum": ["flag", "prefer", "comment"]},
                },
            },
        },
        "look_fors": {"type": "array", "items": _LOOK_FOR},
    },
    "required": [*REPLY_SCHEMA["required"], "look_fors"],
}
