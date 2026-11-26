"""The rules file (contract section 5): the expected appetite rules load as a draft, run
right on constructed submissions, and a bad row is refused with nothing loaded."""

from __future__ import annotations

import io
import uuid
from datetime import date
from typing import Any

import pytest
from app.enums import (
    ConfigKind,
    Decision,
    EvaluationTrigger,
    RuleOrigin,
    RuleResultKind,
    Stage,
    VersionStatus,
)
from app.models import (
    Broker,
    ConfigVersion,
    Endorsement,
    GuidePassage,
    IndustryType,
    Insured,
    Rule,
    RuleEvaluation,
    RuleResult,
    SicMapping,
    Submission,
    User,
)
from app.rules import versions
from app.rules.evaluate import evaluate
from app.rules.loader import LoadRefused, load_rules_file
from openpyxl import Workbook, load_workbook
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from uw_synth.inputs import APPETITE_RULES, ENDORSEMENT_RULES


def make_submission(db: Session, lines: list[str], *, sic: str | None) -> Submission:
    """A fresh submission on a seeded broker requesting `lines`, with this SIC code."""
    broker = db.scalars(select(Broker).order_by(Broker.name).limit(1)).one()
    insured = Insured(
        organisation_id=broker.organisation_id, legal_name="Loader test insured", sic_code=sic
    )
    db.add(insured)
    db.flush()
    submission = Submission(
        organisation_id=broker.organisation_id,
        reference=f"T-{uuid.uuid4().hex[:8]}",
        insured_id=insured.id,
        broker_id=broker.id,
        lines=lines,
        effective_date=date(2027, 1, 1),
        stage=Stage.CLEARED,
        requested_coverage={},
    )
    db.add(submission)
    db.flush()
    db.refresh(submission)
    return submission


def results(db: Session, evaluation: RuleEvaluation) -> list[RuleResult]:
    return list(db.scalars(select(RuleResult).where(RuleResult.evaluation_id == evaluation.id)))


def cuo(db: Session) -> User:
    return db.scalars(select(User).where(User.email.startswith("margarethe"))).one()


def load_expected(db: Session, *, runnable: bool = False) -> ConfigVersion:
    """The expected rules as a draft; or, `runnable`, confirmed and set aside as a
    superseded version so the evaluator runs it beside the seeded current one."""
    version = load_rules_file(
        db, cuo(db), ConfigKind.APPETITE_RULES, APPETITE_RULES.read_bytes(), APPETITE_RULES.name
    )
    if runnable:
        versions.decide_all(db, cuo(db), version, Decision.CONFIRMED)
        version.status = VersionStatus.SUPERSEDED
        db.flush()
    return version


def count(db: Session, model: Any, version: ConfigVersion) -> int:
    query = select(func.count()).select_from(model).where(model.version_id == version.id)
    return db.scalar(query) or 0


def test_the_expected_appetite_rules_load_as_a_draft(db: Session) -> None:
    version = load_expected(db)
    assert (version.kind, version.status) == (ConfigKind.APPETITE_RULES, VersionStatus.DRAFT)
    assert count(db, Rule, version) == 90
    assert count(db, SicMapping, version) == 40
    assert count(db, IndustryType, version) == 15
    rules = db.scalars(
        select(Rule).where(Rule.version_id == version.id).order_by(Rule.ordinal)
    ).all()
    assert {r.decision for r in rules} == {Decision.UNDECIDED}
    assert {r.origin for r in rules} == {RuleOrigin.LOADED}
    assert {r.rule_set for r in rules} == {"Appetite grid", "Class commentary"}
    outcomes = [str(r.outcome) for r in rules]
    # The grid's four statuses as tiers of their own (depth contract T2), and the commentary.
    counted = {o: outcomes.count(o) for o in ("prefer", "consider", "decline", "na", "comment")}
    assert counted == {"prefer": 19, "consider": 19, "decline": 14, "na": 23, "comment": 15}
    assert {r.points for r in rules} == {None}
    # Each cell of the grid is its own passage, named by its cell.
    assert count(db, GuidePassage, version) == 90
    first = db.get_one(GuidePassage, rules[0].passage_id)
    assert first.locator == "Synthetic Appetite!E6"


