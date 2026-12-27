"""The portfolio's responses. The contract's shapes (`FunnelOut`, `MixRowOut`,
`PortfolioTargetOut`, `HitRatioOut`) are used as they are; these carry them with what the
screens need beside them.

Every count comes with `queue`: the work-queue filters, beyond the filter bar's, that
open exactly the submissions it counted.
"""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from app.enums import Line, OutcomeKind, OutcomeSource, Stage
from app.risk.schemas import AmountOut
from app.schemas import BrokerSummary, FunnelOut, HitRatioOut, IndustryOut, MixRowOut, UserSummary

Queue = dict[str, str]


class Count(BaseModel):
    key: str
    label: str
    count: int
    queue: Queue


class RatioOut(BaseModel):
    """`part` of `whole` as a share (None with nothing to divide by), with both counts,
    so a ratio always says how many submissions it rests on."""

    value: Decimal | None
    part: int
    whole: int


class IndicationsOut(BaseModel):
    """Indications counted on their own (`app.portfolio.indications`); never quotes."""

    indicated: Count
    indicated_quoted: Count
    indicated_bound: Count
    # Every quote, indicated or not: the part of "quoted per indication".
    quoted: Count
    # Indicated then quoted, of indicated; indicated then bound, of indicated; every
    # quote, of indicated (which can exceed one: a quote needs no indication).
    to_quoted: RatioOut
    to_bound: RatioOut
    quoted_per_indication: RatioOut


class FlowStep(Count):
    # The share of the step before it that reached this one; None for the first.
    carried: Decimal | None


class PremiumOut(BaseModel):
    """A premium exactly as an outcome recorded it. Never summed, never estimated."""

    submission_id: uuid.UUID
    reference: str
    kind: OutcomeKind
    premium: Decimal
    occurred_on: date
    source: OutcomeSource
    recorded_by: str | None


class OverviewOut(BaseModel):
    total: int
    # How many of them come from the synthetic closed history (labelled on screen).
    synthetic: int
    # Submissions the other filters select that have no effective date, so are in no period.
    without_effective_date: int
    funnel: FunnelOut
    flow: list[FlowStep]
    # Quoted of submissions, and bound of quoted (the hit ratio for these submissions).
    quote_rate: Decimal | None
    bind_rate: Decimal | None
    declined: Count
    now: list[Count]
    by_tier: list[Count]
    by_score_state: list[Count]
    premiums: list[PremiumOut]
    indications: IndicationsOut


Measure = Literal[
    "submissions",
    "bound",
    "annual_revenue",
    "annual_payroll",
    "total_insured_value",
    "vehicles",
    "premises",
]


class ExposureRow(BaseModel):
    key: str
    label: str
    # An industry type's segment (None for a state, or "unknown"): the charts colour by it.
    segment: str | None = None
    submissions: int
    # None when the measure applies to some in this row and none of them has an amount.
    value: Decimal | None
    # Submissions in this row the measure applies to but that lack it.
    lacking: int
    queue: Queue
    lacking_queue: Queue


class ExposuresOut(BaseModel):
    measure: Measure
    label: str
    money: bool
    submissions: int
    # None as in a row.
    value: Decimal | None
    # The measure applies but the value is missing.
    lacking: int
    lacking_queue: Queue
    # The measure does not apply: the submission does not request the line it belongs to.
    not_applicable: int
    applies_to: Line | None
    synthetic: int
    by_state: list[ExposureRow]
    by_industry_type: list[ExposureRow]
    # Every segment of the current appetite guide, in a fixed order, so a segment keeps
    # its colour whatever the filters leave.
    segments: list[str]


class MixRow(MixRowOut):
    segment: str | None = None
    submissions_queue: Queue
    bound_queue: Queue
    # The year's target times the share of the year gone, in counts (None: no target).
    expected_submissions: int | None = None
    expected_bound: int | None = None


class TargetsViewOut(BaseModel):
    year: int
    # "Expected by today": the share of the year gone on `as_of`, counted in days.
    as_of: date
    days_gone: int
    days_in_year: int
    year_gone: Decimal
    synthetic: int
    rows: list[MixRow]
    segments: list[str]


class TeamRow(BaseModel):
    underwriter: UserSummary | None  # None: not assigned to anyone
    submissions: int
    quoted: int
    bound: int
    quote_rate: Decimal | None
    bind_rate: Decimal | None
    queue: Queue
    quoted_queue: Queue
    bound_queue: Queue


class TeamOut(BaseModel):
    rows: list[TeamRow]
    # Submissions per named underwriter, and the whole view's rates.
    average_submissions: Decimal | None
    average_quote_rate: Decimal | None
    average_bind_rate: Decimal | None
    synthetic: int


class MonthRow(BaseModel):
    month: str  # YYYY-MM, by effective date
    total: int
    queue: Queue
    by_tier: list[Count]


class ProducerRow(BaseModel):
    # None: the broker's submissions that name no office (the Offices view only).
    id: uuid.UUID | None
    name: str
    broker: BrokerSummary
    submissions: int
    quoted: int
    bound: int
    quote_rate: Decimal | None
    bind_rate: Decimal | None
    bound_of_submissions: Decimal | None
    queue: Queue
    quoted_queue: Queue
    bound_queue: Queue
    # Brokers only: the hit ratio exactly as triage works it out (`app.triage.hit_ratio`).
    hit_ratio: HitRatioOut | None = None
    hit_ratio_words: str | None = None
    indications: IndicationsOut | None = None


