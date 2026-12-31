"""Shapes only this lane's routes return, built from the contract's shapes (contract
section 7)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field

from app.enums import DraftTemplate, Verdict, WaitingParty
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
    # The rule applies to the submission itself (a decline there is "Decline suggested").
    on_submission: bool = False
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


class WaitingOnIn(BaseModel):
    """Who the file waits on (`waiting_on`), for what and by when."""

    party: WaitingParty
    thing: str = Field(default="", max_length=500)
    due_on: date | None = None


class WaitingClearIn(BaseModel):
    note: str | None = Field(default=None, max_length=500)


class WaitingOnOut(BaseModel):
    party: WaitingParty
    party_words: str
    thing: str | None
    due_on: date | None
    since: datetime
    set_by: str | None
    overdue: bool


class WaitingViewOut(BaseModel):
    current: WaitingOnOut | None
    parties: list[dict[str, str]]


class AskMissingOut(BaseModel):
    kind: str
    label: str
    field: str | None
    line: str | None
    # Already asked, and when.
    asked_on: date | None


class AskItemOut(BaseModel):
    id: uuid.UUID
    kind: str
    label: str
    field: str | None
    line: str | None
    asked_on: date | None
    received_on: date | None
    received_by: str | None
    by_hand: str | None


class AskOut(BaseModel):
    missing: list[AskMissingOut]
    items: list[AskItemOut]


class DraftIn(BaseModel):
    template: DraftTemplate
    reason: str | None = Field(default=None, max_length=2000)
    worded_by_model: bool = False
    # The figure typed from the rating system, for an indication.
    figure: Decimal | None = None


class DraftOut(BaseModel):
    id: uuid.UUID
    template: str
    template_words: str
    body: str
    items: list[str]
    written_by: str
    model: str | None
    prompt_version: str | None
    created_by: str | None
    created_at: datetime
    # When the person copied it into their own mail. There is no sent time: nothing is sent.
    copied_at: datetime | None


class DraftsOut(BaseModel):
    drafts: list[DraftOut]
    templates: list[dict[str, str]]
    model_configured: bool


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


# -- the Exposure topic (exposure research 6.4 and 6.8) ---------------------------


class AmountOut(BaseModel):
    """A sum that may be "at least": `value` only when every row has its amount; `known`
    is what the given amounts add up to, `unknown` how many rows lack one."""

    value: Decimal | None
    known: Decimal | None
    unknown: int
    rows: int


class PartOut(BaseModel):
    key: str
    label: str
    amount: AmountOut


class FigureOut(BaseModel):
    """A worked-out figure, never stored. `unit`: money, share (0 to 1), ratio or count.
    `out_of_line` says in words why a known figure is out of line, else null."""

    key: str
    label: str
    value: Decimal | None
    unit: str
    why: str | None = None
    out_of_line: str | None = None


class RowSourceOut(BaseModel):
    """Where a row was read: a page of a document, a delivery, a person."""

    kind: str  # document, delivery, person, provider, unknown
    label: str
    document_id: uuid.UUID | None = None
    page: int | None = None
    quote: str | None = None


class ClassInfoOut(BaseModel):
    """What the current class table for the row's line and state says of its code."""

    table: str | None
    in_table: bool
    description: str | None = None
    measure: str | None = None
    unit_label: str | None = None
    group: str | None = None
    hazard_group: str | None = None


class MeasureTotalOut(BaseModel):
    """One measure of one line (for `each`, of one class): never added to another."""

    measure: str
    kind: str  # money, area, count, distance
    unit_label: str | None
    class_code: str | None
    total: AmountOut
    by_class: list[PartOut]
    by_state: list[PartOut]
    by_premises: list[PartOut]
    largest_class: FigureOut | None


class ExposureRowOut(BaseModel):
    id: uuid.UUID
    line: str
    class_code: str | None
    class_description: str | None
    state: str | None
    location_id: uuid.UUID | None
    premises: str | None
    measure: str
    kind: str
    unit_label: str | None
    amount: Decimal | None
    class_info: ClassInfoOut | None
    # The checks' findings on the row: a code not in the table, a measure not the class's.
    checks: list[str]
    source: RowSourceOut
    removed_at: datetime | None
    removed_reason: str | None


