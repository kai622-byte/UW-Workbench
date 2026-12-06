"""A workbook table is read row by row from the headings the model maps: blank cells,
rows of different lengths, notes and short gaps are read as they always were."""

from __future__ import annotations

import io
import uuid
from datetime import datetime
from typing import Any

import pytest
from app import llm
from app.enums import DocumentType
from app.extraction.builtin.spreadsheet import extract_spreadsheet
from app.extraction.interface import StoredDocument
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
                        "header_row": 3,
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

    values = extract_spreadsheet(_loss_run(), DocumentType.LOSS_RUN)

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