class ProducerPage(BaseModel):
    items: list[ProducerRow]
    total: int
    page: int
    page_size: int
    synthetic: int


class ProducerOption(BaseModel):
    id: uuid.UUID
    name: str
    broker_id: uuid.UUID


class OfficeOption(BaseModel):
    id: uuid.UUID
    name: str
    broker_id: uuid.UUID


class PortfolioFilterOptions(BaseModel):
    # The organisation's today (`app.clock`): the periods are counted from it.
    today: date
    underwriters: list[UserSummary]
    brokers: list[BrokerSummary]
    offices: list[OfficeOption]
    producers: list[ProducerOption]
    lines: list[Line]
    industry_types: list[IndustryOut]
    segments: list[str]
    states: list[str]
    stages: list[Stage]


class SeriesPoint(BaseModel):
    """One month or quarter of effective dates in "Over time"."""

    key: str  # 2026-11, or 2026-Q4
    label: str
    start: date
    end: date
    submissions: Count
    triaged: Count
    preferred: Count
    quoted: Count
    bound: Count
    # Quoted of submissions; bound of quoted; Preferred of triaged.
    quote_rate: RatioOut
    bind_rate: RatioOut
    share_preferred: RatioOut
    indications: IndicationsOut


class OverTimeOut(BaseModel):
    by: Literal["month", "quarter"]
    points: list[SeriesPoint]
    # In no month: the other filters select them but they have no effective date.
    without_effective_date: int
    synthetic: int


# -- exposure views (`app.portfolio.exposure`) ---------------------------------------------


class MeasureOptionOut(BaseModel):
    """A measure of a line held in the view: one chart family of its own."""

    line: Line
    measure: str
    unit: str  # empty but for `each` (class and unit)
    label: str
    kind: str  # money, area, count, distance
    risks: int


class PartBookOut(BaseModel):
    key: str
    label: str
    amount: AmountOut
    risks: int  # submissions with something in this part
    share: Decimal | None  # of the measure's known total
    cut: str  # the work-queue cut that opens the risks


class ChartBookOut(BaseModel):
    dim: str
    title: str
    parts: list[PartBookOut]  # "unknown" always last, even when empty
    folded: int = 0  # parts past the longest shown, left out of the chart
    # By county only: every part, none folded, so the map can shade each county.
    every_part: list[PartBookOut] | None = None
    # Exposure rows naming no state of their own, placed in this cut by the insured's address.
    placed_by_insured: int = 0


class RenewalChangeOut(BaseModel):
    submission_id: uuid.UUID
    reference: str
    earlier_reference: str | None
    now: AmountOut
    earlier: AmountOut
    change: Decimal | None


class BandOut(BaseModel):
    key: str
    low: Decimal | None  # from (None: from nothing)
    high: Decimal | None  # up to, not including (None: and over)
    risks: Count
    amount: AmountOut


class BandsOut(BaseModel):
    suggested: bool  # the cuts were suggested from the view, so move as the book does
    cuts: list[Decimal]
    bands: list[BandOut]
    unknown: BandOut  # risks whose total is only "at least"


class MeasureBookOut(BaseModel):
    line: Line
    measure: str
    unit: str
    label: str
    kind: str
    total: AmountOut
    risks: Count
    charts: list[ChartBookOut]
    renewals: list[RenewalChangeOut]
    bands: BandsOut | None = None


class LineHeldOut(BaseModel):
    line: Line
    requesting: int
    nothing_held: Count  # request the line but hold nothing that measures it


class ExposureBookOut(BaseModel):
    risks: int
    holding: int
    synthetic: int
    options: list[MeasureOptionOut]
    lines: list[LineHeldOut]
    measure: MeasureBookOut | None


# -- premium as reported (`app.portfolio.premium`) ------------------------------------------


class PremiumRowOut(BaseModel):
    key: str
    label: str
    lines: Count  # submissions with a reported line in this cut
    reported: int  # lines with their premium reported
    lacking: Count  # submissions with a line in this cut lacking its premium
    premium: Decimal | None  # the reported premiums added; None when none is reported
    share_of_premium: Decimal | None
    share_of_exposure: Decimal | None


class PerUnitOut(BaseModel):
    """Reported premium for a unit of one measure on one line, over the outcomes that have
    both the line's premium and the measure's total."""

    line: Line
    measure: str
    premium: Decimal | None
    amount: Decimal | None
    per_unit: Decimal | None
    rests_on: Count
    left_out: int


class PremiumBookOut(BaseModel):
    of: Literal["bound", "quoted"]
    by: Literal["line", "state", "industry_type"]
    line: Line | None
    measure: str | None
    outcomes: int
    reported: int
    lacking: int
    premium: Decimal | None
    rows: list[PremiumRowOut]
    per_unit: PerUnitOut | None
    synthetic: int
    # The exposure rows behind the share of exposure, and those of them naming no state of
    # their own that the insured's address placed (by state only).
    exposure_rows: int = 0
    exposure_placed_by_insured: int = 0
