"""The appetite tier (depth contract section 20, T1 to T6 and T11): each line's tier from
the appetite rules that fired on it, and the submission's tier as the average of its
lines' tiers. The one place a tier is worked out; the score, the queue, the replay and
every other reader call it or read what it kept.

A line's tier is the worst of the rules that fired on it, in the order Undesirable, N/A,
Considered, Preferred, so a rule the configuration owner writes for one case can set aside
the grid's cell; with no rule fired it is unknown. The submission's tier averages the lines
that are requested, not dropped and hold a tier with a value: each tier's value is the
score settings' (`tier_values`). N/A has no value and is left out, as is a line whose tier
is unknown, and both are counted. The average is weighted by each line's expiring premium
only when every line in it holds one above zero; otherwise each weighs the same and the
tier says why. It is read back as the tier whose value is nearest, and a result halfway
between two takes the lower.

The lines suggest declining the whole submission (T11) when every line requested, not
dropped and not N/A is Undesirable, and there is at least one. N/A counts for nothing here
either; a line whose tier is unknown counts and is not Undesirable.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from app.enums import Line, RuleOutcome, Tier

WORDS: dict[str, str] = {
    Tier.PREFERRED: "Preferred",
    Tier.CONSIDERED: "Considered",
    Tier.UNDESIRABLE: "Undesirable",
    Tier.NA: "N/A",
    Tier.ATTRACTIVE: "Attractive",
    Tier.CAUTION: "Caution",
    Tier.ADVERSE: "Adverse",
    Tier.NONE: "Unknown",
}
# The appetite guide's tiers, best first, and unknown: the queue's order (T21) puts N/A
# before Undesirable, since N/A suggests nothing.
ORDER: tuple[Tier, ...] = (Tier.PREFERRED, Tier.CONSIDERED, Tier.NA, Tier.UNDESIRABLE, Tier.NONE)
VALUED: tuple[Tier, ...] = (Tier.PREFERRED, Tier.CONSIDERED, Tier.UNDESIRABLE)


def rank(tier: Tier | str) -> int:
    """A tier's place in the queue's order; a kept score's earlier word counts as unknown."""
    found = Tier(tier)
    return ORDER.index(found) if found in ORDER else ORDER.index(Tier.NONE)


# Worst first, for a line on which several rules fired (T4).
_WORST_FIRST: tuple[Tier, ...] = (Tier.UNDESIRABLE, Tier.NA, Tier.CONSIDERED, Tier.PREFERRED)
OUTCOME_TIER: dict[RuleOutcome, Tier] = {
    RuleOutcome.PREFER: Tier.PREFERRED,
    RuleOutcome.CONSIDER: Tier.CONSIDERED,
    RuleOutcome.NA: Tier.NA,
    RuleOutcome.DECLINE: Tier.UNDESIRABLE,
}
FIRST_VALUES: dict[str, Decimal] = {
    Tier.PREFERRED: Decimal(3),
    Tier.CONSIDERED: Decimal(2),
    Tier.UNDESIRABLE: Decimal(1),
}


def word(tier: Tier | str | None) -> str:
    """A tier in the appetite guide's words, or a kept score's earlier word."""
    return WORDS[Tier(tier or Tier.NONE)]


def of_outcome(outcome: RuleOutcome | str) -> Tier:
    """The tier an appetite rule's outcome gives a line; a comment gives none."""
    return OUTCOME_TIER.get(RuleOutcome(outcome), Tier.NONE)


def worst(tiers: Iterable[Tier | str]) -> Tier:
    """The worst of the tiers the rules gave a line, or unknown when none fired."""
    held = {Tier(t) for t in tiers}
    return next((t for t in _WORST_FIRST if t in held), Tier.NONE)


FILLED: tuple[Tier, ...] = (Tier.PREFERRED, Tier.CONSIDERED, Tier.UNDESIRABLE, Tier.NA)


@dataclass(frozen=True)
class Mark:
    """Where a tier stands in a sentence written by code, so the screen draws those words
    as the tier's mark and never looks for them: `text[start:end]`, counted in characters
    (code points), ending with the tier's word. `line` is the line the words name, or None
    for the tier alone."""

    start: int
    end: int
    tier: Tier
    line: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {"start": self.start, "end": self.end, "tier": self.tier.value, "line": self.line}


