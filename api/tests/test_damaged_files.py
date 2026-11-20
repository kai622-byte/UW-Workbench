"""A damaged or crafted file a sender attaches must not stop intake or exhaust memory."""

from __future__ import annotations

import io
import zipfile
from collections.abc import Callable

import pytest
from app.extraction import sheets
from app.intake import emails, text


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


def test_cells_written_in_the_file_are_counted_before_it_loads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Four cells in two rows: six objects for openpyxl to build.
    monkeypatch.setattr(sheets, "MAX_STORED_CELLS", 5)
    with pytest.raises(sheets.WorkbookTooLarge, match="more than 5 cells"):
        sheets.check_size(_workbook())
    monkeypatch.setattr(sheets, "MAX_STORED_CELLS", 6)
    sheets.check_size(_workbook())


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


def test_cells_are_counted_however_the_xml_spells_them(monkeypatch: pytest.MonkeyPatch) -> None:
    sheet = "xl/worksheets/sheet1.xml"
    spaced = _with_part(_workbook(), sheet, lambda xml: xml.replace(b"<c ", b"<c\n "))
    monkeypatch.setattr(sheets, "MAX_STORED_CELLS", 5)  # 4 cells and 2 rows
    with pytest.raises(sheets.WorkbookTooLarge):
        sheets.check_size(spaced)


def test_a_worksheet_is_found_whatever_its_name(monkeypatch: pytest.MonkeyPatch) -> None:
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(_workbook())) as source, zipfile.ZipFile(out, "w") as target:
        for info in source.infolist():
            name = info.filename.replace("sheet1.xml", "sheet1.XML")
            target.writestr(name, source.read(info).replace(b"sheet1.xml", b"sheet1.XML"))
    monkeypatch.setattr(sheets, "MAX_STORED_CELLS", 5)
    with pytest.raises(sheets.WorkbookTooLarge):
        sheets.check_size(out.getvalue())


def test_cell_references_outside_worksheets_are_not_counted() -> None:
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


def test_elements_the_scan_does_not_count_are_dropped_as_it_reads() -> None:
    sheet = "xl/worksheets/sheet1.xml"
    padded = _with_part(
        _workbook(),
        sheet,
        lambda xml: xml.replace(
            b"</worksheet>", b"<extLst>" + b"<x/>" * 200_000 + b"</extLst></worksheet>"
        ),
    )
    sheets.check_size(padded)  # nothing counted, and nothing kept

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
