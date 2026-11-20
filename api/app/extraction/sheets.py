"""Reading spreadsheets: one place that says what a cell contains.

The built-in provider, the evidence check, the page text kept for a workbook
and the review screen's grid all read cells through here, so the text quoted
as evidence for a value is the text the check finds in the cell.
"""

from __future__ import annotations

import io
import zipfile
from datetime import date, datetime, time
from typing import IO, Any

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from openpyxl.workbook import Workbook
from openpyxl.worksheet.worksheet import Worksheet

# A workbook is a zip of XML parts, and openpyxl holds every cell in memory. Its size
# unpacked, not the bytes received, is what a crafted file can make huge.
MAX_UNPACKED_BYTES = 100 * 1024 * 1024
# Readers walk a sheet's used area, rows by columns, so one stray cell far out (XFD2000)
# in a tiny file would have them walk millions of empty cells. A schedule of 5,000
# locations by 50 columns is 250,000.
MAX_CELLS = 2_000_000
# openpyxl keeps a few hundred bytes per stored cell, so cells written in the file are
# counted before it loads them. 250,000 is the 5,000-location schedule above.
MAX_STORED_CELLS = 500_000


class WorkbookTooLarge(ValueError):
    pass


def _stored_cells(part: IO[bytes]) -> int:
    """How many cells a worksheet part writes, read in chunks, never whole."""
    count, tail = 0, b""
    while chunk := part.read(1024 * 1024):
        text = tail + chunk
        count += text.count(b"<c ") + text.count(b"<c>")
        tail = text[-2:]  # shorter than the tag, so none is counted twice
    return count


def check_size(data: bytes) -> None:
    """Refuse a workbook too large to load: parts that unpack to more than
    MAX_UNPACKED_BYTES, or more than MAX_STORED_CELLS cells written. The sizes the zip
    declares are binding: reading a part never yields more than it declares."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            parts = archive.infolist()
            unpacked = sum(info.file_size for info in parts)
            if unpacked > MAX_UNPACKED_BYTES:
                raise WorkbookTooLarge(
                    f"the workbook unpacks to {unpacked // (1024 * 1024)} MB, "
                    f"over the {MAX_UNPACKED_BYTES // (1024 * 1024)} MB that can be read"
                )
            cells = 0
            for info in parts:
                if info.filename.startswith("xl/worksheets/") and info.filename.endswith(".xml"):
                    with archive.open(info) as part:
                        cells += _stored_cells(part)
    except zipfile.BadZipFile as exc:
        raise ValueError(f"not a workbook: {exc}") from None
    if cells > MAX_STORED_CELLS:
        raise WorkbookTooLarge(
            f"the workbook holds {cells:,} cells, over the {MAX_STORED_CELLS:,} that can be read"
        )


def check_dimensions(workbook: Workbook) -> None:
    """Refuse a workbook with a sheet whose used area is over MAX_CELLS."""
    for sheet in workbook.worksheets:
        if sheet.max_row * sheet.max_column > MAX_CELLS:
            raise WorkbookTooLarge(
                f"the sheet {sheet.title!r} spans {sheet.max_row:,} rows by "
                f"{sheet.max_column:,} columns, over the {MAX_CELLS:,} cells that can be read"
            )


def open_workbook(data: bytes) -> Workbook:
    check_size(data)
    # data_only: the values a person sees, not the formulas behind them.
    workbook = load_workbook(io.BytesIO(data), data_only=True)
    check_dimensions(workbook)
    return workbook


def cell_text(value: Any) -> str:
    """A cell's content as text. Whole numbers lose their ".0"; dates are ISO."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat() if value.time() == time(0) else value.isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else repr(value)
    return str(value).strip()


def reference(sheet: str, column: int, row: int) -> str:
    return f"{sheet}!{get_column_letter(column)}{row}"


def read_cell(workbook: Workbook, ref: str) -> Any:
    """The value at "Sheet!B7", or None if there is no such sheet or cell."""
    sheet_name, _, address = ref.rpartition("!")
    if sheet_name not in workbook.sheetnames:
        return None
    try:
        return workbook[sheet_name][address].value
    except (ValueError, KeyError):
        return None


def grid(sheet: Worksheet, max_rows: int = 2000) -> list[list[str]]:
    """The sheet's used area as rows of text."""
    rows = []
    for row in sheet.iter_rows(min_row=1, max_row=min(sheet.max_row, max_rows), values_only=True):
        rows.append([cell_text(value) for value in row])
    while rows and not any(rows[-1]):
        rows.pop()
    return rows


def sheet_text(sheet: Worksheet) -> str:
    """Page text for a sheet: one line per row, cells separated by tabs."""
    return "\n".join("\t".join(row).rstrip("\t") for row in grid(sheet))


def preview(sheet: Worksheet, rows: int = 14) -> str:
    """The top of a sheet with cell addresses, for the model to map the headings."""
    lines = []
    for number, row in enumerate(
        sheet.iter_rows(min_row=1, max_row=min(sheet.max_row, rows), values_only=True), start=1
    ):
        cells = [
            f"{get_column_letter(column)}{number}={cell_text(value)!r}"
            for column, value in enumerate(row, start=1)
            if value is not None and cell_text(value)
        ]
        if cells:
            lines.append("  ".join(cells))
    return "\n".join(lines)
