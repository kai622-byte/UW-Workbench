"""The priority score from a table of cases (contract section 6, plan section 9b): each
factor, a factor left out and its weight shared, the hit-ratio worked example, the cap,
the lowest tier among lines, a missing governing state, the three states, the tier, the
points of a rule and of a passage, the likelihood level at each boundary, and reasons
worded by code that each lead to their evidence."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation, localcontext
from typing import Any

import pytest
from app.enums import (
    ConfigKind,
    Decision,
    EvaluationTrigger,
    Line,
    OutcomeKind,
    OutcomeSource,
    PassageDisposition,
    PassageKind,
    RuleOrigin,
    RuleOutcome,
    RuleSubject,
    ScoreState,
    Stage,
    Tier,
    VersionOrigin,
    VersionStatus,
)
from app.models import (
    Broker,
    ConfigVersion,
    GuidePassage,
    IndustryType,
    Insured,
    Outcome,
    Rule,
    SicMapping,
    Submission,
    User,
)
from app.rules.evaluate import evaluate
from app.triage import hit_ratio as hr
from app.triage import profitability
from app.triage.score import Worked, work_out
from app.triage.settings import Settings
from sqlalchemy import select
from sqlalchemy.orm import Session

AS_OF = date(2026, 11, 16)
EFFECTIVE = date(2027, 1, 1)
GL, AUTO, EXCESS = Line.GENERAL_LIABILITY, Line.COMMERCIAL_AUTO, Line.EXCESS


def settings(**changes: Any) -> Settings:
    """The first settings (contract P15), with `changes`."""
    values: dict[str, Any] = {
        "version_id": uuid.uuid4(),
        "number": 1,
        "weight_appetite": Decimal(50),
        "weight_profitability": Decimal(30),
        "weight_hit_ratio": Decimal(20),
        "points_prefer": Decimal(10),
        "points_flag": Decimal(15),
        "tier_points": {"1": Decimal(90), "2": Decimal(65), "3": Decimal(40), "4": Decimal(15)},
        "hit_ratio_k": Decimal(10),
        "hit_ratio_min_quotes": 10,
    }
    values.update(changes)
    return Settings(**values)


# -- building blocks ------------------------------------------------------------------


class Book:
    """A test appetite version (superseded, so it runs without displacing the seeded one),
    a broker of its own with no history, and a profitability table of its own."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.organisation_id = db.scalars(select(Broker.organisation_id).limit(1)).one()
        self.user = db.scalars(select(User).limit(1)).one()
        self.broker = Broker(
            organisation_id=self.organisation_id,
            name="Testbrook Brokerage",
            appointed=True,
            street="1 Test Row",
            city="Austin",
            state="TX",
            postal_code="78701",
        )
        db.add(self.broker)
        number = 500 + len(db.scalars(select(ConfigVersion.id)).all())
        self.version = ConfigVersion(
            organisation_id=self.organisation_id,
            kind=ConfigKind.APPETITE_RULES,
            number=number,
            status=VersionStatus.SUPERSEDED,
            origin=VersionOrigin.MANUAL,
        )
        db.add(self.version)
        db.flush()
        for key, name, code in (("hvac", "HVAC", "1711"), ("restaurants", "Restaurants", "5812")):
            db.add(
                IndustryType(
                    organisation_id=self.organisation_id,
                    version_id=self.version.id,
                    key=key,
                    name=name,
                    segment="Test",
                )
            )
            db.add(
                SicMapping(
                    organisation_id=self.organisation_id,
                    version_id=self.version.id,
                    sic_code=code,
                    industry_type_key=key,
                )
            )
        db.flush()
        self.passages: dict[str, GuidePassage] = {}

    def passage(self, locator: str) -> uuid.UUID:
        if locator not in self.passages:
            found = GuidePassage(
                organisation_id=self.organisation_id,
                version_id=self.version.id,
                ordinal=len(self.passages) + 1,
                kind=PassageKind.TABLE_CELL,
                locator=locator,
                text=locator,
                disposition=PassageDisposition.UNDECIDED,
            )
            self.db.add(found)
            self.db.flush()
            self.passages[locator] = found
        return self.passages[locator].id

    def rule(
        self,
        outcome: RuleOutcome,
        line: Line | None,
        industry: str = "hvac",
        *,
        points: int | None = None,
        passage: str | None = None,
        conditions: list[dict[str, Any]] | None = None,
    ) -> Rule:
        ordinal = 1 + len(
            self.db.scalars(select(Rule.id).where(Rule.version_id == self.version.id)).all()
        )
        found = Rule(
            organisation_id=self.organisation_id,
            version_id=self.version.id,
            passage_id=self.passage(passage) if passage else None,
            ordinal=ordinal,
            name=f"{industry}: {line.value if line else 'submission'} {ordinal}",
            rule_set="Tests",
            applies_to=RuleSubject.LINE if line else RuleSubject.SUBMISSION,
            line=line,
            conditions=conditions
            or [{"field": "industry_type", "is": "equals", "value": industry}],
            outcome=outcome,
            message={"prefer": "Preferred", "decline": "Undesirable"}.get(outcome.value, "Note"),
            points=Decimal(points) if points is not None else None,
            origin=RuleOrigin.MANUAL,
            decision=Decision.CONFIRMED,
            decided_by_user_id=self.user.id,
            decided_at=datetime.now(UTC),
        )
        self.db.add(found)
        self.db.flush()
        return found

    def table(self, *rows: tuple[Line, str, str, str]) -> None:
        text = "line,state,industry_type,tier,note\n" + "".join(
            f"{line.value},{state},{key},{tier},Test\n" for line, state, key, tier in rows
        )
        profitability.load(self.db, self.organisation_id, text.encode(), "test.csv", synthetic=True)

    def submission(
        self, lines: list[Line], *, sic: str | None = "1711", states: dict[Line, str] | None = None
    ) -> Submission:
        insured = Insured(
            organisation_id=self.organisation_id,
            legal_name=f"Test insured {uuid.uuid4().hex[:6]}",
            sic_code=sic,
            state="TX",
        )
        self.db.add(insured)
        self.db.flush()
        states = dict.fromkeys(lines, "TX") if states is None else states
        found = Submission(
            organisation_id=self.organisation_id,
            reference=f"T-{uuid.uuid4().hex[:8]}",
            insured_id=insured.id,
            broker_id=self.broker.id,
            lines=[x.value for x in lines],
            effective_date=EFFECTIVE,
            stage=Stage.CLEARED,
            received_at=datetime(2026, 11, 1, tzinfo=UTC),
            requested_coverage={
                x.value: ({"governing_state": states[x]} if x in states else {}) for x in lines
            },
        )
        self.db.add(found)
        self.db.flush()
        self.db.refresh(found)
        return found

    def history(self, quotes: int, binds: int) -> None:
        """Quoted (and some bound) submissions from this broker within the 24 months."""
        for n in range(quotes):
            old = self.submission([GL])
            old.stage = Stage.BOUND if n < binds else Stage.LOST
            day = AS_OF - timedelta(days=30 + n)
            self.db.add(
                Outcome(
                    organisation_id=self.organisation_id,
                    submission_id=old.id,
                    kind=OutcomeKind.QUOTED,
                    occurred_on=day,
                    source=OutcomeSource.SYNTHETIC_HISTORY,
                )
            )
            self.db.add(
                Outcome(
                    organisation_id=self.organisation_id,
                    submission_id=old.id,
                    kind=OutcomeKind.BOUND if n < binds else OutcomeKind.LOST,
                    occurred_on=day + timedelta(days=5),
                    source=OutcomeSource.SYNTHETIC_HISTORY,
                )
            )
        self.db.flush()

    def score(self, submission: Submission, s: Settings | None = None) -> Worked:
        self.db.expire(submission)
        evaluation = evaluate(self.db, submission, self.version, EvaluationTrigger.TRIAGE)
        return work_out(self.db, submission, evaluation, s or settings(), as_of=AS_OF)


