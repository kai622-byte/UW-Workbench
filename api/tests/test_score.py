"""The three readings from a table of cases (depth contract section 20, plan section 9b):
a line's tier from one rule and from two, the submission's tier as their average, the
flag score from 50 moved by red and green flags once per passage, the components and a
ticked one that cannot be worked out counting as 50, the hit-ratio worked example, the
cap, the likelihood to bind level at each boundary, the three states, and reasons worded by code
that each lead to their evidence."""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation, localcontext
from pathlib import Path
from typing import Any

import pytest
from app.enums import (
    ConfigKind,
    Decision,
    EvaluationTrigger,
    Evidence,
    FlagColour,
    GuideNoteKind,
    Line,
    OutcomeKind,
    OutcomeSource,
    PassageDisposition,
    PassageKind,
    RuleOrigin,
    RuleOutcome,
    RuleSubject,
    ScoreComponent,
    ScoreState,
    SpottedFlagStatus,
    Stage,
    Tier,
    VersionOrigin,
    VersionStatus,
)
from app.models import (
    BindModel,
    Broker,
    BrokerOffice,
    ConfigVersion,
    Document,
    GuideNote,
    GuidePassage,
    IndustryType,
    Insured,
    Outcome,
    Rule,
    SicMapping,
    SpottedFlag,
    Submission,
    User,
)
from app.rules.evaluate import evaluate
from app.schemas import ReasonOut
from app.triage import hit_ratio as hr
from app.triage import profitability, tiers
from app.triage import score as scoring
from app.triage.score import Playbook, Worked, results_of, work_out
from app.triage.settings import Component, Settings
from sqlalchemy import event, select
from sqlalchemy.orm import Session

AS_OF = date(2026, 11, 16)
EFFECTIVE = date(2027, 1, 1)
GL, AUTO, EXCESS = Line.GENERAL_LIABILITY, Line.COMMERCIAL_AUTO, Line.EXCESS
VALUES = dict(tiers.FIRST_VALUES)


def settings(**changes: Any) -> Settings:
    """The first settings of structure 2 (depth contract 20.2), with `changes`."""
    values: dict[str, Any] = {
        "version_id": uuid.uuid4(),
        "number": 1,
        "structure": 2,
        "points_prefer": Decimal(10),
        "points_flag": Decimal(15),
        "hit_ratio_k": Decimal(10),
        "hit_ratio_min_quotes": 10,
        "components": (
            Component(ScoreComponent.FLAGS, True, Decimal(100)),
            Component(ScoreComponent.HIT_RATIO, False, Decimal(0)),
            Component(ScoreComponent.LIKELIHOOD_TO_BIND, False, Decimal(0)),
            Component(ScoreComponent.PROFITABILITY, False, Decimal(0)),
        ),
        "tier_values": {
            "preferred": Decimal(3),
            "considered": Decimal(2),
            "undesirable": Decimal(1),
        },
    }
    values.update(changes)
    return Settings(**values)


def weighted(flags: int, hit_ratio: int | None) -> tuple[Component, ...]:
    return (
        Component(ScoreComponent.FLAGS, True, Decimal(flags)),
        Component(ScoreComponent.HIT_RATIO, hit_ratio is not None, Decimal(hit_ratio or 0)),
        Component(ScoreComponent.LIKELIHOOD_TO_BIND, False, Decimal(0)),
        Component(ScoreComponent.PROFITABILITY, False, Decimal(0)),
    )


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
        self.playbook_version: ConfigVersion | None = None

    def passage(self, locator: str, version: ConfigVersion | None = None) -> uuid.UUID:
        version = version or self.version
        key = f"{version.id}:{locator}"
        if key not in self.passages:
            found = GuidePassage(
                organisation_id=self.organisation_id,
                version_id=version.id,
                ordinal=len(self.passages) + 1,
                kind=PassageKind.TABLE_CELL,
                locator=locator,
                text=locator,
                disposition=PassageDisposition.UNDECIDED,
            )
            self.db.add(found)
            self.db.flush()
            self.passages[key] = found
        return self.passages[key].id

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
            message={
                "prefer": "Preferred",
                "consider": "Considered",
                "na": "N/A for this class",
                "decline": "Undesirable",
            }.get(outcome.value, "Note"),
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

    def playbook(self) -> ConfigVersion:
        """A playbook version of the test's own (superseded, so it runs without displacing
        the seeded one)."""
        if self.playbook_version is None:
            number = 700 + len(self.db.scalars(select(ConfigVersion.id)).all())
            self.playbook_version = ConfigVersion(
                organisation_id=self.organisation_id,
                kind=ConfigKind.PLAYBOOK,
                number=number,
                status=VersionStatus.SUPERSEDED,
                origin=VersionOrigin.MANUAL,
            )
            self.db.add(self.playbook_version)
            self.db.flush()
        return self.playbook_version

    def flag_rule(self, outcome: RuleOutcome, line: Line, passage: str) -> Rule:
        """A playbook rule on a line governed in Texas raising a red flag (`flag`) or a
        green one (`prefer`)."""
        version = self.playbook()
        found = Rule(
            organisation_id=self.organisation_id,
            version_id=version.id,
            passage_id=self.passage(passage, version),
            ordinal=1
            + len(self.db.scalars(select(Rule.id).where(Rule.version_id == version.id)).all()),
            name=f"Playbook {passage}",
            rule_set="Playbook",
            applies_to=RuleSubject.LINE,
            line=line,
            conditions=[{"field": "governing_state", "is": "equals", "value": "TX"}],
            outcome=outcome,
            message=f"Flag of {passage}",
            origin=RuleOrigin.MANUAL,
            decision=Decision.CONFIRMED,
            decided_by_user_id=self.user.id,
            decided_at=datetime.now(UTC),
        )
        self.db.add(found)
        self.db.flush()
        return found

    def spotted(
        self,
        submission: Submission,
        passage: str,
        colour: FlagColour,
        *,
        status: SpottedFlagStatus = SpottedFlagStatus.RECORDED,
        evidence: Evidence = Evidence.VERIFIED,
    ) -> SpottedFlag:
        """A flag a model spotted for a "look for" of the playbook, with its colour."""
        document = self.db.scalars(select(Document.id).limit(1)).one()
        decided = status != SpottedFlagStatus.RECORDED
        found = SpottedFlag(
            organisation_id=self.organisation_id,
            submission_id=submission.id,
            version_id=self.playbook().id,
            passage_id=self.passage(passage, self.playbook()),
            document_id=document,
            page=1,
            quote="the words on the page",
            evidence=evidence,
            statement=f"Spotted for {passage}",
            colour=colour,
            model="test",
            prompt_version="test",
            status=status,
            decided_by_user_id=self.user.id if decided else None,
            decided_at=datetime.now(UTC) if decided else None,
            reason="Not so" if status == SpottedFlagStatus.DISMISSED else None,
            is_current=True,
        )
        self.db.add(found)
        self.db.flush()
        return found

    def score(
        self, submission: Submission, s: Settings | None = None, *, playbook: bool = False
    ) -> Worked:
        self.db.expire(submission)
        evaluation = evaluate(self.db, submission, self.version, EvaluationTrigger.TRIAGE)
        read = None
        if playbook:
            run = evaluate(self.db, submission, self.playbook(), EvaluationTrigger.TRIAGE)
            read = Playbook(self.playbook(), results_of(self.db, run))
        return work_out(
            self.db, submission, evaluation, s or settings(), as_of=AS_OF, playbook=read
        )


