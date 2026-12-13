"""The summary's checks on their own (`app.risk.summary_check`): which sentence is kept and
where its numbers stand, from sources written out here. No test in this file touches the
database or a model, constructed or recorded; `test_summary.py` covers the summary as it is
gathered, written and read."""

from __future__ import annotations

import ast
import copy
from pathlib import Path
from typing import Any

import pytest
from app.risk import summary, summary_check
from app.risk.summary_check import Sources

CLAIM_TEXT = (
    "general liability, date of loss 14 March 2024, open, paid $12,500, reserved -$1,234,"
    " incurred $11,266"
)
# The minus sign a model may write in place of a hyphen.
MINUS = "\N{MINUS SIGN}"


def _dropped(text: str, sources: Sources, *cites: str) -> str | None:
    return summary_check.why_dropped({"text": text, "cites": list(cites)}, sources)


def _marked(text: str, cited: list[tuple[str, str]]) -> list[str]:
    """The numbers of a sentence, as the screen slices them out of its text."""
    return [text[n["start"] : n["end"]] for n in summary_check.numbers(text, cited)]


def _requested(*lines: str) -> Any:
    """What `check` reads of a submission: the lines it asks for."""
    return type("Requested", (), {"lines": list(lines)})()


# -- where the code lives ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "name",
    [
        "LIMITS",
        "SECTIONS",
        "Checked",
        "Figure",
        "Source",
        "Sources",
        "_line",
        "check",
        "clean_text",
        "figures",
        "in_millions_text",
        "numbers",
        "why_dropped",
        "with_numbers",
    ],
)
def test_the_summary_keeps_each_check_under_its_name(name: str) -> None:
    # One check, two names for it: a summary is written and read by the same code.
    assert getattr(summary, name) is getattr(summary_check, name)


def test_the_checks_reach_for_no_database_session_and_no_model() -> None:
    """What the module itself imports, wherever in the file. (The line labels it reads come
    from `app.rules.values`, which loads the models: this is about what the checks reach
    for, not about what is loaded.)"""
    assert summary_check.__file__ is not None
    tree = ast.parse(Path(summary_check.__file__).read_text())
    # A name imported for a type only is never loaded, so that block is left out.
    typing_only = {
        id(inner)
        for node in ast.walk(tree)
        if isinstance(node, ast.If) and ast.unparse(node.test) == "TYPE_CHECKING"
        for inner in ast.walk(node)
    }
    imported: set[str] = set()
    for node in ast.walk(tree):
        if id(node) in typing_only:
            continue
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            # `from app import llm` names `app.llm` as `from app.llm import x` does.
            imported.add(node.module or "")
            imported.update(f"{node.module}.{alias.name}" for alias in node.names)
    assert {"re", "app.enums", "app.rules.values.LINE_LABELS"} <= imported
    refused = ("sqlalchemy", "app.db", "app.llm", "app.models", "app.activity", "app.risk.summary")
    assert not {
        name for name in imported if any(name == r or name.startswith(f"{r}.") for r in refused)
    }


# -- the sources -------------------------------------------------------------------------------


def test_a_source_is_numbered_within_its_letter_and_written_with_its_identifier() -> None:
    sources = Sources()
    first = sources.add("F", "fact", "Annual revenue", "$5,000 (proposed)", field="revenue")
    claim = sources.add("C", "claim", "Claim AB-1", "paid $10")
    second = sources.add("F", "fact", "Payroll", "$400 (confirmed)")
    assert [first.id, claim.id, second.id] == ["F1", "C1", "F2"]
    assert list(sources.items) == ["F1", "C1", "F2"]
    assert first.line() == "[F1] Annual revenue: $5,000 (proposed)"
    # Kept with the summary without its identifier, which is the key it is held under.
    assert first.as_json() == {
        "kind": "fact",
        "label": "Annual revenue",
        "text": "$5,000 (proposed)",
        "ref": {"field": "revenue"},
    }
    assert second.ref == {}