def _grid_rules(db: Session, version: ConfigVersion) -> dict[str, Rule]:
    rules = db.scalars(select(Rule).where(Rule.version_id == version.id)).all()
    return {r.name: r for r in rules}


def _code_for(db: Session, version: ConfigVersion, key: str) -> str:
    return db.scalars(
        select(SicMapping.sic_code).where(
            SicMapping.version_id == version.id, SicMapping.industry_type_key == key
        )
    ).first()  # type: ignore[return-value]


def test_the_expected_rules_on_constructed_submissions(db: Session) -> None:
    version = load_expected(db, runnable=True)
    by_name = _grid_rules(db, version)
    # Find a sub-industry with a Preferred line and an Undesirable line.
    # A sub-industry the grid both prefers on one line and finds undesirable on another.
    rules = sorted(by_name.values(), key=lambda r: r.ordinal)
    declined = {r.conditions[0]["value"] for r in rules if r.outcome == "decline"}
    prefer = next(
        r for r in rules if r.outcome == "prefer" and r.conditions[0]["value"] in declined
    )
    key = prefer.conditions[0]["value"]
    decline = next(
        r for r in by_name.values() if r.outcome == "decline" and r.conditions[0]["value"] == key
    )
    na = next(
        (
            r
            for r in by_name.values()
            if r.message == "N/A for this class" and r.conditions[0]["value"] == key
        ),
        None,
    )
    lines = [str(prefer.line), str(decline.line)]
    submission = make_submission(db, lines, sic=_code_for(db, version, key))
    got = {
        r.rule_id: r
        for r in results(db, evaluate(db, submission, version, EvaluationTrigger.TRIAGE))
    }
    assert got[prefer.id].result == RuleResultKind.FIRED
    assert got[prefer.id].subjects[0]["line"] == prefer.line
    assert got[decline.id].result == RuleResultKind.FIRED
    if na is not None and na.line not in lines:
        assert got[na.id].result == RuleResultKind.NOT_APPLICABLE
    # The commentary fires on the submission; another sub-industry's rules do not fire.
    commentary = [
        r
        for r in by_name.values()
        if r.rule_set == "Class commentary" and r.conditions[0]["value"] == key
    ]
    assert all(got[r.id].result == RuleResultKind.FIRED for r in commentary)
    other = next(
        r for r in by_name.values() if r.line == prefer.line and r.conditions[0]["value"] != key
    )
    assert got[other.id].result == RuleResultKind.DID_NOT_FIRE


@pytest.mark.parametrize("sic", [None, "0001"])
def test_no_sic_code_or_one_not_in_the_mapping_cannot_be_evaluated(
    db: Session, sic: str | None
) -> None:
    version = load_expected(db, runnable=True)
    submission = make_submission(db, ["general_liability"], sic=sic)
    got = results(db, evaluate(db, submission, version, EvaluationTrigger.TRIAGE))
    on_gl = [r for r in got if r.result != RuleResultKind.NOT_APPLICABLE]
    assert on_gl and all(r.result == RuleResultKind.COULD_NOT_EVALUATE for r in on_gl)
    assert all(r.missing_fields == ["industry_type"] for r in on_gl)


def test_the_endorsement_rules_load_with_their_catalogue(db: Session) -> None:
    version = load_rules_file(
        db,
        cuo(db),
        ConfigKind.ENDORSEMENT_RULES,
        ENDORSEMENT_RULES.read_bytes(),
        ENDORSEMENT_RULES.name,
    )
    assert count(db, Rule, version) == 225
    codes = db.scalars(
        select(Endorsement.code).where(Endorsement.organisation_id == version.organisation_id)
    ).all()
    assert len(set(codes)) == 15


