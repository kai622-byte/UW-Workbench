"""A person identifies an application. Values must be evidenced by the actual cleared file."""

import hashlib
from io import BytesIO
from uuid import uuid4

import pytest
from app.enums import DocumentType, ExtractionSlot
from app.extraction import registry, sheets
from app.extraction.interface import PageText, ProviderUnavailable, StoredDocument
from app.intake import checks
from openpyxl import Workbook

ROWS: list[tuple[str, ...]] = [
    ("Field", "Value"),
    ("insured.legal_name", "Acorn Relay"),
    ("insured.street", "23 Acorn Grove"),
    ("insured.city", "Boston"),
    ("insured.state", "MA"),
    ("insured.postal_code", "02108"),
    ("submission.effective_date", "2031-06-01"),
    ("submission.lines", "commercial_auto"),
]


def workbook(rows: list[tuple[str, ...]], extra: bool = False) -> StoredDocument:
    book = Workbook()
    sheet = book.create_sheet("Applicant", 0)
    if not extra:
        book.remove(book.worksheets[1])
    for row in rows:
        sheet.append(row)
    out = BytesIO()
    book.save(out)
    data = out.getvalue()
    return StoredDocument(
        id=uuid4(),
        filename="application.xlsx",
        content_type="application/octet-stream",
        data=data,
        sha256=hashlib.sha256(data).hexdigest(),
        pages=[PageText(number=1, text=sheets.sheet_text(sheet))],
    )


def test_cell_application_requires_verified_evidence() -> None:
    source = workbook(ROWS)
    read = registry.provider_named(ExtractionSlot.SUBMISSION_DOCUMENTS, "application-cells")
    result = read(source, DocumentType.APPLICATION)
    values, findings = checks.check_result(source, DocumentType.APPLICATION, result)
    assert not findings
    assert result.provider == "application-cells" and result.version == "1"
    assert len(values) == len(ROWS) - 1
    assert result.values[4].cell == "Applicant!B6"
    assert result.values[4].quote == "02108" and values[4].value == "02108"
    assert values[-1].value == ["commercial_auto"]
    with pytest.raises(ProviderUnavailable):
        read(source, DocumentType.VEHICLE_SCHEDULE)
    source.pages.append(PageText(number=2, text=""))
    with pytest.raises(ProviderUnavailable):
        read(source, DocumentType.APPLICATION)


@pytest.mark.parametrize(
    "rows,extra",
    [
        (ROWS[:-1], False),
        ([*ROWS, ROWS[2]], False),
        ([*ROWS, ("unknown.key", "25")], False),
        ([*ROWS, ("insured.employees", "")], False),
        ([*ROWS, ("insured.employees", "25", "extra")], False),
        (ROWS, True),
        ([*ROWS, ("insured.employees", "abc")], False),
        (ROWS[1:], False),
    ],
)
def test_no_partial_application(rows: list[tuple[str, ...]], extra: bool) -> None:
    read = registry.provider_named(ExtractionSlot.SUBMISSION_DOCUMENTS, "application-cells")
    with pytest.raises(ProviderUnavailable):
        read(workbook(rows, extra), DocumentType.APPLICATION)