# -- citations ---------------------------------------------------------------------------------


def test_a_sentence_is_kept_only_if_every_citation_resolves() -> None:
    sources = Sources()
    fact = sources.add("F", "fact", "Operations", "a bakery (proposed)")
    assert _dropped("The insured runs a bakery.", sources, fact.id) is None
    # Written as the model may write them: in brackets, with spaces.
    assert _dropped("The insured runs a bakery.", sources, "[F1]", " F1 ") is None
    assert _dropped("The insured runs a bakery.", sources) == "cites nothing"
    assert summary_check.why_dropped({"text": "The insured runs a bakery."}, sources) == (
        "cites nothing"
    )
    assert _dropped("The insured runs a bakery.", sources, "F1", "X9", "C3") == (
        "cites X9, C3, which is not a source"
    )
    assert _dropped("", sources, fact.id) == "empty"
    # Nothing but an identifier is nothing once it is taken out.
    assert _dropped(" [F1] ", sources, fact.id) == "empty"
    assert summary_check.why_dropped({"cites": [fact.id]}, sources) == "empty"


def test_a_sentence_is_shown_without_the_identifiers_the_model_wrote_into_it() -> None:
    assert summary_check.clean_text("Revenue is $5,000 [F1].") == "Revenue is $5,000."
    assert summary_check.clean_text("  Paid $10 [C1], reserved $0 [C12];  ") == (
        "Paid $10, reserved $0;"
    )
    # Only an identifier as the sources write it: a letter and a number in brackets.
    assert summary_check.clean_text("See [note] and [f1].") == "See [note] and [f1]."


@pytest.mark.parametrize(
    "text",
    [
        "Incurred losses were $12,500.",
        "The claim incurred a total of $12,500.",
        "Incurred losses were $ 12,500.",
        "Incurred losses were $99B.",
        "Incurred losses were $99T.",
        "The loss was $12,500 incurred.",
        "Incurred losses were $2,024.",
        "Incurred losses were thirty million dollars.",
        "Two claims were reported.",
        "2 claims were reported.",
        "Paid $11,266 and incurred $12,500.",
    ],
)
def test_claim_money_keeps_its_meaning_and_each_claim_counts_once(text: str) -> None:
    sources = Sources()
    claim = sources.add("C", "claim", "Claim AB-1", CLAIM_TEXT)
    assert _dropped(text, sources, claim.id, "[C1]") is not None
    assert _dropped("One claim incurred $11,266.", sources, claim.id, "[C1]") is None
    assert _dropped("The claim incurred a total of $ 11,266.", sources, claim.id) is None


def test_cited_grid_separates_counts_amounts_and_the_policy_year() -> None:
    sources = Sources()
    grid = sources.add(
        "L",
        "grid",
        "Property, policy year from 1 January 2024",
        "2 claims, paid $0, reserved $23,000, incurred $23,000",
    )
    assert _dropped("In 2024, two claims incurred $23K.", sources, grid.id) is None
    assert _dropped("Paid $23,000.", sources, grid.id) is not None
    assert _dropped("The loss was $2.", sources, grid.id) is not None
    assert _dropped("The loss was $2,024.", sources, grid.id) is not None
    assert _dropped("No less than 23,000 claims.", sources, grid.id) is not None


# -- amounts, exactly --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "written",
    ["$1,250,000", "1,250,000", "1250000", "$1.25M", "$1.25 million", "$1,250k", "$1,250,000.00"],
)
def test_an_amount_is_kept_however_it_is_written_if_it_equals_its_source(written: str) -> None:
    sources = Sources()
    revenue = sources.add("F", "fact", "Annual revenue", "$1,250,000 (proposed)")
    assert _dropped(f"Revenue is {written}.", sources, revenue.id) is None


