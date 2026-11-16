"""The work queue's tabs, their counts, and the waiting-on-broker mark."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from app.enums import EmailLinkRole, EmailSource, Stage
from app.intake import pipeline
from app.models import ActivityEvent, InboundEmail, Submission
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

SignIn = Callable[[str], dict[str, str]]


def _tabs(client: TestClient, headers: dict[str, str], **params: Any) -> dict[str, int]:
    response = client.get("/api/submissions/tabs", headers=headers, params=params)
    assert response.status_code == 200, response.text
    return {tab["key"]: tab["count"] for tab in response.json()}


def _total(client: TestClient, headers: dict[str, str], **params: Any) -> int:
    response = client.get("/api/submissions", headers=headers, params=params)
    assert response.status_code == 200, response.text
    total: int = response.json()["total"]
    return total


def test_tabs_are_listed_in_order_with_labels(client: TestClient, sign_in: SignIn) -> None:
    body = client.get("/api/submissions/tabs", headers=sign_in("priya")).json()
    assert [t["key"] for t in body] == [
        "arriving", "to_work", "in_review", "waiting", "ready_for_rating", "bound", "closed",
    ]  # fmt: skip
    assert body[3]["label"] == "Waiting on broker"


def test_each_tab_holds_its_stages(client: TestClient, sign_in: SignIn, db: Session) -> None:
    headers = sign_in("priya")
    stages = Counter(db.scalars(select(Submission.stage)).all())
    counts = _tabs(client, headers)
    assert counts["arriving"] == (
        stages[Stage.RECEIVED] + stages[Stage.EXTRACTED] + stages[Stage.CLEARED]
    )
    assert counts["to_work"] == stages[Stage.TRIAGED]
    assert counts["in_review"] == stages[Stage.IN_REVIEW]
    assert counts["waiting"] == 0
    assert sum(counts.values()) == 50
    for key, count in counts.items():
        assert _total(client, headers, tab=key) == count


def test_counts_follow_the_other_filters(client: TestClient, sign_in: SignIn) -> None:
    headers = sign_in("priya")
    counts = _tabs(client, headers, line="general_liability")
    assert sum(counts.values()) == _total(client, headers, line="general_liability")
    assert counts["to_work"] == _total(client, headers, line="general_liability", tab="to_work")


def test_a_waiting_submission_moves_to_the_waiting_tab(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    headers = sign_in("priya")
    before = _tabs(client, headers)
    submission = db.scalars(select(Submission).where(Submission.stage == Stage.TRIAGED)).first()
    assert submission is not None
    submission.waiting_on_broker_since = datetime.now(UTC)
    submission.waiting_reason = "Asked for loss runs"
    db.flush()

    after = _tabs(client, headers)
    assert after["waiting"] == 1
    assert after["to_work"] == before["to_work"] - 1
    row = client.get("/api/submissions", headers=headers, params={"tab": "waiting"}).json()
    assert row["items"][0]["waiting_reason"] == "Asked for loss runs"


def test_a_follow_up_email_clears_the_waiting_mark(db: Session) -> None:
    submission = db.scalars(select(Submission).where(Submission.stage == Stage.IN_REVIEW)).first()
    assert submission is not None
    email = InboundEmail(
        organisation_id=submission.organisation_id,
        source=EmailSource.UPLOAD,
        sender="broker@aldergate.example",
        subject="RE: loss runs",
        body="Attached.",
        received_at=datetime.now(UTC),
        storage_key="emails/test.eml",
        size_bytes=1,
        sha256="0" * 64,
    )
    db.add(email)
    db.flush()
    submission.waiting_on_broker_since = datetime.now(UTC)
    submission.waiting_reason = "Asked for loss runs"
    db.flush()

    pipeline._link(db, email, submission, EmailLinkRole.FOLLOW_UP)
    db.flush()
    assert submission.waiting_on_broker_since is None
    assert submission.waiting_reason is None
    event = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.submission_id == submission.id,
            ActivityEvent.action == "submission.broker_replied",
        )
    ).one()
    assert event.actor_label == "intake"
