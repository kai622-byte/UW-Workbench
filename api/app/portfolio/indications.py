"""Indications as a metric of their own (the owner, 22 November 2026; `m5g-portfolio`).

The count of submissions indicated (a recorded outcome of the kind `indicated`,
`m5e-handoff`) and the ratios between indications and quotes: indicated to quoted (the
share of indications that became a quote), indicated to bound, and quoted per indication.
An indication is never a quote: the quote rate, the bind rate and the hit ratio stay on
quoted outcomes. These are reporting figures only; no rule, score, weight or likelihood
reads them, and the indicated figure itself is in none of them.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal

from app.enums import OutcomeKind
from app.portfolio import cuts
from app.portfolio.book import Entry
from app.portfolio.schemas import Count, IndicationsOut, Queue, RatioOut


def ratio(part: int, whole: int) -> RatioOut:
    """`part` of `whole`, with both counts, so the figure says what it rests on. None
    when there is nothing to divide by."""
    value = (
        (Decimal(part) / Decimal(whole)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        if whole
        else None
    )
    return RatioOut(value=value, part=part, whole=whole)


def indications(entries: Sequence[Entry], queue: Queue) -> IndicationsOut:
    """The indication figures of `entries`; `queue` is what opens all of them (a row's
    own filters), to which each count adds its own."""
    indicated = [e for e in entries if e.indicated]
    then_quoted = sum(1 for e in indicated if e.quoted)
    then_bound = sum(1 for e in indicated if e.bound)
    quoted = sum(1 for e in entries if e.quoted)
    return IndicationsOut(
        indicated=Count(
            key="indicated",
            label="Indicated",
            count=len(indicated),
            queue={**queue, "outcome": OutcomeKind.INDICATED.value},
        ),
        indicated_quoted=Count(
            key="indicated_quoted",
            label="Indicated, then quoted",
            count=then_quoted,
            queue=cuts.joined(queue, cuts.outcomes(OutcomeKind.INDICATED, OutcomeKind.QUOTED)),
        ),
        indicated_bound=Count(
            key="indicated_bound",
            label="Indicated, then bound",
            count=then_bound,
            queue=cuts.joined(queue, cuts.outcomes(OutcomeKind.INDICATED, OutcomeKind.BOUND)),
        ),
        quoted=Count(
            key="quoted",
            label="Quoted",
            count=quoted,
            queue={**queue, "outcome": OutcomeKind.QUOTED.value},
        ),
        to_quoted=ratio(then_quoted, len(indicated)),
        to_bound=ratio(then_bound, len(indicated)),
        quoted_per_indication=ratio(quoted, len(indicated)),
    )