@pytest.mark.parametrize(
    ("written", "read"),
    [
        ("$1,250,001", "1250001"),
        ("$1,249,999.99", "1249999.99"),
        ("$1.2M", "1200000"),
        ("about $1.3 million", "1300000"),
        ("$125,000", "125000"),
        ("-$1,250,000", "-1250000"),
    ],
)
def test_an_amount_that_differs_from_its_source_drops_the_sentence(written: str, read: str) -> None:
    sources = Sources()
    revenue = sources.add("F", "fact", "Annual revenue", "$1,250,000 (proposed)")
    assert _dropped(f"Revenue is {written}.", sources, revenue.id) == (
        f"the figure {read} is not in a cited source"
    )


def test_an_amount_keeps_its_sign_and_its_cents() -> None:
    sources = Sources()
    claim = sources.add("C", "claim", "Claim AB-21-00017", CLAIM_TEXT)
    fee = sources.add("F", "fact", "Deductible", "$1,500.50 (confirmed)")
    assert _dropped("The claim is reserved at -$1,234.", sources, claim.id) is None
    assert _dropped(f"The claim is reserved at {MINUS}$1,234.", sources, claim.id) is None
    # The source holds the negative amount; the same digits without the sign are another.
    assert _dropped("The claim is reserved at $1,234.", sources, claim.id) == (
        "the figure 1234 is not in a cited source"
    )
    assert _dropped("The deductible is $1,500.50.", sources, fee.id) is None
    assert _dropped("The deductible is $1,500.5.", sources, fee.id) is None
    assert _dropped("The deductible is $1,500.", sources, fee.id) == (
        "the figure 1500 is not in a cited source"
    )


def test_only_a_cited_source_vouches_for_a_figure_and_only_by_its_value() -> None:
    sources = Sources()
    revenue = sources.add("F", "fact", "Annual revenue", "$1,250,000 (proposed)")
    payroll = sources.add("F", "fact", "Payroll", "$400,000 (proposed)")
    stories = sources.add("F", "fact", "Location 2, building 3: stories", "4 (proposed)")
    assert _dropped("Payroll is $400,000.", sources, payroll.id) is None
    # The figure is in a source, but not in one the sentence cites.
    assert _dropped("Payroll is $400,000.", sources, revenue.id) == (
        "the figure 400000 is not in a cited source"
    )
    # A label names its source (a building's number) and holds no value.
    assert _dropped("It has 4 stories.", sources, stories.id) is None
    assert _dropped("It has 3 stories.", sources, stories.id) == (
        "the figure 3 is not in a cited source"
    )


def test_a_count_may_be_the_number_of_claims_a_sentence_cites() -> None:
    sources = Sources()
    one = sources.add("C", "claim", "Claim AB-21-00017", CLAIM_TEXT)
    two = sources.add("C", "claim", "Claim AB-21-00018", "workers compensation, closed, paid $0")
    score = sources.add("S", "score", "Triage", "score 52, tier adverse")
    assert _dropped("Two claims are listed.", sources, one.id, two.id) is None
    assert _dropped("There are 2 claims.", sources, one.id, two.id) is None
    assert _dropped("Three claims are listed.", sources, one.id, two.id) == (
        "the number three is not in a cited source"
    )
    assert _dropped("There are 3 claims.", sources, one.id, two.id) == (
        "the figure 3 is not in a cited source"
    )
    # Only claims are counted: citing a claim and the score is one claim, not two sources.
    assert _dropped("One claim is listed.", sources, one.id, score.id) is None
    assert _dropped("Two claims are listed.", sources, one.id, score.id) == (
        "the number two is not in a cited source"
    )
    # A number in words is a figure like any other: a cited value vouches for it.
    stories = sources.add("F", "fact", "Stories", "4 (proposed)")
    assert _dropped("It has four stories.", sources, stories.id) is None
    assert _dropped("It has Five stories.", sources, stories.id) == (
        "the number five is not in a cited source"
    )


