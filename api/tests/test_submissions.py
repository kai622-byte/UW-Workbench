from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from app.enums import Stage
from app.models import Organisation, Submission
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from uw_synth import Dataset

SignIn = Callable[[str], dict[str, str]]


def _queue(client: TestClient, headers: dict[str, str], **params: Any) -> dict[str, Any]:
    response = client.get("/api/submissions", headers=headers, params=params)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def _first(client: TestClient, headers: dict[str, str], **params: Any) -> dict[str, Any]:
    item: dict[str, Any] = _queue(client, headers, **params)["items"][0]
    return item


def test_queue_lists_the_50_seeded_submissions(client: TestClient, sign_in: SignIn) -> None:
    page = _queue(client, sign_in("priya"))
    assert page["total"] == 50
    assert len(page["items"]) == 50
    row = page["items"][0]
    assert set(row) == {
        "id", "reference", "insured", "broker", "lines", "effective_date", "stage",
        "stage_label", "stage_entered_at", "received_at", "assigned_underwriter",
    }  # fmt: skip


def test_default_order_is_longest_in_stage_first(client: TestClient, sign_in: SignIn) -> None:
    entered = [row["stage_entered_at"] for row in _queue(client, sign_in("priya"))["items"]]
    assert entered == sorted(entered)


@pytest.mark.parametrize("sort", ["reference", "insured", "broker", "effective_date"])
def test_sorting(client: TestClient, sign_in: SignIn, sort: str) -> None:
    def key(row: dict[str, Any]) -> str:
        value = row[sort]
        text = (
            value["legal_name" if sort == "insured" else "name"]
            if isinstance(value, dict)
            else value
        )
        return str(text).lower()

    headers = sign_in("priya")
    ascending = [key(r) for r in _queue(client, headers, sort=sort, order="asc")["items"]]
    descending = [key(r) for r in _queue(client, headers, sort=sort, order="desc")["items"]]
    assert ascending == sorted(ascending)
    assert descending == sorted(descending, reverse=True)


def test_sorting_by_stage_follows_the_pipeline(client: TestClient, sign_in: SignIn) -> None:
    stages = [
        r["stage"] for r in _queue(client, sign_in("priya"), sort="stage", order="asc")["items"]
    ]
    order = [s.value for s in Stage]
    assert stages == sorted(stages, key=order.index)
    assert stages[0] == "received" and stages[-1] == "in_review"


def test_filters(client: TestClient, sign_in: SignIn, dataset: Dataset) -> None:
    headers = sign_in("priya")
    filters = client.get("/api/submissions/filters", headers=headers).json()
    assert sum(s["count"] for s in filters["stages"]) == 50
    assert len(filters["underwriters"]) == 3

    triaged = _queue(client, headers, stage="triaged")
    assert triaged["total"] == next(
        s["count"] for s in filters["stages"] if s["stage"] == "triaged"
    )
    assert {r["stage"] for r in triaged["items"]} == {"triaged"}

    two_stages = _queue(client, headers, stage=["received", "extracted"])
    assert {r["stage"] for r in two_stages["items"]} == {"received", "extracted"}

    property_rows = _queue(client, headers, line="property")
    assert property_rows["total"] == sum("property" in s.lines for s in dataset.submissions)
    assert all("property" in r["lines"] for r in property_rows["items"])

    broker = filters["brokers"][0]
    by_broker = _queue(client, headers, broker_id=broker["id"])
    assert by_broker["total"] > 0
    assert {r["broker"]["id"] for r in by_broker["items"]} == {broker["id"]}

    underwriter = filters["underwriters"][0]
    mine = _queue(client, headers, underwriter_id=underwriter["id"])
    assert {r["assigned_underwriter"]["id"] for r in mine["items"]} == {underwriter["id"]}

    unassigned = _queue(client, headers, unassigned=True)
    assert unassigned["total"] > 0
    assert all(r["assigned_underwriter"] is None for r in unassigned["items"])

    name = dataset.insureds[0].legal_name
    found = _queue(client, headers, q=name.split(" ")[0].lower())
    assert name in [r["insured"]["legal_name"] for r in found["items"]]

    combined = _queue(client, headers, stage="triaged", line="property", page_size=5)
    assert len(combined["items"]) <= 5
    assert all(r["stage"] == "triaged" and "property" in r["lines"] for r in combined["items"])


