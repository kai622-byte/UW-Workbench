"""Shapes only this lane's routes return, built from the contract's shapes (contract
section 7)."""

from __future__ import annotations

import uuid
from datetime import datetime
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


class Bucket(BaseModel):
    """Buildings in one group: how many, and their total insured value."""

    key: str  # "unknown" for buildings where the value was not given
    count: int
    value: ValueSum


class Range(BaseModel):
    low: int | None
    high: int | None
    unknown: int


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
    buildings: list[BuildingOut]


class PremisesOut(BaseModel):
    rows: list[PremisesRow]
    total: int  # premises on the submission, before the filters
    matched: int  # premises the filters let through, before paging
    # Premises left out by the value range because their total is unknown.
    unknown_value_left_out: int
    states: list[str]
    cities: list[str]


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


class HighPeril(BaseModel):
    """A peril graded high or very high somewhere, for the overview."""

    subject: GradeSubject
    highest: Grade
    premises: int  # premises graded high or very high for it


class PremisesGrades(BaseModel):
    location_id: uuid.UUID
    number: int
    address: str
    grades: dict[GradeSubject, Grade]
    # The address changed after the grades were fetched: refresh to grade it again.
    address_changed: bool
    # Why the source gave no grade for it ("address incomplete"), if it said.
    not_graded_reason: str | None = None


class GradesOut(BaseModel):
    has_property: bool
    source_name: str
    synthetic: bool
    premises: int
    fetched_at: datetime | None = None
    status: OutsideStatus | None = None
    requested_by: str | None = None
    fetches: int = 0
    cards: list[GradeCard] = []
    high_perils: list[HighPeril] = []
    by_premises: list[PremisesGrades] = []