# -- dates, exactly ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "written",
    [
        "14 March 2024",
        "14 Mar 2024",
        "14 mar. 2024",
        "March 14, 2024",
        "March 14 2024",
        "2024-03-14",
        "March 2024",
        "2024",
    ],
)
def test_a_date_is_kept_however_it_is_written_if_a_cited_source_holds_it(written: str) -> None:
    sources = Sources()
    claim = sources.add("C", "claim", "Claim AB-21-00017", CLAIM_TEXT)
    assert _dropped(f"The loss was in {written}.", sources, claim.id) is None


@pytest.mark.parametrize(
    ("written", "reason"),
    [
        ("15 March 2024", "the date 2024-03-15 is not in a cited source"),
        ("March 14, 2023", "the date 2023-03-14 is not in a cited source"),
        ("2024-04-14", "the date 2024-04-14 is not in a cited source"),
        ("April 2024", "the month April 2024 is not in a cited source"),
        ("March 2023", "the month March 2023 is not in a cited source"),
        ("2023", "the figure 2023 is not in a cited source"),
        # Not a date after all, so read as what is left of it: a month and a figure.
        ("31 February 2024", "the month February 2024 is not in a cited source"),
    ],
)
def test_a_date_no_cited_source_holds_drops_the_sentence(written: str, reason: str) -> None:
    sources = Sources()
    claim = sources.add("C", "claim", "Claim AB-21-00017", CLAIM_TEXT)
    assert _dropped(f"The loss was in {written}.", sources, claim.id) == reason


def test_a_date_in_a_cited_label_vouches_for_the_date_and_not_for_a_figure() -> None:
    sources = Sources()
    year = sources.add(
        "L", "grid", "General liability, policy year from 1 July 2022", "2 claims, paid $900"
    )
    assert _dropped("The policy year from 1 July 2022 had 2 claims.", sources, year.id) is None
    assert _dropped("The policy year from 1 July 2023 had 2 claims.", sources, year.id) == (
        "the date 2023-07-01 is not in a cited source"
    )
    # The day of the month in the label is part of a date, never a value.
    assert _dropped("It had 1 claim.", sources, year.id) == "the figure 1 is not in a cited source"


# -- identifiers, exactly ----------------------------------------------------------------------


def test_a_reference_must_be_whole_in_a_cited_source() -> None:
    sources = Sources()
    claim = sources.add("C", "claim", "Claim AB-21-00017", CLAIM_TEXT)
    insured = sources.add("F", "fact", "Tax ID", "00-1234567 (proposed)")
    assert _dropped("Claim AB-21-00017 is open.", sources, claim.id) is None
    assert _dropped("Claim ab-21-00017 is open.", sources, claim.id) is None
    assert _dropped("Claim AB-21-00018 is open.", sources, claim.id) == (
        "the reference AB-21-00018 is not in a cited source"
    )
    # Part of a reference is another reference.
    assert _dropped("Claim AB-21 is open.", sources, claim.id) == (
        "the reference AB-21 is not in a cited source"
    )
    assert _dropped("The tax ID is 00-1234567.", sources, insured.id) is None
    assert _dropped("The tax ID is 00-1234567.", sources, claim.id) == (
        "the reference 00-1234567 is not in a cited source"
    )
    # Hyphenated words hold no digit and are words.
    assert _dropped("The well-kept premises are owner-occupied.", sources, claim.id) is None


def test_a_code_of_letters_and_digits_must_be_whole_in_a_cited_source() -> None:
    sources = Sources()
    vehicle = sources.add("F", "fact", "Vehicle ZZ9TEST0000000017: model year", "2019 (proposed)")
    assert _dropped("Vehicle ZZ9TEST0000000017 is a 2019 model.", sources, vehicle.id) is None
    assert _dropped("Vehicle zz9test0000000017 is a 2019 model.", sources, vehicle.id) is None
    assert _dropped("Vehicle ZZ9TEST0000000018 is a 2019 model.", sources, vehicle.id) == (
        "the reference ZZ9TEST0000000018 is not in a cited source"
    )


