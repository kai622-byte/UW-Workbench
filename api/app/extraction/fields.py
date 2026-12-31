"""The workbench schema that extraction fills: every field a provider may return.

A provider names a value by its path, for example ``insured.legal_name`` or
``claims[3].paid``. This module says which paths exist for each kind of
document, what type each value has, and how to turn what a provider sent into
that type. The prompts, the checks, the code that writes facts, the review
screen and the accuracy report all read this one list.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any, Literal

from app.enums import (
    TERM_MEASURES,
    BusinessUse,
    ConstructionType,
    DocumentType,
    ExposureMeasure,
    ExposurePeriodKind,
    Line,
    LossStatus,
    NamedInsuredRelation,
    RadiusBand,
    TruckSize,
    UnderlyingLine,
    VehicleType,
    VehicleUnit,
)

# "number" is a quantity that is not money: an area, a count, a distance.
FieldType = Literal["text", "money", "number", "integer", "date", "boolean", "choice", "lines"]


@dataclass(frozen=True)
class FieldSpec:
    name: str
    type: FieldType
    label: str
    choices: tuple[str, ...] = ()
    # Re-checked by the judging pass: named insured, values, dates, loss totals.
    critical: bool = False
    hint: str = ""
    # The values the workbench can hold (depth contract 13). Text longer than
    # `max_length`, or not one of `codes`, cannot be held: `coerce` refuses it.
    max_length: int | None = None
    codes: tuple[str, ...] = ()
    # A number outside these is readable but out of range: refused from a person,
    # kept and flagged from a reader or a delivery.
    minimum: int | None = None
    maximum: int | None = None
    # Below zero is allowed (recoveries net into paid) but flagged for data quality.
    flag_negative: bool = False
    # A person may give it as their own estimate, ticking "estimated" (depth contract T8).
    # Only a person sets the mark; a reader or a delivery never does.
    may_be_estimated: bool = False


@dataclass(frozen=True)
class Group:
    """A record in the schema: one of a kind ("insured") or a list ("claims[i]")."""

    prefix: str
    label: str
    repeated: bool
    fields: tuple[FieldSpec, ...]
    # For a list: the field that tells two entries apart across documents.
    key: tuple[str, ...] = ()
    # False for values that are only used by the checks and never stored as facts.
    stored: bool = True

    def field(self, name: str) -> FieldSpec | None:
        return next((f for f in self.fields if f.name == name), None)


def _text(name: str, label: str, **kw: Any) -> FieldSpec:
    return FieldSpec(name, "text", label, **kw)


# Amounts, quantities and counts are not negative unless a field says otherwise.
def _money(name: str, label: str, **kw: Any) -> FieldSpec:
    return FieldSpec(name, "money", label, **{"minimum": 0, **kw})


def _quantity(name: str, label: str, **kw: Any) -> FieldSpec:
    return FieldSpec(name, "number", label, **{"minimum": 0, **kw})


def _int(name: str, label: str, **kw: Any) -> FieldSpec:
    return FieldSpec(name, "integer", label, **{"minimum": 0, **kw})


def _year(name: str, label: str, **kw: Any) -> FieldSpec:
    return _int(name, label, **{"minimum": 1000, "maximum": 9999, **kw})


def _number_of(name: str, label: str, **kw: Any) -> FieldSpec:
    """A number that names a premises or a building: 1 or more."""
    return _int(name, label, **{"minimum": 1, **kw})


# The fifty states and the District of Columbia.
STATES: tuple[str, ...] = (
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL", "GA", "HI", "ID",
    "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD", "MA", "MI", "MN", "MS", "MO",
    "MT", "NE", "NV", "NH", "NJ", "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA",
    "RI", "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY",
)  # fmt: skip


def _state(name: str, label: str, **kw: Any) -> FieldSpec:
    """A state as its two-letter code. Still text, so prompts read it as before."""
    return _text(name, label, **{"hint": "two-letter abbreviation", **kw}, codes=STATES)


def _date(name: str, label: str, **kw: Any) -> FieldSpec:
    return FieldSpec(name, "date", label, **kw)


def _choice(name: str, label: str, enum: type[StrEnum], **kw: Any) -> FieldSpec:
    return FieldSpec(name, "choice", label, choices=tuple(m.value for m in enum), **kw)


_ADDRESS = (
    _text("street", "Street", max_length=200),
    _text("city", "City", max_length=100),
    _state("state", "State"),
    _text("postal_code", "ZIP code", max_length=10),
)

INSURED = Group(
    "insured",
    "Insured",
    False,
    (
        _text("legal_name", "Legal name", critical=True, max_length=300),
        _text("dba", "Doing business as", hint="omit when the document gives none", max_length=300),
        _text("tax_id", "Federal tax ID", max_length=20),
        *_ADDRESS,
        _text("industry_description", "Nature of business", max_length=300),
        _text("industry_code", "NAICS code", max_length=10),
        _text("sic_code", "SIC code", hint="four digits", max_length=4),
        _year("year_established", "Year established"),
        _money("annual_revenue", "Annual revenue"),
        _money("annual_payroll", "Annual payroll"),
        _int("employees", "Employees"),
    ),
)
SUBMISSION = Group(
    "submission",
    "Submission",
    False,
    (
        FieldSpec(
            "lines",
            "lines",
            "Lines requested",
            choices=tuple(m.value for m in Line),
            hint="comma-separated",
        ),
        _date("effective_date", "Effective date", critical=True),
        _date("expiration_date", "Expiration date", critical=True),
        _text("prior_carrier", "Current carrier", max_length=200),
    ),
)
_GOVERNING_STATE = _state(
    "governing_state",
    "Governing state",
    hint="two-letter abbreviation of the state the line is written in",
)
# Held exactly as the submission reports it or a person gives it, and never checked
# against anything (depth contract T7): only a weight for the line's tier (T6).
_EXPIRING_PREMIUM = _money(
    "expiring_premium",
    "Expiring premium",
    hint="the line's premium on the expiring policy, as the broker reports it; omit when not given",
    minimum=None,
    may_be_estimated=True,
)

COVERAGE_PROPERTY = Group(
    "coverage.property",
    "Property coverage requested",
    False,
    (
        _GOVERNING_STATE,
        _money("deductible", "Deductible"),
        FieldSpec(
            "valuation",
            "choice",
            "Valuation",
            choices=("replacement_cost", "actual_cash_value"),
        ),
        _EXPIRING_PREMIUM,
    ),
)
COVERAGE_LIABILITY = Group(
    "coverage.general_liability",
    "Liability coverage requested",
    False,
    (
        _money("each_occurrence", "Each occurrence limit"),
        _money("general_aggregate", "General aggregate"),
        _money("products_aggregate", "Products and completed operations aggregate"),
        _money("deductible", "Deductible"),
        _GOVERNING_STATE,
        _EXPIRING_PREMIUM,
    ),
)
COVERAGE_AUTO = Group(
    "coverage.commercial_auto",
    "Commercial auto coverage requested",
    False,
    (_GOVERNING_STATE, _money("liability_limit", "Liability limit requested"), _EXPIRING_PREMIUM),
)
COVERAGE_WORKERS_COMPENSATION = Group(
    "coverage.workers_compensation",
    "Workers compensation coverage requested",
    False,
    (
        _GOVERNING_STATE,
        _money("employers_liability_limit", "Employers liability limit requested"),
        _EXPIRING_PREMIUM,
    ),
)
COVERAGE_EXCESS = Group(
    "coverage.excess",
    "Excess coverage requested",
    False,
    (
        _GOVERNING_STATE,
        _money("limit", "Excess limit requested"),
        _money(
            "attachment_point",
            "Excess attaches at",
            hint="the amount of underlying insurance the excess sits above",
        ),
        _EXPIRING_PREMIUM,
    ),
)
# The groups of requested coverage, one per line; their values live in
# `submission.requested_coverage`, keyed by line.
COVERAGE_GROUPS: tuple[Group, ...] = ()  # filled below, once every group exists
LOCATIONS = Group(
    "locations",
    "Premises",
    True,
    (_number_of("number", "Location number"), *_ADDRESS),
    key=("number",),
)
# The measures of a term's exposure (exposure research 6.1); an earlier year also takes
# power units and insured value.
_TERM_MEASURES = tuple(m.value for m in TERM_MEASURES)

EXPOSURES = Group(
    "exposures",
    "Exposure",
    True,
    (
        _choice(
            "line",
            "Line",
            Line,
            hint="the line the measure describes; general liability when the application "
            "gives none",
        ),
        _text("class_code", "Class code", max_length=20),
        _text("class_description", "Description", max_length=300),
        _state("state", "State", hint="two-letter abbreviation, when the measure is by state"),
        _number_of(
            "location_number", "Location number", hint="when the measure is for one premises"
        ),
        FieldSpec("measure", "choice", "Measured by", choices=_TERM_MEASURES),
        _text("unit_label", "What is counted", hint="for the measure each only", max_length=100),
        _quantity(
            "amount",
            "Amount",
            hint="dollars for money measures, square feet for area, a count otherwise; omit "
            "when not given",
        ),
    ),
    key=("line", "class_code", "state", "location_number", "measure"),
)
EXPOSURE_PERIODS = Group(
    "exposure_periods",
    "Exposure in an earlier year",
    True,
    (
        _choice("line", "Line", Line),
        _choice("measure", "Measured by", ExposureMeasure),
        _date("period_start", "Policy period from"),
        _date("period_end", "Policy period to"),
        _quantity("amount", "Amount"),
        _choice("kind", "Estimated or audited", ExposurePeriodKind),
    ),
    key=("line", "measure", "period_start"),
)
UNDERLYING = Group(
    "underlying",
    "Underlying policy",
    True,
    (
        _choice("line", "Line", UnderlyingLine),
        _text(
            "description",
            "Description",
            hint="for other, or what a lower layer sits on",
            max_length=300,
        ),
        _text("carrier", "Carrier", max_length=200),
        _date("period_start", "Policy period from"),
        _date("period_end", "Policy period to"),
        _money("limit_each", "Each occurrence or accident limit"),
        _money("limit_aggregate", "Aggregate limit"),
        # Held exactly as the submission reports it: never checked (AGENTS.md).
        _money(
            "premium",
            "Premium",
            hint="as the submission reports it; omit when not given",
            minimum=None,
        ),
    ),
    key=("line", "description"),
)
NAMED_INSUREDS = Group(
    "named_insureds",
    "Named insured",
    True,
    (
        _text("name", "Name", critical=True, max_length=300),
        _choice("relation", "Relation to the first named insured", NamedInsuredRelation),
        _text("operations", "Operations"),
        _state("state", "State"),
        _text("tax_id", "Federal tax ID", max_length=20),
    ),
    key=("name",),
)
BROKER = Group(
    "broker",
    "Broker",
    False,
    (
        _text("office", "Broker's office", hint="the office's city or name"),
        _text("retailer", "Retail broker", hint="on a wholesaler's submission only"),
    ),
)
SOV = Group(
    "sov",
    "Statement of values",
    False,
    (
        _text("insured_name", "Named insured", critical=True),
        _money("total_insured_value", "Stated total insured value", critical=True),
    ),
    stored=False,
)
BUILDINGS = Group(
    "buildings",
    "Building",
    True,
    (
        _number_of("location_number", "Location number"),
        _number_of("building_number", "Building number"),
        *_ADDRESS,
        _text("occupancy", "Occupancy", max_length=200),
        _choice("construction_type", "Construction", ConstructionType),
        _year("year_built", "Year built"),
        _int("stories", "Stories"),
        _int("square_feet", "Square feet"),
        _int("protection_class", "Protection class", hint="1 to 10", minimum=1, maximum=10),
        FieldSpec("sprinklered", "boolean", "Sprinklered"),
        _money("building_value", "Building value", critical=True),
        _money("contents_value", "Contents value", critical=True),
        _money("business_income_value", "Business income value", critical=True),
        _year("roof_year", "Roof year", hint="the year the roof was laid or last replaced"),
    ),
    key=("location_number", "building_number"),
)
# Loss amounts may be negative where a recovery nets into paid; a negative is flagged
# for data quality, never refused.
_NETTED: dict[str, Any] = {"minimum": None, "flag_negative": True}

LOSS_RUN = Group(
    "loss_run",
    "Loss run",
    False,
    (
        _text("carrier", "Carrier", max_length=200),
        _text("insured_name", "Named insured", critical=True),
        _date("valuation_date", "Valuation date", critical=True),
        _int("claim_count", "Stated number of claims", critical=True),
        _money("total_paid", "Stated total paid", critical=True, **_NETTED),
        _money("total_reserved", "Stated total reserved", critical=True, **_NETTED),
        _money("total_incurred", "Stated total incurred", critical=True, **_NETTED),
    ),
    stored=False,
)
VEHICLES = Group(
    "vehicles",
    "Vehicles",
    True,
    (
        _choice("vehicle_type", "Type of vehicle", VehicleType),
        _choice("truck_size", "Truck size", TruckSize, hint="trucks, tractors and trailers only"),
        _choice("radius", "Radius", RadiusBand),
        _int("count", "Number of vehicles", minimum=1),
        _choice("unit", "Truck, tractor or trailer", VehicleUnit),
        _choice("business_use", "Business use", BusinessUse),
        _state("garaging_state", "Garaging state"),
        _money("total_value", "Total value", hint="cost new or stated amount, as given"),
    ),
    # Two groups that differ by unit, use or garaging state are two groups.
    key=("vehicle_type", "truck_size", "radius", "unit", "business_use", "garaging_state"),
)
VEHICLE_LIST = Group(
    "vehicle_list",
    "Vehicle",
    True,
    (
        _text("vin", "Vehicle identification number", critical=True, hint="17 characters"),
        _year("model_year", "Model year"),
        # As the schedule prints them (depth contract 14): shown, never read by a rule.
        _text("make", "Make", hint="as the schedule prints it", max_length=100),
        _text("model", "Model", hint="as the schedule prints it", max_length=100),
        # These three place the vehicle in its group; they are not stored on it.
        _choice("vehicle_type", "Type of vehicle", VehicleType),
        _choice("truck_size", "Truck size", TruckSize),
        _choice("unit", "Truck, tractor or trailer", VehicleUnit),
    ),
    key=("vin",),
)
LOSS_PERIODS = Group(
    "loss_periods",
    "Policy period covered",
    True,
    (
        _choice("line", "Line", Line),
        _date("period_start", "Policy period from"),
        _date("period_end", "Policy period to"),
        _text("carrier", "Carrier", max_length=200),
        _date("valuation_date", "Valued as of"),
    ),
    key=("line", "period_start"),
)
CLAIMS = Group(
    "claims",
    "Claim",
    True,
    (
        _text("claim_number", "Claim number", max_length=60),
        _date("policy_period_start", "Policy period from"),
        _date("policy_period_end", "Policy period to"),
        _date("date_of_loss", "Date of loss"),
        _date("date_reported", "Date reported"),
        _choice("line", "Line", Line),
        _choice("status", "Status", LossStatus),
        _money("paid", "Paid", **_NETTED),
        _money("reserved", "Reserved", hint="outstanding reserve, not total incurred", **_NETTED),
        _text("description", "Description", max_length=500),
    ),
    key=("claim_number",),
)

GROUPS: dict[str, Group] = {
    g.prefix: g
    for g in (
        INSURED,
        SUBMISSION,
        COVERAGE_PROPERTY,
        COVERAGE_LIABILITY,
        COVERAGE_AUTO,
        COVERAGE_WORKERS_COMPENSATION,
        COVERAGE_EXCESS,
        LOCATIONS,
        EXPOSURES,
        EXPOSURE_PERIODS,
        UNDERLYING,
        NAMED_INSUREDS,
        BROKER,
        SOV,
        BUILDINGS,
        VEHICLES,
        VEHICLE_LIST,
        LOSS_RUN,
        LOSS_PERIODS,
        CLAIMS,
    )
}
COVERAGE_GROUPS = (
    COVERAGE_LIABILITY,
    COVERAGE_AUTO,
    COVERAGE_WORKERS_COMPENSATION,
    COVERAGE_EXCESS,
    COVERAGE_PROPERTY,
)

# Which records each kind of document can fill.
DOCUMENT_GROUPS: dict[DocumentType, tuple[Group, ...]] = {
    DocumentType.APPLICATION: (
        INSURED,
        SUBMISSION,
        COVERAGE_PROPERTY,
        COVERAGE_LIABILITY,
        COVERAGE_EXCESS,
        LOCATIONS,
        EXPOSURES,
        EXPOSURE_PERIODS,
        UNDERLYING,
        NAMED_INSUREDS,
        BROKER,
    ),
    DocumentType.STATEMENT_OF_VALUES: (SOV, BUILDINGS),
    # Claims last: a workbook's main table is the document's last repeated group.
    DocumentType.LOSS_RUN: (LOSS_RUN, LOSS_PERIODS, EXPOSURE_PERIODS, CLAIMS),
    DocumentType.NAMED_INSURED_SCHEDULE: (NAMED_INSUREDS,),
    DocumentType.VEHICLE_SCHEDULE: (VEHICLE_LIST,),
}

_PATH = re.compile(r"^([a-z_.]+?)(?:\[(\d+)\])?\.([a-z_]+)$")


@dataclass(frozen=True)
class Path:
    group: Group
    index: int | None
    spec: FieldSpec

    @property
    def text(self) -> str:
        position = f"[{self.index}]" if self.index is not None else ""
        return f"{self.group.prefix}{position}.{self.spec.name}"

    @property
    def generic(self) -> str:
        """The path without its position, for reporting: ``claims[].paid``."""
        return f"{self.group.prefix}{'[]' if self.group.repeated else ''}.{self.spec.name}"


def parse_path(path: str, kind: DocumentType | None = None) -> Path | None:
    """The record and field a path names, or None if the schema has no such path."""
    match = _PATH.match(path.strip())
    if not match:
        return None
    prefix, index, name = match.groups()
    group = GROUPS.get(prefix)
    if group is None or (kind is not None and group not in DOCUMENT_GROUPS.get(kind, ())):
        return None
    if group.repeated != (index is not None):
        return None
    spec = group.field(name)
    if spec is None:
        return None
    return Path(group, int(index) if index is not None else None, spec)


# -- turning what a provider sent into a typed value ------------------------------

_DATE_FORMATS = ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%B %d, %Y", "%b %d, %Y", "%d-%b-%Y")
_TRUE = {"true", "yes", "y", "1", "x"}
_FALSE = {"false", "no", "n", "0"}
_TICKS = {"✓", "✔", "☑", "☒"}


def says_something(text: str) -> bool:
    return any(c.isalnum() or c in _TICKS for c in text)


_SYNONYMS: dict[str, dict[str, str]] = {
    "status": {
        "o": "open", "opn": "open", "c": "closed", "cl": "closed", "clsd": "closed",
        "close": "closed", "r": "reopened", "reopen": "reopened", "re_opened": "reopened",
        "reop": "reopened",
    },
    "line": {
        "prop": "property", "commercial_property": "property", "cp": "property",
        "gl": "general_liability", "cgl": "general_liability", "liability": "general_liability",
        "commercial_general_liability": "general_liability",
        "auto": "commercial_auto", "ca": "commercial_auto", "business_auto": "commercial_auto",
        "commercial_automobile": "commercial_auto", "auto_liability": "commercial_auto",
        "wc": "workers_compensation", "workers_comp": "workers_compensation",
        "work_comp": "workers_compensation",
        "workers_compensation_and_employers_liability": "workers_compensation",
        "workers_compensation_payroll": "workers_compensation",
        "workers_compensation_supplemental": "workers_compensation",
        "umbrella": "excess", "umbrella_excess": "excess", "excess_liability": "excess",
        "xs": "excess", "umbrella_liability": "excess", "commercial_umbrella": "excess",
    },
    "vehicle_type": {
        "truck": "trucks_tractors_trailers", "trucks": "trucks_tractors_trailers",
        "tractor": "trucks_tractors_trailers", "trailer": "trucks_tractors_trailers",
        "trucks_tractors_and_trailers": "trucks_tractors_trailers",
        "private_passenger": "private_passenger", "ppt": "private_passenger",
        "private_passenger_types": "private_passenger",
        "public_autos": "public", "public_auto": "public",
        "special_types": "special", "auto_dealers_and_garages": "dealers_garages",
        "dealers_and_garages": "dealers_garages", "garage": "dealers_garages",
    },
    "radius": {
        "intermediate_radius": "intermediate", "long_haul": "long_distance",
        "long": "long_distance", "local_radius": "local",
    },
    "truck_size": {"extra-heavy": "extra_heavy", "xheavy": "extra_heavy"},
    "construction_type": {
        "fr": "frame", "wood_frame": "frame", "jm": "joisted_masonry",
        "nc": "non_combustible", "mnc": "masonry_non_combustible",
        "mfr": "modified_fire_resistive", "frs": "fire_resistive",
    },
    "measure": {
        "gross_sales": "sales", "receipts": "sales", "revenue": "sales",
        "area_sq_ft": "area", "square_feet": "area", "sq_ft": "area",
        "remuneration": "payroll", "annual_remuneration": "payroll",
        "employee_payroll": "payroll", "historical_payrolls": "payroll",
        "living_units": "units", "dwelling_units": "units",
        "subcontract_cost": "subcontracted_cost", "subcontractors": "subcontracted_cost",
        "number_of_employees": "employees", "headcount": "employees",
        "number_of_drivers": "drivers", "hired_auto_cost": "cost_of_hire",
        "mileage": "miles", "tiv": "insured_value", "total_insured_value": "insured_value",
        "vehicles": "power_units",
    },
    "kind": {"estimate": "estimated", "audit": "audited", "actual": "audited"},
    "relation": {
        "first_named_insured": "first_named", "named_insured": "first_named",
        "subsidiary_of": "subsidiary", "sub": "subsidiary", "jv": "joint_venture",
        "dba": "trading_name", "d_b_a": "trading_name", "doing_business_as": "trading_name",
    },
    "unit": {"trucks": "truck", "tractors": "tractor", "trailers": "trailer"},
    "valuation": {"rc": "replacement_cost", "acv": "actual_cash_value"},
}  # fmt: skip


def shown(value: Any) -> str:
    """A value as a refusal quotes it: never more than 60 characters of it."""
    text = repr(value)
    return text if len(text) <= 60 else f"{text[:57]}..."


def words(spec: FieldSpec, value: Any) -> str:
    """A value as a sentence names it."""
    if value in (None, "", []):
        return "unknown"
    if spec.type == "money":
        return f"${Decimal(str(value)):,.2f}".removesuffix(".00")
    if spec.type == "date":
        return f"{date.fromisoformat(str(value)):%b %-d, %Y}"
    if spec.type == "boolean":
        return "yes" if value else "no"
    if spec.type in ("choice", "lines"):
        value = ", ".join(value) if isinstance(value, list) else value
        return str(value).replace("_", " ")
    return str(value)


def match_key(text: str) -> str:
    """A name as two names are compared: case, spacing and punctuation set aside."""
    return re.sub(r"[^a-z0-9]+", "_", text.strip().lower()).strip("_")


# Plain digits, a point and a short exponent: no underscores, no other scripts' digits.
# Each digit can be matched one way only, so a long string fails at once.
_NUMERAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,4})?")
# No number the workbench holds is written in more characters than this.
_NUMERAL_LENGTH = 64
# Money and quantities are held as Numeric(16, 2): fourteen digits before the point.
_NUMERIC_DIGITS = 14
# Whole numbers are held as 32-bit integers.
_INTEGER_LIMIT = 2**31


def _number(value: Any) -> Decimal:
    """A finite number. Raises ValueError, never an ArithmeticError."""
    if isinstance(value, bool):
        raise ValueError("not a number")
    if isinstance(value, int | Decimal):
        number = Decimal(value)
    elif isinstance(value, float):
        number = Decimal(str(value))
    else:
        text = str(value).strip().replace("$", "").replace(",", "").replace(" ", "")
        if text.startswith("(") and text.endswith(")"):
            text = "-" + text[1:-1]
        if len(text) > _NUMERAL_LENGTH or not _NUMERAL.fullmatch(text):
            raise ValueError(f"not a number: {shown(value)}")
        try:
            number = Decimal(text)
        except ArithmeticError:
            raise ValueError(f"not a number: {shown(value)}") from None
    if not number.is_finite():
        raise ValueError(f"not a number: {shown(value)}")
    return number


def _held(number: Decimal, value: Any) -> Decimal:
    """`number` to the cent, if Numeric(16, 2) can hold it once rounded."""
    too_large = ValueError(f"too large to hold: {shown(value)}")
    # adjusted() is the power of ten of the leading digit; it needs no arithmetic.
    if number and number.adjusted() >= _NUMERIC_DIGITS:
        raise too_large
    cents = number.quantize(Decimal("0.01"))
    if cents and cents.adjusted() >= _NUMERIC_DIGITS:  # 99999999999999.995 rounds up
        raise too_large
    return cents if cents else abs(cents)  # "(0)" is 0, not -0


def _line_text(text: str) -> str:
    """The slash in W/C and G/L belongs to the name, even in a list separated by slashes."""
    return re.sub(r"(?i)\b(?:w/c|g/l)\b", lambda m: m[0].replace("/", ""), text)


def _line_key(text: str) -> str:
    key = match_key(text.replace("\u2019", "").replace("'", ""))
    if re.fullmatch(
        r"(wc|work_comp|workers_comp(?:ensation)?)_(?:and_)?(?:employers_liability|e_?l)", key
    ):
        return "workers_compensation"
    return _SYNONYMS["line"].get(key, key)


def read(spec: FieldSpec, value: Any) -> tuple[Any, list[str]]:
    """Only a reader may give a partial list. Return every omitted line for the finding."""
    if spec.type != "lines" or value is None:
        return coerce(spec, value), []
    lines: set[str] = set()
    unknown: list[str] = []
    previous = ""
    for item in value if isinstance(value, list) else [value]:
        text = _line_text(str(item))
        if (whole := _line_key(text)) in spec.choices:
            lines.add(whole)
            previous = whole
            continue
        for part in re.split(r"[,;&/+\n\r()\[\]]|\band\b", text, flags=re.IGNORECASE):
            key = _line_key(part)
            if not key:
                continue
            if key in spec.choices:
                lines.add(key)
            elif not (
                previous == "workers_compensation" and key in ("el", "e_l", "employers_liability")
            ):
                unknown.append(part.strip())
            previous = key
    if not lines:
        raise ValueError(f"not a line of business: {shown(unknown[0])}" if unknown else "no lines")
    return sorted(lines, key=spec.choices.index), unknown


def coerce(spec: FieldSpec, value: Any) -> Any:
    """`value` as the type `spec` asks for. Raises ValueError if it cannot be read."""
    if value is None or (isinstance(value, str) and not value.strip()):
        raise ValueError("empty")
    if spec.type == "text":
        text = str(value).strip()
        if "\x00" in text:
            raise ValueError("contains a NUL character")  # PostgreSQL holds no NUL in text
        if not text.isascii():
            try:
                text.encode("utf-8")
            except UnicodeEncodeError:
                raise ValueError("contains a character that is not text") from None
        if spec.codes:
            # ASCII only: the long s (U+017F) upper-cases to S.
            text = text.upper() if text.isascii() else text
            if text not in spec.codes:
                what = "a state's two-letter code" if spec.codes == STATES else "an allowed code"
                raise ValueError(f"not {what}: {shown(value)}")
        if spec.max_length is not None and len(text) > spec.max_length:
            raise ValueError(f"longer than {spec.max_length} characters")
        return text
    if spec.type in ("money", "number"):
        return _held(_number(value), value)
    if spec.type == "integer":
        number = _number(value)
        if (number and number.adjusted() >= 10) or not -_INTEGER_LIMIT <= number < _INTEGER_LIMIT:
            raise ValueError(f"too large to hold: {shown(value)}")
        if number != number.to_integral_value():
            raise ValueError(f"not a whole number: {shown(value)}")
        return int(number)
    if spec.type == "date":
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        text = str(value).strip()
        for pattern in _DATE_FORMATS:
            try:
                return datetime.strptime(text, pattern).date()
            except ValueError:
                continue
        raise ValueError(f"not a date: {shown(value)}")
    if spec.type == "boolean":
        if isinstance(value, bool):
            return value
        key = match_key(str(value))
        if key in _TRUE or str(value).strip().removesuffix("\ufe0f") in _TICKS:
            return True
        if key in _FALSE:
            return False
        raise ValueError(f"not yes or no: {shown(value)}")
    if spec.type == "choice":
        key = match_key(str(value))
        key = (
            _line_key(_line_text(str(value)))
            if spec.name == "line"
            else _SYNONYMS.get(spec.name, {}).get(key, key)
        )
        if key not in spec.choices:
            raise ValueError(f"not one of {', '.join(spec.choices)}: {shown(value)}")
        return key
    if spec.type == "lines":
        lines, unknown = read(spec, value)
        if unknown:
            raise ValueError(f"not a line of business: {shown(unknown[0])}")
        return lines
    raise AssertionError(spec.type)


def out_of_range(spec: FieldSpec, value: Any) -> str | None:
    """Why a typed value is readable but outside its field's range, or None. A person's
    value out of range is refused; a reader's is kept and flagged (depth contract 13)."""
    if not isinstance(value, int | Decimal) or isinstance(value, bool):
        return None
    if spec.minimum is not None and value < spec.minimum:
        if spec.maximum is not None:
            return f"{spec.label} is {spec.minimum} to {spec.maximum}"
        return f"{spec.label} cannot be less than {spec.minimum}"
    if spec.maximum is not None and value > spec.maximum:
        if spec.minimum is not None:
            return f"{spec.label} is {spec.minimum} to {spec.maximum}"
        return f"{spec.label} cannot be more than {spec.maximum}"
    return None