def test_paging(client: TestClient, sign_in: SignIn) -> None:
    headers = sign_in("priya")
    first = _queue(client, headers, sort="reference", order="asc", page_size=20)
    third = _queue(client, headers, sort="reference", order="asc", page_size=20, page=3)
    assert [len(first["items"]), len(third["items"])] == [20, 10]
    assert first["items"][0]["reference"].endswith("00001")
    assert third["items"][-1]["reference"].endswith("00050")


def test_detail_matches_the_ground_truth(
    client: TestClient, sign_in: SignIn, dataset: Dataset
) -> None:
    truth = next(s for s in dataset.submissions if "property" in s.lines and s.losses)
    body = client.get(f"/api/submissions/{truth.id}", headers=sign_in("priya")).json()
    assert body["reference"] == truth.reference
    assert body["originating_email"]["subject"] == truth.email.subject
    assert len(body["locations"]) == len(truth.locations)
    assert len(body["losses"]) == len(truth.losses)
    building = body["locations"][0]["buildings"][0]
    expected = truth.locations[0].buildings[0]
    assert building["construction_type"] == expected.construction_type
    assert float(building["building_value"]) == float(expected.building_value)
    tiv = sum(
        b.building_value + b.contents_value + b.business_income_value
        for loc in truth.locations
        for b in loc.buildings
    )
    assert float(body["total_insured_value"]) == float(tiv)
    assert sum(body["fact_counts"].values()) > 0


def test_detail_states_stage_and_allowed_actions_per_role(
    client: TestClient, sign_in: SignIn
) -> None:
    headers = sign_in("priya")
    row = _first(client, headers, unassigned=True)

    def actions(who: str) -> dict[str, bool]:
        body = client.get(f"/api/submissions/{row['id']}", headers=sign_in(who)).json()
        assert body["stage"] == row["stage"]
        return {a["name"]: a["allowed"] for a in body["allowed_actions"]}

    def names(*allowed: str) -> dict[str, bool]:
        every = ["assign", "claim", "add_note", "review_facts", "manage_documents"]
        return {name: name in allowed for name in every}

    assert actions("priya") == names("claim", "add_note", "review_facts", "manage_documents")
    assert actions("constance") == names("assign", "add_note", "review_facts", "manage_documents")
    assert actions("dexter") == names("add_note", "review_facts", "manage_documents")
    assert actions("ignatius") == names()
    assert actions("rowan") == names()


def test_roles_are_enforced_by_the_api_not_the_screen(client: TestClient, sign_in: SignIn) -> None:
    row = _first(client, sign_in("priya"), unassigned=True)
    base = f"/api/submissions/{row['id']}"
    target = client.get("/api/submissions/filters", headers=sign_in("priya")).json()[
        "underwriters"
    ][0]["id"]

    # An underwriter cannot hand work to someone else; an assistant cannot claim it.
    for who in ["priya", "dexter", "ignatius", "rowan"]:
        response = client.post(
            f"{base}/assign", headers=sign_in(who), json={"underwriter_id": target}
        )
        assert response.status_code == 403, who
    for who in ["dexter", "constance", "ignatius", "rowan"]:
        assert client.post(f"{base}/claim", headers=sign_in(who)).status_code == 403, who
    for who in ["ignatius", "rowan"]:
        response = client.post(f"{base}/notes", headers=sign_in(who), json={"text": "hello"})
        assert response.status_code == 403, who

    unchanged = client.get(base, headers=sign_in("priya")).json()
    assert unchanged["assigned_underwriter"] is None


