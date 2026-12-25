"""Two people for a change to the ranking (contract C3): submit, approve, return."""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable
from typing import Any

import pytest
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
        client.post(
            f"/api/config/versions/{vid}/return",
            headers=approver,
            json={"round": waiting[0]["approvals"][-1]["round"]},
        ).status_code
        == 409
    )
    returned = client.post(
        f"/api/config/versions/{vid}/return",
        headers=approver,
        json={"round": waiting[0]["approvals"][-1]["round"], "comment": "Check the hotel cells"},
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
    resubmitted = client.post(f"/api/config/versions/{vid}/submit", headers=owner, json={})
    approved = client.post(
        f"/api/config/versions/{vid}/approve",
        headers=approver,
        json={"round": resubmitted.json()["approvals"][-1]["round"], "comment": "Fine"},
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
    shown = approval.submit(db, owner, version)
    with pytest.raises(approval.ApprovalRefused, match="someone else"):
        approval.approve(db, owner, version)
    for attempt in (shown.round, shown.round + 1):
        with pytest.raises(approval.ApprovalRefused, match="someone else"):
            approval.approve(db, owner, version, expected_round=attempt)
    assert shown.decision == ApprovalDecision.PENDING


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


def _confirmed(client: TestClient, owner: dict[str, str]) -> str:
    path = "/api/config/versions/" + str(_load(client, owner)["id"])
    result = client.post(path + "/decide-all", headers=owner, json={"decision": "confirmed"})
    assert result.status_code == 200
    return path


@pytest.mark.parametrize("action", ["approve", "return"])
@pytest.mark.parametrize("round_sent", [None, 1])
def test_decisions_require_the_displayed_round(
    db: Session, client: TestClient, sign_in: SignIn, action: str, round_sent: int | None
) -> None:
    owner, approver = sign_in("margarethe"), sign_in("silas")
    path = _confirmed(client, owner)
    first = client.post(path + "/submit", headers=owner, json={}).json()["approvals"][-1]
    returned = client.post(
        path + "/return", headers=approver, json={"round": first["round"], "comment": "Revisit"}
    )
    assert returned.status_code == 200
    second = client.post(path + "/submit", headers=owner, json={}).json()
    assert second["approvals"][-1]["round"] == 2
    data: dict[str, object] = {"comment": "Stale comment"}
    if round_sent is not None:
        data["round"] = round_sent
    res = client.post(f"{path}/{action}", headers=approver, json=data)
    assert res.status_code == 409 and "reload" in res.json()["detail"].lower(), res.text
    assert client.get(path, headers=approver).json()["approvals"] == second["approvals"]
    decisions = db.scalars(
        select(ActivityEvent.action).where(
            ActivityEvent.subject_id == uuid.UUID(second["id"]),
            ActivityEvent.action.in_(["config.approved", "config.returned"]),
        )
    ).all()
    assert decisions == ["config.returned"]


@pytest.mark.parametrize(
    "actions", [("submit", "submit"), ("approve", "approve"), ("approve", "return")]
)
def test_concurrent_requests_write_one_round_or_decision(
    committed_client: TestClient, actions: tuple[str, str]
) -> None:
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from app.db import get_sessionmaker
    from app.models import User
    from sqlalchemy import text

    sessions = get_sessionmaker()
    client = committed_client

    def login(name: str) -> dict[str, str]:
        with sessions() as db:
            email = db.scalars(select(User.email).where(User.email.startswith(name))).one()
        res = client.post("/api/auth/dev-login", json={"email": email})
        assert res.status_code == 200
        return {"X-Workbench-Session": res.json()["access_token"]}

    owner = login("margarethe")
    path = _confirmed(client, owner)
    version_id = uuid.UUID(path.split("/")[-1])
    submitting = actions[0] == "submit"
    who = owner if submitting else login("silas")
    payload = {}
    if not submitting:
        shown = client.post(path + "/submit", headers=owner, json={}).json()["approvals"][-1]
        payload = {"round": shown["round"], "comment": "Decided"}

    barrier = Barrier(2, timeout=10)

    def perform(action: str) -> Any:
        barrier.wait()
        return client.post(path + "/" + action, headers=who, json=payload)

    with ThreadPoolExecutor(max_workers=2) as pool:
        with sessions.begin() as gate:
            gate.get_one(ConfigVersion, version_id, with_for_update=True)
            requests = [pool.submit(perform, action) for action in actions]
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                gate.execute(text("select pg_stat_clear_snapshot()"))
                if (
                    gate.scalar(
                        text(
                            "select count(*) from pg_stat_activity "
                            "where datname=current_database() and wait_event_type='Lock'"
                        )
                    )
                    == 2
                ):
                    break
                time.sleep(0.01)
            else:
                pytest.fail("Both requests must reach the locked transaction")
        results = [r.result(timeout=15) for r in requests]
    assert sorted(r.status_code for r in results) == [200, 409]
    if not submitting:
        assert "reload" in next(r for r in results if r.status_code == 409).json()["detail"].lower()
    with sessions() as db:
        [only] = db.scalars(select(Approval).where(Approval.version_id == version_id)).all()
        assert only.round == 1
        assert (only.decision == ApprovalDecision.PENDING) == submitting
        events = db.scalars(
            select(ActivityEvent.action).where(ActivityEvent.subject_id == version_id)
        ).all()
        assert events.count("config.submitted") == 1
        assert events.count("config.approved") + events.count("config.returned") == int(
            not submitting
        )


@pytest.mark.parametrize("stale", [False, True])
def test_installed_apps_configure_uses_each_submitted_round(
    client: TestClient, sign_in: SignIn, db: Session, stale: bool
) -> None:
    import json
    import runpy
    from pathlib import Path

    # A new installation has no approved score settings to replay against.
    seeded = db.scalars(
        select(ConfigVersion).where(
            ConfigVersion.kind == ConfigKind.SCORE_SETTINGS,
            ConfigVersion.status == VersionStatus.APPROVED,
        )
    ).one()
    seeded.status = VersionStatus.SUPERSEDED
    db.flush()
    script = Path(__file__).resolve().parents[2] / "scripts" / "apps_review.py"
    configure = runpy.run_path(str(script))["configure"]
    identities = {"459": sign_in("margarethe"), "460": sign_in("silas")}
    attempts: list[int | None] = []
    decisions: list[str] = []

    def request(url: str, headers: dict[str, str], data: str | bytes) -> tuple[int, bytes]:
        headers = {"Content-Type": "application/json", **headers}
        response = client.post(url, headers=headers, content=data)
        if url.endswith("/submit"):
            assert response.status_code == 200, (url, response.text)
            path = url.removesuffix("/submit")
            shown = response.json()["approvals"][-1]
            returned = client.post(
                path + "/return",
                headers=identities["460"],
                json={"round": shown["round"], "comment": "Revisit"},
            )
            assert returned.status_code == 200, returned.text
            current = client.post(url, headers=headers, json={})
            assert current.json()["approvals"][-1]["round"] == 2
            if not stale:
                response = current
        if url.endswith("/approve") and response.status_code != 403:
            attempts.append(json.loads(data).get("round"))
            state = client.get(url.removesuffix("/approve"), headers=identities["460"]).json()
            decisions.append(state["approvals"][-1]["decision"])
        return response.status_code, response.content

    if stale:
        with pytest.raises(AssertionError, match="409"):
            configure(request, identities.__getitem__)
        assert attempts == [1] and decisions == ["pending"]
    else:
        configure(request, identities.__getitem__)
        assert attempts == [2] * 3 and decisions == ["approved"] * 3
