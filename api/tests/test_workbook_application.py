"""An application sent as an Excel workbook is read: the model says which cell holds each
field, and code reads the cell (plan section 9, "numbers are never retyped by a model")."""

from __future__ import annotations

import hashlib
import io
import uuid
from typing import Any

import pytest
from app import llm
from app.enums import DocumentType, Evidence
from app.extraction.builtin import submission_documents
from app.extraction.interface import PageText, StoredDocument
from app.intake import checks, text
from openpyxl import Workbook

CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _document() -> StoredDocument:
    workbook = Workbook()
    insured = workbook.worksheets[0]
    insured.title = "Insured"
    insured["A1"] = "Named insured"
    insured["C1"] = "Brackenridge Lamp Works, Inc"
    insured["A2"] = "FEIN"
    insured["C2"] = "00-4417302"
    payroll = workbook.create_sheet("WC Payroll")
    payroll.append(["Workers Compensation Payroll"])
    payroll.append(["State", "Class code", "Description", "Annual remuneration"])
    payroll.append(["CA", "L901", "Lamp assembly", 1250000.5])
    payroll.append(["CA", "L902", "Clerical", 310000])
    data = io.BytesIO()
    workbook.save(data)
    raw = data.getvalue()
    filename = "26-27 Renewal Workbook.XLSX"
    return StoredDocument(
        id=uuid.uuid4(),
        filename=filename,
        content_type=CONTENT_TYPE,
        sha256=hashlib.sha256(raw).hexdigest(),
        data=raw,
        pages=[
            PageText(number=n, text=t)
            for n, t in enumerate(text.extract_pages(filename, CONTENT_TYPE, raw), start=1)
        ],
    )


class _Locator:
    model = "locator"

    def __init__(self, cells: list[dict[str, str]]) -> None:
        self.cells = cells
        self.requests: list[dict[str, Any]] = []

    def structured(self, **request: Any) -> llm.Reply:
        self.requests.append(request)
        return llm.Reply(data={"cells": self.cells}, model=self.model)


def test_an_application_workbook_is_read_cell_by_cell(monkeypatch: pytest.MonkeyPatch) -> None:
    locator = _Locator(
        [
            {"field": "insured.legal_name", "sheet": "Insured", "cell": "C1"},
            {"field": "insured.tax_id", "sheet": "Insured", "cell": "C2"},
            {"field": "exposures[0].class_code", "sheet": "WC Payroll", "cell": "B3"},
            {"field": "exposures[0].amount", "sheet": "WC Payroll", "cell": "D3"},
            {"field": "exposures[1].amount", "sheet": "WC Payroll", "cell": "'WC Payroll'!D4"},
            # A value given once as a heading: the sheet's title, the column's caption.
            {"field": "exposures[0].line", "sheet": "WC Payroll", "cell": "A1"},
            {"field": "exposures[0].measure", "sheet": "WC Payroll", "cell": "D2"},
            # Only the missing sheet needs a finding.
            {"field": "insured.dba", "sheet": "Insured", "cell": "C9"},
            {"field": "insured.employees", "sheet": "Staff", "cell": "B2"},
            {"field": "insured.favourite_colour", "sheet": "Insured", "cell": "C1"},
        ]
    )
    monkeypatch.setattr(llm, "get_client", lambda: locator)
    document = _document()

    result = submission_documents.extract(document, DocumentType.APPLICATION)

    (request,) = locator.requests
    assert request["task"] == "spreadsheet.cells"
    listing = request["parts"][0].text
    assert "C1='Brackenridge Lamp Works, Inc'" in listing and "Sheet 'WC Payroll'" in listing
    read = {v.field: v for v in result.values}
    assert set(read) == {
        "insured.legal_name",
        "insured.tax_id",
        "insured.employees",
        "exposures[0].class_code",
        "exposures[0].amount",
        "exposures[1].amount",
        "exposures[0].line",
        "exposures[0].measure",
    }
    assert read["insured.legal_name"].value == "Brackenridge Lamp Works, Inc"
    assert read["exposures[0].amount"].value == "1250000.50"
    assert read["exposures[0].amount"].cell == "WC Payroll!D3"
    assert read["exposures[0].amount"].page == 2
    assert read["exposures[0].line"].value == "workers_compensation"
    assert read["exposures[0].measure"].value == "payroll"
    assert read["exposures[1].amount"].value == "310000"

    evidence = checks._Evidence(document)
    missing = read["insured.employees"]
    assert missing.value is None and missing.cell == "Staff!B2"
    assert {evidence.verify(v) for v in result.values if v is not missing} == {Evidence.VERIFIED}
    _, findings = checks.check_result(document, DocumentType.APPLICATION, result)
    assert any(f.code == "cell_not_read" and f.fields == ["insured.employees"] for f in findings)


def test_a_workbook_schedule_is_still_read_by_its_headings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    locator = _Locator([])
    monkeypatch.setattr(llm, "get_client", lambda: locator)
    submission_documents.extract(_document(), DocumentType.NAMED_INSURED_SCHEDULE)
    assert [r["task"] for r in locator.requests] == ["spreadsheet.map"]
