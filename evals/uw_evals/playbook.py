"""The playbook's drafting and spotting, measured; and its answer-key stand-in for tests.

`drafting_report` drafts the owner's invented playbook (`playbook.xlsx`) through the
configured model (recorded responses in CI) and compares each passage's draft with the
expected flags (`playbook-flags.xlsx`, from the playbook's answer key): drafted as the
right kind (a rule, a "look for" or a note), and for a rule, the same record, line,
conditions and outcome.

`spotting_report` reads the planted submission's documents (one claim on its loss run
tells of an assault on the premises and a gate reported broken) for the "look for"
passages that apply to it, and says whether the planted passage was found, on which
page, and whether its words are on that page; and what else was found.

A playbook with no recorded response is reported as not measured, never guessed.

`PlaybookAnswerKey` stands in for the model in tests only. It drafts each passage from
the answer key and spots the planted claim by its words, so it is right by
construction; nothing it produces is a measure of anything, and the reports never use it.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from app import llm
from app.config import get_settings
from app.enums import ConfigKind, Evidence
from app.extraction.interface import ExtractedValue
from app.guide import drafting, passages, prompts
from app.guide.playbook import Scope, scope_of
from app.intake import checks
from app.models import IndustryType
from app.rules import catalogue
from app.rules.vocabulary import Vocabulary
from uw_synth import generate
from uw_synth.documents import render_documents
from uw_synth.inputs import PLAYBOOK
from uw_synth.inputs.derive import read_mapping
from uw_synth.inputs.playbook_key import KEY, LookFor, Note, Rule

from uw_evals import dataset

MODEL = "answer-key-stand-in"
PLANTED_WORDS = "assault"

Tamper = Callable[[str, dict[str, Any]], dict[str, Any]]

_PASSAGE = re.compile(r"^(P[0-9]+) \((.*)\): (.*)$")
_CELL = re.compile(r"cell (.+?![A-Z]+[0-9]+)")
_LISTS = ("is_one_of", "is_not_one_of")


def _condition(field_: str, comparison: str, value: Any) -> dict[str, Any]:
    if comparison in _LISTS:
        values = [v.strip() for v in str(value).split(",") if v.strip()]
        return {"field": field_, "is": comparison, "value": "", "values": values}
    if comparison == "is_missing":
        return {"field": field_, "is": comparison, "value": "", "values": []}
    return {"field": field_, "is": comparison, "value": str(value), "values": []}


class PlaybookAnswerKey:
    """The model for `playbook.draft` and `playbook.spot`, from the answer key. Tests only."""

    def __init__(self, tamper: Tamper | None = None) -> None:
        self._tamper = tamper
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
        if task == prompts.PLAYBOOK_DRAFT_TASK:
            data = self._draft(text)
        elif task == prompts.SPOT_TASK:
            data = self._spot(text)
        elif task == prompts.ASK_TASK:
            data = {"questions": []}
        else:
            raise AssertionError(f"unexpected task {task}")
        if self._tamper is not None:
            data = self._tamper(task, data)
        return llm.Reply(data=data, model=MODEL, usage={})

    @staticmethod
    def _draft(text: str) -> dict[str, Any]:
        rules: list[dict[str, Any]] = []
        look_fors: list[dict[str, str]] = []
        notes: list[dict[str, str]] = []
        for line in text.split("\n\n", 1)[0].splitlines():
            found = _PASSAGE.match(line)
            if not found:
                continue
            ref, place, said = found.groups()
            cell = _CELL.search(place)
            entry = KEY.get(cell.group(1)) if cell else None
            if isinstance(entry, Rule):
                under = place.split("under ", 1)[1] if "under " in place else ""
                path = under.split(passages.SEPARATOR)
                rules.append(
                    {
                        "passage": ref,
                        "name": f"{path[-2] if len(path) > 1 else ''}: {path[-1].lower()}",
                        "rule_set": "Playbook",
                        "applies_to": entry.applies_to,
                        "line": entry.line,
                        "conditions": [_condition(*c) for c in entry.conditions],
                        "outcome": entry.outcome,
                        "message": entry.message,
                    }
                )
            elif isinstance(entry, LookFor):
                look_fors.append({"passage": ref, "text": entry.text})
            elif isinstance(entry, Note):
                notes.append({"passage": ref, "text": said})
        return {"rules": rules, "look_fors": look_fors, "notes": notes}

    @staticmethod
    def _spot(text: str) -> dict[str, Any]:
        """The planted claim: each line of a page with its words, for the "look for" of
        the planted passage, if it was asked."""
        planted = KEY["Synthetic Playbook!D21"]
        assert isinstance(planted, LookFor)
        asked = re.search(rf"^(L[0-9]+): {re.escape(planted.text)}$", text, re.M)
        if asked is None:
            return {"found": []}
        found = []
        source, page = "", 0
        for line in text.splitlines():
            heading = re.match(r"^--- (D[0-9]+) page ([0-9]+) ---$", line)
            if heading:
                source, page = heading.group(1), int(heading.group(2))
                continue
            if source and PLANTED_WORDS in line.casefold():
                found.append(
                    {
                        "look_for": asked.group(1),
                        "source": source,
                        "page": page,
                        "quote": line.strip(),
                        "statement": "A claim tells of an assault on the premises and a gate "
                        "reported broken.",
                    }
                )
        return {"found": found}


# -- drafting ------------------------------------------------------------------------------


def _vocabulary() -> Vocabulary:
    industries = {
        m.industry.key: IndustryType(
            key=m.industry.key, name=m.industry.name, segment=m.industry.segment
        )
        for m in read_mapping()
    }
    return Vocabulary(dict(catalogue.BY_KEY), industries=industries)


def _rule_key(applies_to: str, line: str, conditions: list[tuple[str, str, Any]]) -> str:
    def value(comparison: str, raw: Any) -> str:
        if comparison in _LISTS:
            items = raw if isinstance(raw, list) else str(raw).split(",")
            return ",".join(sorted(str(x).strip() for x in items))
        return "" if raw is None else str(raw).strip()

    said = sorted(f"{f} {c} {value(c, v)}" for f, c, v in conditions)
    return f"{applies_to}|{line}|" + "; ".join(said)


def _key_of(entry: Rule, vocab: Vocabulary) -> str:
    """The answer key's rule as the check writes it, so values compare as stored."""
    item = {
        "name": "key",
        "rule_set": "Playbook",
        "applies_to": entry.applies_to,
        "line": entry.line,
        "conditions": [_condition(*c) for c in entry.conditions],
        "outcome": entry.outcome,
        "message": entry.message,
    }
    rule = drafting.check_item(item, vocab, ConfigKind.PLAYBOOK)
    return (
        _rule_key(
            rule.applies_to.value,
            rule.line.value if rule.line else "",
            [(c["field"], c["is"], c["value"]) for c in rule.conditions],
        )
        + f"|{rule.outcome.value}"
    )


