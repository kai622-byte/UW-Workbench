"""The appetite guide's drafting, measured; and its answer-key stand-in for tests.

`build` drafts the rules from the owner's guide, as Excel and as PDF, through the
configured model (recorded responses in CI), and compares each draft with the expected
rules file (`synth/uw_synth/inputs/appetite-rules.xlsx`): rules matched, given another
outcome, missed and extra, the messages that agree, and the SIC codes. A file with no
recorded response is reported as not measured, never guessed.

`DraftingAnswerKey` stands in for the model in tests only. It drafts by the owner's
conventions for the grid (contract section 5) from the passages it is shown, so it is
right by construction; nothing it produces is a measure of drafting, and the report
never uses it.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app import llm
from app.config import get_settings
from app.guide import drafting, passages, prompts
from app.rules import catalogue
from app.rules.loader import industry_key
from app.rules.vocabulary import Vocabulary
from openpyxl import load_workbook
from uw_synth.inputs import APPETITE_GUIDE, APPETITE_GUIDE_PDF, APPETITE_RULES
from uw_synth.inputs.derive import LINE_COLUMNS, LINE_NAMES, STATUS_RULES, read_mapping

MODEL = "answer-key-stand-in"

Tamper = Callable[[str, dict[str, Any]], dict[str, Any]]

_PASSAGE = re.compile(r"^(P[0-9]+) \((.*)\): (.*)$")
_COLUMNS = {re.sub(r"\s", "", k).casefold(): v for k, v in LINE_COLUMNS.items()}


def _line(column: str) -> str | None:
    return _COLUMNS.get(re.sub(r"\s", "", column).casefold())


class DraftingAnswerKey:
    """The model for the `guide.draft` task, from the owner's conventions. Tests only."""

    def __init__(self, tamper: Tamper | None = None, reply_tamper: Tamper | None = None) -> None:
        self._tamper = tamper
        self._reply_tamper = reply_tamper
        self.calls: list[str] = []

    @property
    def model(self) -> str:
        return MODEL

    def structured(
        self,
        *,
        task: str,
        prompt_version: str,
        system: str,
        parts: list[llm.Part],
        schema: dict[str, Any],
        max_tokens: int = 16000,
    ) -> llm.Reply:
        self.calls.append(task)
        text = "\n".join(p.text for p in parts if p.kind == "text")
        if task == prompts.ASK_TASK:
            return llm.Reply(data=self._ask(text), model=MODEL, usage={})
        if task == prompts.REPLY_TASK:
            data = self._reply(text)
            if self._reply_tamper is not None:
                data = self._reply_tamper(task, data)
            return llm.Reply(data=data, model=MODEL, usage={})
        if task != prompts.DRAFT_TASK:
            raise AssertionError(f"unexpected task {task}")
        data = self._draft(text)
        if self._tamper is not None:
            data = self._tamper(task, data)
        return llm.Reply(data=data, model=MODEL, usage={})

    @staticmethod
    def _ask(text: str) -> dict[str, Any]:
        """A question on each passage with nothing drafted, but the disclaimers."""
        questions = []
        lines = text.splitlines()
        for index, line in enumerate(lines):
            found = re.match(r"^(P[0-9]+)(?: \(under .*?\))?: (.*)$", line)
            following = lines[index + 1].strip() if index + 1 < len(lines) else ""
            if found and following == "- nothing drafted":
                ref, said = found.groups()
                if not said.upper().startswith("SYNTHETIC"):
                    questions.append(
                        {"passage": ref, "question": f"Should “{said}” become a rule?"}
                    )
        return {"questions": questions}

    @staticmethod
    def _reply(text: str) -> dict[str, Any]:
        """Replies by keyword: liquor proposes a field and a rule on it; anything else
        becomes a note on the passage being discussed."""
        message = text.rsplit("The owner now writes: ", 1)[-1].strip()
        about = re.search(r"^(P[0-9]+)", text.split("The conversation so far:")[0], re.M)
        if "liquor" in message.lower():
            return {
                "reply": "That needs a field the workbench does not hold, so I propose one.",
                "fields": [
                    {
                        "key": "liquor_share",
                        "label": "Share of sales from liquor",
                        "type": "number",
                        "choices": [],
                        "scope": "submission",
                        "line": "",
                    }
                ],
                "rules": [
                    {
                        "passage": "",
                        "name": "Restaurants: liquor",
                        "rule_set": "My rules",
                        "applies_to": "submission",
                        "line": "",
                        "conditions": [
                            {"field": "industry_type", "is": "equals", "value": "Restaurants",
                             "values": []},
                            {"field": "custom.liquor_share", "is": "greater_than", "value": "50",
                             "values": []},
                        ],
                        "outcome": "consider",
                        "message": "Liquor is more than half of sales",
                        "replaces": "",
                    }
                ],
                "notes": [],
            }  # fmt: skip
        return {
            "reply": "I have written that down as a note.",
            "fields": [],
            "rules": [],
            "notes": [{"passage": about.group(1) if about else "", "text": message}],
        }

    def _draft(self, text: str) -> dict[str, Any]:
        mapping = read_mapping()
        industries = {m.industry.name: m.industry for m in mapping}
        rules: list[dict[str, Any]] = []
        for line in text.split("\n\n", 1)[0].splitlines():
            found = _PASSAGE.match(line)
            if not found:
                continue
            ref, place, said = found.groups()
            under = place.split("under ", 1)[1] if "under " in place else ""
            path = under.split(passages.SEPARATOR)
            if "table cell" in place:
                industry, column, value = (path[-2] if len(path) > 1 else ""), path[-1], said
            else:
                industry = re.sub(r"\s*\(SIC [^)]*\)$", "", path[-1])
                column, _, value = said.partition(": ")
            if industry not in industries:
                continue
            line_key = _line(column)
            condition: dict[str, Any] = {
                "field": "industry_type",
                "is": "equals",
                "value": industry,
                "values": [],
            }
            if line_key and value in STATUS_RULES:
                outcome, message = STATUS_RULES[value]
                rules.append(
                    {
                        "passage": ref,
                        "name": f"{industry}: {LINE_NAMES[line_key]}",
                        "rule_set": "Appetite grid",
                        "applies_to": "line",
                        "line": line_key,
                        "conditions": [condition],
                        "outcome": outcome,
                        "message": message,
                    }
                )
            elif column.casefold().startswith("commentary") and value:
                rules.append(
                    {
                        "passage": ref,
                        "name": f"{industry}: commentary",
                        "rule_set": "Class commentary",
                        "applies_to": "submission",
                        "line": "",
                        "conditions": [condition],
                        "outcome": "comment",
                        "message": value,
                    }
                )
        return {
            "industry_types": [{"name": i.name, "segment": i.segment} for i in industries.values()],
            "sic_codes": [
                {
                    "sic_code": m.sic_code,
                    "description": m.description,
                    "industry_type": m.industry.name,
                }
                for m in mapping
            ],
            "rules": rules,
            "notes": [],
        }


