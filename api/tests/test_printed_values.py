"""What a document prints and what is stored: marks, numbers with a unit, lines and cells.

A mark that says nothing leaves its field missing, a number is compared whole with the text
it was read from, and one part that cannot be read does not take the others with it.
"""

from __future__ import annotations

import base64
import io
import json
import re
import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from app import llm
from app.enums import DocumentType, Evidence
from app.extraction import fields, sheets
from app.extraction.builtin import submission_documents
from app.extraction.interface import ExtractedValue, ExtractionResult, PageText, StoredDocument
from app.intake import checks
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy.orm import Session
from test_ingestion import _post, _small, _submission
from test_ingestion import key as key
from uw_synth import Dataset
from uw_synth.deliver import PRODUCT

ROOT = Path(__file__).resolve().parents[2]
FIELDS = {
    "yes or no": fields.BUILDINGS.field("sprinklered"),
    "number": fields.BUILDINGS.field("building_value"),
    "whole number": fields.BUILDINGS.field("year_built"),
    "date": fields.SUBMISSION.field("effective_date"),
    "choice": fields.BUILDINGS.field("construction_type"),
    "lines": fields.SUBMISSION.field("lines"),
}


def _spec(kind: str) -> fields.FieldSpec:
    spec = FIELDS[kind]
    assert spec is not None
    return spec


def _checked(kind: DocumentType, *values: ExtractedValue) -> Any:
    """The values as a page that holds every quote gives them, checked."""
    page = PageText(number=1, text="\n".join(v.quote or "" for v in values))
    document = StoredDocument(
        id=uuid.uuid4(),
        filename="winter.pdf",
        content_type="application/pdf",
        sha256="",
        data=b"",
        pages=[page],
    )
    result = ExtractionResult(provider="test", version="0", values=list(values))
    checked, findings = checks.check_result(document, kind, result)
    return {v.path.text: v for v in checked}, findings


# -- a mark in place of a value ----------------------------------------------------


@pytest.mark.parametrize("mark", ["-", "\u2013", "\u2014", "?", "/", "...", "\u2610", "\u2717"])
@pytest.mark.parametrize("kind", FIELDS)
def test_a_mark_that_says_nothing_leaves_the_field_missing(kind: str, mark: str) -> None:
    with pytest.raises(ValueError):
        fields.coerce(_spec(kind), mark)


@pytest.mark.parametrize(
    "tick", ["\u2713", "\u2714", "\u2714\ufe0f", "\u2611", "\u2612", " \u2713 "]
)
def test_a_tick_is_yes(tick: str) -> None:
    assert fields.coerce(_spec("yes or no"), tick) is True


def test_the_words_for_yes_and_no_read_as_before() -> None:
    read = {
        word: fields.coerce(_spec("yes or no"), word) for word in ("Yes", "x", "1", "No", "N", "0")
    }
    assert read == {"Yes": True, "x": True, "1": True, "No": False, "N": False, "0": False}


def test_a_dash_in_a_yes_no_field_is_said_on_its_document() -> None:
    values, findings = _checked(
        DocumentType.STATEMENT_OF_VALUES,
        ExtractedValue(field="buildings[0].sprinklered", value="-", quote="-", page=1),
        ExtractedValue(field="buildings[0].year_built", value="1990", quote="1990", page=1),
    )
    assert set(values) == {"buildings[0].year_built"}
    said = next(f for f in findings if f.fields == ["buildings[0].sprinklered"])
    assert (said.code, said.severity) == ("invalid_value", "error")


def test_one_mark_in_a_column_is_one_line_however_many_rows_print_it() -> None:
    def cell(row: int, name: str, value: str) -> ExtractedValue:
        return ExtractedValue(field=f"buildings[{row}].{name}", value=value, quote=value, page=1)

    values, findings = _checked(
        DocumentType.STATEMENT_OF_VALUES,
        *(cell(row, "sprinklered", "-") for row in range(12)),
        cell(12, "sprinklered", "?"),
        *(cell(row, "year_built", "-") for row in range(2)),
        cell(12, "year_built", "1990"),
    )
    assert set(values) == {"buildings[12].year_built"}
    assert [f.message for f in findings if f.code == "invalid_value"] == [
        "buildings.sprinklered: '-' says neither yes nor no, so it is unknown for 12 buildings",
        "buildings[12].sprinklered: '?' is not a valid sprinklered (not yes or no: '?')",
        "buildings.year_built: '-' is not a valid year built, so it is unknown for 2 buildings",
    ]
    dashes = next(f for f in findings if f.code == "invalid_value")
    assert dashes.fields == [f"buildings[{row}].sprinklered" for row in range(12)]


