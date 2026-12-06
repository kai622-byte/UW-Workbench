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
    _loaded: tuple[Workbook, sheets.CellValues] | None = PrivateAttr(default=None)

    @property
    def is_pdf(self) -> bool:
        return self.content_type == "application/pdf" or self.filename.lower().endswith(".pdf")

    @property
    def is_spreadsheet(self) -> bool:
        return self.filename.lower().endswith((".xlsx", ".xlsm"))

    def _load(self) -> tuple[Workbook, sheets.CellValues]:
        """The file loaded once, with its cell values taken as loaded. Nothing is kept from
        a load that fails, so asking again fails again."""
        if self._loaded is None:
            workbook = sheets.open_workbook(self.data)
            self._loaded = (workbook, sheets.CellValues(workbook))
        return self._loaded

    def workbook(self) -> Workbook:
        """The file as a workbook, for a provider to read."""
        return self._load()[0]

    def cell_values(self) -> sheets.CellValues:
        """The cells as loaded, which nothing done to `workbook()` changes."""
        return self._load()[1]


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