def component(worked: Worked, key: str) -> dict[str, Any]:
    found: dict[str, Any] = next(c for c in worked.factors["components"] if c["key"] == key)
    return found


def flag_score(worked: Worked) -> Decimal:
    return Decimal(worked.factors["flags"]["value"])


def line_tiers(worked: Worked) -> dict[str, str]:
    return {x["line"]: x["tier"] for x in worked.factors["lines"]}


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


# -- the appetite tier (T4 to T6, T11) --------------------------------------------------------


def test_a_lines_tier_comes_from_the_rule_that_fired_on_it(book: Book) -> None:
    book.rule(RuleOutcome.PREFER, GL)
    book.rule(RuleOutcome.CONSIDER, AUTO)
    book.rule(RuleOutcome.NA, EXCESS)
    worked = book.score(book.submission([GL, AUTO, EXCESS]))
    assert line_tiers(worked) == {
        "general_liability": "preferred",
        "commercial_auto": "considered",
        "excess": "na",
    }
    words = {x["line"]: x["word"] for x in worked.factors["lines"]}
    assert words == {
        "general_liability": "Preferred",
        "commercial_auto": "Considered",
        "excess": "N/A",
    }


def test_when_two_rules_fire_on_a_line_the_worst_stands(book: Book) -> None:
    book.rule(RuleOutcome.PREFER, GL)
    book.rule(RuleOutcome.CONSIDER, GL)
    book.rule(RuleOutcome.CONSIDER, AUTO)
    book.rule(RuleOutcome.NA, AUTO)
    worked = book.score(book.submission([GL, AUTO]))
    assert line_tiers(worked) == {"general_liability": "considered", "commercial_auto": "na"}


def test_a_rule_on_the_submission_counts_on_every_requested_line(book: Book) -> None:
    book.rule(RuleOutcome.PREFER, GL)
    book.rule(RuleOutcome.PREFER, AUTO)
    book.rule(RuleOutcome.CONSIDER, None)
    worked = book.score(book.submission([GL, AUTO]))
    assert line_tiers(worked) == {
        "general_liability": "considered",
        "commercial_auto": "considered",
    }


def test_the_submissions_tier_is_the_average_of_its_lines(book: Book) -> None:
    book.rule(RuleOutcome.PREFER, GL)
    book.rule(RuleOutcome.PREFER, AUTO)
    book.rule(RuleOutcome.DECLINE, EXCESS)
    worked = book.score(book.submission([GL, AUTO, EXCESS]))
    tier = worked.factors["tier"]
    # (3 + 3 + 1) / 3 = 2.33, nearest Considered: an Undesirable line averaged in.
    assert (worked.tier, tier["value"], tier["weighted"]) == (Tier.CONSIDERED, "2.33", False)
    assert tier["why_not_weighted"] == "no line has an expiring premium"
    assert [x["word"] for x in tier["lines"]] == ["Preferred", "Preferred", "Undesirable"]
    assert {x["weight"] for x in tier["lines"]} == {"1"}
    assert worked.state == ScoreState.SCORED
    assert tier["words"].startswith("Considered: the average of general liability Preferred")


def test_na_and_a_line_with_no_tier_are_left_out_and_counted(book: Book) -> None:
    book.rule(RuleOutcome.PREFER, GL)
    book.rule(RuleOutcome.NA, AUTO)
    worked = book.score(book.submission([GL, AUTO, EXCESS]))
    tier = worked.factors["tier"]
    assert worked.tier == Tier.PREFERRED
    assert [x["line"] for x in tier["lines"]] == ["general_liability"]
    assert {x["line"]: x["why"] for x in tier["left_out"]} == {
        "commercial_auto": "N/A",
        "excess": "no tier",
    }
    rows = {x["line"]: x for x in worked.factors["lines"]}
    assert (rows["commercial_auto"]["left_out"], rows["excess"]["left_out"]) == ("N/A", "no tier")
    assert rows["excess"]["tier"] == "none" and rows["excess"]["word"] == "Unknown"


def test_a_result_halfway_between_two_tiers_takes_the_lower(book: Book) -> None:
    book.rule(RuleOutcome.PREFER, GL)
    book.rule(RuleOutcome.CONSIDER, AUTO)
    worked = book.score(book.submission([GL, AUTO]))
    assert (worked.tier, worked.factors["tier"]["value"]) == (Tier.CONSIDERED, "2.50")


