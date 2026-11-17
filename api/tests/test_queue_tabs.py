"""The work queue's tabs, their counts, and the waiting-on-broker mark."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest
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
    assert sum(counts.values()) == sum(stages.values())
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
    submission = open_submission(db, Stage.TRIAGED)
    before = _tabs(client, headers)
    submission.waiting_on_broker_since = datetime.now(UTC)
    submission.waiting_reason = "Asked for loss runs"
    db.flush()

    after = _tabs(client, headers)
    assert after["waiting"] == 1
    assert after["to_work"] == before["to_work"] - 1
    row = client.get("/api/submissions", headers=headers, params={"tab": "waiting"}).json()
    assert row["items"][0]["waiting_reason"] == "Asked for loss runs"


def test_a_follow_up_email_clears_the_waiting_mark(db: Session) -> None:
    submission = open_submission(db, Stage.IN_REVIEW)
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


def _scored(db: Session) -> list[Submission]:
    """Three triaged submissions given scores by hand, as `m2c-triage` will."""
    from decimal import Decimal

    from app.enums import ConfigKind, ScoreState, Tier, VersionOrigin, VersionStatus
    from app.models import ConfigVersion, IndustryType, Score, SicMapping

    # Past the planted repeats (a duplicate shares its insured), so a filter finds one.
    triaged = [open_submission(db, Stage.TRIAGED, index) for index in range(20, 23)]
    organisation_id = triaged[0].organisation_id
    # The seed approves the expected appetite rules (`m2b-rules`); this test brings its own.
    for seeded in db.scalars(select(ConfigVersion).where(ConfigVersion.status == "approved")):
        seeded.status = VersionStatus.SUPERSEDED
    db.flush()
    settings = ConfigVersion(
        organisation_id=organisation_id,
        kind=ConfigKind.SCORE_SETTINGS,
        number=1,
        status=VersionStatus.APPROVED,
        origin=VersionOrigin.SEED,
    )
    appetite = ConfigVersion(
        organisation_id=organisation_id,
        kind=ConfigKind.APPETITE_RULES,
        number=99,
        status=VersionStatus.APPROVED,
        origin=VersionOrigin.SEED,
    )
    db.add_all([settings, appetite])
    db.flush()
    db.add(
        IndustryType(
            organisation_id=organisation_id,
            version_id=appetite.id,
            key="hvac",
            name="HVAC",
            segment="Construction",
        )
    )
    db.add(
        SicMapping(
            organisation_id=organisation_id,
            version_id=appetite.id,
            # A code no seeded insured has, so the filter finds exactly one.
            sic_code="8888",
            industry_type_key="hvac",
        )
    )
    states = [
        (ScoreState.NEEDS_INFORMATION, None, Tier.NONE),
        (ScoreState.SCORED, Decimal("40"), Tier.CAUTION),
        (ScoreState.SCORED, Decimal("82"), Tier.ATTRACTIVE),
    ]
    for submission, (state, value, tier) in zip(triaged, states, strict=True):
        db.add(
            Score(
                organisation_id=organisation_id,
                submission_id=submission.id,
                settings_version_id=settings.id,
                state=state,
                value=value,
                tier=tier,
                factors={
                    "reasons": [{"text": "Attractive on GL", "helps": True, "factor": "appetite"}]
                },
            )
        )
    triaged[2].insured.sic_code = "8888"
    triaged[1].is_renewal = True
    db.flush()
    return triaged


def test_priority_puts_the_highest_score_first(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    needs, low, high = _scored(db)
    body = client.get(
        "/api/submissions",
        headers=sign_in("priya"),
        params={"tab": "to_work", "sort": "priority", "order": "desc"},
    ).json()
    ids = [row["id"] for row in body["items"]]
    assert ids[:3] == [str(high.id), str(low.id), str(needs.id)]
    first = body["items"][0]
    assert (first["score"], first["score_state"], first["tier"]) == (
        "82.00",
        "scored",
        "attractive",
    )
    assert first["industry_type"] == {"key": "hvac", "name": "HVAC", "segment": "Construction"}
    assert first["reasons"][0]["text"] == "Attractive on GL"


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"score_state": "needs_information"}, 0),
        ({"tier": "caution"}, 1),
        ({"industry_type": "hvac"}, 2),
        # Within "to work": the seeded book has renewals of its own, marked by clearance.
        ({"renewal": "true", "tab": "to_work"}, 1),
    ],
)
def test_the_new_filters(
    client: TestClient, sign_in: SignIn, db: Session, params: dict[str, str], expected: int
) -> None:
    scored = _scored(db)
    headers = sign_in("priya")
    body = client.get("/api/submissions", headers=headers, params=params).json()
    assert [row["id"] for row in body["items"]] == [str(scored[expected].id)]
    tabs = _tabs(client, headers, **params)
    assert tabs["to_work"] == 1


def open_submission(db: Session, stage: Stage | None = None, index: int = 0) -> Submission:
    """One of the seeded open book's read submissions (extracted, or cleared once clearance
    has run on them), moved to `stage` for a test that needs a later one."""
    found = db.scalars(
        select(Submission)
        .where(
            Submission.reference.startswith("SUB-"),
            Submission.stage.in_((Stage.EXTRACTED, Stage.CLEARED)),
        )
        .order_by(Submission.reference)
        .offset(index)
        .limit(1)
    ).one()
    if stage is not None:
        found.stage = stage
        db.flush()
    return found
