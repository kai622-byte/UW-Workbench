from __future__ import annotations

from collections.abc import Callable

import pytest
from app.auth.deps import SESSION_HEADER
from app.auth.tokens import issue_token
from app.config import get_settings
from app.enums import RoleKey
from fastapi.testclient import TestClient

SignIn = Callable[[str], dict[str, str]]


def test_health(client: TestClient) -> None:
    body = client.get("/api/health").json()
    assert body == {
        "status": "ok",
        "database": "ok",
        "storage": "local",
        "model": "not_configured",
        "model_route": "anthropic",
        "suggestion_mail": "not_configured",
    }


def test_seeded_users_cover_the_five_roles(client: TestClient) -> None:
    users = client.get("/api/auth/dev-users").json()
    assert {role["key"] for user in users for role in user["roles"]} == set(RoleKey)


def test_sign_in_returns_the_user_with_roles_and_permissions(
    client: TestClient, sign_in: SignIn
) -> None:
    me = client.get("/api/me", headers=sign_in("priya")).json()
    assert me["name"] == "Priya Venkataraman"
    assert [r["key"] for r in me["roles"]] == ["underwriter"]
    assert me["organisation"]["name"] == "Quillfeather Insurance Company"
    assert "submission:claim" in me["permissions"]
    assert "submission:assign" not in me["permissions"]
    assert len(me["authority_limits"]) == 4


def test_unknown_email_cannot_sign_in(client: TestClient) -> None:
    response = client.post("/api/auth/dev-login", json={"email": "nobody@nowhere.example"})
    assert response.status_code == 401


@pytest.mark.parametrize(
    "path", ["/api/me", "/api/submissions", "/api/submissions/filters", "/api/users"]
)
def test_endpoints_need_a_session(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 401
    assert client.get(path, headers={SESSION_HEADER: "nonsense"}).status_code == 401


def test_the_session_is_not_read_from_authorization(client: TestClient, sign_in: SignIn) -> None:
    # Authorization belongs to Azure's sign-in layer in front of the review links.
    token = sign_in("priya")[SESSION_HEADER]
    response = client.get("/api/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


def test_token_signed_with_another_secret_is_rejected(
    client: TestClient, sign_in: SignIn, monkeypatch: pytest.MonkeyPatch
) -> None:
    me = client.get("/api/me", headers=sign_in("priya")).json()
    monkeypatch.setattr(get_settings(), "session_secret", "a-different-secret-entirely-0123456789")
    import uuid

    forged, _ = issue_token(uuid.UUID(me["id"]), uuid.UUID(me["organisation"]["id"]))
    monkeypatch.undo()
    response = client.get("/api/me", headers={SESSION_HEADER: forged})
    assert response.status_code == 401


def test_theme_is_saved_on_the_account(client: TestClient, sign_in: SignIn) -> None:
    headers = sign_in("priya")
    assert client.get("/api/me", headers=headers).json()["theme"] == "device"

    changed = client.patch("/api/me", json={"theme": "dark"}, headers=headers)
    assert changed.status_code == 200
    assert changed.json()["theme"] == "dark"
    # It follows the person to a new session, and is theirs alone.
    assert client.get("/api/me", headers=sign_in("priya")).json()["theme"] == "dark"
    assert client.get("/api/me", headers=sign_in("halima")).json()["theme"] == "device"


def test_theme_must_be_light_dark_or_device(client: TestClient, sign_in: SignIn) -> None:
    response = client.patch("/api/me", json={"theme": "purple"}, headers=sign_in("priya"))
    assert response.status_code == 422
    assert client.patch("/api/me", json={"theme": "light"}).status_code == 401
