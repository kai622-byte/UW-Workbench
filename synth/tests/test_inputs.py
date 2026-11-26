"""The derived inputs are what `derive.py` writes from the owner's workbooks."""

from __future__ import annotations

import csv
from collections import Counter

from pypdf import PdfReader
from uw_synth.inputs import (
    APPETITE_GUIDE_PDF,
    APPETITE_RULES,
    ENDORSEMENT_RULES,
    PLAYBOOK_FLAGS,
    PROFITABILITY_TABLE,
    derive,
    industry_key,
)
from uw_synth.inputs.playbook_key import KEY, Rule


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
    assert outcomes == {"prefer": 19, "consider": 19, "decline": 14, "na": 23, "comment": 15}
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


# -- the playbook --------------------------------------------------------------------


def test_the_committed_playbook_flags_are_derived_not_edited(tmp_path) -> None:  # type: ignore[no-untyped-def]
    fresh = tmp_path / PLAYBOOK_FLAGS.name
    derive.playbook_workbook(derive.playbook_flags()).save(fresh)
    assert derive.workbook_values(fresh) == derive.workbook_values(PLAYBOOK_FLAGS), (
        f"{PLAYBOOK_FLAGS.name} differs from what derive.py writes: run "
        "`uv run python -m uw_synth.inputs.derive`"
    )


def test_every_playbook_cell_has_exactly_one_key_entry() -> None:
    locators = [cell.locator for cell in derive.read_playbook()]
    assert len(locators) == len(set(locators)) == 109
    assert set(locators) == set(KEY)
    sheets = derive.workbook_values(PLAYBOOK_FLAGS)
    passages = (
        [row[3] for row in sheets["Rules"][1:]]
        + [row[1] for row in sheets["Look for"][1:]]
        + [row[0] for row in sheets["Notes"][1:]]
    )
    assert sorted(passages) == sorted(locators)


def test_a_playbook_rule_only_flags_or_comments() -> None:
    rules = [entry for entry in KEY.values() if isinstance(entry, Rule)]
    assert rules
    assert {rule.outcome for rule in rules} <= {"flag", "comment"}
    assert all(1 <= len(rule.conditions) <= 4 for rule in rules)


def test_every_industry_the_playbook_names_is_one_of_the_guides() -> None:
    known = {m.industry.key for m in derive.read_mapping()}
    named = {
        value
        for entry in KEY.values()
        if isinstance(entry, Rule)
        for field, _, value in entry.conditions
        if field == "industry_type"
    }
    looked_for = {row[2] for row in derive.workbook_values(PLAYBOOK_FLAGS)["Look for"][1:]}
    assert named and named <= known
    assert looked_for - {None} <= known
    # A rule in a sub-industry's row is about that sub-industry.
    for cell in derive.read_playbook():
        entry = KEY[cell.locator]
        if isinstance(entry, Rule) and cell.sub_industry != derive.ALL_INDUSTRIES:
            assert ("industry_type", "equals", industry_key(cell.sub_industry)) in (
                entry.conditions
            ), cell.locator


def test_no_rule_is_in_the_playbook_twice() -> None:
    """The same rule in two passages would count twice (the owner's ruling): it is not
    allowed in the input."""
    rules = Counter(
        (e.applies_to, e.line, frozenset(e.conditions), e.outcome)
        for e in KEY.values()
        if isinstance(e, Rule)
    )
    assert [rule for rule, n in rules.items() if n > 1] == []
