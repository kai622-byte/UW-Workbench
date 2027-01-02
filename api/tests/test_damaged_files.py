"""A damaged or crafted file a sender attaches must not stop intake or exhaust memory."""

from __future__ import annotations

import base64
import io
import re
import tracemalloc
import zipfile
from collections.abc import Callable

import pytest
from app.agent import pdf as agent_pdf
from app.extraction import sheets
from app.intake import coverage, emails, text
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject


def _workbook() -> bytes:
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.worksheets[0]
    sheet.append(["Location", "Building value"])
    sheet.append(["1 Main St", 1250000])
    data = io.BytesIO()
    workbook.save(data)
    return data.getvalue()


def test_a_workbook_that_unpacks_too_large_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    data = _workbook()
    assert sheets.open_workbook(data).worksheets[0]["B2"].value == 1250000
    monkeypatch.setattr(sheets, "MAX_UNPACKED_BYTES", 100)
    with pytest.raises(sheets.WorkbookTooLarge):
        sheets.open_workbook(data)
    # The page text for a file that cannot be read is empty, not an error.
    assert text.extract_pages("schedule.xlsx", "application/octet-stream", data) == []


def test_the_size_counted_is_the_unpacked_size() -> None:
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("xl/worksheets/sheet1.xml", b"0" * (sheets.MAX_UNPACKED_BYTES + 1))
    assert len(packed.getvalue()) < 1024 * 1024
    with pytest.raises(sheets.WorkbookTooLarge):
        sheets.check_size(packed.getvalue())


def _elements(data: bytes) -> int:
    count = sheets._Count()
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for info in archive.infolist():
            with archive.open(info) as part:
                sheets._scan_part(part, info.filename, count)
    return count.elements


def test_elements_are_counted_before_the_workbook_loads(monkeypatch: pytest.MonkeyPatch) -> None:
    data = _workbook()
    elements = _elements(data)
    monkeypatch.setattr(sheets, "MAX_ELEMENTS", elements - 1)
    with pytest.raises(sheets.WorkbookTooLarge, match="more than"):
        sheets.check_size(data)
    monkeypatch.setattr(sheets, "MAX_ELEMENTS", elements)
    sheets.check_size(data)


def test_styles_and_other_parts_are_counted_too() -> None:
    padded = _with_part(
        _workbook(),
        "xl/styles.xml",
        lambda xml: xml.replace(b"</styleSheet>", b"<xf/>" * 10_000 + b"</styleSheet>"),
    )
    assert _elements(padded) == _elements(_workbook()) + 10_000


def test_cells_without_a_reference_are_placed_as_openpyxl_places_them() -> None:
    sheet = "xl/worksheets/sheet1.xml"
    wide = _with_part(
        _workbook(),
        sheet,
        lambda xml: re.sub(
            rb"<sheetData>.*</sheetData>",
            b'<sheetData><row r="2000">' + b"<c><v>1</v></c>" * 2000 + b"</row></sheetData>",
            xml,
            flags=re.S,
        ),
    )
    with pytest.raises(sheets.WorkbookTooLarge, match="spans 2,000 rows"):
        sheets.check_size(wide)


def _with_part(data: bytes, name: str, replace: Callable[[bytes], bytes]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(out, "w") as target:
        for info in source.infolist():
            part = source.read(info)
            target.writestr(info, replace(part) if info.filename == name else part)
    return out.getvalue()


def test_a_huge_merged_range_is_refused_before_it_loads() -> None:
    sheet = "xl/worksheets/sheet1.xml"
    merged = _with_part(
        _workbook(),
        sheet,
        lambda xml: xml.replace(
            b"</worksheet>",
            b'<mergeCells count="1"><mergeCell ref="A1:XFD1048576"/></mergeCells></worksheet>',
        ),
    )
    with pytest.raises(sheets.WorkbookTooLarge):
        sheets.check_size(merged)


def test_cells_are_counted_however_the_xml_spells_them() -> None:
    sheet = "xl/worksheets/sheet1.xml"
    spaced = _with_part(_workbook(), sheet, lambda xml: xml.replace(b"<c ", b"<c\n "))
    assert _elements(spaced) == _elements(_workbook())


def test_a_worksheet_is_found_whatever_its_name() -> None:
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(_workbook())) as source, zipfile.ZipFile(out, "w") as target:
        for info in source.infolist():
            name = info.filename.replace("sheet1.xml", "sheet1.XML")
            target.writestr(name, source.read(info).replace(b"sheet1.xml", b"sheet1.XML"))
    assert _elements(out.getvalue()) == _elements(_workbook())
    far = _with_part(
        out.getvalue(),
        "xl/worksheets/sheet1.XML",
        lambda xml: xml.replace(
            b"</worksheet>",
            b'<mergeCells count="1"><mergeCell ref="A1:XFD1048576"/></mergeCells></worksheet>',
        ),
    )
    with pytest.raises(sheets.WorkbookTooLarge):
        sheets.check_size(far)


def test_cell_references_outside_worksheets_span_nothing() -> None:
    # A calculation chain lists cells of every sheet; it builds nothing and spans nothing.
    chain = b'<calcChain xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
    chain += b'<c r="XFD1" i="1"/><c r="A1048576" i="2"/></calcChain>'
    with_chain = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(_workbook())) as source,
        zipfile.ZipFile(with_chain, "w") as target,
    ):
        for info in source.infolist():
            target.writestr(info, source.read(info))
        target.writestr("xl/calcChain.xml", chain)
    sheets.check_size(with_chain.getvalue())