def test_every_line_na_makes_the_submission_na(book: Book) -> None:
    book.rule(RuleOutcome.NA, GL)
    book.rule(RuleOutcome.NA, AUTO)
    worked = book.score(book.submission([GL, AUTO]))
    assert worked.tier == Tier.NA
    assert worked.factors["tier"]["value"] is None
    assert worked.state == ScoreState.SCORED


def test_no_rule_fired_leaves_the_tier_unknown(book: Book) -> None:
    worked = book.score(book.submission([GL]))
    assert worked.tier == Tier.NONE
    assert line_tiers(worked) == {"general_liability": "none"}
    assert worked.factors["tier"]["words"].startswith("Unknown")


def test_a_dropped_line_leaves_the_tier(db: Session, book: Book) -> None:
    book.rule(RuleOutcome.PREFER, GL)
    book.rule(RuleOutcome.DECLINE, AUTO)
    submission = book.submission([GL, AUTO])
    submission.dropped_lines = [{"line": AUTO.value, "reason": "Placed elsewhere"}]
    db.flush()
    worked = book.score(submission)
    assert worked.tier == Tier.PREFERRED
    assert list(line_tiers(worked)) == ["general_liability"]
    assert {x["line"]: x["why"] for x in worked.factors["tier"]["left_out"]} == {
        "commercial_auto": "dropped"
    }
    assert worked.state == ScoreState.SCORED


def test_one_undesirable_line_stays_scored_and_suggests_declining_that_line(book: Book) -> None:
    book.rule(RuleOutcome.DECLINE, GL, passage="Grid!B2")
    book.rule(RuleOutcome.PREFER, AUTO, passage="Grid!C2")
    worked = book.score(book.submission([GL, AUTO]))
    assert worked.state == ScoreState.SCORED
    assert worked.tier == Tier.CONSIDERED  # (1 + 3) / 2 = 2
    # The tier gives no points: the score is the flag score, 50.
    assert worked.value == Decimal(50)
    lines = {x["line"]: x for x in worked.factors["lines"]}
    assert lines["general_liability"]["decline_suggested"] is True
    assert lines["general_liability"]["tier"] == "undesirable"
    assert lines["commercial_auto"]["tier"] == "preferred"
    texts = [r["text"] for r in worked.factors["reasons"]]
    assert (
        "General liability: Undesirable. The guide suggests declining this line "
        "(hvac: general_liability 1)" in texts
    )


def test_every_line_undesirable_suggests_a_decline_naming_every_line(book: Book) -> None:
    for line in (GL, AUTO, EXCESS):
        book.rule(RuleOutcome.DECLINE, line)
    worked = book.score(book.submission([GL, AUTO, EXCESS]))
    assert (worked.state, worked.value, worked.tier) == (
        ScoreState.DECLINE_SUGGESTED,
        None,
        Tier.UNDESIRABLE,
    )
    declines = [r for r in worked.factors["reasons"] if r.get("decline")]
    assert [r["text"].split(":")[0] for r in declines] == [
        "General liability",
        "Commercial auto",
        "Excess",
    ]
    assert worked.factors["reasons"][: len(declines)] == declines


def test_an_na_line_does_not_count_against_a_suggested_decline(book: Book) -> None:
    book.rule(RuleOutcome.DECLINE, GL)
    book.rule(RuleOutcome.NA, EXCESS)
    worked = book.score(book.submission([GL, EXCESS]))
    assert (worked.state, worked.value, worked.tier) == (
        ScoreState.DECLINE_SUGGESTED,
        None,
        Tier.UNDESIRABLE,
    )
    declines = [r for r in worked.factors["reasons"] if r.get("decline")]
    assert [r["text"].split(":")[0] for r in declines] == ["General liability"]
    excess = next(x for x in worked.factors["lines"] if x["line"] == EXCESS.value)
    assert (excess["tier"], excess["decline_suggested"], excess["left_out"]) == ("na", False, "N/A")


def test_beside_an_na_line_a_line_not_undesirable_keeps_the_submission_scored(book: Book) -> None:
    book.rule(RuleOutcome.DECLINE, GL)
    book.rule(RuleOutcome.CONSIDER, AUTO)
    book.rule(RuleOutcome.NA, EXCESS)
    worked = book.score(book.submission([GL, AUTO, EXCESS]))
    assert (worked.state, worked.value) == (ScoreState.SCORED, Decimal(50))
    assert line_tiers(worked) == {
        "general_liability": "undesirable",
        "commercial_auto": "considered",
        "excess": "na",
    }


def test_a_line_whose_tier_is_unknown_counts_and_keeps_the_submission_scored(book: Book) -> None:
    book.rule(RuleOutcome.DECLINE, GL)
    book.rule(RuleOutcome.NA, EXCESS)
    worked = book.score(book.submission([GL, AUTO, EXCESS]))
    assert (worked.state, worked.value) == (ScoreState.SCORED, Decimal(50))
    assert line_tiers(worked)["commercial_auto"] == "none"


def test_beside_an_na_line_a_decline_rule_that_cannot_be_evaluated_needs_information(
    book: Book,
) -> None:
    book.rule(RuleOutcome.DECLINE, GL)
    book.rule(RuleOutcome.NA, EXCESS)
    unknown = [{"field": "annual_revenue", "is": "greater_than", "value": "1000000"}]
    book.rule(RuleOutcome.DECLINE, None, conditions=unknown)
    worked = book.score(book.submission([GL, EXCESS]))
    assert (worked.state, worked.value) == (ScoreState.NEEDS_INFORMATION, None)


def test_a_decline_rule_on_the_submission_suggests_a_decline(book: Book) -> None:
    book.rule(RuleOutcome.DECLINE, None)
    worked = book.score(book.submission([GL, AUTO]))
    assert worked.state == ScoreState.DECLINE_SUGGESTED
    assert worked.factors["reasons"][0]["text"].startswith("Decline suggested")
    assert set(line_tiers(worked).values()) == {"undesirable"}


