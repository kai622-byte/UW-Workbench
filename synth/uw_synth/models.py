"""The ground truth: what a perfectly read submission package would contain."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

Line = Literal["property", "general_liability"]
ConstructionType = Literal[
    "frame",
    "joisted_masonry",
    "non_combustible",
    "masonry_non_combustible",
    "modified_fire_resistive",
    "fire_resistive",
]
ExposureBasis = Literal["payroll", "sales", "area"]
LossStatus = Literal["open", "closed", "reopened"]


class Model(BaseModel):
    model_config = ConfigDict(frozen=True)


class Address(Model):
    street: str
    city: str
    state: str
    postal_code: str
    county: str


class Producer(Model):
    id: UUID
    name: str
    email: str
    phone: str


class Broker(Model):
    id: UUID
    name: str
    appointed: bool
    address: Address
    email_domain: str
    producers: list[Producer]


class Insured(Model):
    id: UUID
    legal_name: str
    dba: str | None
    tax_id: str
    industry_code: str  # NAICS 2022
    industry_description: str
    year_established: int
    mailing_address: Address
    annual_revenue: Decimal
    annual_payroll: Decimal
    employees: int


class Building(Model):
    number: int
    description: str
    construction_type: ConstructionType
    occupancy: str
    year_built: int
    stories: int
    square_feet: int
    protection_class: int  # 1 (best) to 10 (no recognised protection)
    sprinklered: bool
    building_value: Decimal
    contents_value: Decimal
    business_income_value: Decimal


class Location(Model):
    number: int
    address: Address
    latitude: float
    longitude: float
    buildings: list[Building]


class LiabilityExposure(Model):
    class_code: str  # illustrative in-house code, not a bureau classification
    class_description: str
    exposure_basis: ExposureBasis
    exposure_amount: Decimal


class Loss(Model):
    line: Line
    policy_year: int
    carrier: str
    claim_number: str
    policy_period_start: date
    policy_period_end: date
    date_of_loss: date
    date_reported: date
    description: str
    paid: Decimal
    reserved: Decimal
    status: LossStatus


class PropertyCoverage(Model):
    deductible: Decimal
    valuation: Literal["replacement_cost", "actual_cash_value"]


class LiabilityCoverage(Model):
    each_occurrence: Decimal
    general_aggregate: Decimal
    products_aggregate: Decimal
    deductible: Decimal


class RequestedCoverage(Model):
    property: PropertyCoverage | None = None
    general_liability: LiabilityCoverage | None = None


class Email(Model):
    message_id: str
    sender: str
    recipient: str
    subject: str
    body: str
    received_at: datetime


class Submission(Model):
    id: UUID
    reference: str
    insured_id: UUID
    broker_id: UUID
    producer_id: UUID
    lines: list[Line]
    effective_date: date
    expiration_date: date
    prior_carrier: str
    email: Email
    requested_coverage: RequestedCoverage
    locations: list[Location]
    liability_exposures: list[LiabilityExposure]
    losses: list[Loss]


class Dataset(Model):
    generator_version: str
    seed: int
    as_of: date
    brokers: list[Broker]
    insureds: list[Insured]
    submissions: list[Submission]
