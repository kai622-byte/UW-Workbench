"""The evaluator (contract section 5): three-valued conditions, the four results, the line
a rule is about, repeating records, calculated values, and the facts each result read."""

from __future__ import annotations

import itertools
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest
from app.enums import (
    ConfigKind,
    Decision,
    EvaluationTrigger,
    FactSource,
    FactStatus,
    Line,
    RuleOrigin,
    RuleOutcome,
    RuleResultKind,
    RuleSubject,
    Stage,
    VersionOrigin,
    VersionStatus,
)
from app.models import (
    Broker,
    Building,
    ConfigVersion,
    Fact,
    IndustryType,
    Insured,
    Location,
    Loss,
    LossPeriod,
    Rule,
    RuleEvaluation,
    RuleResult,
    SicMapping,
    Submission,
    User,
    VehicleGroup,
)
from app.rules.evaluate import condition_holds, evaluate
from app.rules.values import Read
from app.rules.vocabulary import vocabulary
from sqlalchemy import select
from sqlalchemy.orm import Session

EFFECTIVE = date(2027, 1, 1)


# -- building blocks ------------------------------------------------------------------


def make_submission(
    db: Session, lines: list[str], *, sic: str | None = "1711", **insured: Any
) -> Submission:
    """A fresh submission on a seeded broker, effective 1 January 2027."""
    broker = db.scalars(select(Broker).order_by(Broker.name).limit(1)).one()
    organisation_id = broker.organisation_id
    person = Insured(
        organisation_id=organisation_id,
        legal_name=f"Test insured {uuid.uuid4().hex[:6]}",
        sic_code=sic,
        state="TX",
        **insured,
    )
    db.add(person)
    db.flush()
    submission = Submission(
        organisation_id=organisation_id,
        reference=f"T-{uuid.uuid4().hex[:8]}",
        insured_id=person.id,
        broker_id=broker.id,
        lines=lines,
        effective_date=EFFECTIVE,
        stage=Stage.CLEARED,
        received_at=datetime(2026, 11, 1, tzinfo=UTC),
        requested_coverage={},
    )
    db.add(submission)
    db.flush()
    db.refresh(submission)
    return submission


def make_version(
    db: Session, organisation_id: uuid.UUID, kind: ConfigKind = ConfigKind.APPETITE_RULES
) -> ConfigVersion:
    """A superseded version (it runs, without displacing the seeded current one) with
    two industry types and their SIC codes."""
    number = 100 + len(db.scalars(select(ConfigVersion.id)).all())
    version = ConfigVersion(
        organisation_id=organisation_id,
        kind=kind,
        number=number,
        status=VersionStatus.SUPERSEDED,
        origin=VersionOrigin.MANUAL,
    )
    db.add(version)
    db.flush()
    if kind == ConfigKind.APPETITE_RULES:
        for key, name, code in (("hvac", "HVAC", "1711"), ("restaurants", "Restaurants", "5812")):
            db.add(
                IndustryType(
                    organisation_id=organisation_id,
                    version_id=version.id,
                    key=key,
                    name=name,
                    segment="Test",
                )
            )
            db.add(
                SicMapping(
                    organisation_id=organisation_id,
                    version_id=version.id,
                    sic_code=code,
                    industry_type_key=key,
                )
            )
        db.flush()
    return version


def add_rule(
    db: Session,
    version: ConfigVersion,
    applies_to: RuleSubject,
    conditions: list[dict[str, Any]],
    *,
    line: Line | None = None,
    outcome: RuleOutcome = RuleOutcome.FLAG,
) -> Rule:
    ordinal = len(db.scalars(select(Rule.id).where(Rule.version_id == version.id)).all()) + 1
    rule = Rule(
        organisation_id=version.organisation_id,
        version_id=version.id,
        ordinal=ordinal,
        name=f"Rule {ordinal}",
        rule_set="Tests",
        applies_to=applies_to,
        line=line,
        conditions=conditions,
        outcome=outcome,
        message="Test",
        origin=RuleOrigin.MANUAL,
        decision=Decision.CONFIRMED,
        decided_by_user_id=db.scalars(select(User.id).limit(1)).one(),
        decided_at=datetime.now(UTC),
    )
    db.add(rule)
    db.flush()
    return rule