def test_no_sic_code_needs_information(book: Book) -> None:
    book.rule(RuleOutcome.DECLINE, GL)
    book.rule(RuleOutcome.PREFER, AUTO)
    worked = book.score(book.submission([GL, AUTO], sic=None))
    assert (worked.state, worked.value, worked.tier) == (
        ScoreState.NEEDS_INFORMATION,
        None,
        Tier.NONE,
    )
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


def test_a_comment_gives_no_tier_and_moves_nothing(book: Book) -> None:
    book.rule(RuleOutcome.COMMENT, GL)
    book.rule(RuleOutcome.COMMENT, None)  # the class commentary
    worked = book.score(book.submission([GL]))
    assert flag_score(worked) == Decimal(50) and worked.value == Decimal(50)
    assert worked.tier == Tier.NONE
    assert worked.factors["lines"][0]["tier"] == "none"
    assert worked.factors["submission_rules"][0]["word"] == "Note"


def test_no_appetite_rule_moves_the_score(book: Book) -> None:
    """The tier gives no points and no rule carries points of its own (T2, T12): a rule
    stored with points before the amendment moves nothing either."""
    book.rule(RuleOutcome.PREFER, GL, points=25)
    book.rule(RuleOutcome.DECLINE, AUTO, points=5)
    worked = book.score(book.submission([GL, AUTO]))
    assert worked.value == Decimal(50)
    assert "points" not in worked.factors["lines"][0]["rules"][0]


def test_no_score_reads_the_profitability_table(book: Book) -> None:
    """T19: the table stays loadable, and nothing of it reaches a score."""
    book.rule(RuleOutcome.PREFER, GL)
    book.table((GL, "TX", "hvac", "4"))
    worked = book.score(book.submission([GL]))
    assert worked.value == Decimal(50)
    assert "profitability" not in worked.factors["lines"][0]
    profitability_part = component(worked, "profitability")
    assert (profitability_part["on"], profitability_part["available"]) == (False, False)
    assert "profitab" not in str(worked.factors["reasons"]).lower()


def test_a_missing_governing_state_leaves_the_lines_tier_as_its_rules_give_it(book: Book) -> None:
    book.rule(RuleOutcome.PREFER, AUTO)
    worked = book.score(book.submission([GL, AUTO], states={GL: "TX"}))
    lines = {x["line"]: x for x in worked.factors["lines"]}
    # The mailing address is never used in its place (P9).
    assert lines["commercial_auto"]["governing_state"] is None
    assert lines["commercial_auto"]["tier"] == "preferred"


# -- the flag score (T12 to T14, T20) --------------------------------------------------------------


def test_the_flag_score_starts_at_50_whatever_the_tier(book: Book) -> None:
    book.rule(RuleOutcome.DECLINE, GL)
    book.rule(RuleOutcome.PREFER, AUTO)
    worked = book.score(book.submission([GL, AUTO]))
    assert worked.factors["flags"]["start"] == "50.00"
    assert flag_score(worked) == Decimal(50)
    assert worked.factors["flags"]["words"].startswith("No playbook is approved")


def test_red_and_green_flags_move_the_flag_score_once_per_passage(book: Book) -> None:
    book.flag_rule(RuleOutcome.FLAG, GL, "Playbook!D5")
    book.flag_rule(RuleOutcome.FLAG, EXCESS, "Playbook!D5")  # the same passage: once
    book.flag_rule(RuleOutcome.PREFER, AUTO, "Playbook!E5")
    submission = book.submission([GL, AUTO, EXCESS])
    book.spotted(submission, "Playbook!F5", FlagColour.GREEN, status=SpottedFlagStatus.CONFIRMED)
    book.spotted(submission, "Playbook!F5", FlagColour.GREEN)  # the same passage again
    worked = book.score(submission, playbook=True)
    # 50 - 15 (D5) + 10 (E5) + 10 (F5)
    assert flag_score(worked) == Decimal(55)
    counted = {f["passage"]["locator"]: f for f in worked.factors["playbook_flags"] if f["counted"]}
    assert {k: (v["colour"], v["points"]) for k, v in counted.items()} == {
        "Playbook!D5": ("red", "-15.00"),
        "Playbook!E5": ("green", "10.00"),
        "Playbook!F5": ("green", "10.00"),
    }
    assert counted["Playbook!F5"]["confirmation"].startswith("confirmed by")
    assert counted["Playbook!D5"]["confirmation"] == "from a rule on the record"
    assert worked.value == Decimal(55)
    texts = [r["text"] for r in worked.factors["reasons"]]
    assert any(t.startswith("Red flag: Flag of Playbook!D5") for t in texts)
    assert any(t.startswith("Green flag: Flag of Playbook!E5") for t in texts)
    assert worked.factors["flags"]["red"] == 1 and worked.factors["flags"]["green"] == 2


def test_the_same_playbook_rule_on_two_passages_counts_once_and_names_both(book: Book) -> None:
    """Two passages holding one rule (the same record, line, conditions and outcome) take
    one flag's points (contract section 6)."""
    book.flag_rule(RuleOutcome.FLAG, GL, "Playbook!L1")
    book.flag_rule(RuleOutcome.FLAG, GL, "Playbook!L2")
    worked = book.score(book.submission([GL]), playbook=True)
    assert flag_score(worked) == Decimal(35)
    first, second = worked.factors["playbook_flags"]
    both = "playbook passage Playbook!L1 and playbook passage Playbook!L2"
    assert (first["counted"], first["points"], first["passage_words"]) == (True, "-15.00", both)
    assert (second["counted"], second["points"]) == (False, None)
    assert second["confirmation"] == "counted once with playbook passage Playbook!L1"
    assert worked.factors["flags"]["passages_counted"] == worked.factors["flags"]["red"] == 1
    assert [r["text"] for r in worked.factors["reasons"] if r["factor"] == "flags"] == [
        f"Red flag: Flag of Playbook!L1 ({both}), from a rule on the record"
    ]


