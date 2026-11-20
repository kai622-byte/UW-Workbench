"""An appetite guide split into passages, by code alone (no model).

A passage is one statement of the guide with its place in it:

- **Excel.** Each sheet's table is found by its heading row. Columns whose headings name
  the class (segment, industry, SIC code, description, name) are row headings; every
  other column holds statements, so each of its cells is a passage, with the row's
  headings and its column's heading as context. A table with no statement columns (the
  SIC mapping, say) is a reference: it is shown to the model, not walked through. Text
  above a table and within its columns is a sentence; anything outside them (a legend)
  is a reference.
- **PDF.** Each line of text is a list item (it starts with a bullet or a number), a
  heading (short, with no closing punctuation) or part of a paragraph, which is split
  into sentences. A heading followed by another heading is a section; one followed by
  text heads the passages under it.

Passages keep the file's order. Each belongs to a group, the way the file groups them:
a row of a table, or the text under a heading. The walk-through goes one group at a time.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from typing import Any, Literal

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from app.enums import PassageKind
from app.extraction import sheets

SEPARATOR = " \u203a "  # a single right-pointing angle quotation mark

PDF_TYPE = "application/pdf"
XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# A heading that names the class a row is about, rather than a statement about it.
_ROW_HEADING = re.compile(r"segment|industry|class|\bsic\b|code|description|\bname\b", re.I)
_BULLET = re.compile(r"^(?:[-*\u2022\u2013\u00b7\u25aa\u25cf]|\(?[0-9]{1,2}[.)]|\(?[a-z][.)])\s+")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"“(])")


class Unreadable(ValueError):
    """The file cannot be split into passages, in words for the person who uploaded it."""


@dataclass
class Passage:
    kind: PassageKind
    text: str
    # The headings it sits under, outermost first; for a cell, the row's, then its column.
    path: list[str]
    page: int | None = None
    locator: str | None = None

    @property
    def context(self) -> str | None:
        return SEPARATOR.join(self.path) or None


@dataclass
class Split:
    kind: Literal["pdf", "xlsx"]
    pages: int
    passages: list[Passage] = field(default_factory=list)
    # What the model is shown beside the passages: reference tables, legends, titles.
    references: list[str] = field(default_factory=list)


def group_of(kind: PassageKind | str, context: str | None) -> str:
    """The group a passage is walked through in: a cell's row, or a passage's heading."""
    if not context:
        return ""
    if PassageKind(kind) == PassageKind.TABLE_CELL:
        return context.rsplit(SEPARATOR, 1)[0] if SEPARATOR in context else ""
    return context


def column_of(kind: PassageKind | str, context: str | None) -> str | None:
    """A cell's column heading."""
    if PassageKind(kind) != PassageKind.TABLE_CELL or not context:
        return None
    return context.rsplit(SEPARATOR, 1)[-1]


def file_kind(filename: str, content_type: str | None, data: bytes) -> Literal["pdf", "xlsx"]:
    if data[:5] == b"%PDF-":
        return "pdf"
    if data[:2] == b"PK" and (
        filename.lower().endswith((".xlsx", ".xlsm")) or content_type == XLSX_TYPE
    ):
        return "xlsx"
    raise Unreadable("Upload the appetite guide as a PDF or an Excel workbook (.xlsx)")


def split(filename: str, content_type: str | None, data: bytes) -> Split:
    """The file's passages in order. Raises `Unreadable`."""
    kind = file_kind(filename, content_type, data)
    result = _split_pdf(data) if kind == "pdf" else _split_xlsx(data)
    if not result.passages:
        raise Unreadable(
            "No statements were found in the file"
            + (" (a scanned PDF has no text to read)" if kind == "pdf" else "")
        )
    return result


# -- Excel --------------------------------------------------------------------------------


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return " ".join(str(value).split())


def _split_xlsx(data: bytes) -> Split:
    try:
        sheets.check_unpacked_size(data)
        workbook = load_workbook(io.BytesIO(data), data_only=True)
        sheets.check_dimensions(workbook)
    except Exception:  # openpyxl raises many kinds for a file that is not a workbook
        raise Unreadable("The file is not an Excel workbook that can be read") from None
    result = Split("xlsx", pages=len(workbook.worksheets))
    for number, sheet in enumerate(workbook.worksheets, start=1):
        if sheet.sheet_state != "visible":
            continue
        _sheet(sheet, number, result)
    return result


