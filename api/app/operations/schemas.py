"""The Operations page's responses."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from app.portfolio.schemas import Count, IndicationsOut, Queue, RatioOut

Milestone = Literal[
    "received", "extracted", "cleared", "triaged", "in_review", "completed", "quoted", "closed"
]  # fmt: skip
By = Literal["line", "industry_type", "tier", "broker", "office", "underwriter", "month"]


class SpreadOut(BaseModel):
    """Days from one milestone to another: the median and the middle half (the 25th to
    the 75th percentile), on `known` submissions; `unknown` reached it with no time."""

    known: Count
    unknown: Count
    median: Decimal | None
    low: Decimal | None
    high: Decimal | None


class WaitingOut(BaseModel):
    """Time waiting on the broker, taken out of every time above and shown here apart."""

    waited: Count
    median: Decimal | None  # days waited, of those who waited


class OperationsRow(BaseModel):
    key: str
    label: str
    submissions: Count
    # From received to each milestone after it, in working days (waiting taken out).
    times: dict[str, SpreadOut]
    waiting: WaitingOut
    quoted: Count
    bound: Count
    quote_rate: RatioOut
    bind_rate: RatioOut
    indications: IndicationsOut


class StepOut(BaseModel):
    """From one milestone to the next, for the whole view."""

    start: str
    end: str
    spread: SpreadOut


class OperationsOut(BaseModel):
    by: By
    milestones: list[str]
    labels: dict[str, str]
    whole: OperationsRow
    rows: list[OperationsRow]
    steps: list[StepOut]
    synthetic: int


__all__ = ["By", "Milestone", "OperationsOut", "OperationsRow", "Queue", "SpreadOut", "StepOut"]
