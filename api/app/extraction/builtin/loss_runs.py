"""Built-in provider for the loss-runs slot: one record per claim, from PDF or Excel."""

from __future__ import annotations

from app.enums import DocumentType
from app.extraction import builtin
from app.extraction.builtin.pdf import extract_pdf
from app.extraction.builtin.spreadsheet import extract_spreadsheet
from app.extraction.interface import ExtractionResult, StoredDocument


def extract(document: StoredDocument, kind: DocumentType) -> ExtractionResult:
    if kind != DocumentType.LOSS_RUN:
        raise ValueError(f"The loss-runs slot does not read {kind.value} documents")
    if document.is_pdf:
        values = extract_pdf(document, kind)
    elif document.is_spreadsheet:
        values = extract_spreadsheet(document, kind)
    else:
        raise ValueError(f"Cannot read {document.filename}: expected a PDF or an Excel workbook")
    return ExtractionResult(provider=builtin.NAME, version=builtin.version(), values=values)
