"""How brokers and carriers write the same thing differently."""

from __future__ import annotations

import io
import re
import zipfile
from datetime import date, datetime
from decimal import Decimal

from openpyxl import Workbook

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
BASIS_NAMES = {"payroll": "Payroll", "sales": "Gross sales", "area": "Area (sq ft)"}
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
