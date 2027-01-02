"""Account for every source and part without exposing its text or parser diagnostics."""

from __future__ import annotations

import hashlib
import io
from typing import TYPE_CHECKING, Literal
from uuid import UUID
from zipfile import ZipFile

from openpyxl import load_workbook
from pydantic import BaseModel
from pypdf import PdfReader

from app.extraction import sheets
from app.intake import isolation
from app.intake.text import decoded, is_spreadsheet
from app.pdf_text import page_text

if TYPE_CHECKING:
    from app.models import Document

Status = Literal["read", "empty", "skipped", "failed", "unsupported", "partial", "truncated"]


class Portion(BaseModel):
    number: int | None
    status: Status
    cells: list[str] = []
    missing: int = 0
    through: int | None = None


class Coverage(BaseModel):
    source: UUID
    unit: Literal["page", "sheet", "file"]
    complete: bool
    portions: list[Portion]


def _fingerprint(words: str) -> str:
    return hashlib.sha256(words.encode()).hexdigest()


def inspect_source(name: str, media: str, raw: bytes) -> list[dict[str, object]]:
    """Only called inside the isolated reader. Even partially populated pages may omit material."""
    portions: list[dict[str, object]] = []
    remaining = isolation.MAX_TEXT

    def include(
        number: int, words: str, omitted: bool = False, cells: list[str] | None = None
    ) -> None:
        nonlocal remaining
        remaining -= len(words)
        state: Status = "read"
        if remaining < 0:
            state = "truncated"
        elif omitted or cells or "\x00" in words:
            state = "partial" if words.strip() else "skipped"
        elif not words.strip():
            state = "empty"
        portions.append(
            {
                "number": number,
                "status": state,
                "cells": (cells or [])[:10],
                "missing": len(cells or []),
                "digest": _fingerprint(words),
            }
        )

    def limited(number: int, count: int) -> bool:
        if number <= isolation.MAX_PAGES and remaining >= 0:
            return False
        portions.append({"number": number, "through": count, "status": "truncated"})
        return True

    if is_spreadsheet(name):
        book = sheets._load(raw)
        formulas = load_workbook(io.BytesIO(raw), data_only=False)
        with ZipFile(io.BytesIO(raw)) as archive:
            embedded = any(
                path.startswith(("xl/drawings/", "xl/embeddings/", "xl/media/", "xl/charts/"))
                or path.endswith("vbaProject.bin")
                for path in archive.namelist()
            )
        for pos, title in enumerate(formulas.sheetnames, 1):
            if limited(pos, len(formulas.sheetnames)):
                break
            if title not in {s.title for s in book.worksheets}:
                portions.append({"number": pos, "status": "skipped"})
                continue
            sheet = book[title]
            missing = [
                cell.coordinate
                for cell in formulas[title]._cells.values()
                if (cell.data_type == "f" and sheet[cell.coordinate].value is None)
                or cell.data_type == "e"
                or cell.comment is not None
            ]
            include(pos, sheets.sheet_text(sheet), embedded, missing)
    elif name.lower().endswith(".pdf") or media == "application/pdf" or raw.startswith(b"%PDF-"):
        if not raw.startswith(b"%PDF-"):
            raise ValueError
        pdf = PdfReader(io.BytesIO(raw), strict=True)
        for pos, page in enumerate(pdf.pages, 1):
            if limited(pos, len(pdf.pages)):
                break
            try:
                content = page.get_contents()
                # A non-empty text layer is no evidence that a scan, drawing,
                # annotation, form or embedded attachment has been transcribed.
                mixed = bool(
                    page.get("/Annots")
                    or next(iter(pdf.attachment_list), None)
                    or (
                        content is not None
                        and any(
                            op in (b"Do", b"INLINE IMAGE", b"sh") for _, op in content.operations
                        )
                    )
                )
                include(pos, page_text(page), mixed)
            except Exception:
                portions.append({"number": pos, "status": "failed"})
    elif media.startswith("text/") and not name.lower().endswith((".eml", ".msg")):
        include(1, decoded(raw), media not in ("text/plain", "text/csv"))
    else:
        return [{"number": None, "status": "unsupported"}]
    return portions or [{"number": None, "status": "empty"}]


def report(document: Document) -> Coverage:
    from app import storage

    name, media = document.filename, document.content_type
    try:
        raw = storage.verified(storage.get_store(), document.storage_key, document.sha256)
        items = isolation._invoke("coverage", raw, name, media)
    except Exception:
        items = [{"number": None, "status": "failed"}]
    stored = {p.page_number: _fingerprint(p.text) for p in document.pages}
    parts = []
    for item in items:
        expected = item.pop("digest", None)
        number = item["number"]
        actual = stored.pop(number, None)
        part = Portion.model_validate(item)
        if part.status == "read" and (not expected or expected != actual):
            part.status = "partial" if actual else "skipped"
        parts.append(part)
    if stored and all(p.status == "read" for p in parts):
        parts.extend(Portion(number=i, status="failed") for i in sorted(stored))
    return Coverage(
        source=document.id,
        unit="sheet"
        if is_spreadsheet(name)
        else "page"
        if name.lower().endswith(".pdf") or media == "application/pdf"
        else "file",
        complete=bool(
            parts and len(parts) == document.page_count and all(p.status == "read" for p in parts)
        ),
        portions=parts,
    )
