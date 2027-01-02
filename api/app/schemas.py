"""Request and response shapes for the API."""

from __future__ import annotations

import uuid
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.enums import (
    ActorType,
    ApprovalDecision,
    AuthorityKind,
    BrokerKind,
    BusinessUse,
    ClearanceKind,
    ClearanceResolution,
    ConfigKind,
    ConstructionType,
    CustomFieldOrigin,
    CustomFieldScope,
    CustomFieldStatus,
    CustomFieldType,
    Decision,
    DeliveryStatus,
    DocumentType,
    EmailKind,
    EmailLinkRole,
    EmailSource,
    EmailStatus,
    EvaluationKind,
    EvaluationTrigger,
    Evidence,
    ExposureMeasure,
    ExposurePeriodKind,
    ExtractionSlot,
    FactSource,
    FactStatus,
    FeedbackSubject,
    FindingStatus,
    FlagColour,
    Grade,
    GradeKind,
    GradeSubject,
    Line,
    LinkRelation,
    LossStatus,
    MessageAuthor,
    ModelYearFrom,
    NamedInsuredRelation,
    OutcomeKind,
    OutcomeSource,
    OutsideSource,
    OutsideStatus,
    PassageDisposition,
    PassageKind,
    QueueTab,
    RadiusBand,
    RoleKey,
    RuleOrigin,
    RuleOutcome,
    RuleResultKind,
    RuleSubject,
    RunStatus,
    ScoreComponent,
    ScoreState,
    Stage,
    TargetDimension,
    TargetMeasure,
    Theme,
    Tier,
    TruckSize,
    UnderlyingLine,
    VehicleType,
    VehicleUnit,
    Verdict,
    VersionOrigin,
    VersionStatus,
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
    """What a person may change about their own account; leave out what stays."""

    theme: Theme | None = None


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
    sic_code: str | None


class BrokerSummary(Out):
    id: uuid.UUID
    name: str


class BrokerOut(BrokerSummary):
    appointed: bool
    city: str
    state: str
    kind: BrokerKind


class BrokerOfficeOut(Out):
    id: uuid.UUID
    name: str
    city: str | None
    state: str | None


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
    # The role holds the permission; when not allowed, the refusal is about this submission.
    role_allows: bool


class HoldOut(Out):
    """What a person decides before the hand-off (`app.clearance.holds`): why, in words for the
    reader, and how many of it they can decide themselves."""

    what: Literal["match", "flag"]
    reason: str
    count: int


class LineTierOut(BaseModel):
    line: Line
    label: str
    tier: Tier


class SubmissionListItem(Out):
    id: uuid.UUID
    reference: str
    # The version guard's counter (DP18): send it back as X-Submission-Version.
    version: int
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
    is_renewal: bool = False
    # A demonstration case that names a real business (depth contract A20). Read only.
    simulated: bool = False
    # The insured's SIC code and the broker's office (the queue's columns).
    sic_code: str | None = None
    office: BrokerOfficeOut | None = None
    # The industry type under the current appetite version, or why there is none.
    industry_type: IndustryOut | None = None
    industry_missing: str | None = None
    # Empty until triage has scored the submission.
    score: Decimal | None = None
    score_state: ScoreState | None = None
    tier: Tier | None = None
    reasons: list[ReasonOut] = []
    # 2 for the three readings (depth contract section 20), 1 for a score kept from before.
    structure: int | None = None
    line_tiers: list[LineTierOut] = []
    likelihood_to_bind: str | None = None
    likelihood_to_bind_words: str | None = None
    score_label: str | None = None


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
    roof_year: int | None
    removed_at: datetime | None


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
    removed_at: datetime | None


class RemovalOut(Out):
    """The removal mark of depth contract DP12: a removed row is shown struck through and
    leaves every total and every rule."""

    removed_at: datetime | None
    removed_reason: str | None


class RowIn(BaseModel):
    """A row added by hand (DP12): its values by field name, as in the field schema."""

    values: dict[str, Any]


class RowRemoveIn(BaseModel):
    reason: str


class RowOut(RemovalOut):
    """The row added, removed or restored; the lane's topic reads it back in full."""

    kind: str
    id: uuid.UUID


class ExposureOut(RemovalOut):
    """One measure of one line for the term asked for (exposure research 6.2). An amount
    not given is unknown, never zero."""

    id: uuid.UUID
    line: Line
    class_code: str | None
    class_description: str | None
    state: str | None
    location_id: uuid.UUID | None
    measure: ExposureMeasure
    unit_label: str | None
    amount: Decimal | None


class ExposurePeriodOut(RemovalOut):
    id: uuid.UUID
    line: Line
    measure: ExposureMeasure
    period_start: date
    period_end: date
    amount: Decimal
    kind: ExposurePeriodKind


class VehicleOut(RemovalOut):
    id: uuid.UUID
    vehicle_group_id: uuid.UUID | None
    vin: str
    model_year: int | None
    model_year_from: ModelYearFrom | None
    make: str | None = None
    model: str | None = None


class UnderlyingPolicyOut(RemovalOut):
    """A policy under the excess. Its premium exactly as the submission reports it, shown
    with its source and never calculated with."""

    id: uuid.UUID
    line: UnderlyingLine
    description: str | None
    carrier: str | None
    period_start: date | None
    period_end: date | None
    limit_each: Decimal | None
    limit_aggregate: Decimal | None
    premium: Decimal | None


class NamedInsuredOut(RemovalOut):
    id: uuid.UUID
    name: str
    relation: NamedInsuredRelation
    relation_note: str | None
    operations: str | None
    state: str | None
    tax_id: str | None
    under_named_insured_id: uuid.UUID | None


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
    # Missing when the loss run did not give them: never zero.
    paid: Decimal | None
    reserved: Decimal | None
    incurred: Decimal | None
    status: LossStatus | None
    valuation_date: date | None
    excluded: bool
    excluded_reason: str | None


class FindingOut(BaseModel):
    code: str
    severity: str = "error"
    message: str
    fields: list[str] = []
    settled: bool = False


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
    exposures: list[ExposureOut]
    exposure_periods: list[ExposurePeriodOut]
    underlying_policies: list[UnderlyingPolicyOut]
    named_insureds: list[NamedInsuredOut]
    vehicles: list[VehicleOut]
    losses: list[LossOut]
    vehicle_groups: list[VehicleGroupOut]
    loss_periods: list[LossPeriodOut]
    # The broker's office, and the retailer behind a wholesaler's submission (B4).
    office: BrokerOfficeOut | None
    retail_broker: BrokerSummary | None
    # Lines a person dropped (DP10): [{line, reason, user_id, at}].
    dropped_lines: list[dict[str, Any]]
    fact_counts: FactCounts
    # What the checks across its documents found for a person to look at.
    attention: list[FindingOut]
    conflicts: list[FindingOut]
    # Values of the fields the configuration owner added, by key; a line's under the line.
    custom_values: dict[str, Any]
    renewal_of_submission_id: uuid.UUID | None
    follow_up_ready: bool
    document_count: int
    allowed_actions: list[AllowedActionOut]
    hold: HoldOut | None
    # Handed off with a clearance flag open: what it is about and what to do, for this reader.
    flag_open: str | None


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
    # Broker offices with submissions, named with their broker.
    offices: list[BrokerOfficeOut] = []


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
    model_route: str  # "anthropic", "foundry-claude" or "foundry-gpt"
    suggestion_mail: Literal["smtp", "not_configured"]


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
    # The model's own answer, kept beside a person's choice (DP20), and who chose.
    classified_as: DocumentType | None
    type_set_by_user_id: uuid.UUID | None
    # A document read once is not read again as another type: a new file is asked for.
    already_read: bool
    submission_id: uuid.UUID | None
    inbound_email_id: uuid.UUID | None
    # "received Dec 30, 2026", only when another document of the file has the same name.
    received: str | None = None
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
    # A person gave it as their own estimate, and whether the field takes one (T8).
    estimated: bool = False
    may_be_estimated: bool = False
    # A person confirmed or corrected it before a paper came that says something else.
    contradicted: bool = False


class SlotConfidence(BaseModel):
    """How sure the readings were, over the values now on the submission from one slot."""

    slot: ExtractionSlot
    confidence: Decimal
    values: int
    low: int  # values below 70%


class FactList(BaseModel):
    score_failed: bool = False
    facts: list[FactOut]
    counts: FactCounts
    confidence: list[SlotConfidence] = []
    # Proposed facts with a flag or without verified evidence: look at these first.
    needs_attention: int


class OverrideRequest(BaseModel):
    value: Any
    reason: str = Field(min_length=3, max_length=2000)
    # The reviewer's own estimate (depth contract T8): refused on a field that takes none.
    estimated: bool = False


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
    can_retry: bool
    submissions: list[EmailSubmissionOut]


class SubmissionRef(BaseModel):
    id: uuid.UUID
    reference: str
    insured_name: str


class ChangedSubmission(SubmissionRef):
    name_after: str | None
    reviewed: int
    written: list[str]
    score: Literal["again", "stays"] | None


class EmailDeletion(BaseModel):
    """Whether the person asking may delete the email, and what it would remove."""

    allowed: bool
    reason: str | None  # why not, when not allowed
    submissions_deleted: list[SubmissionRef]
    submissions_changed: list[ChangedSubmission]
    documents: int
    other_emails: int  # emails whose documents go with a deleted submission


class AttachedEmailOut(BaseModel):
    """An email attached to the email that intake opened, and who wrote it."""

    document_id: uuid.UUID
    filename: str
    # None when the file holds no internet address, as an Outlook file may.
    sender: str | None
    sender_name: str | None
    # The address is one of the organisation's own users'.
    internal: bool
    # The broker the address is a contact of, or whose email domain it has; else None.
    broker: BrokerSummary | None


class EmailDetail(EmailListItem):
    body: str
    reading: dict[str, Any] | None
    documents: list[DocumentOut]
    # Who uploaded it; None when it came from the mailbox or the sample inbox.
    uploaded_by: str | None = None
    deletion: EmailDeletion
    # True when the same email had been received before and was not stored again.
    duplicate: bool = False
    # The broker the sender is a contact of, or whose email domain it has; else None.
    sender_broker: BrokerSummary | None
    # The sender's address, or its domain, is one of the organisation's own users'.
    sender_internal: bool
    attached_emails: list[AttachedEmailOut]
    # A suggestion for a person, never acted on by itself: when the sender is matched to
    # no broker, the one broker every attached email matched to a broker is matched to.
    suggested_broker: BrokerSummary | None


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


class IntakeBroker(Out):
    """A broker in the list a person chooses from when naming who sent an email."""

    id: uuid.UUID
    name: str
    kind: BrokerKind
    appointed: bool
    email_domain: str | None
    offices: list[BrokerOfficeOut]


class NewBrokerOffice(BaseModel):
    name: str = Field(max_length=200)
    city: str = Field(max_length=100)
    # Two letters; surrounding spaces and case are forgiven where it is read.
    state: str = Field(max_length=20)


class NewBrokerContact(BaseModel):
    name: str = Field(max_length=200)
    email: str = Field(max_length=320)
    phone: str | None = Field(default=None, max_length=40)


class AddBrokerRequest(BaseModel):
    """A broker that is not in the list yet, with the office it works from and, when
    known, the contact who writes from it. What a person may type wrongly is checked,
    with words, by `app.intake.brokers`."""

    name: str = Field(max_length=200)
    kind: BrokerKind = BrokerKind.RETAILER
    appointed: bool = False
    email_domain: str | None = Field(default=None, max_length=255)
    office: NewBrokerOffice
    contact: NewBrokerContact | None = None


class BrokerContactOut(Out):
    id: uuid.UUID
    name: str
    email: str


class ListedBroker(Out):
    """A broker in the list the configuration owner and approver remove brokers from."""

    id: uuid.UUID
    name: str
    kind: BrokerKind
    appointed: bool
    email_domain: str | None
    offices: list[BrokerOfficeOut]
    contacts: list[BrokerContactOut]
    added_at: datetime
    removable: bool
    # Why it cannot be removed, in the words a refusal gives; None when it can.
    refusal: str | None


class RemoveBrokerRequest(BaseModel):
    # Checked where it is read (`app.brokers`), so a missing or short reason is refused
    # in words rather than as a validation list.
    reason: str | None = None


class BrokerRemoved(BaseModel):
    id: uuid.UUID
    name: str
    offices_removed: int
    contacts_removed: int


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
    model_route: str  # "anthropic", "foundry-claude" or "foundry-gpt"
    # None when no mailbox is connected and none has been checked.
    mailbox: MailboxOut | None = None


# -- the whole-path contract (docs/contracts/whole-path.md, section 7) ----------------
# Shapes the lanes share. A lane adds routes that use them; a shape only its own routes
# return may live in its own package. Money is a string in JSON (Decimal).


class IndustryOut(BaseModel):
    key: str
    name: str
    segment: str


class ReasonMarkOut(BaseModel):
    """Where a tier stands in a reason's text, counted in characters (code points):
    `text[start:end]` are the words the tier's mark stands for, naming `line` when it is
    set. The screen draws the mark from these and never looks for a tier's word."""

    start: int
    end: int
    tier: Tier
    line: Line | None = None


class ReasonOut(BaseModel):
    """One reason behind a score, worded by code (never by a model)."""

    text: str
    helps: bool | None = Field(description="true helps, false hurts, null neither")
    # tier, flags, hit_ratio, likelihood_to_bind; appetite and profitability on a kept score.
    factor: str
    link: str | None = None  # what it leads to: a rule, a passage, a broker's record
    # A suggested decline, of the submission or one line: the queue lists every one (T11).
    decline: bool = False
    # Only a line's decline and the tier have marks; a reason kept from before has none.
    marks: list[ReasonMarkOut] = []


class VehicleGroupOut(Out):
    id: uuid.UUID
    vehicle_type: VehicleType
    truck_size: TruckSize | None
    radius: RadiusBand | None
    count: int
    unit: VehicleUnit | None
    business_use: BusinessUse | None
    garaging_state: str | None
    total_value: Decimal | None
    removed_at: datetime | None
    removed_reason: str | None


class LossPeriodOut(Out):
    id: uuid.UUID
    line: Line
    period_start: date
    period_end: date
    carrier: str | None
    valuation_date: date | None


# versions and approval


class ApprovalOut(Out):
    id: uuid.UUID
    round: int
    submitted_by: UserSummary
    submitted_at: datetime
    submitter_note: str | None
    decision: ApprovalDecision
    decided_by: UserSummary | None
    decided_at: datetime | None
    comment: str | None


class VersionOut(Out):
    id: uuid.UUID
    kind: ConfigKind
    number: int
    status: VersionStatus
    origin: VersionOrigin
    based_on_version_id: uuid.UUID | None
    created_by: UserSummary | None
    created_at: datetime
    approved_at: datetime | None
    approvals: list[ApprovalOut] = []


class ApprovalDecisionIn(BaseModel):
    # Older clients omit the round. They receive a reload instruction (409).
    round: int | None = Field(default=None, strict=True)
    comment: str | None = Field(default=None, max_length=4000)


class SubmitVersionIn(BaseModel):
    note: str | None = Field(default=None, max_length=4000)


# rules, passages, notes, the conversation


class ConditionOut(BaseModel):
    field: str
    is_: str = Field(alias="is", serialization_alias="is")
    value: Any = None

    model_config = ConfigDict(populate_by_name=True)


class RuleIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    rule_set: str = Field(min_length=1, max_length=120)
    applies_to: RuleSubject
    line: Line | None = None
    conditions: list[ConditionOut]
    outcome: RuleOutcome
    message: str = Field(min_length=1, max_length=2000)
    points: Decimal | None = Field(default=None, ge=0)
    endorsement_code: str | None = None
    passage_id: uuid.UUID | None = None


class RuleOut(Out):
    id: uuid.UUID
    version_id: uuid.UUID
    ordinal: int
    name: str
    rule_set: str
    applies_to: RuleSubject
    line: Line | None
    conditions: list[ConditionOut]
    outcome: RuleOutcome
    message: str
    points: Decimal | None
    endorsement_code: str | None = None
    passage_id: uuid.UUID | None
    origin: RuleOrigin
    decision: Decision
    edited: bool
    decided_by: UserSummary | None = None
    decided_at: datetime | None
    # The rule in plain words, written by code from the rule itself.
    wording: str = ""


class GuideDocumentOut(Out):
    id: uuid.UUID
    filename: str
    content_type: str
    size_bytes: int
    page_count: int | None
    created_at: datetime


class PassageOut(Out):
    id: uuid.UUID
    document_id: uuid.UUID | None
    ordinal: int
    kind: PassageKind
    page: int | None
    locator: str | None
    text: str
    context: str | None
    disposition: PassageDisposition
    # How it is covered: by rules, by a note, or not at all.
    covered_by: Literal["rule", "note", "none"] = "none"


class NoteOut(Out):
    id: uuid.UUID
    passage_id: uuid.UUID | None
    text: str
    origin: RuleOrigin
    decision: Decision
    # A playbook's "look for": the colour of the flag it raises, the configuration
    # owner's (depth contract T13); empty is red.
    colour: FlagColour | None = None


class MessageOut(Out):
    id: uuid.UUID
    ordinal: int
    author: MessageAuthor
    user: UserSummary | None = None
    body: str
    passage_ids: list[str]
    proposed: dict[str, Any]
    model: str | None
    created_at: datetime


class MessageIn(BaseModel):
    body: str = Field(min_length=1, max_length=8000)
    passage_ids: list[uuid.UUID] = []


class ThreadOut(BaseModel):
    version_id: uuid.UUID
    messages: list[MessageOut]


class CustomFieldIn(BaseModel):
    key: str = Field(pattern=r"^[a-z][a-z0-9_]{1,79}$")
    label: str = Field(min_length=1, max_length=200)
    type: CustomFieldType
    choices: list[str] = []
    scope: CustomFieldScope
    line: Line | None = None


class CustomFieldOut(Out):
    id: uuid.UUID
    key: str
    label: str
    type: CustomFieldType
    choices: list[str]
    scope: CustomFieldScope
    line: Line | None
    status: CustomFieldStatus
    origin: CustomFieldOrigin


class IndustryTypeOut(Out):
    key: str
    name: str
    segment: str


class SicMappingOut(Out):
    sic_code: str
    description: str | None
    industry_type_key: str


# rule results and scores


class RuleResultOut(Out):
    id: uuid.UUID
    rule_id: uuid.UUID
    result: RuleResultKind
    subjects: list[dict[str, Any]]
    missing_fields: list[str]
    # Each fact read: its field and whether it was proposed or confirmed.
    facts_read: list[dict[str, Any]]


class EvaluationOut(Out):
    id: uuid.UUID
    version_id: uuid.UUID
    kind: EvaluationKind
    trigger: EvaluationTrigger
    ran_at: datetime
    is_current: bool
    results: list[RuleResultOut] = []


class ScoreComponentOut(BaseModel):
    """A component of a score of structure 2 (depth contract T15, T16)."""

    key: ScoreComponent
    label: str
    on: bool
    available: bool
    # The flag score is always ticked (T15): the screen draws its tick fixed.
    always_on: bool = False
    weight: Decimal
    value: Decimal | None = None
    # What it counts for in the average: its value, or 50 when it could not be worked out.
    counts_as: Decimal | None = None
    counts_as_50_because: str | None = None
    why_not_worked_out: str | None = None


class ScoreOut(Out):
    id: uuid.UUID
    state: ScoreState
    value: Decimal | None
    tier: Tier
    structure: int = 1
    components: list[ScoreComponentOut] = []
    reasons: list[ReasonOut] = []
    appetite_version_id: uuid.UUID | None = None
    settings_version_id: uuid.UUID
    computed_at: datetime


class ComponentIn(BaseModel):
    # Read loosely: the settings' own check words every refusal (`app.triage.settings`).
    key: str = Field(max_length=40)
    on: bool = False
    weight: Any = None


class ScoreSettingsIn(BaseModel):
    """The score settings of structure 2 (depth contract 20.2, 20.4), read loosely so the
    settings' own check refuses what does not fit, each with its reason."""

    components: list[ComponentIn] = Field(max_length=len(ScoreComponent) * 2)
    tier_values: dict[str, Any]
    points_prefer: Any = None
    points_flag: Any = None
    hit_ratio_k: Any = None
    hit_ratio_min_quotes: Any = None


class ScoreSettingsOut(BaseModel):
    """A version's numbers. Structure 2 holds the components and the tier values; a
    version kept from structure 1 holds the three weights and the tier points."""

    model_config = ConfigDict(from_attributes=True)

    version_id: uuid.UUID
    structure: int
    components: list[ScoreComponentOut] = []
    tier_values: dict[str, Decimal] = {}
    points_prefer: Decimal
    points_flag: Decimal
    hit_ratio_k: Decimal
    hit_ratio_min_quotes: int
    weight_appetite: Decimal | None = None
    weight_profitability: Decimal | None = None
    weight_hit_ratio: Decimal | None = None
    tier_points: dict[str, Decimal] | None = None


class ProfitabilityRowOut(Out):
    line: Line
    state: str
    industry_type_key: str
    tier: str
    note: str | None


class HitRatioOut(BaseModel):
    broker_id: uuid.UUID
    binds: int
    quotes: int
    ratio: Decimal | None
    adjusted_ratio: Decimal | None
    book_average: Decimal | None
    level: str | None  # low, below_average, average, above_average, high
    enough_history: bool


# clearance


class ClearanceFindingOut(Out):
    id: uuid.UUID
    # Empty for a reader who may not open the other file.
    kind: ClearanceKind | None
    other_submission_id: uuid.UUID | None
    other_insured_id: uuid.UUID | None
    basis: dict[str, Any]
    status: FindingStatus
    resolution: ClearanceResolution | None
    reason: str | None
    resolved_by: UserSummary | None = None
    resolved_at: datetime | None


class ClearanceResolutionIn(BaseModel):
    resolution: ClearanceResolution
    reason: str = Field(min_length=1, max_length=4000)


class SubmissionLinkOut(Out):
    earlier_submission_id: uuid.UUID
    relation: LinkRelation


class RenewalValueOut(BaseModel):
    field: str
    label: str
    earlier: Any
    earlier_source: str | None
    now: Any
    now_source: str | None
    differs: bool


class RenewalComparisonOut(BaseModel):
    earlier_submission_id: uuid.UUID
    values: list[RenewalValueOut]
    changed: int


# endorsements and outcomes


class EndorsementOut(Out):
    id: uuid.UUID
    code: str
    # Empty at home: titles are loaded at work. Shown as "Endorsement <code>".
    title: str | None
    description: str | None


class EndorsementSelectionOut(Out):
    id: uuid.UUID
    line: Line
    endorsement: EndorsementOut
    recommended: bool
    rule_result_id: uuid.UUID | None
    selected: bool
    change_reason: str | None
    changed_at: datetime | None


class EndorsementChangeIn(BaseModel):
    line: Line
    endorsement_code: str
    selected: bool
    reason: str = Field(min_length=1, max_length=4000)


class OutcomeIn(BaseModel):
    kind: OutcomeKind
    occurred_on: date
    # The time of day, if the person has it (DP3).
    occurred_at: time | None = None
    # Exactly as the existing system reported it, if the person has it; for "indicated",
    # the figure typed from the rating system (DP2).
    premium: Decimal | None = Field(default=None, ge=0)
    # A premium for each line, as reported, with a quoted or bound outcome (D2).
    line_premiums: dict[Line, Decimal] = Field(default_factory=dict)
    note: str | None = Field(default=None, max_length=4000)


class LinePremiumOut(Out):
    line: Line
    premium: Decimal
    source: OutcomeSource
    reported_on: date | None


class OutcomeOut(Out):
    id: uuid.UUID
    kind: OutcomeKind
    occurred_on: date
    occurred_at: time | None = None
    premium: Decimal | None
    source: OutcomeSource
    recorded_by: UserSummary | None = None
    note: str | None
    import_id: uuid.UUID | None = None
    # As reported, never summed or split; the lines with none are counted, not zero.
    line_premiums: list[LinePremiumOut] = []
    lines_unknown: int = 0


# outside data and the summary


class OutsideFindingOut(Out):
    id: uuid.UUID
    kind: str
    occurred_on: date | None
    summary: str
    details: dict[str, Any]
    source_reference: str | None
    matched_name: str | None
    matched_is_insured: bool
    hidden: bool
    hidden_reason: str | None


class OutsideDataResultOut(Out):
    id: uuid.UUID
    source: OutsideSource
    connector: str
    connector_version: str | None
    requested_at: datetime
    status: OutsideStatus
    synthetic: bool
    findings: list[OutsideFindingOut] = []


class LocationGradeOut(Out):
    location_id: uuid.UUID
    kind: GradeKind
    subject: GradeSubject
    grade: Grade


class SummaryOut(Out):
    id: uuid.UUID
    # An opening, then each line's exposure, financials, claims and flags; each sentence
    # with what it cites; and what is missing.
    sections: dict[str, Any]
    model: str
    prompt_version: str
    written_at: datetime
    stale_since: datetime | None


class LossGridCell(BaseModel):
    """A value, or why there is none: "unknown" (an amount missing) or "no_loss_run".

    `count` is the claims reported; `open` those of them open or reopened, None when a
    claim's status is not stated (missing is not zero)."""

    count: int | None
    open: int | None = None
    paid: Decimal | None
    reserved: Decimal | None
    incurred: Decimal | None
    state: Literal["known", "unknown", "no_loss_run"]


class LossGridOut(BaseModel):
    years: list[int]
    lines: list[Line]
    cells: dict[str, dict[str, LossGridCell]]  # line -> policy year -> cell


class MissingItemOut(BaseModel):
    kind: Literal[
        "field", "governing_state", "loss_run_year", "contradicted_value", "proposed_value",
        "document",
    ]  # fmt: skip
    label: str
    line: Line | None = None
    field: str | None = None
    subject_id: uuid.UUID | None = None  # the record of a contradicted value


# deliveries


class SenderIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    product: str = Field(min_length=1, max_length=200)


class SenderOut(Out):
    id: uuid.UUID
    name: str
    product: str
    key_prefix: str
    active: bool
    last_delivery_at: datetime | None
    created_at: datetime
    # Shown once, when the key is issued; never stored or shown again.
    key: str | None = None


class DeliveryEvidenceIn(BaseModel):
    document: str
    page: int | None = None
    cell: str | None = None
    quote: str


class DeliveryValueIn(BaseModel):
    path: str
    value: Any
    evidence: DeliveryEvidenceIn | None = None
    # Read only to say it is not taken: only a person marks an estimate (depth contract T8).
    estimated: bool | None = None


class DeliveryDocumentIn(BaseModel):
    name: str
    content_type: str
    content_base64: str


class DeliveryBrokerIn(BaseModel):
    name: str
    email: str


class DeliveryIn(BaseModel):
    """The published shape an outside ingestion product delivers (plan section 9a)."""

    external_id: str = Field(min_length=1, max_length=200)
    product: str = Field(min_length=1, max_length=200)
    product_version: str | None = None
    broker: DeliveryBrokerIn
    documents: list[DeliveryDocumentIn] = []
    values: list[DeliveryValueIn]


class DeliveryOut(Out):
    id: uuid.UUID
    external_id: str
    product: str
    product_version: str | None
    received_at: datetime
    status: DeliveryStatus
    findings: list[dict[str, Any]]
    error: str | None
    value_count: int
    submission_id: uuid.UUID | None


# portfolio, feedback


class PortfolioTargetIn(BaseModel):
    year: int = Field(ge=2000, le=2100)
    dimension: TargetDimension
    key: str = Field(min_length=1, max_length=80)
    measure: TargetMeasure
    target: int = Field(ge=0)


class PortfolioTargetOut(PortfolioTargetIn):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID


class FunnelOut(BaseModel):
    stages: list[StageCount]
    quoted: int
    bound: int


class MixRowOut(BaseModel):
    dimension: TargetDimension
    key: str
    label: str
    submissions: int
    bound: int
    target_submissions: int | None
    target_bound: int | None


class FeedbackIn(BaseModel):
    subject_type: FeedbackSubject
    subject_id: uuid.UUID
    verdict: Verdict
    comment: str | None = Field(default=None, max_length=4000)


class FeedbackOut(Out):
    id: uuid.UUID
    subject_type: FeedbackSubject
    subject_id: uuid.UUID
    submission_id: uuid.UUID | None
    verdict: Verdict
    comment: str | None
    user: UserSummary | None = None
    updated_at: datetime
