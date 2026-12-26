"""Each step of the score, worked out from values written here, with no database. The figures
of a submission named by its reference are the ones kept in `fixtures/seeded-scores.json`."""

from __future__ import annotations

import json
import uuid
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from app.enums import (
    Line,
    RuleOutcome,
    RuleResultKind,
    RuleSubject,
    ScoreComponent,
    ScoreState,
    Tier,
)
from app.models import BindModel, ConfigVersion, GuidePassage, Rule, RuleResult
from app.rules import catalogue
from app.rules.industry import Industry
from app.rules.values import Read, Reader
from app.rules.vocabulary import Vocabulary
from app.triage import hit_ratio as hr
from app.triage import tiers
from app.triage.score import (
    Group,
    Inputs,
    ModelRead,
    PlaybookRead,
    _amount,
    _calculate,
    _components,
    _flag_score,
    _likelihood_to_bind,
    _line_tiers,
    _missing_values,
    _playbook_flags,
    _records,
    _rules_that_fired,
    _state,
    _unknown_only_on_dropped,
    _weighted_score,
)
from app.triage.settings import Component, Settings

GL, AUTO, WC = Line.GENERAL_LIABILITY, Line.COMMERCIAL_AUTO, Line.WORKERS_COMPENSATION
EXCESS, PROPERTY = Line.EXCESS, Line.PROPERTY
PREFER, CONSIDER = RuleOutcome.PREFER, RuleOutcome.CONSIDER
NA, DECLINE, FLAG = RuleOutcome.NA, RuleOutcome.DECLINE, RuleOutcome.FLAG
UNANSWERED = RuleResultKind.COULD_NOT_EVALUATE
AUTO_DROPPED = {"line": AUTO.value, "reason": "Sent elsewhere"}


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


class Run:
    """The rules of an appetite guide or a playbook, and what each came to on the submission."""

    def __init__(self) -> None:
        self.rules: dict[uuid.UUID, Rule] = {}
        self.passages: dict[uuid.UUID, GuidePassage] = {}
        self.results: list[RuleResult] = []

    def passage(self, locator: str) -> GuidePassage:
        found = GuidePassage(id=an_id(500 + len(self.passages)), locator=locator, text="Words")
        self.passages[found.id] = found
        return found

    def rule(
        self,
        outcome: RuleOutcome,
        line: Line | None,
        *,
        came_to: RuleResultKind = RuleResultKind.FIRED,
        on: RuleSubject | None = None,
        subjects: Sequence[dict[str, Any]] | None = None,
        missing: Sequence[str] = (),
        passage: GuidePassage | None = None,
        state: str = "TX",
        facts: Sequence[dict[str, Any]] = (),
    ) -> Rule:
        number = 100 + len(self.rules)
        found = Rule(
            id=an_id(number),
            ordinal=number,
            name=f"Rule {number}",
            rule_set="Tests",
            applies_to=on or (RuleSubject.LINE if line else RuleSubject.SUBMISSION),
            line=line,
            conditions=[{"field": "governing_state", "is": "equals", "value": state}],
            outcome=outcome,
            passage_id=passage.id if passage else None,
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
                facts_read=list(facts),
            )
        )
        return found


def broker_record(factor: str | None = None, **changes: Any) -> hr.HitRatio:
    """A broker's record that counts as `factor`, or one with no history."""
    values: dict[str, Any] = {
        "broker_id": an_id(3),
        "binds": 0,
        "quotes": 0,
        "ratio": None,
        "adjusted_ratio": None,
        "book_average": None,
        "book_binds": 0,
        "book_quotes": 0,
        "book_synthetic": 0,
        "enough_history": factor is not None,
        "min_quotes": 10,
        "k": Decimal(10),
        "since": date(2024, 11, 14),
        "until": date(2026, 11, 14),
        "factor": None if factor is None else Decimal(factor),
        "level": hr.level(None if factor is None else Decimal(factor)),
    }
    return hr.HitRatio(**(values | changes))