class YearRowOut(BaseModel):
    """An earlier year: one measure of the line, estimated, audited or not stated."""

    id: uuid.UUID
    measure: str
    kind: str
    period_start: date
    period_end: date
    amount: Decimal
    stated_as: str
    # The change from the year before of the same measure, as a share; None for the first.
    change: Decimal | None
    source: RowSourceOut
    removed_at: datetime | None
    removed_reason: str | None


class LineExposureOut(BaseModel):
    line: str
    # False for a line the measures describe but that was not asked of us (the general
    # liability under an excess).
    requested: bool
    totals: list[MeasureTotalOut]
    figures: list[FigureOut]
    rows: list[ExposureRowOut]
    years: list[YearRowOut]
    classes: int
    classes_unknown: int


class VehicleGroupRowOut(BaseModel):
    id: uuid.UUID
    label: str
    vehicle_type: str
    unit: str | None
    radius: str | None
    business_use: str | None
    garaging_state: str | None
    count: int
    total_value: Decimal | None
    source: RowSourceOut
    removed_at: datetime | None
    removed_reason: str | None


class VehicleRowOut(BaseModel):
    id: uuid.UUID
    vin: str
    model_year: int | None
    model_year_from: str | None
    make: str | None
    model: str | None
    age: int | None
    proposed: list[str] = Field(default_factory=list)
    group_id: uuid.UUID | None
    checks: list[str]
    attention: list[str] = Field(default_factory=list)
    source: RowSourceOut
    removed_at: datetime | None
    removed_reason: str | None


class VehiclesOut(BaseModel):
    power_units: AmountOut
    trailers: AmountOut
    # The groups' counts as the submission states them; the list may be shorter.
    stated: int | None
    listed: int
    without_age: int
    without_make: int
    without_model: int
    fleet: bool | None
    oldest: int | None
    newest: int | None
    by_type: list[PartOut]
    by_radius: list[PartOut]
    by_use: list[PartOut]
    garaged: list[PartOut]
    by_age: list[PartOut]
    groups: list[VehicleGroupRowOut]
    vehicles: list[VehicleRowOut]


class UnderlyingRowOut(BaseModel):
    """A policy under the excess. Its premium exactly as the submission reports it, with
    its source; used in no figure."""

    id: uuid.UUID
    line: str
    description: str | None
    carrier: str | None
    period_start: date | None
    period_end: date | None
    limit_each: Decimal | None
    limit_aggregate: Decimal | None
    premium: Decimal | None
    premium_source: RowSourceOut | None
    source: RowSourceOut
    removed_at: datetime | None
    removed_reason: str | None


class TowerOut(BaseModel):
    limit: Decimal | None
    attachment_point: Decimal | None
    underlying: list[UnderlyingRowOut]


class PropertyExposureOut(BaseModel):
    premises: int
    insured_value: AmountOut
    largest_premises: FigureOut | None
    value_per_square_foot: FigureOut


class ExposureViewOut(BaseModel):
    effective_date: date | None
    lines: list[LineExposureOut]
    vehicles: VehiclesOut | None
    tower: TowerOut | None
    property: PropertyExposureOut | None
    property_years: list[YearRowOut]
    # The insured's own totals, shown beside a line that has no rows, named as such; never
    # put in place of a line's measure.
    insured_totals: dict[str, Decimal | int | None]


class MeasureChangeOut(BaseModel):
    """One measure compared with the earlier term, for the Renewal topic."""

    line: str
    class_code: str | None
    state: str | None
    measure: str
    kind: str
    now: AmountOut | None
    earlier: AmountOut | None
    change: Decimal | None
    earlier_reference: str


# -- the Named insureds topic --------------------------------------------------------------


class NamedInsuredNodeOut(BaseModel):
    id: uuid.UUID
    name: str
    relation: str
    relation_words: str
    relation_note: str | None
    operations: str | None
    state: str | None
    tax_id: str | None
    # The organisation it sits under; empty for the first named insured.
    under: uuid.UUID | None
    depth: int
    source: RowSourceOut
    # Values of it no person has confirmed yet.
    proposed: list[str]
    removed_at: datetime | None
    removed_reason: str | None


