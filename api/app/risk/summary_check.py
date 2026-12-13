"""The summary's checks (plan section 9, contract P29, design decision 13; depth contract
19, K10 to K12): the sources a sentence may cite, and the code that decides whether a
sentence is kept and says where its numbers stand.

Nothing here reads the database or calls a model. A sentence is kept only if every
citation resolves and every date, month, reference and figure in it is, exactly, in a
source it cites (`why_dropped`). `check` applies that to a model's whole answer, with
each part's limit. `numbers` says where each number the check read stands in the sentence
as shown, and `with_numbers` does the same on reading for a summary kept before the
positions were held.

`app.risk.summary` gathers the sources, asks the model, stores what is kept and marks it
stale. It imports this module, never the other way, and every name here that a caller
uses is still importable from it.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING, Any

from app.enums import Line
from app.money_words import in_millions
from app.rules.values import LINE_LABELS

if TYPE_CHECKING:
    from app.models import Submission

SECTIONS = ("exposure", "financials", "claims", "flags")
# How many sentences each part keeps (depth contract 19, K12): the opening three, a line's
# exposure and financials two each, its claims three. Flags and what is missing have no
# limit: each is a thing to look at. A sentence past its part's limit is dropped after the
# checks, in order, and counted as a dropped sentence is. Starting numbers, for the owner
# to judge on the example file.
LIMITS: dict[str, int | None] = {
    "opening": 3,
    "exposure": 2,
    "financials": 2,
    "claims": 3,
    "flags": None,
    "missing": None,
}


def _line(line: Line | str) -> str:
    return LINE_LABELS[Line(line).value]


# -- the sources -----------------------------------------------------------------------------


@dataclass
class Source:
    id: str
    kind: str  # fact, score, rule, note, grid, claim, finding, missing
    label: str
    text: str
    # What the screen opens for it, and what tells a later change apart.
    ref: dict[str, Any] = field(default_factory=dict)

    def line(self) -> str:
        return f"[{self.id}] {self.label}: {self.text}"

    def as_json(self) -> dict[str, Any]:
        return {"kind": self.kind, "label": self.label, "text": self.text, "ref": self.ref}


@dataclass
class Sources:
    items: dict[str, Source] = field(default_factory=dict)
    _counts: dict[str, int] = field(default_factory=dict)

    def add(self, prefix: str, kind: str, label: str, text: str, **ref: Any) -> Source:
        n = self._counts.get(prefix, 0) + 1
        self._counts[prefix] = n
        source = Source(f"{prefix}{n}", kind, label, text, ref)
        self.items[source.id] = source
        return source


# -- the checks ------------------------------------------------------------------------------

_IDS = re.compile(r"\[[A-Z]\d+\]")
_FIGURE = re.compile(
    r"(?<![A-Za-z0-9.])(?:\$\s*)?(\d[\d,]*(?:\.\d+)?)"
    r"(?:\s*(million|thousand|billion|bn|[km])(?![A-Za-z]))?(?![A-Za-z\d])",
    re.IGNORECASE,
)
_SCALE = {
    "k": Decimal(1000),
    "thousand": Decimal(1000),
    "m": Decimal(1000000),
    "million": Decimal(1000000),
    "bn": Decimal(1000000000),
    "billion": Decimal(1000000000),
}
_MONTHS = (
    "January", "February", "March", "April", "May", "June", "July", "August", "September",
    "October", "November", "December",
)  # fmt: skip
# A month by name or short name, in any case ("March", "mar", "Sept.").
_MONTH = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
    r"|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
)
_DATE_DMY = re.compile(rf"\b(\d{{1,2}})\s+({_MONTH})\s+(\d{{4}})\b", re.IGNORECASE)
_DATE_MDY = re.compile(rf"\b({_MONTH})\s+(\d{{1,2}}),?\s+(\d{{4}})\b", re.IGNORECASE)
_DATE_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_MONTH_YEAR = re.compile(rf"\b({_MONTH})\s+(\d{{4}})\b", re.IGNORECASE)
# A reference such as a claim number, a class code or a tax ID: hyphenated, with a
# digit. It must be, whole, a reference in a cited source.
_REFERENCE = re.compile(r"(?<![\w-])[A-Za-z0-9]+(?:-[A-Za-z0-9]+)+(?![\w-])")
# A record named by its number in a source's label ("Vehicle group 1", "Location 2,
# building 3"): a name, not a figure, when the label cited says so.
_NAMED = re.compile(r"\b(?:vehicle group|location|building)\s+\d+\b", re.IGNORECASE)
# The grid's fixed period, which is not a figure.
_PERIOD = re.compile(r"\b(?:five|5)[ -](?:policy[ -])?years?\b", re.IGNORECASE)
_NUMBER_WORDS = {
    word: Decimal(n)
    for n, word in enumerate(
        [
            "zero",
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
            "eleven",
            "twelve",
            "thirteen",
            "fourteen",
            "fifteen",
            "sixteen",
            "seventeen",
            "eighteen",
            "nineteen",
            "twenty",
        ]
    )
}
_WORD = re.compile(rf"\b({'|'.join(_NUMBER_WORDS)})\b", re.IGNORECASE)


@dataclass(frozen=True)
class Figure:
    value: Decimal  # negative when written with a minus sign
    # Always zero: a figure must equal its source. Kept so a rounding rule is one place.
    tolerance: Decimal


def _blank(match: re.Match[str]) -> str:
    """What a match is taken out with: spaces of its own length, so every position in the
    rest is its position in the sentence (K11)."""
    return " " * len(match.group(0))


def _figure_matches(text: str) -> list[tuple[Figure, int, int]]:
    """Each figure in `text` with where it starts and ends: from its minus sign or dollar
    sign to its last digit or its scale word ("million", "M")."""
    found = []
    clean = _IDS.sub(_blank, text)
    for match in _FIGURE.finditer(clean):
        digits = match.group(1).rstrip(",").replace(",", "")
        try:
            value = Decimal(digits)
        except InvalidOperation:
            continue
        suffix = (match.group(2) or "").lower()
        value *= _SCALE.get(suffix, Decimal(1))
        # "-$1,234" or the same with U+2212: a minus sign at the start of a word, not a hyphen in a
        # range or a reference.
        at = match.start()
        before = clean[at - 1] if at > 0 else ""
        if before in ("-", "\u2212") and (
            at < 2 or clean[at - 2].isspace() or clean[at - 2] == "("
        ):
            value = -value
            at -= 1
        # A comma after the digits ends the clause, not the figure.
        end = match.end() if match.group(2) else match.start(1) + len(match.group(1).rstrip(","))
        found.append((Figure(value, Decimal(0)), at, end))
    return found


def figures(text: str) -> list[Figure]:
    return [figure for figure, _, _ in _figure_matches(text)]


def _month(name: str) -> int:
    return [m[:3].lower() for m in _MONTHS].index(name[:3].lower()) + 1


def _dates(text: str) -> tuple[set[date], str]:
    """The whole dates written in `text`, and the text with them taken out."""
    found: set[date] = set()

    def take(match: re.Match[str], y: int, m: int, d: int) -> str:
        try:
            found.add(date(y, m, d))
        except ValueError:
            return match.group(0)  # not a date after all: left for the figure check
        return _blank(match)

    text = _DATE_ISO.sub(lambda m: take(m, int(m[1]), int(m[2]), int(m[3])), text)
    text = _DATE_DMY.sub(lambda m: take(m, int(m[3]), _month(m[2]), int(m[1])), text)
    text = _DATE_MDY.sub(lambda m: take(m, int(m[3]), _month(m[1]), int(m[2])), text)
    return found, text


# A code of letters and digits together, six or more: a vehicle's identification number
# (depth contract 14), which a sentence may name only as a source it cites names it.
_CODE = re.compile(r"(?<![\w-])(?=[A-Za-z0-9]*[A-Za-z])(?=[A-Za-z0-9]*\d)[A-Za-z0-9]{6,}(?![\w-])")


def _references(text: str) -> tuple[set[str], str]:
    """The references written in `text` (hyphenated with a digit, or a code of letters and
    digits), and the rest."""
    found: set[str] = set()

    def take(match: re.Match[str]) -> str:
        if not any(ch.isdigit() for ch in match.group(0)):
            return match.group(0)
        found.add(match.group(0).lower())
        return _blank(match)

    return found, _CODE.sub(take, _REFERENCE.sub(take, text))


# Claim and grid sources put these labels immediately before their amounts.
_LOSS_FIELD = r"(paid|incurred|reserved|reserves?)"
_BEFORE_AMOUNT = re.compile(
    rf"\b{_LOSS_FIELD}\b(?:\s+(?:loss(?:es)?|amounts?|was|were|are|is|at|of|an?|"
    r"total(?:ed|l?ing)?|to|about))*\s*[:=]?\s*$",
    re.IGNORECASE,
)
_AFTER_AMOUNT = re.compile(rf"^\s+(?:in\s+)?{_LOSS_FIELD}\b", re.IGNORECASE)
_CLAIM_COUNT = re.compile(r"^\s+(?:(?:open|closed|reported)\s+)?claims?\b", re.IGNORECASE)
_UNREAD_NUMBER = re.compile(
    r"\b(?:thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|billion|trillion)\b",
    re.IGNORECASE,
)


def _loss_field(text: str, start: int, end: int) -> str | None:
    match = _BEFORE_AMOUNT.search(text[:start]) or _AFTER_AMOUNT.match(text[end:])
    if not match:
        return None
    name = match[1].lower()
    return "reserved" if name.startswith("reserve") else name


@dataclass
class _Cited:
    dates: set[date]
    references: set[str]  # every reference in a cited label or text, lower case
    names: set[str]  # records named by number in a cited label, lower case
    values: list[Decimal]
    counts: set[Decimal]
    loss_amounts: dict[str, set[Decimal]]
    money: set[Decimal]


def _cited(sources: Sources, cites: list[str]) -> _Cited:
    dates: set[date] = set()
    values: list[Decimal] = []
    references: set[str] = set()
    counts: set[Decimal] = set()
    money: set[Decimal] = set()
    loss_amounts: dict[str, set[Decimal]] = {}
    claims: set[str] = set()
    for c in dict.fromkeys(cites):
        source = sources.items[c]
        if source.kind == "claim":
            claims.add(str(source.ref.get("loss_id") or c))
        label_dates, label_rest = _dates(source.label)
        text_dates, rest = _dates(source.text)
        dates |= label_dates | text_dates
        references |= _references(label_rest)[0]
        # Only a source's value vouches for a figure; its label names it (a policy year,
        # a building) and holds no value.
        found, rest = _references(rest)
        references |= found
        for figure, start, end in _figure_matches(rest):
            values.append(figure.value)
            if "$" in rest[start:end]:
                money.add(figure.value)
            if source.kind == "grid" and _CLAIM_COUNT.match(rest[end:]):
                counts.add(figure.value)
            # A claim's description after the colon is free text.
            if source.kind == "claim" and ":" in rest[:start]:
                continue
            name = _loss_field(rest, start, end)
            if source.kind == "fact" and not name:
                name = _loss_field(source.label, len(source.label), len(source.label))
            if name:
                loss_amounts.setdefault(name, set()).add(figure.value)
    if claims:
        counts.add(Decimal(len(claims)))
    names = _names(sources.items[c].label for c in cites)
    return _Cited(dates, references, names, values, counts, loss_amounts, money)


def _names(labels: Iterable[str]) -> set[str]:
    """The records named by number in the labels of the sources a sentence cites."""
    return {" ".join(m[0].lower().split()) for label in labels for m in _NAMED.finditer(label)}


@dataclass
class _Reading:
    """A sentence as the check reads it. `rest` is the sentence with every date, month,
    the fixed period, reference and record named by number blanked out, at the same
    length, so what is left are its numbers, each where it stands in the sentence."""

    dates: set[date]
    months: list[re.Match[str]]
    references: set[str]
    rest: str


def _read(text: str, names: set[str]) -> _Reading:
    rest = _IDS.sub(_blank, text)
    written, rest = _dates(rest)
    months = list(_MONTH_YEAR.finditer(rest))
    rest = _MONTH_YEAR.sub(_blank, rest)
    rest = _PERIOD.sub(_blank, rest)
    references, rest = _references(rest)
    rest = _NAMED.sub(
        lambda m: _blank(m) if " ".join(m[0].lower().split()) in names else m[0], rest
    )
    return _Reading(written, months, references, rest)


# A cited value that is a code, not a quantity (a class, NAICS or SIC code, a ZIP code, a
# street number): written in digits alone, it is a reference to K10 and stays plain.
_CODE_LABEL = re.compile(r"\b(?:code|zip|postal|street)\b", re.IGNORECASE)


def numbers(text: str, cited: Iterable[tuple[str, str]]) -> list[dict[str, int]]:
    """Where each number the check reads stands in a kept sentence as shown (K10, K11):
    its figures in digits and its numbers in words, each as the start and end of its
    characters in `text`, counted in code points (Python's own indices). `cited` is the
    label and text of each source it cites: the labels say which records it names by
    number, and a cited code written in digits alone stays plain. Dates, months, the
    fixed period, references and named records are not numbers to the check, so are not
    here. Every number in a kept sentence passed the check; a sentence with one that did
    not was dropped."""
    cited = list(cited)
    codes = {
        digits
        for label, value in cited
        if _CODE_LABEL.search(label)
        for digits in re.findall(r"\d+", value)
    }
    held = Sources()
    ids = [held.add("S", "fact", label, value).id for label, value in cited]
    vouched = _cited(held, ids)
    years = {Decimal(d.year) for d in vouched.dates}
    rest = _read(text, vouched.names).rest
    found = [
        (start, end)
        for figure, start, end in _figure_matches(rest)
        if text[start:end] not in codes
        # A year the check let through only as a cited date's year is a date: plain.
        and (figure.value in vouched.values or figure.value not in years)
    ]
    found += [m.span(1) for m in _WORD.finditer(rest)]
    return [{"start": start, "end": end} for start, end in sorted(found)]


_MONEY = re.compile(r"([-\u2212]?)\$(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?")


def in_millions_text(text: str, cited: Iterable[tuple[str, str]]) -> str:
    """`text` with each amount of a million or more that the check reads as a figure
    written in millions ("$1,250,000" as "$1.25M"), as the
    screens write money. Only an exact shortening, so the sentence says the same figure
    as its source; one that would round, or with a scale word already, is left as it is.
    The check reads "$1.25M" as the same value, so the sentence stays a kept one."""
    out, at = [], 0
    for span in numbers(text, cited):
        start, end = span["start"], span["end"]
        found = _MONEY.fullmatch(text, start, end)
        if found is None:
            continue
        amount = Decimal(found[2].replace(",", "") + (f".{found[3]}" if found[3] else ""))
        # Under a billion only (`in_millions`): the check reads no "B" ("$1.2B"), and a
        # figure it cannot read back is not one to write.
        short = in_millions(amount)
        if short is None:
            continue
        out += [text[at:start], found[1], short]
        at = end
    return "".join(out) + text[at:] if out else text


def with_numbers(sections: dict[str, Any]) -> dict[str, Any]:
    """A summary's sections with the numbers of every sentence: as kept, or worked out
    on reading for a summary kept before they were held (K11), and each amount of a
    million or more written in millions (`in_millions_text`). A copy; the stored
    sections are left as they are."""
    sources = sections.get("sources") or {}

    def marked(sentences: Any) -> list[dict[str, Any]]:
        out = []
        for sentence in sentences or []:
            cited = [
                (str(sources[c]["label"]), str(sources[c]["text"]))
                for c in sentence.get("cites") or []
                if c in sources
            ]
            text = str(sentence.get("text") or "")
            short = in_millions_text(text, cited)
            if short != text or "numbers" not in sentence:
                sentence = {**sentence, "text": short, "numbers": numbers(short, cited)}
            out.append(sentence)
        return out

    return {
        **sections,
        "opening": marked(sections.get("opening")),
        "lines": [
            {**line, **{s: marked(line.get(s)) for s in SECTIONS}}
            for line in sections.get("lines") or []
        ],
        "missing": marked(sections.get("missing")),
    }


def why_dropped(sentence: dict[str, Any], sources: Sources) -> str | None:
    """Why a sentence cannot be kept, or None if it can. Every date, month, reference
    and figure in it must be in a source it cites, exactly; a count may also be the
    number of claims it cites."""
    # Checked as it will be shown: identifiers the model wrote into it taken out.
    text = clean_text(str(sentence.get("text") or ""))
    cites = [str(c).strip().strip("[]") for c in sentence.get("cites") or []]
    if not text:
        return "empty"
    if not cites:
        return "cites nothing"
    unresolved = [c for c in cites if c not in sources.items]
    if unresolved:
        return f"cites {', '.join(unresolved)}, which is not a source"
    cited = _cited(sources, cites)
    reading = _read(text, cited.names)
    for day_ in sorted(reading.dates - cited.dates):
        return f"the date {day_.isoformat()} is not in a cited source"
    for match in reading.months:
        month = _month(match[1])
        if not any(d.month == month and d.year == int(match[2]) for d in cited.dates):
            return f"the month {match[0]} is not in a cited source"
    for reference in sorted(reading.references - cited.references):
        return f"the reference {reference.upper()} is not in a cited source"
    rest = reading.rest
    years = {Decimal(d.year) for d in cited.dates}
    unread = _FIGURE.sub(_blank, rest)
    if "$" in unread:
        return "an amount could not be checked"
    if _UNREAD_NUMBER.search(unread):
        return "a number written in words could not be checked"

    def supported(value: Decimal, start: int, end: int) -> bool:
        if _CLAIM_COUNT.match(rest[end:]):
            return value in cited.counts
        if name := _loss_field(rest, start, end):
            return value in cited.loss_amounts.get(name, set())
        if "$" in rest[start:end]:
            return value in cited.money
        if value in years and re.fullmatch(r"\d{4}", rest[start:end]):
            return True
        return value in cited.values or value in cited.counts

    for figure, start, end in _figure_matches(rest):
        if not supported(figure.value, start, end):
            return f"the figure {figure.value.normalize():f} is not in a cited source"
    for match in _WORD.finditer(rest):
        value = _NUMBER_WORDS[match[1].lower()]
        if not supported(value, match.start(), match.end()):
            return f"the number {match[1].lower()} is not in a cited source"
    return None


def clean_text(text: str) -> str:
    """A kept sentence as shown: any identifier the model wrote into it taken out."""
    return re.sub(r"\s+([.,;:])", r"\1", _IDS.sub("", text)).strip()


@dataclass
class Checked:
    sections: dict[str, Any]
    kept: int
    dropped: int


def check(data: dict[str, Any], submission: Submission, sources: Sources) -> Checked:
    kept = 0
    reasons: list[str] = []
    cited: set[str] = set()

    def keep(
        sentences: Any, part: str, result: list[dict[str, Any]] | None = None, on: str = ""
    ) -> list[dict[str, Any]]:
        """The sentences of one part that pass their checks, up to the part's limit, added
        to `result` (a line's part may come in more than one entry; it keeps one limit)."""
        nonlocal kept
        result = [] if result is None else result
        limit = LIMITS[part]
        for sentence in sentences or []:
            reason = why_dropped(sentence, sources)
            if reason is not None:
                reasons.append(reason)
                continue
            if limit is not None and len(result) >= limit:
                # Passed its checks, but its part already holds as many as it may (K12).
                where = f"the {part}" + (f" of {on}" if on else "")
                reasons.append(f"past the limit of {limit} sentences for {where}")
                continue
            cites = list(dict.fromkeys(str(c).strip().strip("[]") for c in sentence["cites"]))
            cited.update(cites)
            shown = clean_text(str(sentence["text"]))
            cited_sources = [(sources.items[c].label, sources.items[c].text) for c in cites]
            # Where each number stands in the sentence as shown, for the screen (K10, K11).
            result.append({"text": shown, "cites": cites, "numbers": numbers(shown, cited_sources)})
            kept += 1
        return result

    opening = keep(data.get("opening"), "opening")
    by_line: dict[str, dict[str, Any]] = {}
    requested = set(submission.lines)
    for entry in data.get("lines") or []:
        line = str(entry.get("line") or "").strip().lower().replace(" ", "_")
        line = next(
            (x for x in requested if x == line or _line(x).lower() == line.replace("_", " ")), ""
        )
        if not line:
            count = sum(len(entry.get(s) or []) for s in SECTIONS)
            reasons += ["names a line that was not requested"] * count
            continue
        # A line named twice is one line, under one limit for each of its parts (K12).
        held = by_line.setdefault(line, {"line": line, **{s: [] for s in SECTIONS}})
        for s in SECTIONS:
            keep(entry.get(s), s, held[s], _line(line).lower())
    lines = list(by_line.values())
    missing = keep(data.get("missing"), "missing")
    order = [x.value for x in Line]
    lines.sort(key=lambda e: order.index(str(e["line"])))
    return Checked(
        sections={
            "opening": opening,
            "lines": lines,
            "missing": missing,
            "sources": {k: sources.items[k].as_json() for k in sorted(cited, key=_id_order)},
            "dropped": len(reasons),
            "dropped_reasons": reasons,
        },
        kept=kept,
        dropped=len(reasons),
    )


def _id_order(source_id: str) -> tuple[str, int]:
    return (source_id[0], int(source_id[1:]))
