"""The ground truth: what a perfectly read submission package would contain."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

Line = Literal["general_liability", "commercial_auto", "workers_compensation", "excess", "property"]
LINE_ORDER: tuple[Line, ...] = (
    "general_liability",
    "commercial_auto",
    "workers_compensation",
    "excess",
    "property",
)
VehicleType = Literal[
    "trucks_tractors_trailers", "private_passenger", "public", "special", "dealers_garages"
]
TruckSize = Literal["light", "medium", "heavy", "extra_heavy"]
Radius = Literal["local", "intermediate", "long_distance"]
Ending = Literal["declined", "withdrawn", "lost", "bound"]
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


def anniversary(day: date, years: int = 1) -> date:
    """The same day `years` later; 29 February becomes 28 February in a common year."""
    try:
        return day.replace(year=day.year + years)
    except ValueError:
        return day.replace(year=day.year + years, day=28)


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
    # The owner's fictional SIC codes (synth/uw_synth/inputs); None when the broker gave none.
    sic_code: str | None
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
    governing_state: str
    deductible: Decimal
    valuation: Literal["replacement_cost", "actual_cash_value"]


class LiabilityCoverage(Model):
    governing_state: str
    each_occurrence: Decimal
    general_aggregate: Decimal
    products_aggregate: Decimal
    deductible: Decimal


class AutoCoverage(Model):
    governing_state: str
    liability_limit: Decimal


class WorkersCompensationCoverage(Model):
    governing_state: str
    employers_liability_limit: Decimal


class ExcessCoverage(Model):
    governing_state: str
    limit: Decimal


class RequestedCoverage(Model):
    general_liability: LiabilityCoverage | None = None
    commercial_auto: AutoCoverage | None = None
    workers_compensation: WorkersCompensationCoverage | None = None
    excess: ExcessCoverage | None = None
    property: PropertyCoverage | None = None


class VehicleGroup(Model):
    """One kind of vehicle on a commercial auto submission. Labels only."""

    vehicle_type: VehicleType
    truck_size: TruckSize | None
    radius: Radius
    count: int


class LossPeriod(Model):
    """A policy period the prior carrier's loss run covers for one line."""

    line: Line
    period_start: date
    period_end: date
    carrier: str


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
    vehicle_groups: list[VehicleGroup] = []
    loss_periods: list[LossPeriod] = []
    # What clearance should find (contract, m2a-clearance): a renewal of a bound history
    # submission, or the same insured as another open submission, from the same broker
    # (a duplicate) or another (a competing broker).
    planted: Literal["renewal", "duplicate", "competing_broker"] | None = None
    planted_with: UUID | None = None
    # What a playbook "look for" should find (generator 0.6.0): the claim number whose
    # description was planted, and the locator of the passage in
    # synth/uw_synth/inputs/playbook_key.py.
    planted_claim: str | None = None
    planted_claim_passage: str | None = None


class ClosedSubmission(Model):
    """A closed submission in the synthetic history, standing in for an outcome import."""

    id: UUID
    reference: str
    insured_id: UUID
    broker_id: UUID
    producer_id: UUID
    lines: list[Line]
    received_on: date
    effective_date: date
    quoted_on: date | None
    ending: Ending
    ended_on: date
    # What the import carries beside the ending (generator 0.4.0): each line's governing
    # state and limits, the insured's premises (with values when property was requested)
    # and, on commercial auto, the vehicles.
    requested_coverage: RequestedCoverage = RequestedCoverage()
    locations: list[Location] = []
    vehicle_groups: list[VehicleGroup] = []


class Dataset(Model):
    generator_version: str
    seed: int
    as_of: date
    brokers: list[Broker]
    insureds: list[Insured]
    submissions: list[Submission]
    # About 600 closed submissions over the 36 months before `as_of` (synthetic).
    history: list[ClosedSubmission] = []
