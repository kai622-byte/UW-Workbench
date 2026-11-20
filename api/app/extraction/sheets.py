"""Reading spreadsheets: one place that says what a cell contains.

The built-in provider, the evidence check, the page text kept for a workbook
and the review screen's grid all read cells through here, so the text quoted
as evidence for a value is the text the check finds in the cell.
"""

from __future__ import annotations

import io
import xml.etree.ElementTree as ET
import zipfile
from datetime import date, datetime, time
from typing import IO, Any

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from openpyxl.utils.cell import (
    column_index_from_string,
    coordinate_from_string,
    range_boundaries,
)
from openpyxl.utils.exceptions import CellCoordinatesException
from openpyxl.workbook import Workbook
from openpyxl.worksheet.worksheet import Worksheet

# A workbook is a zip of XML parts, and openpyxl builds an object for every cell it
# reads, every cell of a merged range and every row it is told about. A crafted file can
# make any of these huge while staying small, so each is checked before openpyxl loads
# anything: the size unpacked, then each sheet's XML read as a stream.
MAX_UNPACKED_BYTES = 100 * 1024 * 1024
# Objects openpyxl would build: cells, merged-range cells and rows, a few hundred bytes
# each. A schedule of 5,000 locations by 50 columns is 250,000.
MAX_STORED_CELLS = 500_000
# Readers walk a sheet's used area, rows by columns, so one stray cell far out (XFD2000)
# would have them walk millions of empty cells.
MAX_CELLS = 2_000_000
# Worksheet XML nests a handful of levels; the scan holds the path to where it is.
MAX_DEPTH = 64


class WorkbookTooLarge(ValueError):
    pass


def _too_large(message: str) -> WorkbookTooLarge:
    return WorkbookTooLarge(f"{message}, over what can be read")


def _scan_sheet(part: IO[bytes], name: str) -> int:
    """Read one part as a stream, dropping every element as it ends, so memory holds only
    the path to the current element. A part whose root is not a worksheet (whatever its
    name) counts nothing. Returns the objects openpyxl would build for a worksheet;
    raises when it is over a limit."""
    built = max_row = max_column = 0
    events = ET.iterparse(part, events=("start", "end"))
    try:
        _, root = next(events)
    except (ET.ParseError, StopIteration):
        return 0  # not XML: an image or other binary part
    if root.tag.rpartition("}")[2] != "worksheet":
        return 0
    path = [root]
    for event, element in events:
        if event == "start":
            path.append(element)
            if len(path) > MAX_DEPTH:
                raise _too_large(f"the part {name} nests deeper than {MAX_DEPTH} elements")
            continue
        path.pop()
        namespace, _, tag = element.tag.rpartition("}")
        if "spreadsheetml" in namespace:
            if tag == "c":
                built += 1
                ref = element.get("r")
                if ref:
                    column, row = coordinate_from_string(ref)
                    max_row = max(max_row, row)
                    max_column = max(max_column, column_index_from_string(column))
            elif tag == "row":
                built += 1
                number = element.get("r", "")
                if number.isdigit():
                    max_row = max(max_row, int(number))
            elif tag == "mergeCell":
                bounds = range_boundaries(element.get("ref", ""))
                # A range with no rows ("A:C") or no columns ("1:3") runs to the sheet's edge.
                min_col, min_row = bounds[0] or 1, bounds[1] or 1
                max_col, max_row_merged = bounds[2] or 16_384, bounds[3] or 1_048_576
                built += (max_col - min_col + 1) * (max_row_merged - min_row + 1)
                max_row = max(max_row, max_row_merged)
                max_column = max(max_column, max_col)
        # Every element, counted or not, is dropped once read: it is its parent's only
        # child left, since each earlier one was dropped as it ended.
        element.clear()
        if path:
            path[-1].remove(element)
        if built > MAX_STORED_CELLS:
            raise _too_large(f"the part {name} holds more than {MAX_STORED_CELLS:,} cells")
        if max_row * max_column > MAX_CELLS:
            raise _too_large(f"the part {name} spans {max_row:,} rows by {max_column:,} columns")
    return built


def check_size(data: bytes) -> None:
    """Refuse a workbook too large to load. The sizes the zip declares are binding:
    reading a part never yields more than it declares. Every part is looked at, whatever
    its name, since the workbook may name its sheets anything."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            parts = archive.infolist()
            unpacked = sum(info.file_size for info in parts)
            if unpacked > MAX_UNPACKED_BYTES:
                raise _too_large(f"the workbook unpacks to {unpacked // (1024 * 1024)} MB")
            built = 0
            for info in parts:
                with archive.open(info) as part:
                    built += _scan_sheet(part, info.filename)
                    if built > MAX_STORED_CELLS:
                        raise _too_large(f"the workbook holds more than {MAX_STORED_CELLS:,} cells")
    except WorkbookTooLarge:
        raise
    except zipfile.BadZipFile as exc:
        raise ValueError(f"not a workbook: {exc}") from None
    except (ET.ParseError, ValueError, CellCoordinatesException) as exc:
        raise ValueError(f"not a workbook that can be read: {exc}") from None


def open_workbook(data: bytes) -> Workbook:
    check_size(data)
    # data_only: the values a person sees, not the formulas behind them.
    return load_workbook(io.BytesIO(data), data_only=True)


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
