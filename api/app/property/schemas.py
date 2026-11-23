"""Shapes only this lane's routes return, built from the contract's shapes (contract
section 7)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from app.enums import Grade, GradeKind, GradeSubject, OutsideStatus
from app.schemas import BuildingOut

Measure = Literal["total", "building", "contents", "business_income"]
Sprinklered = Literal["yes", "no", "partly", "unknown"]


class ValueSum(BaseModel):
    """A sum over buildings. `value` is known only when every building's value is known
    (decision P31); otherwise it is null, `at_least` is the sum of what was given and
    `unknown` counts the buildings whose value was not."""

    value: Decimal | None
    at_least: Decimal
    unknown: int
    # Buildings that gave anything towards it: "at least $0" when some gave zero, plain
    # "unknown" when none gave anything. A sum over no buildings is unknown, never zero.
    given: int


class PremisesValue(BaseModel):
    location_id: uuid.UUID
    number: int
    address: str
    buildings: int
    value: ValueSum


class MeasureOut(BaseModel):
    """One measure (the total, or one of its parts) over the submission."""

    sum: ValueSum
    # Over the buildings whose value is known; `left_out` says how many were not.
    average: Decimal | None
    averaged: int
    left_out: int
    by_premises: list[PremisesValue]


class UnknownValue(BaseModel):
    """A building with a value not given: the warning beside the totals."""

    location_id: uuid.UUID
    location_number: int
    building_number: int
    address: str
    missing: list[str]  # building, contents, business_income


class InsuredValuesOut(BaseModel):
    has_property: bool
    premises: int
    buildings: int
    measures: dict[Measure, MeasureOut]
    unknown: list[UnknownValue]
    # Removed by a person (DP12) and left out of every figure above; a removed premises'
    # buildings are counted among the removed buildings.
    removed_premises: int = 0
    removed_buildings: int = 0


class Bucket(BaseModel):
    """Buildings in one group: how many, and their total insured value."""

    key: str  # "unknown" for buildings where the value was not given
    count: int
    value: ValueSum


class Range(BaseModel):
    low: int | None
    high: int | None
    unknown: int


class RoofBand(BaseModel):
    """Buildings whose roof is of an age band at the effective date ("unknown" when the
    roof year or the effective date is not known)."""

    key: str  # under_5, 5_to_9, 10_to_14, 15_to_19, 20_or_more, unknown
    count: int
    value: ValueSum
    # Fractions of the buildings, and of their total insured value; the second is null
    # when the band's value or the total is unknown.
    share_of_buildings: Decimal | None
    share_of_value: Decimal | None


class ConstructionOut(BaseModel):
    has_property: bool
    buildings: int
    construction: list[Bucket]
    decade_built: list[Bucket]
    occupancy: list[Bucket]
    protection_class: list[Bucket]
    sprinklered: list[Bucket]
    year_built: Range
    protection: Range
    # Average building area over buildings whose area was given.
    average_area: Decimal | None
    area_averaged: int
    area_left_out: int
    # The roof: the year laid or last replaced, and its age at the effective date.
    roof_year: Range
    roof_age: Range
    roof_bands: list[RoofBand]
    effective_date: date | None
    removed_buildings: int = 0


class Removal(BaseModel):
    """A removal mark (DP12), with who made it."""

    removed_at: datetime
    removed_by: str | None
    reason: str | None


class PremisesBuilding(BuildingOut):
    """A building under a premises, with its roof's age and its removal mark."""

    roof_age: int | None
    removal: Removal | None


class PremisesRow(BaseModel):
    location_id: uuid.UUID
    number: int
    street: str
    city: str
    state: str
    postal_code: str
    address: str
    total: ValueSum
    building_value: ValueSum
    contents_value: ValueSum
    business_income_value: ValueSum
    square_feet: ValueSum
    year_built: Range
    stories: Range  # low to high (the tallest is `high`), with how many are unknown
    construction: list[str]  # the types among its buildings, "unknown" included
    sprinklered: Sprinklered
    buildings: list[PremisesBuilding]  # removed ones included, marked
    latitude: float | None = None
    longitude: float | None = None
    # Set when a person removed the premises: its figures above are its own, and it
    # counts in no total.
    removal: Removal | None = None


