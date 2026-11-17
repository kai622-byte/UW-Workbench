"""The joins between lanes: stage moves, changed facts, values entered by hand."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from app import decisions, facts, listeners, workflow
from app.enums import (
    CustomFieldOrigin,
    CustomFieldScope,
    CustomFieldStatus,
    CustomFieldType,
    DecisionKind,
    FactSource,
    FactStatus,
    Stage,
)
from app.models import (
    ActivityEvent,
    CustomField,
    Fact,
    Loss,
    Submission,
    User,
    VehicleGroup,
)
from app.workflow import moves
from sqlalchemy import select
from sqlalchemy.orm import Session


def _submission(db: Session, stage: Stage = Stage.EXTRACTED) -> Submission:
    return open_submission(db, None if stage == Stage.EXTRACTED else stage)


def _user(db: Session, email_start: str = "priya") -> User:
    user = db.scalars(select(User).where(User.email.startswith(email_start))).one()
    return user


# -- stage moves ------------------------------------------------------------------------


def test_a_move_is_logged_with_its_reason(db: Session) -> None:
    submission = _submission(db, Stage.TRIAGED)
    moves.move_stage(db, submission, Stage.DECLINED, user=_user(db), reason="Out of appetite")
    db.flush()
    assert submission.stage == Stage.DECLINED
    event = db.scalars(
        select(ActivityEvent)
        .where(
            ActivityEvent.submission_id == submission.id,
            ActivityEvent.action == "submission.stage_changed",
        )
        .order_by(ActivityEvent.occurred_at.desc())
    ).first()
    assert event is not None
    assert event.details == {
        "from_stage": "triaged",
        "to_stage": "declined",
        "reason": "Out of appetite",
    }
    assert event.summary == "Moved to declined: Out of appetite"


def test_listeners_run_after_the_commit_and_not_before(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    ran: list[listeners.Pending] = []
    monkeypatch.setattr(listeners, "mode", "inline")
    monkeypatch.setattr(listeners, "run", ran.append)
    monkeypatch.setattr(workflow, "STAGE_LISTENERS", ("tests.lane:on_stage",))
    submission = _submission(db)
    moves.move_stage(db, submission, Stage.CLEARED, actor_label="clearance")
    db.flush()
    assert ran == []
    db.commit()
    assert [(p.target, p.submission_id, p.payload) for p in ran] == [
        ("tests.lane:on_stage", submission.id, moves.Move(Stage.EXTRACTED, Stage.CLEARED))
    ]


def test_nothing_runs_after_a_rollback(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    ran: list[listeners.Pending] = []
    monkeypatch.setattr(listeners, "mode", "inline")
    monkeypatch.setattr(listeners, "run", ran.append)
    monkeypatch.setattr(workflow, "STAGE_LISTENERS", ("tests.lane:on_stage",))
    moves.move_stage(db, _submission(db), Stage.CLEARED, actor_label="clearance")
    db.rollback()
    db.commit()
    assert ran == []


def test_no_listener_is_queued_while_they_are_off(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(workflow, "STAGE_LISTENERS", ("tests.lane:on_stage",))
    moves.move_stage(db, _submission(db), Stage.CLEARED, actor_label="clearance")
    assert "pending_listeners" not in db.info


# -- facts a decision rested on ---------------------------------------------------------


def _fact(db: Session, submission: Submission) -> Fact:
    fact = db.scalars(
        select(Fact).where(Fact.submission_id == submission.id, Fact.subject_type == "insured")
    ).first()
    assert fact is not None
    return fact


def test_a_changed_value_says_which_decision_may_not_hold(db: Session) -> None:
    submission = _submission(db, Stage.TRIAGED)
    fact = _fact(db, submission)
    decisions.record_basis(
        db, submission, DecisionKind.TRIAGE, [("insured", submission.insured_id, fact.field)]
    )
    db.flush()
    reviewer = _user(db)
    fact.value = "something else"
    fact.status = FactStatus.OVERRIDDEN
    fact.original_value = "0"
    fact.override_reason = "test"
    fact.reviewed_by_user_id = reviewer.id
    fact.reviewed_at = datetime.now(UTC)
    db.flush()
    items = [a for a in submission.attention if a["code"] == "decision_may_not_hold"]
    assert len(items) == 1
    assert items[0]["decision"] == "triage"
    assert "triage" in items[0]["message"]
    # Nothing is reversed.
    assert submission.stage == Stage.TRIAGED


def test_confirming_the_same_value_raises_nothing_but_tells_the_lanes(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    submission = _submission(db, Stage.EXTRACTED)
    fact = db.scalars(
        select(Fact).where(Fact.submission_id == submission.id, Fact.status == FactStatus.PROPOSED)
    ).first()
    assert fact is not None
    decisions.record_basis(
        db, submission, DecisionKind.CLEARANCE, [(fact.subject_type, fact.subject_id, fact.field)]
    )
    db.flush()
    queued: list[listeners.Pending] = []
    monkeypatch.setattr(listeners, "mode", "inline")
    monkeypatch.setattr(listeners, "queue", lambda _db, items: queued.extend(items))
    monkeypatch.setattr(decisions, "FACT_LISTENERS", ("tests.lane:on_facts",))
    reviewer = _user(db)
    fact.status = FactStatus.CONFIRMED
    fact.reviewed_by_user_id = reviewer.id
    fact.reviewed_at = datetime.now(UTC)
    db.flush()
    assert not [a for a in submission.attention if a["code"] == "decision_may_not_hold"]
    assert len(queued) == 1
    change = queued[0].payload[0]
    assert change.field == fact.field and change.value_changed is False


def test_a_value_with_no_decision_resting_on_it_raises_nothing(db: Session) -> None:
    submission = _submission(db, Stage.TRIAGED)
    fact = _fact(db, submission)
    fact.value = "something else"
    db.flush()
    assert not [a for a in submission.attention if a["code"] == "decision_may_not_hold"]


# -- values entered by hand -------------------------------------------------------------


def test_a_person_enters_a_missing_sic_code(db: Session) -> None:
    submission = _submission(db)
    submission.insured.sic_code = None
    for seeded in db.scalars(
        select(Fact).where(Fact.submission_id == submission.id, Fact.field == "sic_code")
    ):
        db.delete(seeded)
    db.flush()
    fact = facts.enter_value(db, submission, "insured.sic_code", "5715", _user(db))
    assert submission.insured.sic_code == "5715"
    assert fact.source_type == FactSource.USER and fact.status == FactStatus.CONFIRMED
    with pytest.raises(facts.ValueRefused, match="already has a value"):
        facts.enter_value(db, submission, "insured.sic_code", "7642", _user(db))


def test_an_excess_limit_entered_by_hand_adds_the_excess_line(db: Session) -> None:
    submission = next(
        s for s in (open_submission(db, None, i) for i in range(30)) if "excess" not in s.lines
    )
    facts.enter_value(db, submission, "coverage.excess.limit", "$10,000,000", _user(db))
    assert "excess" in submission.lines
    assert submission.requested_coverage["excess"]["limit"] == "10000000"


@pytest.mark.parametrize(
    ("path", "value", "message"),
    [
        ("insured.shoe_size", "9", "No such field"),
        ("claims[0].paid", "9", "add a record instead"),
        ("coverage.commercial_auto.liability_limit", "a lot", "Not a valid"),
    ],
)
def test_values_that_cannot_be_entered_are_refused(
    db: Session, path: str, value: Any, message: str
) -> None:
    with pytest.raises(facts.ValueRefused, match=message):
        facts.enter_value(db, _submission(db), path, value, _user(db))


def test_an_added_field_takes_a_value(db: Session) -> None:
    submission = _submission(db)
    db.add(
        CustomField(
            organisation_id=submission.organisation_id,
            key="liquor_share",
            label="Share of sales from liquor",
            type=CustomFieldType.NUMBER,
            scope=CustomFieldScope.SUBMISSION,
            status=CustomFieldStatus.ACTIVE,
            origin=CustomFieldOrigin.MANUAL,
        )
    )
    db.flush()
    fact = facts.enter_value(db, submission, "custom.liquor_share", "55", _user(db))
    assert submission.custom_values["liquor_share"] == 55
    assert fact.field == "custom.liquor_share"
    with pytest.raises(facts.ValueRefused, match="No active added field"):
        facts.enter_value(db, submission, "custom.not_there", "1", _user(db))


def test_a_claim_added_by_hand_keeps_a_missing_amount_missing(db: Session) -> None:
    submission = _submission(db)
    loss = facts.add_record(
        db,
        submission,
        "claims",
        {"claim_number": "HAND-1", "date_of_loss": "2025-03-01", "paid": "12,000", "reserved": ""},
        _user(db),
    )
    assert isinstance(loss, Loss)
    assert loss.paid == Decimal("12000.00") and loss.reserved is None and loss.incurred is None
    written = db.scalars(select(Fact.field).where(Fact.subject_id == loss.id)).all()
    assert sorted(written) == ["claim_number", "date_of_loss", "paid"]


def test_vehicle_groups_are_checked_when_added_by_hand(db: Session) -> None:
    submission = _submission(db)
    group = facts.add_record(
        db,
        submission,
        "vehicles",
        {"vehicle_type": "Trucks", "truck_size": "heavy", "radius": "long haul", "count": "4"},
        _user(db),
    )
    assert isinstance(group, VehicleGroup)
    assert (group.vehicle_type, group.truck_size, group.radius, group.count) == (
        "trucks_tractors_trailers",
        "heavy",
        "long_distance",
        4,
    )
    with pytest.raises(facts.ValueRefused, match="Only trucks"):
        facts.add_record(
            db,
            submission,
            "vehicles",
            {"vehicle_type": "private passenger", "truck_size": "light", "count": "2"},
            _user(db),
        )
    with pytest.raises(facts.ValueRefused, match="needs"):
        facts.add_record(db, submission, "vehicles", {"vehicle_type": "public"}, _user(db))


def test_unknown_records_are_refused(db: Session) -> None:
    with pytest.raises(facts.ValueRefused):
        facts.add_record(db, _submission(db), "buildings", {}, _user(db))


def test_a_savepoint_commit_runs_no_listener_until_the_transaction_commits(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    ran: list[listeners.Pending] = []
    monkeypatch.setattr(listeners, "mode", "inline")
    monkeypatch.setattr(listeners, "run", ran.append)
    monkeypatch.setattr(workflow, "STAGE_LISTENERS", ("tests.lane:on_stage",))
    nested = db.begin_nested()
    moves.move_stage(db, _submission(db), Stage.CLEARED, actor_label="clearance")
    nested.commit()
    assert ran == []
    db.commit()
    assert len(ran) == 1


def test_a_deleted_fact_unsettles_the_decision_that_rested_on_it(db: Session) -> None:
    submission = _submission(db, Stage.TRIAGED)
    fact = _fact(db, submission)
    decisions.record_basis(
        db, submission, DecisionKind.TRIAGE, [("insured", submission.insured_id, fact.field)]
    )
    db.flush()
    db.delete(fact)
    db.flush()
    assert [a["decision"] for a in submission.attention if a["code"] == "decision_may_not_hold"]


def test_facts_removed_in_bulk_unsettle_decisions_too(db: Session) -> None:
    submission = _submission(db, Stage.TRIAGED)
    fact = _fact(db, submission)
    decisions.record_basis(
        db, submission, DecisionKind.CLEARANCE, [("insured", submission.insured_id, fact.field)]
    )
    db.flush()
    decisions.facts_removed(db, [fact])
    assert [a["decision"] for a in submission.attention if a["code"] == "decision_may_not_hold"]


def open_submission(db: Session, stage: Stage | None = None, index: int = 0) -> Submission:
    """One of the seeded open book's submissions (which stop at "extracted"), moved to
    `stage` for a test that needs a later one."""
    found = db.scalars(
        select(Submission)
        .where(Submission.reference.startswith("SUB-"), Submission.stage == Stage.EXTRACTED)
        .order_by(Submission.reference)
        .offset(index)
        .limit(1)
    ).one()
    if stage is not None:
        found.stage = stage
        db.flush()
    return found