def test_a_dismissed_flag_and_one_whose_source_was_not_found_move_nothing(book: Book) -> None:
    submission = book.submission([GL])
    book.spotted(submission, "Playbook!D6", FlagColour.RED, status=SpottedFlagStatus.DISMISSED)
    book.spotted(submission, "Playbook!E6", FlagColour.GREEN, evidence=Evidence.NOT_FOUND)
    worked = book.score(submission, playbook=True)
    assert flag_score(worked) == Decimal(50)
    assert {f["confirmation"] for f in worked.factors["playbook_flags"]} == {"moves nothing"}


def test_the_flag_score_is_held_between_0_and_100(book: Book) -> None:
    submission = book.submission([GL])
    for n in range(6):
        book.spotted(submission, f"Playbook!G{n}", FlagColour.GREEN)
    assert flag_score(book.score(submission, playbook=True)) == Decimal(100)
    other = book.submission([GL])
    for n in range(5):
        book.spotted(other, f"Playbook!G{n}", FlagColour.RED)
    assert flag_score(book.score(other, playbook=True)) == Decimal(0)


def test_a_file_not_read_for_the_playbook_says_so_beside_its_50(book: Book) -> None:
    worked = book.score(book.submission([GL]), playbook=True)
    flags = worked.factors["flags"]
    assert flags["read"] is None
    assert "its documents not read yet" in flags["words"]
    assert flag_score(worked) == Decimal(50)


# -- the components (T15 to T17) ---------------------------------------------------------------


def test_with_the_flag_score_alone_the_score_is_the_flag_score(book: Book) -> None:
    book.flag_rule(RuleOutcome.FLAG, GL, "Playbook!D7")
    worked = book.score(book.submission([GL]), playbook=True)
    assert worked.value == Decimal(35)
    assert component(worked, "flags") == {
        "key": "flags",
        "label": "Flag score",
        "on": True,
        "available": True,
        "always_on": True,
        "weight": "100.00",
        "value": "35.00",
        "counts_as": "35.00",
        "counts_as_50_because": None,
        "why_not_worked_out": None,
    }


def test_a_ticked_component_that_cannot_be_worked_out_counts_as_50(book: Book) -> None:
    book.flag_rule(RuleOutcome.FLAG, GL, "Playbook!D8")
    worked = book.score(book.submission([GL]), settings(components=weighted(60, 40)), playbook=True)
    hit = component(worked, "hit_ratio")
    assert hit["value"] is None and hit["counts_as"] == "50.00"
    assert hit["counts_as_50_because"].startswith("not enough history")
    # Its weight is not shared among the rest: (35 x 60 + 50 x 40) / 100.
    assert worked.value == Decimal(41)
    texts = [r["text"] for r in worked.factors["reasons"]]
    assert any(t.startswith("Hit ratio counts as 50: not enough history") for t in texts)


@pytest.mark.parametrize("hit_ratio_weight", [None, 100])
def test_the_score_is_the_weighted_average_of_the_ticked_components(
    book: Book, hit_ratio_weight: int | None
) -> None:
    book.history(quotes=20, binds=10)
    worked = book.score(book.submission([GL]), settings(components=weighted(100, hit_ratio_weight)))
    hit = component(worked, "hit_ratio")
    assert hit["value"] is not None and Decimal(hit["value"]) > 50
    if hit_ratio_weight is None:
        assert (hit["on"], hit["counts_as"]) == (False, None)
        assert worked.value == Decimal(50)
    else:
        mean = (Decimal(50) + Decimal(hit["value"])) / 2
        assert worked.value == mean.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def test_likelihood_to_bind_is_its_own_reading(book: Book) -> None:
    book.history(quotes=20, binds=10)
    worked = book.score(book.submission([GL]))
    likelihood_to_bind = worked.factors["likelihood_to_bind"]
    assert likelihood_to_bind["level"] in ("above_average", "high")
    assert likelihood_to_bind["helps"] is True and likelihood_to_bind["in_score"] is False
    assert worked.value == Decimal(50)  # not part of the score unless the hit ratio is ticked
    reasons = worked.factors["reasons"]
    assert any(r["factor"] == "likelihood_to_bind" for r in reasons)


# -- the reasons --------------------------------------------------------------------------------


def test_reasons_are_worded_by_code_and_each_leads_to_its_evidence(book: Book) -> None:
    book.rule(RuleOutcome.DECLINE, GL, passage="Grid!B2")
    book.rule(RuleOutcome.PREFER, AUTO, passage="Grid!C2")
    book.flag_rule(RuleOutcome.FLAG, AUTO, "Playbook!D9")
    worked = book.score(book.submission([GL, AUTO]), playbook=True)
    reasons = worked.factors["reasons"]
    rule_ids = {e["rule_id"] for x in worked.factors["lines"] for e in x["rules"]}
    passages = {f["passage"]["id"] for f in worked.factors["playbook_flags"]}
    for reason in reasons:
        kind, _, target = reason["link"].partition(":")
        assert kind in ("rule", "playbook", "broker", "missing", "tier", "component"), reason
        if kind == "rule":
            assert target in rule_ids
        if kind == "playbook":
            assert target in passages
    # Every suggested decline first, then the likelihood to bind.
    assert reasons[0]["decline"] is True and "Undesirable" in reasons[0]["text"]
    assert reasons[1]["factor"] == "likelihood_to_bind"
    gl = next(x for x in worked.factors["lines"] if x["line"] == "general_liability")
    rule = gl["rules"][0]
    assert rule["wording"].startswith("On general liability, when the industry type is HVAC")
    assert rule["wording"].endswith("Undesirable (suggest declining this line).")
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