# -- the report ----------------------------------------------------------------------------

Key = tuple[str, str, str]  # applies to, line, conditions


def _key(applies_to: str, line: str | None, conditions: list[tuple[str, str, Any]]) -> Key:
    return (
        applies_to,
        line or "",
        "; ".join(sorted(f"{f} {c} {v}" for f, c, v in conditions)),
    )


@dataclass
class Expected:
    outcome: str
    message: str
    passage: str | None


def expected_rules(path: Path = APPETITE_RULES) -> dict[Key, Expected]:
    sheet = load_workbook(path, read_only=True)["Rules"]
    rows = list(sheet.iter_rows(values_only=True))
    header = {str(h): i for i, h in enumerate(rows[0]) if h}
    out: dict[Key, Expected] = {}
    for row in rows[1:]:
        conditions = [
            (str(row[header[f"Field {n}"]]), str(row[header[f"Comparison {n}"]]),
             str(row[header[f"Value {n}"]]))
            for n in range(1, 5)
            if row[header[f"Field {n}"]]
        ]  # fmt: skip
        line, passage = row[header["Line"]], row[header["Passage"]]
        key = _key(str(row[header["Applies to"]]), str(line) if line else None, conditions)
        out[key] = Expected(
            str(row[header["Outcome"]]),
            str(row[header["Message"]]),
            str(passage) if passage else None,
        )
    return out


@dataclass
class FileScore:
    name: str
    measured: bool = False
    reason: str | None = None
    model: str | None = None
    expected: int = 0
    matched: int = 0
    other_outcome: int = 0
    missed: int = 0
    extra: int = 0
    message_agrees: int = 0
    passage_agrees: int | None = None
    notes: int = 0
    refused: int = 0
    codes_expected: int = 0
    codes_matched: int = 0
    usage: dict[str, int] = field(default_factory=dict)
    differences: list[str] = field(default_factory=list)


