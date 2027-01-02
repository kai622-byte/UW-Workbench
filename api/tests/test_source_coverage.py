"""Coverage is independent of the presence of some text on the page."""

import io
import uuid
from types import SimpleNamespace
from typing import Any

import pytest
from app import storage
from app.intake import coverage, isolation, text
from openpyxl import Workbook
from pypdf import PdfWriter
from pypdf.generic import (
    ArrayObject,
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
    NumberObject,
)
from reportlab.pdfbase.pdfmetrics import stringWidth
from uw_synth.documents.pdf import PdfWriter as SampleSheet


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


def test_a_row_stored_by_pypdf_7_1_0_is_complete_until_a_space_goes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sheet = SampleSheet("Loss run")
    words = "Slip and fall at the loading dock"
    sheet.put(46, "C-1")
    sheet.put(120, words)
    sheet.put(120 + stringWidth(words, "Helvetica", 9), "12,500")
    raw = sheet.finish()
    # What pypdf 7.1.0 itself read from this page: copied from a run of that version.
    stored = "C-1\nSlip and fall at the loading dock\n12,500\n"
    doc: Any = SimpleNamespace(
        id=uuid.uuid4(),
        storage_key="private",
        sha256="digest",
        page_count=1,
        pages=[SimpleNamespace(page_number=1, text=stored)],
        filename="loss-run.pdf",
        content_type="application/pdf",
    )
    monkeypatch.setattr(storage, "verified", lambda *_args: raw)
    assert coverage.report(doc).complete
    doc.pages[0].text = stored.replace(" ", "", 1)
    assert coverage.report(doc).portions[0].status == "partial"


def _page_in_a_font_whose_own_table_says_another_figure() -> bytes:
    """The page shows "15": its encoding gives code 53 to the shape of a five. A table inside
    the font, which a viewer does not use here, gives the same code to a six."""
    writer = PdfWriter()
    page = writer.add_blank_page(300, 300)

    def stored(words: bytes) -> Any:
        stream = DecodedStreamObject()
        stream.set_data(words)
        return writer._add_object(stream)

    def dictionary(**entries: Any) -> DictionaryObject:
        return DictionaryObject({NameObject(f"/{key}"): value for key, value in entries.items()})

    program = (
        b"%!PS-AdobeFont-1.0: Made\n/Encoding 256 array\n"
        b"dup 53 /six put\nreadonly def\ncurrentfile eexec\n"
    )
    font = dictionary(
        Type=NameObject("/Font"),
        Subtype=NameObject("/Type1"),
        BaseFont=NameObject("/ABCDEF+Made"),
        Encoding=NameObject("/WinAnsiEncoding"),
        FirstChar=NumberObject(32),
        LastChar=NumberObject(122),
        Widths=ArrayObject([NumberObject(500)] * 91),
        FontDescriptor=dictionary(
            Type=NameObject("/FontDescriptor"),
            FontName=NameObject("/ABCDEF+Made"),
            Flags=NumberObject(32),
            FontFile=stored(program),
        ),
    )
    page[NameObject("/Resources")] = dictionary(Font=dictionary(F1=font))
    page[NameObject("/Contents")] = stored(b"BT /F1 12 Tf 20 100 Td (Power units: 15) Tj ET")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def test_a_figure_is_read_as_the_page_shows_it_and_one_stored_wrong_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = _page_in_a_font_whose_own_table_says_another_figure()
    assert text.extract_pages("quote.pdf", "application/pdf", raw) == ["Power units: 15"]
    monkeypatch.setattr(storage, "verified", lambda *_args: raw)
    for stored, status in (("Power units: 15", "read"), ("Power units: 16", "partial")):
        doc: Any = SimpleNamespace(
            id=uuid.uuid4(),
            storage_key="private",
            sha256="digest",
            page_count=1,
            pages=[SimpleNamespace(page_number=1, text=stored)],
            filename="quote.pdf",
            content_type="application/pdf",
        )
        assert coverage.report(doc).portions[0].status == status
