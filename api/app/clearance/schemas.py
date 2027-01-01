"""Shapes only clearance's own routes return, built from the contract's (section 7)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.enums import ClearanceResolution, LetterStatus, Line, SanctionsResolution, Stage
from app.schemas import ClearanceFindingOut, RenewalComparisonOut, SubmissionLinkOut


class SubmissionBrief(BaseModel):
    """A submission as clearance shows it beside another."""

    id: uuid.UUID
    version: int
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
    # Whether it may be made now; when not, what it waits for (a broker of record letter).
    allowed: bool = True
    waits_for: str | None = None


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
    # Who decides an open flag about a file they may not open.
    elsewhere: str | None = None


class EarlierSubmissionOut(SubmissionLinkOut):
    earlier: SubmissionBrief


class ClearanceStatusOut(BaseModel):
    """How long the clearance holds, and whether it lapsed, was escalated or revoked
    (whole-path 10.3, B2)."""

    cleared_until: date | None
    # "cleared", "clearance lapsed", "clearance revoked", or None before clearance.
    status: str | None
    lapsed: bool
    revoked: bool
    # The underwriting manager role's own title, for the words that send a person to one.
    manager_role: str
    # The day the window opens, while the submission is held as too early.
    opens_on: date | None
    escalated_at: datetime | None
    escalated_by: str | None
    escalation_reason: str | None
    revoked_at: datetime | None
    revoked_by: str | None
    revocation_reason: str | None


class LetterOut(BaseModel):
    """A broker of record letter on the insured (B1)."""

    id: uuid.UUID
    submission_id: uuid.UUID | None
    submission_reference: str | None
    on_this_file: bool
    from_broker: str | None
    to_broker: str
    lines: list[Line]
    document_id: uuid.UUID | None
    document_name: str | None
    on_letterhead: bool
    signed_by: str | None
    signer_title: str | None
    letter_date: date | None
    received_at: datetime
    effective_on: date
    status: LetterStatus
    status_reason: str | None
    rescinding_document_name: str | None
    recorded_by: str | None


class DocumentChoiceOut(BaseModel):
    id: uuid.UUID
    filename: str
    received_at: datetime


class BrokerChoiceOut(BaseModel):
    id: uuid.UUID
    name: str


class SanctionsMatchOut(BaseModel):
    """A possible match from OFAC screening (depth contract DP6, section 21 OF9): on OFAC's
    lists, the entry's kind, programmes, list, number and the list's date, and the name of
    the entry that matched; on the stand-in, its invented country, programme and day."""

    id: uuid.UUID
    screened_name: str
    matched_name: str
    # The name of the entry that matched when it is an alternate one, with its type.
    alternate_name: str | None = None
    alternate_type: str | None = None
    kind: str | None = None
    programmes: list[str] = []
    list_name: str | None = None
    number: int | None = None
    published: date | None = None
    country: str | None
    program: str | None
    listed_on: date | None
    closeness: float
    summary: str
    synthetic: bool
    # When the match was first found, which is how long it has waited, and when the file
    # was last screened.
    screened_at: datetime
    last_screened_at: datetime
    resolution: SanctionsResolution | None
    resolution_label: str | None
    reason: str | None
    resolved_by: str | None
    resolved_at: datetime | None


class ScreeningOut(BaseModel):
    """The last sanctions screening of the file, if any, and where its answer came from."""

    screened_at: datetime
    names: list[str]
    synthetic: bool
    connector: str
    answered_by: str
    # Why the names count as not screened, and what happens next: the hand-off waits.
    not_screened: str | None = None
    # Names that could not be compared, each in words; they do not hold the hand-off.
    not_compared: list[str] = []


class ClearanceOut(BaseModel):
    """A submission's clearance: its flags, the same insured's earlier submissions, and
    when and by whom it was cleared; how long it holds; its broker of record letters;
    and its sanctions screening."""

    findings: list[FindingItemOut]
    earlier: list[EarlierSubmissionOut]
    cleared_at: datetime | None
    cleared_by: str | None
    status: ClearanceStatusOut
    letters: list[LetterOut]
    # Documents a letter may be recorded from, and every document on the file (for a
    # rescinding letter).
    letter_documents: list[DocumentChoiceOut]
    file_documents: list[DocumentChoiceOut]
    # The brokers a letter may replace: those of the submissions this one clashes with.
    brokers: list[BrokerChoiceOut]
    screening: ScreeningOut | None
    sanctions: list[SanctionsMatchOut]


ClearanceTab = Literal[
    "waiting",
    "not_qualifying",
    "too_early",
    "escalated",
    "sanctions",
    "resolved",
    "cleared_today",
]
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
    # For an escalated clearance: how it stands, and whether the person may revoke it.
    status: ClearanceStatusOut | None = None
    can_revoke: bool = False
    # For a possible sanctions match: the match, and whether the person may decide it.
    match: SanctionsMatchOut | None = None
    can_decide: bool = False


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


class SettingOut(BaseModel):
    key: str
    label: str
    value: int
    default: int
    minimum: int
    maximum: int


class ClearanceSettingsOut(BaseModel):
    settings: list[SettingOut]
    changed_by: str | None
    changed_at: datetime | None
    can_edit: bool


class ClearanceSettingsIn(BaseModel):
    window_days: int | None = None
    rescission_business_days: int | None = None
    renewal_days: int | None = None
    duplicate_days: int | None = None
    expiry_days: int | None = None


class LetterIn(BaseModel):
    """A broker of record letter as the person confirms it from a document on the file."""

    document_id: uuid.UUID
    on_letterhead: bool
    signed: bool
    signed_by: str | None = Field(default=None, max_length=200)
    signer_title: str | None = Field(default=None, max_length=200)
    letter_date: date | None = None
    # When it was received; the document's arrival when omitted.
    received_on: date | None = None
    lines: list[Line] = Field(min_length=1)
    # The broker it replaces, if it names one.
    from_broker_id: uuid.UUID | None = None


class RescissionIn(BaseModel):
    document_id: uuid.UUID
    received_on: date


class SanctionsDecisionIn(BaseModel):
    resolution: SanctionsResolution
    reason: str = Field(min_length=1, max_length=4000)