@pytest.mark.parametrize(
    ("field", "value", "words"),
    [("sprinklered", False, "answer"), ("construction_type", "frame", "choice")],
)
def test_an_answer_that_rests_on_a_dash_alone_is_doubted(
    field: str, value: Any, words: str
) -> None:
    path = f"buildings[0].{field}"
    values, _ = _checked(
        DocumentType.STATEMENT_OF_VALUES,
        ExtractedValue(field=path, value=value, quote="\u2014", page=1, confidence=0.95),
    )
    assert values[path].confidence == checks.UNFOUND_CONFIDENCE
    assert values[path].flags == [f"The quoted text '\u2014' does not show this {words}"]


def test_a_line_needs_more_than_a_mark_but_text_is_kept_as_printed() -> None:
    values, _ = _checked(
        DocumentType.APPLICATION,
        ExtractedValue(field="submission.lines", value="GL", quote="-", page=1),
        ExtractedValue(field="insured.legal_name", value="-", quote="-", page=1),
    )
    assert values["submission.lines"].flags == ["The quoted text '-' does not show this line"]
    assert values["insured.legal_name"].value == "-"
    assert not values["insured.legal_name"].flags


def test_the_tick_is_evidence_for_an_answer() -> None:
    values, _ = _checked(
        DocumentType.STATEMENT_OF_VALUES,
        ExtractedValue(field="buildings[0].sprinklered", value=True, quote="✓", page=1),
    )
    assert not values["buildings[0].sprinklered"].flags


# -- the cell a reading points at --------------------------------------------------


def _form(merged: bool) -> StoredDocument:
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.title = "Application"
    for row in (
        ["Named insured", None, "Alder Fabrication LLC"],
        ["Effective", None, date(2027, 2, 1)],
        ["Prior carriers", None, "One", "Two"],
    ):
        sheet.append(row)
    if merged:
        sheet.merge_cells("C1:E1")
    out = io.BytesIO()
    book.save(out)
    loaded = sheets.open_workbook(out.getvalue())
    return StoredDocument(
        id=uuid.uuid4(),
        filename="winter.xlsx",
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        sha256="",
        data=out.getvalue(),
        pages=[PageText(number=1, text=sheets.sheet_text(loaded.worksheets[0]))],
    )


def _pointed_at(
    monkeypatch: pytest.MonkeyPatch, kind: DocumentType, cells: list[dict[str, str]], merged: bool
) -> Any:
    class _Reader:
        model = "stub"

        def structured(self, **_: Any) -> llm.Reply:
            return llm.Reply(data={"cells": cells, "tables": []}, model="stub")

    monkeypatch.setattr(llm, "get_client", _Reader)
    document = _form(merged)
    result = submission_documents.extract(document, kind)
    values, findings = checks.check_result(document, kind, result)
    return {v.path.text: v for v in values}, findings


@pytest.mark.parametrize("address", ["C1:E1", "C1:D1", "Application!C1:E1", "B1:C1", "$C$1"])
@pytest.mark.parametrize("merged", [True, False])
def test_a_merged_cell_is_read(monkeypatch: pytest.MonkeyPatch, address: str, merged: bool) -> None:
    values, findings = _pointed_at(
        monkeypatch,
        DocumentType.APPLICATION,
        [{"field": "insured.legal_name", "sheet": "Application", "cell": address}],
        merged,
    )
    read = values["insured.legal_name"]
    assert (read.value, read.raw.cell) == ("Alder Fabrication LLC", "Application!C1")
    assert (read.evidence, findings) == (Evidence.VERIFIED, [])


