"""How brokers and carriers write the same thing differently."""

from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal

from openpyxl import Workbook

from uw_synth.depth import MONEY_MEASURES

_MODIFIED = re.compile(rb"(<dcterms:(?:modified|created)[^>]*>)[^<]*")


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def money_dollar(value: Decimal) -> str:
    return f"${value:,.0f}"


def money_cents(value: Decimal) -> str:
    return f"{value:,.2f}"


def date_us(value: date) -> str:
    return f"{value:%m/%d/%Y}"


def date_iso(value: date) -> str:
    return value.isoformat()


def date_long(value: date) -> str:
    return f"{value:%B} {value.day}, {value.year}"


CONSTRUCTION_NAMES = {
    "frame": "Frame",
    "joisted_masonry": "Joisted Masonry",
    "non_combustible": "Non-Combustible",
    "masonry_non_combustible": "Masonry Non-Combustible",
    "modified_fire_resistive": "Modified Fire Resistive",
    "fire_resistive": "Fire Resistive",
}
CONSTRUCTION_CODES = {
    "frame": "FR",
    "joisted_masonry": "JM",
    "non_combustible": "NC",
    "masonry_non_combustible": "MNC",
    "modified_fire_resistive": "MFR",
    "fire_resistive": "FRS",
}
LINE_NAMES = {
    "general_liability": "General Liability",
    "commercial_auto": "Commercial Auto",
    "workers_compensation": "Workers Compensation",
    "excess": "Excess Liability",
    "property": "Property",
}
LINE_CODES = {
    "general_liability": "GL",
    "commercial_auto": "AUTO",
    "workers_compensation": "WC",
    "excess": "XS",
    "property": "PROP",
}
STATUS_NAMES = {"open": "Open", "closed": "Closed", "reopened": "Reopened"}
STATUS_CAPS = {"open": "OPEN", "closed": "CLOSED", "reopened": "REOPENED"}
STATUS_LETTERS = {"open": "O", "closed": "C", "reopened": "R"}
# What an exposure is measured by, in our own words (exposure research 6.1).
MEASURE_NAMES = {
    "payroll": "Payroll",
    "sales": "Gross sales",
    "area": "Area (sq ft)",
    "subcontracted_cost": "Subcontracted cost",
    "admissions": "Admissions",
    "units": "Living units",
    "each": "Each",
    "operating_expenditures": "Operating expenditures",
    "employees": "Employees",
    "drivers": "Drivers",
    "cost_of_hire": "Cost of hire",
    "miles": "Miles",
    "power_units": "Power units",
    "insured_value": "Insured value",
}
PERIOD_KIND_NAMES = {"estimated": "Estimated", "audited": "Audited", "not_stated": "Not stated"}
UNDERLYING_NAMES = {
    "general_liability": "General Liability",
    "commercial_auto": "Commercial Auto",
    "employers_liability": "Employers Liability",
    "excess": "Excess Liability",
    "other": "Other",
}
RELATION_NAMES = {
    "first_named": "First named insured",
    "subsidiary": "Subsidiary",
    "affiliate": "Affiliate",
    "parent": "Parent",
    "joint_venture": "Joint venture",
    "trading_name": "Trading name",
    "other": "Other",
}
VEHICLE_TYPE_NAMES = {
    "trucks_tractors_trailers": "Trucks, tractors and trailers",
    "private_passenger": "Private passenger",
    "public": "Public",
    "special": "Special",
    "dealers_garages": "Dealers and garages",
}
TRUCK_SIZE_NAMES = {
    "light": "Light",
    "medium": "Medium",
    "heavy": "Heavy",
    "extra_heavy": "Extra heavy",
}
UNIT_NAMES = {"truck": "Truck", "tractor": "Tractor", "trailer": "Trailer"}


def amount_text(measure: str, value: Decimal, money: Callable[[Decimal], str]) -> str:
    """An exposure amount as printed: money for a money measure, a count otherwise."""
    return money(value) if measure in MONEY_MEASURES else f"{value:,.0f}"


VALUATION_NAMES = {
    "replacement_cost": "Replacement cost",
    "actual_cash_value": "Actual cash value",
}


def workbook_bytes(workbook: Workbook, stamp: date) -> bytes:
    """Save a workbook so that the same content always gives the same bytes."""
    moment = datetime(stamp.year, stamp.month, stamp.day)
    workbook.properties.created = moment
    workbook.properties.modified = moment
    raw = io.BytesIO()
    workbook.save(raw)
    # The archive records the time each part was written; pin those too.
    out = io.BytesIO()
    with zipfile.ZipFile(raw) as source, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target:
        for name in sorted(source.namelist()):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            content = source.read(name)
            if name == "docProps/core.xml":
                # The library stamps the time of saving here, whatever was set above.
                content = _MODIFIED.sub(
                    rb"\g<1>" + f"{moment:%Y-%m-%dT%H:%M:%SZ}".encode(), content
                )
            target.writestr(info, content)
    return out.getvalue()
