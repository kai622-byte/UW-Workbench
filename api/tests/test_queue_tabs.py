"""The work queue's tabs, their counts, and the waiting-on-broker mark."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest
from app import waiting
from app.enums import EmailLinkRole, EmailSource, RoleKey, Stage, WaitingParty
from app.intake import pipeline
from app.models import ActivityEvent, InboundEmail, Submission, User, WaitingOn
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
    # The risk seed marks one submission in review as waiting on the broker: it is
    # counted in the waiting tab and not in its stage's.
    waiting = Counter(
        db.scalars(
            select(Submission.stage)
            .join(WaitingOn, WaitingOn.submission_id == Submission.id)
            .where(WaitingOn.ended_at.is_(None), WaitingOn.party == WaitingParty.BROKER)
        ).all()
    )
    assert counts["to_work"] == stages[Stage.TRIAGED] - waiting[Stage.TRIAGED]
    assert counts["in_review"] == stages[Stage.IN_REVIEW] - waiting[Stage.IN_REVIEW]
    assert counts["waiting"] == sum(waiting.values())
    assert sum(counts.values()) == sum(stages.values())
    for key, count in counts.items():
        assert _total(client, headers, tab=key) == count


def test_counts_follow_the_other_filters(client: TestClient, sign_in: SignIn) -> None:
    headers = sign_in("priya")
    counts = _tabs(client, headers, line="general_liability")
    assert sum(counts.values()) == _total(client, headers, line="general_liability")
    assert counts["to_work"] == _total(client, headers, line="general_liability", tab="to_work")


def _wait(db: Session, submission: Submission) -> None:
    person = next(u for u in db.scalars(select(User)) if RoleKey.UNDERWRITER in u.role_keys)
    waiting.set_waiting(
        db, submission, WaitingParty.BROKER, "Asked for loss runs", None, person,
        summary="Waiting on the broker: Asked for loss runs",
    )  # fmt: skip


def test_a_waiting_submission_moves_to_the_waiting_tab(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    headers = sign_in("priya")
    submission = open_submission(db, Stage.TRIAGED)
    before = _tabs(client, headers)
    _wait(db, submission)

    after = _tabs(client, headers)
    assert after["waiting"] == before["waiting"] + 1
    assert after["to_work"] == before["to_work"] - 1
    row = client.get("/api/submissions", headers=headers, params={"tab": "waiting"}).json()
    reasons = [r["waiting_reason"] for r in row["items"]]
    assert "Asked for loss runs" in reasons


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
    _wait(db, submission)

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


def _to_work(client: TestClient, headers: dict[str, str], **params: Any) -> list[dict[str, Any]]:
    response = client.get(
        "/api/submissions",
        headers=headers,
        params={"tab": "to_work", "page_size": 200, **params},
    )
    assert response.status_code == 200, response.text
    items: list[dict[str, Any]] = response.json()["items"]
    return items


def test_priority_puts_the_best_tier_and_the_highest_score_first(
    client: TestClient, sign_in: SignIn
) -> None:
    """Scored submissions, then those that need information, then those whose decline is
    suggested (contract section 7); the scored ones by tier (Preferred, Considered, N/A,
    Undesirable, unknown), then score (depth contract T21). The seed's triage step scored
    them."""
    rows = _to_work(client, sign_in("priya"), sort="priority", order="desc")
    states = [r["score_state"] for r in rows]
    order = ["scored", "needs_information", "decline_suggested"]
    assert states == sorted(states, key=order.index)
    assert set(states) == set(order), "the seeded book has each state in To work"
    tiers = ["preferred", "considered", "na", "undesirable", "none"]
    scored = [
        (tiers.index(r["tier"]), -float(r["score"])) for r in rows if r["score_state"] == "scored"
    ]
    assert scored == sorted(scored)
    assert len({t for t, _ in scored}) > 1, "the seeded book has more than one tier in To work"
    first = rows[0]
    assert first["tier"] in tiers and first["structure"] == 2
    assert first["line_tiers"] and {x["line"] for x in first["line_tiers"]} <= set(first["lines"])
    assert first["likelihood_to_bind"]
    assert first["reasons"], "the top reasons travel with the row"
    assert all(r["score"] is None for r in rows if r["score_state"] != "scored")


@pytest.mark.parametrize(
    "params",
    [
        {"score_state": "needs_information"},
        {"score_state": "decline_suggested"},
        {"tier": "undesirable"},
        {"tier": "considered"},
        {"renewal": "true"},
        {"renewal": "false"},
    ],
)
def test_the_new_filters(client: TestClient, sign_in: SignIn, params: dict[str, str]) -> None:
    headers = sign_in("priya")
    every = _to_work(client, headers)
    rows = _to_work(client, headers, **params)
    key, value = next(iter(params.items()))
    field = {"renewal": "is_renewal"}.get(key, key)
    expected = [r["id"] for r in every if str(r[field]).lower() == value]
    assert sorted(r["id"] for r in rows) == sorted(expected)
    assert _tabs(client, headers, **params)["to_work"] == len(expected)


def test_the_industry_type_filter(client: TestClient, sign_in: SignIn) -> None:
    headers = sign_in("priya")
    every = _to_work(client, headers)
    key = next(r["industry_type"]["key"] for r in every if r["industry_type"])
    rows = _to_work(client, headers, industry_type=key)
    assert rows
    assert sorted(r["id"] for r in rows) == sorted(
        r["id"] for r in every if r["industry_type"] and r["industry_type"]["key"] == key
    )


def open_submission(db: Session, stage: Stage | None = None, index: int = 0) -> Submission:
    """One of the seeded open book's read submissions (extracted, cleared, triaged or in
    review, as the seed's stage steps left them), moved to `stage` for a test that needs
    another one."""
    found = db.scalars(
        select(Submission)
        .where(
            Submission.reference.startswith("SUB-"),
            Submission.stage.in_((Stage.EXTRACTED, Stage.CLEARED, Stage.TRIAGED, Stage.IN_REVIEW)),
        )
        .order_by(Submission.reference)
        .offset(index)
        .limit(1)
    ).one()
    if stage is not None:
        found.stage = stage
        db.flush()
    return found


def test_queue_default_uses_the_reader_and_the_first_tab_with_work(
    client: TestClient, sign_in: SignIn
) -> None:
    headers = sign_in("priya")
    user = client.get("/api/me", headers=headers).json()
    result = client.get("/api/submissions/queue", headers=headers)
    assert result.status_code == 200, result.text
    view = result.json()
    assert view["underwriter_id"] == user["id"]
    assert view["filters"] == client.get("/api/submissions/filters", headers=headers).json()
    assert (
        view["industries"]
        == client.get("/api/triage/industry-types", headers=headers).json()["items"]
    )
    params = {"underwriter_id": user["id"]}
    assert (
        view["tabs"] == client.get("/api/submissions/tabs", headers=headers, params=params).json()
    )
    assert view["tab"] == "to_work"
    assert view["sort"] == "priority"
    assert (
        view["results"]
        == client.get(
            "/api/submissions",
            headers=headers,
            params={**params, "tab": "to_work", "sort": "priority"},
        ).json()
    )
    assert view["results"]["total"] > 0

    params = {"stage": "extracted", "anyone": "true"}
    arriving = client.get("/api/submissions/queue", headers=headers, params=params).json()
    assert arriving["tab"] == "arriving"
    assert arriving["sort"] == "time_in_stage"
    assert arriving["underwriter_id"] is None
    assert arriving["results"]["total"] == _total(client, headers, stage="extracted")
    empty = client.get(
        "/api/submissions/queue", headers=headers, params={**params, "tab": "to_work"}
    ).json()
    assert empty["tab"] == "to_work"
    assert empty["results"]["total"] == 0


@pytest.mark.parametrize(
    "params",
    [
        {"tab": "all", "sort": "broker", "order": "asc", "page": 2, "page_size": 3},
        {"tab": "all", "unassigned": True, "sort": "office"},
        {"tab": "bound", "sort": "underwriter", "line": "property"},
        {"tab": "closed", "sort": "insured", "q": "no matches here"},
    ],
)
def test_queue_respects_explicit_filters_sort_and_page(
    client: TestClient, sign_in: SignIn, params: dict[str, Any]
) -> None:
    headers = sign_in("constance")
    view = client.get("/api/submissions/queue", headers=headers, params=params).json()
    assert view["underwriter_id"] is None
    assert view["tab"] == params["tab"]
    plain = {k: v for k, v in params.items() if v != "all"}
    assert view["results"] == client.get("/api/submissions", headers=headers, params=plain).json()
    assert view["tabs"] == client.get("/api/submissions/tabs", headers=headers, params=plain).json()
