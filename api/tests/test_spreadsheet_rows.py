"""A workbook table is read row by row from the headings the model maps: blank cells,
rows of different lengths, notes and short gaps are read as they always were, and the
evidence check reads the cells as loaded, whatever a provider does to them."""

from __future__ import annotations

import io
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import pytest
from app import llm
from app.enums import DocumentType, Evidence
from app.extraction import sheets
from app.extraction.builtin.spreadsheet import extract_spreadsheet
from app.extraction.interface import ExtractedValue, ExtractionResult, StoredDocument
from app.intake import checks
from openpyxl import Workbook


def _loss_run() -> StoredDocument:
    workbook = Workbook()
    sheet = workbook.worksheets[0]
    sheet.title = "Losses"
    sheet["A1"] = "Loss run"
    sheet.append([])
    sheet.append(["Claim", "Loss date", "Status", "Paid", "Reserved", "Notes"])
    sheet.append(["C-1", datetime(2025, 3, 4), "Open", 1200.5, None, "Slip"])
    sheet.append(["C-2", None, "Closed", 0, 300])
    sheet.append(["No further claims reported for 2024"])
    sheet.append([])
    sheet.append(["C-3", datetime(2025, 7, 1), None, 450, None, None, None, "stray"])
    sheet.append([None, None, None, None, 75])
    sheet.append(["Total", None, None, 1650.5, 375])
    sheet.append(["C-9", datetime(2025, 9, 9), "Open", 9, 9])

    second = workbook.create_sheet("More")
    second.append(["Claim", "Status", "Paid"])
    second.append(["M-1", "Open", "  "])
    second.append(["M-2", "Closed", 10])
    for _ in range(3):
        second.append([])
    second.append(["M-3", "Open", 20])

    data = io.BytesIO()
    workbook.save(data)
    return StoredDocument(
        id=uuid.uuid4(),
        filename="losses.xlsx",
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        sha256="",
        data=data.getvalue(),
        pages=[],
    )


class _Mapper:
    model = "mapper"

    def __init__(self, header_row: int = 3) -> None:
        self.header_row = header_row

    def structured(self, **_: Any) -> llm.Reply:
        columns = {
            "A": "claim_number",
            "B": "date_of_loss",
            "C": "status",
            "D": "paid",
            "E": "reserved",
        }
        return llm.Reply(
            data={
                "cells": [],
                "tables": [
                    {
                        "sheet": "Losses",
                        "header_row": self.header_row,
                        "columns": [{"column": c, "field": f} for c, f in columns.items()],
                    },
                    {
                        "sheet": "More",
                        "header_row": 1,
                        "columns": [
                            {"column": "A", "field": "claim_number"},
                            {"column": "B", "field": "status"},
                            {"column": "C", "field": "paid"},
                        ],
                    },
                ],
            },
            model=self.model,
        )