def out_of_range_flag(path: str, value: Any, reason: str) -> str:
    """The words of a reader's out-of-range flag; a correction in range drops it."""
    return f"{path}: {to_json(value)} is out of range ({reason})"


_RANGE_FLAG = re.compile(r"[a-z_.]+(?:\[\d+\])?\.[a-z_]+: \S+ is out of range \(")


def is_out_of_range_flag(flag: str) -> bool:
    return _RANGE_FLAG.match(flag) is not None


def doubts(spec: FieldSpec, value: Any) -> list[str]:
    """Flags for a value that is allowed but worth a look: a negative loss amount."""
    if spec.flag_negative and isinstance(value, Decimal) and value < 0:
        return [negative_flag(spec)]
    return []


def negative_flag(spec: FieldSpec) -> str:
    return f"{spec.label} is negative: check it against the source"


def entered(spec: FieldSpec, value: Any) -> Any:
    """A value a person gave, typed: `coerce`, and refused if out of range. Raises
    ValueError with the reason."""
    typed = coerce(spec, value)
    reason = out_of_range(spec, typed)
    if reason is not None:
        raise ValueError(reason)
    return typed


UNHOLDABLE = re.compile("[\x00\ud800-\udfff]")


def json_safe(value: Any) -> Any:
    """`value` with every character PostgreSQL cannot hold in text or JSONB (NUL, a lone
    surrogate) replaced by U+FFFD, so a model's raw reply is kept, not a failed run."""
    if isinstance(value, str):
        return UNHOLDABLE.sub("\ufffd", value)
    if isinstance(value, dict):
        return {json_safe(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [json_safe(v) for v in value]
    return value


def to_json(value: Any) -> Any:
    """A typed value as it is stored in a fact: money and dates as strings."""
    if isinstance(value, Decimal):
        # Whole amounts without the trailing ".00", as the seed writes them.
        return str(value.quantize(Decimal(1))) if value == value.to_integral_value() else str(value)
    if isinstance(value, date):
        return value.isoformat()
    return value


def same(spec: FieldSpec, left: Any, right: Any) -> bool:
    """Whether two typed values say the same thing. Text ignores case and spacing."""
    if spec.type == "text":
        return match_key(str(left)) == match_key(str(right))
    return bool(left == right)


# -- facts back to the schema ----------------------------------------------------

_SUBJECT_GROUPS: dict[str, tuple[Group, ...]] = {
    "insured": (INSURED,),
    "submission": (SUBMISSION,),
    "location": (LOCATIONS,),
    "building": (BUILDINGS,),
    "exposure": (EXPOSURES,),
    "exposure_period": (EXPOSURE_PERIODS,),
    "underlying_policy": (UNDERLYING,),
    "named_insured": (NAMED_INSUREDS,),
    "vehicle": (VEHICLE_LIST,),
    "loss": (CLAIMS, LOSS_RUN),
    "vehicle_group": (VEHICLES,),
    "loss_period": (LOSS_PERIODS,),
}


# -- fields the configuration owner added ------------------------------------------

_CUSTOM = re.compile(r"^custom\.(?:([a-z_]+)\.)?([a-z0-9_]+)$")


def custom_path(line: Line | None, spec: FieldSpec) -> Path:
    """The schema path of an added field, built from its definition (`custom_field`):
    ``custom.<key>`` on the submission, ``custom.<line>.<key>`` on a line."""
    prefix = f"custom.{line.value}" if line else "custom"
    return Path(Group(prefix, "Added field", False, (spec,)), None, spec)


def parse_custom(path: str) -> tuple[Line | None, str] | None:
    """The line (or None for the submission) and key of an added field's path:
    ``custom.<key>`` or ``custom.<line>.<key>``. Whether the field exists is the
    caller's to check, against `custom_field`."""
    match = _CUSTOM.match(path.strip())
    if not match:
        return None
    line, key = match.groups()
    if line is None:
        return None, key
    try:
        return Line(line), key
    except ValueError:
        return None


def spec_for_fact(subject_type: str, field: str) -> tuple[Group, FieldSpec] | None:
    """The schema entry behind a stored fact, by the record it is about and its field."""
    if subject_type == "submission" and field.startswith("broker."):
        spec = BROKER.field(field.removeprefix("broker."))
        return (BROKER, spec) if spec else None
    if subject_type == "submission" and field.startswith("requested_coverage."):
        prefix, _, name = field.removeprefix("requested_").rpartition(".")
        group = GROUPS.get(prefix)
        spec = group.field(name) if group else None
        return (group, spec) if group and spec else None
    for group in _SUBJECT_GROUPS.get(subject_type, ()):
        spec = group.field(field)
        if spec is not None:
            return group, spec
    return None