def playbook_read(run: Run) -> PlaybookRead:
    version = ConfigVersion(id=an_id(2), number=1)
    return PlaybookRead(version, run.rules, run.passages, run.results, [], {}, None)


def model_read(*inputs: dict[str, Any], **changes: Any) -> ModelRead:
    """An approved likelihood model that starts at even odds and reads `inputs`."""
    values: dict[str, Any] = {
        "version": ConfigVersion(id=an_id(4), number=7),
        "model": BindModel(coefficients={"intercept": 0, "inputs": inputs}, fitted_on={}),
        "counts": {},
        "days": Read(40),
        "is_renewal": False,
        "broker_kind": "retailer",
    }
    return ModelRead(**(values | changes))


def given(appetite: Run, lines: Sequence[Line], **changes: Any) -> Inputs:
    """What a scoring of `lines` in Texas would have read, with `changes`."""
    values: dict[str, Any] = {
        "submission_id": an_id(10),
        "insured_id": an_id(11),
        "version": ConfigVersion(id=an_id(5), number=1),
        "settings": settings(),
        "as_of": date(2026, 11, 14),
        "vocab": Vocabulary(dict(catalogue.BY_KEY)),
        "industry": Industry("retail", "Retail", "Trade"),
        "lines": list(lines),
        "dropped_lines": [],
        "rules": appetite.rules,
        "passages": appetite.passages,
        "results": appetite.results,
        "only_dropped_lacked": set(),
        "premiums": {},
        "governing_states": {x.value: Read("tx") for x in lines},
        "playbook": None,
        "record": broker_record(),
        "broker_name": "Testbrook",
        "model": None,
        "days": Read(40),
        "groups": [],
        "notes": [],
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
    appetite = Run()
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
    appetite = Run()
    appetite.rule(PREFER, GL)
    appetite.rule(DECLINE, AUTO)
    appetite.rule(DECLINE, AUTO, came_to=UNANSWERED, missing=["governing_state"])
    read = given(appetite, [GL], dropped_lines=[AUTO_DROPPED])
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


@pytest.mark.parametrize(
    ("kept_in", "state", "missing"),
    [
        pytest.param("TX", ScoreState.SCORED, [], id="the line kept names its state"),
        pytest.param(
            None,
            ScoreState.NEEDS_INFORMATION,
            ["governing_state"],
            id="the line kept names none either",
        ),
    ],
)
def test_a_rule_on_every_line_is_left_out_when_only_the_dropped_line_lacks_its_value(
    kept_in: str | None, state: ScoreState, missing: list[str]
) -> None:
    """Auto was dropped and names no state, so a decline in Oklahoma on every line could not
    be evaluated. Whether that leaves the score is asked of the reading part, never supplied."""
    appetite = Run()
    decline = appetite.rule(
        DECLINE,
        None,
        on=RuleSubject.LINE,
        state="OK",
        came_to=UNANSWERED,
        missing=["governing_state"],
    )
    held = Read(kept_in)
    reader = cast(Reader, SimpleNamespace(read=lambda subject, field: held))
    (result,) = appetite.results
    left_out = _unknown_only_on_dropped(decline, result, {AUTO.value}, [GL], reader)
    read = given(
        appetite,
        [GL],
        dropped_lines=[AUTO_DROPPED],
        only_dropped_lacked={decline.id} if left_out else set(),
        governing_states={GL.value: held},
    )
    worked = _calculate(read)
    assert worked.state == state
    assert [item["field"] for item in worked.factors["missing"]] == missing


def test_a_rule_on_a_named_insured_alone_is_listed_and_gives_no_tier() -> None:
    appetite = Run()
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


@pytest.mark.parametrize(
    ("on_auto", "auto_tier", "tier", "state"),
    [
        pytest.param(None, "na", Tier.NA, ScoreState.SCORED, id="auto has no rule of its own"),
        pytest.param(
            DECLINE,
            "undesirable",
            Tier.UNDESIRABLE,
            ScoreState.DECLINE_SUGGESTED,
            id="auto's own rule is worse than the submission's",
        ),
    ],
)
def test_a_rule_on_the_submission_counts_on_every_line_and_the_worst_rule_stands(
    on_auto: RuleOutcome | None, auto_tier: str, tier: Tier, state: ScoreState
) -> None:
    appetite = Run()
    appetite.rule(PREFER, GL)
    if on_auto is not None:
        appetite.rule(on_auto, AUTO)
    appetite.rule(NA, None)
    worked = _calculate(given(appetite, [GL, AUTO]))
    assert {row["line"]: row["tier"] for row in worked.factors["lines"]} == {
        GL.value: "na",
        AUTO.value: auto_tier,
    }
    assert (worked.tier, worked.state) == (tier, state)


# -- the flags, the score and the state --------------------------------------------------------


@pytest.mark.parametrize(
    ("weights", "flags", "hit_ratio", "value"),
    [
        pytest.param((60, 40), "35.00", "50.30", "41.12", id="SUB-2026-00005"),
        pytest.param((60, 40), "50.00", "53.66", "51.46", id="SUB-2026-00014"),
        pytest.param((60, 40), "20.00", None, "32.00", id="SUB-2026-00020: too little history"),
        pytest.param(
            (60, 40),
            "60.00",
            None,
            "56.00",
            id="SUB-2026-00041 with a green flag: too little history",
        ),
        pytest.param((50, 50), "35.00", "50.286", "42.65", id="rounded, averaged, half up"),
        pytest.param((0, 0), "35.00", "50.30", None, id="no weight, so no score"),
    ],
)
def test_the_score_is_the_average_of_its_components_by_weight(
    weights: tuple[int, int], flags: str, hit_ratio: str | None, value: str | None
) -> None:
    history = broker_record(hit_ratio, quotes=4, book_average=Decimal("0.3"))
    read = given(Run(), [GL], settings=settings(*weights), record=history)
    components = _components(read, Decimal(flags))
    found = _weighted_score(components)
    assert found == (None if value is None else Decimal(value))
    # A ticked component that cannot be worked out counts as 50 and says why.
    (of_flags, of_history) = components
    assert (of_flags["counts_as"], of_flags["counts_as_50_because"]) == (flags, None)
    if hit_ratio is None:
        assert (of_history["value"], of_history["counts_as"]) == (None, "50.00")
        assert of_history["counts_as_50_because"] == (
            "not enough history: 4 of the 10 quotes needed"
        )


@pytest.mark.parametrize(
    ("colour", "passages", "value"),
    [
        pytest.param(FLAG, 0, "50.00", id="nothing flagged"),
        pytest.param(FLAG, 1, "35.00", id="one red"),
        pytest.param(FLAG, 4, "0.00", id="never below 0"),
        pytest.param(PREFER, 6, "100.00", id="never above 100"),
    ],
)
def test_the_flag_score_starts_at_50_and_is_held_between_0_and_100(
    colour: RuleOutcome, passages: int, value: str
) -> None:
    playbook = Run()
    for state in ("TX", "OK", "LA", "NM", "AR", "CO")[:passages]:
        playbook.rule(colour, GL, passage=playbook.passage(state), state=state)
    read = given(Run(), [GL], playbook=playbook_read(playbook))
    counted = _playbook_flags(read)
    found, flags = _flag_score(read, counted)
    assert (found, flags["value"]) == (Decimal(value), value)
    assert flags["passages_counted"] == len(counted) == passages
    assert flags["green" if colour == PREFER else "red"] == passages


def test_a_repeated_rule_counts_once_and_a_passage_of_both_colours_is_red() -> None:
    playbook = Run()
    first, second, both = (playbook.passage(x) for x in ("1.1", "2.1", "3.1"))
    playbook.rule(FLAG, GL, passage=first)
    playbook.rule(FLAG, GL, passage=second)
    playbook.rule(PREFER, GL, passage=both, state="OK")
    playbook.rule(FLAG, GL, passage=both, state="OK")
    read = given(Run(), [GL], playbook=playbook_read(playbook))
    flags = _playbook_flags(read)
    assert [(f["passage_words"], f["colour"], f["points"], f["confirmation"]) for f in flags] == [
        (
            "playbook passage 1.1 and playbook passage 2.1",
            "red",
            "-15.00",
            "from a rule on the record",
        ),
        ("playbook passage 2.1", "red", None, "counted once with playbook passage 1.1"),
        ("playbook passage 3.1", "red", "-15.00", "from a rule on the record"),
    ]
    assert _flag_score(read, flags)[0] == Decimal("20.00")


@pytest.mark.parametrize(
    ("fired", "unanswered", "weight", "state"),
    [
        pytest.param(
            [(DECLINE, None)],
            DECLINE,
            100,
            ScoreState.NEEDS_INFORMATION,
            id="an unanswered decline comes before one that fired",
        ),
        pytest.param(
            [(DECLINE, GL)],
            None,
            0,
            ScoreState.DECLINE_SUGGESTED,
            id="every line undesirable comes before a missing score",
        ),
        pytest.param([(PREFER, GL)], None, 0, ScoreState.NEEDS_INFORMATION, id="no score"),
        pytest.param([(PREFER, GL)], CONSIDER, 100, ScoreState.SCORED, id="scored"),
    ],
)
def test_the_state_is_the_first_that_holds(
    fired: list[tuple[RuleOutcome, Line | None]],
    unanswered: RuleOutcome | None,
    weight: int,
    state: ScoreState,
) -> None:
    appetite = Run()
    for outcome, line in fired:
        appetite.rule(outcome, line)
    if unanswered is not None:
        appetite.rule(unanswered, None, came_to=UNANSWERED, missing=["annual_revenue"])
    lines = [line for _, line in fired if line]
    read = given(appetite, lines, settings=settings(weight))
    found = _rules_that_fired(read)
    _, averaged, _ = _line_tiers(read, found)
    assert _state(read, found, averaged, _weighted_score(_components(read, Decimal(50)))) == state


@pytest.mark.parametrize(
    "kept",
    [pytest.param([GL], id="one of two lines dropped"), pytest.param([], id="every line dropped")],
)
def test_a_decline_of_the_submission_stands_when_a_line_is_dropped(kept: list[Line]) -> None:
    """A rule on the submission names no line, so it is never about a dropped line alone."""
    appetite = Run()
    appetite.rule(DECLINE, None)
    worked = _calculate(given(appetite, kept, dropped_lines=[AUTO_DROPPED]))
    assert worked.state == ScoreState.DECLINE_SUGGESTED
    # The dropped line is left out, and only the lines kept take the decline.
    assert [row["line"] for row in worked.factors["lines"]] == [line.value for line in kept]
    assert [(x["line"], x["why"]) for x in worked.factors["tier"]["left_out"]] == [
        (AUTO.value, "dropped")
    ]


def test_a_value_several_rules_lack_is_listed_once_with_how_many() -> None:
    appetite = Run()
    revenue, years = "annual_revenue", "years_in_business"
    appetite.rule(CONSIDER, GL, came_to=UNANSWERED, missing=[revenue, years])
    appetite.rule(DECLINE, GL, came_to=UNANSWERED, missing=[revenue])
    appetite.rule(CONSIDER, None, came_to=UNANSWERED, missing=["industry_type"])
    read = given(appetite, [GL], industry="no_sic_code")
    missing = _missing_values(read, _rules_that_fired(read).unevaluated)
    assert [(m["label"], m["rules"], m["blocks_decline"]) for m in missing] == [
        ("Annual revenue", 2, True),
        ("Years in business", 1, False),
        ("Industry type (no SIC code)", 1, False),
    ]


# -- the likelihood to bind --------------------------------------------------------------------

# Bound 7 of 31 against a book average of 18%: (7 + 10 x 0.18) / (31 + 10) is 21.46%.
HISTORY: dict[str, Any] = {
    "binds": 7,
    "quotes": 31,
    "ratio": Decimal(7) / 31,
    "adjusted_ratio": Decimal("0.2146"),
    "book_average": Decimal("0.18"),
    "book_binds": 18,
    "book_quotes": 100,
}
RECORD_WORDS = (
    "Testbrook bound 7 of 31 quotes in the last 24 months (23%). Book average 18%. "
    "Adjusted ratio 21%."
)
OFFICE = {"name": "office_hit_ratio_vs_book", "encoding": "linear", "coefficient": 0.02}


def likelihood(read: Inputs) -> dict[str, Any]:
    return _likelihood_to_bind(read, _components(read, Decimal(50)))


@pytest.mark.parametrize(
    ("factor", "level", "helps"),
    [("56.93", "above_average", True), ("50.00", "average", None), ("49.99", "average", False)],
)
def test_with_no_model_the_likelihood_is_the_broker_s_record(
    factor: str, level: str, helps: bool | None
) -> None:
    found = likelihood(given(Run(), [GL], record=broker_record(factor, **HISTORY)))
    assert (found["level"], found["helps"]) == (level, helps)
    assert (found["words"], found["model"]) == (RECORD_WORDS, None)


@pytest.mark.parametrize(
    ("book_average", "level", "helps"),
    [("0.40", "high", True), ("0.50", "average", None), ("0.60", "low", False)],
)
def test_a_model_that_can_be_worked_out_sets_the_level_and_which_way_it_helps(
    book_average: str, level: str, helps: bool | None
) -> None:
    # The broker's own record reads average and against, whatever the model says.
    history = broker_record("49.00", book_average=Decimal(book_average))
    found = likelihood(given(Run(), [GL], record=history, model=model_read()))
    assert (found["level"], found["helps"]) == (level, helps)
    assert found["words"] == (
        "The likelihood model (version 7) gives a 50% chance that a quote binds, against a "
        f"book average of {Decimal(book_average):.0%}."
    )


def test_the_model_reads_an_office_against_the_whole_book() -> None:
    mine, other = an_id(8), an_id(9)
    counts = {mine: hr.Counts(6, 10), other: hr.Counts(0, 10)}
    model = model_read(OFFICE, counts={OFFICE["name"]: ("office", mine, counts)})
    history = broker_record("56.93", **HISTORY)
    found = likelihood(given(Run(), [GL], record=history, model=model))["model"]
    # The book bound 6 of 20, and the office (6 + 10 x 0.30) / (10 + 10): 15 points over it.
    (office,) = found["inputs"]
    assert (office["value"], office["term"]) == (15.0, "0.3000")
    assert office["behind"] == {
        "binds": 6,
        "quotes": 10,
        "ratio": "0.60",
        "adjusted_ratio": "0.4500",
        "book_average": "0.3000",
        "window_months": 24,
        "k": "10",
    }


def test_a_model_that_lacks_an_input_says_so_and_the_broker_s_record_stands() -> None:
    model = model_read(OFFICE, counts={OFFICE["name"]: ("office", None, {})})
    history = broker_record("56.93", **HISTORY)
    found = likelihood(given(Run(), [GL], record=history, model=model))
    assert (found["model"]["evaluated"], found["level"]) == (False, "above_average")
    assert found["helps"] is True
    assert found["words"] == (
        f"{RECORD_WORDS} The likelihood model (version 7) could not be evaluated (Office's hit "
        "ratio against the book: no office to look up), so the broker's adjusted ratio stands."
    )


def test_a_submission_with_no_office_shows_that_record_as_unknown() -> None:
    read = given(
        Run(),
        [GL],
        record=broker_record("56.93", **HISTORY),
        groups=[
            Group("office", None, None, None),
            Group("industry_type", "retail", "Retail", hr.Counts(6, 12)),
        ],
    )
    broker, office, industry = _records(read)
    assert (office["unknown"], office["name"], office["quotes"]) == (True, None, 0)
    assert (office["ratio"], office["level"]) == (None, None)
    assert [(r["name"], r["binds"], r["quotes"], r["ratio"]) for r in (broker, industry)] == [
        ("Testbrook", 7, 31, "0.23"),
        ("Retail", 6, 12, "0.50"),
    ]


def test_with_no_broker_the_words_name_none_and_the_model_lacks_its_kind() -> None:
    kind = {"name": "broker_kind", "encoding": "categorical", "reference": "retailer", "levels": {}}
    read = given(Run(), [GL], broker_name=None, model=model_read(kind, broker_kind=None))
    found = likelihood(read)
    assert found["words"] == (
        "This broker bound 0 of 0 quotes in the last 24 months. No quotes in the book to compare "
        "with. Not enough history: fewer than 10 quotes. The likelihood model (version 7) could "
        "not be evaluated (Broker kind: no broker), so the broker's adjusted ratio stands."
    )
    assert (found["hit_ratio"]["broker"], found["records"][0]["name"]) == ("This broker", None)
    assert (found["level"], found["level_words"]) == (None, "Not enough history")


# -- the whole of it ---------------------------------------------------------------------------


def test_a_submission_written_by_hand_comes_to_what_was_saved_for_it() -> None:
    fixture = Path(__file__).parent / "fixtures/seeded-scores.json"
    saved = json.loads(fixture.read_text())["sample"]["SUB-2026-00005"]
    appetite, playbook = Run(), Run()
    appetite.rule(DECLINE, GL).name = "Equipment and Party Rental: general liability"
    appetite.rule(CONSIDER, PROPERTY).name = "Equipment and Party Rental: property"
    claims = playbook.rule(FLAG, GL, passage=playbook.passage("Synthetic Playbook!D5"))
    claims.message = "Three or more general liability claims in five years"
    read = given(
        appetite,
        [GL, PROPERTY],
        settings=settings(flags=60, hit_ratio=40),
        premiums={
            GL.value: tiers.Premium(Decimal("58000"), confirmed=False),
            PROPERTY.value: tiers.Premium(Decimal("28300"), confirmed=False),
        },
        playbook=playbook_read(playbook),
        broker_name="Lodestar Row Insurance Agency",
        record=broker_record(
            "50.30",
            binds=8,
            quotes=20,
            ratio=Decimal("0.4"),
            adjusted_ratio=Decimal("0.3992"),
            book_average=Decimal("0.3977"),
            book_binds=35,
            book_quotes=88,
            book_synthetic=88,
        ),
    )
    worked = _calculate(read)
    assert (worked.state, worked.tier) == (saved["state"], saved["tier"])
    assert str(worked.value) == saved["score"]
    assert worked.factors["tier"]["value"] == saved["average"]["value"]
    # What a reason links to is saved by its kind, without the id.
    assert [
        {key: reason[key] for key in ("text", "helps", "factor")}
        | {"link": reason["link"].partition(":")[0]}
        for reason in worked.factors["reasons"]
    ] == saved["reasons"]


def test_the_values_read_include_those_of_rules_that_gave_no_tier() -> None:
    years = {"subject_type": "insured", "subject_id": str(an_id(11)), "field": "years_in_business"}
    fleet = {"subject_type": "submission", "subject_id": str(an_id(10)), "field": "fleet_size"}
    appetite = Run()
    appetite.rule(PREFER, GL)
    appetite.rule(RuleOutcome.RECOMMEND, None, facts=[years | {"status": "confirmed"}])
    appetite.rule(DECLINE, AUTO, facts=[fleet])
    worked = _calculate(given(appetite, [GL], dropped_lines=[AUTO_DROPPED]))
    assert (worked.state, worked.tier) == (ScoreState.SCORED, Tier.PREFERRED)
    assert worked.reads == [
        ("insured", an_id(11), "sic_code"),
        ("insured", an_id(11), "years_in_business"),
        ("submission", an_id(10), "effective_date"),
        ("submission", an_id(10), "fleet_size"),
        ("submission", an_id(10), "lines"),
        ("submission", an_id(10), "requested_coverage.general_liability.expiring_premium"),
        ("submission", an_id(10), "requested_coverage.general_liability.governing_state"),
    ]
    assert worked.factors["facts_read"] == {"confirmed": 1, "proposed": 1}
