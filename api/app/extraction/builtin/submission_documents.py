"""Built-in provider for the submission-documents slot: application, statement of values,
the schedules of named insureds and of vehicles."""

from __future__ import annotations

from app.enums import DocumentType
from app.extraction import builtin
from app.extraction.builtin.pdf import extract_pdf
from app.extraction.builtin.spreadsheet import extract_cells, extract_spreadsheet
from app.extraction.interface import ExtractionResult, StoredDocument

KINDS = (
    DocumentType.APPLICATION,
    DocumentType.STATEMENT_OF_VALUES,
    DocumentType.NAMED_INSURED_SCHEDULE,
    DocumentType.VEHICLE_SCHEDULE,
)
# Kinds a workbook is read as a table of rows, with the headings mapped by the model. An
# application in a workbook is a form instead: the model says which cell holds each field.
SHEET_KINDS = (
    DocumentType.STATEMENT_OF_VALUES,
    DocumentType.NAMED_INSURED_SCHEDULE,
    DocumentType.VEHICLE_SCHEDULE,
)


def extract(document: StoredDocument, kind: DocumentType) -> ExtractionResult:
    if kind not in KINDS:
        raise ValueError(f"The submission-documents slot does not read {kind.value} documents")
    if document.is_pdf:
        values = extract_pdf(document, kind)
    elif document.is_spreadsheet and kind in SHEET_KINDS:
        values = extract_spreadsheet(document, kind)
    elif document.is_spreadsheet:
        values = extract_cells(document, kind)
    else:
        raise ValueError(f"Cannot read {document.filename}: expected a PDF or an Excel workbook")
    return ExtractionResult(provider=builtin.NAME, version=builtin.version(), values=values)
