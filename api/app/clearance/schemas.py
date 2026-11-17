"""Shapes only clearance's own routes return, built from the contract's (section 7)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.enums import ClearanceResolution, Line, Stage
from app.schemas import ClearanceFindingOut, RenewalComparisonOut, SubmissionLinkOut


class SubmissionBrief(BaseModel):
    """A submission as clearance shows it beside another."""

    id: uuid.UUID
    reference: str
    insured_name: str
    broker_name: str
    lines: list[Line]
    effective_date: date | None
    expiration_date: date | None
    stage: Stage
    stage_label: str
    received_at: datetime


class OtherInsuredOut(BaseModel):
    id: uuid.UUID
    legal_name: str
    tax_id: str | None
    address: str | None


class ChoiceOut(BaseModel):
    """One way a person may resolve a flag, and which submission it ends, if any."""

    resolution: ClearanceResolution
    label: str
    ends: Literal["this", "other"] | None


class FindingItemOut(BaseModel):
    finding: ClearanceFindingOut
    # When clearance raised it.
    raised_at: datetime
    # The finding in words, written by code from its basis.
    why: str
    submission: SubmissionBrief
    other: SubmissionBrief | None
    other_insured: OtherInsuredOut | None
    choices: list[ChoiceOut]
    resolution_label: str | None
    # Whether the person asking may resolve it now.
    can_resolve: bool


class EarlierSubmissionOut(SubmissionLinkOut):
    earlier: SubmissionBrief


class ClearanceOut(BaseModel):
    """A submission's clearance: its flags, the same insured's earlier submissions, and
    when and by whom it was cleared."""

    findings: list[FindingItemOut]
    earlier: list[EarlierSubmissionOut]
    cleared_at: datetime | None
    cleared_by: str | None


ClearanceTab = Literal["waiting", "not_qualifying", "resolved", "cleared_today"]
ClearanceSort = Literal["waiting", "insured", "received"]


class ClearanceRowOut(BaseModel):
    """A row of the clearance queue: a flag, or a submission cleared today."""

    key: str
    submission: SubmissionBrief
    item: FindingItemOut | None
    cleared_at: datetime | None
    cleared_by: str | None
    how: str | None
    # For a submission that does not qualify: what it lacks, and whether the person
    # asking may clear it anyway.
    missing: list[str] = []
    can_clear: bool = False


class ClearanceTabOut(BaseModel):
    key: ClearanceTab
    label: str
    count: int


class ClearancePage(BaseModel):
    items: list[ClearanceRowOut]
    total: int
    page: int
    page_size: int
    tabs: list[ClearanceTabOut]


class RenewalOut(BaseModel):
    is_renewal: bool
    renewal_of: SubmissionBrief | None
    comparison: RenewalComparisonOut | None
    # The fields of the changes to name first: amounts by how far they moved.
    largest: list[str]
    # Each compared field's type in the field schema (money, date, choice, ...), to show it.
    types: dict[str, str]
    # Earlier submissions a person may name as the one renewed.
    candidates: list[SubmissionBrief]


class RenewalIn(BaseModel):
    is_renewal: bool
    # Which earlier submission it renews; when omitted, the closest bound one, if any.
    renewal_of_submission_id: uuid.UUID | None = None
    reason: str | None = Field(default=None, max_length=4000)


class ReasonIn(BaseModel):
    reason: str = Field(min_length=1, max_length=4000)
