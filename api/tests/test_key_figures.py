"""A submission's key figures (depth contract 19): each figure is the one
its own topic's code gives, missing is unknown and counted, no premium reaches the answer,
and a figure is out of line only when a fired Caution or Adverse rule read a value it rests
on."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from app import clock
from app.config import get_settings
from app.enums import (
    ConfigKind,
    EvaluationKind,
    EvaluationTrigger,
    FactStatus,
    Line,
    OutcomeKind,
    OutcomeSource,
    RuleOutcome,
    RuleResultKind,
    RuleSubject,
    Stage,
)
from app.facts import person_fact
from app.key_figures import KeyFigureOut, KeyFiguresOut, days_to_effective, key_figures
from app.models import (
    Building,
    ConfigVersion,
    Exposure,
    Fact,
    Organisation,
    Outcome,
    Rule,
    RuleEvaluation,
    RuleResult,
    Submission,
    User,
)
from app.property.values import insured_values
from app.risk import exposure
from app.risk.grid import loss_grid
from app.rules.evaluate import current_evaluation
from app.rules.values import Reader, Subject
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

SignIn = Callable[[str], dict[str, str]]
OPEN = (Stage.TRIAGED, Stage.IN_REVIEW)


def _with(db: Session, *lines: Line) -> Submission:
    """The first open submission asking for every one of `lines`."""
    for submission in db.scalars(
        select(Submission)
        .where(Submission.stage.in_(OPEN), Submission.effective_date.is_not(None))
        .order_by(Submission.reference)
    ):
        if all(line.value in submission.lines for line in lines):
            return submission
    raise AssertionError(f"no seeded open submission asks for {lines}")


def _with_facts(db: Session) -> Submission:
    """An open general liability submission whose revenue and exposure rows carry facts."""
    for submission in db.scalars(
        select(Submission)
        .where(Submission.stage.in_(OPEN), Submission.effective_date.is_not(None))
        .order_by(Submission.reference)
    ):
        if Line.GENERAL_LIABILITY.value not in submission.lines:
            continue
        reader = Reader(db, submission, None)
        rows = [
            e
            for e in submission.exposures
            if e.line == Line.GENERAL_LIABILITY and e.removed_at is None
        ]
        if reader.fact("insured", submission.insured.id, "annual_revenue") and any(
            reader.fact("exposure", e.id, "amount") for e in rows
        ):
            return submission
    raise AssertionError("no seeded submission has the facts the test reads")


def _figures(answer: KeyFiguresOut) -> dict[str, KeyFigureOut]:
    every = [*answer.submission]
    for line in answer.lines:
        every += [*line.asked_for, *line.exposure, line.losses]
    return {f.key: f for f in every}


def _value(figure: KeyFigureOut, at: int = 0) -> Decimal | None:
    return figure.amounts[at].value


def _remove(row: Any) -> None:
    row.removed_at = datetime.now(UTC)
    row.removed_reason = "removed in a test"


# -- the route -----------------------------------------------------------------------------


def test_the_route_answers_the_figures_and_another_organisations_submission_is_404(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    submission = _with(db, Line.GENERAL_LIABILITY)
    url = f"/api/submissions/{submission.id}/key-figures"
    response = client.get(url, headers=sign_in("priya"))
    assert response.status_code == 200, response.text
    body = response.json()
    assert [f["key"] for f in body["submission"]] == [
        "days_to_effective",
        "years_in_business",
        "annual_revenue",
    ]
    assert [x["line"] for x in body["lines"]] == [
        x for x in (line.value for line in Line) if x in submission.lines
    ]
    assert body["losses_basis"] == "losses as reported: undeveloped, untrended"

    other = Organisation(name="Elsewhere", slug=f"elsewhere-{uuid.uuid4().hex[:6]}")
    db.add(other)
    db.flush()
    submission.organisation_id = other.id
    db.flush()
    assert client.get(url, headers=sign_in("priya")).status_code == 404


# -- each figure is the one its topic gives (K3) -------------------------------------------


@pytest.mark.parametrize(
    "lines",
    [
        (Line.GENERAL_LIABILITY, Line.COMMERCIAL_AUTO, Line.WORKERS_COMPENSATION),
        (Line.GENERAL_LIABILITY, Line.EXCESS, Line.PROPERTY),
    ],
)
def test_each_figure_equals_the_figure_its_topic_gives(
    db: Session, lines: tuple[Line, ...]
) -> None:
    submission = _with(db, *lines)
    answer = key_figures(db, submission)
    found = _figures(answer)
    view = exposure.view(db, submission)
    grid = loss_grid(submission)
    assert grid is not None

    # The submission's three.
    assert _value(found["annual_revenue"]) == submission.insured.annual_revenue
    years = Reader(db, submission, None).read(
        Subject(RuleSubject.SUBMISSION, submission, None, "The submission", submission.id),
        "years_in_business",
    )
    assert _value(found["years_in_business"]) == years.value
    days = days_to_effective(db, submission)
    assert days is not None and _value(found["days_to_effective"]) == abs(days)
    # Each opens its topic: the insured's own figures, Named insureds, where the first
    # named insured is; a property figure, the Insured values part of Property exposures.
    assert [
        found[k].topic for k in ("days_to_effective", "years_in_business", "annual_revenue")
    ] == [
        "coverages",
        "named_insureds",
        "named_insureds",
    ]

    for line in answer.lines:
        coverage = submission.requested_coverage.get(line.line.value) or {}
        asked = line.asked_for[0]
        for amount, name in zip(asked.amounts, _ASKED[line.line], strict=True):
            given = coverage.get(name)
            assert amount.value == (Decimal(str(given)) if given not in (None, "") else None)
        # Losses: the loss grid's five-year total for the line, as reported.
        total = grid.totals[line.line.value]
        if total.state == "known":
            assert _value(line.losses) == total.incurred
            assert line.losses.note is not None and line.losses.note.startswith(
                f"{total.count} claim"
            )
        else:
            assert _value(line.losses) is None
        if line.line == Line.EXCESS:
            assert view.tower is not None
            present = [p for p in view.tower.underlying if p.removed_at is None]
            assert [(f.amounts[0].value, f.amounts[1].value) for f in line.exposure] == [
                (p.limit_each, p.limit_aggregate) for p in present
            ] or (not present and _value(line.exposure[0]) is None)
        elif line.line == Line.PROPERTY:
            assert view.property is not None
            # As Insured values sums it, which the figure opens.
            assert line.exposure[0].topic == "insured_values"
            summed = insured_values(submission).measures["total"].sum
            amount = line.exposure[0].amounts[0]
            assert (amount.value, amount.unknown) == (summed.value, summed.unknown)
            assert amount.known == (summed.at_least if summed.given else None)
            assert line.exposure[0].note is not None
            assert line.exposure[0].note.startswith(f"{view.property.premises} premises")
        else:
            held = next(x for x in view.lines if x.line == line.line)
            measured = [f for f in line.exposure if ".exposure." in f.key]
            assert [f.amounts[0] for f in measured] == [t.total for t in held.totals]
            if line.line == Line.COMMERCIAL_AUTO:
                assert view.vehicles is not None
                units = found["commercial_auto.vehicles.power_units"].amounts[0]
                assert units == view.vehicles.power_units


_ASKED = {
    Line.GENERAL_LIABILITY: ["each_occurrence", "general_aggregate"],
    Line.COMMERCIAL_AUTO: ["liability_limit"],
    Line.WORKERS_COMPENSATION: ["employers_liability_limit"],
    Line.EXCESS: ["limit"],
    Line.PROPERTY: ["deductible"],
}


def test_nothing_is_worked_out_or_added_across_lines_or_measures(db: Session) -> None:
    submission = _with(db, Line.GENERAL_LIABILITY, Line.COMMERCIAL_AUTO)
    answer = key_figures(db, submission)
    # Every figure's unit is one of the contract's, and no key names a ratio or a sum.
    for figure in _figures(answer).values():
        assert figure.unit in ("money", "count", "area", "distance", "days", "years")
        assert not any(word in figure.key for word in ("ratio", "per_", "share", "total"))


# -- unknown, never zero (K5) --------------------------------------------------------------


def test_a_line_with_no_rows_still_has_its_row_and_reads_unknown(db: Session) -> None:
    submission = _with(db, Line.GENERAL_LIABILITY)
    for row in submission.exposures:
        if row.line == Line.GENERAL_LIABILITY:
            _remove(row)
    db.flush()
    answer = key_figures(db, submission)
    line = next(x for x in answer.lines if x.line == Line.GENERAL_LIABILITY)
    assert [f.key for f in line.exposure] == ["general_liability.exposure"]
    amount = line.exposure[0].amounts[0]
    assert amount.value is None and amount.known is None and amount.rows == 0
    assert line.exposure[0].unknown == 1
    assert answer.unknown >= 1


def test_a_total_with_a_row_missing_is_at_least_with_the_count(db: Session) -> None:
    submission = _with(db, Line.GENERAL_LIABILITY)
    row = next(
        e
        for e in submission.exposures
        if e.line == Line.GENERAL_LIABILITY and e.amount is not None and e.removed_at is None
    )
    db.add(
        Exposure(
            organisation_id=submission.organisation_id,
            submission_id=submission.id,
            line=row.line,
            class_code=row.class_code,
            state="ZZ",
            location_id=None,
            measure=row.measure,
            unit_label=row.unit_label,
            amount=None,
        )
    )
    db.flush()
    db.refresh(submission)
    found = _figures(key_figures(db, submission))
    figure = next(
        f
        for k, f in found.items()
        if k.startswith(f"general_liability.exposure.{row.measure}")
        and (row.measure != "each" or f".{row.class_code}" in k)
    )
    amount = figure.amounts[0]
    assert amount.value is None
    assert amount.known is not None and amount.known >= row.amount  # type: ignore[operator]
    assert amount.unknown == 1
    # "At least" is not unknown: it carries its own count, so the head does not count it.
    assert figure.unknown == 0


def test_a_year_with_no_loss_run_is_never_a_year_without_claims(db: Session) -> None:
    submission = _with(db, Line.GENERAL_LIABILITY)
    for period in list(submission.loss_periods):
        if period.line == Line.GENERAL_LIABILITY:
            db.delete(period)
    db.flush()
    db.refresh(submission)
    assert not [p for p in submission.loss_periods if p.line == Line.GENERAL_LIABILITY]
    answer = key_figures(db, submission)
    losses = next(x for x in answer.lines if x.line == Line.GENERAL_LIABILITY).losses
    assert _value(losses) is None and losses.unknown == 1
    assert losses.note is not None and losses.note.startswith("5 years with no loss run")


def test_an_effective_date_not_given_and_one_that_has_passed(db: Session) -> None:
    submission = _with(db, Line.GENERAL_LIABILITY)
    today = clock.today(db, submission.organisation_id)
    submission.effective_date = today - timedelta(days=3)
    db.flush()
    days = _figures(key_figures(db, submission))["days_to_effective"]
    assert days.label == "since the effective date passed"
    assert _value(days) == 3

    submission.effective_date = None
    db.flush()
    answer = key_figures(db, submission)
    found = _figures(answer)
    assert _value(found["days_to_effective"]) is None
    # The years in business count to the effective date, as the rules read them.
    assert _value(found["years_in_business"]) is None
    for line in answer.lines:
        assert _value(line.losses) is None
        assert line.losses.note == "no effective date, so no policy years"
    assert answer.unknown >= 2 + len(answer.lines)


@pytest.fixture
def settable(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """A review link: "today" may be set."""
    monkeypatch.setattr(get_settings(), "allow_set_date", True)
    yield


def test_the_days_to_the_effective_date_move_with_today_and_those_from_receipt_do_not(
    db: Session, settable: None
) -> None:
    submission = _with(db, Line.GENERAL_LIABILITY)
    submission.effective_date = clock.real_today(db, submission.organisation_id) + timedelta(60)
    db.flush()

    def from_receipt() -> Any:
        return (
            Reader(db, submission, None)
            .read(
                Subject(RuleSubject.SUBMISSION, submission, None, "The submission", submission.id),
                "days_to_effective_date",
            )
            .value
        )

    before = _value(_figures(key_figures(db, submission))["days_to_effective"])
    receipt = from_receipt()
    organisation = db.get_one(Organisation, submission.organisation_id)
    organisation.today_override = clock.real_today(db, organisation) + timedelta(days=5)
    db.flush()
    after = _value(_figures(key_figures(db, submission))["days_to_effective"])
    assert before == 60 and after == 55
    assert from_receipt() == receipt


# -- never a premium (K4) ------------------------------------------------------------------


def test_no_premium_reaches_the_answer(client: TestClient, sign_in: SignIn, db: Session) -> None:
    submission = _with(db, Line.EXCESS)
    policy = next(p for p in submission.underlying_policies if p.removed_at is None)
    policy.premium = Decimal("987654.32")
    db.add(
        Outcome(
            organisation_id=submission.organisation_id,
            submission_id=submission.id,
            kind=OutcomeKind.INDICATED,
            occurred_on=date(2026, 11, 20),
            premium=Decimal("876543.21"),
            source=OutcomeSource.PERSON,
            recorded_by_user_id=submission.assigned_underwriter_id
            or db.scalars(
                select(User.id).where(User.organisation_id == submission.organisation_id)
            ).first(),
        )
    )
    db.flush()
    response = client.get(f"/api/submissions/{submission.id}/key-figures", headers=sign_in("priya"))
    assert response.status_code == 200, response.text
    assert "987654" not in response.text and "876543" not in response.text
    assert "premium" not in response.text.lower()


# -- a removed row counts for nothing (DP12) -----------------------------------------------


def test_a_removed_row_counts_for_nothing(db: Session) -> None:
    submission = _with(db, Line.PROPERTY)
    location = next(loc for loc in submission.locations if loc.removed_at is None)
    # A building of the submission's with every value known, so the sum moves by it.
    values = (Decimal("1000000"), Decimal("200000"), Decimal("50000"))
    gone = Building(
        organisation_id=submission.organisation_id,
        location_id=location.id,
        number=99,
        building_value=values[0],
        contents_value=values[1],
        business_income_value=values[2],
    )
    db.add(gone)
    db.flush()
    db.refresh(location)
    before = _figures(key_figures(db, submission))["property.insured_value"].amounts[0]
    _remove(gone)
    db.flush()
    after = _figures(key_figures(db, submission))["property.insured_value"]
    assert before.known is not None and after.amounts[0].known == before.known - sum(values)
    assert after.amounts[0].rows == before.rows - 1


# -- out of line (K9) ----------------------------------------------------------------------


def _install(
    db: Session,
    submission: Submission,
    entries: list[tuple[Rule, RuleResultKind, list[Any]]],
    kind: EvaluationKind = EvaluationKind.APPETITE_RULES,
) -> None:
    """A current evaluation of `kind` with the given results, as the rules' own run keeps
    them; only the results are made here, nothing is evaluated."""
    version_id = entries[0][0].version_id
    db.execute(
        update(RuleEvaluation)
        .where(
            RuleEvaluation.submission_id == submission.id,
            RuleEvaluation.kind == kind,
            RuleEvaluation.is_current.is_(True),
        )
        .values(is_current=False)
    )
    evaluation = RuleEvaluation(
        id=uuid.uuid4(),
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        version_id=version_id,
        kind=kind,
        trigger=EvaluationTrigger.TRIAGE,
        is_current=True,
    )
    db.add(evaluation)
    db.flush()
    for rule, result, facts in entries:
        db.add(
            RuleResult(
                organisation_id=submission.organisation_id,
                evaluation_id=evaluation.id,
                rule_id=rule.id,
                result=result,
                subjects=[],
                missing_fields=[],
                facts_read=facts,
            )
        )
    db.flush()


def _rules(db: Session, submission: Submission, outcome: RuleOutcome, count: int) -> list[Rule]:
    evaluation = current_evaluation(db, submission, EvaluationKind.APPETITE_RULES)
    assert evaluation is not None
    version = db.get_one(ConfigVersion, evaluation.version_id)
    found = list(
        db.scalars(
            select(Rule)
            .where(Rule.version_id == version.id, Rule.outcome == outcome)
            .order_by(Rule.ordinal)
        )
    )[:count]
    assert len(found) == count
    return found


def test_a_figure_a_fired_undesirable_rule_read_is_out_of_line_and_others_are_not(
    db: Session,
) -> None:
    submission = _with_facts(db)
    reader = Reader(db, submission, None)
    revenue = reader.fact("insured", submission.insured.id, "annual_revenue")
    aggregate = reader.fact(
        "submission", submission.id, "requested_coverage.general_liability.general_aggregate"
    )
    effective = reader.fact("submission", submission.id, "effective_date")
    asked = reader.fact(
        "submission", submission.id, "requested_coverage.general_liability.each_occurrence"
    )
    gl_rows = [
        f
        for e in submission.exposures
        if e.line == Line.GENERAL_LIABILITY and e.removed_at is None
        for f in reader.fact("exposure", e.id, "amount")
    ]
    assert revenue and aggregate and effective and asked and gl_rows
    caution, unevaluated, receipt = _rules(db, submission, RuleOutcome.COMMENT, 3)
    for rule in (caution, unevaluated, receipt):
        rule.outcome = RuleOutcome.DECLINE
    receipt.conditions = [{"field": "days_to_effective_date", "is": "less_than", "value": 30}]
    (attractive,) = _rules(db, submission, RuleOutcome.PREFER, 1)
    note = next(r for r in _rules(db, submission, RuleOutcome.COMMENT, 6) if r.outcome == "comment")
    _install(
        db,
        submission,
        [
            (caution, RuleResultKind.FIRED, revenue),
            (attractive, RuleResultKind.FIRED, aggregate),
            (note, RuleResultKind.FIRED, asked),
            (unevaluated, RuleResultKind.COULD_NOT_EVALUATE, gl_rows),
            # A rule on the days from receipt reads the effective date (K3a).
            (receipt, RuleResultKind.FIRED, effective),
        ],
    )
    found = _figures(key_figures(db, submission))
    marked = found["annual_revenue"].out_of_line
    assert marked is not None
    word = "Decline suggested" if caution.applies_to == "submission" else "Undesirable"
    assert (marked.word, marked.rule_id, marked.rule_name) == (word, caution.id, caution.name)
    assert marked.words  # the rule in plain words, worded by code
    # A Preferred rule and a Note mark nothing (they read the asked-for limits).
    assert found["general_liability.asked_for"].out_of_line is None
    assert all(
        f.out_of_line is None for k, f in found.items() if k.startswith("general_liability.")
    )  # nor a rule that could not be evaluated
    # Neither figure that counts from the effective date is marked by the days from receipt.
    assert found["days_to_effective"].out_of_line is None
    assert found["years_in_business"].out_of_line is None


def _playbook_rule(db: Session, submission: Submission) -> Rule:
    from app.rules.loader import current_version

    playbook = current_version(db, submission.organisation_id, ConfigKind.PLAYBOOK)
    assert playbook is not None, "the seed approves the playbook"
    found = db.scalars(
        select(Rule)
        .where(Rule.version_id == playbook.id, Rule.outcome == RuleOutcome.FLAG)
        .order_by(Rule.ordinal)
        .limit(1)
    ).one()
    return found


def test_a_red_flag_of_the_playbook_marks_a_figure_it_read(db: Session) -> None:
    submission = _with_facts(db)
    revenue = Reader(db, submission, None).fact("insured", submission.insured.id, "annual_revenue")
    red = _playbook_rule(db, submission)
    _install(db, submission, [(red, RuleResultKind.FIRED, revenue)], EvaluationKind.PLAYBOOK_RULES)
    marked = _figures(key_figures(db, submission))["annual_revenue"].out_of_line
    assert marked is not None
    assert (marked.word, marked.tier, marked.rule_id) == ("Red flag", "flag", red.id)


def test_an_undesirable_rule_outranks_a_red_flag_on_the_same_figure(db: Session) -> None:
    submission = _with_facts(db)
    revenue = Reader(db, submission, None).fact("insured", submission.insured.id, "annual_revenue")
    red = _playbook_rule(db, submission)
    _install(db, submission, [(red, RuleResultKind.FIRED, revenue)], EvaluationKind.PLAYBOOK_RULES)
    (adverse,) = _rules(db, submission, RuleOutcome.DECLINE, 1)
    _install(db, submission, [(adverse, RuleResultKind.FIRED, revenue)])
    marked = _figures(key_figures(db, submission))["annual_revenue"].out_of_line
    assert marked is not None and marked.rule_id == adverse.id and marked.tier == "decline"


def test_a_figure_resting_on_an_unconfirmed_value_says_so(db: Session) -> None:
    submission = _with_facts(db)
    fact = db.scalars(
        select(Fact).where(
            Fact.submission_id == submission.id,
            Fact.subject_type == "insured",
            Fact.field == "annual_revenue",
        )
    ).one()
    fact.status = FactStatus.PROPOSED
    db.flush()
    assert _figures(key_figures(db, submission))["annual_revenue"].unconfirmed is True
    reviewer = db.scalars(
        select(User.id).where(User.organisation_id == submission.organisation_id)
    ).first()
    fact.status = FactStatus.CONFIRMED
    fact.reviewed_by_user_id = reviewer
    fact.reviewed_at = datetime.now(UTC)
    db.flush()
    assert _figures(key_figures(db, submission))["annual_revenue"].unconfirmed is False


def test_the_effective_date_today_and_the_head_counts_a_pair_once(db: Session) -> None:
    submission = _with(db, Line.GENERAL_LIABILITY)
    submission.effective_date = clock.today(db, submission.organisation_id)
    coverage = dict(submission.requested_coverage)
    coverage["general_liability"] = {
        **(coverage.get("general_liability") or {}),
        "each_occurrence": None,
        "general_aggregate": None,
    }
    submission.requested_coverage = coverage
    db.flush()
    found = _figures(key_figures(db, submission))
    assert _value(found["days_to_effective"]) == 0
    assert found["days_to_effective"].label == "to the effective date: it is today"
    # Each occurrence and aggregate both unknown read "unknown" once, and count once.
    assert found["general_liability.asked_for"].unknown == 1


def test_the_brief_and_the_card_count_the_days_alike(db: Session) -> None:
    from app.tick.standing import _effective

    submission = _with(db, Line.GENERAL_LIABILITY)
    today = clock.today(db, submission.organisation_id)
    submission.effective_date = today + timedelta(days=7)
    db.flush()
    assert _effective(db, submission, today) == (7, "effective in 7 days")
    assert days_to_effective(db, submission, today) == 7
    assert _value(_figures(key_figures(db, submission))["days_to_effective"]) == 7


def test_the_losses_rest_on_the_effective_date_and_a_class_total_on_its_class(
    db: Session,
) -> None:
    submission = _with(db, Line.GENERAL_LIABILITY)
    fact = db.scalars(
        select(Fact).where(
            Fact.submission_id == submission.id,
            Fact.subject_type == "submission",
            Fact.field == "effective_date",
        )
    ).first()
    assert fact is not None and fact.status == FactStatus.PROPOSED
    found = _figures(key_figures(db, submission))
    # The five policy years count back from the effective date, which no one confirmed.
    assert found["general_liability.losses"].unconfirmed is True


def test_a_rule_that_read_the_class_of_an_each_row_marks_that_class_total(db: Session) -> None:
    submission = _with_facts(db)
    person = db.scalars(
        select(User).where(User.organisation_id == submission.organisation_id)
    ).first()
    assert person is not None
    # An `each` row on general liability, its class given by a person.
    row = Exposure(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        line=Line.GENERAL_LIABILITY,
        class_code="ZZ-1",
        state=None,
        location_id=None,
        measure="each",
        unit_label="holes",
        amount=Decimal("18"),
    )
    db.add(row)
    db.flush()
    person_fact(db, submission, "exposure", row.id, "class_code", "ZZ-1", person)
    db.flush()
    db.refresh(submission)
    reader = Reader(db, submission, None)
    (caution,) = _rules(db, submission, RuleOutcome.COMMENT, 1)
    caution.outcome = RuleOutcome.DECLINE
    _install(
        db,
        submission,
        [(caution, RuleResultKind.FIRED, reader.fact("exposure", row.id, "class_code"))],
    )
    found = _figures(key_figures(db, submission))
    key = next(k for k in found if ".exposure.each." in k and f".{row.class_code}" in k)
    marked = found[key].out_of_line
    assert marked is not None and marked.rule_id == caution.id
