"""Boundary cases for stored evidence and restricted installations."""

import io

from openpyxl import Workbook

from app.intake.text import extract_pages


def test_full_sheet_including_hidden_and_wide_cells() -> None:
    book = Workbook()
    sheet = book.active
    assert sheet
    sheet["A1"] = "first"
    sheet["A2000"] = "boundary"
    sheet["AA2001"] = "last"
    sheet.row_dimensions[2001].hidden = True
    sheet.column_dimensions["AA"].hidden = True
    data = io.BytesIO()
    book.save(data)
    pages = extract_pages("file.xlsx", "application/octet-stream", data.getvalue())
    assert len(pages) == 1
    assert all(word in pages[0] for word in ("first", "boundary", "last"))