# -- where each number stands ------------------------------------------------------------------


def test_a_number_is_marked_from_its_sign_or_dollar_to_its_last_digit_or_scale() -> None:
    cited = [("Claim AB-21-00017", CLAIM_TEXT), ("Limit", "$5,000,000"), ("Sales", "$4,600,000")]
    text = "Paid $12,500, reserved -$1,234; a limit of $5M, and sales of $4.6 million."
    found = summary_check.numbers(text, cited)
    assert found == [
        {"start": 5, "end": 12},
        {"start": 23, "end": 30},
        {"start": 43, "end": 46},
        {"start": 61, "end": 73},
    ]
    assert _marked(text, cited) == ["$12,500", "-$1,234", "$5M", "$4.6 million"]
    assert _marked(f"Reserved {MINUS}$1,234.", cited) == [f"{MINUS}$1,234"]
    # A minus sign opens a word or a bracket; a hyphen after a word is no sign.
    assert _marked("Reserved (-$1,234), paid-$12,500.", cited) == ["-$1,234", "$12,500"]


def test_positions_are_in_the_text_given_counted_in_code_points() -> None:
    cited = [("Claim AB-21-00017", CLAIM_TEXT)]
    # An identifier is blanked, never cut out, so what follows it keeps its place.
    with_id = "The claim [C1] was paid $12,500."
    assert summary_check.numbers(with_id, cited) == [{"start": 24, "end": 31}]
    assert with_id[24:31] == "$12,500"
    # Characters outside ASCII, and outside the basic plane, each count as one.
    wide = "Café Ünion \U0001f9fe — paid $12,500."
    start = wide.index("$12,500")
    assert summary_check.numbers(wide, cited) == [{"start": start, "end": start + 7}]
    assert start == 20


def test_dates_references_the_period_and_named_records_are_not_numbers() -> None:
    cited = [
        ("Claim AB-21-00017", CLAIM_TEXT),
        ("Location 2: stories", "4 (proposed)"),
        ("Vehicle ZZ9TEST0000000017: model year", "2019 (proposed)"),
    ]
    text = (
        "Claim AB-21-00017 of 14 March 2024, one of March 2024 over the five policy years,"
        " was paid $12,500; Location 2 has 4 stories and vehicle ZZ9TEST0000000017 is a 2019."
    )
    assert _marked(text, cited) == ["one", "$12,500", "4", "2019"]
    # In order of where they stand, digits and words together.
    found = summary_check.numbers(text, cited)
    assert found == sorted(found, key=lambda n: n["start"])


def test_an_amount_of_a_million_or_more_is_shortened_only_when_exact() -> None:
    cited = [
        ("Total insured value", "$14,375,000"),
        ("Annual revenue", "$1,234,567"),
        ("Reserve", "-$2,000,000.00"),
        ("Aggregate", "$2,000,000,000"),
        ("Claim AB-2000000", "paid $999,999"),
    ]
    text = (
        "Values of $14,375,000, revenue $1,234,567, a reserve of -$2,000,000.00, an aggregate"
        " of $2,000,000,000 and claim AB-2000000 paid $999,999."
    )
    shown = summary_check.in_millions_text(text, cited)
    assert shown == (
        "Values of $14.375M, revenue $1,234,567, a reserve of -$2M, an aggregate"
        " of $2,000,000,000 and claim AB-2000000 paid $999,999."
    )
    # Shortened, each number is found where it now stands, and reads as the same value.
    assert _marked(shown, cited) == [
        "$14.375M",
        "$1,234,567",
        "-$2M",
        "$2,000,000,000",
        "$999,999",
    ]
    sources = Sources()
    ids = [sources.add("F", "fact", label, value).id for label, value in cited]
    assert _dropped(shown, sources, *ids) is None
    # Nothing to shorten: the same text, not a copy that differs.
    assert summary_check.in_millions_text("Paid $999,999.", cited) == "Paid $999,999."