def check_marks(text: str, marks: Sequence[Mark]) -> None:
    """Refuses marks out of order or overlapping, outside the text, of a tier with no fill,
    or not ending with their tier's word."""
    at = 0
    for mark in marks:
        if mark.start < at or mark.end <= mark.start:
            raise ValueError(f"the mark at {mark.start} to {mark.end} is out of order or overlaps")
        if mark.end > len(text):
            raise ValueError(f"the mark at {mark.start} to {mark.end} is outside the text")
        if mark.tier not in FILLED:
            raise ValueError(f"the mark at {mark.start} is of {mark.tier.value}, which has no fill")
        if not text[mark.start : mark.end].endswith(word(mark.tier)):
            raise ValueError(f"the mark at {mark.start} does not end with {word(mark.tier)!r}")
        at = mark.end


@dataclass(frozen=True)
class Worded:
    """A sentence written by code, with where each tier stands in it."""

    text: str
    marks: tuple[Mark, ...] = ()

    def __post_init__(self) -> None:
        check_marks(self.text, self.marks)

    def after(self, prefix: str) -> Worded:
        """The sentence with `prefix` written before it, its marks moved along."""
        n = len(prefix)
        return Worded(
            prefix + self.text,
            tuple(replace(m, start=m.start + n, end=m.end + n) for m in self.marks),
        )


@dataclass
class Sentence:
    """A sentence written piece by piece, each tier's place taken as it is written."""

    text: str = ""
    marks: list[Mark] = field(default_factory=list)

    def add(self, words: str) -> Sentence:
        self.text += words
        return self

    def mark(self, words: str, tier: Tier | str, line: str | None = None) -> Sentence:
        start = len(self.text)
        self.text += words
        self.marks.append(Mark(start, len(self.text), Tier(tier), line))
        return self

    def done(self) -> Worded:
        return Worded(self.text, tuple(self.marks))


@dataclass(frozen=True)
class Premium:
    """A line's expiring premium as held, never checked against anything (T7)."""

    amount: Decimal | None
    source: str | None = None
    estimated: bool = False
    fact_id: str | None = None
    # A person gave or confirmed it; a reader's figure no person has confirmed is not.
    confirmed: bool = True
    # A value is held that cannot be read as an amount: missing, never zero.
    unreadable: bool = False


@dataclass(frozen=True)
class LineIn:
    line: str
    label: str
    tier: Tier
    premium: Premium | None = None


@dataclass
class Average:
    """What `average` found: the tier, the lines in it with their values and weights,
    the lines left out with why, and why it was not weighted when it was not."""

    tier: Tier
    value: Decimal | None
    weighted: bool
    why_not_weighted: str | None
    estimates: int
    lines: list[dict[str, Any]]
    left_out: list[dict[str, Any]]
    # Weights that are a reader's figures no person has confirmed (T9).
    unconfirmed: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "tier": self.tier.value,
            "word": word(self.tier),
            "value": None if self.value is None else str(_q(self.value)),
            "weighted": self.weighted,
            "why_not_weighted": self.why_not_weighted,
            "estimates": self.estimates,
            "unconfirmed": self.unconfirmed,
            "lines": self.lines,
            "left_out": self.left_out,
            "words": self.words(),
        }

    def words(self) -> str:
        """The tier in a sentence, written by code."""
        return self.worded().text

    def worded(self) -> Worded:
        """The tier in a sentence, with where the submission's tier and each line's stand."""
        if self.value is None:
            if self.tier == Tier.NA:
                return (
                    Sentence()
                    .mark(word(Tier.NA), Tier.NA)
                    .add(": every line requested is N/A for this class.")
                    .done()
                )
            if not self.lines and not self.left_out:
                return Worded("Unknown: no line is requested.")
            if self.left_out and all(x["why"] == "dropped" for x in self.left_out):
                return Worded("Unknown: every line requested was dropped.")
            return Worded("Unknown: no line requested has a tier with a value.")
        sentence = Sentence().mark(word(self.tier), self.tier)
        sentence.add(": the tier of " if len(self.lines) == 1 else ": the average of ")
        for index, x in enumerate(self.lines):
            if index:
                sentence.add(", ")
            sentence.mark(f"{x['label'].lower()} {x['word']}", x["tier"], x["line"])
        if len(self.lines) == 1:
            return sentence.add(", the one line with a value.").done()
        how = (
            "weighted by each line's expiring premium"
            if self.weighted
            else f"each line weighing the same ({self.why_not_weighted})"
        )
        said = []
        if self.weighted and self.estimates:
            said.append(
                f"{self.estimates} of the weights "
                + ("is an estimate" if self.estimates == 1 else "are estimates")
            )
        if self.weighted and self.unconfirmed:
            said.append(
                f"{self.unconfirmed} "
                + (
                    "is a figure a reader gave that no person has confirmed"
                    if self.unconfirmed == 1
                    else "are figures a reader gave that no person has confirmed"
                )
            )
        tail = "; " + " and ".join(said) if said else ""
        return sentence.add(f", {how}{tail}.").done()