@dataclass
class DraftingScore:
    measured: bool = False
    reason: str | None = None
    model: str | None = None
    passages: int = 0
    expected: dict[str, int] = field(default_factory=dict)  # kind: count
    right_kind: dict[str, int] = field(default_factory=dict)
    rules_exact: int = 0
    refused: int = 0
    usage: dict[str, int] = field(default_factory=dict)
    differences: list[str] = field(default_factory=list)


def _expected_kind(entry: Any) -> str:
    return (
        "rule" if isinstance(entry, Rule) else "look for" if isinstance(entry, LookFor) else "note"
    )


def drafting_report(client: llm.ModelClient | None = None) -> DraftingScore:
    result = DraftingScore()
    data = PLAYBOOK.read_bytes()
    split = passages.split(PLAYBOOK.name, None, data)
    vocab = _vocabulary()
    # As `drafting.request` asks for a first playbook version: no examples, no added fields.
    text = prompts.draft_text(drafting.references(split.passages), split.references, [])
    try:
        reply = (client or llm.get_client()).structured(
            task=prompts.PLAYBOOK_DRAFT_TASK,
            prompt_version=prompts.PLAYBOOK_DRAFT_VERSION,
            system=prompts.playbook_draft_system(drafting.industry_names(vocab)),
            parts=[llm.Part.of_text(text)],
            schema=prompts.PLAYBOOK_DRAFT_SCHEMA,
            max_tokens=drafting.MAX_OUTPUT_TOKENS,
        )
    except (llm.ModelUnavailable, llm.ModelError) as exc:
        result.reason = str(exc)
        return result
    refs = drafting.references(split.passages)
    by_ref = dict(refs)
    draft = drafting.read(reply.data, {r for r, _ in refs}, vocab, reply.model, ConfigKind.PLAYBOOK)
    result.measured, result.model, result.usage = True, reply.model, reply.usage
    result.refused = sum(1 for n in draft.notes if n.refused)
    got: dict[str, list[tuple[str, str]]] = {}  # locator: (kind, rule key)
    for item in draft.rules:
        rule = item.rule
        key = (
            _rule_key(
                rule.applies_to.value,
                rule.line.value if rule.line else "",
                [(c["field"], c["is"], c["value"]) for c in rule.conditions],
            )
            + f"|{rule.outcome.value}"
        )
        got.setdefault(by_ref[item.ref].locator or "", []).append(("rule", key))
    for note in draft.look_fors:
        if note.ref:
            got.setdefault(by_ref[note.ref].locator or "", []).append(("look for", ""))
    for note in draft.notes:
        if note.ref and not note.refused:
            got.setdefault(by_ref[note.ref].locator or "", []).append(("note", ""))
    result.passages = len(split.passages)
    for passage in split.passages:
        entry = KEY.get(passage.locator or "")
        if entry is None:
            continue
        want = _expected_kind(entry)
        result.expected[want] = result.expected.get(want, 0) + 1
        drafted = got.get(passage.locator or "", [])
        kinds = {k for k, _ in drafted}
        if kinds == {want}:
            result.right_kind[want] = result.right_kind.get(want, 0) + 1
        else:
            result.differences.append(
                f"{passage.locator}: expected a {want}, drafted "
                + (", ".join(sorted(kinds)) if kinds else "nothing")
            )
        if isinstance(entry, Rule):
            key = _key_of(entry, vocab)
            if any(k == key for _, k in drafted):
                result.rules_exact += 1
            elif "rule" in kinds:
                result.differences.append(f"{passage.locator}: the rule differs from the key")
    return result


