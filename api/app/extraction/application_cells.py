"""Applications that name the workbench fields explicitly, without a model or a mapping guess."""

from app.enums import DocumentType
from app.extraction import fields, sheets
from app.extraction.interface import (
    ExtractedValue,
    ExtractionResult,
    ProviderUnavailable,
    StoredDocument,
)

NAME = "application-cells"
REQUIRED = {
    "insured.legal_name",
    "insured.street",
    "insured.city",
    "insured.state",
    "insured.postal_code",
    "submission.lines",
    "submission.effective_date",
}
FORMAT = "Use one complete .xlsx application with Field and Value columns."


def extract(document: StoredDocument, kind: DocumentType) -> ExtractionResult:
    if (
        kind != DocumentType.APPLICATION
        or not document.filename.lower().endswith(".xlsx")
        or len(document.pages) != 1
        or document.pages[0].number != 1
    ):
        raise ProviderUnavailable(FORMAT)
    try:
        book = document.workbook()
    except ValueError:
        raise ProviderUnavailable(FORMAT) from None
    if len(book.sheetnames) != 1:
        raise ProviderUnavailable(FORMAT)
    sheet = book.worksheets[0]
    if sheet.max_column != 2 or sheets.sheet_text(sheet) != document.pages[0].text:
        raise ProviderUnavailable(FORMAT)
    rows = sheets.grid(sheet)
    if not rows or rows[0] != ["Field", "Value"]:
        raise ProviderUnavailable(FORMAT)

    values: dict[str, ExtractedValue] = {}
    for row, (field, raw) in enumerate(rows[1:], start=2):
        path = fields.parse_path(field, kind)
        if not path or path.index is not None or path.text != field or field in values:
            raise ProviderUnavailable(f"Check the field in row {row}. Each field must occur once.")
        try:
            fields.entered(path.spec, raw)
        except ValueError:
            raise ProviderUnavailable(f"Check the application value in row {row}.") from None
        values[field] = ExtractedValue(
            field=field, value=raw, cell=sheets.reference(sheet.title, 2, row), quote=raw
        )
    missing = REQUIRED.difference(values)
    if missing:
        raise ProviderUnavailable("Missing application fields: " + ", ".join(sorted(missing)))
    return ExtractionResult(provider=NAME, version="1", values=list(values.values()))
