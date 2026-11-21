"""The invented underwriting guideline and its answer key agree, and the invented letter of
authority has the shape the key's authority checks need."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from uw_synth import vocab
from uw_synth.inputs import LETTER_OF_AUTHORITY, UNDERWRITING_GUIDELINE, derive
from uw_synth.inputs.guideline_key import (
    DECLINE_SET_ASIDE_BY,
    KEY,
    LINE_OF_REFERRAL,
    AfterRating,
    AuthorityCheck,
    NeedsPerson,
    Rule,
)

ALL_LINES = "All lines"
LINES = tuple(derive.LINE_COLUMNS.values())

# Copied from `RoleKey` in api/app/enums.py; the synth tests do not import the API.
ROLE_KEYS = {
    "underwriter", "underwriting_assistant", "underwriting_manager", "pricing_actuary",
    "administrator", "configuration_owner", "configuration_approver", "technical_lead",
}  # fmt: skip
# The letter's words for `AuthorityKind` (api/app/enums.py), and the line each kind is held on.
AUTHORITY_WORDS = {
    "Maximum liability limit": "max_liability_limit",
    "Maximum total insured value": "max_total_insured_value",
    "Maximum premium": "max_premium",
}
# What the letter says where a person's authority has no ceiling: a stated authority, kept
# apart from a missing figure (an empty cell), which the letter never has.
NO_LIMIT = "No limit"
EMAIL_DOMAIN = "quillfeather.example"  # the seed's (api/app/seed/organisation.py)


# -- the fields a rule can test, copied from api/app/rules/catalogue.py ------------------


@dataclass(frozen=True)
class Field:
    kind: str  # text, choice, number, money, date or yes_no
    records: tuple[str, ...]
    lines: tuple[str, ...] = LINES  # for a field of a requested line
    choices: tuple[str, ...] = ()


_ANY = (
    "submission", "line", "vehicle_group", "exposure", "location", "building", "claim",
    "vehicle", "underlying_policy", "named_insured",
)  # fmt: skip
_TOTALS = ("submission", "line")
_LINE = ("line",)
_GROUP = ("vehicle_group",)
_VEHICLE = ("vehicle",)
_EXPOSURE = ("exposure",)
_UNDERLYING = ("underlying_policy",)
_NAMED = ("named_insured",)
_PLACE = ("location", "building")
_BUILDING = ("building",)
_CLAIM = ("claim",)
_LIMIT_LINES = ("general_liability", "commercial_auto", "workers_compensation", "excess")
_GL = ("general_liability",)
_AUTO = ("commercial_auto",)
_GRADES = ("very_low", "low", "moderate", "high", "very_high")

CATALOGUE: dict[str, Field] = {
    "industry_type": Field("choice", _ANY),
    "industry_segment": Field("choice", _ANY),
    "sic_code": Field("text", _ANY),
    "insured_state": Field("text", _ANY),
    "year_established": Field("number", _ANY),
    "years_in_business": Field("number", _ANY),
    "annual_revenue": Field("money", _ANY),
    "annual_payroll": Field("money", _ANY),
    "employees": Field("number", _ANY),
    "is_renewal": Field("yes_no", _ANY),
    "broker": Field("text", _ANY),
    "producer": Field("text", _ANY),
    "days_to_effective_date": Field("number", _ANY),
    "total_insured_value": Field("money", ("submission", "building")),
    "named_insured_count": Field("number", _ANY),
    "office": Field("text", _ANY),
    "broker_kind": Field("choice", _ANY, choices=("retailer", "wholesaler")),
    "claims_5y_count": Field("number", _TOTALS),
    "incurred_5y_total": Field("money", _TOTALS),
    "governing_state": Field("text", _LINE),
    "limit_requested": Field("money", _LINE, _LIMIT_LINES),
    "general_aggregate": Field("money", _LINE, _GL),
    "attachment_point": Field("money", _LINE, ("excess",)),
    "sales": Field("money", _LINE, _GL),
    "payroll": Field("money", _LINE, ("general_liability", "workers_compensation")),
    "area": Field("number", _LINE, _GL),
    "drivers": Field("number", _LINE, _AUTO),
    "power_units": Field("number", _LINE, _AUTO),
    "trailers": Field("number", _LINE, _AUTO),
    "vehicle_type": Field(
        "choice", _GROUP,
        choices=("trucks_tractors_trailers", "private_passenger", "public", "special",
                 "dealers_garages"),
    ),
    "truck_size": Field("choice", _GROUP, choices=("light", "medium", "heavy", "extra_heavy")),
    "radius": Field("choice", _GROUP, choices=("local", "intermediate", "long_distance")),
    "count": Field("number", _GROUP),
    "unit": Field("choice", _GROUP, choices=("truck", "tractor", "trailer")),
    "business_use": Field("choice", _GROUP, choices=("service", "retail", "commercial")),
    "garaging_state": Field("text", _GROUP),
    "total_value": Field("money", _GROUP),
    "vin": Field("text", _VEHICLE),
    "model_year": Field("number", _VEHICLE),
    "vehicle_age": Field("number", _VEHICLE),
    "class_code": Field("text", _EXPOSURE),
    "class_description": Field("text", _EXPOSURE),
    "measure": Field(
        "choice", _EXPOSURE,
        choices=("payroll", "sales", "area", "subcontracted_cost", "admissions", "units", "each",
                 "operating_expenditures", "employees", "drivers", "cost_of_hire", "miles"),
    ),
    "amount": Field("number", _EXPOSURE),
    "unit_label": Field("text", _EXPOSURE),
    "carrier": Field("text", _UNDERLYING),
    "description": Field("text", _UNDERLYING),
    "period_start": Field("date", _UNDERLYING),
    "period_end": Field("date", _UNDERLYING),
    "limit_each": Field("money", _UNDERLYING),
    "limit_aggregate": Field("money", _UNDERLYING),
    "name": Field("text", _NAMED),
    "relation": Field(
        "choice", _NAMED,
        choices=("first_named", "subsidiary", "affiliate", "parent", "joint_venture",
                 "trading_name", "other"),
    ),
    "operations": Field("text", _NAMED),
    "tax_id": Field("text", _NAMED),
    "state": Field("text", ("location", "building", "exposure", "named_insured")),
    "city": Field("text", _PLACE),
    "county": Field("text", _PLACE),
    "postal_code": Field("text", _PLACE),
    **{
        f"grade_{subject}": Field("choice", _PLACE, choices=_GRADES)
        for subject in (
            "flood", "hail", "lightning", "tornado", "storm_surge", "earthquake", "wildfire",
            "burglary", "theft", "vandalism", "robbery", "assault",
        )
    },
    "construction_type": Field(
        "choice", _BUILDING,
        choices=("frame", "joisted_masonry", "non_combustible", "masonry_non_combustible",
                 "modified_fire_resistive", "fire_resistive"),
    ),
    "occupancy": Field("text", _BUILDING),
    "year_built": Field("number", _BUILDING),
    "stories": Field("number", _BUILDING),
    "square_feet": Field("number", _BUILDING),
    "protection_class": Field("number", _BUILDING),
    "sprinklered": Field("yes_no", _BUILDING),
    "building_value": Field("money", _BUILDING),
    "contents_value": Field("money", _BUILDING),
    "business_income_value": Field("money", _BUILDING),
    "roof_year": Field("number", _BUILDING),
    "roof_age": Field("number", _BUILDING),
    "line": Field(
        "choice", ("claim", "underlying_policy"),
        choices=(*LINES, "employers_liability", "other"),
    ),
    "status": Field("choice", _CLAIM, choices=("open", "closed", "reopened")),
    "date_of_loss": Field("date", _CLAIM),
    "date_reported": Field("date", _CLAIM),
    "policy_year": Field("number", _CLAIM),
    "paid": Field("money", _CLAIM),
    "reserved": Field("money", _CLAIM),
    "incurred": Field("money", _CLAIM),
}  # fmt: skip
# The line a rule on each record may name ("" for none), as `lines_for` has it.
RECORD_LINES: dict[str, tuple[str, ...]] = {
    "submission": ("",),
    "line": ("", *LINES),
    "vehicle_group": _AUTO,
    "vehicle": _AUTO,
    "exposure": LINES,
    "location": ("property", "general_liability"),
    "building": ("property",),
    "underlying_policy": ("excess",),
    "claim": ("",),
    "named_insured": ("",),
}
_NUMBER = {"equals", "is_not", "greater_than", "less_than", "is_missing"}
_TEXT = {"equals", "is_not", "is_one_of", "is_not_one_of", "is_missing"}
COMPARISONS = {
    "text": _TEXT,
    "choice": _TEXT,
    "number": _NUMBER,
    "money": _NUMBER,
    "date": _NUMBER,
    "yes_no": {"equals", "is_not", "is_missing"},
}


def field_for(record: str, key: str, line: str) -> Field | None:
    """The field a rule on `record` (about `line`) may test, as the catalogue decides it."""
    found = CATALOGUE.get(key)
    if found is None:
        return None
    if record in found.records:
        if record != "line":
            return found
        on_this_line = line in found.lines if line else set(found.lines) == set(LINES)
        return found if on_this_line else None
    # A rule on any record may also test the submission's fields.
    return found if "submission" in found.records else None


# -- the workbooks -----------------------------------------------------------------------


def _rows(path: Path, first_heading: str) -> tuple[str, list[str], list[tuple[int, list[Any]]]]:
    """The sheet's name, its headings, and every filled row under them with its number."""
    sheet = load_workbook(path).worksheets[0]
    header = next(r for r in range(1, sheet.max_row + 1) if sheet.cell(r, 2).value == first_heading)
    width = range(2, sheet.max_column + 1)
    rows = [
        (r, [sheet.cell(r, c).value for c in width]) for r in range(header + 1, sheet.max_row + 1)
    ]
    headings = [str(sheet.cell(header, c).value) for c in width]
    return sheet.title, headings, [(r, row) for r, row in rows if any(v is not None for v in row)]


