"""Each step of the score, worked out from a submission written here, with no database. The rule
engine says what a rule came to on it, and the hit ratio what a broker's counts come to, so a
test cannot give the score a shape they never return. The figures of a submission named by its
reference are the ones kept in `fixtures/seeded-scores.json`."""

from __future__ import annotations

import json
import uuid
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import pytest
from app.enums import (
    ConfigKind,
    FactStatus,
    Line,
    RuleOutcome,
    RuleResultKind,
    RuleSubject,
    ScoreComponent,
    ScoreState,
    Tier,
)
from app.fact_reads import SubmissionFacts
from app.models import (
    BindModel,
    ConfigVersion,
    Fact,
    GuidePassage,
    Insured,
    Loss,
    NamedInsured,
    Rule,
    RuleResult,
    Submission,
)
from app.rules import catalogue
from app.rules.check import RuleSpec, check_rule
from app.rules.evaluate import run_rule
from app.rules.industry import Industry
from app.rules.values import LINE_LABELS, Read, Reader, Subject
from app.rules.vocabulary import Vocabulary
from app.triage import bind_model as bm
from app.triage import hit_ratio as hr
from app.triage import tiers
from app.triage.score import (
    Fired,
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
from sqlalchemy.orm import Session

GL, AUTO, WC = Line.GENERAL_LIABILITY, Line.COMMERCIAL_AUTO, Line.WORKERS_COMPENSATION
EXCESS, PROPERTY = Line.EXCESS, Line.PROPERTY
PREFER, CONSIDER = RuleOutcome.PREFER, RuleOutcome.CONSIDER
NA, DECLINE = RuleOutcome.NA, RuleOutcome.DECLINE
FLAG, COMMENT = RuleOutcome.FLAG, RuleOutcome.COMMENT
FIRED, DID_NOT_FIRE = RuleResultKind.FIRED, RuleResultKind.DID_NOT_FIRE
UNANSWERED = RuleResultKind.COULD_NOT_EVALUATE
NOT_APPLICABLE = RuleResultKind.NOT_APPLICABLE


def an_id(number: int) -> uuid.UUID:
    return uuid.UUID(int=number)


ORGANISATION, SUBMISSION, INSURED, BROKER = an_id(6), an_id(10), an_id(11), an_id(3)
GUIDE = ConfigVersion(id=an_id(5), number=1)
VOCABULARY = Vocabulary(dict(catalogue.BY_KEY))
AS_OF = date(2026, 11, 14)
# Whatever would ask the database for something fails at once.
NO_DATABASE = cast(Session, None)
# No submission written here gives its revenue.
REVENUE = ("annual_revenue", "less_than", "500000")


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
            Component(ScoreComponent.LIKELIHOOD_TO_BIND, False, Decimal(0)),
            Component(ScoreComponent.PROFITABILITY, False, Decimal(0)),
        ),
        tier_values=dict(tiers.FIRST_VALUES),
    )


def asked_for(
    *lines: Line,
    states: Mapping[Line, str | None] | None = None,
    dropped: Sequence[Line] = (),
    **held: Any,
) -> Submission:
    """A submission for `lines`, each in Texas unless `states` says otherwise, after a person
    dropped those of `dropped`."""
    governing: dict[Line, str | None] = dict.fromkeys(lines, "TX")
    governing |= states or {}
    return Submission(
        id=SUBMISSION,
        organisation_id=ORGANISATION,
        insured=Insured(id=INSURED, organisation_id=ORGANISATION, state="TX", sic_code="5311"),
        received_at=datetime(2026, 11, 14, 15, tzinfo=UTC),
        effective_date=date(2026, 12, 24),
        lines=[line.value for line in lines],
        requested_coverage={
            line.value: {"governing_state": state} for line, state in governing.items()
        },
        dropped_lines=[
            {
                "line": line.value,
                "reason": "Sent elsewhere",
                "user_id": str(an_id(12)),
                "user": "An underwriter",
                "at": "2026-11-14T16:00:00+00:00",
            }
            for line in dropped
        ],
        **held,
    )


def a_fact(
    number: int, subject_type: str, subject_id: uuid.UUID, field: str, status: FactStatus
) -> Fact:
    return Fact(
        id=an_id(number),
        subject_type=subject_type,
        subject_id=subject_id,
        field=field,
        status=status,
    )