@pytest.mark.parametrize(
    ("sheet", "address"),
    [
        ("Application", "C3:D3"),
        ("Application", "C"),
        ("Application", "C:C"),
        ("Application", "3"),
        ("Application", ""),
        ("Application", "A0"),
        ("Application", "see note"),
        ("Staff", "B2"),
    ],
)
def test_a_place_that_is_not_one_cell_is_named_and_the_other_values_stay(
    monkeypatch: pytest.MonkeyPatch, sheet: str, address: str
) -> None:
    values, findings = _pointed_at(
        monkeypatch,
        DocumentType.APPLICATION,
        [
            {"field": "insured.dba", "sheet": sheet, "cell": address},
            {"field": "submission.effective_date", "sheet": "Application", "cell": "C2"},
        ],
        merged=False,
    )
    assert {name: v.value for name, v in values.items()} == {
        "submission.effective_date": date(2027, 2, 1)
    }
    (said,) = findings
    assert (said.code, said.severity, said.fields) == ("cell_not_read", "error", ["insured.dba"])
    assert said.message == (
        f"insured.dba: not read, because the place the reader gave, '{sheet}!{address}', is not "
        "one cell: look it up in the file"
    )


def test_a_schedule_s_own_cells_are_read_the_same_way(monkeypatch: pytest.MonkeyPatch) -> None:
    """The reader of a statement of values looks its single cells up as a form's are."""
    cells = [
        {"field": "sov.insured_name", "sheet": "Application", "cell": "C3:D3"},
        {"field": "sov.total_insured_value", "sheet": "Application", "cell": "B:B"},
    ]
    values, findings = _pointed_at(monkeypatch, DocumentType.STATEMENT_OF_VALUES, cells, False)
    assert values == {}
    assert sum(f.code == "cell_not_read" for f in findings) == 2


def test_an_empty_cell_is_passed_over(monkeypatch: pytest.MonkeyPatch) -> None:
    values, findings = _pointed_at(
        monkeypatch,
        DocumentType.APPLICATION,
        [
            {"field": "insured.dba", "sheet": "Application", "cell": "F9"},
            {"field": "insured.legal_name", "sheet": "Application", "cell": "C1"},
        ],
        merged=False,
    )
    assert set(values) == {"insured.legal_name"} and findings == []


@pytest.mark.parametrize(
    ("path", "label"),
    [("submission.effective_date", "effective date"), ("submission.lines", "lines requested")],
)
def test_an_empty_delivered_value_with_a_cell_is_named_on_the_submission(
    client: TestClient, db: Session, key: str, dataset: Dataset, path: str, label: str
) -> None:
    book = _form(merged=False)
    body = _small(
        "empty-date",
        dataset.brokers[0].producers[0].email,
        [
            {"path": "insured.legal_name", "value": "Alder Fabrication LLC"},
            {
                "path": path,
                "value": None,
                "evidence": {"document": book.filename, "cell": "Application!C2", "quote": ""},
            },
        ],
    )
    body["documents"] = [
        {
            "name": book.filename,
            "content_type": book.content_type,
            "content_base64": base64.b64encode(book.data).decode(),
        }
    ]
    out = _post(client, key, body).json()
    message = f"{path}: None is not a valid {label} (empty)"
    (problem,) = [f for f in out["findings"] if f["severity"] == "error"]
    assert (problem["code"], problem["message"]) == ("invalid_value", message)
    (note,) = [a for a in _submission(db, out).attention if a["code"] == "delivery_unreadable"]
    assert note["fields"] == [path]
    assert note["message"] == f"{PRODUCT} 2.1 delivered something that was not stored: {message}"


@pytest.mark.parametrize(
    ("group", "field", "plural"),
    [
        ("vehicle_list", "model_year", "vehicles"),
        ("underlying", "limit_each", "underlying policies"),
    ],
)
def test_one_mark_in_a_delivered_column_names_the_rows(
    client: TestClient, key: str, dataset: Dataset, group: str, field: str, plural: str
) -> None:
    paths = [f"{group}[{i}].{field}" for i in range(2)]
    body = _small(
        "two-marks",
        dataset.brokers[0].producers[0].email,
        [
            {"path": "insured.legal_name", "value": "Alder Fabrication LLC"},
            *({"path": path, "value": "-"} for path in paths),
        ],
    )
    out = _post(client, key, body).json()
    (problem,) = [f for f in out["findings"] if f["code"] == "invalid_value"]
    assert problem["fields"] == paths
    assert problem["message"].endswith(f"unknown for 2 {plural}")