def results(db: Session, evaluation: RuleEvaluation) -> dict[int, RuleResult]:
    rows = db.execute(
        select(Rule.ordinal, RuleResult)
        .join(Rule, Rule.id == RuleResult.rule_id)
        .where(RuleResult.evaluation_id == evaluation.id)
    ).all()
    return dict(rows)


def run(db: Session, submission: Submission, version: ConfigVersion) -> dict[int, RuleResult]:
    db.expire(submission)
    return results(db, evaluate(db, submission, version, EvaluationTrigger.TRIAGE))


def cond(field: str, comparison: str, value: Any = None) -> dict[str, Any]:
    return {"field": field, "is": comparison, "value": value}


# -- each comparison on each type ----------------------------------------------------

CASES = [
    # field kind, comparison, expected, actual, holds
    ("text", "equals", "TX", "tx", True),
    ("text", "is_not", "TX", "CA", True),
    ("text", "is_one_of", ["CA", "TX"], "TX", True),
    ("text", "is_not_one_of", ["CA", "TX"], "TX", False),
    ("text", "equals", "TX", None, None),
    ("text", "is_missing", None, None, True),
    ("text", "is_missing", None, "TX", False),
    ("money", "greater_than", "5000000", Decimal("6000000"), True),
    ("money", "greater_than", "5000000", Decimal("5000000"), False),
    ("money", "less_than", "5000000", Decimal("100"), True),
    ("money", "equals", "5000000", Decimal("5000000.00"), True),
    ("money", "is_not", "5000000", Decimal("5000000"), False),
    ("money", "greater_than", "5000000", None, None),
    ("number", "less_than", "1950", 1949, True),
    ("number", "less_than", "1950", 1950, False),
    ("date", "less_than", "2020-01-01", date(2019, 12, 31), True),
    ("date", "greater_than", "2020-01-01", date(2019, 12, 31), False),
    ("yes_no", "equals", False, False, True),
    ("yes_no", "is_not", True, False, True),
    ("yes_no", "equals", True, None, None),
    ("choice", "is_one_of", ["frame", "joisted_masonry"], "frame", True),
]


@pytest.mark.parametrize(("kind", "comparison", "expected", "actual", "holds"), CASES)
def test_each_comparison_on_each_type(
    kind: str, comparison: str, expected: Any, actual: Any, holds: bool | None
) -> None:
    from app.rules.catalogue import CatalogueField

    found = CatalogueField("x", "X", kind, (RuleSubject.SUBMISSION,))  # type: ignore[arg-type]
    assert condition_holds(found, comparison, expected, Read(actual)) is holds


# -- three-valued conditions in every combination ------------------------------------


def _condition_for(state: str) -> dict[str, Any]:
    """A condition on the insured's employees (20 given, revenue missing)."""
    if state == "true":
        return cond("employees", "greater_than", "10")
    if state == "false":
        return cond("employees", "less_than", "10")
    return cond("annual_revenue", "greater_than", "1")  # unknown: revenue is missing


@pytest.mark.parametrize("states", list(itertools.product(["true", "false", "unknown"], repeat=2)))
def test_true_false_and_unknown_in_every_combination(db: Session, states: tuple[str, str]) -> None:
    submission = make_submission(db, ["general_liability"], employees=20)
    version = make_version(db, submission.organisation_id)
    add_rule(db, version, RuleSubject.SUBMISSION, [_condition_for(s) for s in states])
    result = run(db, submission, version)[1]
    if "false" in states:
        assert result.result == RuleResultKind.DID_NOT_FIRE
    elif states == ("true", "true"):
        assert result.result == RuleResultKind.FIRED
    else:
        assert result.result == RuleResultKind.COULD_NOT_EVALUATE
        assert result.missing_fields == ["annual_revenue"]


# -- the line a rule is about ---------------------------------------------------------