class Run:
    """The rules of an appetite guide or a playbook, and what each came to on a submission: the
    rule check takes each rule, and the rule engine runs it."""

    def __init__(
        self,
        on: Submission,
        kind: ConfigKind = ConfigKind.APPETITE_RULES,
        facts: Sequence[Fact] = (),
    ) -> None:
        self.on, self.kind = on, kind
        self.reader = Reader(
            NO_DATABASE,
            on,
            GUIDE if kind == ConfigKind.APPETITE_RULES else None,
            facts=SubmissionFacts(ORGANISATION, SUBMISSION, facts),
        )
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
        *conditions: tuple[str, str, Any],
        came_to: RuleResultKind = FIRED,
        on: RuleSubject | None = None,
        passage: GuidePassage | None = None,
    ) -> Rule:
        """Adds a rule the engine must say `came_to` that. With no condition given it is about
        Texas: the governing state of a line, else the state the insured is in."""
        number = 100 + len(self.rules)
        subject = on or (RuleSubject.LINE if line else RuleSubject.SUBMISSION)
        state = "governing_state" if subject == RuleSubject.LINE else "insured_state"
        taken = check_rule(
            VOCABULARY,
            self.kind,
            RuleSpec(
                name=f"Rule {number}",
                rule_set="Tests",
                applies_to=subject.value,
                line=line.value if line else None,
                conditions=list(conditions) or [(state, "equals", "TX")],
                outcome=outcome.value,
                message=f"Said by rule {number}",
            ),
        )
        found = Rule(
            id=an_id(number),
            ordinal=number,
            name=taken.name,
            rule_set=taken.rule_set,
            applies_to=taken.applies_to,
            line=taken.line,
            conditions=taken.conditions,
            outcome=taken.outcome,
            passage_id=passage.id if passage else None,
            message=taken.message,
        )
        said = run_rule(found, self.reader, VOCABULARY)
        assert said.result == came_to
        self.rules[found.id] = found
        self.results.append(
            RuleResult(
                rule_id=found.id,
                result=said.result,
                subjects=said.subjects,
                missing_fields=said.missing,
                facts_read=said.facts,
            )
        )
        return found


def broker_record(
    binds: int = 0, quotes: int = 0, book: tuple[int, int] = (0, 0), *, synthetic: bool = False
) -> hr.HitRatio:
    """What a broker's binds and quotes come to in a book of so many of each, where another
    broker's are the rest."""
    rest = book[0] - binds, book[1] - quotes
    return hr.hit_ratio(
        NO_DATABASE,
        ORGANISATION,
        BROKER,
        as_of=AS_OF,
        k=Decimal(10),
        min_quotes=10,
        counts={
            BROKER: hr.Counts(binds, quotes, quotes if synthetic else 0),
            an_id(7): hr.Counts(*rest, rest[1] if synthetic else 0),
        },
    )


def playbook_read(run: Run) -> PlaybookRead:
    version = ConfigVersion(id=an_id(2), number=1)
    return PlaybookRead(version, run.rules, run.passages, run.results, [], {}, None)


def model_read(*inputs: dict[str, Any], **changes: Any) -> ModelRead:
    """An approved likelihood model that starts at even odds and reads `inputs`, from a file the
    workbench takes."""
    file: dict[str, Any] = {
        "format": 1,
        "kind": "fitted",
        "name": "Tests",
        "description": "Written for the tests",
        "target": {"event": "bound", "among": "quoted"},
        "fitted_on": {
            "synthetic": False,
            "outcomes": 100,
            "bound": 18,
            "from": "2024-11-14",
            "to": "2026-11-14",
            "source": "Tests",
        },
        "intercept": 0,
        "inputs": inputs,
    }
    if any(bm.REGISTRY[item["name"]].hit_ratio for item in inputs):
        file["hit_ratio"] = {"window_months": 24, "k": 10}
    taken = bm.parse(json.dumps(file).encode())
    values: dict[str, Any] = {
        "version": ConfigVersion(id=an_id(4), number=7),
        "model": BindModel(
            coefficients=taken,
            fitted_on=taken["fitted_on"],
            inputs=[item["name"] for item in taken["inputs"]],
        ),
        "counts": {},
        "days": Read(40),
        "is_renewal": False,
        "broker_kind": "retailer",
    }
    return ModelRead(**(values | changes))