def test_elements_are_dropped_as_the_scan_reads_them() -> None:
    sheet = "xl/worksheets/sheet1.xml"
    padded = _with_part(
        _workbook(),
        sheet,
        lambda xml: xml.replace(
            b"</worksheet>", b"<extLst>" + b"<x/>" * 200_000 + b"</extLst></worksheet>"
        ),
    )
    sheets.check_size(padded)  # counted, and nothing kept

    deep = _with_part(
        _workbook(),
        sheet,
        lambda xml: xml.replace(b"</worksheet>", b"<x>" * 100 + b"</x>" * 100 + b"</worksheet>"),
    )
    with pytest.raises(sheets.WorkbookTooLarge, match="nests deeper"):
        sheets.check_size(deep)


def test_a_tiny_workbook_with_one_cell_far_out_is_refused() -> None:
    from openpyxl import Workbook

    workbook = Workbook()
    workbook.worksheets[0]["XFD2000"] = "x"
    data = io.BytesIO()
    workbook.save(data)
    assert len(data.getvalue()) < 20_000
    with pytest.raises(sheets.WorkbookTooLarge, match="16,384 columns"):
        sheets.open_workbook(data.getvalue())
    assert text.extract_pages("schedule.xlsx", "application/octet-stream", data.getvalue()) == []


def test_a_file_named_xlsx_that_is_not_a_workbook_gives_no_pages() -> None:
    assert text.extract_pages("schedule.xlsx", "application/octet-stream", b"not a zip") == []
    assert text.extract_pages("form.pdf", "application/pdf", b"%PDF-1.7 broken") == []


BAD_CHARSET = b"""From: Broker <broker@harbourline.example>
To: submissions@quillfeather.example
Subject: New submission
Date: Fri, 20 Nov 2026 09:00:00 +0000
MIME-Version: 1.0
Content-Type: multipart/mixed; boundary="b"

--b
Content-Type: text/plain; charset="x-nope"

Please quote.
--b
Content-Type: text/plain; charset="x-nope"
Content-Disposition: attachment; filename="notes.txt"

Some notes.
--b--
"""


def test_an_unknown_charset_is_read_as_bytes_not_an_error() -> None:
    parsed = emails.parse_eml(BAD_CHARSET.replace(b"\n", b"\r\n"))
    assert parsed.body == "Please quote."
    assert [a.filename for a in parsed.attachments] == ["notes.txt"]
    assert parsed.attachments[0].data.strip() == b"Some notes."


def _pdf_with_character_map(entries: int, entry: bytes) -> bytes:
    """One page reading "Power units: 19", whose font has a compressed character map of
    `entries` entries."""
    writer = PdfWriter()
    page = writer.add_blank_page(300, 300)
    mapping = DecodedStreamObject()
    mapping.set_data(
        b"1 begincodespacerange\n<00> <FF>\nendcodespacerange\nbeginbfchar\n"
        + entry * entries
        + b"\nendbfchar\n"
    )
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
            NameObject("/ToUnicode"): writer._add_object(mapping.flate_encode()),
        }
    )
    content = DecodedStreamObject()
    content.set_data(b"BT /F1 12 Tf 20 100 Td (Power units: 19) Tj ET")
    fonts = DictionaryObject({NameObject("/F1"): writer._add_object(font)})
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): fonts})
    page[NameObject("/Contents")] = writer._add_object(content)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def _with_peak_memory(read: Callable[[], object]) -> tuple[object, int]:
    """What `read` returns and the most memory it held at once, over what was in use before.
    A tracer that was already running keeps running."""
    already = tracemalloc.is_tracing()
    if not already:
        tracemalloc.start()
    try:
        tracemalloc.reset_peak()
        before = tracemalloc.get_traced_memory()[0]
        return read(), tracemalloc.get_traced_memory()[1] - before
    finally:
        if not already:
            tracemalloc.stop()


# pypdf limits the two spellings of a map entry in different places.
MAP_ENTRIES = {"bare": b"0041 0041 ", "bracketed": b"<0041> <0041> "}


@pytest.mark.parametrize("entry", MAP_ENTRIES.values(), ids=MAP_ENTRIES)
def test_a_pdf_with_a_small_character_map_is_read(entry: bytes) -> None:
    data = _pdf_with_character_map(50, entry)
    assert text.extract_pages("quote.pdf", "application/pdf", data) == ["Power units: 19"]
    [portion] = coverage.inspect_source("quote.pdf", "application/pdf", data)
    assert portion["status"] == "read"
    assert agent_pdf.text_of(base64.b64encode(data).decode()) == ("Power units: 19", None)


@pytest.mark.parametrize("entry", MAP_ENTRIES.values(), ids=MAP_ENTRIES)
def test_a_pdf_with_an_oversized_character_map_is_refused_with_little_memory(
    entry: bytes,
) -> None:
    data = _pdf_with_character_map(600_000, entry)
    assert len(data) < 20_000
    limit = 50 * 1024 * 1024
    pages, peak = _with_peak_memory(
        lambda: text.extract_pages("quote.pdf", "application/pdf", data)
    )
    assert pages == [] and peak < limit
    # Read in this process: memory traced here does not see the isolated reader's child.
    portions, peak = _with_peak_memory(
        lambda: coverage.inspect_source("quote.pdf", "application/pdf", data)
    )
    assert portions == [{"number": 1, "status": "failed"}] and peak < limit
    assert agent_pdf.text_of(base64.b64encode(data).decode()) == (None, agent_pdf.PDF_UNREAD)
