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
    ExposureBasis,
    Line,
    LossStatus,
    RoleKey,
    Stage,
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
    street: str
    city: str
    state: str
    postal_code: str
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
    total_insured_value: Decimal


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
    line: Line
    policy_year: int
    carrier: str | None
    claim_number: str | None
    date_of_loss: date | None
    description: str | None
    paid: Decimal
    reserved: Decimal
    status: LossStatus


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
    total_insured_value: Decimal
    locations: list[LocationOut]
    liability_exposures: list[LiabilityExposureOut]
    losses: list[LossOut]
    fact_counts: FactCounts
    allowed_actions: list[AllowedActionOut]


class StageCount(BaseModel):
    stage: Stage
    label: str
    count: int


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
