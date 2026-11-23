"""Size bands (exposure research 6.4, decision E14): the risks in a view by the size of one
measure of one line, with the count and the exposure in each band.

The cut points are suggested by code, never a model, from the spread of the measure across
the risks in the view: equal shares of the risks, each cut rounded to a round figure, five
bands unless the view holds too few risks. A person may move them; the cuts in use are
part of the view's address, so a saved view keeps its bands and two people on the same
address see the same ones. A view on suggested bands says so, because its bands move as
the book does.

A risk whose total is only "at least" (a row lacks its amount) is in no band: it is
counted under "unknown", never put in the band its known part would suggest.
"""

from __future__ import annotations

import math
import uuid
from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import unquote

from sqlalchemy.orm import Session

from app.portfolio import filters
from app.portfolio.book import read
from app.portfolio.exposure import Held, Key, combined, encode, held_all
from app.portfolio.schemas import BandOut, BandsOut, Count

UNKNOWN = "unknown"
BANDS = 5
# Fewer risks than this and the view has fewer bands: one for each five risks.
SMALL = 25


class BadBands(ValueError):
    pass


# The largest and smallest figure a cut may be: far beyond any book, and small enough that
# writing it out (`_text`) cannot run away with memory (`1e999999999` is finite).
LARGEST = 15
SMALLEST = -12


def in_reach(value: Decimal) -> bool:
    """A finite figure written out in a few dozen digits at most."""
    return value.is_finite() and (value.is_zero() or SMALLEST <= value.adjusted() <= LARGEST)


def round_figure(value: Decimal) -> Decimal:
    """`value` to two significant figures (1,234,567 to 1,200,000; 0.0347 to 0.035)."""
    if value <= 0:
        return Decimal(0)
    places = 1 - math.floor(math.log10(value))
    step = Decimal(1).scaleb(-places)
    return (value / step).quantize(Decimal(1), rounding=ROUND_HALF_UP) * step


def suggest(values: Sequence[Decimal]) -> list[Decimal]:
    """Cut points giving equal shares of the risks, rounded, five bands unless the view
    is small. The same values always give the same cuts."""
    known = sorted(values)
    n = len(known)
    count = BANDS if n >= SMALL else min(BANDS, n // 5)
    if count < 2:
        return []
    cuts: list[Decimal] = []
    for i in range(1, count):
        # Written out plainly: 1200000, not 1.2E+6.
        cut = Decimal(format(round_figure(known[min(n - 1, round(i * n / count))]), "f"))
        if cut > known[0] and (not cuts or cut > cuts[-1]):
            cuts.append(cut)
    return cuts


def parse(text: str | None) -> list[Decimal] | None:
    """Cuts from the view's address (`1200000,3400000`), in order; None when not given."""
    if not text:
        return None
    try:
        given = [Decimal(part) for part in text.split(",") if part.strip()]
        if any(not in_reach(c) for c in given):
            raise BadBands("cuts are numbers below 10^15, not NaN or infinity")
        cuts = sorted(set(given))
    except (ArithmeticError, TypeError, ValueError) as error:
        raise BadBands(f"not a number in {text!r}") from error
    if not cuts or any(not c.is_finite() or c < 0 for c in cuts) or len(cuts) > 20:
        raise BadBands("cuts are up to twenty numbers, none below zero")
    return cuts


def band_of(value: Decimal, cuts: Sequence[Decimal]) -> int:
    """Which band `value` is in: band i holds cut[i-1] <= value < cut[i]."""
    return sum(1 for c in cuts if value >= c)


def _text(value: Decimal | None) -> str:
    return "" if value is None else format(value.normalize(), "f")


def band_cut(key: Key, low: Decimal | None, high: Decimal | None) -> str:
    return "band:" + encode(*key, _text(low), _text(high))


def unknown_cut(key: Key) -> str:
    return "band:" + encode(*key, UNKNOWN, "")


def _in_band(h: Held, key: Key, low: Decimal | None, high: Decimal | None) -> bool:
    total = h.total.get(key)
    if total is None or total.value is None:
        return False
    return (low is None or total.value >= low) and (high is None or total.value < high)


def members(db: Session, organisation_id: uuid.UUID, args: list[str]) -> set[uuid.UUID]:
    """The `band` cut: the risks in one band, or the risks whose size is unknown."""
    from app.portfolio.cuts import BadCut

    if len(args) != 5:
        raise BadCut("band needs line, measure, unit, low and high")
    line, measure, unit, low_text, high_text = (unquote(a) for a in args)
    key = (line, measure, unit)
    entries = read(db, organisation_id, filters.PortfolioFilters())
    helds = held_all(db, organisation_id, entries)
    if low_text == UNKNOWN:
        return {sid for sid, h in helds.items() if key in h.total and h.total[key].value is None}
    try:
        low = Decimal(low_text) if low_text else None
        high = Decimal(high_text) if high_text else None
    except ArithmeticError as error:
        raise BadCut("band limits are numbers") from error
    if any(v is not None and not in_reach(v) for v in (low, high)):
        raise BadCut("band limits are numbers below 10^15")
    return {sid for sid, h in helds.items() if _in_band(h, key, low, high)}


def bands(key: Key, helds: dict[uuid.UUID, Held], chosen: list[Decimal] | None) -> BandsOut:
    """The risks holding `key` by band of their total: on `chosen` cuts, or suggested."""
    having = {sid: h.total[key] for sid, h in helds.items() if key in h.total}
    known = {sid: t.value for sid, t in having.items() if t.value is not None}
    cuts = chosen if chosen is not None else suggest(list(known.values()))
    edges: list[Decimal | None] = [None, *cuts, None]
    rows: list[BandOut] = []
    for i in range(len(cuts) + 1):
        low, high = edges[i], edges[i + 1]
        inside = [sid for sid, v in known.items() if band_of(v, cuts) == i]
        rows.append(
            BandOut(
                key=str(i),
                low=low,
                high=high,
                risks=Count(
                    key=str(i), label="Risks", count=len(inside),
                    queue={"cut": band_cut(key, low, high)},
                ),
                amount=combined(having[sid] for sid in inside),
            )
        )  # fmt: skip
    unknown = [sid for sid in having if sid not in known]
    return BandsOut(
        suggested=chosen is None,
        cuts=cuts,
        bands=rows,
        unknown=BandOut(
            key=UNKNOWN,
            low=None,
            high=None,
            risks=Count(
                key=UNKNOWN, label="Risks", count=len(unknown), queue={"cut": unknown_cut(key)}
            ),
            amount=combined(having[sid] for sid in unknown),
        ),
    )
