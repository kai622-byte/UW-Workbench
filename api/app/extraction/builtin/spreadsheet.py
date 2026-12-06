"""Spreadsheet extraction: the model maps the headings, code reads every cell."""

from __future__ import annotations

import re
from typing import Any

from openpyxl.utils import column_index_from_string
from openpyxl.workbook import Workbook
from openpyxl.worksheet.worksheet import Worksheet

from app import llm
from app.enums import DocumentType
from app.extraction import fields, sheets
from app.extraction.builtin import prompts
from app.extraction.interface import ExtractedValue, ProviderUnavailable, StoredDocument

TASK = "spreadsheet.map"
# A cell read by code is what the cell says; the uncertainty is in the heading mapping.
CONFIDENCE = 0.95
_TOTAL = re.compile(r"\btotals?\b", re.IGNORECASE)
_COLUMN = re.compile(r"^[A-Za-z]{1,3}$")
_MAX_BLANK_ROWS = 3

# Where each figure in the totals row goes.
_TOTALS: dict[DocumentType, dict[str, str]] = {
    DocumentType.LOSS_RUN: {
        "paid": "loss_run.total_paid",
        "reserved": "loss_run.total_reserved",
        "total_incurred": "loss_run.total_incurred",
    },
    DocumentType.STATEMENT_OF_VALUES: {"total_insured_value": "sov.total_insured_value"},
}


def _value(path: str, raw: Any, kind: DocumentType) -> Any:
    """The cell as the schema's type, or its text when it cannot be read as that type."""
    parsed = fields.parse_path(path, kind)
    if parsed is not None:
        try:
            return fields.to_json(fields.coerce(parsed.spec, raw))
        except ValueError:
            pass
    return sheets.cell_text(raw)


def _emit(
    values: list[ExtractedValue],
    path: str,
    kind: DocumentType,
    workbook: Workbook,
    sheet: Worksheet,
    column: int,
    row: int,
) -> None:
    raw = sheet.cell(row=row, column=column).value
    if raw is None or not sheets.cell_text(raw):
        return
    values.append(
        ExtractedValue(
            field=path,
            value=_value(path, raw, kind),
            page=workbook.sheetnames.index(sheet.title) + 1,
            cell=sheets.reference(sheet.title, column, row),
            quote=sheets.cell_text(raw),
            confidence=CONFIDENCE,
        )
    )


def _row_texts(sheet: Worksheet, row: int, width: int) -> list[str]:
    """Each cell of a row as text, from column A to `width`. A row before the first, from a
    header row the model put below 1, is refused as openpyxl refuses `sheet[row]`."""
    cells = (
        sheet[row]
        if row < 1
        else (sheet.cell(row=row, column=column) for column in range(1, width + 1))
    )
    return [sheets.cell_text(cell.value) for cell in cells]


def extract_spreadsheet(document: StoredDocument, kind: DocumentType) -> list[ExtractedValue]:
    workbook = document.workbook()
    previews = "\n\n".join(
        f"Sheet {sheet.title!r} ({sheet.max_row} rows):\n{sheets.preview(sheet)}"
        for sheet in workbook.worksheets
    )
    try:
        reply = llm.get_client().structured(
            task=TASK,
            prompt_version=prompts.SHEET_PROMPT_VERSION,
            system=prompts.sheet_system(kind),
            parts=[llm.Part.of_text(f"File name: {document.filename}\n\n{previews}")],
            schema=prompts.MAPPING_SCHEMA,
            max_tokens=8000,
        )
    except llm.ModelUnavailable as exc:
        raise ProviderUnavailable(str(exc)) from exc

    single, table = prompts.sheet_groups(kind)
    table_fields = {spec.name for spec in table.fields}
    totals = _TOTALS.get(kind, {})
    values: list[ExtractedValue] = []

    for item in reply.data.get("cells", []):
        path = str(item.get("field", ""))
        sheet_name = str(item.get("sheet", ""))
        address = str(item.get("cell", "")).rpartition("!")[2]
        parsed = fields.parse_path(path, kind)
        if parsed is None or parsed.group is not single or sheet_name not in workbook.sheetnames:
            continue
        try:
            target = workbook[sheet_name][address]
        except (ValueError, KeyError):
            continue
        _emit(values, path, kind, workbook, workbook[sheet_name], target.column, target.row)

    index = 0
    for mapping in reply.data.get("tables", []):
        sheet_name = str(mapping.get("sheet", ""))
        header_row = mapping.get("header_row")
        if sheet_name not in workbook.sheetnames or not isinstance(header_row, int):
            continue
        sheet = workbook[sheet_name]
        columns: dict[str, int] = {}
        for column in mapping.get("columns", []):
            letter, name = str(column.get("column", "")), str(column.get("field", ""))
            if _COLUMN.match(letter) and (name in table_fields or name in totals):
                columns.setdefault(name, column_index_from_string(letter.upper()))
        data_columns = {n: c for n, c in columns.items() if n in table_fields}
        blanks = 0
        # Taken once: openpyxl works out a sheet's width by visiting every cell it holds.
        width = sheet.max_column
        for row in range(header_row + 1, sheet.max_row + 1):
            texts = _row_texts(sheet, row, width)
            first = next((t for t in texts if t), "")
            if not first:
                blanks += 1
                if blanks >= _MAX_BLANK_ROWS:
                    break
                continue
            blanks = 0
            if _TOTAL.search(first):
                for name, path in totals.items():
                    if name in columns:
                        _emit(values, path, kind, workbook, sheet, columns[name], row)
                break
            filled = [n for n, c in data_columns.items() if texts[c - 1 : c] and texts[c - 1]]
            # A note such as "No claims reported" is not a data row. A vehicle's number alone
            # is: its model year is read from it.
            if len(filled) < 2 and not (table is fields.VEHICLE_LIST and "vin" in filled):
                continue
            for name in filled:
                _emit(
                    values,
                    f"{table.prefix}[{index}].{name}",
                    kind,
                    workbook,
                    sheet,
                    data_columns[name],
                    row,
                )
            index += 1
    return values


CELLS_TASK = "spreadsheet.cells"
_MAX_LISTED_ROWS = 2000


def extract_cells(document: StoredDocument, kind: DocumentType) -> list[ExtractedValue]:
    """A workbook laid out as a form (an application, a renewal questionnaire): the model says
    which cell holds each field, anywhere in the workbook, and code reads the cell."""
    workbook = document.workbook()
    listing = "\n\n".join(
        f"Sheet {sheet.title!r}:\n{sheets.preview(sheet, rows=_MAX_LISTED_ROWS)}"
        for sheet in workbook.worksheets
    )
    try:
        reply = llm.get_client().structured(
            task=CELLS_TASK,
            prompt_version=prompts.CELLS_PROMPT_VERSION,
            system=prompts.cells_system(kind),
            parts=[llm.Part.of_text(f"File name: {document.filename}\n\n{listing}")],
            schema=prompts.CELLS_SCHEMA,
            max_tokens=32000,
        )
    except llm.ModelUnavailable as exc:
        raise ProviderUnavailable(str(exc)) from exc

    values: list[ExtractedValue] = []
    for item in reply.data.get("cells", []):
        path = str(item.get("field", ""))
        sheet_name = str(item.get("sheet", ""))
        address = str(item.get("cell", "")).rpartition("!")[2]
        if fields.parse_path(path, kind) is None or sheet_name not in workbook.sheetnames:
            continue
        try:
            target = workbook[sheet_name][address]
        except (ValueError, KeyError):
            continue
        _emit(values, path, kind, workbook, workbook[sheet_name], target.column, target.row)
    return values