def factor(worked: Worked, key: str) -> dict[str, Any]:
    found: dict[str, Any] = next(f for f in worked.factors["factors"] if f["key"] == key)
    return found


def value(worked: Worked, key: str) -> Decimal | None:
    raw = factor(worked, key)["value"]
    return None if raw is None else Decimal(raw)


@pytest.fixture
def book(db: Session) -> Book:
    return Book(db)


# -- the hit ratio ------------------------------------------------------------------------


def test_the_plans_worked_example_scores_60() -> None:
    """Plan 9b: with a book average of 18%, an adjusted ratio of 23% scores 60."""
    assert hr.factor(Decimal("0.23"), Decimal("0.18")) == Decimal(60)
    assert hr.factor(Decimal("0.18"), Decimal("0.18")) == Decimal(50)
    assert hr.factor(Decimal("0.13"), Decimal("0.18")) == Decimal(40)


@pytest.mark.parametrize(
    ("adjusted", "expected"),
    [("0.60", 75), ("0.31", 75), ("0.30", 74), ("0.00", 25), ("0.05", 25), ("0.06", 26)],
)
def test_the_cap_holds_the_hit_ratio_between_25_and_75(adjusted: str, expected: int) -> None:
    assert hr.factor(Decimal(adjusted), Decimal("0.18")) == Decimal(expected)


