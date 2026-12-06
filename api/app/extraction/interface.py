"""The interface every extraction provider implements (plan section 9a)."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

from openpyxl.workbook import Workbook
from pydantic import BaseModel, PrivateAttr

from app.enums import DocumentType
from app.extraction import sheets


class PageText(BaseModel):
    number: int  # PDF page, or the sheet's position in a workbook, from 1
    text: str


class StoredDocument(BaseModel):
    """A document as the workbench holds it: the unchanged file and its page text."""

    id: uuid.UUID
    filename: str
    content_type: str
    sha256: str
    data: bytes
    pages: list[PageText]
    _workbook: Workbook | None = PrivateAttr(default=None)

    @property
    def is_pdf(self) -> bool:
        return self.content_type == "application/pdf" or self.filename.lower().endswith(".pdf")

    @property
    def is_spreadsheet(self) -> bool:
        return self.filename.lower().endswith((".xlsx", ".xlsm"))

    def workbook(self) -> Workbook:
        """The file loaded as a workbook, once: the provider and the checks read the same
        one. A file that cannot be loaded raises `ValueError` each time it is asked for."""
        if self._workbook is None:
            self._workbook = sheets.open_workbook(self.data)
        return self._workbook


class ExtractedValue(BaseModel):
    field: str  # a path in the workbench schema, e.g. "claims[3].paid"
    value: Any
    page: int | None = None  # PDF page, or
    cell: str | None = None  # spreadsheet sheet and cell, "Sheet!B7"
    quote: str | None = None  # the text the value was read from
    confidence: float | None = None  # as reported by the provider


class ExtractionResult(BaseModel):
    provider: str  # name the function is registered under
    version: str
    values: list[ExtractedValue]


# A provider is simply a function with this signature.
Provider = Callable[[StoredDocument, DocumentType], ExtractionResult]


class ProviderUnavailable(Exception):
    """The provider cannot run right now, for example because no model is configured."""
