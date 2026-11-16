"""Saved views: a person's own named views of a table."""

from __future__ import annotations

from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

SignIn = Callable[[str], dict[str, str]]

VIEW = {
    "screen": "queue",
    "name": "My GL",
    "state": {"tab": "to_work", "line": "general_liability"},
}


def test_save_list_and_delete(client: TestClient, sign_in: SignIn) -> None:
    headers = sign_in("priya")
    saved = client.post("/api/views", headers=headers, json=VIEW)
    assert saved.status_code == 201, saved.text
    assert saved.json()["state"] == VIEW["state"]

    listed = client.get("/api/views", headers=headers, params={"screen": "queue"}).json()
    assert [v["name"] for v in listed] == ["My GL"]
    assert client.get("/api/views", headers=headers, params={"screen": "portfolio"}).json() == []

    assert client.delete(f"/api/views/{saved.json()['id']}", headers=headers).status_code == 204
    assert client.get("/api/views", headers=headers, params={"screen": "queue"}).json() == []


def test_saving_under_the_same_name_replaces_the_view(client: TestClient, sign_in: SignIn) -> None:
    headers = sign_in("priya")
    first = client.post("/api/views", headers=headers, json=VIEW).json()
    second = client.post(
        "/api/views", headers=headers, json={**VIEW, "state": {"tab": "in_review"}}
    ).json()
    assert second["id"] == first["id"]
    listed = client.get("/api/views", headers=headers, params={"screen": "queue"}).json()
    assert [v["state"] for v in listed] == [{"tab": "in_review"}]


def test_views_are_private_to_their_owner(client: TestClient, sign_in: SignIn) -> None:
    mine = client.post("/api/views", headers=sign_in("priya"), json=VIEW).json()
    other = sign_in("constance")
    assert client.get("/api/views", headers=other, params={"screen": "queue"}).json() == []
    assert client.delete(f"/api/views/{mine['id']}", headers=other).status_code == 404


def test_a_view_needs_a_name(client: TestClient, sign_in: SignIn) -> None:
    response = client.post("/api/views", headers=sign_in("priya"), json={**VIEW, "name": "  "})
    assert response.status_code == 422


def test_saving_and_deleting_a_view_is_logged(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    from app.models import ActivityEvent
    from sqlalchemy import select

    headers = sign_in("priya")
    saved = client.post("/api/views", headers=headers, json=VIEW).json()
    client.delete(f"/api/views/{saved['id']}", headers=headers)
    actions = db.scalars(
        select(ActivityEvent.action).where(ActivityEvent.subject_id == saved["id"])
    ).all()
    assert sorted(actions) == ["view.deleted", "view.saved"]