@pytest.mark.parametrize(
    ("factor_value", "level"),
    [
        ("25", "low"),
        ("34.99", "low"),
        ("35", "below_average"),
        ("44.99", "below_average"),
        ("45", "average"),
        ("50", "average"),
        ("55", "average"),
        ("55.01", "above_average"),
        ("65", "above_average"),
        ("65.01", "high"),
        ("75", "high"),
    ],
)
def test_the_likelihood_to_bind_level_at_each_boundary(factor_value: str, level: str) -> None:
    assert hr.level(Decimal(factor_value)) == level


def test_a_brokers_record_counts_quotes_and_binds_over_24_months(db: Session, book: Book) -> None:
    book.history(quotes=31, binds=7)
    # A quote older than 24 months is not counted.
    old = book.submission([GL])
    db.add(
        Outcome(
            organisation_id=book.organisation_id,
            submission_id=old.id,
            kind=OutcomeKind.QUOTED,
            occurred_on=AS_OF - timedelta(days=800),
            source=OutcomeSource.SYNTHETIC_HISTORY,
        )
    )
    db.flush()
    record = hr.hit_ratio(
        db, book.organisation_id, book.broker.id, as_of=AS_OF, k=Decimal(10), min_quotes=10
    )
    assert (record.binds, record.quotes) == (7, 31)
    whole = hr.book(db, book.organisation_id, AS_OF)
    average = Decimal(whole.binds) / Decimal(whole.quotes)
    assert record.book_average == average
    assert record.adjusted_ratio == (7 + 10 * average) / (31 + 10)
    assert record.enough_history and record.factor is not None
    words = hr.record_words(book.broker.name, record)
    assert words.startswith("Testbrook Brokerage bound 7 of 31 quotes in the last 24 months (23%).")
    assert "Book average" in words


def test_below_the_minimum_the_record_is_not_enough_history(db: Session, book: Book) -> None:
    book.history(quotes=9, binds=5)
    record = hr.hit_ratio(
        db, book.organisation_id, book.broker.id, as_of=AS_OF, k=Decimal(10), min_quotes=10
    )
    assert (record.binds, record.quotes, record.enough_history) == (5, 9, False)
    assert record.factor is None and record.level is None
    assert "Not enough history" in hr.record_words("Testbrook", record)


# The adjusted ratio is worked out in one function (`hr.adjusted_ratio`), which the
# broker's record, a group's record and the likelihood model's inputs all call.


def test_the_adjusted_ratio_draws_a_record_toward_the_book_average() -> None:
    average = Decimal("0.2")
    adjusted = hr.adjusted_ratio(hr.Counts(7, 31), average, Decimal(10))
    assert adjusted == (7 + 10 * average) / (31 + 10)
    # With no quotes of its own a record sits at the book average; with k at zero it
    # is the record's own ratio.
    assert hr.adjusted_ratio(hr.Counts(0, 0), average, Decimal(10)) == average
    assert hr.adjusted_ratio(hr.Counts(1, 4), average, Decimal(0)) == Decimal("0.25")


def test_an_empty_book_gives_no_adjusted_ratio(db: Session) -> None:
    # A book with no quotes has no average: there is nothing to draw a record toward,
    # whatever its own counts, and missing is not zero.
    assert hr.Counts(0, 0).ratio is None
    assert hr.adjusted_ratio(hr.Counts(3, 12), None, Decimal(10)) is None
    group = hr.record_of("office", hr.Counts(3, 12), hr.Counts(0, 0), Decimal(10), 10)
    assert group.adjusted_ratio is None and not group.enough_history
    assert group.factor is None and group.level is None
    # The broker's record says the same, from counts handed in (no quote read).
    broker_id = uuid.uuid4()
    record = hr.hit_ratio(
        db, uuid.uuid4(), broker_id, as_of=AS_OF, k=Decimal(10), min_quotes=10, counts={}
    )
    assert record.book_average is None and record.adjusted_ratio is None
    assert not record.enough_history and record.factor is None and record.level is None
    assert "No quotes in the book to compare with" in hr.record_words("Testbrook", record)