class NamedInsuredsOut(BaseModel):
    # False: no schedule arrived and no organisation but the first named insured is held.
    supplied: bool
    schedule_arrived: bool
    count: int
    first_named: str | None
    # The node that is the first named insured: the first one present marked so. Another
    # marked so (read twice, or removed) is a node under it like any other.
    first_named_id: uuid.UUID | None
    nodes: list[NamedInsuredNodeOut]


# -- class tables and the factor table -----------------------------------------------------


class ClassTableOut(BaseModel):
    id: uuid.UUID
    line: str
    name: str
    source: str
    states: list[str]
    filename: str
    row_count: int
    is_current: bool
    loaded_by: str | None
    loaded_at: datetime


class ClassRowOut(BaseModel):
    code: str
    description: str
    measure: str | None
    unit_label: str | None
    group: str | None
    hazard_group: str | None


class ClassTablesOut(BaseModel):
    tables: list[ClassTableOut]
    can_load: bool


class ClassTableDetailOut(BaseModel):
    table: ClassTableOut
    rows: list[ClassRowOut]


class FactorRowOut(BaseModel):
    line: str
    kind: str
    maturity_months: int | None
    measure: str | None
    factor: Decimal | None
    annual_rate: Decimal | None


class FactorLoadOut(BaseModel):
    id: uuid.UUID
    number: int
    filename: str
    note: str | None
    row_count: int
    is_current: bool
    synthetic: bool
    loaded_by: str | None
    loaded_at: datetime


class FactorsOut(BaseModel):
    current: FactorLoadOut | None
    rows: list[FactorRowOut]
    loads: list[FactorLoadOut]
    can_load: bool


# -- losses developed and trended --------------------------------------------------------------


class DevelopedExposureOut(BaseModel):
    measure: str
    kind: str
    period_start: date
    period_end: date
    amount: Decimal
    stated_as: str
    trend_rate: Decimal | None
    trend_years: Decimal | None
    trended: Decimal
    # True when no exposure trend applies (a count, or no rate loaded): as reported.
    as_reported: bool


class DevelopedCellOut(BaseModel):
    year: int
    count: int | None
    # As reported: undeveloped, untrended.
    open: int | None = None
    paid: Decimal | None = None
    reserved: Decimal | None = None
    incurred: Decimal | None
    period_start: date | None = None
    period_end: date | None = None
    valuation_date: date | None = None
    age_months: int | None = None
    development_factor: Decimal | None = None
    factor_months: int | None = None
    trend_rate: Decimal | None = None
    trend_years: Decimal | None = None
    trend_factor: Decimal | None = None
    developed_trended: Decimal | None = None
    exposure: DevelopedExposureOut | None = None
    # Developed and trended losses for a unit of the scale; only where the periods agree and
    # one loss run covers the year.
    per_unit: Decimal | None = None
    # What is missing, in words: no loss run, no valuation date, no development factor,
    # no loss trend, incurred unknown, periods differ, exposure unknown.
    missing: list[str]
    # In a year that several loss runs share, each with its own claims, age and factors, newest
    # loss evaluation date first; the year's figure is their sum and the fields above are those
    # of the one that covers most of the year. Empty for a year with one.
    loss_runs: list[DevelopedCellOut] = []


class DevelopedLineOut(BaseModel):
    line: str
    measure: str | None
    measures: list[str]
    scale: str | None
    cells: list[DevelopedCellOut]
    # The five years as reported, as the loss grid totals them.
    total: LossGridCell
    # The five years' developed and trended losses; None unless every year has its figure.
    developed_total: Decimal | None
    # The five years' exposure of the line's measure as reported, untrended; None unless
    # every year has its exposure.
    reported_exposure_total: Decimal | None
    # How many of the five years have their exposure of that measure.
    exposure_years_known: int


class DevelopedOut(BaseModel):
    load_number: int | None
    load_synthetic: bool
    load_filename: str | None
    load_id: uuid.UUID | None
    effective_date: date | None
    years: list[int]
    lines: list[DevelopedLineOut]
