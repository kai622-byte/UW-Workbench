"""The derived inputs are what `derive.py` writes from the owner's workbooks."""

from __future__ import annotations

import csv
from collections import Counter

from pypdf import PdfReader
from uw_synth.inputs import (
    APPETITE_GUIDE_PDF,
    APPETITE_RULES,
    ENDORSEMENT_RULES,
    PROFITABILITY_TABLE,
    derive,
)


def test_the_committed_rules_files_are_derived_not_edited(tmp_path) -> None:  # type: ignore[no-untyped-def]
    for rows, industries, committed in (
        (derive.appetite_rules(), True, APPETITE_RULES),
        (derive.endorsement_rules(), False, ENDORSEMENT_RULES),
    ):
        fresh = tmp_path / committed.name
        derive.rules_workbook(rows, with_industries=industries).save(fresh)
        assert derive.workbook_values(fresh) == derive.workbook_values(committed), (
            f"{committed.name} differs from what derive.py writes: run "
            "`uv run python -m uw_synth.inputs.derive`"
        )


def test_the_grid_becomes_ninety_rules_and_forty_codes() -> None:
    rules = derive.workbook_values(APPETITE_RULES)
    outcomes = Counter(row[18] for row in rules["Rules"][1:])
    assert outcomes == {"prefer": 19, "decline": 14, "comment": 57}
    assert len(rules["Industry types"]) - 1 == 40
    assert len(derive.workbook_values(ENDORSEMENT_RULES)["Rules"]) - 1 == 225


def test_every_rule_cites_its_cell_and_tests_only_the_industry_type() -> None:
    rows = derive.workbook_values(APPETITE_RULES)["Rules"][1:]
    assert all(row[3].startswith("Synthetic Appetite!") for row in rows)
    assert all(row[6:9][:2] == ["industry_type", "equals"] for row in rows)
    assert {row[4] for row in rows} == {"line", "submission"}


def test_the_guide_pdf_and_the_profitability_table_are_derived() -> None:
    assert APPETITE_GUIDE_PDF.read_bytes() == derive.guide_pdf()
    text = " ".join(page.extract_text() for page in PdfReader(APPETITE_GUIDE_PDF).pages)
    assert "SYNTHETIC" in text and "Alarm contractors" in text
    assert PROFITABILITY_TABLE.read_text() == derive.profitability_csv()
    rows = list(csv.DictReader(PROFITABILITY_TABLE.open()))
    assert {r["tier"] for r in rows} == {"1", "2", "3", "4"}
    assert all(r["note"] == "Synthetic" for r in rows)
    # A lookup by line, state and industry type: never a premium.
    assert set(rows[0]) == {"line", "state", "industry_type", "tier", "note"}
