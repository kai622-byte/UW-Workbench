"""Times between milestones, from the event record (depth contract section 5).

For each submission, the first time of each milestone: received (the submission's own
received time), extracted, cleared, triaged, in review, completed (handed off ready for
rating), quoted, and closed (bound, lost, withdrawn, declined or blocked). From received
to each, the days it took:

- **Weekends are shown as they fall**: days are calendar days, with no business-day
  arithmetic.
- **Waiting on the broker is taken out** and shown apart: the time between a
  `waiting_started` for the broker and the `waiting_ended` after it (or now, while it
  waits) that falls inside the span.
- **Unknown is never zero.** A submission that reached a milestone with no time for it
  (the seeded history carries only received, quoted and the ending) is counted as unknown
  beside the figure, never as a time of nought.

The quote and bind ratios beside them are the portfolio's, counted as plan 9b counts
them. Nothing here changes a rule, a weight or a score.
"""

from __future__ import annotations

import itertools
import statistics
import uuid
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock
from app.enums import EventKind, Line, Stage, Tier
from app.models import BrokerOffice, Event, Submission
from app.operations.schemas import (
    By,
    OperationsOut,
    OperationsRow,
    SpreadOut,
    StepOut,
    WaitingOut,
)
from app.people import summaries as people_summaries
from app.portfolio import filters
from app.portfolio.book import Entry, read
from app.portfolio.indications import indications, ratio
from app.portfolio.over_time import label_of, period_of, within
from app.portfolio.schemas import Count, Queue
from app.rules.values import LINE_LABELS
from app.triage import tiers

MILESTONES: tuple[str, ...] = (
    "received", "extracted", "cleared", "triaged", "in_review", "completed", "quoted", "closed",
)  # fmt: skip
LABELS = {
    "received": "Received",
    "extracted": "Extracted",
    "cleared": "Cleared",
    "triaged": "Triaged",
    "in_review": "In review",
    "completed": "Completed",
    "quoted": "Quoted",
    "closed": "Closed",
}
_KINDS: dict[EventKind, str] = {
    EventKind.EXTRACTED: "extracted",
    EventKind.CLEARED: "cleared",
    EventKind.TRIAGED: "triaged",
    EventKind.MOVED_TO_REVIEW: "in_review",
    EventKind.COMPLETED: "completed",
    EventKind.QUOTED: "quoted",
    EventKind.BOUND: "closed",
    EventKind.LOST: "closed",
    EventKind.WITHDRAWN: "closed",
    EventKind.DECLINED: "closed",
    EventKind.BLOCKED: "closed",
}
_STAGES: dict[str, Stage] = {
    "extracted": Stage.EXTRACTED,
    "cleared": Stage.CLEARED,
    "triaged": Stage.TRIAGED,
    "in_review": Stage.IN_REVIEW,
    "completed": Stage.READY_FOR_RATING,
}
_DAY = Decimal(86400)


@dataclass
class Timing:
    """One submission's milestones: the first time of each it has, which it reached, and
    its spans waiting on the broker."""

    times: dict[str, datetime] = field(default_factory=dict)
    reached: set[str] = field(default_factory=set)
    waits: list[tuple[datetime, datetime]] = field(default_factory=list)

    def waited(self, start: datetime, end: datetime) -> Decimal:
        """Days waiting on the broker between `start` and `end`."""
        seconds = sum(
            max(0.0, (min(end, b) - max(start, a)).total_seconds()) for a, b in self.waits
        )
        return Decimal(seconds) / _DAY

    def days(self, start: str, end: str) -> Decimal | None:
        """Calendar days from `start` to `end`, waiting on the broker taken out; None when
        either time is unknown, or the end is recorded before the start (a time that
        cannot be right is unknown, never nought)."""
        a, b = self.times.get(start), self.times.get(end)
        if a is None or b is None or b < a:
            return None
        elapsed = Decimal((b - a).total_seconds()) / _DAY - self.waited(a, b)
        return max(Decimal(0), elapsed)

    def state(self, milestone: str) -> str:
        """known (a time from received), unknown (reached, with no usable time), or not
        reached."""
        if self.days("received", milestone) is not None:
            return "known"
        reached = milestone in self.reached or milestone in self.times
        return "unknown" if reached else "not reached"