@dataclass(frozen=True)
class Passage:
    locator: str
    section: str
    heading: str
    line: str  # the line as the workbook words it
    text: str


def passages() -> list[Passage]:
    title, headings, rows = _rows(UNDERWRITING_GUIDELINE, "Section")
    assert title == "Synthetic Guideline"
    assert headings == ["Section", "Section heading", "Line", "Passage"]
    return [Passage(f"{title}!E{r}", *(str(v or "").strip() for v in row)) for r, row in rows]


def authority_rows() -> list[dict[str, Any]]:
    title, headings, rows = _rows(LETTER_OF_AUTHORITY, "Name")
    assert title == "Synthetic Letter of Authority"
    assert headings == [
        "Name", "Email", "Role", "Line", "Authority", "Amount", "Effective from",
    ]  # fmt: skip
    return [dict(zip(headings, row, strict=True)) for _, row in rows]


def _rules() -> dict[str, Rule]:
    return {locator: entry for locator, entry in KEY.items() if isinstance(entry, Rule)}


def _checks() -> dict[str, AuthorityCheck]:
    return {k: entry for k, entry in KEY.items() if isinstance(entry, AuthorityCheck)}


# -- the guideline and its key -------------------------------------------------------------


def test_every_passage_has_exactly_one_reading() -> None:
    found = passages()
    locators = [p.locator for p in found]
    assert len(locators) == len(set(locators)) == 55
    assert set(locators) == set(KEY)
    assert all(p.section and p.heading and p.text for p in found)
    assert len({p.section for p in found}) == len(found)
    assert {p.line for p in found} == {ALL_LINES, *derive.LINE_COLUMNS}
    # Every way a passage can be read is there to be exercised.
    readings = Counter(
        entry.outcome if isinstance(entry, Rule) else type(entry).__name__ for entry in KEY.values()
    )
    assert readings == {
        "decline": 11,
        "refer": 19,
        "AuthorityCheck": 5,
        "AfterRating": 5,
        "NeedsPerson": 15,
    }
    notes = [e for e in KEY.values() if isinstance(e, AfterRating | NeedsPerson)]
    assert all((e.rests_on if isinstance(e, AfterRating) else e.why).strip() for e in notes)


