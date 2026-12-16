"""Coverage is independent of the presence of some text on the page."""

import io
import uuid
from types import SimpleNamespace
from typing import Any

import pytest
from app import storage
from app.intake import coverage, isolation
from openpyxl import Workbook
from pypdf import PdfWriter


def test_sheet_counts_and_redacted_omissions(monkeypatch: pytest.MonkeyPatch) -> None:
    wb = Workbook()
    sheet = wb.active
    assert sheet
    sheet["A1"] = "Private text"
    sheet["A2000"] = 17
    sheet["AA2001"] = "Secret"
    sheet.row_dimensions[2001].hidden = True
    wb.create_sheet("Hidden").sheet_state = "hidden"
    wb["Hidden"]["A3"] = "=2+2"
    wb.create_sheet("Mixed")
    wb["Mixed"]["A1"] = "Included"
    wb["Mixed"]["B2"] = "=2+3"
    wb.create_sheet("Unused")
    output = io.BytesIO()
    wb.save(output)
    raw = output.getvalue()
    from app.intake.text import extract_pages

    pages = extract_pages("test.xlsx", "", raw)
    assert len(pages) == 4
    assert pages[1] == pages[3] == "" and "Included" in pages[2]
    portions = coverage.inspect_source("test.xlsx", "", raw)
    assert [p["status"] for p in portions] == ["read", "skipped", "partial", "empty"]
    assert [p["number"] for p in portions] == [1, 2, 3, 4]
    assert portions[1]["cells"] == ["A3"] and portions[2]["cells"] == ["B2"]
    assert "Secret" not in str(portions) and "Private text" not in str(portions)
    monkeypatch.setattr(isolation, "MAX_PAGES", 2)
    assert coverage.inspect_source("test.xlsx", "", raw)[2] == {
        "number": 3,
        "through": 4,
        "status": "truncated",
    }


def test_source_coverage_requires_a_stored_match(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = b"Synthetic"
    doc: Any = SimpleNamespace(
        id=uuid.uuid4(),
        storage_key="private",
        sha256="digest",
        page_count=1,
        pages=[],
        filename="sensitive.txt",
        content_type="text/plain",
    )
    monkeypatch.setattr(storage, "verified", lambda *_args: raw)
    monkeypatch.setattr(
        isolation,
        "_invoke",
        lambda _action, data, name, media: coverage.inspect_source(name, media, data),
    )
    result = coverage.report(doc)
    assert not result.complete and result.portions[0].status == "skipped"
    doc.pages = [SimpleNamespace(page_number=1, text="Synthe")]
    assert coverage.report(doc).portions[0].status == "partial"
    doc.pages[0].text = raw.decode()
    assert coverage.report(doc).complete
    monkeypatch.setattr(isolation, "MAX_TEXT", len(raw) - 1)
    assert coverage.report(doc).portions[0].status == "truncated"
    doc.content_type = "application/octet-stream"
    assert coverage.report(doc).portions[0].status == "unsupported"
    doc.filename = "sensitive.pdf"
    result = coverage.report(doc)
    assert result.source == doc.id and result.portions[0].status == "failed"
    assert "sensitive" not in result.model_dump_json() and "private" not in result.model_dump_json()


def test_pdf_no_pages() -> None:
    output = io.BytesIO()
    PdfWriter().write(output)
    assert coverage.inspect_source("empty.pdf", "application/pdf", output.getvalue()) == [
        {"number": None, "status": "empty"}
    ]