class PremisesOut(BaseModel):
    # The premises the filters let through, this page: those that count first, in the
    # order asked, then the removed ones, struck through, by number.
    rows: list[PremisesRow]
    total: int  # premises that count on the submission (not removed), before the filters
    removed: int  # premises removed, before the filters
    matched: int  # premises the filters let through, removed ones included, before paging
    # Premises left out by the value range because their total is unknown.
    unknown_value_left_out: int
    states: list[str]
    cities: list[str]


class GradeValue(BaseModel):
    """The premises at one grade for one subject, and their insured value."""

    grade: Grade | None  # None: not graded (no grade fetched, or the source gave none)
    premises: int
    buildings: int
    value: ValueSum


class GradeCard(BaseModel):
    """One peril or kind of crime: the highest grade and how the premises spread."""

    kind: GradeKind
    subject: GradeSubject
    highest: Grade | None
    at_highest: int
    spread: dict[Grade, int]
    not_graded: int  # premises with no grade from the latest fetch
    # The premises at the highest grade, by number.
    at_highest_premises: list[int]
    # The insured value at each grade, highest first, then the premises not graded.
    by_grade: list[GradeValue] = []
    # From the public sources: the premises whose very low is the Index saying the hazard
    # does not occur there ("does not apply here", depth contract 16, H8).
    does_not_apply_premises: list[int] = []


class HighPeril(BaseModel):
    """A peril graded high or very high somewhere, for the overview."""

    subject: GradeSubject
    highest: Grade
    premises: int  # premises graded high or very high for it


class HazardFinding(BaseModel):
    """A flood zone, elevation or seismic finding of a premises, worded by code (H10)."""

    id: uuid.UUID
    kind: str  # flood_zone, elevation, seismic_design
    summary: str
    source: str | None
    hidden: bool
    # Hidden by a person, with their reason (the outside findings' hide route).
    hidden_reason: str | None = None
    hidden_by: str | None = None


class FailedTry(BaseModel):
    """The last try at the public sources, when it failed (H11): when, which services,
    and for which premises."""

    at: datetime
    services: list[str]
    premises: list[int]


class PremisesGrades(BaseModel):
    location_id: uuid.UUID
    number: int
    address: str
    grades: dict[GradeSubject, Grade]
    # The address changed after the grades were fetched: refresh to grade it again.
    address_changed: bool
    # Why the source gave no grade for it ("address incomplete"), if it said.
    not_graded_reason: str | None = None
    # From the public sources only (depth contract 16): the address the geocoder matched,
    # the census tract graded, each hazard the Index gave no grade for with its words,
    # the hazards it says do not occur there, the findings, and the findings services
    # that did not answer.
    matched_address: str | None = None
    tract: str | None = None
    # On a tract boundary: every tract at the point (each hazard's higher grade is read).
    tracts_here: list[str] = []
    unknown: dict[GradeSubject, str] = {}
    does_not_apply: list[GradeSubject] = []
    findings: list[HazardFinding] = []
    findings_failed: list[str] = []


class GradedPremises(BaseModel):
    """A premises a rule on a grade fired on, or could not read: its grade of each subject
    the rule tests (None: not graded)."""

    location_id: uuid.UUID
    number: int
    address: str
    grades: dict[str, Grade | None]


class GradeRule(BaseModel):
    """A rule that tests a premises' grade, and what it said on the current run. The
    words are worked out by code from the rule itself."""

    rule_id: uuid.UUID
    rule_set: str  # appetite rules or playbook, as the version says
    version_number: int | None  # the version the result was evaluated under
    name: str
    words: str
    result: str  # fired, did_not_fire, could_not_evaluate, not_applicable
    subjects: list[str]  # the grade subjects it tests
    # Fired: the premises it fired on. Could not be evaluated: the premises with no grade
    # for a subject it tests.
    premises: list[GradedPremises]


class GradesOut(BaseModel):
    has_property: bool
    # Property or general liability: a rule on a premises may be about either.
    gradable: bool = False
    source_name: str
    synthetic: bool
    premises: int
    fetched_at: datetime | None = None
    status: OutsideStatus | None = None
    requested_by: str | None = None
    fetches: int = 0
    # From the public sources (depth contract 16), not the stand-in.
    public: bool = False
    # The stand-in answered because no address was found (H4).
    note: str | None = None
    # A request to the public sources is being answered (H12).
    working: bool = False
    # The last try failed; what is shown is the answer before it (H11).
    last_failed: FailedTry | None = None
    cards: list[GradeCard] = []
    high_perils: list[HighPeril] = []
    by_premises: list[PremisesGrades] = []
    rules: list[GradeRule] = []
