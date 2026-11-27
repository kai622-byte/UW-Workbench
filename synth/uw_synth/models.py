"""The ground truth: what a perfectly read submission package would contain."""

from __future__ import annotations

from datetime import date, datetime, time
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
# Exposure research 6.1: what an exposure row counts. The last two only for earlier years.
Measure = Literal[
    "payroll", "sales", "area", "subcontracted_cost", "admissions", "units", "each",
    "operating_expenditures", "employees", "drivers", "cost_of_hire", "miles",
    "power_units", "insured_value",
]  # fmt: skip
PeriodKind = Literal["estimated", "audited", "not_stated"]
VehicleUnit = Literal["truck", "tractor", "trailer"]
BusinessUse = Literal["service", "retail", "commercial"]
UnderlyingLine = Literal[
    "general_liability", "commercial_auto", "employers_liability", "excess", "other"
]
Relation = Literal[
    "first_named", "subsidiary", "affiliate", "parent", "joint_venture", "trading_name", "other"
]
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
    # The office the producer works from (generator 0.6.0).
    office_id: UUID | None = None


class BrokerOffice(Model):
    """One office of a broker (depth contract 4.2), between the broker and its producers."""

    id: UUID
    name: str
    city: str
    state: str


class Broker(Model):
    id: UUID
    name: str
    appointed: bool
    address: Address
    email_domain: str
    producers: list[Producer]
    # A wholesaler places a retailer's clients (whole-path 10.3, B4; generator 0.6.0).
    kind: Literal["retailer", "wholesaler"] = "retailer"
    offices: list[BrokerOffice] = []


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
    # The year the roof was laid or last replaced; None when the statement gives none.
    roof_year: int | None = None


class Location(Model):
    number: int
    address: Address
    latitude: float
    longitude: float
    buildings: list[Building]


class Exposure(Model):
    """One measure of one line for the term asked for (exposure research 6.2). Class codes
    are our own (GL-nnnn, WC-nnnn), never a bureau's."""

    line: Line
    class_code: str | None = None
    class_description: str | None = None
    state: str | None = None
    location_number: int | None = None
    measure: Measure
    unit_label: str | None = None  # for "each" only
    amount: Decimal | None = None  # None when the application leaves it blank


class ExposurePeriod(Model):
    """One measure of one line in an earlier policy year, as a total for the line."""

    line: Line
    measure: Measure
    period_start: date
    period_end: date
    amount: Decimal
    kind: PeriodKind


class Vehicle(Model):
    """One vehicle on a schedule of vehicles: its identification number, model year, make
    and model, and what places it in a group (type, size, unit)."""

    vin: str  # 17 characters, with a valid check digit unless planted otherwise
    model_year: int
    # Real makers' names, chosen by the generator; the
    # identification number stays invented. A model is left blank now and then.
    make: str | None = None
    model: str | None = None
    vehicle_type: VehicleType
    truck_size: TruckSize | None = None
    unit: VehicleUnit | None = None


class UnderlyingPolicy(Model):
    """One policy under the excess asked for. Its premium exactly as the submission reports
    it; None when not given."""

    line: UnderlyingLine
    description: str | None = None
    carrier: str
    period_start: date
    period_end: date
    limit_each: Decimal
    limit_aggregate: Decimal | None = None
    premium: Decimal | None = None


class NamedInsured(Model):
    """An organisation the submission asks to cover. The first is the insured."""

    name: str
    relation: Relation
    relation_note: str | None = None
    operations: str | None = None
    state: str | None = None
    tax_id: str | None = None
    # The name of the named insured it sits under; None for the first named insured.
    under: str | None = None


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
    # As the broker reports it, invented (depth contract T7): renewals and some new
    # business only.
    expiring_premium: Decimal | None = None


class LiabilityCoverage(Model):
    governing_state: str
    each_occurrence: Decimal
    general_aggregate: Decimal
    products_aggregate: Decimal
    deductible: Decimal
    # As the broker reports it, invented (depth contract T7): renewals and some new
    # business only.
    expiring_premium: Decimal | None = None


class AutoCoverage(Model):
    governing_state: str
    liability_limit: Decimal
    # As the broker reports it, invented (depth contract T7): renewals and some new
    # business only.
    expiring_premium: Decimal | None = None


class WorkersCompensationCoverage(Model):
    governing_state: str
    employers_liability_limit: Decimal
    # As the broker reports it, invented (depth contract T7): renewals and some new
    # business only.
    expiring_premium: Decimal | None = None


class ExcessCoverage(Model):
    governing_state: str
    limit: Decimal
    attachment_point: Decimal | None = None
    # As the broker reports it, invented (depth contract T7): renewals and some new
    # business only.
    expiring_premium: Decimal | None = None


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
    # Exposure research 6.1 (generator 0.6.0): unit and use for trucks, tractors and
    # trailers only; the garaging state and the group's total value as given.
    unit: VehicleUnit | None = None
    business_use: BusinessUse | None = None
    garaging_state: str | None = None
    total_value: Decimal | None = None