def test_a_rule_on_a_line_not_requested_is_not_applicable(db: Session) -> None:
    submission = make_submission(db, ["general_liability"])
    version = make_version(db, submission.organisation_id)
    add_rule(
        db, version, RuleSubject.LINE, [cond("industry_type", "equals", "hvac")], line=Line.PROPERTY
    )
    add_rule(
        db,
        version,
        RuleSubject.LINE,
        [cond("industry_type", "equals", "hvac")],
        line=Line.GENERAL_LIABILITY,
    )
    add_rule(
        db,
        version,
        RuleSubject.VEHICLE_GROUP,
        [cond("radius", "equals", "local")],
        line=Line.COMMERCIAL_AUTO,
    )
    add_rule(
        db,
        version,
        RuleSubject.BUILDING,
        [cond("year_built", "less_than", "1950")],
        line=Line.PROPERTY,
    )
    got = run(db, submission, version)
    assert got[1].result == RuleResultKind.NOT_APPLICABLE
    assert got[2].result == RuleResultKind.FIRED
    assert got[2].subjects == [
        {"kind": "line", "id": None, "label": "General liability", "line": "general_liability"}
    ]
    assert got[3].result == RuleResultKind.NOT_APPLICABLE
    assert got[4].result == RuleResultKind.NOT_APPLICABLE


def test_a_rule_on_every_line_lists_each_line_it_fired_on(db: Session) -> None:
    submission = make_submission(db, ["general_liability", "excess", "property"])
    submission.requested_coverage = {
        "general_liability": {"governing_state": "TX"},
        "excess": {"governing_state": "TX"},
        "property": {"governing_state": "OK"},
    }
    version = make_version(db, submission.organisation_id)
    add_rule(db, version, RuleSubject.LINE, [cond("governing_state", "equals", "TX")])
    result = run(db, submission, version)[1]
    assert result.result == RuleResultKind.FIRED
    assert [s["line"] for s in result.subjects] == ["general_liability", "excess"]


def test_records_that_should_be_there_and_are_not(db: Session) -> None:
    submission = make_submission(db, ["commercial_auto", "property"])
    version = make_version(db, submission.organisation_id)
    add_rule(db, version, RuleSubject.VEHICLE_GROUP, [cond("radius", "equals", "local")])
    add_rule(db, version, RuleSubject.BUILDING, [cond("year_built", "less_than", "1950")])
    got = run(db, submission, version)
    assert got[1].result == RuleResultKind.COULD_NOT_EVALUATE
    assert got[1].missing_fields == ["vehicles"]
    assert got[2].missing_fields == ["buildings"]


# -- repeating records ---------------------------------------------------------------


def _property(db: Session, submission: Submission, years: list[int | None]) -> list[Building]:
    location = Location(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        number=1,
        street="1 Main St",
        city="Austin",
        state="TX",
        postal_code="78701",
    )
    db.add(location)
    db.flush()
    buildings = []
    for number, year in enumerate(years, start=1):
        building = Building(
            organisation_id=submission.organisation_id,
            location_id=location.id,
            number=number,
            year_built=year,
        )
        db.add(building)
        buildings.append(building)
    db.flush()
    return buildings


def test_a_rule_on_a_building_names_every_building_it_fired_on(db: Session) -> None:
    submission = make_submission(db, ["property"])
    buildings = _property(db, submission, [1930, 1990, 1940])
    version = make_version(db, submission.organisation_id)
    add_rule(db, version, RuleSubject.BUILDING, [cond("year_built", "less_than", "1950")])
    result = run(db, submission, version)[1]
    assert result.result == RuleResultKind.FIRED
    assert [s["id"] for s in result.subjects] == [str(buildings[0].id), str(buildings[2].id)]
    assert result.subjects[0]["label"] == "Location 1, building 1"
    assert result.subjects[0]["line"] == "property"


def test_over_records_unknown_wins_over_did_not_fire_but_not_over_fired(db: Session) -> None:
    submission = make_submission(db, ["property"])
    _property(db, submission, [1990, None])
    version = make_version(db, submission.organisation_id)
    add_rule(db, version, RuleSubject.BUILDING, [cond("year_built", "less_than", "1950")])
    result = run(db, submission, version)[1]
    assert result.result == RuleResultKind.COULD_NOT_EVALUATE
    assert result.missing_fields == ["year_built"]


