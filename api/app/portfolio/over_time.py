"""Over time (docs/screens.md section 12): the quote rate, the bind rate, the share
Preferred and the submissions, by month or by quarter of the effective date, with the
indications beside them. The same filters as every other view; choosing an underwriter
on the bar gives that person's series (the view is read by the roles that read the
portfolio, which may read it by underwriter).

A month with no submissions is still a point, with no rate: a gap is shown, never
skipped. Every point's counts open their submissions, its period held within the bar's.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Iterator
from datetime import date
from typing import Literal

from sqlalchemy.orm import Session

from app.enums import Tier
from app.portfolio import filters
from app.portfolio.book import Entry, read
from app.portfolio.indications import indications, ratio
from app.portfolio.schemas import Count, OverTimeOut, Queue, SeriesPoint
from app.portfolio.views import without_effective_date

By = Literal["month", "quarter"]
# Past this many periods (a date typed decades out) only the periods with submissions are
# points: the gaps between are not drawn.
MOST_PERIODS = 120
_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def period_of(day: date, by: By) -> tuple[str, date, date]:
    """The key, first day and last day of the month or quarter `day` falls in."""
    if by == "month":
        first = date(day.year, day.month, 1)
        key = f"{day.year}-{day.month:02d}"
        months = 1
    else:
        quarter = (day.month - 1) // 3
        first = date(day.year, quarter * 3 + 1, 1)
        key = f"{day.year}-Q{quarter + 1}"
        months = 3
    after = first.month - 1 + months
    if first.year + after // 12 > date.max.year:
        return key, first, date.max
    following = date(first.year + after // 12, after % 12 + 1, 1)
    return key, first, date.fromordinal(following.toordinal() - 1)


def label_of(key: str) -> str:
    year, part = key.split("-")
    if part.startswith("Q"):
        return f"{part} {year}"
    return f"{_MONTHS[int(part) - 1]} {year}"


def periods(start: date, end: date, by: By) -> Iterator[tuple[str, date, date]]:
    """Every month or quarter from the one holding `start` to the one holding `end`."""
    key, first, last = period_of(start, by)
    while first <= end:
        yield key, first, last
        if last >= date.max:
            return
        key, first, last = period_of(date.fromordinal(last.toordinal() + 1), by)


def within(f: filters.PortfolioFilters, first: date, last: date) -> Queue:
    """The period's dates, held within the bar's own, so a link opens only what it
    counted."""
    if f.effective_from and f.effective_from > first:
        first = f.effective_from
    if f.effective_to and f.effective_to < last:
        last = f.effective_to
    return {"effective_from": first.isoformat(), "effective_to": last.isoformat()}


def _count(key: str, label: str, members: list[Entry], queue: Queue) -> Count:
    return Count(key=key, label=label, count=len(members), queue=queue)


def over_time(
    db: Session, organisation_id: uuid.UUID, f: filters.PortfolioFilters, by: By
) -> OverTimeOut:
    entries = read(db, organisation_id, f)
    dated = [e for e in entries if e.effective_date is not None]
    grouped: dict[str, list[Entry]] = defaultdict(list)
    for e in dated:
        assert e.effective_date is not None
        grouped[period_of(e.effective_date, by)[0]].append(e)
    points: list[SeriesPoint] = []
    days = [e.effective_date for e in dated if e.effective_date]
    # The chosen range from edge to edge, so an empty first or last month is drawn as
    # empty; where the range is open, the book's own first or last date closes it.
    start = f.effective_from or (min(days) if days else None)
    end = f.effective_to or (max(days) if days else None)
    if start is not None and end is not None and start <= end:
        spans = []
        for span in periods(start, end, by):
            spans.append(span)
            if len(spans) > MOST_PERIODS:
                # Too many to draw every one: only those with submissions.
                spans = sorted({period_of(d, by) for d in days if start <= d <= end})
                break
        for key, first, last in spans:
            members = grouped.get(key, [])
            queue = within(f, first, last)
            triaged = [e for e in members if e.tier is not None]
            preferred = [e for e in triaged if e.tier == Tier.PREFERRED]
            quoted = [e for e in members if e.quoted]
            bound = [e for e in members if e.bound]
            points.append(
                SeriesPoint(
                    key=key,
                    label=label_of(key),
                    start=first,
                    end=last,
                    submissions=_count("submissions", "Submissions", members, queue),
                    triaged=_count(
                        "triaged", "Tier recorded", triaged, {**queue, "triaged": "true"}
                    ),
                    preferred=_count(
                        "preferred", "Preferred", preferred, {**queue, "tier": "preferred"}
                    ),
                    quoted=_count("quoted", "Quoted", quoted, {**queue, "outcome": "quoted"}),
                    bound=_count("bound", "Bound", bound, {**queue, "outcome": "bound"}),
                    quote_rate=ratio(len(quoted), len(members)),
                    bind_rate=ratio(len(bound), len(quoted)),
                    share_preferred=ratio(len(preferred), len(triaged)),
                    indications=indications(members, queue),
                )
            )
    return OverTimeOut(
        by=by,
        points=points,
        without_effective_date=sum(1 for e in entries if e.effective_date is None)
        if f.effective_from is None and f.effective_to is None
        else without_effective_date(db, organisation_id, f),
        synthetic=sum(1 for e in entries if e.synthetic),
    )
