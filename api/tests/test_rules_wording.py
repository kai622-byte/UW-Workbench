"""A rule in plain words, written by code from the rule itself (contract section 5)."""

from __future__ import annotations

from typing import Any

import pytest
from app.enums import ConfigKind, Line, RuleOutcome, RuleSubject
from app.models import Endorsement, IndustryType
from app.rules.catalogue import BY_KEY
from app.rules.vocabulary import Vocabulary
from app.rules.wording import rule_words

VOCAB = Vocabulary(
    dict(BY_KEY),
    industries={
        "hvac": IndustryType(key="hvac", name="HVAC", segment="Construction"),
        "roofing": IndustryType(key="roofing", name="Roofing", segment="Construction"),
    },
    endorsements={"4": Endorsement(code="4")},
)


def words(
    applies_to: RuleSubject,
    line: Line | None,
    conditions: list[dict[str, Any]],
    outcome: RuleOutcome,
    message: str = "Preferred",
    code: str | None = None,
) -> str:
    return rule_words(
        VOCAB,
        applies_to=applies_to,
        line=line,
        conditions=conditions,
        outcome=outcome,
        message=message,
        endorsement_code=code,
    )


HVAC = [{"field": "industry_type", "is": "equals", "value": "hvac"}]


@pytest.mark.parametrize(
    ("outcome", "applies_to", "expected"),
    [
        (
            RuleOutcome.PREFER,
            RuleSubject.LINE,
            "On general liability, when the industry type is HVAC: Preferred.",
        ),
        (
            RuleOutcome.CONSIDER,
            RuleSubject.LINE,
            "On general liability, when the industry type is HVAC: Considered.",
        ),
        (
            RuleOutcome.NA,
            RuleSubject.LINE,
            "On general liability, when the industry type is HVAC: N/A.",
        ),
        (
            RuleOutcome.DECLINE,
            RuleSubject.LINE,
            "On general liability, when the industry type is HVAC: Undesirable (suggest "
            "declining this line).",
        ),
        (
            RuleOutcome.DECLINE,
            RuleSubject.SUBMISSION,
            "When the industry type is HVAC: Decline suggested (suggest declining the submission).",
        ),
        (
            RuleOutcome.COMMENT,
            RuleSubject.LINE,
            'On general liability, when the industry type is HVAC: Note, "Preferred".',
        ),
        (
            RuleOutcome.RECOMMEND,
            RuleSubject.LINE,
            "On general liability, when the industry type is HVAC: recommend Endorsement 4.",
        ),
    ],
)
def test_each_outcome(outcome: RuleOutcome, applies_to: RuleSubject, expected: str) -> None:
    line = Line.GENERAL_LIABILITY if applies_to == RuleSubject.LINE else None
    assert words(applies_to, line, HVAC, outcome, code="4") == expected


@pytest.mark.parametrize(
    ("outcome", "expected"),
    [(RuleOutcome.FLAG, "Red flag"), (RuleOutcome.PREFER, "Green flag")],
)
def test_a_playbook_rule_is_worded_as_its_flags_colour(outcome: RuleOutcome, expected: str) -> None:
    playbook = Vocabulary(dict(BY_KEY), industries=VOCAB.industries, kind=ConfigKind.PLAYBOOK)
    said = rule_words(
        playbook,
        applies_to=RuleSubject.LINE,
        line=Line.GENERAL_LIABILITY,
        conditions=HVAC,
        outcome=outcome,
        message="A flag",
    )
    assert said == f"On general liability, when the industry type is HVAC: {expected}."


@pytest.mark.parametrize(
    ("condition", "expected"),
    [
        (
            {"field": "insured_state", "is": "equals", "value": "TX"},
            "the state of the insured's mailing address is TX",
        ),
        (
            {"field": "industry_type", "is": "is_not", "value": "hvac"},
            "the industry type is not HVAC",
        ),
        (
            {"field": "industry_type", "is": "is_one_of", "value": ["hvac", "roofing"]},
            "the industry type is one of HVAC or Roofing",
        ),
        (
            {"field": "insured_state", "is": "is_not_one_of", "value": ["TX", "OK", "LA"]},
            "the state of the insured's mailing address is not one of TX, OK or LA",
        ),
        (
            {"field": "annual_revenue", "is": "greater_than", "value": "5000000"},
            "the annual revenue is more than $5M",
        ),
        ({"field": "employees", "is": "less_than", "value": "10"}, "the employees is less than 10"),
        ({"field": "sic_code", "is": "is_missing", "value": None}, "the SIC code is missing"),
    ],
)
def test_each_comparison(condition: dict[str, Any], expected: str) -> None:
    said = words(RuleSubject.SUBMISSION, None, [condition], RuleOutcome.CONSIDER)
    assert said == f"When {expected}: Considered."


def test_records_and_several_conditions() -> None:
    assert words(
        RuleSubject.BUILDING,
        Line.PROPERTY,
        [
            {"field": "year_built", "is": "less_than", "value": "1950"},
            {"field": "construction_type", "is": "equals", "value": "joisted_masonry"},
        ],
        RuleOutcome.CONSIDER,
    ) == (
        "On any building (property), when the year built is less than 1950 and the "
        "construction is joisted masonry: Considered."
    )
    assert words(
        RuleSubject.LINE,
        None,
        [{"field": "governing_state", "is": "equals", "value": "TX"}],
        RuleOutcome.CONSIDER,
    ).startswith("On every requested line, when the governing state")
    assert words(
        RuleSubject.CLAIM,
        Line.COMMERCIAL_AUTO,
        [{"field": "incurred", "is": "greater_than", "value": "100000"}],
        RuleOutcome.CONSIDER,
    ) == ("On any commercial auto claim, when the incurred is more than $100,000: Considered.")
