"""Page text for a stored file, so quoted evidence can be checked against its page."""

from __future__ import annotations

import io
import logging

from pypdf import PdfReader

from app.extraction import sheets

log = logging.getLogger(__name__)


def is_pdf(filename: str, content_type: str, data: bytes) -> bool:
    return data[:5] == b"%PDF-" or content_type == "application/pdf"


def is_spreadsheet(filename: str) -> bool:
    return filename.lower().endswith((".xlsx", ".xlsm"))


def extract_pages(filename: str, content_type: str, data: bytes) -> list[str]:
    """The text of each page of a PDF, or of each sheet of a workbook, in order.
    An empty list when the file cannot be read as either."""
    try:
        if is_pdf(filename, content_type, data):
            return [page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages]
        if is_spreadsheet(filename):
            book = sheets.open_workbook(data)
            pages = [sheets.sheet_text(sheet) for sheet in book.worksheets]
            # A formula without a stored result is indistinguishable from a blank in
            # data-only mode. Keep a missing page so the review cannot claim coverage.
            from openpyxl import load_workbook

            formulas = load_workbook(io.BytesIO(data), data_only=False)
            if len(formulas.sheetnames) != len(pages) or any(
                cell.data_type == "f" and book[sheet.title][cell.coordinate].value is None
                for sheet in formulas.worksheets
                for cell in sheet._cells.values()
            ):
                pages.append("")
            return pages
    except Exception as exc:  # pypdf and openpyxl raise many kinds for a damaged file
        log.warning("could not read text from %s: %s", filename, exc)
        return []
    if content_type.startswith("text/"):
        try:
            return [data.decode("utf-8")]
        except UnicodeDecodeError:
            return []
    return []