def test_settings_of_the_earlier_structure_score_nothing(book: Book) -> None:
    from app.triage.score import EarlierStructure

    earlier = settings(
        structure=1,
        components=(),
        tier_values={},
        weight_appetite=Decimal(50),
        weight_profitability=Decimal(30),
        weight_hit_ratio=Decimal(20),
        tier_points={"1": Decimal(90)},
    )
    with pytest.raises(EarlierStructure):
        book.score(book.submission([GL]), earlier)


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


# -- where each tier stands in a reason (plan section 14, point 72) ------------------------------


def marked(reason: dict[str, Any]) -> list[tuple[str, str, str | None]]:
    """Each mark of a reason as the words it stands for, its tier and its line, once the
    marks are seen to be in order, apart and inside the text."""
    text, at = reason["text"], 0
    for mark in reason.get("marks", []):
        assert at <= mark["start"] < mark["end"] <= len(text), reason
        at = mark["end"]
    return [(text[m["start"] : m["end"]], m["tier"], m["line"]) for m in reason.get("marks", [])]


def tier_reason(worked: Worked) -> dict[str, Any]:
    found: dict[str, Any] = next(r for r in worked.factors["reasons"] if r["link"] == "tier")
    assert found["text"] == f"Tier {worked.factors['tier']['words']}"
    return found


def test_a_lines_decline_marks_the_line_and_its_tier_as_one(db: Session, book: Book) -> None:
    rule = book.rule(RuleOutcome.DECLINE, GL)
    # A rule's name with a tier's word in it is left as written and not marked.
    rule.name = "Considered risks: Undesirable"
    db.flush()
    book.rule(RuleOutcome.PREFER, AUTO)
    worked = book.score(book.submission([GL, AUTO]))
    decline = next(r for r in worked.factors["reasons"] if r.get("decline"))
    assert decline["text"] == (
        "General liability: Undesirable. The guide suggests declining this line "
        "(Considered risks: Undesirable)"
    )
    assert marked(decline) == [
        ("General liability: Undesirable", "undesirable", "general_liability")
    ]


def test_the_tier_marks_the_submissions_tier_and_each_lines(book: Book) -> None:
    book.rule(RuleOutcome.PREFER, GL)
    book.rule(RuleOutcome.PREFER, AUTO)
    book.rule(RuleOutcome.DECLINE, EXCESS)
    worked = book.score(book.submission([GL, AUTO, EXCESS]))
    reason = tier_reason(worked)
    assert reason["text"] == (
        "Tier Considered: the average of general liability Preferred, commercial auto "
        "Preferred, excess Undesirable, each line weighing the same (no line has an expiring "
        "premium)."
    )
    assert marked(reason) == [
        ("Considered", "considered", None),
        ("general liability Preferred", "preferred", "general_liability"),
        ("commercial auto Preferred", "preferred", "commercial_auto"),
        ("excess Undesirable", "undesirable", "excess"),
    ]


def test_the_tier_of_one_line_marks_the_tier_and_the_line(book: Book) -> None:
    book.rule(RuleOutcome.PREFER, GL)
    book.rule(RuleOutcome.NA, AUTO)
    worked = book.score(book.submission([GL, AUTO]))
    reason = tier_reason(worked)
    assert reason["text"] == (
        "Tier Preferred: the tier of general liability Preferred, the one line with a value."
    )
    assert marked(reason) == [
        ("Preferred", "preferred", None),
        ("general liability Preferred", "preferred", "general_liability"),
    ]


def test_every_line_na_marks_the_tier_alone(book: Book) -> None:
    book.rule(RuleOutcome.NA, GL)
    book.rule(RuleOutcome.NA, AUTO)
    worked = book.score(book.submission([GL, AUTO]))
    reason = tier_reason(worked)
    assert reason["text"] == "Tier N/A: every line requested is N/A for this class."
    assert marked(reason) == [("N/A", "na", None)]


def test_an_unknown_tier_and_every_other_reason_have_no_marks(book: Book) -> None:
    book.rule(RuleOutcome.DECLINE, None)
    unknown = [{"field": "annual_revenue", "is": "greater_than", "value": "1000000"}]
    book.rule(RuleOutcome.CONSIDER, AUTO, conditions=unknown)
    book.flag_rule(RuleOutcome.FLAG, GL, "Playbook!D9")
    worked = book.score(book.submission([GL, AUTO]), playbook=True)
    reasons = worked.factors["reasons"]
    kinds = {r["link"].partition(":")[0] for r in reasons}
    assert {"rule", "playbook", "missing", "broker"} <= kinds
    # "Decline suggested: Undesirable (…)" says a tier's word and is not marked.
    assert any(r["text"].startswith("Decline suggested: Undesirable") for r in reasons)
    for reason in reasons:
        if reason["link"] != "tier":
            assert ReasonOut.model_validate(reason).marks == [], reason
    for average in (
        tiers.average([], VALUES),
        tiers.average([tiers.LineIn("excess", "Excess", Tier.NONE)], VALUES),
        tiers.average([tiers.LineIn("excess", "Excess", Tier.PREFERRED)], VALUES, ["excess"]),
    ):
        assert average.worded().text.startswith("Unknown: ") and average.worded().marks == ()


def test_a_reason_kept_without_marks_is_served_with_none() -> None:
    kept = {"text": "Tier Considered: the average of …", "helps": None, "factor": "tier"}
    assert ReasonOut.model_validate(kept).marks == []


SAID = "Tier Considered: the average of general liability Preferred, excess Undesirable."


def at(words: str, tier: Tier, line: str | None = None) -> tiers.Mark:
    start = SAID.index(words)
    return tiers.Mark(start, start + len(words), tier, line)


CONSIDERED = at("Considered", Tier.CONSIDERED)
GL_PREFERRED = at("general liability Preferred", Tier.PREFERRED, "general_liability")


