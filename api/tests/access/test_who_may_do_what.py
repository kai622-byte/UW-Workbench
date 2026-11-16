"""Who may do what: one table, held as one rows file per stage (`rows_*.py` here).

Each row is an API route, who may call it, and the action the screens offer for it,
if any. For every row and every role this signs in as that role's seeded user and
checks the API lets them through or refuses them (403), and that a request with no
session is refused (401). It also checks that every route the API has is in a rows
file, and that every action in `allowed_actions` is too, and that the action is
offered to exactly the roles the row names.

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
from app.enums import RoleKey
from app.main import app
from fastapi.testclient import TestClient

SignIn = Callable[[str], dict[str, str]]

# The seeded user who holds each role.
USER_FOR_ROLE: dict[RoleKey, str] = {
    RoleKey.UNDERWRITER: "priya",
    RoleKey.UNDERWRITING_ASSISTANT: "dexter",
    RoleKey.UNDERWRITING_MANAGER: "constance",
    RoleKey.PRICING_ACTUARY: "ignatius",
    RoleKey.ADMINISTRATOR: "rowan",
}


@dataclass(frozen=True)
class Row:
    stage: str  # the rows file it came from
    method: str
    path: str
    # "public": no sign-in; "signed in": any signed-in person; else the roles allowed.
    who: str | frozenset[RoleKey]
    action: str | None  # the action in allowed_actions that offers this, if any
    needs_person: bool | None

    @property
    def id(self) -> str:
        return f"{self.stage}: {self.method} {self.path}"


def _load_rows() -> list[Row]:
    rows: list[Row] = []
    for path in sorted(Path(__file__).parent.glob("rows_*.py")):
        spec = importlib.util.spec_from_file_location(f"access_{path.stem}", path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        stage = path.stem.removeprefix("rows_")
        for entry in module.ROWS:
            method, route, who, *action = entry
            name, needs_person = action[0] if action else (None, None)
            rows.append(Row(stage, method, route, who, name, needs_person))
    return rows


ROWS = _load_rows()
GUARDED = [row for row in ROWS if row.who != "public"]


def _url(path: str) -> str:
    # Any record will do: the permission check comes before the record is looked up,
    # so a refused role gets 403 and an allowed one gets past it (404 here).
    return re.sub(r"\{[a-z_]+\}", str(uuid.UUID(int=0)), path)


def _allowed(row: Row, role: RoleKey) -> bool:
    return row.who == "signed in" or (isinstance(row.who, frozenset) and role in row.who)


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


def _cases() -> Iterator[Any]:
    for row in GUARDED:
        for role in RoleKey:
            yield pytest.param(row, role, id=f"{row.id} as {role.value}")


@pytest.mark.parametrize(("row", "role"), list(_cases()))
def test_the_api_lets_through_only_the_roles_in_the_row(
    client: TestClient, sign_in: SignIn, row: Row, role: RoleKey
) -> None:
    response = client.request(row.method, _url(row.path), headers=sign_in(USER_FOR_ROLE[role]))
    if _allowed(row, role):
        assert response.status_code not in (401, 403), response.text
    else:
        assert response.status_code == 403, response.text


@pytest.mark.parametrize("row", GUARDED, ids=[row.id for row in GUARDED])
def test_no_session_is_refused(client: TestClient, row: Row) -> None:
    assert client.request(row.method, _url(row.path)).status_code == 401


@pytest.mark.parametrize("role", list(RoleKey), ids=[role.value for role in RoleKey])
def test_allowed_actions_match_the_rows(client: TestClient, sign_in: SignIn, role: RoleKey) -> None:
    headers = sign_in(USER_FOR_ROLE[role])
    queue = client.get("/api/submissions", headers=headers, params={"unassigned": True}).json()
    submission = client.get(f"/api/submissions/{queue['items'][0]['id']}", headers=headers).json()
    offered = {a["name"]: a for a in submission["allowed_actions"]}
    rows = {row.action: row for row in ROWS if row.action}
    for row in ROWS:
        if row.action:
            first = rows[row.action]
            assert (row.who, row.needs_person) == (first.who, first.needs_person), row.id
    assert set(offered) == set(rows), "an action with no row, or a row for no action"
    for name, row in rows.items():
        assert offered[name]["allowed"] is _allowed(row, role), name
        assert offered[name]["needs_person"] is row.needs_person, name