# -- a whole answer ----------------------------------------------------------------------------


def _answer(
    *opening: dict[str, Any],
    lines: list[dict[str, Any]] | None = None,
    missing: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {"opening": list(opening), "lines": lines or [], "missing": missing or []}


def test_an_answer_keeps_what_passes_and_counts_what_does_not() -> None:
    sources = Sources()
    facts = [
        sources.add("F", "fact", f"Location {n}: stories", f"{n} (proposed)") for n in range(1, 11)
    ]
    claim = sources.add("C", "claim", "Claim AB-21-00017", CLAIM_TEXT)
    sources.add("S", "score", "Triage", "score 52, tier adverse")
    paid = {"text": "The claim was paid $12,500 [C1].", "cites": ["[C1]", claim.id]}
    checked = summary_check.check(
        _answer(
            {"text": "Location 10 has 10 stories.", "cites": [facts[9].id]},
            {"text": "The claim was paid $12,501.", "cites": [claim.id]},
            {"text": "The score is 52.", "cites": ["S9"]},
            {"text": "Location 2 has 2 stories.", "cites": [facts[1].id]},
            lines=[
                {"line": "Property", "exposure": [paid], "claims": [paid]},
                {"line": "excess", "claims": [paid, paid]},
                {"line": "General Liability", "claims": [paid], "flags": [{"text": "No cites."}]},
            ],
            missing=[paid],
        ),
        _requested("property", "general_liability"),
        sources,
    )
    sections = checked.sections
    assert [s["text"] for s in sections["opening"]] == [
        "Location 10 has 10 stories.",
        "Location 2 has 2 stories.",
    ]
    # A line is known by its name or its label, and comes in the order of the lines.
    assert [line["line"] for line in sections["lines"]] == ["general_liability", "property"]
    assert set(sections["lines"][0]) == {"line", *summary_check.SECTIONS}
    assert sections["lines"][1]["exposure"] == sections["lines"][1]["claims"]
    # Kept as shown: the identifier out of the text, each citation once and bare, and the
    # numbers where they stand in what is shown.
    kept = sections["missing"][0]
    assert kept == {
        "text": "The claim was paid $12,500.",
        "cites": ["C1"],
        "numbers": [{"start": 19, "end": 26}],
    }
    # Only the sources a kept sentence cites, by letter and then by number (F2 before F10).
    assert list(sections["sources"]) == ["C1", "F2", "F10"]
    assert sections["sources"]["C1"] == sources.items["C1"].as_json()
    assert sections["dropped_reasons"] == [
        "the figure 12501 is not in a cited source",
        "cites S9, which is not a source",
        "names a line that was not requested",
        "names a line that was not requested",
        "cites nothing",
    ]
    assert (checked.kept, checked.dropped, sections["dropped"]) == (6, 5, 5)


def test_a_sentence_past_its_part_limit_is_dropped_after_the_checks() -> None:
    sources = Sources()
    claim = sources.add("C", "claim", "Claim AB-21-00017", CLAIM_TEXT)
    good = {"text": "The claim was paid $12,500.", "cites": [claim.id]}
    bad = {"text": "The claim was paid $7.", "cites": [claim.id]}
    part = [bad, good, good, good, good]
    checked = summary_check.check(
        _answer(
            *part,
            lines=[
                {"line": "excess", **dict.fromkeys(summary_check.SECTIONS, part)},
                # The same line again is the same line, under the same limits.
                {"line": "Excess", "exposure": [good], "flags": [good]},
            ],
            missing=part,
        ),
        _requested("excess"),
        sources,
    )
    sections = checked.sections
    line = sections["lines"][0]
    kept = {
        "opening": len(sections["opening"]),
        **{s: len(line[s]) for s in summary_check.SECTIONS},
        "missing": len(sections["missing"]),
    }
    # A sentence that fails its check takes no place; flags and what is missing have no limit.
    assert kept == {
        "opening": 3,
        "exposure": 2,
        "financials": 2,
        "claims": 3,
        "flags": 5,
        "missing": 4,
    }
    assert {part: n for part, n in kept.items() if summary_check.LIMITS[part] is not None} == {
        part: limit for part, limit in summary_check.LIMITS.items() if limit is not None
    }
    reasons = sections["dropped_reasons"]
    assert reasons.count("the figure 7 is not in a cited source") == 6
    assert reasons.count("past the limit of 3 sentences for the opening") == 1
    assert reasons.count("past the limit of 2 sentences for the exposure of excess") == 3
    assert reasons.count("past the limit of 2 sentences for the financials of excess") == 2
    assert reasons.count("past the limit of 3 sentences for the claims of excess") == 1
    assert checked.dropped == len(reasons) == 13
    assert checked.kept == sum(kept.values()) == 19


# -- a kept summary, read ----------------------------------------------------------------------


def test_a_kept_summary_is_marked_on_reading_and_left_as_it_was_stored() -> None:
    held = {"text": "Paid $12,500.", "cites": ["C1"], "numbers": [{"start": 5, "end": 12}]}
    sections: dict[str, Any] = {
        "sources": {
            "C1": {"kind": "claim", "label": "Claim AB-21-00017", "text": CLAIM_TEXT, "ref": {}},
            "F1": {"kind": "fact", "label": "Total insured value", "text": "$14,375,000"},
        },
        # Kept before the positions were held: no numbers with the sentence.
        "opening": [{"text": "One claim was paid $12,500.", "cites": ["C1"]}, held],
        "lines": [
            {
                "line": "property",
                "exposure": [{"text": "Values are $14,375,000.", "cites": ["F1"], "numbers": []}],
                "financials": [],
                "claims": [{"text": "Paid $12,500.", "cites": ["C1", "C7"]}],
                "flags": [],
            }
        ],
        "missing": [],
        "dropped": 2,
        "dropped_reasons": ["empty", "cites nothing"],
        "rewritten": {"after": "2026-11-20T00:00:00+00:00", "by": "the scheduled work"},
    }
    stored = copy.deepcopy(sections)
    shown = summary_check.with_numbers(sections)
    assert sections == stored
    assert shown["opening"][0] == {
        "text": "One claim was paid $12,500.",
        "cites": ["C1"],
        "numbers": [{"start": 0, "end": 3}, {"start": 19, "end": 26}],
    }
    # Positions held with a sentence whose text stays as it is are the ones shown.
    assert shown["opening"][1] is held
    line = shown["lines"][0]
    # Written in millions, and its numbers found again where they now stand.
    assert line["exposure"] == [
        {"text": "Values are $14.375M.", "cites": ["F1"], "numbers": [{"start": 11, "end": 19}]}
    ]
    # A citation the kept sources do not hold vouches for nothing and stops nothing.
    assert line["claims"] == [
        {"text": "Paid $12,500.", "cites": ["C1", "C7"], "numbers": [{"start": 5, "end": 12}]}
    ]
    assert (line["line"], line["financials"], line["flags"]) == ("property", [], [])
    # Everything else about the summary is passed on as it is.
    for key in ("sources", "missing", "dropped", "dropped_reasons", "rewritten"):
        assert shown[key] == stored[key]


def test_a_summary_with_nothing_in_it_reads_as_empty_parts() -> None:
    assert summary_check.with_numbers({}) == {"opening": [], "lines": [], "missing": []}
    assert summary_check.with_numbers({"opening": None, "lines": [{"line": "excess"}]}) == {
        "opening": [],
        "lines": [{"line": "excess", **{s: [] for s in summary_check.SECTIONS}}],
        "missing": [],
    }