def _sheet(sheet: Any, number: int, result: Split) -> None:
    # Formulas without a saved value read as empty: the file says nothing there.
    cells: dict[tuple[int, int], str] = {}
    for row in sheet.iter_rows():
        for cell in row:
            text = _text(cell.value)
            if text and not (isinstance(cell.value, str) and cell.value.startswith("=")):
                cells[(cell.row, cell.column)] = text
    if not cells:
        return
    rows = sorted({r for r, _ in cells})
    header_row = next(
        (r for r in rows if sum(1 for (rr, _) in cells if rr == r) >= 3 and r != rows[-1]), None
    )
    if header_row is None:
        for r in rows:
            for c in sorted(c for (rr, c) in cells if rr == r):
                result.references.append(
                    f"{sheet.title}!{get_column_letter(c)}{r}: {cells[(r, c)]}"
                )
        return

    headings = {c: t for (r, c), t in cells.items() if r == header_row}
    first, last = min(headings), max(headings)
    keys = [c for c in sorted(headings) if _ROW_HEADING.search(headings[c])]
    values = [c for c in sorted(headings) if c not in keys]

    # Above the table: its title, then sentences; beside it (a legend), references.
    title_taken = False
    for r in (r for r in rows if r < header_row):
        for c in sorted(c for (rr, c) in cells if rr == r):
            text = cells[(r, c)]
            where = f"{sheet.title}!{get_column_letter(c)}{r}"
            if not (first <= c <= last):
                result.references.append(f"{where} (beside the table): {text}")
            elif not title_taken:
                title_taken = True
                result.references.append(f"{where} (title of sheet {sheet.title!r}): {text}")
            else:
                for sentence in _sentences(text):
                    result.passages.append(
                        Passage(PassageKind.SENTENCE, sentence, [sheet.title], number, where)
                    )

    if not values:
        # A reference table: every row as written, for the model to read.
        result.references.append(
            f"Table on sheet {sheet.title!r} (row {header_row} holds its headings): "
            + " | ".join(headings[c] for c in sorted(headings))
        )
        for r in (r for r in rows if r > header_row):
            row = [f"{headings[c]}: {cells[(r, c)]}" for c in sorted(headings) if (r, c) in cells]
            if row:
                result.references.append(f"{sheet.title} row {r}: " + "; ".join(row))
        return

    carried: dict[int, str] = {}
    for r in (r for r in rows if r > header_row):
        own = {c: cells[(r, c)] for c in keys if (r, c) in cells}
        statements = [c for c in values if (r, c) in cells]
        if not own and not statements:
            continue
        if own:
            # A blank heading cell repeats the one above it, as a merged cell would.
            first_own = min(own)
            for c in keys:
                if c in own:
                    carried[c] = own[c]
                elif c < first_own and c in carried:
                    own[c] = carried[c]
                else:
                    carried.pop(c, None)
        path = [own[c] for c in keys if c in own]
        for c in statements:
            result.passages.append(
                Passage(
                    PassageKind.TABLE_CELL,
                    cells[(r, c)],
                    [*path, headings[c]],
                    number,
                    f"{sheet.title}!{get_column_letter(c)}{r}",
                )
            )
    # Cells beside the table's columns, below its heading row (notes, a legend).
    for (r, c), text in sorted(cells.items()):
        if r > header_row and not (first <= c <= last):
            result.references.append(
                f"{sheet.title}!{get_column_letter(c)}{r} (beside the table): {text}"
            )


# -- PDF ----------------------------------------------------------------------------------


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_END.split(" ".join(text.split())) if s.strip()]


def _is_heading(line: str) -> bool:
    return (
        len(line) <= 120
        and len(line.split()) <= 14
        and not line.rstrip().endswith((".", "!", "?", ":", ";", ","))
    )


def _split_pdf(data: bytes) -> Split:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
        pages = [(page.extract_text() or "") for page in reader.pages]
    except (PdfReadError, ValueError, KeyError):
        raise Unreadable("The PDF could not be read") from None
    result = Split("pdf", pages=len(pages))

    # Every line with its page, classified.
    lines: list[tuple[int, str, str]] = []  # page, kind, text
    for number, text in enumerate(pages, start=1):
        for raw in text.splitlines():
            line = " ".join(raw.split())
            if not line:
                continue
            bullet = _BULLET.match(line)
            if bullet:
                lines.append((number, "item", line[bullet.end() :].strip()))
            elif _is_heading(line):
                lines.append((number, "heading", line))
            else:
                lines.append((number, "text", line))

    # Join a wrapped line to what it continues: lower case after an item or a paragraph.
    joined: list[tuple[int, str, str]] = []
    for page, kind, text in lines:
        if (
            joined
            and joined[-1][1] in ("item", "text")
            and kind in ("text", "heading")
            and text[:1].islower()
        ):
            before = joined[-1]
            joined[-1] = (before[0], before[1], f"{before[2]} {text}")
        elif joined and joined[-1][1] == "text" and kind == "text":
            before = joined[-1]
            joined[-1] = (before[0], "text", f"{before[2]} {text}")
        else:
            joined.append((page, kind, text))

    section: str | None = None
    heading: str | None = None
    for index, (page, kind, text) in enumerate(joined):
        if kind == "heading":
            following = joined[index + 1][1] if index + 1 < len(joined) else None
            if following == "heading":
                section, heading = text, None
            else:
                heading = text
            continue
        path = [p for p in (section, heading) if p]
        if kind == "item":
            result.passages.append(Passage(PassageKind.LIST_ITEM, text, path, page, f"Page {page}"))
        else:
            for sentence in _sentences(text):
                result.passages.append(
                    Passage(PassageKind.SENTENCE, sentence, path, page, f"Page {page}")
                )
    return result