def given(appetite: Run, **changes: Any) -> Inputs:
    """What a scoring of the submission `appetite` ran on would have read, with `changes`."""
    on, reader = appetite.on, appetite.reader
    lines = [Line(x) for x in on.lines if x not in on.dropped]
    retail = Industry("retail", "Retail", "Trade")
    of_industry = Group("industry_type", retail.key, retail.name, hr.Counts(0, 0))
    known = on.insured.sic_code is not None
    values: dict[str, Any] = {
        "submission_id": SUBMISSION,
        "insured_id": INSURED,
        "version": GUIDE,
        "settings": settings(),
        "as_of": AS_OF,
        "vocab": VOCABULARY,
        "industry": retail if known else "no_sic_code",
        "lines": lines,
        "dropped_lines": on.dropped_lines,
        "rules": appetite.rules,
        "passages": appetite.passages,
        "results": appetite.results,
        "only_dropped_lacked": {
            result.rule_id
            for result in appetite.results
            if result.result == UNANSWERED
            and _unknown_only_on_dropped(
                appetite.rules[result.rule_id], result, on.dropped, lines, reader
            )
        },
        "premiums": {},
        "governing_states": {
            line.value: reader.read(
                Subject(RuleSubject.LINE, line.value, line, LINE_LABELS[line.value]),
                "governing_state",
            )
            for line in lines
        },
        "playbook": None,
        "record": broker_record(),
        "broker_name": "Testbrook",
        "model": None,
        "days": Read(40),
        "groups": [
            Group("office", None, None, None),
            of_industry if known else Group("industry_type", None, None, None),
        ],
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
    appetite = Run(asked_for(*outcomes))
    for line, outcome in outcomes.items():
        appetite.rule(outcome, line)
    held = {line.value: tiers.Premium(_amount(amount)) for line, amount in premiums.items()}
    read = given(appetite, premiums=held)
    fired = _rules_that_fired(read)
    rows, _, average = _line_tiers(read, fired)
    gives = {PREFER: "preferred", CONSIDER: "considered", NA: "na", DECLINE: "undesirable"}
    assert [(row["line"], row["tier"]) for row in rows] == [
        (line.value, gives[outcome]) for line, outcome in outcomes.items()
    ]
    found = average.as_dict()
    assert (found["value"], average.tier) == (value, tier)
    assert (found["weighted"], found["why_not_weighted"]) == (
        why_not_weighted is None,
        why_not_weighted,
    )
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


def test_each_line_is_shown_with_its_tier_its_weight_and_why_it_was_left_out() -> None:
    state = "requested_coverage.general_liability.governing_state"
    held = a_fact(40, "submission", SUBMISSION, state, FactStatus.PROPOSED)
    appetite = Run(asked_for(GL, AUTO, WC, EXCESS, states={EXCESS: None}), facts=[held])
    for outcome, line in ((PREFER, GL), (NA, AUTO), (DECLINE, WC)):
        appetite.rule(outcome, line)
    premiums = {GL.value: tiers.Premium(_amount("30000")), WC.value: tiers.Premium(_amount("9000"))}
    read = given(appetite, premiums=premiums)
    rows, _, _ = _line_tiers(read, _rules_that_fired(read))
    shown = ("line", "word", "governing_state", "value", "weight", "left_out", "decline_suggested")
    assert [tuple(row[key] for key in shown) for row in rows] == [
        ("general_liability", "Preferred", "TX", "3", "30000.00", None, False),
        ("commercial_auto", "N/A", "TX", None, None, "N/A", False),
        ("workers_compensation", "Undesirable", "TX", "1", "9000.00", None, True),
        ("excess", "Unknown", None, None, None, "no tier", False),
    ]
    assert [[rule["name"] for rule in row["rules"]] for row in rows] == [
        ["Rule 100"],
        ["Rule 101"],
        ["Rule 102"],
        [],
    ]
    assert [row["governing_state_facts"] for row in rows] == [
        [{"field": state, "status": "proposed"}],
        [],
        [],
        [],
    ]
    assert [row["premium"] and row["premium"]["amount"] for row in rows] == [
        "30000.00",
        None,
        "9000.00",
        None,
    ]


def test_a_rule_that_fired_is_kept_with_what_it_says_and_what_it_rests_on() -> None:
    state = "requested_coverage.general_liability.governing_state"
    held = a_fact(40, "submission", SUBMISSION, state, FactStatus.CONFIRMED)
    appetite = Run(asked_for(GL), facts=[held])
    appetite.rule(PREFER, GL, passage=appetite.passage("Guide!B2"))
    fired = _rules_that_fired(given(appetite))
    assert fired.by_line[GL.value] == [
        {
            "rule_id": str(an_id(100)),
            "name": "Rule 100",
            "rule_set": "Tests",
            "outcome": "prefer",
            "tier": "preferred",
            "word": "Preferred",
            "message": "Said by rule 100",
            "wording": "On general liability, when the governing state is TX: Preferred.",
            "passage": {
                "id": str(an_id(500)),
                "locator": "Guide!B2",
                "text": "Words",
                "context": None,
            },
            "on_submission": False,
            "subjects": ["General liability"],
            "facts": [{"field": state, "status": "confirmed", "fact_id": str(an_id(40))}],
        }
    ]


def test_a_rule_that_did_not_fire_or_does_not_apply_counts_for_nothing() -> None:
    appetite = Run(asked_for(GL))
    appetite.rule(DECLINE, None, ("insured_state", "equals", "OK"), came_to=DID_NOT_FIRE)
    appetite.rule(DECLINE, AUTO, came_to=NOT_APPLICABLE)
    assert _rules_that_fired(given(appetite)) == Fired({GL.value: []}, [], [], set(), False, False)


def test_a_rule_that_sets_a_tier_is_listed_with_what_it_lacked() -> None:
    appetite = Run(asked_for(GL, states={GL: None}))
    appetite.rule(DECLINE, GL, came_to=UNANSWERED)
    appetite.rule(CONSIDER, None, REVENUE, came_to=UNANSWERED)
    appetite.rule(COMMENT, GL, came_to=UNANSWERED)
    fired = _rules_that_fired(given(appetite))
    assert fired.unevaluated == [
        {
            "rule_id": str(an_id(100)),
            "name": "Rule 100",
            "outcome": "decline",
            "word": "Undesirable",
            "line": "general_liability",
            "missing_fields": ["governing_state"],
        },
        {
            "rule_id": str(an_id(101)),
            "name": "Rule 101",
            "outcome": "consider",
            "word": "Considered",
            "line": None,
            "missing_fields": ["annual_revenue"],
        },
    ]
    assert (fired.by_line, fired.on_submission) == ({GL.value: []}, [])


@pytest.mark.parametrize(
    ("auto_in", "came_to"),
    [
        pytest.param("TX", FIRED, id="it fired"),
        pytest.param(None, UNANSWERED, id="it could not be evaluated"),
    ],
)
def test_a_rule_on_a_dropped_line_gives_no_tier(
    auto_in: str | None, came_to: RuleResultKind
) -> None:
    appetite = Run(asked_for(GL, AUTO, states={AUTO: auto_in}, dropped=[AUTO]))
    appetite.rule(PREFER, GL)
    appetite.rule(DECLINE, AUTO, came_to=came_to)
    read = given(appetite)
    fired = _rules_that_fired(read)
    assert list(fired.by_line) == [GL.value]
    assert (fired.on_submission, fired.unevaluated) == ([], [])
    assert not fired.declined_lines and not fired.decline_unknown
    rows, averaged, average = _line_tiers(read, fired)
    assert [(row["line"], row["tier"]) for row in rows] == [(GL.value, "preferred")]
    assert average.tier == Tier.PREFERRED
    # The dropped line is counted among the lines and left out of the average, saying why.
    assert [(x.line, x.tier) for x in averaged] == [
        ("general_liability", Tier.PREFERRED),
        ("commercial_auto", Tier.NONE),
    ]
    assert average.left_out == [
        {"line": "commercial_auto", "label": "Commercial auto", "why": "dropped"}
    ]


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
    be evaluated."""
    appetite = Run(asked_for(GL, AUTO, states={GL: kept_in, AUTO: None}, dropped=[AUTO]))
    in_oklahoma = ("governing_state", "equals", "OK")
    appetite.rule(DECLINE, None, in_oklahoma, on=RuleSubject.LINE, came_to=UNANSWERED)
    worked = _calculate(given(appetite))
    assert worked.state == state
    assert [item["field"] for item in worked.factors["missing"]] == missing


@pytest.mark.parametrize(
    ("in_texas", "by_line", "declined"),
    [
        pytest.param(
            [GL, AUTO, WC, PROPERTY],
            {"general_liability": ["Rule 100"], "property": ["Rule 100"]},
            {"general_liability", "property"},
            id="every line",
        ),
        pytest.param(
            [GL, AUTO],
            {"general_liability": ["Rule 100"], "property": []},
            {"general_liability"},
            id="one line kept and one dropped",
        ),
        pytest.param(
            [AUTO], {"general_liability": [], "property": []}, set(), id="one dropped line alone"
        ),
    ],
)
def test_a_rule_on_every_line_counts_on_the_lines_kept_that_it_fired_on(
    in_texas: list[Line], by_line: dict[str, list[str]], declined: set[str]
) -> None:
    lines = (GL, AUTO, WC, PROPERTY)
    states = {line: "TX" if line in in_texas else "OK" for line in lines}
    appetite = Run(asked_for(*lines, states=states, dropped=[AUTO, WC]))
    appetite.rule(DECLINE, None, on=RuleSubject.LINE)
    fired = _rules_that_fired(given(appetite))
    names = {line: [rule["name"] for rule in rules] for line, rules in fired.by_line.items()}
    assert names == by_line
    assert (fired.on_submission, fired.declined_lines, fired.whole_decline) == ([], declined, False)


@pytest.mark.parametrize(
    ("claims_on", "on_the_line", "listed", "declined"),
    [
        pytest.param(
            [GL, GL],
            [["Claim 0", "Claim 1"]],
            [],
            {"general_liability"},
            id="two on the line kept",
        ),
        pytest.param([WC], [], [(["Claim 0"], False)], set(), id="one on a line not requested"),
        pytest.param([None], [], [(["Claim 0"], False)], set(), id="one that names no line"),
        pytest.param(
            [AUTO, None], [], [], set(), id="one on the dropped line and one that names none"
        ),
    ],
)
def test_a_rule_on_claims_counts_once_on_a_line_they_name(
    claims_on: list[Line | None],
    on_the_line: list[list[str]],
    listed: list[tuple[list[str], bool]],
    declined: set[str],
) -> None:
    claims = [
        Loss(id=an_id(30 + n), line=line, claim_number=str(n), status="open")
        for n, line in enumerate(claims_on)
    ]
    appetite = Run(asked_for(GL, AUTO, dropped=[AUTO], losses=claims))
    appetite.rule(DECLINE, None, ("status", "equals", "open"), on=RuleSubject.CLAIM)
    fired = _rules_that_fired(given(appetite))
    assert [rule["subjects"] for rule in fired.by_line["general_liability"]] == on_the_line
    assert [(rule["subjects"], rule["on_submission"]) for rule in fired.on_submission] == listed
    assert (fired.declined_lines, fired.whole_decline) == (declined, False)


def test_a_rule_on_a_named_insured_alone_is_listed_and_gives_no_tier() -> None:
    second = NamedInsured(id=an_id(20), name="Second Company", relation="subsidiary")
    appetite = Run(asked_for(GL, named_insureds=[second]))
    subsidiary = ("relation", "equals", "subsidiary")
    appetite.rule(DECLINE, None, subsidiary, on=RuleSubject.NAMED_INSURED)
    read = given(appetite)
    fired = _rules_that_fired(read)
    (listed,) = fired.on_submission
    assert (listed["subjects"], listed["on_submission"]) == (
        ["Named insured Second Company"],
        False,
    )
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
    appetite = Run(asked_for(GL, AUTO))
    appetite.rule(PREFER, GL)
    if on_auto is not None:
        appetite.rule(on_auto, AUTO)
    appetite.rule(NA, None)
    worked = _calculate(given(appetite))
    assert [(row["line"], row["tier"]) for row in worked.factors["lines"]] == [
        (GL.value, "na"),
        (AUTO.value, auto_tier),
    ]
    assert (worked.tier, worked.state) == (tier, state)


# -- the flags, the score and the state --------------------------------------------------------

# Bound 7 of 31 against a book average of 18%: (7 + 10 x 0.18) / (31 + 10) is 21.46%.
HISTORY = broker_record(7, 31, (18, 100))
# The book the seeded submissions were scored in.
SEEDED = (35, 88)


@pytest.mark.parametrize(
    ("weights", "flags", "record", "value", "too_little"),
    [
        pytest.param(
            (60, 40), "35.00", broker_record(8, 20, SEEDED), "41.12", None, id="SUB-2026-00005"
        ),
        pytest.param(
            (60, 40), "50.00", broker_record(11, 26, SEEDED), "51.46", None, id="SUB-2026-00014"
        ),
        pytest.param(
            (60, 40),
            "20.00",
            broker_record(1, 3, SEEDED),
            "32.00",
            "not enough history: 3 of the 10 quotes needed",
            id="SUB-2026-00020: too little history",
        ),
        pytest.param(
            (60, 40),
            "60.00",
            broker_record(3, 6, SEEDED),
            "56.00",
            "not enough history: 6 of the 10 quotes needed",
            id="SUB-2026-00041 with a green flag: too little history",
        ),
        pytest.param((50, 50), "35.00", HISTORY, "45.97", None, id="45.965 is rounded half up"),
        pytest.param((0, 0), "35.00", HISTORY, None, None, id="no weight, so no score"),
    ],
)
def test_the_score_is_the_average_of_its_components_by_weight(
    weights: tuple[int, int],
    flags: str,
    record: hr.HitRatio,
    value: str | None,
    too_little: str | None,
) -> None:
    read = given(Run(asked_for(GL)), settings=settings(*weights), record=record)
    components = _components(read, Decimal(flags))
    found = _weighted_score(components)
    assert found == (None if value is None else Decimal(value))
    # A ticked component that cannot be worked out counts as 50 and says why.
    of_flags, of_history, *_ = components
    assert (of_flags["counts_as"], of_flags["counts_as_50_because"]) == (flags, None)
    assert of_history["counts_as_50_because"] == too_little
    if too_little is not None:
        assert (of_history["value"], of_history["counts_as"]) == (None, "50.00")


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
    on = asked_for(GL)
    playbook = Run(on, ConfigKind.PLAYBOOK)
    for state in ("OK", "LA", "NM", "AR", "CO", "KS")[:passages]:
        elsewhere = ("governing_state", "is_not", state)
        playbook.rule(colour, GL, elsewhere, passage=playbook.passage(state))
    read = given(Run(on), playbook=playbook_read(playbook))
    counted = _playbook_flags(read)
    found, flags = _flag_score(read, counted)
    assert (found, flags["value"]) == (Decimal(value), value)
    assert flags["passages_counted"] == len(counted) == passages
    assert flags["green" if colour == PREFER else "red"] == passages


def test_a_repeated_rule_counts_once_and_a_passage_of_both_colours_is_red() -> None:
    on = asked_for(GL)
    playbook = Run(on, ConfigKind.PLAYBOOK)
    first, second, both = (playbook.passage(x) for x in ("1.1", "2.1", "3.1"))
    playbook.rule(FLAG, GL, passage=first)
    playbook.rule(FLAG, GL, passage=second)
    not_oklahoma = ("governing_state", "is_not", "OK")
    playbook.rule(PREFER, GL, not_oklahoma, passage=both)
    playbook.rule(FLAG, GL, not_oklahoma, passage=both)
    read = given(Run(on), playbook=playbook_read(playbook))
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


def test_a_playbook_rule_on_a_dropped_line_flags_nothing() -> None:
    on = asked_for(GL, AUTO, dropped=[AUTO])
    playbook = Run(on, ConfigKind.PLAYBOOK)
    playbook.rule(FLAG, AUTO, passage=playbook.passage("1.1"))
    assert _playbook_flags(given(Run(on), playbook=playbook_read(playbook))) == []


@pytest.mark.parametrize(
    ("fired", "unanswered", "weight", "state"),
    [
        pytest.param(
            (DECLINE, None),
            DECLINE,
            100,
            ScoreState.NEEDS_INFORMATION,
            id="an unanswered decline comes before one that fired",
        ),
        pytest.param(
            (DECLINE, GL),
            None,
            0,
            ScoreState.DECLINE_SUGGESTED,
            id="every line undesirable comes before a missing score",
        ),
        pytest.param((PREFER, GL), None, 0, ScoreState.NEEDS_INFORMATION, id="no score"),
        pytest.param((PREFER, GL), CONSIDER, 100, ScoreState.SCORED, id="scored"),
    ],
)
def test_the_state_is_the_first_that_holds(
    fired: tuple[RuleOutcome, Line | None],
    unanswered: RuleOutcome | None,
    weight: int,
    state: ScoreState,
) -> None:
    appetite = Run(asked_for(GL))
    appetite.rule(*fired)
    if unanswered is not None:
        appetite.rule(unanswered, None, REVENUE, came_to=UNANSWERED)
    read = given(appetite, settings=settings(weight))
    found = _rules_that_fired(read)
    _, averaged, _ = _line_tiers(read, found)
    assert _state(read, found, averaged, _weighted_score(_components(read, Decimal(50)))) == state


@pytest.mark.parametrize(
    ("lines", "kept"),
    [
        pytest.param(
            [GL, AUTO], [("general_liability", "undesirable", True)], id="one of two lines dropped"
        ),
        pytest.param([AUTO], [], id="every line dropped"),
    ],
)
def test_a_decline_of_the_submission_stands_when_a_line_is_dropped(
    lines: list[Line], kept: list[tuple[str, str, bool]]
) -> None:
    """A rule on the submission names no line, so it is never about a dropped line alone."""
    appetite = Run(asked_for(*lines, dropped=[AUTO]))
    appetite.rule(DECLINE, None)
    worked = _calculate(given(appetite))
    assert worked.state == ScoreState.DECLINE_SUGGESTED
    # The dropped line is left out, and only the lines kept take the decline.
    rows = worked.factors["lines"]
    assert [(row["line"], row["tier"], row["decline_suggested"]) for row in rows] == kept
    assert [(x["line"], x["why"]) for x in worked.factors["tier"]["left_out"]] == [
        ("commercial_auto", "dropped")
    ]


def test_a_value_several_rules_lack_is_listed_once_with_how_many() -> None:
    on = asked_for(GL)
    on.insured.sic_code = None
    appetite = Run(on)
    years = ("years_in_business", "less_than", "3")
    retail = ("industry_type", "equals", "retail")
    appetite.rule(CONSIDER, GL, REVENUE, years, came_to=UNANSWERED)
    appetite.rule(DECLINE, GL, REVENUE, came_to=UNANSWERED)
    appetite.rule(CONSIDER, None, retail, came_to=UNANSWERED)
    read = given(appetite)
    missing = _missing_values(read, _rules_that_fired(read).unevaluated)
    assert [(m["label"], m["rules"], m["blocks_decline"]) for m in missing] == [
        ("Annual revenue", 2, True),
        ("Years in business", 1, False),
        ("Industry type (no SIC code)", 1, False),
    ]


# -- the likelihood to bind --------------------------------------------------------------------

RECORD_WORDS = (
    "Testbrook bound 7 of 31 quotes in the last 24 months (23%). Book average 18%. "
    "Adjusted ratio 21%."
)
OFFICE = {"name": "office_hit_ratio_vs_book", "encoding": "linear", "coefficient": 0.02}
RENEWAL = {
    "name": "is_renewal",
    "encoding": "categorical",
    "reference": "no",
    "levels": {"yes": 0.4},
}
BROKER_KIND = {
    "name": "broker_kind",
    "encoding": "categorical",
    "reference": "retailer",
    "levels": {"wholesaler": 0.1},
}


def likelihood(read: Inputs) -> dict[str, Any]:
    return _likelihood_to_bind(read, _components(read, Decimal(50)))


@pytest.mark.parametrize(
    ("binds", "quotes", "level", "helps", "words"),
    [
        pytest.param(7, 31, "above_average", True, RECORD_WORDS, id="above the book"),
        pytest.param(
            9,
            50,
            "average",
            None,
            "Testbrook bound 9 of 50 quotes in the last 24 months (18%). Book average 18%. "
            "Adjusted ratio 18%.",
            id="the same as the book",
        ),
        pytest.param(
            3,
            20,
            "average",
            False,
            "Testbrook bound 3 of 20 quotes in the last 24 months (15%). Book average 18%. "
            "Adjusted ratio 16%.",
            id="a little under the book",
        ),
    ],
)
def test_with_no_model_the_likelihood_is_the_broker_s_record(
    binds: int, quotes: int, level: str, helps: bool | None, words: str
) -> None:
    record = broker_record(binds, quotes, (18, 100))
    found = likelihood(given(Run(asked_for(GL)), record=record))
    assert (found["level"], found["helps"]) == (level, helps)
    assert (found["words"], found["model"]) == (words, None)


def test_a_factor_just_below_50_counts_against_the_broker() -> None:
    record = broker_record(11, 40, (74, 269))
    assert record.factor == Decimal("49.99")
    assert likelihood(given(Run(asked_for(GL)), record=record))["helps"] is False


@pytest.mark.parametrize(
    ("record", "book_average", "level", "helps"),
    [
        (broker_record(11, 30, (40, 100)), "40%", "high", True),
        (broker_record(14, 30, (50, 100)), "50%", "average", None),
        (broker_record(17, 30, (60, 100)), "60%", "low", False),
    ],
)
def test_a_model_that_can_be_worked_out_sets_the_level_and_which_way_it_helps(
    record: hr.HitRatio, book_average: str, level: str, helps: bool | None
) -> None:
    # The broker's own record reads average and against, whatever the model says.
    assert (record.level, record.factor) == ("average", Decimal("45.00"))
    found = likelihood(given(Run(asked_for(GL)), record=record, model=model_read(RENEWAL)))
    assert (found["level"], found["helps"]) == (level, helps)
    assert found["words"] == (
        "The likelihood model (version 7) gives a 50% chance that a quote binds, against a "
        f"book average of {book_average}."
    )


def test_the_model_reads_an_office_against_the_whole_book() -> None:
    mine, other = an_id(8), an_id(9)
    counts = {mine: hr.Counts(6, 10), other: hr.Counts(12, 90)}
    read = given(
        Run(asked_for(GL)),
        record=HISTORY,
        model=model_read(OFFICE, counts={OFFICE["name"]: ("office", mine, counts)}),
        groups=[
            Group("office", mine, "Austin", counts[mine]),
            Group("industry_type", "retail", "Retail", hr.Counts(0, 0)),
        ],
    )
    # The book bound 18 of 100, and the office (6 + 10 x 0.18) / (10 + 10): 21 points over it.
    (office,) = likelihood(read)["model"]["inputs"]
    assert (office["value"], office["term"]) == (21.0, "0.4200")
    assert office["behind"] == {
        "binds": 6,
        "quotes": 10,
        "ratio": "0.60",
        "adjusted_ratio": "0.3900",
        "book_average": "0.1800",
        "window_months": 24,
        "k": "10",
    }


def test_a_model_that_lacks_an_input_says_so_and_the_broker_s_record_stands() -> None:
    of_no_office = {None: hr.Counts(18, 100)}
    model = model_read(OFFICE, counts={OFFICE["name"]: ("office", None, of_no_office)})
    found = likelihood(given(Run(asked_for(GL)), record=HISTORY, model=model))
    assert (found["model"]["evaluated"], found["level"]) == (False, "above_average")
    assert found["helps"] is True
    assert found["words"] == (
        f"{RECORD_WORDS} The likelihood model (version 7) could not be evaluated (Office's hit "
        "ratio against the book: no office to look up), so the broker's adjusted ratio stands."
    )


def test_a_submission_with_no_office_shows_that_record_as_unknown() -> None:
    read = given(
        Run(asked_for(GL)),
        record=HISTORY,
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
    model = model_read(BROKER_KIND, broker_kind=None)
    found = likelihood(given(Run(asked_for(GL)), broker_name=None, model=model))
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
    on = asked_for(GL, PROPERTY)
    appetite, playbook = Run(on), Run(on, ConfigKind.PLAYBOOK)
    appetite.rule(DECLINE, GL).name = "Equipment and Party Rental: general liability"
    appetite.rule(CONSIDER, PROPERTY).name = "Equipment and Party Rental: property"
    claims = playbook.rule(FLAG, GL, passage=playbook.passage("Synthetic Playbook!D5"))
    claims.message = "Three or more general liability claims in five years"
    read = given(
        appetite,
        settings=settings(flags=60, hit_ratio=40),
        premiums={
            line.value: tiers.Premium(
                _amount(amount),
                "the workbench's reader",
                fact_id=str(an_id(number)),
                confirmed=False,
            )
            for line, amount, number in ((GL, "58000", 41), (PROPERTY, "28300", 42))
        },
        playbook=playbook_read(playbook),
        broker_name="Lodestar Row Insurance Agency",
        record=broker_record(8, 20, SEEDED, synthetic=True),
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
    on = asked_for(GL, AUTO, dropped=[AUTO])
    on.insured.year_established = 2001
    state = "requested_coverage.{}.governing_state"
    facts = [
        a_fact(40, "insured", INSURED, "year_established", FactStatus.CONFIRMED),
        a_fact(41, "submission", SUBMISSION, state.format(GL.value), FactStatus.PROPOSED),
        a_fact(42, "submission", SUBMISSION, state.format(AUTO.value), FactStatus.PROPOSED),
    ]
    appetite = Run(on, facts=facts)
    appetite.rule(PREFER, GL)
    appetite.rule(COMMENT, None, ("year_established", "greater_than", "2000"))
    appetite.rule(DECLINE, AUTO)
    worked = _calculate(given(appetite))
    assert (worked.state, worked.tier) == (ScoreState.SCORED, Tier.PREFERRED)
    assert worked.reads == [
        ("insured", INSURED, "sic_code"),
        ("insured", INSURED, "year_established"),
        ("submission", SUBMISSION, "effective_date"),
        ("submission", SUBMISSION, "lines"),
        ("submission", SUBMISSION, "requested_coverage.commercial_auto.governing_state"),
        ("submission", SUBMISSION, "requested_coverage.general_liability.expiring_premium"),
        ("submission", SUBMISSION, "requested_coverage.general_liability.governing_state"),
    ]
    assert worked.factors["facts_read"] == {"confirmed": 1, "proposed": 2}
