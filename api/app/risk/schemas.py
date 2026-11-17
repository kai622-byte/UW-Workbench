"""Shapes only this lane's routes return, built from the contract's shapes (contract
section 7)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field

from app.enums import Verdict
from app.schemas import (
    LossGridCell,
    LossGridOut,
    LossOut,
    MissingItemOut,
    OutsideDataResultOut,
    OutsideFindingOut,
    SummaryOut,
)


class ClaimSourceOut(BaseModel):
    """Where a claim was read from: a place in a document, a delivery, or a person."""

    kind: str  # document, delivery, person, unknown
    label: str
    document_id: uuid.UUID | None = None
    filename: str | None = None
    page: int | None = None
    quote: str | None = None
    cell: str | None = None
    # Other values of the same claim, to find its row on the page.
    anchors: list[str] = []


class ClaimOut(LossOut):
    source: ClaimSourceOut
    excluded_by: str | None = None
    excluded_at: datetime | None = None
    # Values of this claim no person has confirmed yet.
    proposed: list[str] = Field(default_factory=list)


class LossesOut(BaseModel):
    """The Loss runs topic: the grid of line by policy year, and the claims table."""

    effective_date: date | None
    grid: LossGridOut | None
    # Per line, the five years together: "no_loss_run" when any year has none.
    totals: dict[str, LossGridCell] = {}
    # Claims the grid cannot place (no date of loss or no line), and claims dated
    # outside the five years: listed, counted here, in no cell.
    unplaced: int = 0
    outside_years: int = 0
    excluded: int = 0
    claims: list[ClaimOut]  # one page of the claims that match the search
    total: int  # claims on the submission, before the search
    matched: int  # claims that match the search
    page: int
    page_size: int


class ExcludeIn(BaseModel):
    excluded: bool
    reason: str = Field(default="", max_length=2000)


class ClaimIn(BaseModel):
    """A claim added by hand. An amount left empty is missing, not zero."""

    claim_number: str = Field(min_length=1, max_length=60)
    line: str | None = None
    date_of_loss: date | None = None
    date_reported: date | None = None
    status: str | None = None
    paid: Decimal | None = None
    reserved: Decimal | None = None
    description: str | None = Field(default=None, max_length=500)
    policy_period_start: date | None = None
    policy_period_end: date | None = None


class FiredRuleOut(BaseModel):
    rule_id: str
    name: str
    rule_set: str | None = None
    outcome: str
    tier: str
    word: str
    message: str | None = None
    wording: str | None = None
    passage: dict[str, Any] | None = None
    subjects: list[str | None] = []
    lines: list[str] = []
    facts: list[dict[str, Any]] = []


class UnevaluatedOut(BaseModel):
    rule_id: str
    name: str
    outcome: str
    word: str
    line: str | None = None
    missing_fields: list[str] = []
    missing_labels: list[str] = []


class NoteOut(BaseModel):
    text: str
    passage: dict[str, Any] | None = None


class FindingsOut(BaseModel):
    """The Findings topic: what the rules found, notes, what is missing, documents."""

    triaged: bool
    state: str | None
    appetite_version: int | None
    rules: list[FiredRuleOut]
    comments: list[FiredRuleOut]
    unevaluated: list[UnevaluatedOut]
    notes: list[NoteOut]
    missing: list[MissingItemOut]
    documents: list[MissingItemOut]
    proposed_total: int
    needs_attention: int


class WaitingIn(BaseModel):
    reason: str = Field(default="", max_length=500)


class RepliedIn(BaseModel):
    note: str | None = Field(default=None, max_length=500)


class FindingWithFeedbackOut(OutsideFindingOut):
    my_feedback: Verdict | None = None
    hidden_by: str | None = None


class WorkplaceSafetyOut(BaseModel):
    """The Workplace safety topic: the latest answer, its findings, and how many times
    the source has been asked."""

    source_name: str
    synthetic: bool
    result: OutsideDataResultOut | None
    findings: list[FindingWithFeedbackOut] = []
    requested_by: str | None = None
    fetches: int = 0


class HideIn(BaseModel):
    hidden: bool
    reason: str = Field(default="", max_length=2000)


class SummaryViewOut(BaseModel):
    """The summary card: whether a model is configured, and the current summary with
    who asked for it and this person's feedback on it."""

    model_configured: bool
    summary: SummaryOut | None = None
    requested_by: str | None = None
    my_feedback: Verdict | None = None
    # How many summaries were written before this one (kept, not shown).
    earlier: int = 0
