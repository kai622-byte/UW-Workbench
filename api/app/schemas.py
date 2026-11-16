"""Request and response shapes for the API."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.enums import (
    ActorType,
    AuthorityKind,
    ConstructionType,
    DocumentType,
    EmailKind,
    EmailLinkRole,
    EmailSource,
    EmailStatus,
    Evidence,
    ExposureBasis,
    ExtractionSlot,
    FactSource,
    FactStatus,
    Line,
    LossStatus,
    QueueTab,
    RoleKey,
    RunStatus,
    Stage,
    Theme,
    ViewScreen,
)


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# -- people ------------------------------------------------------------------


class UserSummary(Out):
    id: uuid.UUID
    name: str
    title: str | None


class RoleOut(Out):
    key: RoleKey
    name: str


class AuthorityLimitOut(Out):
    line: Line
    kind: AuthorityKind
    amount: Decimal


class OrganisationOut(Out):
    id: uuid.UUID
    name: str


class UserOut(UserSummary):
    email: str
    roles: list[RoleOut]
    authority_limits: list[AuthorityLimitOut]


class Me(UserOut):
    organisation: OrganisationOut
    permissions: list[str]
    theme: Theme


class MeUpdate(BaseModel):
    """What a person may change about their own account."""

    theme: Theme


class DevUser(Out):
    email: str
    name: str
    title: str | None
    roles: list[RoleOut]


class AuthConfig(BaseModel):
    mode: str


class DevLoginRequest(BaseModel):
    email: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: Me


# -- submissions -------------------------------------------------------------


class InsuredSummary(Out):
    id: uuid.UUID
    legal_name: str


class InsuredOut(InsuredSummary):
    dba: str | None
    tax_id: str | None
    industry_code: str | None
    industry_description: str | None
    year_established: int | None
    street: str | None
    city: str | None
    state: str | None
    postal_code: str | None
    annual_revenue: Decimal | None
    annual_payroll: Decimal | None
    employees: int | None


class BrokerSummary(Out):
    id: uuid.UUID
    name: str


class BrokerOut(BrokerSummary):
    appointed: bool
    city: str
    state: str


class ProducerOut(Out):
    id: uuid.UUID
    name: str
    email: str
    phone: str | None


class AllowedActionOut(Out):
    name: str
    label: str
    needs_person: bool
    allowed: bool
    reason: str | None


class SubmissionListItem(Out):
    id: uuid.UUID
    reference: str
    insured: InsuredSummary
    broker: BrokerSummary
    lines: list[Line]
    effective_date: date | None
    stage: Stage
    stage_label: str
    stage_entered_at: datetime
    received_at: datetime
    assigned_underwriter: UserSummary | None
    waiting_on_broker_since: datetime | None
    waiting_reason: str | None


class SubmissionPage(BaseModel):
    items: list[SubmissionListItem]
    total: int
    page: int
    page_size: int


class BuildingOut(Out):
    id: uuid.UUID
    number: int
    description: str | None
    construction_type: ConstructionType | None
    occupancy: str | None
    year_built: int | None
    stories: int | None
    square_feet: int | None
    protection_class: int | None
    sprinklered: bool | None
    building_value: Decimal | None
    contents_value: Decimal | None
    business_income_value: Decimal | None
    total_insured_value: Decimal | None
    known_insured_value: Decimal


class LocationOut(Out):
    id: uuid.UUID
    number: int
    street: str
    city: str
    state: str
    postal_code: str
    county: str | None
    latitude: float | None
    longitude: float | None
    buildings: list[BuildingOut]


class LiabilityExposureOut(Out):
    id: uuid.UUID
    class_code: str
    class_description: str | None
    exposure_basis: ExposureBasis
    exposure_amount: Decimal


class LossOut(Out):
    id: uuid.UUID
    line: Line | None
    policy_year: int | None
    policy_period_start: date | None
    policy_period_end: date | None
    carrier: str | None
    claim_number: str | None
    date_of_loss: date | None
    date_reported: date | None
    description: str | None
    paid: Decimal
    reserved: Decimal
    status: LossStatus | None
    valuation_date: date | None


class FindingOut(BaseModel):
    code: str
    severity: str = "error"
    message: str
    fields: list[str] = []


class FactCounts(BaseModel):
    proposed: int = 0
    confirmed: int = 0
    overridden: int = 0


class SubmissionDetail(SubmissionListItem):
    insured: InsuredOut
    broker: BrokerOut
    producer: ProducerOut | None
    expiration_date: date | None
    prior_carrier: str | None
    originating_email: dict[str, Any] | None
    requested_coverage: dict[str, Any]
    # Unknown when there are no buildings or any building's total is unknown (P31);
    # the known part is what the given values add up to.
    total_insured_value: Decimal | None
    known_insured_value: Decimal
    locations: list[LocationOut]
    liability_exposures: list[LiabilityExposureOut]
    losses: list[LossOut]
    fact_counts: FactCounts
    # What the checks across its documents found for a person to look at.
    attention: list[FindingOut]
    document_count: int
    allowed_actions: list[AllowedActionOut]


class StageCount(BaseModel):
    stage: Stage
    label: str
    count: int


class QueueTabCount(BaseModel):
    """One tab of the work queue and how many submissions it holds under the filters."""

    key: QueueTab
    label: str
    count: int


class SavedViewIn(BaseModel):
    screen: ViewScreen
    name: str = Field(min_length=1, max_length=80)
    state: dict[str, str] = Field(description="the screen's address parameters")


class SavedViewOut(Out):
    id: uuid.UUID
    screen: ViewScreen
    name: str
    state: dict[str, str]
    created_at: datetime


class QueueFilters(BaseModel):
    """What the work queue can be filtered by, with the values present in the data."""

    stages: list[StageCount]
    lines: list[Line]
    brokers: list[BrokerSummary]
    underwriters: list[UserSummary]


class AssignRequest(BaseModel):
    underwriter_id: uuid.UUID | None = Field(description="null removes the assignment")


class NoteRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class ActivityEventOut(Out):
    id: uuid.UUID
    occurred_at: datetime
    actor_type: ActorType
    actor_name: str
    action: str
    summary: str
    details: dict[str, Any]


class Health(BaseModel):
    status: str
    database: str
    storage: str
    model: str


# -- intake, documents and facts -----------------------------------------------------


class RunOut(Out):
    id: uuid.UUID
    slot: ExtractionSlot
    provider: str
    provider_version: str | None
    status: RunStatus
    started_at: datetime
    finished_at: datetime
    error: str | None
    findings: list[FindingOut]
    value_count: int
    confidence: Decimal | None
    low_confidence_count: int


class DocumentOut(BaseModel):
    id: uuid.UUID
    filename: str
    content_type: str
    type: DocumentType
    # How the web app should show it: with the PDF viewer, as a grid, or not at all.
    format: str
    size_bytes: int
    page_count: int | None
    classification: dict[str, Any] | None
    submission_id: uuid.UUID | None
    inbound_email_id: uuid.UUID | None
    latest_run: RunOut | None


class SheetOut(BaseModel):
    name: str
    rows: list[list[str]]


class FactOut(BaseModel):
    id: uuid.UUID
    subject_type: str
    subject_id: uuid.UUID
    # The record the fact is about, in words: "Insured", "Claim STO-22-23368".
    subject_label: str
    field: str
    label: str
    value: Any
    # How to edit it: text, money, integer, date, boolean, choice or lines.
    value_type: str
    choices: list[str]
    status: FactStatus
    confidence: Decimal
    source_type: FactSource
    document_id: uuid.UUID | None
    page: int | None
    cell: str | None
    quote: str | None
    provider: str | None
    provider_version: str | None
    evidence: Evidence | None
    flags: list[str]
    original_value: Any | None
    override_reason: str | None
    reviewed_by: str | None
    reviewed_at: datetime | None


class SlotConfidence(BaseModel):
    """How sure the readings were, over the values now on the submission from one slot."""

    slot: ExtractionSlot
    confidence: Decimal
    values: int
    low: int  # values below 70%


class FactList(BaseModel):
    facts: list[FactOut]
    counts: FactCounts
    confidence: list[SlotConfidence] = []
    # Proposed facts with a flag or without verified evidence: look at these first.
    needs_attention: int


class OverrideRequest(BaseModel):
    value: Any
    reason: str = Field(min_length=3, max_length=2000)


class ConfirmFactsRequest(BaseModel):
    fact_ids: list[uuid.UUID] = Field(min_length=1, max_length=2000)


class SetDocumentTypeRequest(BaseModel):
    type: DocumentType


class EmailSubmissionOut(BaseModel):
    id: uuid.UUID
    reference: str
    insured_name: str
    role: EmailLinkRole
    stage: Stage
    stage_label: str


class EmailListItem(BaseModel):
    id: uuid.UUID
    source: EmailSource
    sender: str
    sender_name: str | None
    # Who forwarded it to the mailbox; the sender is then the original's.
    forwarded_by: str | None = None
    subject: str
    received_at: datetime
    status: EmailStatus
    kind: EmailKind
    attention: list[FindingOut]
    attachment_count: int
    submissions: list[EmailSubmissionOut]


class SubmissionRef(BaseModel):
    id: uuid.UUID
    reference: str
    insured_name: str


class EmailDeletion(BaseModel):
    """Whether the person asking may delete the email, and what it would remove."""

    allowed: bool
    reason: str | None  # why not, when not allowed
    submissions_deleted: list[SubmissionRef]
    submissions_changed: list[SubmissionRef]
    documents: int
    other_emails: int  # emails whose documents go with a deleted submission


class EmailDetail(EmailListItem):
    body: str
    reading: dict[str, Any] | None
    documents: list[DocumentOut]
    # Who uploaded it; None when it came from the mailbox or the sample inbox.
    uploaded_by: str | None = None
    deletion: EmailDeletion
    # True when the same email had been received before and was not stored again.
    duplicate: bool = False


class EmailPage(BaseModel):
    items: list[EmailListItem]
    total: int
    page: int
    page_size: int
    needs_review: int


class DeleteEmailRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=2000)


class EmailDeleted(BaseModel):
    submissions_deleted: list[str]
    submissions_changed: list[str]
    documents_deleted: int


class ResolveEmailRequest(BaseModel):
    """A person's decision on an email the pipeline could not place."""

    kind: EmailKind
    # For a new submission: who sent it (when the sender is not a known contact),
    # and the insured to open it for.
    broker_id: uuid.UUID | None = None
    insured_name: str | None = Field(default=None, max_length=300)
    lines: list[Line] | None = None
    effective_date: date | None = None
    # For a follow-up: the submission it belongs to.
    submission_id: uuid.UUID | None = None


class SlotConfig(BaseModel):
    slot: ExtractionSlot
    provider: str
    available: list[str]


class MailboxOut(BaseModel):
    """The central mailbox intake watches, and how its last check went."""

    address: str
    checked_at: datetime | None
    taken: int
    last_taken_at: datetime | None
    error: str | None


class IntakeConfig(BaseModel):
    slots: list[SlotConfig]
    model: str  # "configured", "replay" or "not_configured"
    model_name: str
    # None when no mailbox is connected and none has been checked.
    mailbox: MailboxOut | None = None
