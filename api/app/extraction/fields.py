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
from decimal import Decimal, InvalidOperation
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


def _money(name: str, label: str, **kw: Any) -> FieldSpec:
    return FieldSpec(name, "money", label, **kw)


def _quantity(name: str, label: str, **kw: Any) -> FieldSpec:
    return FieldSpec(name, "number", label, **kw)


def _int(name: str, label: str, **kw: Any) -> FieldSpec:
    return FieldSpec(name, "integer", label, **kw)


def _date(name: str, label: str, **kw: Any) -> FieldSpec:
    return FieldSpec(name, "date", label, **kw)


def _choice(name: str, label: str, enum: type[StrEnum], **kw: Any) -> FieldSpec:
    return FieldSpec(name, "choice", label, choices=tuple(m.value for m in enum), **kw)


_ADDRESS = (
    _text("street", "Street"),
    _text("city", "City"),
    _text("state", "State", hint="two-letter abbreviation"),
    _text("postal_code", "ZIP code"),
)

INSURED = Group(
    "insured",
    "Insured",
    False,
    (
        _text("legal_name", "Legal name", critical=True),
        _text("dba", "Doing business as", hint="omit when the document gives none"),
        _text("tax_id", "Federal tax ID"),
        *_ADDRESS,
        _text("industry_description", "Nature of business"),
        _text("industry_code", "NAICS code"),
        _text("sic_code", "SIC code", hint="four digits"),
        _int("year_established", "Year established"),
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
        _text("prior_carrier", "Current carrier"),
    ),
)
_GOVERNING_STATE = _text(
    "governing_state",
    "Governing state",
    hint="two-letter abbreviation of the state the line is written in",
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
    ),
)
COVERAGE_AUTO = Group(
    "coverage.commercial_auto",
    "Commercial auto coverage requested",
    False,
    (_GOVERNING_STATE, _money("liability_limit", "Liability limit requested")),
)
COVERAGE_WORKERS_COMPENSATION = Group(
    "coverage.workers_compensation",
    "Workers compensation coverage requested",
    False,
    (_GOVERNING_STATE, _money("employers_liability_limit", "Employers liability limit requested")),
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
    ),
)
# The groups of requested coverage, one per line; their values live in
# `submission.requested_coverage`, keyed by line.
COVERAGE_GROUPS: tuple[Group, ...] = ()  # filled below, once every group exists
LOCATIONS = Group(
    "locations",
    "Premises",
    True,
    (_int("number", "Location number"), *_ADDRESS),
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
        _text("class_code", "Class code"),
        _text("class_description", "Description"),
        _text("state", "State", hint="two-letter abbreviation, when the measure is by state"),
        _int("location_number", "Location number", hint="when the measure is for one premises"),
        FieldSpec("measure", "choice", "Measured by", choices=_TERM_MEASURES),
        _text("unit_label", "What is counted", hint="for the measure each only"),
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
        _text("description", "Description", hint="for other, or what a lower layer sits on"),
        _text("carrier", "Carrier"),
        _date("period_start", "Policy period from"),
        _date("period_end", "Policy period to"),
        _money("limit_each", "Each occurrence or accident limit"),
        _money("limit_aggregate", "Aggregate limit"),
        _money("premium", "Premium", hint="as the submission reports it; omit when not given"),
    ),
    key=("line", "description"),
)
NAMED_INSUREDS = Group(
    "named_insureds",
    "Named insured",
    True,
    (
        _text("name", "Name", critical=True),
        _choice("relation", "Relation to the first named insured", NamedInsuredRelation),
        _text("operations", "Operations"),
        _text("state", "State", hint="two-letter abbreviation"),
        _text("tax_id", "Federal tax ID"),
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
        _int("location_number", "Location number"),
        _int("building_number", "Building number"),
        *_ADDRESS,
        _text("occupancy", "Occupancy"),
        _choice("construction_type", "Construction", ConstructionType),
        _int("year_built", "Year built"),
        _int("stories", "Stories"),
        _int("square_feet", "Square feet"),
        _int("protection_class", "Protection class", hint="1 to 10"),
        FieldSpec("sprinklered", "boolean", "Sprinklered"),
        _money("building_value", "Building value", critical=True),
        _money("contents_value", "Contents value", critical=True),
        _money("business_income_value", "Business income value", critical=True),
        _int("roof_year", "Roof year", hint="the year the roof was laid or last replaced"),
    ),
    key=("location_number", "building_number"),
)
LOSS_RUN = Group(
    "loss_run",
    "Loss run",
    False,
    (
        _text("carrier", "Carrier"),
        _text("insured_name", "Named insured", critical=True),
        _date("valuation_date", "Valuation date", critical=True),
        _int("claim_count", "Stated number of claims", critical=True),
        _money("total_paid", "Stated total paid", critical=True),
        _money("total_reserved", "Stated total reserved", critical=True),
        _money("total_incurred", "Stated total incurred", critical=True),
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
        _int("count", "Number of vehicles"),
        _choice("unit", "Truck, tractor or trailer", VehicleUnit),
        _choice("business_use", "Business use", BusinessUse),
        _text("garaging_state", "Garaging state", hint="two-letter abbreviation"),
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
        _int("model_year", "Model year"),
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
        _text("carrier", "Carrier"),
        _date("valuation_date", "Valued as of"),
    ),
    key=("line", "period_start"),
)
CLAIMS = Group(
    "claims",
    "Claim",
    True,
    (
        _text("claim_number", "Claim number"),
        _date("policy_period_start", "Policy period from"),
        _date("policy_period_end", "Policy period to"),
        _date("date_of_loss", "Date of loss"),
        _date("date_reported", "Date reported"),
        _choice("line", "Line", Line),
        _choice("status", "Status", LossStatus),
        _money("paid", "Paid"),
        _money("reserved", "Reserved", hint="outstanding reserve, not total incurred"),
        _text("description", "Description"),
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
_FALSE = {"false", "no", "n", "0", ""}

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
        "commercial_automobile": "commercial_auto",
        "wc": "workers_compensation", "workers_comp": "workers_compensation",
        "workers_compensation_and_employers_liability": "workers_compensation",
        "umbrella": "excess", "umbrella_excess": "excess", "excess_liability": "excess",
        "xs": "excess", "umbrella_liability": "excess",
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
        "remuneration": "payroll", "living_units": "units", "dwelling_units": "units",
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


def _key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.strip().lower()).strip("_")


def _number(value: Any) -> Decimal:
    if isinstance(value, bool):
        raise ValueError("not a number")
    if isinstance(value, int | Decimal):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(str(value))
    text = str(value).strip().replace("$", "").replace(",", "").replace(" ", "")
    if text.startswith("(") and text.endswith(")"):
        text = "-" + text[1:-1]
    try:
        return Decimal(text)
    except InvalidOperation:
        raise ValueError(f"not a number: {value!r}") from None


def coerce(spec: FieldSpec, value: Any) -> Any:
    """`value` as the type `spec` asks for. Raises ValueError if it cannot be read."""
    if value is None or (isinstance(value, str) and not value.strip()):
        raise ValueError("empty")
    if spec.type == "text":
        return str(value).strip()
    if spec.type in ("money", "number"):
        return _number(value).quantize(Decimal("0.01"))
    if spec.type == "integer":
        number = _number(value)
        if number != number.to_integral_value():
            raise ValueError(f"not a whole number: {value!r}")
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
        raise ValueError(f"not a date: {value!r}")
    if spec.type == "boolean":
        if isinstance(value, bool):
            return value
        key = _key(str(value))
        if key in _TRUE:
            return True
        if key in _FALSE:
            return False
        raise ValueError(f"not yes or no: {value!r}")
    if spec.type == "choice":
        key = _key(str(value))
        key = _SYNONYMS.get(spec.name, {}).get(key, key)
        if key not in spec.choices:
            raise ValueError(f"not one of {', '.join(spec.choices)}: {value!r}")
        return key
    if spec.type == "lines":
        items = value if isinstance(value, list) else re.split(r"[,;]| and ", str(value))
        lines = []
        for item in items:
            key = _key(str(item))
            if not key:
                continue
            key = _SYNONYMS["line"].get(key, key)
            if key not in spec.choices:
                raise ValueError(f"not a line of business: {item!r}")
            if key not in lines:
                lines.append(key)
        if not lines:
            raise ValueError("no lines")
        return sorted(lines, key=spec.choices.index)
    raise AssertionError(spec.type)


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
        return _key(str(left)) == _key(str(right))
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