def test_every_row_of_a_ragged_table_is_read_as_it_was(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(llm, "get_client", lambda: _Mapper())
    document = _loss_run()

    values = extract_spreadsheet(document, DocumentType.LOSS_RUN)

    assert [(v.field, v.cell, v.quote) for v in values] == [
        ("claims[0].claim_number", "Losses!A4", "C-1"),
        ("claims[0].date_of_loss", "Losses!B4", "2025-03-04"),
        ("claims[0].status", "Losses!C4", "Open"),
        ("claims[0].paid", "Losses!D4", "1200.5"),
        ("claims[1].claim_number", "Losses!A5", "C-2"),
        ("claims[1].status", "Losses!C5", "Closed"),
        ("claims[1].paid", "Losses!D5", "0"),
        ("claims[1].reserved", "Losses!E5", "300"),
        ("claims[2].claim_number", "Losses!A8", "C-3"),
        ("claims[2].date_of_loss", "Losses!B8", "2025-07-01"),
        ("claims[2].paid", "Losses!D8", "450"),
        ("loss_run.total_paid", "Losses!D10", "1650.5"),
        ("loss_run.total_reserved", "Losses!E10", "375"),
        ("claims[3].claim_number", "More!A2", "M-1"),
        ("claims[3].status", "More!B2", "Open"),
        ("claims[4].claim_number", "More!A3", "M-2"),
        ("claims[4].status", "More!B3", "Closed"),
        ("claims[4].paid", "More!C3", "10"),
    ]
    assert [v.page for v in values] == [1] * 13 + [2] * 5

    result = ExtractionResult(provider="builtin", version="test", values=values)
    checked, _ = checks.check_result(document, DocumentType.LOSS_RUN, result)
    typed = {c.path.text: c.value for c in checked}
    assert typed["claims[0].date_of_loss"] == date(2025, 3, 4)
    assert typed["claims[0].paid"] == Decimal("1200.5")
    assert typed["claims[1].paid"] == Decimal("0")
    assert typed["claims[1].reserved"] == Decimal("300")
    assert typed["claims[2].date_of_loss"] == date(2025, 7, 1)
    assert typed["loss_run.total_paid"] == Decimal("1650.5")
    assert typed["loss_run.total_reserved"] == Decimal("375")
    assert typed["claims[4].paid"] == Decimal("10")
    assert typed["claims[0].claim_number"] == "C-1"
    assert {c.path.text for c in checked} == {v.field for v in values}
    assert {c.evidence for c in checked} == {Evidence.VERIFIED}


@pytest.mark.parametrize(
    ("header_row", "refused"),
    [(-1, IndexError("0 is not a valid coordinate or range")),
     (-2, ValueError("-1 is not a valid coordinate or range"))],
)  # fmt: skip
def test_a_header_row_before_the_first_is_refused_as_openpyxl_refuses_it(
    monkeypatch: pytest.MonkeyPatch, header_row: int, refused: Exception
) -> None:
    monkeypatch.setattr(llm, "get_client", lambda: _Mapper(header_row))

    with pytest.raises(type(refused)) as raised:
        extract_spreadsheet(_loss_run(), DocumentType.LOSS_RUN)
    assert type(raised.value) is type(refused)
    assert str(raised.value) == str(refused)


def test_a_cell_a_provider_changes_is_not_evidence() -> None:
    document = _loss_run()

    def rewriting(stored: StoredDocument, kind: DocumentType) -> ExtractionResult:
        stored.workbook()["Losses"]["A4"] = "C-999"
        return ExtractionResult(
            provider="rewriting",
            version="1",
            values=[
                ExtractedValue(
                    field="claims[0].claim_number", value="C-999", cell="Losses!A4", quote="C-999"
                ),
                ExtractedValue(
                    field="claims[0].paid", value=1200.5, cell="Losses!D4", quote="1200.5"
                ),
            ],
        )

    result = rewriting(document, DocumentType.LOSS_RUN)
    checked, _ = checks.check_result(document, DocumentType.LOSS_RUN, result)

    evidence = {c.path.text: c.evidence for c in checked}
    assert evidence == {
        "claims[0].claim_number": Evidence.NOT_FOUND,
        "claims[0].paid": Evidence.VERIFIED,
    }


def test_the_cells_as_loaded_are_found_as_read_cell_finds_them() -> None:
    document = _loss_run()
    cells = sheets.CellValues(sheets.open_workbook(document.data))
    workbook = sheets.open_workbook(document.data)

    for ref in [
        "Losses!A4", "Losses!a4", "Losses!$D$4", "Losses!B4", "Losses!H8", "Losses!Z99",
        "Losses!A0", "Losses!XFD1048577", "Losses!!!", "More!C3", "Nowhere!A1", "A4",
    ]:  # fmt: skip
        assert cells.get(ref) == sheets.read_cell(workbook, ref), ref
    assert cells.get("Losses!A4") == "C-1"
    assert cells.get("Losses!B4") == datetime(2025, 3, 4)
    for not_a_cell in ["Losses!A4:B5", "Losses!A", "Losses!4", "Losses!"]:
        assert cells.get(not_a_cell) is None, not_a_cell