# -- the lines asked for -----------------------------------------------------------

GL, AUTO, WC, XS, PROPERTY = (
    "general_liability",
    "commercial_auto",
    "workers_compensation",
    "excess",
    "property",
)


@pytest.mark.parametrize(
    ("printed", "lines"),
    [
        ("GL & WC", {GL, WC}),
        ("GL / Auto / WC", {GL, AUTO, WC}),
        ("GL + Umbrella", {GL, XS}),
        ("General Liability\nWorkers' Compensation", {GL, WC}),
        ("Workers\u2019 Compensation & Employers\u2019 Liability, GL", {GL, WC}),
        ("Worker's Comp / EL", {WC}),
        ("Property And Business Auto", {PROPERTY, AUTO}),
        ("Umbrella/Excess", {XS}),
        ("Workers Comp (EL), Excess (Umbrella)", {WC, XS}),
        ("General Liability, Commercial Auto and Property", {GL, AUTO, PROPERTY}),
        ([GL, "Workers Comp & Auto"], {GL, WC, AUTO}),
        (["workers_compensation_and_employers_liability"], {WC}),
    ],
)
def test_lines_are_read_however_they_are_joined(printed: Any, lines: set[str]) -> None:
    assert set(fields.coerce(_spec("lines"), printed)) == lines
    values, findings = _checked(
        DocumentType.APPLICATION,
        ExtractedValue(field="submission.lines", value=printed, quote=str(printed), page=1),
    )
    assert set(values["submission.lines"].value) == lines and findings == []


@pytest.mark.parametrize(
    ("printed", "lines"),
    [
        ("W/C + G/L", [GL, WC]),
        ("Work Comp", [WC]),
        ("Auto Liability", [AUTO]),
        ("Commercial Umbrella", [XS]),
        ("Workers\u2019 Compensation & E.L.", [WC]),
        (["Workers' Comp", "Employers' Liability"], [WC]),
        (["W/C", "E.L.", "Auto Liability"], [AUTO, WC]),
    ],
)
def test_a_delivery_keeps_the_lines_brokers_ask_for(
    client: TestClient,
    db: Session,
    key: str,
    dataset: Dataset,
    printed: str | list[str],
    lines: list[str],
) -> None:
    body = _small(
        "requested-lines",
        dataset.brokers[0].producers[0].email,
        [
            {"path": "insured.legal_name", "value": "Alder Fabrication LLC"},
            {"path": "submission.lines", "value": printed},
        ],
    )
    out = _post(client, key, body).json()
    assert [f for f in out["findings"] if f["code"] != "unevidenced"] == []
    assert _submission(db, out).lines == lines


def test_a_line_we_do_not_take_leaves_the_others_and_is_named() -> None:
    values, findings = _checked(
        DocumentType.APPLICATION,
        ExtractedValue(field="submission.lines", value="GL, Inland Marine, WC", quote="GL", page=1),
    )
    assert values["submission.lines"].value == [GL, WC]
    said = next(f for f in findings if f.code == "line_not_written")
    assert said.message == (
        "submission.lines: the workbench has no line for 'Inland Marine'; the other lines were read"
    )
    assert said.message in values["submission.lines"].flags
    # A person who types it is told, and nothing is stored in part.
    with pytest.raises(ValueError, match="Inland Marine"):
        fields.entered(_spec("lines"), "GL, Inland Marine")


def test_lines_in_brackets_are_read() -> None:
    values, findings = _checked(
        DocumentType.APPLICATION,
        ExtractedValue(
            field="submission.lines", value="Package (GL/Prop), WC", quote="GL/Prop", page=1
        ),
    )
    assert set(values["submission.lines"].value) == {GL, PROPERTY, WC}
    assert any(f.code == "line_not_written" and "'Package'" in f.message for f in findings)