def test_a_zero_denominator_gives_no_adjusted_ratio(db: Session) -> None:
    # No quotes and k at zero: quotes + k is zero, so there is nothing to divide by.
    average = Decimal("0.2")
    assert hr.adjusted_ratio(hr.Counts(0, 0), average, Decimal(0)) is None
    assert hr.adjusted_ratio(hr.Counts(0, 2), average, Decimal(-2)) is None
    # A k that is not a number gives no ratio either, never a figure: with the decimal
    # trap off every comparison with it is false, so the guard must not rest on "<= 0".
    with localcontext() as context:
        context.traps[InvalidOperation] = False
        assert hr.adjusted_ratio(hr.Counts(1, 3), average, Decimal("NaN")) is None
        group = hr.record_of("office", hr.Counts(1, 3), hr.Counts(1, 5), Decimal("NaN"), 0)
        assert group.adjusted_ratio is None and not group.enough_history
        assert group.factor is None and group.level is None
    # Even with a minimum of no quotes, the record has no ratio and no factor.
    group = hr.record_of("office", hr.Counts(0, 0), hr.Counts(1, 5), Decimal(0), 0)
    assert group.adjusted_ratio is None and not group.enough_history
    assert group.factor is None and group.level is None
    broker_id, other = uuid.uuid4(), uuid.uuid4()
    record = hr.hit_ratio(
        db,
        uuid.uuid4(),
        broker_id,
        as_of=AS_OF,
        k=Decimal(0),
        min_quotes=0,
        counts={other: hr.Counts(1, 5)},
    )
    assert record.book_average == Decimal("0.2")
    assert record.adjusted_ratio is None and not record.enough_history
    assert record.factor is None and record.level is None


# -- the factors ----------------------------------------------------------------------------


def test_each_factor_and_a_factor_left_out_shares_its_weight(book: Book) -> None:
    book.rule(RuleOutcome.PREFER, GL, passage="Grid!B2")
    book.table((GL, "TX", "hvac", "2"))
    worked = book.score(book.submission([GL]))
    assert worked.state == ScoreState.SCORED
    assert value(worked, "appetite") == Decimal(60)
    assert value(worked, "profitability") == Decimal(65)
    hit = factor(worked, "hit_ratio")
    assert hit["value"] is None and hit["left_out_because"].startswith("not enough history")
    # 50 and 30 share the left-out 20: 62.5 and 37.5.
    assert Decimal(factor(worked, "appetite")["weight_used"]) == Decimal("62.50")
    assert Decimal(factor(worked, "profitability")["weight_used"]) == Decimal("37.50")
    assert Decimal(hit["weight_used"]) == 0
    assert worked.value == Decimal("61.88")  # (60 x 50 + 65 x 30) / 80


@pytest.mark.parametrize(
    ("weights", "expected"),
    [((100, 0, 0), Decimal(60)), ((0, 100, 0), Decimal(65)), ((1, 1, 0), Decimal("62.50"))],
)
def test_a_factor_alone(book: Book, weights: tuple[int, int, int], expected: Decimal) -> None:
    book.rule(RuleOutcome.PREFER, GL)
    book.table((GL, "TX", "hvac", "2"))
    s = settings(
        weight_appetite=Decimal(weights[0]),
        weight_profitability=Decimal(weights[1]),
        weight_hit_ratio=Decimal(weights[2]),
    )
    assert book.score(book.submission([GL]), s).value == expected


def test_the_hit_ratio_factor_is_used_with_enough_history(book: Book) -> None:
    book.history(quotes=20, binds=10)
    book.rule(RuleOutcome.COMMENT, GL)
    book.table((GL, "TX", "hvac", "2"))
    worked = book.score(book.submission([GL]))
    hit = value(worked, "hit_ratio")
    assert hit is not None and hit > 50  # 50% against a lower book average
    assert worked.factors["likelihood"]["level"] in ("above_average", "high")
    assert worked.factors["likelihood"]["helps"] is True
    assert Decimal(factor(worked, "hit_ratio")["weight_used"]) == Decimal(20)