def test_a_guideline_rule_declines_or_refers_and_a_referral_names_a_role() -> None:
    rules = _rules()
    assert {rule.outcome for rule in rules.values()} == {"decline", "refer"}
    for locator, rule in rules.items():
        assert 1 <= len(rule.conditions) <= 4, locator
        assert rule.message, locator
        if rule.outcome == "refer":
            assert rule.role in ROLE_KEYS, locator
        else:
            assert rule.role == "", locator
    # A prohibition on the whole submission and one on a single line are both there.
    declines = {rule.applies_to for rule in rules.values() if rule.outcome == "decline"}
    assert {"submission", "line"} <= declines
    # A decline is set aside by one role alone, the one the line of referral ends with.
    assert DECLINE_SET_ASIDE_BY == LINE_OF_REFERRAL[-1] == "configuration_owner"


def test_every_condition_tests_a_field_of_the_record_the_rule_applies_to() -> None:
    segments = {m.industry.segment for m in derive.read_mapping()}
    industries = {m.industry.key for m in derive.read_mapping()}
    states = {city[1] for city in vocab.CITIES}
    for locator, rule in _rules().items():
        assert rule.line in RECORD_LINES[rule.applies_to], locator
        for key, comparison, value in rule.conditions:
            field = field_for(rule.applies_to, key, rule.line)
            assert field is not None, f"{locator}: {key} is not a field of a {rule.applies_to}"
            assert comparison in COMPARISONS[field.kind], f"{locator}: {key} {comparison}"
            if field.kind in ("number", "money"):
                assert isinstance(value, int), f"{locator}: {key}"
                continue
            assert isinstance(value, str), f"{locator}: {key}"
            values = set(value.split(", ")) if comparison.endswith("one_of") else {value}
            allowed = (
                {"yes", "no"}
                if field.kind == "yes_no"
                else segments
                if key == "industry_segment"
                else industries
                if key == "industry_type"
                else states
                if key.endswith("state")
                else set(field.choices)
            )
            assert not allowed or values <= allowed, f"{locator}: {key} {value}"