def test_a_vehicle_group(db: Session) -> None:
    submission = make_submission(db, ["commercial_auto"])
    db.add(
        VehicleGroup(
            organisation_id=submission.organisation_id,
            submission_id=submission.id,
            vehicle_type="trucks_tractors_trailers",
            truck_size="heavy",
            radius="long_distance",
            count=3,
        )
    )
    db.flush()
    version = make_version(db, submission.organisation_id)
    add_rule(
        db,
        version,
        RuleSubject.VEHICLE_GROUP,
        [cond("radius", "equals", "long_distance"), cond("count", "greater_than", "2")],
    )
    result = run(db, submission, version)[1]
    assert result.result == RuleResultKind.FIRED
    assert (
        result.subjects[0]["label"]
        == "Vehicles: trucks, tractors and trailers (heavy, long distance), 3"
    )


# -- is_missing ----------------------------------------------------------------------


def test_is_missing_is_never_unknown(db: Session) -> None:
    submission = make_submission(db, ["general_liability"], sic=None)
    version = make_version(db, submission.organisation_id)
    add_rule(db, version, RuleSubject.SUBMISSION, [cond("sic_code", "is_missing")])
    add_rule(db, version, RuleSubject.SUBMISSION, [cond("industry_type", "is_missing")])
    add_rule(db, version, RuleSubject.SUBMISSION, [cond("employees", "is_missing")])
    got = run(db, submission, version)
    assert [got[n].result for n in (1, 2, 3)] == [RuleResultKind.FIRED] * 3


# -- calculated values ---------------------------------------------------------------


def _loss_runs(db: Session, submission: Submission, line: str, years: range) -> None:
    for year in years:
        db.add(
            LossPeriod(
                organisation_id=submission.organisation_id,
                submission_id=submission.id,
                line=line,
                period_start=date(year, 1, 1),
                period_end=date(year + 1, 1, 1),
            )
        )


def _claim(
    db: Session,
    submission: Submission,
    line: str,
    day: date,
    paid: str | None,
    reserved: str | None,
    number: str,
) -> Loss:
    loss = Loss(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        line=line,
        claim_number=number,
        date_of_loss=day,
        paid=None if paid is None else Decimal(paid),
        reserved=None if reserved is None else Decimal(reserved),
    )
    db.add(loss)
    return loss


def test_claims_are_unknown_until_loss_runs_cover_five_years(db: Session) -> None:
    submission = make_submission(db, ["general_liability"])
    _loss_runs(db, submission, "general_liability", range(2023, 2027))  # four years only
    _claim(db, submission, "general_liability", date(2024, 5, 1), "100", "0", "C1")
    db.flush()
    version = make_version(db, submission.organisation_id)
    add_rule(db, version, RuleSubject.SUBMISSION, [cond("claims_5y_count", "greater_than", "0")])
    assert run(db, submission, version)[1].result == RuleResultKind.COULD_NOT_EVALUATE

    _loss_runs(db, submission, "general_liability", range(2022, 2023))
    db.flush()
    assert run(db, submission, version)[1].result == RuleResultKind.FIRED


def test_incurred_is_unknown_when_a_claim_has_no_reserved_amount(db: Session) -> None:
    submission = make_submission(db, ["general_liability"])
    _loss_runs(db, submission, "general_liability", range(2022, 2027))
    _claim(db, submission, "general_liability", date(2024, 5, 1), "100", "50", "C1")
    _claim(db, submission, "general_liability", date(2025, 5, 1), "100", None, "C2")
    _claim(db, submission, "general_liability", date(2019, 5, 1), "9999", "0", "Old")
    db.flush()
    version = make_version(db, submission.organisation_id)
    add_rule(db, version, RuleSubject.SUBMISSION, [cond("claims_5y_count", "equals", "2")])
    add_rule(db, version, RuleSubject.SUBMISSION, [cond("incurred_5y_total", "greater_than", "1")])
    add_rule(db, version, RuleSubject.CLAIM, [cond("incurred", "greater_than", "120")])
    got = run(db, submission, version)
    assert got[1].result == RuleResultKind.FIRED
    assert got[2].result == RuleResultKind.COULD_NOT_EVALUATE
    assert got[2].missing_fields == ["incurred_5y_total"]
    # A rule on a claim looks at every claim: C2 is unknown, but C1 and the old one fire.
    assert got[3].result == RuleResultKind.FIRED
    assert [s["label"] for s in got[3].subjects] == [
        "Claim C1 of 2024-05-01",
        "Claim Old of 2019-05-01",
    ]


