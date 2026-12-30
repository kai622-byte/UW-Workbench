"""What a document prints and what is stored: marks, numbers with a unit, lines and cells.

A mark that says nothing leaves its field missing, a number is compared whole with the text
it was read from, and one part that cannot be read does not take the others with it.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from app.enums import DocumentType
from app.extraction import fields
from app.extraction.interface import ExtractedValue, ExtractionResult, PageText, StoredDocument
from app.intake import checks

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