class LossPeriod(Model):
    """A policy period the prior carrier's loss run covers for one line."""

    line: Line
    period_start: date
    period_end: date
    carrier: str
    # The date the loss run values its claims at (generator 0.6.0).
    valuation_date: date | None = None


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
    # Every line's measures for the term (was `liability_exposures`, general liability only).
    exposures: list[Exposure]
    losses: list[Loss]
    vehicle_groups: list[VehicleGroup] = []
    loss_periods: list[LossPeriod] = []
    # Generator 0.6.0 (depth contract section 8).
    office_id: UUID | None = None
    retail_broker_id: UUID | None = None  # the retailer, on a wholesaler's submission
    exposure_periods: list[ExposurePeriod] = []
    vehicles: list[Vehicle] = []  # a schedule of vehicles, on commercial auto
    underlying: list[UnderlyingPolicy] = []  # on every excess submission
    named_insureds: list[NamedInsured] = []  # the first is the insured
    # Whether the package carries a schedule of named insureds (a third of submissions).
    named_insured_schedule: bool = False
    # What clearance should find (contract): a renewal of a bound history
    # submission, or the same insured as another open submission, from the same broker
    # (a duplicate) or another (a competing broker).
    planted: (
        Literal[
            "renewal",
            "duplicate",
            "competing_broker",
            # Generator 0.6.0: a second wholesaler for the same retailer, and one for a
            # different retailer (B4); a named insured close to a sanctions entry (DP6).
            "second_wholesaler",
            "other_retailer",
            "sanctions_near_match",
            # Generator 0.6.1 (whole-path 10.3, B1 and B2): received more than the 90-day
            # window before its effective date; received long enough ago, with no reply
            # since, for its clearance to lapse; and another broker's submission against a
            # planted renewal, carrying a broker of record letter.
            "too_early",
            "clearance_lapse",
            "broker_of_record_letter",
        ]
        | None
    ) = None
    planted_with: UUID | None = None
    # What a playbook "look for" should find (generator 0.6.0): the claim number whose
    # description was planted, and the locator of the passage in
    # synth/uw_synth/inputs/playbook_key.py.
    planted_claim: str | None = None
    planted_claim_passage: str | None = None
    # A broker of record letter on the file (generator 0.6.1), as it was received.
    letter: BrokerOfRecordLetter | None = None


class BrokerOfRecordLetter(Model):
    """A letter from the insured naming its broker of record for some lines (whole-path
    10.3, B1), on the insured's letterhead and signed by an officer. Invented."""

    from_broker_id: UUID  # the broker it replaces
    to_broker_id: UUID  # the broker it appoints
    lines: list[Line]
    letter_date: date
    received_at: datetime
    signed_by: str
    signer_title: str


class SanctionsEntry(Model):
    """One name on the synthetic sanctions stand-in list (depth contract DP6). Invented."""

    name: str
    country: str
    program: str  # an invented programme label, not a real list's
    listed_on: date


class FactorRow(Model):
    """One row of the synthetic development and trend factor table (depth contract DP13):
    labelled synthetic, never a premium."""

    line: Line
    kind: Literal["development", "loss_trend", "exposure_trend"]
    maturity_months: int | None = None  # development
    measure: Measure | None = None  # exposure trend, money measures only
    factor: Decimal | None = None  # development
    annual_rate: Decimal | None = None  # trend


class ClassRow(Model):
    """One of our own classes (exposure research section 5): never a bureau's code."""

    line: Line
    code: str
    description: str
    measure: Measure
    group: str
    hazard_group: str | None = None  # workers compensation only


class OutcomeRow(Model):
    """One row of the outcome import in the workbench's own layout (depth contract DP8),
    for the closed history."""

    reference: str
    insured_name: str
    effective_date: date
    kind: Literal["quoted", "bound", "lost", "withdrawn", "declined", "indicated"]
    occurred_on: date
    occurred_at: time | None = None
    premium: Decimal | None = None
    line_premiums: dict[str, Decimal] = {}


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
    # Times of day for the seeded events (generator 0.6.0): received and quoted.
    received_at: datetime | None = None
    quoted_at: datetime | None = None


class Dataset(Model):
    generator_version: str
    seed: int
    as_of: date
    brokers: list[Broker]
    insureds: list[Insured]
    submissions: list[Submission]
    # About 600 closed submissions over the 36 months before `as_of` (synthetic).
    history: list[ClosedSubmission] = []
    # Generator 0.6.0 (depth contract section 8): our own class tables, the synthetic
    # factor table, the sanctions stand-in list and the outcome import of the history.
    class_rows: list[ClassRow] = []
    factor_rows: list[FactorRow] = []
    sanctions: list[SanctionsEntry] = []
    outcome_import: list[OutcomeRow] = []