def timings(
    db: Session, organisation_id: uuid.UUID, entries: Sequence[Entry]
) -> dict[uuid.UUID, Timing]:
    """Every entry's milestones, from `event` and the submission's received time."""
    ids = [e.id for e in entries]
    if not ids:
        return {}
    out = {e.id: Timing() for e in entries}
    for sid, received in db.execute(
        select(Submission.id, Submission.received_at).where(
            Submission.organisation_id == organisation_id, Submission.id.in_(ids)
        )
    ):
        out[sid].times["received"] = received
    started: dict[uuid.UUID, datetime] = {}
    rows = db.execute(
        select(Event.submission_id, Event.kind, Event.occurred_at, Event.measures)
        .where(
            Event.organisation_id == organisation_id,
            Event.submission_id.in_(ids),
            Event.kind.in_([*_KINDS, EventKind.WAITING_STARTED, EventKind.WAITING_ENDED]),
        )
        .order_by(Event.occurred_at, Event.id)
    )
    for sid, kind, at, measures in rows:
        t = out[sid]
        if kind in (EventKind.WAITING_STARTED, EventKind.WAITING_ENDED):
            if (measures or {}).get("party", "broker") != "broker":
                continue
            if kind == EventKind.WAITING_STARTED:
                started.setdefault(sid, at)
            elif sid in started:
                t.waits.append((started.pop(sid), at))
            continue
        t.times.setdefault(_KINDS[EventKind(kind)], at)
    now = clock.now(db, organisation_id)
    for sid, since in started.items():  # still waiting
        out[sid].waits.append((since, now))
    for e in entries:
        t = out[e.id]
        t.reached = {m for m, stage in _STAGES.items() if stage in e.reached}
        t.reached.add("received")
        if e.quoted:
            t.reached.add("quoted")
        if e.stage in filters.ENDINGS:
            t.reached.add("closed")
        t.reached |= set(t.times)
    return out


def _round(value: float | Decimal | None) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(value)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def spread(
    values: list[Decimal], unknown: int, queue: Queue, known_cut: str, unknown_cut: str
) -> SpreadOut:
    """The median and the middle half of `values`, with the counts behind them."""
    from app.portfolio.cuts import joined

    median = low = high = None
    if values:
        floats = sorted(float(v) for v in values)
        median = statistics.median(floats)
        if len(floats) > 1:
            q = statistics.quantiles(floats, n=4, method="inclusive")
            low, high = q[0], q[2]
        else:
            low = high = floats[0]
    return SpreadOut(
        known=Count(key="known", label="Known", count=len(values),
                    queue=joined(queue, known_cut)),
        unknown=Count(key="unknown", label="Unknown", count=unknown,
                      queue=joined(queue, unknown_cut)),
        median=_round(median),
        low=_round(low),
        high=_round(high),
    )  # fmt: skip


def _row(
    key: str, label: str, members: list[Entry], timed: dict[uuid.UUID, Timing], queue: Queue
) -> OperationsRow:
    times: dict[str, SpreadOut] = {}
    for m in MILESTONES[1:]:
        values = [d for e in members if (d := timed[e.id].days("received", m)) is not None]
        unknown = sum(1 for e in members if timed[e.id].state(m) == "unknown")
        times[m] = spread(values, unknown, queue, f"ops:{m}", f"ops:{m}:unknown")
    waits = [w for e in members if (w := _waited_total(timed[e.id])) > 0]
    quoted = [e for e in members if e.quoted]
    bound = [e for e in members if e.bound]
    from app.portfolio.cuts import joined

    return OperationsRow(
        key=key,
        label=label,
        submissions=Count(key="submissions", label="Submissions", count=len(members), queue=queue),
        times=times,
        waiting=WaitingOut(
            waited=Count(
                key="waited",
                label="Waited on the broker",
                count=len(waits),
                queue=joined(queue, "ops:waited"),
            ),
            median=_round(statistics.median(float(w) for w in waits)) if waits else None,
        ),
        quoted=Count(
            key="quoted", label="Quoted", count=len(quoted), queue={**queue, "outcome": "quoted"}
        ),
        bound=Count(
            key="bound", label="Bound", count=len(bound), queue={**queue, "outcome": "bound"}
        ),
        quote_rate=ratio(len(quoted), len(members)),
        bind_rate=ratio(len(bound), len(quoted)),
        indications=indications(members, queue),
    )


