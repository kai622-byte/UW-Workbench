"""Requests of the tests, sent again before the test sends them, and taken back.

- With a value nobody expects in the place of one of its own: a very long text, a number
  past every column, the edge of the calendar. The answer may refuse it, and is never a
  server error.
- Once more as it is, as a double click or a retry sends it: it may be refused, and is never
  a server error. A time that says when something was done keeps its first value, and a save
  that changes nothing keeps its rows.

The tests bring the requests, the people and the state, so a new route or a new field is
covered by the first test that uses it with success. In each process each odd value is tried
once for each field of a route (of a list, for its first entry), and a change is sent twice
for five requests of a route. The tests that commit (`committed_client`) are left alone.
"""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date
from functools import partial
from typing import Any
from urllib.parse import parse_qsl, urlencode

import httpx2
from fastapi.testclient import TestClient
from sqlalchemy import Connection, event, inspect
from sqlalchemy.orm import ORMExecuteState, Session

from . import statements
from .found import note

ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)
AMOUNT = re.compile(r"[\d.,:;|%$ -]*\d[\d.,:;|%$ -]*")
DIGITS = re.compile(r"\d+(?:\.\d+)?")
# Times that say when something was last done: there the newest is the right one.
LATEST = re.compile(
    r"^(updated|changed|last|seen|opened|fetched|checked|ran|refreshed|read|started|finished"
    r"|claimed|heartbeat)_|_(changed|seen|opened)_at$"
)
# A text field in a form with files: a file has more after its name.
FIELD = re.compile(rb'(name="([^"]+)"\r\n\r\n)(.*?)(?=\r\n--)', re.S)
SENDS = 5  # how often a route is tried twice: not every request changes a record
TRIED: set[tuple[str, str, str]] = set()
Path = tuple[str | int, ...]


def odd(value: Any) -> Iterator[tuple[str, Any]]:
    """Values to put in the place of one: what it is called, and the value."""
    if isinstance(value, bool) or value is None:
        return
    if isinstance(value, int | float):
        # Several sizes: a check may let through what a narrower column cannot hold.
        yield from ((f"a number of {n} digits", int("9" * n)) for n in (5, 8, 11, 14, 20))
        yield "a negative number", -1
    elif isinstance(value, str) and ID.fullmatch(value):
        yield "an unknown id", str(uuid.uuid4())
    elif isinstance(value, str) and re.match(r"\d{4}-\d\d-\d\d", value):
        yield "the first day there is", "0001-01-01" + value[10:]
        yield "the last day there is", "9999-12-31" + value[10:]
    elif isinstance(value, str) and AMOUNT.fullmatch(value):
        for n in (5, 8, 11, 14, 20):
            yield f"a number of {n} digits", DIGITS.sub("9" * n, value)
        yield "not a number", "NaN"
        yield "a number with a huge exponent", DIGITS.sub("1e200000", value)
    elif isinstance(value, str):
        yield from ((f"a text of {n} letters", "x" * n) for n in (60, 300, 3_000, 20_000))
        yield "spaces", "   "


def inside(value: Any, at: Path = ()) -> Iterator[tuple[Path, Any]]:
    """Every value of a body and where it stands; of a list, its first entry."""
    entries = value.items() if isinstance(value, dict) else enumerate((value or [])[:1])
    for key, entry in entries:
        yield (*at, key), entry
        if isinstance(entry, dict | list):
            yield from inside(entry, (*at, key))


def changed(body: Any, at: Path, value: Any) -> Any:
    if not at:
        return value
    copy: Any = dict(body) if isinstance(body, dict) else list(body)
    copy[at[0]] = changed(copy[at[0]], at[1:], value)
    return copy


def read(raw: bytes, kind: str) -> Any:
    """The body as values with names: JSON, or the text fields of a form."""
    if kind.startswith("application/json"):
        return json.loads(raw) if raw else None
    if kind.startswith("multipart/"):
        return {field[2].decode(): field[3].decode() for field in FIELD.finditer(raw)}
    return dict(parse_qsl(raw.decode(), keep_blank_values=True)) if "urlencoded" in kind else None


def written(raw: bytes, kind: str, body: Any) -> bytes:
    """The body with other values. The files of a form stay as they are."""
    if kind.startswith("application/json"):
        return json.dumps(body).encode()
    if kind.startswith("multipart/"):
        return FIELD.sub(lambda field: field[1] + body[field[2].decode()].encode(), raw)
    return urlencode(body).encode()


@contextmanager
def taken_back(db: Session) -> Iterator[None]:
    """What happens inside is undone, commits included."""
    connection = db.get_bind()
    assert isinstance(connection, Connection)
    db.commit()
    point = connection.begin_nested()
    try:
        yield
    finally:
        db.rollback()
        if point.is_active:
            point.rollback()
        db.expire_all()


# -- what the second of two equal requests did ----------------------------------------------

DID: dict[str, set[str]] = {}
WATCHED = False