def test_manager_assigns_and_the_log_records_it(client: TestClient, sign_in: SignIn) -> None:
    manager = sign_in("constance")
    row = _first(client, manager, unassigned=True)
    base = f"/api/submissions/{row['id']}"
    before = client.get(f"{base}/activity", headers=manager).json()
    underwriters = client.get("/api/submissions/filters", headers=manager).json()["underwriters"]

    body = client.post(
        f"{base}/assign", headers=manager, json={"underwriter_id": underwriters[0]["id"]}
    ).json()
    assert body["assigned_underwriter"]["id"] == underwriters[0]["id"]

    client.post(f"{base}/assign", headers=manager, json={"underwriter_id": underwriters[1]["id"]})
    client.post(f"{base}/assign", headers=manager, json={"underwriter_id": None})

    after = client.get(f"{base}/activity", headers=manager).json()
    new = after[: len(after) - len(before)]
    assert [e["action"] for e in reversed(new)] == [
        "submission.assigned",
        "submission.assigned",
        "submission.unassigned",
    ]
    assert {e["actor_name"] for e in new} == {"Constance Achterberg"}
    assert (
        new[1]["summary"]
        == f"Reassigned from {underwriters[0]['name']} to {underwriters[1]['name']}"
    )
    assert after[len(new) :] == before  # earlier history is untouched


def test_assigning_to_a_non_underwriter_is_refused(client: TestClient, sign_in: SignIn) -> None:
    manager = sign_in("constance")
    row = _first(client, manager)
    me = client.get("/api/me", headers=manager).json()
    response = client.post(
        f"/api/submissions/{row['id']}/assign", headers=manager, json={"underwriter_id": me["id"]}
    )
    assert response.status_code == 422


def test_underwriter_claims_once(client: TestClient, sign_in: SignIn) -> None:
    headers = sign_in("tobias")
    row = _first(client, headers, unassigned=True)
    base = f"/api/submissions/{row['id']}"
    body = client.post(f"{base}/claim", headers=headers).json()
    assert body["assigned_underwriter"]["name"] == "Tobias Ferreira"
    claim = next(a for a in body["allowed_actions"] if a["name"] == "claim")
    assert claim == {
        "name": "claim",
        "label": "Assign to me",
        "needs_person": True,
        "allowed": False,
        "reason": "Already assigned to you",
    }
    assert client.post(f"{base}/claim", headers=headers).status_code == 409


def test_notes_appear_in_the_activity_log(client: TestClient, sign_in: SignIn) -> None:
    headers = sign_in("dexter")
    row = _first(client, headers)
    base = f"/api/submissions/{row['id']}"
    created = client.post(f"{base}/notes", headers=headers, json={"text": "  Chased the broker.  "})
    assert created.status_code == 201
    latest = client.get(f"{base}/activity", headers=headers).json()[0]
    assert latest["action"] == "submission.note_added"
    assert latest["details"]["note"] == "Chased the broker."
    assert latest["actor_name"] == "Dexter Lindgren"
    assert client.post(f"{base}/notes", headers=headers, json={"text": ""}).status_code == 422


def test_another_organisations_submission_is_invisible(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    headers = sign_in("constance")
    row = _first(client, headers)
    other = Organisation(name="Second tenant", slug="second-tenant")
    db.add(other)
    db.flush()
    submission = db.get_one(Submission, uuid.UUID(row["id"]))
    # Move the insured, broker and submission to the other tenant.
    submission.organisation_id = other.id
    db.flush()

    assert client.get(f"/api/submissions/{row['id']}", headers=headers).status_code == 404
    assert client.get(f"/api/submissions/{row['id']}/activity", headers=headers).status_code == 404
    response = client.post(
        f"/api/submissions/{row['id']}/notes", headers=headers, json={"text": "x"}
    )
    assert response.status_code == 404
    assert _queue(client, headers)["total"] == 49
    assert (
        db.scalar(select(Submission.organisation_id).where(Submission.id == submission.id))
        == other.id
    )


def test_unknown_submission_is_404(client: TestClient, sign_in: SignIn) -> None:
    response = client.get(f"/api/submissions/{uuid.uuid4()}", headers=sign_in("priya"))
    assert response.status_code == 404
