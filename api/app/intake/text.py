"""Page text for a stored file, so quoted evidence can be checked against its page."""

from __future__ import annotations

import io
import logging
from collections.abc import Iterator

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
            return [sheets.sheet_text(sheet) for sheet in sheets.open_workbook(data).worksheets]
    except Exception as exc:  # pypdf and openpyxl raise many kinds for a damaged file
        log.warning("could not read text from %s: %s", filename, exc)
        return []
    if content_type.startswith("text/"):
        return [data.decode("utf-8", errors="replace")]
    return []


def pdf_pages(data: bytes) -> tuple[int, Iterator[str]]:
    """A PDF's page count, and the text of its pages read one at a time as the caller
    asks, so a caller can stop before reading the rest. Raises what pypdf raises for a
    file it cannot read, here or while the pages are read."""
    pages = PdfReader(io.BytesIO(data)).pages
    return len(pages), (page.extract_text() or "" for page in pages)