# -- spotting ------------------------------------------------------------------------------


@dataclass
class SpottingScore:
    measured: bool = False
    reason: str | None = None
    model: str | None = None
    submission: str | None = None
    claim: str | None = None
    look_fors: int = 0
    planted_found: bool = False
    planted_page: int | None = None
    planted_on_page: bool = False
    planted_quote: str | None = None
    others: int = 0
    others_on_page: int = 0
    usage: dict[str, int] = field(default_factory=dict)
    found: list[str] = field(default_factory=list)


def _applies(scope: Scope, industry: str, lines: list[str]) -> bool:
    if scope.line is not None and scope.line.value not in lines:
        return False
    return scope.industry_key is None or scope.industry_key == industry


def spotting_report(
    client: llm.ModelClient | None = None, as_of: date = dataset.AS_OF
) -> SpottingScore:
    result = SpottingScore()
    data = generate(seed=dataset.SEED, as_of=as_of, count=50)
    planted = next((s for s in data.submissions if s.planted_claim), None)
    if planted is None:
        result.reason = "the book has no planted claim"
        return result
    insured = next(i for i in data.insureds if i.id == planted.insured_id)
    mapping = {m.sic_code: m.industry.key for m in read_mapping()}
    industry = mapping.get(insured.sic_code or "", "")
    result.submission, result.claim = insured.legal_name, planted.planted_claim
    split = passages.split(PLAYBOOK.name, None, PLAYBOOK.read_bytes())
    wanted = []
    for passage in split.passages:
        entry = KEY.get(passage.locator or "")
        if isinstance(entry, LookFor) and _applies(
            scope_of(passage), industry, list(planted.lines)
        ):
            wanted.append((passage.locator, entry.text))
    result.look_fors = len(wanted)
    stored = [dataset.stored(d) for d in render_documents(data, planted)]
    stored = [s for s in stored if s.pages]
    look_refs = {f"L{n}": loc for n, (loc, _) in enumerate(wanted, start=1)}
    doc_refs = {f"D{n}": s for n, s in enumerate(stored, start=1)}
    text = prompts.spot_text(
        [(f"L{n}", t) for n, (_, t) in enumerate(wanted, start=1)],
        [
            (ref, s.filename, [(p.number, p.text[:8000]) for p in s.pages])
            for ref, s in doc_refs.items()
        ],
        [],
    )
    try:
        reply = (client or llm.get_client()).structured(
            task=prompts.SPOT_TASK,
            prompt_version=prompts.SPOT_VERSION,
            system=prompts.spot_system(),
            parts=[llm.Part.of_text(text)],
            schema=prompts.SPOT_SCHEMA,
        )
    except (llm.ModelUnavailable, llm.ModelError) as exc:
        result.reason = str(exc)
        return result
    result.measured, result.model, result.usage = True, reply.model, reply.usage
    for item in reply.data.get("found") or []:
        locator = look_refs.get(str(item.get("look_for")))
        document = doc_refs.get(str(item.get("source")))
        page = item.get("page") if isinstance(item.get("page"), int) else None
        quote = " ".join(str(item.get("quote") or "").split())
        on_page = (
            document is not None
            and bool(quote)
            and checks._Evidence(document).verify(
                ExtractedValue(field="playbook", value=None, page=page, quote=quote)
            )
            == Evidence.VERIFIED
        )
        said = (
            f"{locator or item.get('look_for')} on "
            f"{document.filename if document else item.get('source')} page {page}: “{quote}”"
            + ("" if on_page else " (words not found on the page)")
        )
        result.found.append(said)
        if locator == planted.planted_claim_passage:
            result.planted_found = True
            result.planted_page = page
            result.planted_on_page = result.planted_on_page or on_page
            result.planted_quote = quote
        else:
            result.others += 1
            result.others_on_page += int(on_page)
    return result


