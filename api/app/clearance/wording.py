"""A clearance finding in words, written by code from its basis (never by a model)."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from app.clearance.renewal import LINE_WORDS
from app.enums import ClearanceKind, ClearanceResolution

RESOLUTION_LABELS: dict[ClearanceResolution, str] = {
    ClearanceResolution.SAME_INSURED: "Same insured",
    ClearanceResolution.NOT_THE_SAME: "Not the same insured",
    ClearanceResolution.CARRY_ON: "Carry on",
    ClearanceResolution.BLOCKED_AS_DUPLICATE: "Block as a duplicate",
    ClearanceResolution.THIS_ONE_PROCEEDS: "This one proceeds",
    ClearanceResolution.THE_OTHER_PROCEEDS: "The other proceeds",
}

# How each kind of flag may be resolved, in the order offered, and which submission each
# choice ends as blocked (contract section 3).
CHOICES: dict[ClearanceKind, list[tuple[ClearanceResolution, Literal["this", "other"] | None]]] = {
    ClearanceKind.SAME_INSURED: [
        (ClearanceResolution.SAME_INSURED, None),
        (ClearanceResolution.NOT_THE_SAME, None),
    ],
    ClearanceKind.DUPLICATE: [
        (ClearanceResolution.CARRY_ON, None),
        (ClearanceResolution.BLOCKED_AS_DUPLICATE, "this"),
    ],
    ClearanceKind.COMPETING_BROKER: [
        (ClearanceResolution.THIS_ONE_PROCEEDS, "other"),
        (ClearanceResolution.THE_OTHER_PROCEEDS, "this"),
        (ClearanceResolution.CARRY_ON, None),
    ],
}


def _lines(lines: list[str]) -> str:
    words = [LINE_WORDS.get(line, line).lower() for line in lines]
    words[0] = words[0].capitalize()
    if len(words) == 1:
        return words[0]
    return ", ".join(words[:-1]) + " and " + words[-1]


def date_words(day: date) -> str:
    """A date as the screens write it: "Jan 17, 2027" (web/src/lib/format.ts, formatDate)."""
    return f"{day:%b} {day.day}, {day.year}"


def _date(value: str | None) -> str:
    return date_words(date.fromisoformat(value)) if value else "unknown"


def _tax(verdict: str) -> str:
    return {
        "same": "same tax ID",
        "different": "different tax IDs",
        "missing": "a tax ID is unknown",
    }[verdict]


def _address(verdict: str) -> str:
    return {
        "same": "same address",
        "different": "different addresses",
        "missing": "an address is unknown",
    }[verdict]


def _name(basis: dict[str, Any]) -> str:
    if basis.get("names_equal"):
        return "same name"
    return f"names {round(float(basis.get('name_similarity', 0)) * 100)}% alike"


def why(kind: ClearanceKind, basis: dict[str, Any], by_system: bool = False) -> str:
    """What the finding rests on, in a sentence."""
    if kind == ClearanceKind.SAME_INSURED:
        parts = [_tax(str(basis.get("tax_id"))), _name(basis), _address(str(basis.get("address")))]
        lead = "Same insured" if by_system else "Possibly the same insured"
        tail = " (matched by the system)" if by_system else ""
        return f"{lead}: {', '.join(parts)}{tail}"
    lines = _lines(list(basis.get("lines") or [])) + " on both"
    apart = basis.get("days_apart")
    if apart is None:
        timing = "an effective date is unknown"
    elif apart == 0:
        timing = "the same effective date"
    else:
        timing = f"effective dates {apart} day{'' if apart == 1 else 's'} apart"
    if kind == ClearanceKind.COMPETING_BROKER and basis.get("incumbent"):
        holder = basis.get("incumbent_broker")
        new = (
            basis.get("other_broker")
            if basis.get("incumbent") == "this"
            else basis.get("this_broker")
        )
        return (
            f"Incumbent protected: {holder} holds the expiring policy"
            f" {basis.get('incumbent_policy')} (expires {_date(basis.get('incumbent_expires'))});"
            f" {new} has also submitted, {lines}. Displacing an incumbent needs a broker of"
            " record letter"
        )
    if kind == ClearanceKind.DUPLICATE:
        return (
            f"Duplicate: same insured, same broker ({basis.get('this_broker')}), {lines}, {timing}"
        )
    return (
        f"Competing broker: same insured, {basis.get('this_broker')} here and"
        f" {basis.get('other_broker')} there, {lines}"
        f" (effective {_date(basis.get('this_effective'))}"
        f" and {_date(basis.get('other_effective'))})"
    )


INCUMBENT_KEEPS = "Incumbent keeps the account"
NEW_BROKER = "The new broker proceeds"


def choices(
    kind: ClearanceKind, basis: dict[str, Any], other_ended: bool
) -> list[tuple[ClearanceResolution, str, Literal["this", "other"] | None]]:
    """The ways to resolve a flag, labelled, with which submission each ends as blocked.
    A submission that has already ended (a bound policy) is never ended again."""
    found = []
    for resolution, ends in CHOICES[kind]:
        label = RESOLUTION_LABELS[resolution]
        side = basis.get("incumbent") if kind == ClearanceKind.COMPETING_BROKER else None
        if side and resolution != ClearanceResolution.CARRY_ON:
            keeps = (side == "other") == (resolution == ClearanceResolution.THE_OTHER_PROCEEDS)
            label = INCUMBENT_KEEPS if keeps else NEW_BROKER
        found.append((resolution, label, None if ends == "other" and other_ended else ends))
    # The incumbent's choice first.
    found.sort(key=lambda c: 0 if c[1] == INCUMBENT_KEEPS else 1)
    return found
