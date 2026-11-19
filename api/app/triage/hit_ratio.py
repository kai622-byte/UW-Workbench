"""A broker's hit ratio (plan section 9b). `m2c-triage` owns the calculation;
`m2g-portfolio` reads it through `hit_ratio` and `book`.

Quotes bound divided by quotes issued, per broker, over the 24 months before a day. A
submission counts as quoted when it has a quoted outcome in that window, and as bound
when it also has a bound outcome. The adjusted ratio is (binds + k x book average) /
(quotes + k). Below the minimum number of quotes the factor is left out and shown as
"not enough history". The counts are always shown.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import and_, exists, func, select
from sqlalchemy.orm import Session, aliased

from app import clock
from app.enums import OutcomeKind, OutcomeSource
from app.models import Outcome, Submission
from app.triage import settings as score_settings

LEVELS = ("low", "below_average", "average", "above_average", "high")
LEVEL_WORDS = {
    "low": "Low",
    "below_average": "Below average",
    "average": "Average",
    "above_average": "Above average",
    "high": "High",
}


@dataclass(frozen=True)
class Counts:
    binds: int
    quotes: int
    # How many of the quotes come from the synthetic closed history (labelled on screen).
    synthetic: int = 0

    @property
    def ratio(self) -> Decimal | None:
        return Decimal(self.binds) / Decimal(self.quotes) if self.quotes else None


@dataclass(frozen=True)
class HitRatio:
    broker_id: uuid.UUID
    binds: int
    quotes: int
    ratio: Decimal | None
    adjusted_ratio: Decimal | None
    book_average: Decimal | None
    book_binds: int
    book_quotes: int
    # Quotes in the book that come from the synthetic closed history.
    book_synthetic: int
    enough_history: bool
    min_quotes: int
    k: Decimal
    since: date
    until: date
    factor: Decimal | None  # 0 to 100, or None when left out
    level: str | None


def window(as_of: date) -> tuple[date, date]:
    """The 24 months before `as_of`, as (first day, last day)."""
    months = score_settings.HIT_RATIO_MONTHS
    year, month = divmod(as_of.year * 12 + as_of.month - 1 - months, 12)
    try:
        start = as_of.replace(year=year, month=month + 1)
    except ValueError:  # 29 February, or a day the month lacks
        start = date(year, month + 1, 28)
    return start, as_of


def _quoted(organisation_id: uuid.UUID, since: date, until: date):  # type: ignore[no-untyped-def]
    bound = aliased(Outcome)
    is_bound = exists(
        select(bound.id).where(
            bound.organisation_id == organisation_id,
            bound.submission_id == Outcome.submission_id,
            bound.kind == OutcomeKind.BOUND,
            bound.occurred_on <= until,
        )
    )
    return (
        select(
            Submission.broker_id,
            func.count().label("quotes"),
            func.count().filter(is_bound).label("binds"),
            func.count()
            .filter(Outcome.source == OutcomeSource.SYNTHETIC_HISTORY)
            .label("synthetic"),
        )
        .select_from(Outcome)
        .join(Submission, Submission.id == Outcome.submission_id)
        .where(
            Outcome.organisation_id == organisation_id,
            Submission.organisation_id == organisation_id,
            Outcome.kind == OutcomeKind.QUOTED,
            and_(Outcome.occurred_on >= since, Outcome.occurred_on <= until),
        )
        .group_by(Submission.broker_id)
    )


def counts_by_broker(
    db: Session, organisation_id: uuid.UUID, as_of: date
) -> dict[uuid.UUID, Counts]:
    """Every broker's binds and quotes in the window before `as_of`."""
    since, until = window(as_of)
    return {
        row.broker_id: Counts(int(row.binds), int(row.quotes), int(row.synthetic))
        for row in db.execute(_quoted(organisation_id, since, until))
    }


def book(db: Session, organisation_id: uuid.UUID, as_of: date) -> Counts:
    """The whole book's binds and quotes in the window before `as_of`."""
    all_brokers = counts_by_broker(db, organisation_id, as_of).values()
    return Counts(
        sum(c.binds for c in all_brokers),
        sum(c.quotes for c in all_brokers),
        sum(c.synthetic for c in all_brokers),
    )