def to_markdown(drafted: DraftingScore, spotted: SpottingScore) -> str:
    settings = get_settings()
    out = [
        "## Drafting the playbook",
        "",
        f"The owner's invented playbook drafted passage by passage (prompt "
        f"`{prompts.PLAYBOOK_DRAFT_VERSION}`, route `{settings.model_route}`, model "
        f"`{settings.model_name}`, effort `{settings.model_effort}`, mode "
        f"`{settings.model_mode}`), against its answer key: each passage drafted as the right "
        "kind, and each rule testing the same record, line and conditions to the same outcome.",
        "",
    ]
    if not drafted.measured:
        out.append(f"Not measured: {drafted.reason}")
    else:
        out += [
            "| Kind | Expected | Drafted as that kind alone |",
            "|---|---|---|",
        ]
        for kind in ("rule", "look for", "note"):
            out.append(
                f"| {kind} | {drafted.expected.get(kind, 0)} | {drafted.right_kind.get(kind, 0)} |"
            )
        out += [
            "",
            f"Rules exactly as the key: {drafted.rules_exact} of {drafted.expected.get('rule', 0)}."
            f" Rules the check refused (kept as notes): {drafted.refused}.",
        ]
        if drafted.differences:
            out += ["", "The differences:", ""]
            out += [f"- {d}" for d in drafted.differences[:60]]
    out += [
        "",
        "## Spotting what the playbook looks for",
        "",
        f'The planted submission\'s documents read for its "look for" passages (prompt '
        f"`{prompts.SPOT_VERSION}`). The planted claim should be found by "
        "Synthetic Playbook!D21 with its words on their page.",
        "",
    ]
    if not spotted.measured:
        out.append(f"Not measured: {spotted.reason}")
    else:
        out += [
            f"- Submission: {spotted.submission}, claim {spotted.claim}; "
            f"{spotted.look_fors} passages to look for.",
            "- The planted passage: "
            + (
                f"found on page {spotted.planted_page}, words "
                + ("on the page" if spotted.planted_on_page else "NOT found on the page")
                if spotted.planted_found
                else "NOT found"
            )
            + ".",
            f"- Anything else found: {spotted.others} ({spotted.others_on_page} with their words "
            "on the page).",
        ]
        if spotted.found:
            out += ["", "Everything found:", ""]
            out += [f"- {f}" for f in spotted.found]
    return "\n".join(out) + "\n"