def _waited_total(t: Timing) -> Decimal:
    start = t.times.get("received")
    if start is None or not t.waits:
        return Decimal(0)
    end = t.times.get("closed") or max(b for _, b in t.waits)
    return t.waited(start, end)


def _groups(
    db: Session, organisation_id: uuid.UUID, f: filters.PortfolioFilters, by: By,
    entries: Sequence[Entry],
) -> list[tuple[str, str, list[Entry], Queue]]:  # fmt: skip
    """The rows of a breakdown: key, label, members and the queue that opens them."""
    from app.portfolio.views import TIER_LABELS, industry_names, row_queue

    grouped: dict[str, list[Entry]] = defaultdict(list)
    keys: Callable[[Entry], list[str]]
    if by == "line":
        keys = lambda e: [line.value for line in e.lines]  # noqa: E731
    elif by == "industry_type":
        keys = lambda e: [e.industry.key if e.industry else "unknown"]  # noqa: E731
    elif by == "tier":
        keys = lambda e: [e.tier.value if e.tier else "not_triaged"]  # noqa: E731
    elif by == "broker":
        keys = lambda e: [str(e.broker_id)]  # noqa: E731
    elif by == "office":
        keys = lambda e: [f"{e.broker_id}:{e.office_id or 'none'}"]  # noqa: E731
    elif by == "underwriter":
        keys = lambda e: [str(e.underwriter_id) if e.underwriter_id else "unassigned"]  # noqa: E731
    else:
        keys = lambda e: [  # noqa: E731
            period_of(e.effective_date, "month")[0] if e.effective_date else "unknown"
        ]
    for e in entries:
        for k in keys(e):
            grouped[k].append(e)

    names: dict[str, str] = {}
    offices: dict[str, str] = {}
    if by == "industry_type":
        names = industry_names(db, organisation_id)
    elif by in ("broker", "office"):
        from app.models import Broker

        names = {
            str(b.id): b.name
            for b in db.scalars(select(Broker).where(Broker.organisation_id == organisation_id))
        }
        offices = {
            str(o.id): o.name
            for o in db.scalars(
                select(BrokerOffice).where(BrokerOffice.organisation_id == organisation_id)
            )
        }
    elif by == "underwriter":
        people = people_summaries(
            db, [e.underwriter_id for e in entries if e.underwriter_id], organisation_id
        )
        names = {str(k): v.name for k, v in people.items()}

    out: list[tuple[str, str, list[Entry], Queue]] = []
    for key, members in grouped.items():
        queue: Queue
        if by == "line":
            label, queue = LINE_LABELS[key], row_queue(f, "line", key)
        elif by == "industry_type":
            label = names.get(key, "unknown") if key != "unknown" else "unknown"
            queue = {"industry_type": key}
        elif by == "tier":
            label = TIER_LABELS[key]
            queue = {"triaged": "false"} if key == "not_triaged" else {"tier": key}
        elif by == "broker":
            label, queue = names.get(key, key), {"broker_id": key}
        elif by == "office":
            broker, _, office = key.partition(":")
            if office == "none":
                label = f"{names.get(broker, broker)}: no office known"
                queue = {"broker_id": broker, "cut": "office:none"}
            else:
                label = f"{offices.get(office, office)} ({names.get(broker, broker)})"
                queue = {"broker_id": broker, "office_id": office}
        elif by == "underwriter":
            label = "Unassigned" if key == "unassigned" else names.get(key, key)
            queue = {"unassigned": "true"} if key == "unassigned" else {"underwriter_id": key}
        else:
            if key == "unknown":
                label, queue = "No effective date", {"cut": "dated:none"}
            else:
                _, first, last = period_of(
                    next(e.effective_date for e in members if e.effective_date), "month"
                )
                label, queue = label_of(key), within(f, first, last)
        out.append((key, label, members, queue))
    if by == "month":
        out.sort(key=lambda r: (r[0] == "unknown", r[0]), reverse=False)
    elif by == "tier":
        order = [*(t.value for t in tiers.ORDER), *(t.value for t in Tier), "not_triaged"]
        out.sort(key=lambda r: order.index(r[0]))
    elif by == "line":
        order = [line.value for line in Line]
        out.sort(key=lambda r: order.index(r[0]))
    else:
        out.sort(key=lambda r: (r[0] in ("unknown", "unassigned"), -len(r[2]), r[1]))
    return out