def test_excluded_claims_leave_the_calculated_values(db: Session) -> None:
    submission = make_submission(db, ["general_liability"])
    _loss_runs(db, submission, "general_liability", range(2022, 2027))
    _claim(db, submission, "general_liability", date(2024, 5, 1), "100", "0", "C1")
    _claim(db, submission, "general_liability", date(2025, 5, 1), None, None, "C2").excluded = True
    db.flush()
    version = make_version(db, submission.organisation_id)
    add_rule(db, version, RuleSubject.SUBMISSION, [cond("incurred_5y_total", "equals", "100")])
    add_rule(
        db,
        version,
        RuleSubject.LINE,
        [cond("claims_5y_count", "equals", "1")],
        line=Line.GENERAL_LIABILITY,
    )
    got = run(db, submission, version)
    assert got[1].result == RuleResultKind.FIRED
    assert got[2].result == RuleResultKind.FIRED


def test_years_in_business_and_days_to_the_effective_date(db: Session) -> None:
    submission = make_submission(db, ["general_liability"], year_established=2020)
    version = make_version(db, submission.organisation_id)
    add_rule(db, version, RuleSubject.SUBMISSION, [cond("years_in_business", "equals", "7")])
    add_rule(db, version, RuleSubject.SUBMISSION, [cond("days_to_effective_date", "equals", "61")])
    got = run(db, submission, version)
    assert got[1].result == RuleResultKind.FIRED
    assert got[2].result == RuleResultKind.FIRED


def test_total_insured_value_is_unknown_when_a_part_is_missing(db: Session) -> None:
    submission = make_submission(db, ["property"])
    first, second = _property(db, submission, [2000, 2000])
    for building in (first, second):
        building.building_value = Decimal("1000000")
        building.contents_value = Decimal("0")
        building.business_income_value = Decimal("0")
    second.contents_value = None
    db.flush()
    version = make_version(db, submission.organisation_id)
    add_rule(
        db, version, RuleSubject.SUBMISSION, [cond("total_insured_value", "greater_than", "1")]
    )
    add_rule(
        db, version, RuleSubject.BUILDING, [cond("total_insured_value", "greater_than", "999999")]
    )
    got = run(db, submission, version)
    assert got[1].result == RuleResultKind.COULD_NOT_EVALUATE
    assert got[2].result == RuleResultKind.FIRED
    assert [s["id"] for s in got[2].subjects] == [str(first.id)]


# -- facts read ----------------------------------------------------------------------


def test_each_fact_read_says_whether_it_was_proposed_or_confirmed(db: Session) -> None:
    submission = make_submission(db, ["general_liability"], employees=20)
    reviewer = db.scalars(select(User).limit(1)).one()
    db.add(
        Fact(
            organisation_id=submission.organisation_id,
            submission_id=submission.id,
            subject_type="insured",
            subject_id=submission.insured_id,
            field="employees",
            value=20,
            source_type=FactSource.USER,
            source_user_id=reviewer.id,
            confidence=Decimal(1),
            status=FactStatus.CONFIRMED,
            reviewed_by_user_id=reviewer.id,
            reviewed_at=datetime.now(UTC),
        )
    )
    db.add(
        Fact(
            organisation_id=submission.organisation_id,
            submission_id=submission.id,
            subject_type="insured",
            subject_id=submission.insured_id,
            field="sic_code",
            value="1711",
            source_type=FactSource.PROVIDER,
            provider="test",
            confidence=Decimal("0.9"),
            status=FactStatus.PROPOSED,
        )
    )
    db.flush()
    version = make_version(db, submission.organisation_id)
    add_rule(
        db,
        version,
        RuleSubject.SUBMISSION,
        [cond("employees", "greater_than", "10"), cond("industry_type", "equals", "hvac")],
    )
    result = run(db, submission, version)[1]
    assert result.result == RuleResultKind.FIRED
    assert {(f["field"], f["status"]) for f in result.facts_read} == {
        ("employees", "confirmed"),
        ("sic_code", "proposed"),
    }