def level(factor: Decimal | None) -> str | None:
    """The likelihood to bind read from the factor (contract section 6)."""
    if factor is None:
        return None
    if factor < 35:
        return "low"
    if factor < 45:
        return "below_average"
    if factor <= 55:
        return "average"
    if factor <= 65:
        return "above_average"
    return "high"


def factor(adjusted: Decimal, average: Decimal) -> Decimal:
    """50 at the book average, 2 points per percentage point, held between 25 and 75."""
    s = score_settings
    raw = s.HIT_RATIO_MIDDLE + s.HIT_RATIO_POINTS_PER_PERCENT * (adjusted - average) * 100
    held = min(max(raw, s.HIT_RATIO_FLOOR), s.HIT_RATIO_CEILING)
    return held.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def hit_ratio(
    db: Session,
    organisation_id: uuid.UUID,
    broker_id: uuid.UUID,
    *,
    as_of: date | None = None,
    k: Decimal | None = None,
    min_quotes: int | None = None,
    counts: dict[uuid.UUID, Counts] | None = None,
) -> HitRatio:
    """A broker's record before `as_of` (today if none), with k and the minimum from the
    current score settings unless given. `counts` may be passed when many brokers are
    worked out at once."""
    as_of = as_of or clock.today(db, organisation_id)
    if k is None or min_quotes is None:
        current = score_settings.current(db, organisation_id)
        k = k if k is not None else (current.hit_ratio_k if current else Decimal(10))
        if min_quotes is None:
            min_quotes = current.hit_ratio_min_quotes if current else 10
    by_broker = counts if counts is not None else counts_by_broker(db, organisation_id, as_of)
    mine = by_broker.get(broker_id, Counts(0, 0))
    whole = Counts(
        sum(c.binds for c in by_broker.values()), sum(c.quotes for c in by_broker.values())
    )
    average = whole.ratio
    adjusted = None
    if average is not None and mine.quotes + k > 0:
        adjusted = (Decimal(mine.binds) + k * average) / (Decimal(mine.quotes) + k)
    enough = mine.quotes >= min_quotes and average is not None and adjusted is not None
    value = (
        factor(adjusted, average)
        if enough and adjusted is not None and average is not None
        else None
    )
    since, until = window(as_of)
    return HitRatio(
        broker_id=broker_id,
        binds=mine.binds,
        quotes=mine.quotes,
        ratio=mine.ratio,
        adjusted_ratio=adjusted,
        book_average=average,
        book_binds=whole.binds,
        book_quotes=whole.quotes,
        book_synthetic=sum(c.synthetic for c in by_broker.values()),
        enough_history=enough,
        min_quotes=min_quotes,
        k=k,
        since=since,
        until=until,
        factor=value,
        level=level(value),
    )


def percent(value: Decimal | None) -> str:
    if value is None:
        return "unknown"
    return f"{(value * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP)}%"


def record_words(broker_name: str, h: HitRatio) -> str:
    """For example: "Bound 7 of 31 quotes from this broker in the last 24 months (23%).
    Book average 18%." Always with the counts."""
    months = score_settings.HIT_RATIO_MONTHS
    head = (
        f"{broker_name} bound {h.binds} of {h.quotes} quote{'' if h.quotes == 1 else 's'} "
        f"in the last {months} months"
    )
    if h.quotes:
        head += f" ({percent(h.ratio)})"
    book_words = (
        f"Book average {percent(h.book_average)}"
        if h.book_average is not None
        else "No quotes in the book to compare with"
    )
    text = f"{head}. {book_words}."
    if h.book_synthetic:
        text += (
            " Counted from the synthetic closed history."
            if h.book_synthetic == h.book_quotes
            else f" {h.book_synthetic} of the book's quotes are from the synthetic closed history."
        )
    if not h.enough_history:
        text += f" Not enough history: fewer than {h.min_quotes} quotes."
    elif h.adjusted_ratio is not None:
        text += f" Adjusted ratio {percent(h.adjusted_ratio)}."
    return text