def test_an_answer_that_names_no_line_we_take_is_refused() -> None:
    values, findings = _checked(
        DocumentType.APPLICATION,
        ExtractedValue(
            field="submission.lines", value="Inland Marine", quote="Inland Marine", page=1
        ),
    )
    assert not values and "invalid_value" in {f.code for f in findings}


@pytest.mark.parametrize("printed", ["Worker's Comp", "Workers Compensation & Employers Liability"])
def test_a_loss_run_s_line_is_read_with_an_apostrophe(printed: str) -> None:
    spec = fields.CLAIMS.field("line") or fields.LOSS_PERIODS.field("line")
    assert spec is not None
    assert fields.coerce(spec, printed) == WC


# -- a number and the text it was read from ----------------------------------------


@pytest.mark.parametrize(
    ("quote", "value"),
    [
        ("12,000sf", "12000"),
        ("12,000 sf", "12000"),
        ("4,500lbs", "4500"),
        ("$1,250,000.00USD", "1250000"),
        ("12,000m2", "12000"),
        ("$1.2B", "1200000000"),
        ("$1.2 billion", "1200000000"),
        ("$1.2bn", "1200000000"),
        ("2.5M", "2500000"),
        ("2.5 MM", "2500000"),
        ("$5mil", "5000000"),
        ("$5mill", "5000000"),
        ("$1M/$2M", "2000000"),
        ("250k", "250000"),
        ("15%", "0.15"),
    ],
)
def test_a_number_is_shown_by_its_own_text_whatever_is_printed_against_it(
    quote: str, value: str
) -> None:
    assert checks._quote_shows("money", Decimal(value), quote) is True


@pytest.mark.parametrize(
    ("quote", "wrong"),
    [
        ("12,000sf", "1200"),
        ("4,500lbs", "450"),
        ("$1.2B", "1.2"),
        ("$1.2B", "1200000"),
        ("2.5M", "2.5"),
        ("$5mil", "5"),
        ("$5mill", "5"),
        ("Building 2 B", "2000000000"),
        ("12,000m2", "12000000000"),
    ],
)
def test_a_number_of_the_wrong_size_is_still_doubted(quote: str, wrong: str) -> None:
    assert checks._quote_shows("money", Decimal(wrong), quote) is False


def _wrong(value: Decimal) -> list[Decimal]:
    """The slips of size the check is there for: a factor, a lost digit, two swapped."""
    slips = [value * f for f in (10, 1000, 10**6)] + [value / f for f in (10, 1000, 10**6)]
    digits = str(int(value))
    if value == value.to_integral_value() and value >= 10:
        slips.append(value // 10)
    if len(digits) > 2:
        slips.append(Decimal(digits[1] + digits[0] + digits[2:]))
    return [slip for slip in slips if slip and slip != value]


@pytest.mark.parametrize("unit", ["", "sf", "lbs", "USD"])
def test_every_recorded_number_passes_and_each_slip_of_size_is_caught(unit: str) -> None:
    """Every number of the recorded readings, as recorded and with a unit printed against
    it: the right value is shown by its quote, and no wrong one is."""
    seen = wrong = 0
    for path in sorted((ROOT / "evals" / "recordings").glob("extract.*/*.json")):
        recording = json.loads(path.read_text())
        for item in (recording.get("data") or {}).get("values", []):
            found = fields.parse_path(str(item.get("field", "")))
            quote = re.sub(r"(\d)(?!.*\d)", rf"\g<1>{unit}", item.get("quote") or "")
            if found is None or found.spec.type not in ("money", "number", "integer"):
                continue
            try:
                value = abs(Decimal(fields.coerce(found.spec, item["value"])))
            except ValueError:  # one recorded answer holds no number at all
                continue
            shown = {abs(n) for n in checks._numbers_in(quote)}
            assert value in shown, (path.name, item["field"], quote)
            slips = _wrong(value)
            wrong += len(slips)
            assert shown.isdisjoint(slips), (path.name, item["field"], quote)
            seen += 1
    assert seen >= 1881 and wrong >= 13529