def test_a_reading_is_about_the_line_its_passage_is_filed_under() -> None:
    for passage in passages():
        entry = KEY[passage.locator]
        if not isinstance(entry, Rule | AuthorityCheck):
            continue
        filed_under = "" if passage.line == ALL_LINES else derive.LINE_COLUMNS[passage.line]
        assert entry.line == filed_under, passage.locator


def test_no_rule_is_in_the_guideline_twice() -> None:
    rules = Counter(
        (r.applies_to, r.line, frozenset(r.conditions), r.outcome) for r in _rules().values()
    )
    assert [rule for rule, n in rules.items() if n > 1] == []


def test_an_authority_check_compares_a_limit_or_a_value_never_a_premium() -> None:
    checks = _checks()
    assert {(c.line, c.kind) for c in checks.values()} == {
        ("general_liability", "max_liability_limit"),
        ("commercial_auto", "max_liability_limit"),
        ("workers_compensation", "max_liability_limit"),
        ("excess", "max_liability_limit"),
        ("property", "max_total_insured_value"),
    }
    for locator, check in checks.items():
        record = "submission" if check.compares == "total_insured_value" else "line"
        field = field_for(record, check.compares, check.line if record == "line" else "")
        assert field is not None and field.kind == "money", locator
        assert check.referred_up == LINE_OF_REFERRAL, locator
    assert len(set(LINE_OF_REFERRAL)) == len(LINE_OF_REFERRAL)
    assert set(LINE_OF_REFERRAL) <= ROLE_KEYS
    # Nothing in the guideline asks for two signatures (the owner, 21 November 2026).
    assert not [p.locator for p in passages() if "together" in p.text]


# -- the letter of authority ---------------------------------------------------------------