# -- refusing a bad file --------------------------------------------------------------


def _with_row(change: dict[str, Any]) -> bytes:
    """The expected appetite file with its first rule's cells changed."""
    workbook = load_workbook(APPETITE_RULES)
    sheet = workbook["Rules"]
    header = [c.value for c in sheet[1]]
    for name in change:
        if name not in header:  # a column the expected file does not have
            header.append(name)
            sheet.cell(1, len(header)).value = name
    for name, value in change.items():
        sheet.cell(2, header.index(name) + 1).value = value
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"Field 1": "shoe_size"}, "no field called 'shoe_size'"),
        ({"Comparison 1": "greater_than"}, "Industry type cannot be compared with greater than"),
        ({"Value 1": "basket_weaving"}, "not an industry type of the appetite guide"),
        (
            {"Field 1": "year_built", "Comparison 1": "less_than", "Value 1": "1950"},
            "Year built cannot be tested by a rule on line",
        ),
        (
            {
                "Field 1": "limit_requested",
                "Comparison 1": "greater_than",
                "Value 1": "1000000",
                "Line": "property",
            },
            "Limit requested cannot be tested by a rule on line about property",
        ),
        (
            {"Field 1": "employees", "Comparison 1": "greater_than", "Value 1": "many"},
            "Employees: not a number",
        ),
        ({"Outcome": "refer"}, "no outcome called 'refer'"),
        ({"Outcome": "recommend"}, "cannot hold a recommend rule"),
        ({"Applies to": "submission"}, "a rule on the submission is not about one line"),
        ({"Message": None}, "it has no message"),
        ({"Points": -5, "Outcome": "flag"}, "points are a positive number"),
        ({"Passage": "Synthetic Appetite!F6"}, "shares passage Synthetic Appetite!F6 with row"),
        ({"Field 5": "employees", "Comparison 5": "is_missing"}, "at most 4 conditions"),
    ],
)
def test_a_bad_row_is_refused_and_nothing_is_loaded(
    db: Session, change: dict[str, Any], reason: str
) -> None:
    before = db.scalar(select(func.count()).select_from(ConfigVersion))
    with pytest.raises(LoadRefused) as refused:
        load_rules_file(db, cuo(db), ConfigKind.APPETITE_RULES, _with_row(change), "bad.xlsx")
    problems = refused.value.problems
    assert any(reason in p.reason for p in problems), [str(p) for p in problems]
    assert all(p.sheet == "Rules" and p.row is not None for p in problems)
    assert db.scalar(select(func.count()).select_from(ConfigVersion)) == before


def test_a_file_that_is_not_a_workbook_or_lacks_its_sheets_is_refused(db: Session) -> None:
    with pytest.raises(LoadRefused, match="not an Excel workbook"):
        load_rules_file(db, cuo(db), ConfigKind.APPETITE_RULES, b"hello", "notes.txt")
    workbook = Workbook()
    assert workbook.active is not None
    workbook.active.title = "Rules"
    out = io.BytesIO()
    workbook.save(out)
    with pytest.raises(LoadRefused) as refused:
        load_rules_file(db, cuo(db), ConfigKind.APPETITE_RULES, out.getvalue(), "empty.xlsx")
    assert any(p.sheet == "Industry types" for p in refused.value.problems)


def test_a_bad_sic_mapping_row_is_refused(db: Session) -> None:
    workbook = load_workbook(APPETITE_RULES)
    workbook["Industry types"].cell(3, 1, workbook["Industry types"].cell(2, 1).value)
    out = io.BytesIO()
    workbook.save(out)
    with pytest.raises(LoadRefused) as refused:
        load_rules_file(db, cuo(db), ConfigKind.APPETITE_RULES, out.getvalue(), "twice.xlsx")
    assert [(p.sheet, p.row) for p in refused.value.problems] == [("Industry types", 3)]
    assert "listed twice" in refused.value.problems[0].reason
