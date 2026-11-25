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
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import and_, exists, func, select
from sqlalchemy.orm import Session, aliased

from app import clock
from app.enums import OutcomeKind, OutcomeSource
from app.models import Insured, Outcome, Producer, SicMapping, Submission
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


def window(as_of: date, months: int | None = None) -> tuple[date, date]:
    """The 24 months (or `months`) before `as_of`, as (first day, last day)."""
    months = months or score_settings.HIT_RATIO_MONTHS
    year, month = divmod(as_of.year * 12 + as_of.month - 1 - months, 12)
    try:
        start = as_of.replace(year=year, month=month + 1)
    except ValueError:  # 29 February, or a day the month lacks
        start = date(year, month + 1, 28)
    return start, as_of


# A record is grouped by the broker (section 9b, what the score reads), the broker's
# office or the industry type (m5c-triage, shown with their own counts).
def _key(organisation_id: uuid.UUID, by: str, version_id: uuid.UUID | None):  # type: ignore[no-untyped-def]
    if by == "broker":
        return Submission.broker_id
    if by == "office":
        # The closed history names the producer, whose office stands for the submission's.
        producer_office = (
            select(Producer.office_id)
            .where(
                Producer.id == Submission.producer_id,
                Producer.organisation_id == organisation_id,
            )
            .correlate(Submission)
            .scalar_subquery()
        )
        return func.coalesce(Submission.office_id, producer_office)
    if by == "industry_type":
        return (
            select(SicMapping.industry_type_key)
            .join(Insured, Insured.sic_code == SicMapping.sic_code)
            .where(
                Insured.id == Submission.insured_id,
                SicMapping.version_id == version_id,
                SicMapping.organisation_id == organisation_id,
            )
            .correlate(Submission)
            .limit(1)
            .scalar_subquery()
        )
    raise ValueError(f"Unknown grouping {by}")


def _quoted(  # type: ignore[no-untyped-def]
    organisation_id: uuid.UUID,
    since: date,
    until: date,
    by: str = "broker",
    version_id: uuid.UUID | None = None,
):
    key = _key(organisation_id, by, version_id).label("key")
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
            key,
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
        .group_by(key)
    )


# -- the book read once, for work over many submissions (a replay) ----------------------


@dataclass
class _Quote:
    broker_id: Any
    office_id: Any
    sic_code: str | None
    quoted_on: date
    bound_on: list[date]
    synthetic: bool


@dataclass
class Book:
    """Every quoted outcome of an organisation, read once. While one is in use (`reading`),
    the counts below are worked out from it instead of asking the database each time:
    the same figures, for a replay that scores hundreds of submissions."""

    organisation_id: uuid.UUID
    quotes: list[_Quote]
    industries: dict[Any, dict[str, str]] = field(default_factory=dict)

    @staticmethod
    def read(db: Session, organisation_id: uuid.UUID) -> Book:
        bound: dict[uuid.UUID, list[date]] = {}
        for sid, day in db.execute(
            select(Outcome.submission_id, Outcome.occurred_on).where(
                Outcome.organisation_id == organisation_id, Outcome.kind == OutcomeKind.BOUND
            )
        ):
            bound.setdefault(sid, []).append(day)
        rows = db.execute(
            select(
                Submission.id,
                Submission.broker_id,
                _key(organisation_id, "office", None).label("office"),
                Insured.sic_code,
                Outcome.occurred_on,
                Outcome.source,
            )
            .select_from(Outcome)
            .join(Submission, Submission.id == Outcome.submission_id)
            .join(Insured, Insured.id == Submission.insured_id)
            .where(
                Outcome.organisation_id == organisation_id,
                Submission.organisation_id == organisation_id,
                Outcome.kind == OutcomeKind.QUOTED,
            )
        ).all()
        return Book(
            organisation_id,
            [
                _Quote(
                    r.broker_id,
                    r.office,
                    r.sic_code,
                    r.occurred_on,
                    bound.get(r.id, []),
                    r.source == OutcomeSource.SYNTHETIC_HISTORY,
                )
                for r in rows
            ],
        )

    def _industry(self, db: Session, version_id: Any, sic: str | None) -> str | None:
        if version_id not in self.industries:
            mapped = db.execute(
                select(SicMapping.sic_code, SicMapping.industry_type_key).where(
                    SicMapping.version_id == version_id,
                    SicMapping.organisation_id == self.organisation_id,
                )
            )
            self.industries[version_id] = {str(code): str(key) for code, key in mapped}
        return self.industries[version_id].get(sic) if sic else None

    def counts(
        self, db: Session, since: date, until: date, by: str, version_id: Any
    ) -> dict[Any, Counts]:
        found: dict[Any, list[int]] = {}
        for q in self.quotes:
            if not since <= q.quoted_on <= until:
                continue
            if by == "broker":
                key = q.broker_id
            elif by == "office":
                key = q.office_id
            elif by == "industry_type":
                key = self._industry(db, version_id, q.sic_code)
            else:
                raise ValueError(f"Unknown grouping {by}")
            cell = found.setdefault(key, [0, 0, 0])
            cell[1] += 1
            cell[0] += any(day <= until for day in q.bound_on)
            cell[2] += q.synthetic
        return {k: Counts(v[0], v[1], v[2]) for k, v in found.items()}


