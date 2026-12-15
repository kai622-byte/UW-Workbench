"""Who may do what: one table, held as one rows file per stage (`rows_*.py` here).

Each row is an API route, the permission it needs (or "public", or "signed in"), the
roles that hold that permission, and the action the screens offer for it, if any.
The tests check that:

- every route the API has is in a rows file, and every action in `allowed_actions`;
- each route needs exactly the permission its row names: refused when only that
  permission is withheld, let through when only that permission is granted;
- the roles in each row are the ones `permissions.py` grants the permission to, and
  the API lets through exactly those roles' seeded users;
- a route that needs a session refuses a request without one; a public one does not;
- each action is offered to exactly the row's roles, with the row's permission.

A lane adds its stage's rows file. Permissions and their grants change only in
contract steps (AGENTS.md), so a row that disagrees with `permissions.py` is a
finding to raise, not a row to edit.
"""

from __future__ import annotations

import importlib.util
import re
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from app import workflow
from app.auth import permissions
from app.auth.permissions import GRANTS, Permission
from app.enums import RoleKey
from app.main import app
from app.models import Submission
from app.workflow.core import ROLE_REFUSED
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

SignIn = Callable[[str], dict[str, str]]

# The seeded user who holds each role.
USER_FOR_ROLE: dict[RoleKey, str] = {
    RoleKey.UNDERWRITER: "priya",
    RoleKey.UNDERWRITING_ASSISTANT: "dexter",
    RoleKey.UNDERWRITING_MANAGER: "constance",
    RoleKey.PRICING_ACTUARY: "ignatius",
    RoleKey.ADMINISTRATOR: "rowan",
    RoleKey.CONFIGURATION_OWNER: "margarethe",
    RoleKey.CONFIGURATION_APPROVER: "silas",
    RoleKey.TECHNICAL_LEAD: "wendeline",
}


@dataclass(frozen=True)
class Row:
    stage: str  # the rows file it came from
    method: str
    path: str
    # A permission, a tuple of permissions any one of which opens the route, "public",
    # "signed in" or "sender key".
    needs: Permission | tuple[Permission, ...] | str
    roles: frozenset[RoleKey]  # who holds it; everyone for "signed in"
    action: str | None  # the action in allowed_actions that offers this, if any
    needs_person: bool | None

    @property
    def id(self) -> str:
        return f"{self.stage}: {self.method} {self.path}"


# A rows file may define PREPARE(db): it puts one seeded submission in a state where the
# stage's actions are offered, when the seeded book has none (a submission that lacks the
# minimum to be cleared, say). The tests that gather actions call each one first.
PREPARES: list[Callable[[Session], None]] = []


