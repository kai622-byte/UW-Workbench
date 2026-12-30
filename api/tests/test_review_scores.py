"""Confirming or correcting a value works out the score before it answers: what a click on
the review screen shows as changed is there when the answer is, and a score that cannot be
worked out never takes the person's value with it."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from app import decisions, listeners
from app.enums import FactStatus, ScoreState, Stage
from app.models import ActivityEvent, Fact, Score, SicMapping, Submission
from app.triage import run
from app.triage.score import current_score
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

SignIn = Callable[[str], dict[str, str]]


@pytest.fixture
def scored(db: Session) -> Submission:
    """A scored submission whose SIC code, which the rules read, no person has looked at."""
    found = db.scalars(
        select(Submission)
        .join(Score, (Score.submission_id == Submission.id) & Score.is_current.is_(True))
        .join(Fact, (Fact.submission_id == Submission.id) & (Fact.field == "sic_code"))
        .where(Submission.stage == Stage.TRIAGED, Score.state == ScoreState.SCORED)
        .where(Fact.status == FactStatus.PROPOSED)
        .order_by(Submission.reference)
        .limit(1)
    ).one()
    return found


def _sic(db: Session, submission: Submission) -> Fact:
    return db.scalars(
        select(Fact).where(Fact.submission_id == submission.id, Fact.field == "sic_code")
    ).one()


def _other_code(db: Session, fact: Fact) -> str:
    return db.scalars(
        select(SicMapping.sic_code)
        .where(SicMapping.sic_code != str(fact.value))
        .order_by(SicMapping.sic_code)
        .limit(1)
    ).one()


def _scorings(db: Session, submission: Submission) -> int:
    return (
        db.scalar(
            select(func.count()).where(
                ActivityEvent.submission_id == submission.id,
                ActivityEvent.action == "triage.scored",
            )
        )
        or 0
    )


def _review(client: TestClient, headers: dict[str, str], fact: Fact, code: str | None) -> Any:
    if code is None:
        return client.post(f"/api/facts/{fact.id}/confirm", headers=headers)
    body = {"value": code, "reason": "The broker gave another code"}
    return client.post(f"/api/facts/{fact.id}/override", headers=headers, json=body)


@pytest.mark.parametrize("correcting", [False, True])
def test_the_answer_to_a_reviewed_value_comes_with_its_score(
    client: TestClient, sign_in: SignIn, db: Session, scored: Submission, correcting: bool
) -> None:
    headers, fact = sign_in("priya"), _sic(db, scored)
    before, scorings = current_score(db, scored), _scorings(db, scored)
    assert before is not None
    # No listener runs in a test: what the next read holds was there with the answer.
    answer = _review(client, headers, fact, _other_code(db, fact) if correcting else None)
    assert answer.status_code == 200, answer.text
    after = client.get(f"/api/submissions/{scored.id}/triage", headers=headers).json()
    assert after["score"]["id"] != str(before.id)
    assert after["earlier"][0]["id"] == str(before.id)
    assert answer.json()["score_failed"] is False
    assert _scorings(db, scored) == scorings + 1

    # The listener that follows the commit finds nothing left to do.
    now = current_score(db, scored)
    change = decisions.FactChange(
        "insured", scored.insured_id, "sic_code", None, fact.value, str(fact.status), correcting
    )
    run.on_facts(db, scored, [change])
    assert current_score(db, scored).id == now.id  # type: ignore[union-attr]


def test_several_values_confirmed_at_once_are_scored_once(
    client: TestClient, sign_in: SignIn, db: Session, scored: Submission
) -> None:
    scorings = _scorings(db, scored)
    proposed = db.scalars(
        select(Fact).where(Fact.submission_id == scored.id, Fact.status == FactStatus.PROPOSED)
    ).all()
    ids = [f.id for f in proposed]
    body = {"fact_ids": [str(i) for i in ids]}
    url = f"/api/submissions/{scored.id}/facts/confirm"
    answer = client.post(url, headers=sign_in("priya"), json=body)
    assert answer.status_code == 200, answer.text
    assert answer.json()["counts"]["proposed"] == 0
    assert _scorings(db, scored) == scorings + 1
    assert answer.json()["score_failed"] is False

    # Another window can still show the set the person just confirmed.
    again = client.post(url, headers=sign_in("priya"), json=body)
    assert again.status_code == 200, again.text
    assert again.json()["score_failed"] is False
    assert _scorings(db, scored) == scorings + 1


@pytest.mark.parametrize("all_values", [False, True])
@pytest.mark.parametrize("failed", [False, True])
def test_only_this_reviews_scoring_is_consumed_on_success_and_retried_once_on_failure(
    client: TestClient, sign_in: SignIn, db: Session, scored: Submission,
    monkeypatch: pytest.MonkeyPatch, all_values: bool, failed: bool,
) -> None:  # fmt: skip
    before, count = current_score(db, scored), _scorings(db, scored)
    assert before is not None
    headers = sign_in("priya")
    proposed = db.scalars(
        select(Fact).where(Fact.submission_id == scored.id, Fact.status == FactStatus.PROPOSED)
    ).all()
    # No rule result reports every vehicle or exposure status. Replaying the listener
    # for one of these after the review would produce a second, identical score.
    one = next(f for f in proposed if f.subject_type in {"vehicle", "exposure", "building"})
    facts = proposed if all_values else [one]
    target = "app.triage.run:on_facts"
    other = db.scalars(
        select(Submission)
        .where(Submission.stage == Stage.TRIAGED, Submission.id != scored.id)
        .order_by(Submission.reference)
    ).first()
    assert other
    earlier = [
        listeners.Pending(
            target,
            sub.id,
            sub.organisation_id,
            [
                decisions.FactChange(
                    "insured", sub.insured_id, "sic_code", None, "other", "confirmed", True
                )
            ],
        )
        for sub in (scored, other)
    ]
    queued: list[listeners.Pending] = []
    monkeypatch.setattr(listeners, "mode", "inline")
    monkeypatch.setattr(listeners, "run", queued.append)
    listeners.queue(db, earlier)
    during: list[listeners.Pending] = []
    on_facts = run.on_facts

    def score(db: Session, submission: Submission, changes: list[decisions.FactChange]) -> None:
        # Even work queued during the save can belong to another file or another field.
        during.extend(
            [listeners.Pending(target, other.id, other.organisation_id, changes), earlier[0]]
        )
        listeners.queue(db, during)
        on_facts(db, submission, changes)

    with monkeypatch.context() as m:
        if failed:

            def fail(*args: Any, **kwargs: Any) -> None:
                raise ValueError("cannot score now")

            m.setattr(run, "rerun_kept", fail)
        else:
            m.setattr(run, "on_facts", score)
        answer = client.post(
            f"/api/submissions/{scored.id}/facts/confirm",
            headers=headers,
            json={"fact_ids": [str(f.id) for f in facts]},
        )
    assert answer.status_code == 200, answer.text
    assert answer.json()["score_failed"] is failed
    db.commit()
    assert queued[:2] == earlier
    assert {q.target for q in queued[2:] if q.target != target} == set(decisions.FACT_LISTENERS) - {
        target
    }
    retry = [q for q in queued[2:] if q.target == target]
    if failed:
        assert len(retry) == 1
        run.on_facts(db, scored, retry[0].payload)
    else:
        assert retry == during
    assert _scorings(db, scored) == count + 1
    result = client.get(f"/api/submissions/{scored.id}/triage", headers=headers).json()
    assert result["earlier"][0]["id"] == str(before.id)
    run.on_facts(db, scored, queued[0].payload)
    assert _scorings(db, scored) == count + 2


@pytest.mark.parametrize("correcting", [False, True])
def test_a_score_that_fails_leaves_the_persons_value_and_says_so(
    client: TestClient, sign_in: SignIn, db: Session, scored: Submission,
    monkeypatch: pytest.MonkeyPatch, correcting: bool,
) -> None:  # fmt: skip
    headers, fact = sign_in("priya"), _sic(db, scored)
    before, scorings = current_score(db, scored), _scorings(db, scored)
    code = _other_code(db, fact) if correcting else None
    really = run.rerun_kept

    def halfway(*args: Any, **more: Any) -> None:
        really(*args, **more)
        raise RuntimeError("the score cannot be worked out")

    monkeypatch.setattr(run, "rerun_kept", halfway)
    answer = _review(client, headers, fact, code)
    assert answer.status_code == 200, answer.text
    assert answer.json()["score_failed"] is True
    db.expire_all()
    kept = db.get(Fact, fact.id)
    assert kept is not None
    assert kept.status == (FactStatus.OVERRIDDEN if correcting else FactStatus.CONFIRMED)
    assert code is None or kept.value == code
    # Nothing of the score that failed is left behind.
    assert current_score(db, scored).id == before.id  # type: ignore[union-attr]
    assert _scorings(db, scored) == scorings

    # After the commit the listener tries once more.
    monkeypatch.setattr(run, "rerun_kept", really)
    change = decisions.FactChange(
        "insured", scored.insured_id, "sic_code", None, kept.value, str(kept.status), correcting
    )
    run.on_facts(db, scored, [change])
    assert current_score(db, scored).id != before.id  # type: ignore[union-attr]


def test_a_value_reviewed_on_an_older_reading_of_the_file_changes_nothing(
    client: TestClient, sign_in: SignIn, db: Session, scored: Submission
) -> None:
    fact = _sic(db, scored)
    before, drawn = current_score(db, scored), str(scored.version)
    first = {**sign_in("priya"), "X-Submission-Version": drawn}
    assert _review(client, first, fact, None).status_code == 200
    after = current_score(db, scored)
    assert after.id != before.id  # type: ignore[union-attr]
    # A colleague whose page still shows the version before that click.
    second = {**sign_in("dexter"), "X-Submission-Version": drawn}
    refused = _review(client, second, fact, _other_code(db, fact))
    assert refused.status_code == 409 and refused.json()["code"] == "file_changed"
    db.expire_all()
    assert _sic(db, scored).status == FactStatus.CONFIRMED
    assert current_score(db, scored).id == after.id  # type: ignore[union-attr]


def test_the_activity_names_a_reviewed_value_as_the_screen_does(
    client: TestClient, sign_in: SignIn, db: Session, scored: Submission
) -> None:
    headers = sign_in("priya")
    building = db.scalars(
        select(Fact)
        .join(Submission, Submission.id == Fact.submission_id)
        .where(Fact.subject_type == "building", Fact.field == "construction_type")
        .where(Fact.status == FactStatus.PROPOSED, Submission.stage == Stage.TRIAGED)
        .order_by(Submission.reference, Fact.id)
        .limit(1)
    ).one()
    said = {}
    for fact in (_sic(db, scored), building):
        assert _review(client, headers, fact, None).status_code == 200
        said[fact.field] = db.scalars(
            select(ActivityEvent.summary).where(
                ActivityEvent.action == "fact.confirmed", ActivityEvent.subject_id == fact.id
            )
        ).one()
    assert said == {
        "sic_code": "Confirmed SIC code",
        "construction_type": "Confirmed Construction (building)",
    }


def test_the_activity_names_a_corrected_value(
    client: TestClient, sign_in: SignIn, db: Session, scored: Submission
) -> None:
    fact = _sic(db, scored)
    assert _review(client, sign_in("priya"), fact, _other_code(db, fact)).status_code == 200
    assert (
        db.scalars(
            select(ActivityEvent.summary).where(
                ActivityEvent.action == "fact.overridden", ActivityEvent.subject_id == fact.id
            )
        ).one()
        == "Corrected SIC code"
    )