def score(name: str, path: Path) -> FileScore:
    result = FileScore(name)
    expected = expected_rules()
    result.expected = len(expected)
    data = path.read_bytes()
    split = passages.split(path.name, None, data)
    try:
        reply = drafting.request(split.passages, split.references)
    except (llm.ModelUnavailable, llm.ModelError) as exc:
        result.reason = str(exc)
        return result
    refs = drafting.references(split.passages)
    by_ref = dict(refs)
    draft = drafting.read(
        reply.data, {r for r, _ in refs}, Vocabulary(dict(catalogue.BY_KEY)), reply.model
    )
    result.measured, result.model, result.usage = True, reply.model, reply.usage
    result.notes = len(draft.notes)
    result.refused = sum(1 for n in draft.notes if n.refused)

    drafted: Counter[Key] = Counter()
    outcomes: dict[Key, list[tuple[str, str, str | None]]] = {}
    for item in draft.rules:
        rule = item.rule
        key = _key(
            rule.applies_to.value,
            rule.line.value if rule.line else None,
            [(c["field"], c["is"], str(c["value"])) for c in rule.conditions],
        )
        drafted[key] += 1
        locator = by_ref[item.ref].locator
        outcomes.setdefault(key, []).append((rule.outcome.value, rule.message, locator))
    cells = path.suffix == ".xlsx"
    result.passage_agrees = 0 if cells else None
    for key, want in expected.items():
        got = outcomes.get(key)
        if not got:
            result.missed += 1
            result.differences.append(f"Missed: {key[0]} {key[1]} {key[2]}: {want.outcome}")
            continue
        outcome, message, locator = got.pop(0)
        drafted[key] -= 1
        if outcome != want.outcome:
            result.other_outcome += 1
            result.differences.append(
                f"Other outcome: {key[1] or key[0]} {key[2]}: {outcome}, expected {want.outcome}"
            )
            continue
        result.matched += 1
        result.message_agrees += int(" ".join(message.split()) == want.message)
        if cells and result.passage_agrees is not None:
            result.passage_agrees += int(locator == want.passage)
    result.extra = sum(n for n in drafted.values() if n > 0)
    for key, n in drafted.items():
        if n > 0:
            result.differences.append(f"Extra: {key[0]} {key[1]} {key[2]} ({n} times)")

    want_codes = {m.sic_code: m.industry.key for m in read_mapping()}
    result.codes_expected = len(want_codes)
    result.codes_matched = sum(
        1 for code, _, key in draft.mapping if want_codes.get(code) == industry_key(key)
    )
    return result


def build() -> list[FileScore]:
    return [
        score("The appetite guide as Excel", APPETITE_GUIDE),
        score("The appetite guide as PDF", APPETITE_GUIDE_PDF),
    ]


def to_markdown(scores: list[FileScore]) -> str:
    settings = get_settings()
    out = [
        "## Drafting the appetite rules",
        "",
        f"The owner's appetite guide drafted into rules (prompt `{prompts.DRAFT_VERSION}`, "
        f"route `{settings.model_route}`, model `{settings.model_name}`, effort "
        f"`{settings.model_effort}`, mode `{settings.model_mode}`), against the expected "
        "rules file. A rule is matched when it tests the same record, line and conditions to "
        "the same outcome. Drafted with no current version to copy from.",
        "",
        "| File | Expected | Matched | Other outcome | Missed | Extra | Message as expected "
        "| Cites the right cell | Notes (refused rules) | SIC codes |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for s in scores:
        if not s.measured:
            out.append(f"| {s.name} | {s.expected} | not measured: {s.reason} | | | | | | | |")
            continue
        cited = "n/a" if s.passage_agrees is None else f"{s.passage_agrees} of {s.matched}"
        out.append(
            f"| {s.name} | {s.expected} | {s.matched} | {s.other_outcome} | {s.missed} | "
            f"{s.extra} | {s.message_agrees} of {s.matched} | {cited} | {s.notes} "
            f"({s.refused}) | {s.codes_matched} of {s.codes_expected} |"
        )
    for s in scores:
        if s.measured and s.differences:
            out += ["", f"{s.name}, the differences:", ""]
            out += [f"- {d}" for d in s.differences[:40]]
            if len(s.differences) > 40:
                out.append(f"- … and {len(s.differences) - 40} more")
    return "\n".join(out) + "\n"