def test_profitability_is_the_lowest_tier_among_the_lines(book: Book) -> None:
    book.table((GL, "TX", "hvac", "1"), (AUTO, "TX", "hvac", "3"))
    worked = book.score(book.submission([GL, AUTO]))
    assert value(worked, "profitability") == Decimal(40)
    lines = {x["line"]: x["profitability"] for x in worked.factors["lines"]}
    assert (lines["general_liability"]["tier"], lines["commercial_auto"]["tier"]) == ("1", "3")
    assert lines["commercial_auto"]["lowest"] and not lines["general_liability"]["lowest"]
    assert lines["commercial_auto"]["row"]["state"] == "TX"


def test_a_missing_governing_state_has_no_tier(book: Book) -> None:
    book.table((GL, "TX", "hvac", "1"), (AUTO, "TX", "hvac", "4"))
    worked = book.score(book.submission([GL, AUTO], states={GL: "TX"}))
    lines = {x["line"]: x["profitability"] for x in worked.factors["lines"]}
    assert lines["commercial_auto"]["why_none"] == "governing state missing"
    assert lines["commercial_auto"]["tier"] is None
    # The mailing address is never used in its place (P9): only GL has a tier.
    assert value(worked, "profitability") == Decimal(90)


def test_a_line_with_no_row_shows_no_tier(book: Book) -> None:
    book.table((GL, "TX", "restaurants", "1"))
    worked = book.score(book.submission([GL]))
    assert worked.factors["lines"][0]["profitability"]["why_none"] == "no tier"
    assert factor(worked, "profitability")["left_out_because"] == "no requested line has a tier"


# -- the three states and the tier ------------------------------------------------------------


def test_one_undesirable_line_stays_ranked_loses_points_once_and_is_adverse(book: Book) -> None:
    book.rule(RuleOutcome.DECLINE, GL, passage="Grid!B2")
    book.rule(RuleOutcome.PREFER, AUTO, passage="Grid!C2")
    worked = book.score(book.submission([GL, AUTO]))
    assert worked.state == ScoreState.SCORED
    assert worked.tier == Tier.ADVERSE
    assert value(worked, "appetite") == Decimal(45)  # 50 - 15 + 10
    lines = {x["line"]: x for x in worked.factors["lines"]}
    assert lines["general_liability"]["decline_suggested"] is True
    assert lines["general_liability"]["tier"] == "adverse"
    assert lines["commercial_auto"]["tier"] == "attractive"
    texts = [r["text"] for r in worked.factors["reasons"]]
    assert any("suggested: decline this line" in t for t in texts)


def test_every_line_undesirable_suggests_a_decline_in_place_of_a_score(book: Book) -> None:
    book.rule(RuleOutcome.DECLINE, GL)
    book.rule(RuleOutcome.DECLINE, AUTO)
    worked = book.score(book.submission([GL, AUTO]))
    assert (worked.state, worked.value, worked.tier) == (
        ScoreState.DECLINE_SUGGESTED,
        None,
        Tier.ADVERSE,
    )


def test_a_decline_rule_on_the_submission_suggests_a_decline(book: Book) -> None:
    book.rule(RuleOutcome.DECLINE, None)
    worked = book.score(book.submission([GL, AUTO]))
    assert worked.state == ScoreState.DECLINE_SUGGESTED
    assert worked.factors["reasons"][0]["text"].startswith("Decline suggested")


def test_no_sic_code_needs_information(book: Book) -> None:
    book.rule(RuleOutcome.DECLINE, GL)
    book.rule(RuleOutcome.PREFER, AUTO)
    worked = book.score(book.submission([GL, AUTO], sic=None))
    assert (worked.state, worked.value) == (ScoreState.NEEDS_INFORMATION, None)
    missing = worked.factors["missing"]
    assert [m["field"] for m in missing] == ["industry_type"]
    assert missing[0]["blocks_decline"] is True
    assert "no SIC code" in missing[0]["label"]
    assert worked.factors["industry"]["missing"] == "no_sic_code"


def test_a_sic_code_not_in_the_mapping_needs_information(book: Book) -> None:
    book.rule(RuleOutcome.DECLINE, GL)
    worked = book.score(book.submission([GL], sic="0100"))
    assert worked.state == ScoreState.NEEDS_INFORMATION
    assert worked.factors["industry"]["missing"] == "not_in_mapping"