def test_the_letter_of_authority_has_a_row_per_person_line_and_kind() -> None:
    rows = authority_rows()
    assert rows
    for row in rows:
        name = row["Name"]
        assert isinstance(name, str) and name.strip() == name and " " in name
        # The seed's own rule for an email: the name, lower case, joined by dots.
        assert row["Email"] == f"{name.lower().replace(' ', '.')}@{EMAIL_DOMAIN}"
        assert row["Role"] in LINE_OF_REFERRAL
        kind = AUTHORITY_WORDS[row["Authority"]]
        assert row["Line"] in (
            [ALL_LINES]
            if kind == "max_premium"
            else ["Property"]
            if kind == "max_total_insured_value"
            else [w for w, line in derive.LINE_COLUMNS.items() if line != "property"]
        ), row
        # A figure, or the stated "No limit" on the last step of the line; never empty.
        if row["Role"] == LINE_OF_REFERRAL[-1]:
            assert row["Amount"] == NO_LIMIT, row
        else:
            assert isinstance(row["Amount"], int) and row["Amount"] > 0, row
        assert isinstance(row["Effective from"], datetime), row
    keys = [(row["Email"], row["Line"], row["Authority"]) for row in rows]
    assert len(keys) == len(set(keys))
    # One role for each person.
    assert all(
        len({row["Role"] for row in rows if row["Email"] == email}) == 1 for email, _, _ in keys
    )
    # Everyone on the line of referral holds a letter, its last two roles included.
    assert {row["Role"] for row in rows} == set(LINE_OF_REFERRAL)


def test_every_person_holds_a_figure_for_each_authority_check_and_a_premium() -> None:
    rows = authority_rows()
    words = {line: word for word, line in derive.LINE_COLUMNS.items()}
    kinds = {kind: word for word, kind in AUTHORITY_WORDS.items()}
    needed = {(words[c.line], kinds[c.kind]) for c in _checks().values()}
    needed.add((ALL_LINES, kinds["max_premium"]))
    for email in {row["Email"] for row in rows}:
        held = {(row["Line"], row["Authority"]) for row in rows if row["Email"] == email}
        assert held == needed, email


def test_people_in_the_same_role_hold_different_letters() -> None:
    """Authority is personal (the owner, 21 November 2026): the same role, different figures."""
    rows = authority_rows()
    letters: dict[str, set[frozenset[tuple[str, str, int | str]]]] = {}
    people: dict[str, set[str]] = {}
    for email in {row["Email"] for row in rows}:
        mine = [row for row in rows if row["Email"] == email]
        letter = frozenset((row["Line"], row["Authority"], row["Amount"]) for row in mine)
        letters.setdefault(mine[0]["Role"], set()).add(letter)
        people.setdefault(mine[0]["Role"], set()).add(email)
    assert len(people["underwriter"]) > 1
    assert all(len(letters[role]) == len(people[role]) for role in people)
    excess = {
        row["Amount"]
        for row in rows
        if row["Role"] == "underwriter" and row["Line"] == "Umbrella/ Excess"
    }
    assert excess == {10_000_000, 20_000_000}


def test_figures_rise_or_stay_level_up_the_line_and_its_last_step_has_no_limit() -> None:
    """A file referred up the line never reaches a letter smaller than the one it left, and
    the line always ends: the last step's letter covers any amount."""
    rows = authority_rows()
    step = {role: at for at, role in enumerate(LINE_OF_REFERRAL)}
    last = LINE_OF_REFERRAL[-1]
    for line, kind in {(row["Line"], row["Authority"]) for row in rows}:
        held = [row for row in rows if (row["Line"], row["Authority"]) == (line, kind)]
        assert [row["Amount"] for row in held if row["Role"] == last] == [NO_LIMIT], (line, kind)
        figures = [row for row in held if row["Role"] != last]
        for lower in figures:
            for higher in figures:
                if step[lower["Role"]] < step[higher["Role"]]:
                    assert lower["Amount"] <= higher["Amount"], (line, kind, lower, higher)
    # The owner's figures for excess: the step before the last holds $25,000,000, and a
    # manager between $15,000,000 and $25,000,000.
    excess = {row["Role"]: row["Amount"] for row in rows if row["Line"] == "Umbrella/ Excess"}
    assert excess["configuration_approver"] == 25_000_000
    assert 15_000_000 <= excess["underwriting_manager"] <= 25_000_000
