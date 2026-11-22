"""Outcomes after the hand-off (plan section 10, "Outcomes and stages"): quoted leaves
the submission open, bound, lost and withdrawn end it; bound or lost bring a quoted
outcome when none exists; a withdrawal alone is not a quote; the premium round-trips
as a string, exactly as entered, and stays out of the log."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

import pytest
from app import clock
from app.db import get_engine
from app.enums import OutcomeKind, OutcomeSource, RoleKey, Stage
from app.handoff import endorsements, outcomes
from app.models import ActivityEvent, Organisation, Outcome, Submission, User
from app.workflow import handoff as actions
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

SignIn = Callable[[str], dict[str, str]]


def today() -> date:
    """The organisation's today, read from the clock when it is asked for, so a run
    across midnight compares the same day the API does."""
    with Session(get_engine()) as session:
        organisation = session.scalars(select(Organisation)).first()
        assert organisation is not None
        return clock.today(session, organisation)


# Stands for "two days after today" in a parametrised body, worked out when the test runs.
IN_TWO_DAYS = "in two days"


@pytest.fixture
def ready(db: Session, person: Callable[[RoleKey], User]) -> Submission:
    """A seeded submission in review, handed off: ready for rating with no outcome."""
    submission = db.scalars(
        select(Submission)
        .where(Submission.reference.startswith("SUB-"), Submission.stage == Stage.IN_REVIEW)
        .order_by(Submission.reference)
        .limit(1)
    ).one()
    # Priya's file, who records its outcomes (depth contract section 11).
    priya = db.scalar(select(User).where(User.email.startswith("priya.")))
    assert priya is not None
    submission.assigned_underwriter_id = priya.id
    endorsements.recommend_on_review(db, submission)
    actions.hand_off(db, submission, person(RoleKey.UNDERWRITER))
    db.flush()
    assert submission.stage == Stage.READY_FOR_RATING
    return submission


def _record(
    client: TestClient, headers: dict[str, str], submission: Submission, **body: Any
) -> Any:
    body.setdefault("occurred_on", today().isoformat())
    if body["occurred_on"] == IN_TWO_DAYS:
        body["occurred_on"] = (today() + timedelta(days=2)).isoformat()
    return client.post(f"/api/submissions/{submission.id}/outcomes", headers=headers, json=body)


def _kinds(db: Session, submission: Submission) -> list[OutcomeKind]:
    return [o.kind for o in outcomes.of(db, submission)]


def test_quoted_leaves_it_open_and_only_once(
    client: TestClient, sign_in: SignIn, db: Session, ready: Submission
) -> None:
    headers = sign_in("dexter")  # an assistant may record outcomes
    response = _record(client, headers, ready, kind="quoted", premium="12500.75")
    assert response.status_code == 200, response.text
    assert response.json()["stage"] == "ready_for_rating"
    assert _record(client, headers, ready, kind="quoted").status_code == 422
    body = client.get(f"/api/submissions/{ready.id}/handoff", headers=headers).json()
    assert [(o["kind"], o["premium"]) for o in body["outcomes"]] == [("quoted", "12500.75")]
    assert body["outcomes"][0]["recorded_by"]["name"]
    assert body["outcomes"][0]["source"] == "person"


def test_bound_brings_its_quote_and_the_premium_round_trips_unchanged(
    client: TestClient, sign_in: SignIn, db: Session, ready: Submission
) -> None:
    headers = sign_in("priya")
    response = _record(client, headers, ready, kind="bound", premium="42375.50", note="As rated")
    assert response.status_code == 200, response.text
    assert response.json()["stage"] == "bound"
    assert _kinds(db, ready) == [OutcomeKind.QUOTED, OutcomeKind.BOUND]
    quoted, bound = outcomes.of(db, ready)
    assert quoted.premium is None, "the premium is the bound one's; nothing is copied or computed"
    body = client.get(f"/api/submissions/{ready.id}/handoff", headers=headers).json()
    assert [o["premium"] for o in body["outcomes"]] == [None, "42375.50"]
    assert isinstance(body["outcomes"][1]["premium"], str)
    # Ended: nothing more can be recorded.
    assert _record(client, headers, ready, kind="lost").status_code == 409
    # The premium stays in the outcome: the log says one was recorded, not what it was.
    events = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.submission_id == ready.id, ActivityEvent.action == "outcome.recorded"
        )
    ).all()
    assert len(events) == 2
    for event in events:
        assert "42375" not in event.summary and "42375" not in str(event.details)
    assert bound.source == OutcomeSource.PERSON and bound.recorded_by_user_id is not None


def test_lost_brings_its_quote(
    client: TestClient, sign_in: SignIn, db: Session, ready: Submission
) -> None:
    response = _record(client, sign_in("priya"), ready, kind="lost", note="Went elsewhere")
    assert response.status_code == 200, response.text
    assert response.json()["stage"] == "lost"
    assert _kinds(db, ready) == [OutcomeKind.QUOTED, OutcomeKind.LOST]


def test_a_withdrawal_alone_is_not_a_quote(
    client: TestClient, sign_in: SignIn, db: Session, ready: Submission
) -> None:
    response = _record(client, sign_in("priya"), ready, kind="withdrawn")
    assert response.status_code == 200, response.text
    assert response.json()["stage"] == "withdrawn"
    assert _kinds(db, ready) == [OutcomeKind.WITHDRAWN]


def test_withdrawn_after_a_quote_keeps_the_quote(
    client: TestClient, sign_in: SignIn, db: Session, ready: Submission
) -> None:
    headers = sign_in("priya")
    earlier = (today() - timedelta(days=3)).isoformat()
    assert _record(client, headers, ready, kind="quoted", occurred_on=earlier).status_code == 200
    # An ending cannot come before its quote.
    before = (today() - timedelta(days=5)).isoformat()
    assert _record(client, headers, ready, kind="withdrawn", occurred_on=before).status_code == 422
    assert _record(client, headers, ready, kind="withdrawn").status_code == 200
    assert _kinds(db, ready) == [OutcomeKind.QUOTED, OutcomeKind.WITHDRAWN]


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"kind": "quoted", "occurred_on": IN_TWO_DAYS}, 422),
        ({"kind": "quoted", "premium": "100.505"}, 422),
        ({"kind": "quoted", "premium": "-1"}, 422),
        ({"kind": "quoted", "premium": "not money"}, 422),
        ({"kind": "rated"}, 422),
    ],
)
def test_what_cannot_be_recorded(
    client: TestClient,
    sign_in: SignIn,
    db: Session,
    ready: Submission,
    body: dict[str, Any],
    status: int,
) -> None:
    assert _record(client, sign_in("priya"), ready, **body).status_code == status
    assert _kinds(db, ready) == []


def test_premium_written_with_more_places_but_the_same_value_is_kept(
    db: Session, ready: Submission
) -> None:
    from decimal import Decimal

    assert outcomes.check_premium(Decimal("100.500")) == Decimal("100.50")
    with pytest.raises(outcomes.Refused):
        outcomes.check_premium(Decimal("100.501"))
    with pytest.raises(outcomes.Refused):
        outcomes.check_premium(Decimal("1e14"))


def test_outcomes_wait_for_the_hand_off(
    client: TestClient, sign_in: SignIn, db: Session, person: Callable[[RoleKey], User]
) -> None:
    submission = db.scalars(
        select(Submission)
        .where(Submission.reference.startswith("SUB-"), Submission.stage == Stage.IN_REVIEW)
        .limit(1)
    ).one()
    assert _record(client, sign_in("priya"), submission, kind="quoted").status_code == 409
    with pytest.raises(outcomes.Refused):
        outcomes.record(
            db,
            submission,
            person(RoleKey.UNDERWRITER),
            kind=OutcomeKind.QUOTED,
            occurred_on=today(),
        )


def test_the_seed_recorded_outcomes_through_this_code(db: Session) -> None:
    rows = db.execute(
        select(Submission.stage, Outcome.kind, Outcome.premium)
        .join(Outcome, Outcome.submission_id == Submission.id)
        .where(Submission.reference.startswith("SUB-"), Outcome.source == OutcomeSource.PERSON)
    ).all()
    stages = {stage for stage, _, _ in rows}
    assert stages == {Stage.READY_FOR_RATING, Stage.BOUND, Stage.LOST, Stage.WITHDRAWN}
    assert any(kind == OutcomeKind.BOUND and premium is not None for _, kind, premium in rows)