def test_a_comment_moves_nothing(book: Book) -> None:
    book.rule(RuleOutcome.COMMENT, GL)  # N/A for this class
    book.rule(RuleOutcome.COMMENT, None)  # the class commentary
    worked = book.score(book.submission([GL]))
    assert value(worked, "appetite") == Decimal(50)
    assert worked.tier == Tier.NONE
    assert worked.factors["lines"][0]["tier"] == "note"
    assert worked.factors["submission_rules"][0]["word"] == "Note"


def test_a_rules_own_points_are_used_in_place_of_the_default(book: Book) -> None:
    book.rule(RuleOutcome.PREFER, GL, points=25)
    book.rule(RuleOutcome.FLAG, AUTO, points=5)
    worked = book.score(book.submission([GL, AUTO]))
    assert value(worked, "appetite") == Decimal(70)  # 50 + 25 - 5
    assert worked.tier == Tier.CAUTION


def test_rules_sharing_a_passage_count_once(book: Book) -> None:
    book.rule(RuleOutcome.PREFER, GL, passage="Grid!B2")
    book.rule(RuleOutcome.PREFER, EXCESS, passage="Grid!B2")
    worked = book.score(book.submission([GL, EXCESS]))
    assert value(worked, "appetite") == Decimal(60)
    counted = [e["counted"] for x in worked.factors["lines"] for e in x["rules"]]
    assert sorted(counted) == [False, True]


def test_appetite_fit_is_held_between_0_and_100(book: Book) -> None:
    for line in (GL, AUTO, EXCESS):
        book.rule(RuleOutcome.PREFER, line, points=40)
    worked = book.score(book.submission([GL, AUTO, EXCESS]))
    assert value(worked, "appetite") == Decimal(100)


# -- the reasons --------------------------------------------------------------------------------


def test_reasons_are_worded_by_code_and_each_leads_to_its_evidence(book: Book) -> None:
    book.rule(RuleOutcome.DECLINE, GL, passage="Grid!B2")
    book.rule(RuleOutcome.PREFER, AUTO, passage="Grid!C2")
    book.table((GL, "TX", "hvac", "2"), (AUTO, "TX", "hvac", "3"))
    worked = book.score(book.submission([GL, AUTO]))
    reasons = worked.factors["reasons"]
    rule_ids = {e["rule_id"] for x in worked.factors["lines"] for e in x["rules"]}
    lines = {x["line"] for x in worked.factors["lines"]}
    for reason in reasons:
        kind, _, target = reason["link"].partition(":")
        assert kind in ("rule", "profitability", "broker", "missing"), reason
        if kind == "rule":
            assert target in rule_ids
        if kind == "profitability":
            assert target in lines
    # The queue shows the first three: two of appetite and book fit, one likelihood to bind.
    assert [r["factor"] for r in reasons[:3]][2] == "hit_ratio"
    assert reasons[0]["helps"] is False and "Adverse" in reasons[0]["text"]
    # A rule in plain words is the code's, with its passage and the facts it read.
    gl = next(x for x in worked.factors["lines"] if x["line"] == "general_liability")
    rule = gl["rules"][0]
    assert rule["wording"].startswith("On general liability, when the industry type is HVAC")
    assert rule["passage"]["locator"] == "Grid!B2"
    assert rule["facts"] == [] or {f["status"] for f in rule["facts"]} <= {"proposed", "confirmed"}


def test_a_decline_rule_that_cannot_be_evaluated_needs_information_first(book: Book) -> None:
    """Contract section 6: any decline rule that could not be evaluated means needs
    information, even when known decline rules cover every line."""
    book.rule(RuleOutcome.DECLINE, GL)
    unknown = [{"field": "annual_revenue", "is": "greater_than", "value": "1000000"}]
    book.rule(RuleOutcome.DECLINE, None, conditions=unknown)
    worked = book.score(book.submission([GL]))
    assert worked.state == ScoreState.NEEDS_INFORMATION
    assert [m["field"] for m in worked.factors["missing"]] == ["annual_revenue"]


def test_the_record_says_when_it_rests_on_the_synthetic_history(db: Session, book: Book) -> None:
    book.history(quotes=12, binds=4)
    record = hr.hit_ratio(
        db, book.organisation_id, book.broker.id, as_of=AS_OF, k=Decimal(10), min_quotes=10
    )
    # The seeded book also holds a few quotes a person recorded after the hand-off.
    assert record.book_synthetic > 0
    words = hr.record_words("Testbrook", record)
    assert record.book_synthetic < record.book_quotes
    assert f"{record.book_synthetic} of the book's quotes are from the synthetic" in words