def _q(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def nearest(value: Decimal, values: Mapping[str, Decimal]) -> Tier:
    """The tier whose value is nearest `value`; halfway between two takes the lower."""
    ranked = sorted(
        ((abs(value - Decimal(v)), Decimal(v), Tier(t)) for t, v in values.items()),
        key=lambda x: (x[0], x[1]),
    )
    return ranked[0][2]


def _why_unweighted(held: list[LineIn]) -> str | None:
    """Why the average is plain, naming the lines; None when every line has a weight."""
    unreadable = [x.label.lower() for x in held if x.premium and x.premium.unreadable]
    if unreadable:
        return f"the expiring premium of {_and(unreadable)} cannot be read as an amount"
    missing = [x.label.lower() for x in held if x.premium is None or x.premium.amount is None]
    if missing and len(missing) == len(held):
        return "no line has an expiring premium"
    if missing:
        has = "has" if len(missing) == 1 else "have"
        return f"{_and(missing)} {has} no expiring premium"
    zero = [x.label.lower() for x in held if x.premium and x.premium.amount == 0]
    if zero:
        return f"the expiring premium of {_and(zero)} is zero"
    below = [x.label.lower() for x in held if x.premium and (x.premium.amount or 0) < 0]
    if below:
        return f"the expiring premium of {_and(below)} is below zero"
    return None


def _and(items: list[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def average(
    lines: list[LineIn], values: Mapping[str, Decimal], dropped: Iterable[str] = ()
) -> Average:
    """The submission's tier from its requested lines (T5, T6). `dropped` lines are left
    out with why; so are N/A lines and lines with no tier."""
    gone = set(dropped)
    held: list[LineIn] = []
    left_out: list[dict[str, Any]] = []
    for x in lines:
        if x.line in gone:
            left_out.append({"line": x.line, "label": x.label, "why": "dropped"})
        elif x.tier == Tier.NA:
            left_out.append({"line": x.line, "label": x.label, "why": "N/A"})
        elif x.tier not in VALUED or x.tier.value not in values:
            left_out.append({"line": x.line, "label": x.label, "why": "no tier"})
        else:
            held.append(x)
    if not held:
        requested = [x for x in lines if x.line not in gone]
        every_na = bool(requested) and all(x.tier == Tier.NA for x in requested)
        return Average(Tier.NA if every_na else Tier.NONE, None, False, None, 0, [], left_out)
    why = _why_unweighted(held) if len(held) > 1 else None
    weighted = why is None and len(held) > 1
    total = Decimal(0)
    weight_sum = Decimal(0)
    rows: list[dict[str, Any]] = []
    for x in held:
        value = Decimal(values[x.tier.value])
        weight = x.premium.amount if weighted and x.premium and x.premium.amount else Decimal(1)
        total += value * weight
        weight_sum += weight
        rows.append(
            {
                "line": x.line,
                "label": x.label,
                "tier": x.tier.value,
                "word": word(x.tier),
                "value": str(value),
                "weight": str(weight),
            }
        )
    result = total / weight_sum
    estimates = sum(1 for x in held if weighted and x.premium and x.premium.estimated)
    unconfirmed = sum(1 for x in held if weighted and x.premium and not x.premium.confirmed)
    return Average(
        nearest(result, {t: Decimal(values[t]) for t in values if t in VALUED}),
        result,
        weighted,
        why,
        estimates,
        rows,
        left_out,
        unconfirmed,
    )


def every_line_undesirable(lines: Iterable[LineIn], dropped: Iterable[str] = ()) -> bool:
    gone = set(dropped)
    counted = [x.tier for x in lines if x.line not in gone and x.tier != Tier.NA]
    return bool(counted) and all(tier == Tier.UNDESIRABLE for tier in counted)


def line_order(line: str) -> int:
    return [x.value for x in Line].index(line)
