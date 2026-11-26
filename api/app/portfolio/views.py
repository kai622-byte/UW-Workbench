"""The five views, each worked out from the same filtered entries (`book.read`).

Rates are shares of counts, never of premium. A rate whose denominator is zero is
None, shown as "no quotes" or "no submissions", never as 0%.
"""

from __future__ import annotations

import uuid
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from dataclasses import replace
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import clock
from app.enums import Line, OutcomeKind, ScoreState, Stage, TargetDimension, TargetMeasure, Tier
from app.models import Broker, BrokerOffice, IndustryType, PortfolioTarget, Producer, Submission
from app.people import names as people_names
from app.people import summaries as people_summaries
from app.portfolio import filters
from app.portfolio.book import Entry, read
from app.portfolio.indications import indications
from app.portfolio.schemas import (
    Count,
    ExposureRow,
    ExposuresOut,
    FlowStep,
    Measure,
    MixRow,
    MonthRow,
    OverviewOut,
    PremiumOut,
    ProducerPage,
    ProducerRow,
    Queue,
    TargetsViewOut,
    TeamOut,
    TeamRow,
)
from app.rules.industry import current_appetite_version
from app.rules.values import LINE_LABELS
from app.schemas import BrokerSummary, FunnelOut, HitRatioOut, StageCount
from app.triage import hit_ratio as hr
from app.workflow import OPEN_STAGES, STAGE_LABELS

UNKNOWN = filters.UNKNOWN
TIER_LABELS: dict[str, str] = {
    Tier.PREFERRED: "Preferred",
    Tier.CONSIDERED: "Considered",
    Tier.UNDESIRABLE: "Undesirable",
    Tier.NA: "N/A",
    Tier.ATTRACTIVE: "Attractive",
    Tier.CAUTION: "Caution",
    Tier.ADVERSE: "Adverse",
    Tier.NONE: "No tier",
    "not_triaged": "Not yet triaged",
}
SCORE_STATE_LABELS: dict[str, str] = {
    ScoreState.SCORED: "Scored",
    ScoreState.NEEDS_INFORMATION: "Needs information",
    ScoreState.DECLINE_SUGGESTED: "Decline suggested",
    "not_triaged": "Not yet triaged",
}
NOT_TRIAGED: Queue = {"triaged": "false"}
_EARLIER_TIERS = (Tier.ATTRACTIVE, Tier.CAUTION, Tier.ADVERSE, Tier.NONE)


def _tier_keys(entries: Iterable[Entry]) -> list[str]:
    """The tiers a breakdown lists: the words scores have had so far, and each of the
    appetite guide's tiers once a score holds it, then "not_triaged"."""
    held = {e.tier for e in entries if e.tier}
    shown = [t.value for t in Tier if t in _EARLIER_TIERS or t in held]
    return [*shown, "not_triaged"]


def row_queue(f: filters.PortfolioFilters, key: str, value: str) -> Queue:
    """The queue filter for a row of a breakdown. A submission has several lines and
    states, so a line or state row narrows the bar's own (`and_line`, `and_state`)
    rather than replacing it."""
    if key == "line" and f.line and f.line.value != value:
        return {"and_line": value}
    if key == "state" and f.state and f.state != value:
        return {"and_state": value}
    return {key: value}


