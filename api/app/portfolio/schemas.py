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
from app.schemas import BrokerSummary, FunnelOut, HitRatioOut, IndustryOut, MixRowOut, UserSummary

Queue = dict[str, str]


class Count(BaseModel):
    key: str
    label: str
    count: int
    queue: Queue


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
    value: Decimal
    # Submissions in this row the measure applies to but that lack it.
    lacking: int
    queue: Queue
    lacking_queue: Queue


class ExposuresOut(BaseModel):
    measure: Measure
    label: str
    money: bool
    submissions: int
    value: Decimal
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


class TargetsViewOut(BaseModel):
    year: int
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
    id: uuid.UUID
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


class PortfolioFilterOptions(BaseModel):
    underwriters: list[UserSummary]
    brokers: list[BrokerSummary]
    producers: list[ProducerOption]
    lines: list[Line]
    industry_types: list[IndustryOut]
    segments: list[str]
    states: list[str]
    stages: list[Stage]