def test_a_new_run_is_current_and_earlier_runs_are_kept(db: Session) -> None:
    submission = make_submission(db, ["general_liability"])
    version = make_version(db, submission.organisation_id)
    add_rule(db, version, RuleSubject.SUBMISSION, [cond("sic_code", "equals", "1711")])
    first = evaluate(db, submission, version, EvaluationTrigger.TRIAGE)
    second = evaluate(db, submission, version, EvaluationTrigger.RESCORE)
    db.refresh(first)
    assert (first.is_current, second.is_current) == (False, True)


def test_a_rejected_rule_is_left_out_and_an_inactive_field_is_not_evaluated(db: Session) -> None:
    submission = make_submission(db, ["general_liability"])
    version = make_version(db, submission.organisation_id)
    rejected = add_rule(db, version, RuleSubject.SUBMISSION, [cond("sic_code", "equals", "1711")])
    person = db.scalars(select(User.id).limit(1)).one()
    rejected.decision = Decision.REJECTED
    rejected.decided_by_user_id = person
    rejected.decided_at = datetime.now(UTC)
    add_rule(
        db, version, RuleSubject.SUBMISSION, [cond("custom.liquor_share", "greater_than", "1")]
    )
    got = run(db, submission, version)
    assert 1 not in got
    assert got[2].result == RuleResultKind.COULD_NOT_EVALUATE
    assert vocabulary(db, submission.organisation_id).fields.get("custom.liquor_share") is None


def test_only_an_approved_or_superseded_version_runs(db: Session) -> None:
    from app.rules.evaluate import NotRules

    submission = make_submission(db, ["general_liability"])
    version = make_version(db, submission.organisation_id)
    version.status = VersionStatus.DRAFT
    db.flush()
    with pytest.raises(NotRules, match="only an approved one runs"):
        evaluate(db, submission, version, EvaluationTrigger.TRIAGE)


def test_an_undecided_rule_is_not_run(db: Session) -> None:
    submission = make_submission(db, ["general_liability"])
    version = make_version(db, submission.organisation_id)
    rule = add_rule(db, version, RuleSubject.SUBMISSION, [cond("sic_code", "equals", "1711")])
    rule.decision, rule.decided_by_user_id, rule.decided_at = Decision.UNDECIDED, None, None
    db.flush()
    assert run(db, submission, version) == {}


def test_another_lines_claim_without_a_date_does_not_spoil_a_line(db: Session) -> None:
    submission = make_submission(db, ["general_liability", "commercial_auto"])
    _loss_runs(db, submission, "general_liability", range(2022, 2027))
    _claim(db, submission, "general_liability", date(2024, 5, 1), "100", "0", "C1")
    _claim(db, submission, "commercial_auto", None, "5", "0", "Auto")  # type: ignore[arg-type]
    db.flush()
    version = make_version(db, submission.organisation_id)
    add_rule(
        db,
        version,
        RuleSubject.LINE,
        [cond("claims_5y_count", "equals", "1")],
        line=Line.GENERAL_LIABILITY,
    )
    add_rule(db, version, RuleSubject.SUBMISSION, [cond("claims_5y_count", "equals", "1")])
    got = run(db, submission, version)
    assert got[1].result == RuleResultKind.FIRED
    # Over the whole submission the undated auto claim (and missing auto loss runs) count.
    assert got[2].result == RuleResultKind.COULD_NOT_EVALUATE