def rate(part: int, whole: int) -> Decimal | None:
    if not whole:
        return None
    return (Decimal(part) / Decimal(whole)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


# -- overview --------------------------------------------------------------------------


def overview(db: Session, organisation_id: uuid.UUID, f: filters.PortfolioFilters) -> OverviewOut:
    entries = read(db, organisation_id, f)
    total = len(entries)
    flow: list[FlowStep] = []
    previous: int | None = None
    for stage in filters.PIPELINE:
        count = sum(1 for e in entries if stage in e.reached)
        queue = {} if stage == Stage.RECEIVED else {"reached": stage.value}
        flow.append(
            FlowStep(
                key=stage.value,
                label=STAGE_LABELS[stage],
                count=count,
                queue=queue,
                carried=rate(count, previous) if previous is not None else None,
            )
        )
        previous = count
    quoted = sum(1 for e in entries if e.quoted)
    bound = sum(1 for e in entries if e.bound)
    flow.append(
        FlowStep(
            key="quoted",
            label="Quoted",
            count=quoted,
            queue={"outcome": "quoted"},
            carried=rate(quoted, previous or 0),
        )
    )
    flow.append(
        FlowStep(
            key="bound",
            label="Bound",
            count=bound,
            queue={"outcome": "bound"},
            carried=rate(bound, quoted),
        )
    )

    stages = Counter(e.stage for e in entries)
    now = [
        Count(
            key="open",
            label="Open",
            count=sum(stages[s] for s in OPEN_STAGES),
            queue={"open": "true"},
        )
    ] + [
        Count(key=s.value, label=STAGE_LABELS[s], count=stages[s], queue={"stage": s.value})
        for s in filters.ENDINGS
    ]
    tiers = Counter(e.tier.value if e.tier else "not_triaged" for e in entries)
    by_tier = [
        Count(
            key=key,
            label=TIER_LABELS[key],
            count=tiers[key],
            queue=NOT_TRIAGED if key == "not_triaged" else {"tier": key},
        )
        for key in _tier_keys(entries)
    ]
    states = Counter(e.score_state.value if e.score_state else "not_triaged" for e in entries)
    by_state = [
        Count(
            key=key,
            label=SCORE_STATE_LABELS[key],
            count=states[key],
            queue=NOT_TRIAGED if key == "not_triaged" else {"score_state": key},
        )
        for key in (*(s.value for s in ScoreState), "not_triaged")
    ]
    return OverviewOut(
        total=total,
        synthetic=sum(1 for e in entries if e.synthetic),
        without_effective_date=without_effective_date(db, organisation_id, f),
        funnel=FunnelOut(
            stages=[StageCount(stage=Stage(s.key), label=s.label, count=s.count) for s in flow[:6]],
            quoted=quoted,
            bound=bound,
        ),
        flow=flow,
        quote_rate=rate(quoted, total),
        bind_rate=rate(bound, quoted),
        declined=Count(
            key="declined",
            label=STAGE_LABELS[Stage.DECLINED],
            count=stages[Stage.DECLINED],
            queue={"stage": Stage.DECLINED.value},
        ),
        now=now,
        by_tier=by_tier,
        by_score_state=by_state,
        premiums=premiums(db, organisation_id, entries),
        indications=indications(entries, {}),
    )


def without_effective_date(
    db: Session, organisation_id: uuid.UUID, f: filters.PortfolioFilters
) -> int:
    if f.effective_from is None and f.effective_to is None:
        return 0
    unbounded = replace(f, effective_from=None, effective_to=None)
    return (
        db.scalar(
            select(func.count())
            .select_from(Submission)
            .where(
                *filters.conditions(db, organisation_id, unbounded),
                Submission.effective_date.is_(None),
            )
        )
        or 0
    )


def premiums(db: Session, organisation_id: uuid.UUID, entries: Iterable[Entry]) -> list[PremiumOut]:
    """Each premium an outcome recorded, as it was reported. Nothing is added up."""
    # An indicated figure is not a reported premium (DP2): left out.
    found = [
        (e, o)
        for e in entries
        for o in e.outcomes
        if o.premium is not None and o.kind != OutcomeKind.INDICATED
    ]
    people = people_names(db, (o.recorded_by_user_id for _, o in found), organisation_id)
    return [
        PremiumOut(
            submission_id=e.id,
            reference=e.reference,
            kind=o.kind,
            premium=o.premium,
            occurred_on=o.occurred_on,
            source=o.source,
            recorded_by=people.get(o.recorded_by_user_id) if o.recorded_by_user_id else None,
        )
        for e, o in found
        if o.premium is not None
    ]


# -- exposures -------------------------------------------------------------------------

MEASURES: dict[str, tuple[str, bool, Line | None]] = {
    # key: (label, money, the line it belongs to)
    "submissions": ("Submissions", False, None),
    "bound": ("Bound policies", False, None),
    "annual_revenue": ("Annual revenue", True, None),
    "annual_payroll": ("Annual payroll", True, None),
    "total_insured_value": ("Total insured value", True, Line.PROPERTY),
    "vehicles": ("Vehicles", False, Line.COMMERCIAL_AUTO),
    "premises": ("Premises", False, None),
}


def _value(entry: Entry, measure: Measure) -> Decimal | None:
    if measure == "submissions":
        return Decimal(1)
    if measure == "bound":
        return Decimal(1 if entry.bound else 0)
    found: Decimal | int | None = getattr(entry, measure)
    return None if found is None else Decimal(found)


def exposures(
    db: Session, organisation_id: uuid.UUID, f: filters.PortfolioFilters, measure: Measure
) -> ExposuresOut:
    entries = read(db, organisation_id, f)
    label, money, line = MEASURES[measure]
    applies = [e for e in entries if line is None or line in e.lines]
    # Submissions and bound policies are never missing; the other measures can be.
    lack: Queue = {} if measure in ("submissions", "bound") else {"lacking": measure}
    lacking = [e for e in applies if _value(e, measure) is None]

    segment_of = industry_segments(db, organisation_id)

    def rows(keys_of: Callable[[Entry], list[tuple[str, str]]], name: str) -> list[ExposureRow]:
        grouped: dict[tuple[str, str], list[Entry]] = defaultdict(list)
        for e in entries:
            for pair in keys_of(e):
                grouped[pair].append(e)
        out = []
        for (key, row_label), members in grouped.items():
            known = [
                v
                for e in members
                if line is None or line in e.lines
                for v in [_value(e, measure)]
                if v is not None
            ]
            out.append(
                ExposureRow(
                    key=key,
                    label=row_label,
                    segment=segment_of.get(key) if name == "industry_type" else None,
                    submissions=len(members),
                    value=sum(known, Decimal(0)),
                    lacking=sum(
                        1
                        for e in members
                        if (line is None or line in e.lines) and _value(e, measure) is None
                    ),
                    queue=row_queue(f, name, key),
                    lacking_queue={**row_queue(f, name, key), **lack},
                )
            )
        # Largest first; "unknown" always last.
        out.sort(key=lambda r: (r.key == UNKNOWN, -r.value, r.label))
        return out

    return ExposuresOut(
        measure=measure,
        label=label,
        money=money,
        submissions=len(entries),
        value=sum((v for e in applies for v in [_value(e, measure)] if v is not None), Decimal(0)),
        lacking=len(lacking),
        lacking_queue=lack,
        not_applicable=len(entries) - len(applies),
        applies_to=line,
        synthetic=sum(1 for e in entries if e.synthetic),
        by_state=rows(_state_keys, "state"),
        by_industry_type=rows(_industry_keys, "industry_type"),
        segments=sorted(set(segment_of.values())),
    )


def _state_keys(entry: Entry) -> list[tuple[str, str]]:
    return [(s, s) for s in sorted(entry.states)] or [(UNKNOWN, "Unknown")]


def _industry_keys(entry: Entry) -> list[tuple[str, str]]:
    if entry.industry is None:
        return [(UNKNOWN, "Unknown")]
    return [(entry.industry.key, entry.industry.name)]


# -- the mix against targets -----------------------------------------------------------


def year_gone(year: int, as_of: date) -> tuple[int, int]:
    """The days of `year` gone on `as_of` (today counted) and the days in the year: all
    of a past year, none of one to come."""
    first, last = date(year, 1, 1), date(year, 12, 31)
    days = (last - first).days + 1
    if as_of < first:
        return 0, days
    if as_of > last:
        return days, days
    return (as_of - first).days + 1, days


def expected(target: int | None, gone: int, days: int) -> int | None:
    """The year's target times the share of the year gone, in counts (rounded)."""
    if target is None:
        return None
    return int((Decimal(target) * gone / days).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def targets_view(
    db: Session,
    organisation_id: uuid.UUID,
    f: filters.PortfolioFilters,
    year: int,
    as_of: date | None = None,
) -> TargetsViewOut:
    """Counts by line, industry type and governing state for submissions effective in
    `year` (the other filters apply), each beside its target for that year and what the
    target expects by `as_of` (the organisation's today unless given)."""
    as_of = as_of or clock.today(db, organisation_id)
    gone, days = year_gone(year, as_of)
    in_year = replace(f, effective_from=date(year, 1, 1), effective_to=date(year, 12, 31))
    entries = read(db, organisation_id, in_year)
    targets = {
        (t.dimension, t.key, t.measure): t.target
        for t in db.scalars(
            select(PortfolioTarget).where(
                PortfolioTarget.organisation_id == organisation_id, PortfolioTarget.year == year
            )
        )
    }
    period = {"effective_from": f"{year}-01-01", "effective_to": f"{year}-12-31"}

    def row(dimension: TargetDimension, key: str, label: str, members: list[Entry]) -> MixRow:
        queue = {**period, **row_queue(f, dimension.value, key)}
        target_submissions = targets.get((dimension, key, TargetMeasure.SUBMISSIONS))
        target_bound = targets.get((dimension, key, TargetMeasure.BOUND))
        return MixRow(
            dimension=dimension,
            key=key,
            label=label,
            submissions=len(members),
            bound=sum(1 for e in members if e.bound),
            target_submissions=target_submissions,
            target_bound=target_bound,
            expected_submissions=expected(target_submissions, gone, days),
            expected_bound=expected(target_bound, gone, days),
            segment=segment_of.get(key) if dimension == TargetDimension.INDUSTRY_TYPE else None,
            submissions_queue=queue,
            bound_queue={**queue, "outcome": "bound"},
        )

    rows = [
        row(TargetDimension.LINE, line.value, LINE_LABELS[line.value],
            [e for e in entries if line in e.lines])
        for line in Line
    ]  # fmt: skip
    names = industry_names(db, organisation_id)
    segment_of = industry_segments(db, organisation_id)
    by_industry: dict[str, list[Entry]] = defaultdict(list)
    for e in entries:
        by_industry[e.industry.key if e.industry else UNKNOWN].append(e)
    targeted_industries = {k for (d, k, _) in targets if d == TargetDimension.INDUSTRY_TYPE}
    for key in sorted(set(names) | set(by_industry) | targeted_industries,
                      key=lambda k: (k == UNKNOWN, names.get(k, k))):  # fmt: skip
        label = "Unknown" if key == UNKNOWN else names.get(key, key)
        rows.append(row(TargetDimension.INDUSTRY_TYPE, key, label, by_industry.get(key, [])))
    by_state: dict[str, list[Entry]] = defaultdict(list)
    for e in entries:
        for key, _ in _state_keys(e):
            by_state[key].append(e)
    targeted_states = {k for (d, k, _) in targets if d == TargetDimension.STATE}
    for key in sorted(set(by_state) | targeted_states, key=lambda k: (k == UNKNOWN, k)):
        label = "Unknown" if key == UNKNOWN else key
        rows.append(row(TargetDimension.STATE, key, label, by_state.get(key, [])))
    return TargetsViewOut(
        year=year,
        as_of=as_of,
        days_gone=gone,
        days_in_year=days,
        year_gone=(Decimal(gone) / days).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP),
        synthetic=sum(1 for e in entries if e.synthetic),
        rows=rows,
        segments=sorted(set(segment_of.values())),
    )


def industry_segments(db: Session, organisation_id: uuid.UUID) -> dict[str, str]:
    """The current appetite version's industry types' segments, by key."""
    version = current_appetite_version(db, organisation_id)
    if version is None:
        return {}
    return dict(
        db.execute(
            select(IndustryType.key, IndustryType.segment).where(
                IndustryType.version_id == version.id
            )
        ).all()
    )


def industry_names(db: Session, organisation_id: uuid.UUID) -> dict[str, str]:
    """The current appetite version's industry types, by key."""
    version = current_appetite_version(db, organisation_id)
    if version is None:
        return {}
    return dict(
        db.execute(
            select(IndustryType.key, IndustryType.name).where(IndustryType.version_id == version.id)
        ).all()
    )


# -- team ------------------------------------------------------------------------------


def _counts(members: list[Entry]) -> tuple[int, int, int]:
    return len(members), sum(1 for e in members if e.quoted), sum(1 for e in members if e.bound)


def team(db: Session, organisation_id: uuid.UUID, f: filters.PortfolioFilters) -> TeamOut:
    entries = read(db, organisation_id, f)
    grouped: dict[uuid.UUID | None, list[Entry]] = defaultdict(list)
    for e in entries:
        grouped[e.underwriter_id].append(e)
    people = people_summaries(db, grouped, organisation_id)
    rows: list[TeamRow] = []
    for key, members in sorted(
        grouped.items(),
        key=lambda kv: (kv[0] is None, p.name if kv[0] and (p := people.get(kv[0])) else ""),
    ):
        submissions, quoted, bound = _counts(members)
        queue: Queue = {"underwriter_id": str(key)} if key else {"unassigned": "true"}
        rows.append(
            TeamRow(
                underwriter=people.get(key) if key else None,
                submissions=submissions,
                quoted=quoted,
                bound=bound,
                quote_rate=rate(quoted, submissions),
                bind_rate=rate(bound, quoted),
                queue=queue,
                quoted_queue={**queue, "outcome": "quoted"},
                bound_queue={**queue, "outcome": "bound"},
            )
        )
    named = [r for r in rows if r.underwriter is not None]
    submissions, quoted, bound = _counts(entries)
    return TeamOut(
        rows=rows,
        average_submissions=(
            (Decimal(sum(r.submissions for r in named)) / len(named)).quantize(Decimal("0.1"))
            if named
            else None
        ),
        average_quote_rate=rate(quoted, submissions),
        average_bind_rate=rate(bound, quoted),
        synthetic=sum(1 for e in entries if e.synthetic),
    )


def months(db: Session, organisation_id: uuid.UUID, f: filters.PortfolioFilters) -> list[MonthRow]:
    """One underwriter's submissions (as `f` selects them) by month of effective date and
    tier, newest first."""
    entries = read(db, organisation_id, f)
    keys = _tier_keys(entries)
    grouped: dict[str, list[Entry]] = defaultdict(list)
    for e in entries:
        if e.effective_date is not None:
            grouped[e.effective_date.strftime("%Y-%m")].append(e)
    out = []
    for month, members in sorted(grouped.items(), reverse=True):
        year, number = (int(x) for x in month.split("-"))
        last = date(year + number // 12, number % 12 + 1, 1).toordinal() - 1
        # The month, held within the bar's own period, so its link opens only what it counts.
        start, end = date(year, number, 1), date.fromordinal(last)
        if f.effective_from and f.effective_from > start:
            start = f.effective_from
        if f.effective_to and f.effective_to < end:
            end = f.effective_to
        period = {"effective_from": start.isoformat(), "effective_to": end.isoformat()}
        tiers = Counter(e.tier.value if e.tier else "not_triaged" for e in members)
        out.append(
            MonthRow(
                month=month,
                total=len(members),
                queue=period,
                by_tier=[
                    Count(
                        key=key,
                        label=TIER_LABELS[key],
                        count=tiers[key],
                        queue={
                            **period,
                            **(NOT_TRIAGED if key == "not_triaged" else {"tier": key}),
                        },
                    )
                    for key in keys
                ],
            )
        )
    return out


# -- producers -------------------------------------------------------------------------

ProducerSort = Literal[
    "name", "broker", "submissions", "quoted", "bound", "quote_rate", "bind_rate",
    "bound_of_submissions",
]  # fmt: skip


def _producer_row(
    key: uuid.UUID | None, name: str, broker: BrokerSummary, members: list[Entry], queue: Queue
) -> ProducerRow:
    submissions, quoted, bound = _counts(members)
    return ProducerRow(
        id=key,
        name=name,
        broker=broker,
        submissions=submissions,
        quoted=quoted,
        bound=bound,
        quote_rate=rate(quoted, submissions),
        bind_rate=rate(bound, quoted),
        bound_of_submissions=rate(bound, submissions),
        queue=queue,
        quoted_queue={**queue, "outcome": "quoted"},
        bound_queue={**queue, "outcome": "bound"},
        indications=indications(members, queue),
    )


def _page(
    rows: list[ProducerRow],
    *,
    q: str | None,
    sort: ProducerSort,
    order: Literal["asc", "desc"],
    page: int,
    page_size: int,
    synthetic: int,
) -> ProducerPage:
    if q and q.strip():
        needle = q.strip().lower()
        rows = [r for r in rows if needle in r.name.lower() or needle in r.broker.name.lower()]

    def key(r: ProducerRow) -> tuple[bool, object]:
        if sort == "name":
            return False, r.name.lower()
        if sort == "broker":
            return False, (r.broker.name.lower(), r.name.lower())
        value = getattr(r, sort)
        # Rates without a denominator go last either way.
        return value is None, value if value is not None else 0

    known = sorted((r for r in rows if key(r)[0] is False), key=lambda r: key(r)[1],  # type: ignore[arg-type, return-value]
                   reverse=order == "desc")  # fmt: skip
    rows = known + [r for r in rows if key(r)[0] is True]
    start = (page - 1) * page_size
    return ProducerPage(
        items=rows[start : start + page_size],
        total=len(rows),
        page=page,
        page_size=page_size,
        synthetic=synthetic,
    )


def brokers(
    db: Session,
    organisation_id: uuid.UUID,
    f: filters.PortfolioFilters,
    *,
    as_of: date,
    q: str | None = None,
    sort: ProducerSort = "submissions",
    order: Literal["asc", "desc"] = "desc",
    page: int = 1,
    page_size: int = 50,
) -> ProducerPage:
    """Each broker with submissions in the view, its rates, and its hit ratio as triage
    works it out: the 24 months before `as_of`, whatever the filters (plan 9b)."""
    entries = read(db, organisation_id, f)
    grouped: dict[uuid.UUID, list[Entry]] = defaultdict(list)
    for e in entries:
        grouped[e.broker_id].append(e)
    known = {
        b.id: b for b in db.scalars(select(Broker).where(Broker.organisation_id == organisation_id))
    }
    counts = hr.counts_by_broker(db, organisation_id, as_of)
    rows = []
    for broker_id, members in grouped.items():
        broker = known[broker_id]
        summary = BrokerSummary.model_validate(broker)
        row = _producer_row(broker_id, broker.name, summary, members, {"broker_id": str(broker_id)})
        h = hr.hit_ratio(db, organisation_id, broker_id, as_of=as_of, counts=counts)
        row.hit_ratio = HitRatioOut(
            broker_id=broker_id,
            binds=h.binds,
            quotes=h.quotes,
            ratio=h.ratio,
            adjusted_ratio=h.adjusted_ratio,
            book_average=h.book_average,
            level=h.level,
            enough_history=h.enough_history,
        )
        row.hit_ratio_words = hr.record_words(broker.name, h)
        rows.append(row)
    return _page(
        rows,
        q=q,
        sort=sort,
        order=order,
        page=page,
        page_size=page_size,
        synthetic=sum(1 for e in entries if e.synthetic),
    )


def producers(
    db: Session,
    organisation_id: uuid.UUID,
    f: filters.PortfolioFilters,
    *,
    q: str | None = None,
    sort: ProducerSort = "submissions",
    order: Literal["asc", "desc"] = "desc",
    page: int = 1,
    page_size: int = 50,
) -> ProducerPage:
    entries = read(db, organisation_id, f)
    grouped: dict[uuid.UUID, list[Entry]] = defaultdict(list)
    for e in entries:
        if e.producer_id is not None:
            grouped[e.producer_id].append(e)
    known = {
        p.id: p
        for p in db.scalars(
            select(Producer).where(
                Producer.organisation_id == organisation_id, Producer.id.in_(list(grouped))
            )
        )
    } if grouped else {}  # fmt: skip
    rows = [
        _producer_row(
            producer_id,
            known[producer_id].name,
            BrokerSummary.model_validate(known[producer_id].broker),
            members,
            {"producer_id": str(producer_id)},
        )
        for producer_id, members in grouped.items()
    ]
    return _page(
        rows,
        q=q,
        sort=sort,
        order=order,
        page=page,
        page_size=page_size,
        synthetic=sum(1 for e in entries if e.synthetic),
    )


def offices(
    db: Session,
    organisation_id: uuid.UUID,
    f: filters.PortfolioFilters,
    *,
    q: str | None = None,
    sort: ProducerSort = "submissions",
    order: Literal["asc", "desc"] = "desc",
    page: int = 1,
    page_size: int = 50,
) -> ProducerPage:
    """Each broker office with submissions in the view (the submission's office, or its
    producer's), and under each broker the submissions that name none."""
    entries = read(db, organisation_id, f)
    grouped: dict[tuple[uuid.UUID, uuid.UUID | None], list[Entry]] = defaultdict(list)
    for e in entries:
        grouped[(e.broker_id, e.office_id)].append(e)
    brokers_by_id = {
        b.id: b for b in db.scalars(select(Broker).where(Broker.organisation_id == organisation_id))
    }
    known = {
        o.id: o
        for o in db.scalars(
            select(BrokerOffice).where(BrokerOffice.organisation_id == organisation_id)
        )
    }
    rows = []
    for (broker_id, office_id), members in grouped.items():
        summary = BrokerSummary.model_validate(brokers_by_id[broker_id])
        office = known.get(office_id) if office_id else None
        if office is None:
            queue: Queue = {"broker_id": str(broker_id), "cut": "office:none"}
            name = "No office known"
        else:
            # The broker as well: the row groups by both, so it opens by both.
            queue = {"broker_id": str(broker_id), "office_id": str(office.id)}
            name = office.name
        rows.append(_producer_row(office_id, name, summary, members, queue))
    return _page(
        rows,
        q=q,
        sort=sort,
        order=order,
        page=page,
        page_size=page_size,
        synthetic=sum(1 for e in entries if e.synthetic),
    )