@pytest.mark.parametrize(
    ("marks", "why"),
    [
        ((GL_PREFERRED, CONSIDERED), "out of order or overlaps"),
        ((CONSIDERED, replace(GL_PREFERRED, start=CONSIDERED.end - 3)), "overlaps"),
        ((tiers.Mark(CONSIDERED.start, CONSIDERED.start, Tier.CONSIDERED),), "out of order"),
        ((tiers.Mark(GL_PREFERRED.start, len(SAID) + 4, Tier.PREFERRED),), "outside the text"),
        ((tiers.Mark(CONSIDERED.start, CONSIDERED.end, Tier.NONE),), "has no fill"),
        ((tiers.Mark(0, CONSIDERED.end, Tier.PREFERRED),), "does not end with 'Preferred'"),
    ],
)
def test_marks_out_of_order_apart_from_their_words_or_of_no_fill_are_refused(
    marks: tuple[tiers.Mark, ...], why: str
) -> None:
    assert tiers.Worded(SAID, (CONSIDERED, GL_PREFERRED)).marks == (CONSIDERED, GL_PREFERRED)
    with pytest.raises(ValueError, match=why):
        tiers.Worded(SAID, marks)


# -- what the first review of Part 2 found ----------------------------------------------------


def test_a_dismissed_green_flag_gives_its_passage_no_colour(book: Book) -> None:
    """A passage takes its colour only from what counts (T13): a dismissed green flag
    beside a live red one leaves the passage red, taking the red flag's points."""
    submission = book.submission([GL])
    book.spotted(submission, "Playbook!K1", FlagColour.GREEN, status=SpottedFlagStatus.DISMISSED)
    book.spotted(submission, "Playbook!K1", FlagColour.RED)
    worked = book.score(submission, playbook=True)
    (entry,) = worked.factors["playbook_flags"]
    assert (entry["colour"], entry["points"]) == ("red", "-15.00")
    assert flag_score(worked) == Decimal(35)


def test_where_a_kept_version_holds_both_colours_on_a_passage_the_red_stands(book: Book) -> None:
    book.flag_rule(RuleOutcome.PREFER, GL, "Playbook!K2")
    submission = book.submission([GL])
    book.spotted(submission, "Playbook!K2", FlagColour.RED)
    worked = book.score(submission, playbook=True)
    (entry,) = worked.factors["playbook_flags"]
    assert (entry["colour"], entry["points"]) == ("red", "-15.00")


def test_a_flag_with_no_evidence_moves_nothing(book: Book) -> None:
    """One rule for what counts, `app.guide.flags.counts`: only a flag whose words were
    found on its page."""
    submission = book.submission([GL])
    book.spotted(submission, "Playbook!K3", FlagColour.RED, evidence=Evidence.UNEVIDENCED)
    worked = book.score(submission, playbook=True)
    assert flag_score(worked) == Decimal(50)
    (entry,) = worked.factors["playbook_flags"]
    assert entry["colour"] is None and entry["confirmation"] == "moves nothing"


def test_a_rule_that_fired_only_on_a_line_not_requested_gives_no_line_a_tier(book: Book) -> None:
    from app.models import RuleResult
    from app.triage.score import work_out_from

    on_auto = book.rule(RuleOutcome.CONSIDER, AUTO)
    on_auto.applies_to = RuleSubject.EXPOSURE
    whole = book.rule(RuleOutcome.PREFER, None)
    submission = book.submission([GL])
    fired = [
        RuleResult(
            organisation_id=book.organisation_id,
            rule_id=on_auto.id,
            result="fired",
            subjects=[{"line": "commercial_auto", "label": "An auto exposure"}],
            missing_fields=[],
            facts_read=[],
        ),
        RuleResult(
            organisation_id=book.organisation_id,
            rule_id=whole.id,
            result="fired",
            subjects=[],
            missing_fields=[],
            facts_read=[],
        ),
    ]
    worked = work_out_from(book.db, submission, book.version, fired, settings(), as_of=AS_OF)
    # The rule on the submission itself counts on every line; the one on auto gives no line
    # a tier, and is listed with the submission's rules as the evaluator kept it.
    assert line_tiers(worked) == {"general_liability": "preferred"}
    listed = {e["name"]: e["on_submission"] for e in worked.factors["submission_rules"]}
    assert listed == {on_auto.name: False, whole.name: True}


def test_a_rule_on_a_record_with_no_line_is_kept_and_gives_no_tier(book: Book) -> None:
    from app.models import RuleResult
    from app.triage.score import work_out_from

    insured = book.rule(RuleOutcome.DECLINE, None)
    insured.applies_to = RuleSubject.NAMED_INSURED
    note = book.rule(RuleOutcome.COMMENT, None)
    note.applies_to = RuleSubject.NAMED_INSURED
    book.rule(RuleOutcome.PREFER, GL)
    submission = book.submission([GL])
    evaluated = evaluate(book.db, submission, book.version, EvaluationTrigger.TRIAGE)
    results = [r for r in results_of(book.db, evaluated) if r.rule_id not in (insured.id, note.id)]
    for rule in (insured, note):
        results.append(
            RuleResult(
                organisation_id=book.organisation_id,
                rule_id=rule.id,
                result="fired",
                subjects=[{"label": "A named insured"}],
                missing_fields=[],
                facts_read=[],
            )
        )
    worked = work_out_from(book.db, submission, book.version, results, settings(), as_of=AS_OF)
    assert line_tiers(worked) == {"general_liability": "preferred"}
    listed = {e["name"]: e["on_submission"] for e in worked.factors["submission_rules"]}
    assert listed == {insured.name: False, note.name: False}
    # A decline on a named insured is not a decline of the submission.
    assert worked.state == ScoreState.SCORED
    assert not [r for r in worked.factors["reasons"] if r.get("decline")]


