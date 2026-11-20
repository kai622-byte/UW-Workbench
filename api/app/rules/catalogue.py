"""The fields a rule can test (contract section 4.4): declarations only.

The evaluator, the rules-file loader, the drafting prompt and the plain wording of a
rule all read this one list. Each field says what it is, its type, which records it
belongs to, which lines it exists on, and the comparisons it takes. Reading a field's
value is the evaluator's (`m2b-rules`); active added fields join at run time.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from app.enums import TERM_MEASURES, Line, RuleSubject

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
    # For a worked-out field: the function that supplies its value, as "module:function"
    # (depth contract Part 3). The reader (`app.rules.values`) calls it through `supply`.
    supplier: str = ""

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
_GL = (Line.GENERAL_LIABILITY,)
_WC = (Line.WORKERS_COMPENSATION,)
_AUTO = (Line.COMMERCIAL_AUTO,)
_GL_WC = (Line.GENERAL_LIABILITY, Line.WORKERS_COMPENSATION)
_GRADES = ("very_low", "low", "moderate", "high", "very_high")
_LOCATION = (RuleSubject.LOCATION, RuleSubject.BUILDING)
_TOTAL = "app.measures:line_total"
_GRADE_SUBJECTS = (
    "flood", "hail", "lightning", "tornado", "storm_surge", "earthquake", "wildfire",
    "burglary", "theft", "vandalism", "robbery", "assault",
)  # fmt: skip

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
    CatalogueField("employees", "Employees", "number", _ANY,
                   description="The insured's employees; on a workers compensation line, the "
                   "line's total of its employees measure (exposure research 6.5)"),
    CatalogueField("is_renewal", "Renewal", "yes_no", _ANY),
    CatalogueField("broker", "Broker", "text", _ANY),
    CatalogueField("producer", "Producer", "text", _ANY),
    CatalogueField("days_to_effective_date", "Days to the effective date", "number", _ANY,
                   calculated=True,
                   description="Days from the day it was received to its effective date"),
    CatalogueField("total_insured_value", "Total insured value", "money",
                   (RuleSubject.SUBMISSION, RuleSubject.BUILDING), calculated=True,
                   description="Unknown when any building's value is missing (decision P31)"),
    CatalogueField("named_insured_count", "Named insureds", "number", _ANY, calculated=True,
                   supplier="app.measures:named_insured_count",
                   description="Every named insured not removed, the first named insured "
                   "included; unknown when none is held"),
    CatalogueField("office", "Broker's office", "text", _ANY),
    CatalogueField("broker_kind", "Retailer or wholesaler", "choice", _ANY,
                   choices=("retailer", "wholesaler")),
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
    CatalogueField("attachment_point", "Excess attaches at", "money", _LINE,
                   lines=(Line.EXCESS,)),
    # A line's total of one measure (exposure research 6.5): unknown when any of its rows
    # of that measure has no amount, or when it has none. Unlike measures never add.
    CatalogueField("sales", "Sales", "money", _LINE, lines=_GL, calculated=True,
                   supplier=_TOTAL, description="The line's total of its sales"),
    CatalogueField("payroll", "Payroll", "money", _LINE, lines=_GL_WC, calculated=True,
                   supplier=_TOTAL, description="The line's total of its payroll"),
    CatalogueField("area", "Area", "number", _LINE, lines=_GL, calculated=True,
                   supplier=_TOTAL, description="The line's total of its area, in square feet"),
    CatalogueField("drivers", "Drivers", "number", _LINE, lines=_AUTO, calculated=True,
                   supplier=_TOTAL),
    CatalogueField("power_units", "Power units", "number", _LINE, lines=_AUTO,
                   calculated=True, supplier="app.measures:power_units",
                   description="Vehicles that are not trailers, from the groups' counts"),
    CatalogueField("trailers", "Trailers", "number", _LINE, lines=_AUTO, calculated=True,
                   supplier="app.measures:trailers"),
    # -- a vehicle group ---------------------------------------------------------------
    CatalogueField("vehicle_type", "Type of vehicle", "choice", (RuleSubject.VEHICLE_GROUP,),
                   choices=("trucks_tractors_trailers", "private_passenger", "public", "special",
                            "dealers_garages")),
    CatalogueField("truck_size", "Truck size", "choice", (RuleSubject.VEHICLE_GROUP,),
                   choices=("light", "medium", "heavy", "extra_heavy")),
    CatalogueField("radius", "Radius", "choice", (RuleSubject.VEHICLE_GROUP,),
                   choices=("local", "intermediate", "long_distance")),
    CatalogueField("count", "Number of vehicles", "number", (RuleSubject.VEHICLE_GROUP,)),
    CatalogueField("unit", "Truck, tractor or trailer", "choice", (RuleSubject.VEHICLE_GROUP,),
                   choices=("truck", "tractor", "trailer")),
    CatalogueField("business_use", "Business use", "choice", (RuleSubject.VEHICLE_GROUP,),
                   choices=("service", "retail", "commercial")),
    CatalogueField("garaging_state", "Garaging state", "text", (RuleSubject.VEHICLE_GROUP,)),
    CatalogueField("total_value", "Total value", "money", (RuleSubject.VEHICLE_GROUP,)),
    # -- a vehicle on the list ------------------------------------------------------------
    CatalogueField("vin", "Vehicle identification number", "text", (RuleSubject.VEHICLE,)),
    CatalogueField("model_year", "Model year", "number", (RuleSubject.VEHICLE,)),
    CatalogueField("vehicle_age", "Vehicle age", "number", (RuleSubject.VEHICLE,),
                   calculated=True, supplier="app.measures:vehicle_age",
                   description="Whole years from the model year to the effective date"),
    # -- an exposure (was: a liability exposure; exposure research 6.5) ---------------------
    CatalogueField("class_code", "Class code", "text", (RuleSubject.EXPOSURE,)),
    CatalogueField("class_description", "Class description", "text", (RuleSubject.EXPOSURE,)),
    CatalogueField("measure", "Measured by", "choice", (RuleSubject.EXPOSURE,),
                   choices=tuple(m.value for m in TERM_MEASURES)),
    CatalogueField("amount", "Amount", "number", (RuleSubject.EXPOSURE,)),
    CatalogueField("unit_label", "What is counted", "text", (RuleSubject.EXPOSURE,)),
    # -- an underlying policy (it belongs to the excess line) --------------------------------
    CatalogueField("carrier", "Carrier", "text", (RuleSubject.UNDERLYING_POLICY,)),
    CatalogueField("description", "Description", "text", (RuleSubject.UNDERLYING_POLICY,)),
    CatalogueField("period_start", "Policy period from", "date",
                   (RuleSubject.UNDERLYING_POLICY,)),
    CatalogueField("period_end", "Policy period to", "date", (RuleSubject.UNDERLYING_POLICY,)),
    CatalogueField("limit_each", "Each occurrence or accident limit", "money",
                   (RuleSubject.UNDERLYING_POLICY,)),
    CatalogueField("limit_aggregate", "Aggregate limit", "money",
                   (RuleSubject.UNDERLYING_POLICY,)),
    # -- a named insured --------------------------------------------------------------------
    CatalogueField("name", "Name", "text", (RuleSubject.NAMED_INSURED,)),
    CatalogueField("relation", "Relation to the first named insured", "choice",
                   (RuleSubject.NAMED_INSURED,),
                   choices=("first_named", "subsidiary", "affiliate", "parent", "joint_venture",
                            "trading_name", "other")),
    CatalogueField("operations", "Operations", "text", (RuleSubject.NAMED_INSURED,)),
    CatalogueField("tax_id", "Federal tax ID", "text", (RuleSubject.NAMED_INSURED,)),
    # -- a location and a building -------------------------------------------------------
    CatalogueField("state", "State", "text",
                   (RuleSubject.LOCATION, RuleSubject.BUILDING, RuleSubject.EXPOSURE,
                    RuleSubject.NAMED_INSURED)),
    CatalogueField("city", "City", "text", _LOCATION),
    CatalogueField("county", "County", "text", _LOCATION),
    CatalogueField("postal_code", "ZIP code", "text", _LOCATION),
    *(
        CatalogueField(f"grade_{subject}", f"{subject.replace('_', ' ').capitalize()} grade",
                       "choice", _LOCATION, choices=_GRADES, calculated=True,
                       supplier="app.measures:grade",
                       description="The premises' grade in the latest grades fetched; "
                       "unknown when none was")
        for subject in _GRADE_SUBJECTS
    ),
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
    CatalogueField("roof_year", "Roof year", "number", (RuleSubject.BUILDING,)),
    CatalogueField("roof_age", "Roof age", "number", (RuleSubject.BUILDING,), calculated=True,
                   supplier="app.measures:roof_age",
                   description="Whole years from the roof year to the effective date"),
    # -- a claim ------------------------------------------------------------------------
    # A claim's line, or the line of an underlying policy (which may also be employers
    # liability or another kind).
    CatalogueField("line", "Line", "choice", (RuleSubject.CLAIM, RuleSubject.UNDERLYING_POLICY),
                   choices=(*(line.value for line in Line), "employers_liability", "other")),
    CatalogueField("status", "Claim status", "choice", (RuleSubject.CLAIM,),
                   choices=("open", "closed", "reopened")),
    CatalogueField("date_of_loss", "Date of loss", "date", (RuleSubject.CLAIM,)),
    CatalogueField("date_reported", "Date reported", "date", (RuleSubject.CLAIM,)),
    CatalogueField("policy_year", "Policy year", "number", (RuleSubject.CLAIM,)),
    CatalogueField("paid", "Paid", "money", (RuleSubject.CLAIM,)),
    CatalogueField("reserved", "Reserved", "money", (RuleSubject.CLAIM,)),
    CatalogueField("incurred", "Incurred", "money", (RuleSubject.CLAIM,), calculated=True,
                   description="Paid plus reserved; unknown if either is missing"),
)  # fmt: skip

BY_KEY: dict[str, CatalogueField] = {f.key: f for f in FIELDS}

# The line a record belongs to, for a rule on that record that names none (contract 4.4).
SUBJECT_LINE: dict[RuleSubject, Line] = {
    RuleSubject.VEHICLE_GROUP: Line.COMMERCIAL_AUTO,
    RuleSubject.VEHICLE: Line.COMMERCIAL_AUTO,
    RuleSubject.EXPOSURE: Line.GENERAL_LIABILITY,
    RuleSubject.LOCATION: Line.PROPERTY,
    RuleSubject.BUILDING: Line.PROPERTY,
    RuleSubject.UNDERLYING_POLICY: Line.EXCESS,
}
# The lines a rule on a record may name instead (depth contract 4.4): an exposure is of
# the line the rule names; a location may be about general liability (the owner, 19
# November 2026). A rule whose line is not requested is not applicable.
SUBJECT_LINES: dict[RuleSubject, tuple[Line, ...]] = {
    RuleSubject.EXPOSURE: tuple(Line),
    RuleSubject.LOCATION: (Line.PROPERTY, Line.GENERAL_LIABILITY),
}


def lines_for(subject: RuleSubject) -> tuple[Line, ...]:
    """The lines a rule on `subject` may name; empty when it names none."""
    if subject in SUBJECT_LINES:
        return SUBJECT_LINES[subject]
    return (SUBJECT_LINE[subject],) if subject in SUBJECT_LINE else ()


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
