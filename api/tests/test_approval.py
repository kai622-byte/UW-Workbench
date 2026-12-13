"""Two people for a change to the ranking (contract C3): submit, approve, return."""

from __future__ import annotations

from collections.abc import Callable

from app.enums import ApprovalDecision, ConfigKind, Decision, VersionStatus
from app.models import ActivityEvent, Approval, ConfigVersion
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from uw_synth.inputs import APPETITE_RULES

SignIn = Callable[[str], dict[str, str]]


def _load(client: TestClient, headers: dict[str, str]) -> dict:  # type: ignore[type-arg]
    response = client.post(
        "/api/config/versions/load",
        headers=headers,
        data={"kind": "appetite_rules"},
        files={"file": ("appetite-rules.xlsx", APPETITE_RULES.read_bytes())},
    )
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def test_the_seed_approved_the_expected_rules(db: Session) -> None:
    current = db.scalars(
        select(ConfigVersion).where(
            ConfigVersion.kind == ConfigKind.APPETITE_RULES,
            ConfigVersion.status == VersionStatus.APPROVED,
        )
    ).one()
    rounds = db.scalars(select(Approval).where(Approval.version_id == current.id)).all()
    assert [(a.round, a.decision) for a in rounds] == [(1, ApprovalDecision.APPROVED)]
    assert rounds[0].submitted_by_user_id != rounds[0].decided_by_user_id


def test_load_confirm_submit_return_and_approve(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    owner, approver = sign_in("margarethe"), sign_in("silas")
    draft = _load(client, owner)
    assert draft["status"] == "draft" and draft["rule_count"] == 90
    assert draft["sic_codes"] == 40 and draft["undecided"] == 90
    vid = draft["id"]

    # Submitting with undecided rules is refused.
    refused = client.post(f"/api/config/versions/{vid}/submit", headers=owner, json={})
    assert refused.status_code == 409
    assert refused.json()["detail"] == "Not now: 90 rules are undecided."

    decided = client.post(
        f"/api/config/versions/{vid}/decide-all", headers=owner, json={"decision": "confirmed"}
    )
    assert decided.json()["blockers"] == []
    submitted = client.post(
        f"/api/config/versions/{vid}/submit", headers=owner, json={"note": "First go"}
    )
    assert submitted.json()["status"] == "submitted"
    waiting = client.get("/api/config/approvals", headers=approver).json()
    assert [v["id"] for v in waiting] == [vid]

    # The person who submitted cannot approve, even holding the permission.
    owner_too = client.post(f"/api/config/versions/{vid}/approve", headers=owner, json={})
    assert owner_too.status_code == 403

    # A return needs a comment, and makes it a draft again.
    assert (
        client.post(f"/api/config/versions/{vid}/return", headers=approver, json={}).status_code
        == 409
    )
    returned = client.post(
        f"/api/config/versions/{vid}/return",
        headers=approver,
        json={"comment": "Check the hotel cells"},
    ).json()
    assert returned["status"] == "draft"
    assert returned["approvals"][0]["decision"] == "returned"
    assert returned["approvals"][0]["comment"] == "Check the hotel cells"

    # Submit again and approve: it becomes current and the seeded one is superseded.
    before = db.scalars(
        select(ConfigVersion).where(
            ConfigVersion.kind == ConfigKind.APPETITE_RULES,
            ConfigVersion.status == VersionStatus.APPROVED,
        )
    ).one()
    client.post(f"/api/config/versions/{vid}/submit", headers=owner, json={})
    for action in ("approve", "return"):
        for old in ({"round": 1, "comment": "Old decision"}, {"comment": "Old client"}):
            stale = client.post(f"/api/config/versions/{vid}/{action}", headers=approver, json=old)
            assert stale.status_code == 409
            assert "round" in stale.json()["detail"]
    approved = client.post(
        f"/api/config/versions/{vid}/approve",
        headers=approver,
        json={"round": 2, "comment": "Fine"},
    ).json()
    assert approved["status"] == "approved"
    assert [a["round"] for a in approved["approvals"]] == [1, 2]
    db.refresh(before)
    assert before.status == VersionStatus.SUPERSEDED
    actions = db.scalars(
        select(ActivityEvent.action).where(ActivityEvent.subject_id == before.id.__class__(vid))
    ).all()
    assert {"config.loaded", "config.submitted", "config.returned", "config.approved"} <= set(
        actions
    )


def test_the_submitter_cannot_approve_their_own_submission(db: Session) -> None:
    """Even someone holding both permissions: the function and the database refuse."""
    import pytest
    from app import approval
    from app.models import User
    from app.rules import versions as v
    from app.rules.loader import load_rules_file

    owner = db.scalars(select(User).where(User.email.startswith("margarethe"))).one()
    version = load_rules_file(
        db, owner, ConfigKind.APPETITE_RULES, APPETITE_RULES.read_bytes(), "rules.xlsx"
    )
    v.decide_all(db, owner, version, Decision.CONFIRMED)
    approval.submit(db, owner, version)
    with pytest.raises(approval.ApprovalRefused, match="someone else"):
        approval.approve(db, owner, version)


def test_a_draft_can_be_discarded_and_then_not_submitted(
    client: TestClient, sign_in: SignIn
) -> None:
    owner = sign_in("margarethe")
    vid = _load(client, owner)["id"]
    assert client.post(f"/api/config/versions/{vid}/discard", headers=owner).json()["status"] == (
        "discarded"
    )
    assert (
        client.post(f"/api/config/versions/{vid}/submit", headers=owner, json={}).status_code == 409
    )


def test_a_bad_file_answers_with_each_row_and_reason(client: TestClient, sign_in: SignIn) -> None:
    response = client.post(
        "/api/config/versions/load",
        headers=sign_in("margarethe"),
        data={"kind": "appetite_rules"},
        files={"file": ("notes.txt", b"not a workbook")},
    )
    assert response.status_code == 422
    assert response.json()["detail"].splitlines()[1] == "file: it is not an Excel workbook (.xlsx)"