def _flush(session: Session, *_: Any) -> None:
    if not WATCHED:
        return
    for row in session.dirty:
        for column in inspect(row).mapper.column_attrs:
            old, new = (inspect(row).attrs[column.key].history[n] for n in (2, 0))
            moved = old and new and isinstance(old[0], date) and old[0] != new[0]
            if moved and not LATEST.search(column.key):
                DID.setdefault("moved", set()).add(f"{row.__tablename__}.{column.key}")
    for did, rows in (("gone", session.deleted), ("made", session.new)):
        DID.setdefault(did, set()).update(row.__tablename__ for row in rows)


def _statement(state: ORMExecuteState) -> None:
    if WATCHED and state.is_delete:
        DID.setdefault("gone", set()).add(state.statement.table.name)  # type: ignore[attr-defined]


def twice(send: Callable[[], httpx2.Response], route: str) -> None:
    global WATCHED
    if _answer(send)[0] >= 400:
        return
    DID.clear()
    WATCHED = True
    status, error = _answer(send)
    WATCHED = False
    if status >= 500:
        say = f"The same request again is a server error ({error}): refuse it with a reason."
        note("sent-twice", f"{route} the second time", route, say)
    if status >= 400:
        return
    for name in DID.get("moved", ()):
        say = f"{name} says when it was done, and the same request again moves it: keep the first."
        note("sent-twice", f"{route} {name}", route, say)
    for name in DID.get("gone", set()) & DID.get("made", set()):
        say = f"The same save again makes the rows of {name} anew: change only those that differ."
        note("sent-twice", f"{route} {name}", route, say)


# -- every request ----------------------------------------------------------------------------

original = TestClient.send
AGAIN = False


def how_many() -> tuple[int, int]:
    """How many odd values, and how many requests twice, this process has sent."""
    doubles = sum(not words for _, words, _ in TRIED)
    return len(TRIED) - doubles, doubles


def replay(client: TestClient, request: httpx2.Request, db: Session, route: str) -> None:
    raw, kind = request.read(), request.headers.get("content-type", "")
    try:
        body = read(raw, kind)
    except ValueError:  # the test itself sends what is no JSON
        return
    query = dict(request.url.params)
    kept = {k: v for k, v in request.headers.items() if k not in {"content-length", "host"}}

    def send(query: dict[str, Any] = query, body: Any = None) -> httpx2.Response:
        content = raw or None if body is None else written(raw, kind, body)
        built = client.build_request(
            request.method, request.url.path, params=query or None, headers=kept, content=content
        )
        return original(client, built)

    todo = [((f"?{k}",), v, odd_one) for k, v in query.items() for odd_one in odd(v)]
    todo += [(at, v, odd_one) for at, v in inside(body) for odd_one in odd(v)]  # type: ignore[misc]
    todo = [t for t in todo if (route, _words(t[0]), t[2][0]) not in TRIED]
    double = next((n for n in range(SENDS) if (route, "", str(n)) not in TRIED), None)
    if request.method == "GET":
        double = None
    if not todo and double is None:
        return
    with taken_back(db):
        if _answer(send)[0] >= 400:
            return
    for at, _, (what, value) in todo:
        TRIED.add((route, _words(at), what))
        name = str(at[0])
        if name.startswith("?"):
            oddly = partial(send, {**query, name[1:]: str(value)})
        else:
            oddly = partial(send, body=changed(body, at, value))
        with taken_back(db):
            status, error = _answer(oddly)
        if status >= 500:
            say = f"{what} in `{_words(at)}` is a server error ({error}): refuse it with a reason."
            note("odd-value", f"{route} {_words(at)}", route, say)
    if double is not None:
        TRIED.add((route, "", str(double)))
        with taken_back(db):
            twice(send, route)


def _answer(send: Callable[[], httpx2.Response]) -> tuple[int, str]:
    """The status, and what broke. What the server raises comes out of the client here."""
    try:
        status = send().status_code
        return status, str(status)
    except Exception as raised:
        return 500, f"{type(raised).__name__}: {raised}".splitlines()[0][:200]


def _words(at: Path) -> str:
    return ".".join("[]" if isinstance(part, int) else part for part in at)


def _send(client: TestClient, request: httpx2.Request, **options: Any) -> httpx2.Response:
    from app.db import get_db
    from app.main import app

    route = f"{request.method} {ID.sub('{id}', request.url.path)}"
    own = app.dependency_overrides.get(get_db)
    if own is None or not request.url.path.startswith("/api/"):
        return original(client, request, **options)
    if AGAIN:
        try:
            replay(client, request, next(own()), route)
        except Exception as broke:  # not one of the tests that sending again disturbs
            note("odd-value", route, route, f"This request could not be sent again: {broke!r}.")
    statements.ASKED.clear()
    try:
        return original(client, request, **options)
    finally:
        statements.count_of(request.method, route.split(" ", 1)[1])


def start(again: bool) -> None:
    global AGAIN
    AGAIN = again
    event.listen(Session, "before_flush", _flush)
    event.listen(Session, "do_orm_execute", _statement)
    TestClient.send = _send  # type: ignore[method-assign, assignment]