def operations(
    db: Session, organisation_id: uuid.UUID, f: filters.PortfolioFilters, by: By
) -> OperationsOut:
    """The times and ratios of the submissions `f` selects, for the view and by `by`."""
    entries = read(db, organisation_id, f)
    timed = timings(db, organisation_id, entries)
    rows = [
        _row(key, label, members, timed, queue)
        for key, label, members, queue in _groups(db, organisation_id, f, by, entries)
    ]
    steps = []
    for start, end in itertools.pairwise(MILESTONES):
        values = [d for e in entries if (d := timed[e.id].days(start, end)) is not None]
        unknown = sum(
            1
            for e in entries
            if timed[e.id].state(end) != "not reached"
            and timed[e.id].state(start) != "not reached"
            and timed[e.id].days(start, end) is None
        )
        steps.append(
            StepOut(
                start=start,
                end=end,
                spread=spread(
                    values, unknown, {}, f"ops:{start}:{end}", f"ops:{start}:{end}:unknown"
                ),
            )
        )
    return OperationsOut(
        by=by,
        milestones=list(MILESTONES),
        labels=LABELS,
        whole=_row("all", "Every submission in the view", entries, timed, {}),
        rows=rows,
        steps=steps,
        synthetic=sum(1 for e in entries if e.synthetic),
    )


def _in(t: Timing, args: list[str]) -> bool:
    if args == ["waited"]:
        return _waited_total(t) > 0
    if len(args) == 1:
        return t.state(args[0]) == "known"
    if len(args) == 2 and args[1] == "unknown":
        return t.state(args[0]) == "unknown"
    start, end = args[0], args[1]
    known = t.days(start, end) is not None
    if len(args) == 3:  # a step's unknown: both reached, a time missing
        return not known and t.state(start) != "not reached" and t.state(end) != "not reached"
    return known


def members(db: Session, organisation_id: uuid.UUID, args: list[str]) -> set[uuid.UUID]:
    """The `ops` cut: `<milestone>` (its time known), `<milestone>:unknown`, `<a>:<b>` (a
    step known), `<a>:<b>:unknown`, or `waited` (waited on the broker)."""
    from app.portfolio.cuts import BadCut

    names = [a for a in args if a != "unknown"]
    valid = (args == ["waited"]) or (
        1 <= len(names) <= 2
        and all(n in MILESTONES for n in names)
        and len(args) - len(names) <= 1
        and (len(args) == len(names) or args[-1] == "unknown")
    )
    if not valid:
        raise BadCut("ops needs one or two milestones, then unknown if wanted, or waited")
    entries = read(db, organisation_id, filters.PortfolioFilters())
    return {sid for sid, t in timings(db, organisation_id, entries).items() if _in(t, args)}
