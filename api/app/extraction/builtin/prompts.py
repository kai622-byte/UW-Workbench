"""Instructions and answer shapes for the built-in provider's model calls.

Each task has a version. Change the wording, change the version: it is recorded
with every run, and recorded responses are keyed by it.
"""

from __future__ import annotations

from typing import Any

from app.enums import DocumentType
from app.extraction.fields import DOCUMENT_GROUPS, FieldSpec, Group

# One version per kind of document (depth contract Part 3): the application and the loss
# run gained the depth contract's fields, the schedules are new.
# pdf-extract-2: SIC code, governing states, excess, periods (all three kinds, before).
PDF_PROMPT_VERSIONS: dict[DocumentType, str] = {
    # Each line's expiring premium (depth contract T7); before it, exposure for every line,
    # earlier years, underlying, named insureds, broker's office.
    DocumentType.APPLICATION: "application-4",
    DocumentType.STATEMENT_OF_VALUES: "sov-3",  # roof year
    DocumentType.LOSS_RUN: "loss-run-3",  # valuation date per period, a year's exposure
    DocumentType.NAMED_INSURED_SCHEDULE: "named-insureds-1",
    DocumentType.VEHICLE_SCHEDULE: "vehicles-2",  # make and model
}
SHEET_PROMPT_VERSION = "sheet-map-3"  # make and model on the vehicle schedule
CELLS_PROMPT_VERSION = "sheet-cells-1"

DOCUMENT_NAMES = {
    DocumentType.APPLICATION: "commercial insurance application",
    DocumentType.STATEMENT_OF_VALUES: "statement of values (a schedule of insured property)",
    DocumentType.LOSS_RUN: "loss run (a carrier's report of past claims)",
    DocumentType.NAMED_INSURED_SCHEDULE: (
        "schedule of named insureds (the organisations to be named on the policy)"
    ),
    DocumentType.VEHICLE_SCHEDULE: "schedule of vehicles (a list of vehicles by VIN)",
}

VALUES_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "values": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "field": {"type": "string"},
                    "value": {"type": "string"},
                    "page": {"type": "integer"},
                    "quote": {"type": "string"},
                    "confidence": {"type": "number"},
                },
                "required": ["field", "value", "page", "quote", "confidence"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["values"],
    "additionalProperties": False,
}

MAPPING_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "tables": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "sheet": {"type": "string"},
                    "header_row": {"type": "integer"},
                    "columns": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "column": {"type": "string"},
                                "field": {"type": "string"},
                            },
                            "required": ["column", "field"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["sheet", "header_row", "columns"],
                "additionalProperties": False,
            },
        },
        "cells": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "field": {"type": "string"},
                    "sheet": {"type": "string"},
                    "cell": {"type": "string"},
                },
                "required": ["field", "sheet", "cell"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["tables", "cells"],
    "additionalProperties": False,
}

CELLS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"cells": MAPPING_SCHEMA["properties"]["cells"]},
    "required": ["cells"],
    "additionalProperties": False,
}


def _describe(spec: FieldSpec) -> str:
    kind = {
        "text": "text",
        "money": "amount",
        "number": "number",
        "integer": "whole number",
        "date": "date",
        "boolean": "true or false",
        "choice": "one of: " + ", ".join(spec.choices),
        "lines": "any of: " + ", ".join(spec.choices),
    }[spec.type]
    hint = f"; {spec.hint}" if spec.hint else ""
    return f"{spec.label} ({kind}{hint})"


def _field_list(groups: tuple[Group, ...]) -> str:
    lines = []
    for group in groups:
        position = "[i]" if group.repeated else ""
        note = ", one entry per item, i counting from 0 in document order" if group.repeated else ""
        lines.append(f"\n{group.label}{note}:")
        for spec in group.fields:
            lines.append(f"  {group.prefix}{position}.{spec.name}: {_describe(spec)}")
    return "\n".join(lines)


