"""The fields a rule can test (contract section 4.4): declarations only.

The evaluator, the rules-file loader, the drafting prompt and the plain wording of a
rule all read this one list. Each field says what it is, its type, which records it
belongs to, which lines it exists on, and the comparisons it takes. Reading a field's
value is the evaluator's (`m2b-rules`); active added fields join at run time.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from app.enums import Line, RuleSubject

FieldKind = Literal["text", "choice", "number", "money", "date", "yes_no"]
Comparison = Literal[
    "equals", "is_not", "is_one_of", "is_not_one_of", "greater_than", "less_than", "is_missing"
]

_TEXT_COMPARISONS: tuple[Comparison, ...] = (
    "equals", "is_not", "is_one_of", "is_not_one_of", "is_missing",
)  # fmt: skip
_NUMBER_COMPARISONS: tuple[Comparison, ...] = (
    "equals", "is_not", "greater_than", "less_than", "is_missing",
)  # fmt: skip
_YES_NO_COMPARISONS: tuple[Comparison, ...] = ("equals", "is_not", "is_missing")

COMPARISON_WORDS: dict[Comparison, str] = {
    "equals": "is",
    "is_not": "is not",
    "is_one_of": "is one of",
    "is_not_one_of": "is not one of",
    "greater_than": "is more than",
    "less_than": "is less than",
    "is_missing": "is missing",
}

ALL_LINES: tuple[Line, ...] = tuple(Line)


@dataclass(frozen=True)
class CatalogueField:
    key: str
    label: str
    kind: FieldKind
    # The records a rule can test it on.
    subjects: tuple[RuleSubject, ...]
    # For a field of a requested line: the lines it exists on (contract 4.4).
    lines: tuple[Line, ...] = ALL_LINES
    # Calculated from other values, never stored (contract section 5).
    calculated: bool = False
    choices: tuple[str, ...] = ()
    description: str = ""
    comparisons: tuple[Comparison, ...] = field(default=())

    def takes(self, comparison: str) -> bool:
        allowed = self.comparisons or (
            _NUMBER_COMPARISONS
            if self.kind in ("number", "money", "date")
            else _YES_NO_COMPARISONS
            if self.kind == "yes_no"
            else _TEXT_COMPARISONS
        )
        return comparison in allowed


_S = (RuleSubject.SUBMISSION,)
# A rule on any record can also test the submission's fields (contract 4.4).
_ANY = tuple(RuleSubject)
_LINE = (RuleSubject.LINE,)
_LIMIT_LINES = (
    Line.GENERAL_LIABILITY,
    Line.COMMERCIAL_AUTO,
    Line.WORKERS_COMPENSATION,
    Line.EXCESS,
)

FIELDS: tuple[CatalogueField, ...] = (
    # -- the submission and its insured --------------------------------------------
    CatalogueField("industry_type", "Industry type", "choice", _ANY,
                   description="The sub-industry the SIC code maps to in the appetite version"),
    CatalogueField("industry_segment", "Industry segment", "choice", _ANY),
    CatalogueField("sic_code", "SIC code", "text", _ANY),
    CatalogueField("insured_state", "State of the insured's mailing address", "text", _ANY),
    CatalogueField("year_established", "Year established", "number", _ANY),
    CatalogueField("years_in_business", "Years in business", "number", _ANY, calculated=True,
                   description="Whole years from the year established to the effective date"),
    CatalogueField("annual_revenue", "Annual revenue", "money", _ANY),
    CatalogueField("annual_payroll", "Annual payroll", "money", _ANY),
    CatalogueField("employees", "Employees", "number", _ANY),
    CatalogueField("is_renewal", "Renewal", "yes_no", _ANY),
    CatalogueField("broker", "Broker", "text", _ANY),
    CatalogueField("producer", "Producer", "text", _ANY),
    CatalogueField("days_to_effective_date", "Days to the effective date", "number", _ANY,
                   calculated=True,
                   description="Days from the day it was received to its effective date"),
    CatalogueField("total_insured_value", "Total insured value", "money",
                   (RuleSubject.SUBMISSION, RuleSubject.BUILDING), calculated=True,
                   description="Unknown when any building's value is missing (decision P31)"),
    CatalogueField("claims_5y_count", "Claims in the last five policy years", "number",
                   (RuleSubject.SUBMISSION, RuleSubject.LINE), calculated=True),
    CatalogueField("incurred_5y_total", "Incurred in the last five policy years", "money",
                   (RuleSubject.SUBMISSION, RuleSubject.LINE), calculated=True),
    # -- a requested line --------------------------------------------------------------
    CatalogueField("governing_state", "Governing state", "text", _LINE),
    CatalogueField("limit_requested", "Limit requested", "money", _LINE, lines=_LIMIT_LINES,
                   description="General liability: each occurrence; commercial auto: liability "
                   "limit; workers compensation: employers liability limit; excess: the excess "
                   "limit"),
    CatalogueField("general_aggregate", "General aggregate", "money", _LINE,
                   lines=(Line.GENERAL_LIABILITY,)),
    # -- a vehicle group ---------------------------------------------------------------
    CatalogueField("vehicle_type", "Type of vehicle", "choice", (RuleSubject.VEHICLE_GROUP,),
                   choices=("trucks_tractors_trailers", "private_passenger", "public", "special",
                            "dealers_garages")),
    CatalogueField("truck_size", "Truck size", "choice", (RuleSubject.VEHICLE_GROUP,),
                   choices=("light", "medium", "heavy", "extra_heavy")),
    CatalogueField("radius", "Radius", "choice", (RuleSubject.VEHICLE_GROUP,),
                   choices=("local", "intermediate", "long_distance")),
    CatalogueField("count", "Number of vehicles", "number", (RuleSubject.VEHICLE_GROUP,)),
    # -- a liability exposure ----------------------------------------------------------
    CatalogueField("class_code", "Class code", "text", (RuleSubject.LIABILITY_EXPOSURE,)),
    CatalogueField("exposure_basis", "Exposure basis", "choice",
                   (RuleSubject.LIABILITY_EXPOSURE,), choices=("payroll", "sales", "area")),
    CatalogueField("exposure_amount", "Exposure", "money", (RuleSubject.LIABILITY_EXPOSURE,)),
    # -- a location and a building -------------------------------------------------------
    CatalogueField("state", "State", "text", (RuleSubject.LOCATION, RuleSubject.BUILDING)),
    CatalogueField("city", "City", "text", (RuleSubject.LOCATION, RuleSubject.BUILDING)),
    CatalogueField("county", "County", "text", (RuleSubject.LOCATION, RuleSubject.BUILDING)),
    CatalogueField("construction_type", "Construction", "choice", (RuleSubject.BUILDING,),
                   choices=("frame", "joisted_masonry", "non_combustible",
                            "masonry_non_combustible", "modified_fire_resistive",
                            "fire_resistive")),
    CatalogueField("occupancy", "Occupancy", "text", (RuleSubject.BUILDING,)),
    CatalogueField("year_built", "Year built", "number", (RuleSubject.BUILDING,)),
    CatalogueField("stories", "Stories", "number", (RuleSubject.BUILDING,)),
    CatalogueField("square_feet", "Square feet", "number", (RuleSubject.BUILDING,)),
    CatalogueField("protection_class", "Protection class", "number", (RuleSubject.BUILDING,)),
    CatalogueField("sprinklered", "Sprinklered", "yes_no", (RuleSubject.BUILDING,)),
    CatalogueField("building_value", "Building value", "money", (RuleSubject.BUILDING,)),
    CatalogueField("contents_value", "Contents value", "money", (RuleSubject.BUILDING,)),
    CatalogueField("business_income_value", "Business income value", "money",
                   (RuleSubject.BUILDING,)),
    # -- a claim ------------------------------------------------------------------------
    CatalogueField("line", "Line", "choice", (RuleSubject.CLAIM,),
                   choices=tuple(line.value for line in Line)),
    CatalogueField("status", "Claim status", "choice", (RuleSubject.CLAIM,),
                   choices=("open", "closed", "reopened")),
    CatalogueField("date_of_loss", "Date of loss", "date", (RuleSubject.CLAIM,)),
    CatalogueField("paid", "Paid", "money", (RuleSubject.CLAIM,)),
    CatalogueField("reserved", "Reserved", "money", (RuleSubject.CLAIM,)),
    CatalogueField("incurred", "Incurred", "money", (RuleSubject.CLAIM,), calculated=True,
                   description="Paid plus reserved; unknown if either is missing"),
)  # fmt: skip

BY_KEY: dict[str, CatalogueField] = {f.key: f for f in FIELDS}

# The line a record belongs to, for a rule on that record (contract 4.4).
SUBJECT_LINE: dict[RuleSubject, Line] = {
    RuleSubject.VEHICLE_GROUP: Line.COMMERCIAL_AUTO,
    RuleSubject.LIABILITY_EXPOSURE: Line.GENERAL_LIABILITY,
    RuleSubject.LOCATION: Line.PROPERTY,
    RuleSubject.BUILDING: Line.PROPERTY,
}

# The schema path each line's requested limit is read from.
LIMIT_REQUESTED: dict[Line, str] = {
    Line.GENERAL_LIABILITY: "requested_coverage.general_liability.each_occurrence",
    Line.COMMERCIAL_AUTO: "requested_coverage.commercial_auto.liability_limit",
    Line.WORKERS_COMPENSATION: "requested_coverage.workers_compensation.employers_liability_limit",
    Line.EXCESS: "requested_coverage.excess.limit",
}


def field_for(subject: RuleSubject, key: str, line: Line | None = None) -> CatalogueField | None:
    """The field a rule on `subject` (about `line`, for a rule on a line) may test, or None
    when that combination does not exist (contract 4.4)."""
    found = BY_KEY.get(key)
    if found is None:
        return None
    if subject in found.subjects:
        if subject != RuleSubject.LINE:
            return found
        # A rule on every requested line may test only what every line has.
        if line is None:
            return found if set(found.lines) == set(Line) else None
        return found if line in found.lines else None
    # Any record's rule may also test the submission's fields.
    if RuleSubject.SUBMISSION in found.subjects:
        return found
    return None