def _load_rows() -> list[Row]:
    rows: list[Row] = []
    for path in sorted(Path(__file__).parent.glob("rows_*.py")):
        spec = importlib.util.spec_from_file_location(f"access_{path.stem}", path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        stage = path.stem.removeprefix("rows_")
        if hasattr(module, "PREPARE"):
            PREPARES.append(module.PREPARE)
        for entry in module.ROWS:
            method, route, needs, *rest = entry
            assert isinstance(needs, Permission | tuple) or needs in (
                "public",
                "signed in",
                "sender key",
                "login proof",
            ), entry
            if isinstance(needs, Permission | tuple):
                roles = frozenset(rest[0])
                name, needs_person = rest[1] if len(rest) > 1 else (None, None)
            else:
                roles = frozenset(RoleKey) if needs == "signed in" else frozenset()
                name, needs_person = None, None
            rows.append(Row(stage, method, route, needs, roles, name, needs_person))
    return rows


ROWS = _load_rows()
PUBLIC = [row for row in ROWS if row.needs == "public"]
# A route an outside product calls with a sender's key, not a session (the delivery route,
# `rows_ingestion.py`); `test_ingestion_access.py` checks no key, a wrong one, a revoked one.
SENDER_KEY = [row for row in ROWS if row.needs == "sender key"]
GUARDED = [row for row in ROWS if row.needs not in ("public", "sender key", "login proof")]
PERMITTED = [row for row in ROWS if isinstance(row.needs, Permission | tuple)]


def _permissions(row: Row) -> tuple[Permission, ...]:
    return row.needs if isinstance(row.needs, tuple) else (Permission(row.needs),)


def _url(path: str) -> str:
    # Any record will do: the permission check comes before the record is looked up,
    # so a refused role gets 403 and an allowed one gets past it (404 here).
    return re.sub(r"\{[a-z_]+\}", str(uuid.UUID(int=0)), path)


def _call(client: TestClient, row: Row, headers: dict[str, str] | None = None) -> int:
    return client.request(row.method, _url(row.path), headers=headers).status_code


def test_every_route_is_in_a_rows_file() -> None:
    routes = {
        (method.upper(), path)
        for path, operations in app.openapi()["paths"].items()
        for method in operations
    }
    listed = [(row.method, row.path) for row in ROWS]
    assert len(listed) == len(set(listed)), "a route is listed twice"
    assert routes - set(listed) == set(), "routes with no row: add them to a rows file"
    assert set(listed) - routes == set(), "rows for routes that do not exist"


@pytest.mark.parametrize("row", PERMITTED, ids=[row.id for row in PERMITTED])
def test_the_row_names_the_roles_permissions_py_grants(row: Row) -> None:
    assert row.roles == frozenset().union(*(GRANTS[p] for p in _permissions(row)))


@pytest.mark.parametrize("row", PERMITTED, ids=[row.id for row in PERMITTED])
def test_the_route_needs_exactly_the_rows_permission(
    client: TestClient, sign_in: SignIn, row: Row, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers = sign_in("constance")
    everyone = frozenset(RoleKey)

    def grant(only: Permission | None, but: tuple[Permission, ...]) -> None:
        for permission in Permission:
            granted = (only is None or permission == only) and permission not in but
            monkeypatch.setitem(
                permissions.GRANTS, permission, everyone if granted else frozenset()
            )

    grant(only=None, but=_permissions(row))
    assert _call(client, row, headers) == 403, "still let through without its permission"
    for permission in _permissions(row):
        grant(only=permission, but=())
        assert _call(client, row, headers) not in (401, 403), "refused with only its permission"


def _cases() -> Iterator[Any]:
    for row in GUARDED:
        for role in RoleKey:
            yield pytest.param(row, role, id=f"{row.id} as {role.value}")


@pytest.mark.parametrize(("row", "role"), list(_cases()))
def test_the_api_lets_through_only_the_roles_in_the_row(
    client: TestClient, sign_in: SignIn, row: Row, role: RoleKey
) -> None:
    status = _call(client, row, sign_in(USER_FOR_ROLE[role]))
    if role in row.roles:
        assert status not in (401, 403)
    else:
        assert status == 403


@pytest.mark.parametrize("row", GUARDED, ids=[row.id for row in GUARDED])
def test_no_session_is_refused(client: TestClient, row: Row) -> None:
    assert _call(client, row) == 401


# Routes anyone may call without signing in. Kept here, apart from the rows files, so a
# route cannot become public by its row alone: adding one is a decision to make on purpose.
PUBLIC_ROUTES = {
    ("GET", "/api/health"),
    ("GET", "/api/auth/config"),
    ("GET", "/api/auth/dev-users"),
    ("POST", "/api/auth/dev-login"),
}
PUBLIC_BODIES: dict[tuple[str, str], dict[str, str]] = {
    ("POST", "/api/auth/dev-login"): {"email": "dexter.lindgren@quillfeather.example"},
}


@pytest.mark.parametrize("row", SENDER_KEY, ids=[row.id for row in SENDER_KEY])
def test_a_sender_key_route_refuses_a_session_without_a_key(
    client: TestClient, sign_in: SignIn, row: Row
) -> None:
    # A person's session is no key: even the administrator's is refused.
    assert _call(client, row) == 401
    assert _call(client, row, sign_in("rowan")) == 401


def test_only_installed_login_accepts_an_identity_proof(
    client: TestClient, sign_in: SignIn
) -> None:
    rows = [row for row in ROWS if row.needs == "login proof"]
    assert [(row.method, row.path) for row in rows] == [("POST", "/api/auth/session")]
    assert _call(client, rows[0]) == 401
    assert _call(client, rows[0], sign_in("rowan")) == 401


def test_only_the_known_public_routes_are_public() -> None:
    assert {(row.method, row.path) for row in PUBLIC} == PUBLIC_ROUTES


@pytest.mark.parametrize("row", PUBLIC, ids=[row.id for row in PUBLIC])
def test_a_public_route_answers_without_a_session(client: TestClient, row: Row) -> None:
    body = PUBLIC_BODIES.get((row.method, row.path))
    assert client.request(row.method, row.path, json=body).status_code == 200


def test_actions_have_the_rows_permission(db: Session) -> None:
    # An action is offered only in its stage and state (a clearance flag open, say), so
    # the actions are gathered across every open submission.
    for prepare in PREPARES:
        prepare(db)
    actions = {
        a.name: a
        for submission in db.scalars(
            select(Submission).where(Submission.stage.in_(workflow.OPEN_STAGES))
        )
        for stage in workflow.STAGES
        for a in stage(submission)
    }
    for row in ROWS:
        if row.action:
            assert actions[row.action].permission == row.needs, row.id
            assert actions[row.action].needs_person is row.needs_person, row.id


@pytest.mark.parametrize("role", list(RoleKey), ids=[role.value for role in RoleKey])
def test_allowed_actions_match_the_rows(
    client: TestClient, sign_in: SignIn, role: RoleKey, db: Session
) -> None:
    for prepare in PREPARES:
        prepare(db)
    headers = sign_in(USER_FOR_ROLE[role])
    if role not in GRANTS[Permission.SUBMISSION_READ]:
        # A role that reads no submission (the technical lead) is offered nothing.
        assert client.get("/api/submissions", headers=headers).status_code == 403
        return
    # Submissions assigned to the person signed in are left out: "Assign to me" is
    # refused on those alone. Assignment rules assign the triaged book.
    me = client.get("/api/me", headers=headers).json()["id"]
    items = [
        item
        for tab in ("arriving", "to_work", "in_review", "waiting", "ready_for_rating")
        for item in client.get(
            "/api/submissions",
            headers=headers,
            params={"tab": tab, "page_size": 200},
        ).json()["items"]
        if (item["assigned_underwriter"] or {}).get("id") != me
    ]
    # An action is offered only in its stage and state (a clearance flag open, a score
    # that needs information, say), so what is offered is gathered across the arriving
    # submissions, those to work, in review, waiting and ready for rating; on each, an action is
    # allowed exactly to the row's roles.
    # Whether the role may take it is the same on every submission; whether the person
    # may take it on this one also depends on whose it is (`app/workflow/ownership.py`),
    # so an action refused for any other reason than the role counts as the role's.
    offered: dict[str, dict[str, Any]] = {}
    for item in items:
        submission = client.get(f"/api/submissions/{item['id']}", headers=headers).json()
        for action in submission["allowed_actions"]:
            assert action["role_allows"] is (action["reason"] != ROLE_REFUSED), action
            action = {**action, "allowed": action["role_allows"]}
            if action["name"] in offered:
                assert action["allowed"] is offered[action["name"]]["allowed"], action["name"]
            offered[action["name"]] = action
    rows = {row.action: row for row in ROWS if row.action}
    for row in ROWS:
        if row.action:
            first = rows[row.action]
            assert (row.roles, row.needs_person) == (first.roles, first.needs_person), row.id
    assert set(offered) == set(rows), "an action with no row, or a row for no action"
    for name, row in rows.items():
        assert offered[name]["allowed"] is (role in row.roles), name
        assert offered[name]["needs_person"] is row.needs_person, name


def test_a_premium_entry_is_offered_only_to_a_person_the_route_takes_it_from(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    """One test decides both the offer of a line's expiring premium and the write (depth
    contract T10): whoever is offered the entry may post it, and no one else is offered it.
    A person who may assign but not confirm values is the case this guards."""
    from app.enums import Stage
    from app.models import User

    submission = db.scalars(
        select(Submission).where(Submission.stage == Stage.TRIAGED).order_by(Submission.reference)
    ).first()
    assert submission is not None, "the seeded book has a triaged submission"
    line = sorted(set(submission.lines) - submission.dropped)[0]
    offered_to: set[RoleKey] = set()
    taken_from: set[RoleKey] = set()
    for role, login in USER_FOR_ROLE.items():
        user = db.scalars(select(User).where(User.email.startswith(f"{login}."))).one()
        submission.assigned_underwriter_id = user.id
        submission.requested_coverage = {
            k: {**v, "expiring_premium": None}
            for k, v in (submission.requested_coverage or {}).items()
        }
        db.commit()
        headers = sign_in(login)
        triage = client.get(f"/api/submissions/{submission.id}/triage", headers=headers)
        if triage.status_code == 200 and any(
            e["path"] == f"coverage.{line}.expiring_premium" for e in triage.json()["enterable"]
        ):
            offered_to.add(role)
        db.refresh(submission)
        answer = client.post(
            f"/api/submissions/{submission.id}/values",
            headers={**headers, "X-Submission-Version": str(submission.version)},
            json={"path": f"coverage.{line}.expiring_premium", "value": "5000"},
        )
        if answer.status_code == 200:
            taken_from.add(role)
        db.rollback()
    assert offered_to == taken_from
    assert RoleKey.UNDERWRITER in offered_to
    assert not has_fact_review(RoleKey.CONFIGURATION_OWNER)
    assert RoleKey.CONFIGURATION_OWNER in GRANTS[Permission.SUBMISSION_ASSIGN]
    assert RoleKey.CONFIGURATION_OWNER not in offered_to
    assert all(has_fact_review(role) for role in offered_to)


def has_fact_review(role: RoleKey) -> bool:
    return role in GRANTS[Permission.FACT_REVIEW]