def pdf_system(kind: DocumentType) -> str:
    return f"""You read documents that insurance brokers send to an insurer's underwriting team. \
The attached PDF is a {DOCUMENT_NAMES[kind]}. Extract the values listed below so an \
underwriter does not have to key them. A person will review every value against the page you \
cite, and code will check that your quote really appears on that page, so accuracy and exact \
evidence matter more than completeness.

Return one entry for each value the document states:

- field: the path exactly as written in the list below.
- value: the value, normalised. Dates as YYYY-MM-DD. Amounts as plain numbers without currency \
symbols or thousands separators. For a choice, exactly one of the listed keys. True or false as \
"true" or "false". Several lines of business separated by commas. Text as printed.
- page: the number of the PDF page the value is printed on, counting from 1.
- quote: the value's own text copied character for character from that page, for example \
"$1,250,000" or "03/15/2024" or "CLSD". Quote only the value, not its caption, and keep it to \
one line.
- confidence: how sure you are, from 0 to 1.

Rules:

- Report only what the document states. Do not infer, calculate or fill in a value. If a \
field is not in the document, leave it out.
- Totals are stated totals only. Never add figures up yourself.
- When one printed value applies to several items (for example a policy period printed once \
above a group of claims), report it for each item and quote the text as printed.
- In a loss run, "reserved" is the outstanding reserve, not the total incurred. A status \
written as a code or abbreviation maps to open, closed or reopened.
- An exposure is one measure of one line: report each class, state or premises row of each \
line as its own entry, with what it is measured by. A blank amount is left out, never 0. \
Never add amounts of different measures or lines together.
- An earlier year's exposure is reported only where a figure is printed for that year.
- A vehicle's identification number is copied exactly as printed, all 17 characters.

Fields:
{_field_list(DOCUMENT_GROUPS[kind])}"""


# Extra column names a mapping may use, read only from the totals row.
TOTAL_COLUMNS = {
    DocumentType.LOSS_RUN: {"total_incurred": "the incurred (paid plus reserved) column"},
    DocumentType.STATEMENT_OF_VALUES: {
        "total_insured_value": "the column holding each row's total insured value"
    },
}


def sheet_groups(kind: DocumentType) -> tuple[Group | None, Group]:
    """A workbook is read as one set of single cells and one table: the document's first
    group when it is not a list, and its main table (the last repeated group: claims,
    buildings, named insureds, vehicles)."""
    groups = DOCUMENT_GROUPS[kind]
    table = [g for g in groups if g.repeated][-1]
    return (None if groups[0].repeated else groups[0]), table


def sheet_system(kind: DocumentType) -> str:
    single, table = sheet_groups(kind)
    columns = "\n".join(f"  {spec.name}: {_describe(spec)}" for spec in table.fields)
    extras = "\n".join(f"  {name}: {text}" for name, text in TOTAL_COLUMNS.get(kind, {}).items())
    cells = (
        "\n".join(
            f"  {single.prefix}.{spec.name}: {_describe(spec)}"
            for spec in single.fields
            if spec.type in ("text", "date")
        )
        if single is not None
        else "  (none for this kind of workbook)"
    )
    return f"""You help read spreadsheets that insurance brokers send to an insurer's \
underwriting team. This workbook is a {DOCUMENT_NAMES[kind]}. You are shown the top rows of \
each sheet, each cell written as ADDRESS='content'.

You do not read any values. Code reads the cells. Your job is only to say where things are:

1. tables: for each sheet that holds the table of {table.label.lower()} rows, give the sheet \
name, the number of the row that holds the column headings, and for each column whose heading \
matches a field below, the column letter and the field name. Leave out columns that match \
nothing. Field names for columns:
{columns}
{extras}

2. cells: for single values that sit outside the table, on any sheet, give the field and the \
address of the cell that holds the value itself (not the cell with its caption). Fields:
{cells}

Brokers and carriers abbreviate headings heavily ("DOL" is date of loss, "O/S" is outstanding \
reserve, "Clm" is claim). Map a column only when you are confident what it holds."""


def cells_system(kind: DocumentType) -> str:
    return f"""You help read spreadsheets that insurance brokers send to an insurer's \
underwriting team. This workbook is a {DOCUMENT_NAMES[kind]}, laid out as a form: captions \
with their values beside or below them, and small tables. You are shown every cell of each \
sheet that holds something, each written as ADDRESS='content'.

You do not read any values. Code reads the cells. Your job is only to say where each value \
is: for each field below that the workbook states, give the field path, the sheet name and \
the address of the cell that holds the value itself (not the cell with its caption).

Rules:

- For a group with [i], give one entry per item (a row of a table, a location, a class of \
payroll), i counting from 0 in the workbook's order, and the same i for every field of that \
item.
- Leave out a field the workbook does not state. A row of a form left unfilled (only its \
number, or a zero a formula put there) is not an item.
- Point at a total only for a field that is itself a total. Never point at a cell for a \
field it does not hold.
- An exposure is one measure of one line: each class, state or premises row of each line is \
its own entry.
- When the workbook gives a field of an item only once, as a heading (the measure a column of \
amounts is in, the line a sheet or table is for), point at that heading's cell for each item \
it applies to. Never point at a cell whose words do not say it.

Fields:
{_field_list(DOCUMENT_GROUPS[kind])}"""
