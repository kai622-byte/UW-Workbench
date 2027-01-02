"""Page text for a stored file, so quoted evidence can be checked against its page."""

from __future__ import annotations

import codecs
import io
import logging

from pypdf import PdfReader

from app.extraction import sheets
from app.pdf_text import page_text

log = logging.getLogger(__name__)


def decoded(data: bytes, charset: str | None = None) -> str:
    """Mail programs often supply ASCII or Latin-1 as a default even for UTF-8."""
    if charset:
        try:
            # Python also registers escapes and domain name conversions as text codecs.
            if codecs.lookup(charset).name not in {
                "ascii",
                "iso8859-1",
                "charmap",
                "unicode-escape",
                "raw-unicode-escape",
                "idna",
                "punycode",
            }:
                return data.decode(charset)
        except (LookupError, ValueError):
            pass
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def is_pdf(filename: str, content_type: str, data: bytes) -> bool:
    return data[:5] == b"%PDF-" or content_type == "application/pdf"


def is_spreadsheet(filename: str) -> bool:
    return filename.lower().endswith((".xlsx", ".xlsm"))


def extract_pages(filename: str, content_type: str, data: bytes) -> list[str]:
    from app.config import get_settings
    from app.intake import isolation

    if get_settings().installed_org:
        return isolation.pages(data, filename, content_type)
    return _extract(filename, content_type, data)


def _extract(filename: str, content_type: str, data: bytes) -> list[str]:
    """The text of each page of a PDF, or of each sheet of a workbook, in order.
    An empty list when the file cannot be read as either."""
    try:
        if is_pdf(filename, content_type, data):
            from app.intake.isolation import MAX_PAGES, MAX_TEXT

            reader = PdfReader(io.BytesIO(data))
            if len(reader.pages) > MAX_PAGES:
                return []
            result = []
            available = MAX_TEXT
            for page in reader.pages:
                text = page_text(page)
                available -= len(text)
                if available < 0:
                    return []
                result.append(text)
            return result
        if is_spreadsheet(filename):
            book = sheets._load(data)
            return [sheets.sheet_text(sheet) for sheet in book.worksheets]
    except Exception:  # pypdf and openpyxl raise many kinds for a damaged file
        log.warning("A document could not be read")
        return []
    if content_type.startswith("text/") and b"\x00" not in data:
        return [decoded(data)]
    return []
