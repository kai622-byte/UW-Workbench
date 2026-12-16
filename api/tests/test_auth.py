from __future__ import annotations

from collections.abc import Callable

import pytest
from app.auth.deps import SESSION_HEADER
from app.auth.tokens import issue_token
from app.config import get_settings
from app.enums import RoleKey
from app.models import Organisation, Role, User, UserRole
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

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


def test_demo_offers_one_account_for_each_role(client: TestClient) -> None:
    users = client.get("/api/auth/dev-users").json()
    assert len(users) == len(RoleKey)
    assert all(len(user["roles"]) == 1 for user in users)
    assert {role["key"] for user in users for role in user["roles"]} == set(RoleKey)
    choice = next(user for user in users if user["roles"][0]["key"] == RoleKey.UNDERWRITER)
    assert choice["name"] == "Priya Venkataraman"


def test_demo_uses_the_next_active_account_and_current_role_title(
    client: TestClient, db: Session
) -> None:
    priya = db.scalars(select(User).where(User.name == "Priya Venkataraman")).one()
    priya.is_active = False
    priya.roles[0].name = "Field specialist"
    db.flush()

    users = client.get("/api/auth/dev-users").json()
    assert [u["name"] for u in users if u["roles"][0]["name"] == "Field specialist"] == [
        "Tobias Ferreira"
    ]
    assert client.post("/api/auth/dev-login", json={"email": priya.email}).status_code == 401


def test_combined_access_is_a_separate_choice(client: TestClient, db: Session) -> None:
    priya = db.scalars(select(User).where(User.name == "Priya Venkataraman")).one()
    role = db.scalars(select(Role).where(Role.key == RoleKey.UNDERWRITING_MANAGER)).one()
    db.add(UserRole(organisation_id=priya.organisation_id, user_id=priya.id, role_id=role.id))
    db.flush()
    db.expire(priya, ["roles"])

    users = client.get("/api/auth/dev-users").json()
    access = {u["name"]: {r["key"] for r in u["roles"]} for u in users}
    assert access["Priya Venkataraman"] == {RoleKey.UNDERWRITER, RoleKey.UNDERWRITING_MANAGER}
    assert access["Tobias Ferreira"] == {RoleKey.UNDERWRITER}
    assert access["Constance Achterberg"] == {RoleKey.UNDERWRITING_MANAGER}


def test_sign_in_cannot_substitute_another_organisations_account(
    client: TestClient, db: Session
) -> None:
    priya = db.scalars(select(User).where(User.name == "Priya Venkataraman")).one()
    other = Organisation(name="Other Carrier", slug="other")
    db.add(other)
    db.flush()
    duplicate = User(organisation_id=other.id, email=priya.email, name="Other reviewer")
    role = Role(organisation_id=other.id, key=RoleKey.UNDERWRITER, name="Reviewer", description="")
    db.add_all([duplicate, role])
    db.flush()
    db.add(UserRole(organisation_id=other.id, user_id=duplicate.id, role_id=role.id))
    priya.is_active = False
    db.flush()

    users = client.get("/api/auth/dev-users").json()
    assert all(user["email"] != priya.email for user in users)
    assert client.post("/api/auth/dev-login", json={"email": priya.email}).status_code == 401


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


def test_gateway_binds_session_to_tenant_and_person(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from uuid import uuid4

    tenant, oid = str(uuid4()), str(uuid4())
    user = db.scalars(select(User).where(User.name == "Priya Venkataraman")).one()
    user.external_subject = f"{tenant}:{oid}"
    db.flush()
    monkeypatch.setattr(get_settings(), "auth_mode", "gateway")
    monkeypatch.setattr(get_settings(), "installed_org", str(user.organisation_id))
    monkeypatch.setattr(get_settings(), "installed_tenant", tenant)
    headers = {"X-Workbench-Tenant": tenant, "X-Workbench-Object": oid}
    path = "/api/auth/session"
    assert client.get("/api/auth/dev-users").status_code == 404
    assert client.post("/api/auth/dev-login", json={"email": user.email}).status_code == 404
    assert client.post(path).status_code == 401
    for key in headers:
        assert client.post(path, headers={**headers, key: str(uuid4())}).status_code == 401
    assert (
        client.post(path, headers={**headers, "Origin": "https://other.example"}).status_code == 401
    )
    assert client.post(path, headers={**headers, "Sec-Fetch-Site": "cross-site"}).status_code == 401
    result = client.post(path, headers=headers)
    assert result.status_code == 200
    session = {SESSION_HEADER: result.json()["access_token"]}
    assert client.get("/api/me", headers=session).status_code == 401
    both = {**headers, **session}
    assert client.get("/api/me", headers=both).json()["email"] == user.email
    for key in headers:
        assert client.get("/api/me", headers={**both, key: str(uuid4())}).status_code == 401
    from app.auth import tokens

    with monkeypatch.context() as advance:
        now = tokens.time.monotonic()
        advance.setattr(tokens.time, "monotonic", lambda: now + 600)
        assert client.get("/api/me", headers=both).status_code == 200
        advance.setattr(tokens.time, "monotonic", lambda: now + 901)
        assert client.get("/api/me", headers=both).status_code == 401
    fresh = client.post(path, headers=headers).json()["access_token"]
    both = {**headers, SESSION_HEADER: fresh}
    user.is_active = False
    db.flush()
    assert client.post(path, headers=headers).status_code == 401
    assert client.get("/api/me", headers=both).status_code == 401
