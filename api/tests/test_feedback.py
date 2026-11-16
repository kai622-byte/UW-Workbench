"""Feedback: one per person and subject, read by the configuration owner."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal

from app.enums import ConfigKind, ScoreState, Stage, Tier, VersionOrigin, VersionStatus
from app.models import ConfigVersion, Score, Submission
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

SignIn = Callable[[str], dict[str, str]]


def _score(db: Session) -> Score:
    submission = open_submission(db, Stage.TRIAGED)
    settings = ConfigVersion(
        organisation_id=submission.organisation_id,
        kind=ConfigKind.SCORE_SETTINGS,
        number=1,
        status=VersionStatus.APPROVED,
        origin=VersionOrigin.SEED,
    )
    db.add(settings)
    db.flush()
    score = Score(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        settings_version_id=settings.id,
        state=ScoreState.SCORED,
        value=Decimal(70),
        tier=Tier.ATTRACTIVE,
    )
    db.add(score)
    db.flush()
    return score


def test_feedback_is_kept_once_per_person_and_read_by_the_owner(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    score = _score(db)
    body = {"subject_type": "score", "subject_id": str(score.id), "verdict": "up"}
    priya = sign_in("priya")
    first = client.put("/api/feedback", headers=priya, json=body)
    assert first.status_code == 200, first.text
    again = client.put(
        "/api/feedback", headers=priya, json={**body, "verdict": "down", "comment": "too high"}
    ).json()
    assert again["id"] == first.json()["id"]
    assert (again["verdict"], again["comment"]) == ("down", "too high")
    assert again["submission_id"] == str(score.submission_id)

    listed = client.get("/api/feedback", headers=sign_in("margarethe")).json()
    assert [(f["verdict"], f["user"]["name"]) for f in listed] == [("down", "Priya Venkataraman")]


def test_feedback_on_nothing_is_refused(client: TestClient, sign_in: SignIn) -> None:
    body = {
        "subject_type": "summary",
        "subject_id": "00000000-0000-0000-0000-000000000001",
        "verdict": "up",
    }
    assert client.put("/api/feedback", headers=sign_in("priya"), json=body).status_code == 404


def test_a_submission_has_one_current_score(db: Session) -> None:
    """The queue joins the current score: two would list the submission twice."""
    import pytest
    from sqlalchemy.exc import IntegrityError

    first = _score(db)
    db.add(
        Score(
            organisation_id=first.organisation_id,
            submission_id=first.submission_id,
            settings_version_id=first.settings_version_id,
            state=ScoreState.NEEDS_INFORMATION,
            tier=Tier.NONE,
        )
    )
    with pytest.raises(IntegrityError):
        db.flush()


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