def test_an_unreadable_premium_is_missing_and_stops_nothing(book: Book) -> None:
    book.rule(RuleOutcome.PREFER, GL)
    book.rule(RuleOutcome.CONSIDER, AUTO)
    broken = book.submission([GL, AUTO])
    broken.requested_coverage = {
        "general_liability": {"governing_state": "TX", "expiring_premium": "NaN"},
        "commercial_auto": {"governing_state": "TX", "expiring_premium": "12000"},
    }
    after = book.submission([GL, AUTO])
    worked = book.score(broken)
    tier = worked.factors["tier"]
    assert tier["weighted"] is False
    assert (
        tier["why_not_weighted"]
        == "the expiring premium of general liability cannot be read as an amount"
    )
    # The next file is worked out as ever.
    assert book.score(after).state == ScoreState.SCORED


def test_a_premium_a_person_typed_over_is_worded_as_theirs(db: Session, book: Book) -> None:
    from app.enums import FactSource, FactStatus
    from app.models import Fact

    book.rule(RuleOutcome.PREFER, GL)
    submission = book.submission([GL])
    submission.requested_coverage = {
        "general_liability": {"governing_state": "TX", "expiring_premium": "9000"}
    }
    db.add(
        Fact(
            organisation_id=book.organisation_id,
            submission_id=submission.id,
            subject_type="submission",
            subject_id=submission.id,
            field="requested_coverage.general_liability.expiring_premium",
            value="9000",
            original_value="8000",
            override_reason="The broker said otherwise",
            source_type=FactSource.PROVIDER,
            provider="builtin",
            confidence=Decimal("0.9"),
            status=FactStatus.OVERRIDDEN,
            reviewed_by_user_id=book.user.id,
            reviewed_at=datetime.now(UTC),
        )
    )
    db.flush()
    premium = book.score(submission).factors["lines"][0]["premium"]
    assert (premium["amount"], premium["source"], premium["confirmed"]) == (
        "9000.00",
        "given by a person",
        True,
    )


# -- what is read, and when ---------------------------------------------------------------


@contextmanager
def statements_sent(db: Session) -> Iterator[list[str]]:
    sent: list[str] = []

    def note(_connection: Any, _cursor: Any, sql: str, *_: Any) -> None:
        sent.append(sql)

    connection = db.connection()
    event.listen(connection, "before_cursor_execute", note)
    try:
        yield sent
    finally:
        event.remove(connection, "before_cursor_execute", note)


def test_nothing_is_asked_of_the_database_once_the_inputs_are_read(
    book: Book, monkeypatch: pytest.MonkeyPatch
) -> None:
    """On a submission that uses every part of the score: a dropped line, a playbook with a
    rule and a confirmed flag, an office, an approved likelihood model and a guide's note."""
    book.rule(RuleOutcome.PREFER, GL, passage="Guide!A1")
    book.rule(RuleOutcome.DECLINE, AUTO, passage="Guide!A2")
    book.flag_rule(RuleOutcome.FLAG, GL, "Playbook!A1")
    submission = book.submission([GL, AUTO])
    book.spotted(submission, "Playbook!A2", FlagColour.GREEN, status=SpottedFlagStatus.CONFIRMED)
    office = BrokerOffice(
        organisation_id=book.organisation_id, broker_id=book.broker.id, name="Austin"
    )
    note = GuideNote(
        organisation_id=book.organisation_id,
        version_id=book.version.id,
        passage_id=book.passage("Guide!A1"),
        text="Ask for the safety manual",
        kind=GuideNoteKind.NOTE,
        origin=RuleOrigin.MANUAL,
        decision=Decision.CONFIRMED,
        decided_by_user_id=book.user.id,
        decided_at=datetime.now(UTC),
    )
    book.db.add_all([office, note])
    book.db.flush()
    submission.office_id = office.id
    submission.dropped_lines = [{"line": AUTO.value, "reason": "Sent elsewhere"}]
    book.db.flush()
    supplied = Path(__file__).parents[2] / "synth/uw_synth/inputs/likelihood-model.json"
    held = json.loads(supplied.read_text())
    model = BindModel(
        coefficients=held,
        fitted_on=held["fitted_on"],
        inputs=[item["name"] for item in held["inputs"]],
    )
    rules = evaluate(book.db, submission, book.version, EvaluationTrigger.TRIAGE)
    flags = evaluate(book.db, submission, book.playbook(), EvaluationTrigger.TRIAGE)
    read_inputs = scoring._read_inputs
    sent_while_reading: list[int] = []

    def read_watched(*args: Any) -> scoring.Inputs:
        given = read_inputs(*args)
        sent_while_reading.append(len(sent))
        return given

    monkeypatch.setattr(scoring, "_read_inputs", read_watched)
    book.db.expire_all()
    with statements_sent(book.db) as sent:
        worked = work_out(
            book.db,
            submission,
            rules,
            settings(),
            as_of=AS_OF,
            playbook=Playbook(book.playbook(), results_of(book.db, flags)),
            bind_model=(ConfigVersion(id=uuid.uuid4(), number=1), model),
        )
    # The inputs are read once, and nothing is sent from then until `work_out` returns.
    (reading,) = sent_while_reading
    assert reading > 0
    assert sent[reading:] == []
    # Each of those parts was there to be read.
    factors = worked.factors
    assert [item["line"] for item in factors["dropped"]] == [AUTO.value]
    assert (factors["flags"]["red"], factors["flags"]["green"]) == (1, 1)
    assert factors["likelihood_to_bind"]["records"][1]["name"] == "Austin"
    assert "office_hit_ratio_vs_book" in {
        item["name"] for item in factors["likelihood_to_bind"]["model"]["inputs"]
    }
    assert [n["passage"]["locator"] for n in factors["notes"]] == ["Guide!A1"]


def test_settings_of_the_earlier_structure_are_refused_before_anything_is_read(
    book: Book,
) -> None:
    submission = book.submission([GL])
    book.db.expire_all()
    with statements_sent(book.db) as sent, pytest.raises(scoring.EarlierStructure):
        scoring.work_out_from(book.db, submission, book.version, [], settings(structure=1))
    assert sent == []