_BOOK: ContextVar[Book | None] = ContextVar("hit_ratio_book", default=None)


@contextmanager
def reading(db: Session, organisation_id: uuid.UUID) -> Iterator[Book]:
    """Work hit ratios out from the book read once, for the duration of the block."""
    book = Book.read(db, organisation_id)
    token = _BOOK.set(book)
    try:
        yield book
    finally:
        _BOOK.reset(token)


def _from_book(organisation_id: uuid.UUID) -> Book | None:
    book = _BOOK.get()
    return book if book is not None and book.organisation_id == organisation_id else None


def counts_by_broker(
    db: Session, organisation_id: uuid.UUID, as_of: date
) -> dict[uuid.UUID, Counts]:
    """Every broker's binds and quotes in the window before `as_of`."""
    since, until = window(as_of)
    book = _from_book(organisation_id)
    if book is not None:
        return book.counts(db, since, until, "broker", None)
    return {
        row.key: Counts(int(row.binds), int(row.quotes), int(row.synthetic))
        for row in db.execute(_quoted(organisation_id, since, until))
    }


def counts_by(
    db: Session,
    organisation_id: uuid.UUID,
    as_of: date,
    by: str,
    version_id: uuid.UUID | None = None,
    months: int | None = None,
) -> dict[Any, Counts]:
    """Binds and quotes in the window before `as_of`, grouped by broker, office or
    industry type (under the appetite version `version_id`). Quotes with no office or no
    industry type are grouped under None, and still count in the book."""
    since, until = window(as_of, months)
    book = _from_book(organisation_id)
    if book is not None:
        return book.counts(db, since, until, by, version_id)
    return {
        row.key: Counts(int(row.binds), int(row.quotes), int(row.synthetic))
        for row in db.execute(_quoted(organisation_id, since, until, by, version_id))
    }


@dataclass(frozen=True)
class GroupRecord:
    """One office's or industry type's record, worked out as section 9b works out a
    broker's: the adjusted ratio, and "not enough history" below the minimum."""

    key: Any
    binds: int
    quotes: int
    ratio: Decimal | None
    adjusted_ratio: Decimal | None
    enough_history: bool
    factor: Decimal | None
    level: str | None


def record_of(
    key: Any, counts: Counts, book_counts: Counts, k: Decimal, min_quotes: int
) -> GroupRecord:
    """A group's record against the book, with k and the minimum of the score settings."""
    average = book_counts.ratio
    adjusted = adjusted_ratio(counts, average, k)
    enough = counts.quotes >= min_quotes and adjusted is not None and average is not None
    value = (
        factor(adjusted, average)
        if enough and adjusted is not None and average is not None
        else None
    )
    return GroupRecord(
        key=key,
        binds=counts.binds,
        quotes=counts.quotes,
        ratio=counts.ratio,
        adjusted_ratio=adjusted,
        enough_history=enough,
        factor=value,
        level=level(value),
    )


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


def adjusted_ratio(counts: Counts, average: Decimal | None, k: Decimal) -> Decimal | None:
    """Section 9b's adjusted ratio: (binds + k x book average) / (quotes + k), the record
    drawn toward the book average as if it held k more quotes at that average. The one
    place it is worked out: the caller brings the counts, the average and the k of its
    own window. None where there is no ratio to give: a book with no quotes has no
    average, and with quotes + k at zero or below there is nothing to divide by."""
    # Written as "not above zero", not "zero or below": a k that is not a number is
    # neither, and must give no ratio.
    if average is None or not counts.quotes + k > 0:
        return None
    return (Decimal(counts.binds) + k * average) / (Decimal(counts.quotes) + k)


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
    adjusted = adjusted_ratio(mine, average, k)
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
