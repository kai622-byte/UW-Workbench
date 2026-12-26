"""Each step of the score, worked out from values written here, with no database. The figures
of a submission named by its reference are the ones kept in `fixtures/seeded-scores.json`."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

import pytest
from app.enums import Line, RuleOutcome, RuleResultKind, RuleSubject, ScoreComponent, Tier
from app.models import GuidePassage, Rule, RuleResult
from app.rules import catalogue
from app.rules.values import Read
from app.rules.vocabulary import Vocabulary
from app.triage import tiers
from app.triage.score import Inputs, _amount, _line_tiers, _rules_that_fired
from app.triage.settings import Component, Settings

GL, AUTO, WC = Line.GENERAL_LIABILITY, Line.COMMERCIAL_AUTO, Line.WORKERS_COMPENSATION
EXCESS, PROPERTY = Line.EXCESS, Line.PROPERTY
PREFER, CONSIDER = RuleOutcome.PREFER, RuleOutcome.CONSIDER
NA, DECLINE = RuleOutcome.NA, RuleOutcome.DECLINE


def an_id(number: int) -> uuid.UUID:
    return uuid.UUID(int=number)


def settings(flags: int = 100, hit_ratio: int | None = None) -> Settings:
    return Settings(
        version_id=an_id(1),
        number=1,
        structure=2,
        points_prefer=Decimal(10),
        points_flag=Decimal(15),
        hit_ratio_k=Decimal(10),
        hit_ratio_min_quotes=10,
        components=(
            Component(ScoreComponent.FLAGS, True, Decimal(flags)),
            Component(ScoreComponent.HIT_RATIO, hit_ratio is not None, Decimal(hit_ratio or 0)),
        ),
        tier_values=dict(tiers.FIRST_VALUES),
    )


class Appetite:
    """Appetite rules and what each came to, as the evaluator would hand them over."""

    def __init__(self) -> None:
        self.rules: dict[uuid.UUID, Rule] = {}
        self.passages: dict[uuid.UUID, GuidePassage] = {}
        self.results: list[RuleResult] = []

    def rule(
        self,
        outcome: RuleOutcome,
        line: Line | None,
        *,
        came_to: RuleResultKind = RuleResultKind.FIRED,
        on: RuleSubject | None = None,
        subjects: Sequence[dict[str, Any]] | None = None,
        missing: Sequence[str] = (),
    ) -> Rule:
        number = 100 + len(self.rules)
        found = Rule(
            id=an_id(number),
            ordinal=number,
            name=f"Rule {number}",
            rule_set="Tests",
            applies_to=on or (RuleSubject.LINE if line else RuleSubject.SUBMISSION),
            line=line,
            conditions=[{"field": "governing_state", "is": "equals", "value": "TX"}],
            outcome=outcome,
            message=f"Said by rule {number}",
        )
        held = [{"line": line.value, "label": line.value}] if line else []
        self.rules[found.id] = found
        self.results.append(
            RuleResult(
                rule_id=found.id,
                result=came_to,
                subjects=list(held if subjects is None else subjects),
                missing_fields=list(missing),
                facts_read=[],
            )
        )
        return found


def given(appetite: Appetite, lines: Sequence[Line], **changes: Any) -> Inputs:
    """What a scoring of `lines` in Texas would have read, with `changes`."""
    values: dict[str, Any] = {
        "settings": settings(),
        "vocab": Vocabulary(dict(catalogue.BY_KEY)),
        "lines": list(lines),
        "dropped_lines": [],
        "rules": appetite.rules,
        "passages": appetite.passages,
        "results": appetite.results,
        "only_dropped_lacked": set(),
        "premiums": {},
        "governing_states": {x.value: Read("tx") for x in lines},
    }
    return Inputs(**(values | changes))


# -- the rules that fired, and each line's tier ------------------------------------------------


@pytest.mark.parametrize(
    ("outcomes", "premiums", "value", "tier", "why_not_weighted"),
    [
        pytest.param(
            {GL: DECLINE, PROPERTY: CONSIDER},
            {GL: "58000", PROPERTY: "28300"},
            "1.33",
            Tier.UNDESIRABLE,
            None,
            id="SUB-2026-00005: the premiums pull the average to the undesirable line",
        ),
        pytest.param(
            {GL: NA, AUTO: CONSIDER, WC: PREFER},
            {AUTO: "148800", WC: "95600"},
            "2.39",
            Tier.CONSIDERED,
            None,
            id="SUB-2026-00014: a line that is N/A is left out",
        ),
        pytest.param(
            {GL: DECLINE, WC: CONSIDER, EXCESS: NA},
            {GL: "19500", WC: "19500"},
            "1.50",
            Tier.UNDESIRABLE,
            None,
            id="SUB-2026-00017: halfway between two takes the lower",
        ),
        pytest.param(
            {GL: CONSIDER, EXCESS: DECLINE, PROPERTY: PREFER},
            {GL: "41000", EXCESS: "12000"},
            "2.00",
            Tier.CONSIDERED,
            "property has no expiring premium",
            id="SUB-2026-00042: one premium missing, so each line weighs the same",
        ),
    ],
)
def test_the_submission_s_tier_is_the_average_of_its_lines(
    outcomes: dict[Line, RuleOutcome],
    premiums: dict[Line, str],
    value: str,
    tier: Tier,
    why_not_weighted: str | None,
) -> None:
    appetite = Appetite()
    for line, outcome in outcomes.items():
        appetite.rule(outcome, line)
    held = {line.value: tiers.Premium(Decimal(amount)) for line, amount in premiums.items()}
    read = given(appetite, list(outcomes), premiums=held)
    fired = _rules_that_fired(read)
    rows, _, average = _line_tiers(read, fired)
    assert {row["line"]: row["tier"] for row in rows} == {
        line.value: tiers.of_outcome(outcome).value for line, outcome in outcomes.items()
    }
    found = average.as_dict()
    assert (found["value"], average.tier) == (value, tier)
    assert (found["weighted"], found["why_not_weighted"]) == (
        why_not_weighted is None,
        why_not_weighted,
    )
    # A line says the state it was read in, as two capitals.
    assert {row["governing_state"] for row in rows} == {"TX"}
    # The lines a rule suggests declining, which is not a decline of the submission.
    declined = {line.value for line, outcome in outcomes.items() if outcome == DECLINE}
    assert (fired.declined_lines, fired.whole_decline) == (declined, False)


@pytest.mark.parametrize(
    ("held", "read"),
    [("100.005", "100.00"), ("100.015", "100.02"), ("100.0051", "100.01"), ("n/k", None)],
)
def test_a_premium_is_read_to_the_cent_and_a_half_goes_to_the_even_cent(
    held: str, read: str | None
) -> None:
    assert _amount(held) == (None if read is None else Decimal(read))


def test_a_rule_on_a_dropped_line_gives_no_tier() -> None:
    appetite = Appetite()
    appetite.rule(PREFER, GL)
    appetite.rule(DECLINE, AUTO)
    appetite.rule(DECLINE, None, came_to=RuleResultKind.COULD_NOT_EVALUATE, missing=["x"])
    lacked_by_the_dropped_line = appetite.results[-1].rule_id
    read = given(
        appetite,
        [GL],
        dropped_lines=[{"line": AUTO.value, "reason": "Sent elsewhere"}],
        only_dropped_lacked={lacked_by_the_dropped_line},
    )
    fired = _rules_that_fired(read)
    assert list(fired.by_line) == [GL.value]
    assert (fired.on_submission, fired.unevaluated) == ([], [])
    assert not fired.declined_lines and not fired.decline_unknown
    rows, averaged, average = _line_tiers(read, fired)
    assert [(row["line"], row["tier"]) for row in rows] == [(GL.value, "preferred")]
    assert average.tier == Tier.PREFERRED
    # The dropped line is counted among the lines and left out of the average, saying why.
    assert [x.line for x in averaged] == [GL.value, AUTO.value]
    assert [(x["line"], x["why"]) for x in average.left_out] == [(AUTO.value, "dropped")]


def test_a_rule_on_a_named_insured_alone_is_listed_and_gives_no_tier() -> None:
    appetite = Appetite()
    appetite.rule(
        DECLINE, None, on=RuleSubject.NAMED_INSURED, subjects=[{"label": "A named insured"}]
    )
    read = given(appetite, [GL])
    fired = _rules_that_fired(read)
    (listed,) = fired.on_submission
    assert (listed["subjects"], listed["on_submission"]) == (["A named insured"], False)
    assert not fired.whole_decline and not fired.declined_lines
    rows, _, average = _line_tiers(read, fired)
    assert [(row["tier"], row["rules"]) for row in rows] == [("none", [])]
    assert average.tier == Tier.NONE


def test_a_rule_on_the_submission_counts_on_every_line_and_the_worst_rule_stands() -> None:
    appetite = Appetite()
    appetite.rule(PREFER, GL)
    appetite.rule(NA, None)
    read = given(appetite, [GL, AUTO])
    rows, _, average = _line_tiers(read, _rules_that_fired(read))
    assert [row["tier"] for row in rows] == ["na", "na"]
    assert average.tier == Tier.NA
