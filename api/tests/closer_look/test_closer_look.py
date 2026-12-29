"""The closer look against planted mistakes, and against right code written in another way."""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Annotated, Any

import pytest
from app.auth.cases import restrict
from app.auth.permissions import Permission, has_permission
from app.db import get_db
from app.main import app
from app.models import Building, Fact, Location, Organisation, Submission, User
from fastapi import Depends, HTTPException, Request
from fastapi.testclient import TestClient
from sqlalchemy import and_, delete, event, exists, func, or_, select, union_all, update
from sqlalchemy.orm import Session, aliased

from closer_look import WEEKDAY, WRITE, every_test, judged, sent_again, statements
from closer_look.found import FOUND, Found, fingerprints

OTHER = aliased(Submission)
FACTS_OF_B = and_(Fact.submission_id == Submission.id, Fact.organisation_id == "b")
OF_B, STAYS = Submission.organisation_id == "b", Location.removed_at.is_(None)
BUILDINGS = select(Building).join(Location, Location.id == Building.location_id)
THERE = aliased(Location)
OF_THERE = select(THERE.id).where(THERE.submission_id == Submission.id)
NEWEST = select(func.max(Submission.received_at))
ASSIGN = Permission.SUBMISSION_ASSIGN


@pytest.mark.parametrize(
    ("statement", "found"),
    [
        (select(Submission), ["own-rows"]),
        (select(Submission).where(Submission.reference == "a"), ["own-rows"]),
        (select(OTHER).where(OTHER.reference == "a"), ["own-rows"]),
        (select(Fact).join(Submission, Submission.id == Fact.submission_id), ["own-rows"]),
        (delete(Submission).where(Submission.reference == "a"), ["own-rows"]),
        (update(Submission).where(Submission.reference == "a").values(version=2), ["own-rows"]),
        # Only the inner query leaves its organisation out.
        (
            select(Fact).where(
                Fact.organisation_id == "b", exists().where(Submission.reference == "a")
            ),
            ["own-rows"],
        ),
        (select(Location).where(Location.organisation_id == "a"), ["removed-rows"]),
        # Tied to each other, or to every organisation: none is held to one.
        (select(Fact, Submission).where(Fact.submission_id == Submission.id), ["own-rows"] * 2),
        (
            select(Submission).join(Organisation, Organisation.id == Submission.organisation_id),
            ["own-rows"],
        ),
        # Equal in something that is no key: the other row may be another organisation's.
        (
            select(Submission)
            .where(Submission.organisation_id == "b")
            .join(Fact, Fact.field == Submission.reference),
            ["own-rows"],
        ),
        # An outer join gives every submission back, whatever it asks of the facts.
        (select(Submission).outerjoin(Fact, FACTS_OF_B), ["own-rows"]),
        # Removed rows come in by a join too, on either side of it.
        (BUILDINGS.where(Location.organisation_id == "b", STAYS), ["removed-rows"]),
        (
            BUILDINGS.where(Location.organisation_id == "b", Building.removed_at.is_(None)),
            ["removed-rows"],
        ),
        (
            select(Submission)
            .outerjoin(Location, Location.submission_id == Submission.id)
            .where(OF_B),
            ["removed-rows"],
        ),
        (select(THERE).where(THERE.organisation_id == "b"), ["removed-rows"]),
        (select(Submission).where(OF_B, exists(OF_THERE)), ["removed-rows"]),
        # A SELECT that has no other table reads its own, though the one around it has the same.
        (select(Submission).where(OF_B, Submission.id.in_(select(Submission.id))), ["own-rows"]),
        (
            select(Submission).where(OF_B, Submission.received_at == NEWEST.scalar_subquery()),
            ["own-rows"],
        ),
        (select(Submission.id, NEWEST.scalar_subquery()).where(OF_B), ["own-rows"]),
    ],
)
def test_a_planted_statement_is_found(statement: Any, found: list[str]) -> None:
    assert [rule for rule, _ in statements.look(statement)] == found


@pytest.mark.parametrize(
    "statement",
    [
        select(Submission).where(Submission.reference == "a", Submission.organisation_id == "b"),
        select(OTHER).where(OTHER.organisation_id.in_(["b"])),
        select(Fact).join(Submission).where(Fact.organisation_id == "b"),
        select(Fact).where(
            Fact.organisation_id == "b", exists().where(Submission.id == Fact.submission_id)
        ),
        select(Location).where(Location.organisation_id == "b", Location.removed_at.is_not(None)),
        select(Submission)
        .join(Organisation, Organisation.id == Submission.organisation_id)
        .where(Organisation.id == "b"),
        select(Fact).join(Submission).where(Submission.organisation_id == "b"),
        select(Fact)
        .join(Location, Location.submission_id == Fact.submission_id)
        .where(Fact.organisation_id == "b", STAYS),
        select(Organisation).where(Organisation.name == "a"),
        select(Submission).join(Fact, FACTS_OF_B),
        select(Submission).outerjoin(Fact, FACTS_OF_B).where(Submission.organisation_id == "b"),
        select(Submission)
        .outerjoin(Fact, Fact.submission_id == Submission.id)
        .where(Submission.organisation_id == "b"),
        BUILDINGS.where(Location.organisation_id == "b", STAYS, Building.removed_at.is_(None)),
        select(Submission)
        .outerjoin(Location, and_(Location.submission_id == Submission.id, STAYS))
        .where(OF_B),
        select(THERE).where(THERE.organisation_id == "b", THERE.removed_at.is_(None)),
        select(THERE).where(
            THERE.organisation_id == "b", or_(THERE.number == 1, THERE.removed_at.is_not(None))
        ),
        select(Submission).where(OF_B, exists(OF_THERE.where(THERE.removed_at.is_(None)))),
        select(Submission).where(OF_B, Submission.id.in_(select(Submission.id).where(OF_B))),
        select(Submission).where(
            OF_B, Submission.received_at == NEWEST.where(OF_B).scalar_subquery()
        ),
        select(
            Submission.id,
            OF_THERE.correlate(Submission).where(THERE.removed_at.is_(None)).scalar_subquery(),
        ).where(OF_B),
    ],
)
def test_a_right_statement_is_left_alone(statement: Any) -> None:
    assert statements.look(statement) == []


def test_a_query_is_held_to_the_rules_and_a_row_looked_up_by_its_id_is_not(db: Session) -> None:
    lines = (
        "def by_id(db, model, key): db.get(model, key)\ndef by_query(db, query): db.scalar(query)"
    )
    planted: dict[str, Any] = {}
    exec(compile(lines, "/app/planted.py", "exec"), planted)
    key = db.scalars(select(Submission.id).order_by(Submission.id).limit(1)).one()
    before = dict(FOUND)
    db.expunge_all()
    planted["by_id"](db, Submission, key)
    by_id = set(FOUND) - set(before)
    held = select(Submission.id).where(Submission.organisation_id == key)
    planted["by_query"](db, select(Submission).where(Submission.id == key))
    planted["by_query"](db, union_all(held, select(Fact.id).where(Fact.id == key)))
    by_query = set(FOUND) - set(before)
    for place in by_query:
        del FOUND[place]
    assert by_id == set()
    assert by_query == {
        ("own-rows", f"api/app/planted.py by_query {table}", "api/app/planted.py:2")
        for table in ("submission", "fact")
    }


def test_the_conditions_added_to_every_query_name_the_organisation(db: Session) -> None:
    """A person who sees only some cases gets them by `restrict`, in each query they cause. Its
    conditions are no part of the query as it is written, so they are looked at here."""
    people = db.scalars(select(User).order_by(User.id)).all()
    restrict(db, next(p for p in people if not has_permission(p.role_keys, ASSIGN)))
    added: list[Any] = []
    event.listen(db, "do_orm_execute", lambda state: added.extend(state.statement._with_options))
    db.scalars(select(Submission.id).limit(1))
    assert added and all(list(statements._parts(option.where_criteria)) for option in added)
    found = {
        option.entity.class_.__name__: statements.look(option.where_criteria) for option in added
    }
    assert not any(found.values()), f"Look at each SELECT in app/auth/cases.py: {found}"


@pytest.mark.parametrize(
    ("options", "read", "asked"),
    [
        ("load_only(Submission.id)", "row.received_at", 1),  # a field that was not loaded
        ("lazyload(Submission.locations)", "len(row.locations)", 1),
        ("selectinload(Submission.locations)", "len(row.locations)", 0),
        ("load_only(Submission.id, Submission.received_at)", "row.received_at", 0),
    ],
)
def test_what_rows_load_by_themselves_is_counted(
    db: Session, options: str, read: str, asked: int
) -> None:
    lines = f"""from app.models import Submission
from sqlalchemy import select
from sqlalchemy.orm import lazyload, load_only, selectinload
def page(db):
    for row in db.scalars(select(Submission).options({options}).limit(101)).unique(): {read}"""
    planted: dict[str, Any] = {}
    exec(compile(lines, "/app/planted.py", "exec"), planted)
    before = dict(FOUND)
    db.expunge_all()
    statements.ASKED.clear()
    planted["page"](db)
    statements.count_of("GET", "/api/planted")
    found = [FOUND.pop(place) for place in set(FOUND) - set(before)]
    assert [f.at for f in found if f.rule == "asked-again"] == ["api/app/planted.py:5"] * asked
    assert {f.where for f in found if f.rule == "own-rows"} == {
        "api/app/planted.py page submission"
    }


def test_what_the_answer_loads_is_counted_for_its_route(db: Session) -> None:
    before = dict(FOUND)
    statements.ASKED.clear()
    for row in db.scalars(select(Submission).limit(101)):
        db.refresh(row, ["received_at"])
    statements.count_of("GET", "/api/planted")
    found = [FOUND.pop(place) for place in set(FOUND) - set(before)]
    assert [(f.rule, f.where) for f in found] == [("asked-again", "GET /api/planted")]


@pytest.fixture
def again(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Callable[..., list[str]]]:
    """Adds a route, sends one request to it in the other ways, and says what was found."""
    routes, before = list(app.router.routes), dict(FOUND)
    monkeypatch.setattr(sent_again, "TRIED", set())

    def sent(does: Callable[..., Any], **content: Any) -> list[str]:
        path = f"/api/{does.__name__}"
        app.router.add_api_route(path, does, methods=["POST"])
        app.router.routes.insert(0, app.router.routes.pop())
        sent_again.replay(client, client.build_request("POST", path, **content), db, f"POST {path}")
        return sorted(f"{rule} {where}" for rule, where, _ in set(FOUND) - set(before))

    yield sent
    app.router.routes[:] = routes
    for place in set(FOUND) - set(before):
        del FOUND[place]


def first(db: Session) -> Submission:
    return db.scalars(select(Submission).order_by(Submission.id).limit(1)).one()


def test_a_planted_route_is_found(again: Callable[..., list[str]]) -> None:
    def right(db: Annotated[Session, Depends(get_db)], body: dict[str, int]) -> None:
        first(db).stage_entered_at = first(db).stage_entered_at or datetime.now(UTC)

    def planted(db: Annotated[Session, Depends(get_db)], body: dict[str, int]) -> None:
        if body["people"] > 99_999_999:
            raise OverflowError("past the column")
        first(db).stage_entered_at = datetime.now(UTC)

    assert again(right, json={"people": 5}) == []
    assert again(planted, json={"people": 5}) == [
        "odd-value POST /api/planted people",
        "sent-twice POST /api/planted submission.stage_entered_at",
    ]


@pytest.mark.parametrize("sent", [{}, {"data": {"a": "b"}}, {"files": {"a": ("b.pdf", b"c")}}])
def test_a_request_without_json_is_sent_twice_too(
    again: Callable[..., list[str]], sent: dict[str, Any]
) -> None:
    async def planted(request: Request, db: Annotated[Session, Depends(get_db)]) -> None:
        assert list(await request.form()) == ["a"] * bool(sent)
        first(db).stage_entered_at = datetime.now(UTC)

    assert again(planted, **sent) == ["sent-twice POST /api/planted submission.stage_entered_at"]


@pytest.mark.parametrize("screen", ["/queue", ""])
@pytest.mark.parametrize("beside", [{}, {"files": {"file": ("b.pdf", b"c")}}])
def test_the_text_of_a_form_gets_odd_values(
    again: Callable[..., list[str]], beside: dict[str, Any], screen: str
) -> None:
    async def planted(request: Request) -> None:
        form = await request.form()
        assert form["said"] == "two words & more", "the other fields stay as they are"
        assert not beside or await form["file"].read() == b"c"  # type: ignore[union-attr]
        if len(str(form["screen"])) > 300:
            raise OverflowError("past the column")

    sent = {"data": {"said": "two words & more", "screen": screen}, **beside}
    assert again(planted, **sent) == [
        "odd-value POST /api/planted said",
        "odd-value POST /api/planted screen",
    ]


@pytest.mark.parametrize(
    ("answer", "found"),
    [
        (RuntimeError("written twice"), ["sent-twice POST /api/planted the second time"]),
        (HTTPException(500), ["sent-twice POST /api/planted the second time"]),
        (HTTPException(409), []),
    ],
)
def test_the_second_of_two_equal_requests_may_be_refused_and_may_not_break(
    again: Callable[..., list[str]], answer: Exception, found: list[str]
) -> None:
    def planted(db: Annotated[Session, Depends(get_db)]) -> None:
        if first(db).attention == [{"code": "done"}]:
            raise answer
        first(db).attention = [{"code": "done"}]

    assert again(planted) == found


def test_a_request_that_cannot_be_sent_again_is_no_disturbed_test(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = dict(FOUND)
    monkeypatch.setattr(sent_again, "AGAIN", True)
    monkeypatch.setattr(sent_again, "taken_back", lambda _: 1 / 0)
    monkeypatch.setattr(sent_again, "TRIED", set())
    assert client.post("/api/nowhere", json={"a": 1}).status_code == 404
    found = [FOUND.pop(place) for place in set(FOUND) - set(before)]
    assert [(f.rule, f.where) for f in found] == [("odd-value", "POST /api/nowhere")]


def planted(line: int, function: str = "names", table: str = "person") -> Found:
    return Found("own-rows", f"api/app/a.py {function} {table}", f"api/app/a.py:{line}", "Name it.")


def test_a_fingerprint_stays_when_code_moves_and_does_not_cover_one_more_query() -> None:
    old = set(fingerprints([planted(7), planted(30, "other")]))
    assert set(fingerprints([planted(19), planted(4, "other")])) == old
    assert len(set(fingerprints([planted(7), planted(9), planted(30, "other")])) - old) == 1
    assert len(set(fingerprints([planted(7, table="broker"), planted(30, "other")])) - old) == 1


def test_a_new_place_is_named_to_us_and_not_in_a_public_log() -> None:
    old = set(fingerprints([planted(7)]))
    here = [planted(7), planted(9), planted(30, "other")]
    *named, then = judged(here, old, True, False)
    assert named == [f"api/app/a.py:{line} [own-rows] Name it." for line in (30, 7, 9)]
    assert then.startswith("Put it right. If the code only moved,") and then.endswith(WRITE)
    (said,) = judged(here, old, True, True)
    assert said.startswith("2 new.")
    for word in ("a.py", "names", "other", "person", "own-rows", *fingerprints(here)):
        assert word not in said


@pytest.mark.parametrize(
    ("args", "options", "collected", "left_out", "every"),
    [
        (["api/tests", "synth/tests"], {}, 9, [], True),
        (["api/tests/test_risk.py"], {}, 9, [], False),
        (["api/tests", "synth/tests"], {}, 9, [3], False),
        (["api/tests", "synth/tests"], {"ignore": ["api/tests/test_risk.py"]}, 9, [], False),
        (["api/tests", "synth/tests"], {"ignore_glob": ["*risk*"]}, 9, [], False),
        (["api/tests", "synth/tests"], {}, 0, [], False),
    ],
)
def test_a_run_of_some_tests_is_no_run_of_every_test(
    args: list[str], options: dict[str, list[str]], collected: int, left_out: list[int], every: bool
) -> None:
    config = SimpleNamespace(
        args=args, getoption=options.get, getini=lambda _: ["api/tests", "synth/tests"]
    )
    assert every_test(config, collected, left_out) is every


@pytest.mark.parametrize("public", [False, True])
def test_only_a_whole_run_says_that_a_place_is_gone(public: bool) -> None:
    old = set(fingerprints([planted(7), planted(30, "other"), planted(8)]))
    assert judged([planted(7)], old, False, public) == []
    (said,) = judged([planted(7)], old, True, public)
    assert said.startswith("2 on the list are gone.")


def test_the_list_holds_fingerprints_and_nothing_else() -> None:
    lines = Path(__file__).with_name("old_places.txt").read_text(encoding="utf-8").splitlines()
    assert lines == sorted(set(lines))
    assert [line for line in lines if not re.fullmatch(r"(again|look) [0-9a-f]{16}", line)] == []


def test_the_list_is_written_on_a_weekday_of_the_tests_own_week(
    stands_on: Callable[[float], datetime], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TESTS_STAND_ON", raising=False)
    day, today = datetime.fromisoformat(WEEKDAY), stands_on(time.time())
    assert day.weekday() < 5
    assert day.isocalendar()[:2] == today.isocalendar()[:2]


SENT = (
    "from closer_look import sent_again; sent_again.TRIED.update({('a', 'b', 'c'), ('a', '', '0')})"
)
NOTED = "from closer_look.found import note; note('sent-twice', 'POST /a', 'POST /a', 'Again.')"
BREAKS = "pass\nimport pytest\n@pytest.fixture(autouse=True)\ndef broken(): {}"
LOST = """import os, pytest
@pytest.hookimpl(tryfirst=True)
def pytest_sessionfinish():
    if os.environ.get("PYTEST_XDIST_WORKER") == "gw1":
        os._exit(3)
"""
PAGE = """from sqlalchemy import Column, Integer, MetaData, Table, create_engine, func, select
from sqlalchemy.orm import Session
row = Table("row", MetaData(), Column("id", Integer), Column("organisation_id", Integer))
def page():
    engine = create_engine("sqlite://")
    row.metadata.create_all(engine)
    newest = select(func.max(row.c.id)).where(row.c.organisation_id == 1).scalar_subquery()
    with Session(engine) as db:
        db.execute(select(row.c.id, newest)).all()
"""


class Small:
    """A small set of tests of its own, run by pytest with this plugin and a copy of its list,
    which has one more line that no run finds."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        (folder / "tests").mkdir()
        (folder / "pytest.ini").write_text("[pytest]\ntestpaths = tests\n")
        package = Path(__file__).parent
        shutil.copytree(package, folder / "closer_look", ignore=lambda *_: ["test_closer_look.py"])
        self.list = folder / "closer_look" / "old_places.txt"
        self.list.write_text(f"look {'0' * 16}\n{self.list.read_text()}")
        self.add("test_right", SENT, *["pass"] * 39)
        self.add("test_other", "pass")

    def add(self, name: str, *bodies: str) -> None:
        tests = [f"def test_{n}():\n    {body}\n" for n, body in enumerate(bodies)]
        (self.folder / "tests" / f"{name}.py").write_text("\n".join(tests))

    def run(self, *options: str, **settings: str) -> tuple[int, str]:
        ours = ("PYTEST", "TESTS_", "PART", "SEND_AGAIN", "CLOSER_LOOK", "GITHUB_ACTIONS")
        clean = {k: v for k, v in os.environ.items() if not k.startswith(ours)}
        done = subprocess.run(
            [sys.executable, "-m", "pytest", "-p", "closer_look", *options],
            cwd=self.folder,
            env={**clean, "PYTHONPATH": str(self.folder), **settings},
            capture_output=True,
            text=True,
            timeout=120,
        )
        return done.returncode, done.stdout + done.stderr


@pytest.fixture
def small(tmp_path: Path) -> Small:
    return Small(tmp_path)


@pytest.mark.parametrize(
    ("name", "bodies", "options", "code", "why"),
    [
        ("test_more", ["assert False"], ["-n", "2"], 0, None),
        ("test_more", ["assert False"] * 5, ["-n", "2"], 1, "more than one test in twenty"),
        ("test_more", ["pass\nimport no_such_module"], ["-n", "2"], 1, "could not be read"),
        ("test_more", ["pass\nimport no_such_module"], [], 2, "could not be read"),
        ("test_more", ["import os; os._exit(3)"], ["-n", "2"], 1, "a worker was lost"),
        ("test_more", ["import pytest; pytest.exit('enough')"], [], 2, "ended early"),
        # The body of such a test never ran, or left something behind.
        ("test_more", [BREAKS.format("1 / 0; yield")], ["-n", "2"], 1, "set-up or tear-down"),
        ("test_more", [BREAKS.format("yield; 1 / 0")], ["-n", "2"], 1, "set-up or tear-down"),
        # Here pytest prints its own error, and no summary to add a sentence to.
        ("conftest", ["pass\ndef pytest_runtestloop(): 1 / 0"], [], 3, None),
        ("test_more", ["pass"], ["-n", "2", "-k", "no_such_test"], 5, "ran no test"),
        ("test_more", ["assert False"], ["-x"], 1, "ended early"),
        ("test_right", ["pass"] * 40, ["-n", "2"], 1, "hardly a request was sent again"),
        # What it found decides, though the failed test alone would not.
        ("test_more", [NOTED + "; assert False"], ["-n", "2"], 1, None),
    ],
)
def test_the_second_run_is_green_only_if_it_looked(
    small: Small, name: str, bodies: list[str], options: list[str], code: int, why: str | None
) -> None:
    small.add(name, *bodies)
    ended, said = small.run(*options, SEND_AGAIN="1")
    assert ended == code, said
    assert ("This run says nothing" in said) == bool(why), said
    assert (why or "") in said


@pytest.mark.parametrize(
    "some",
    [
        "--deselect=tests/test_other.py::test_0",
        "-k=not test_39",
        "--ignore=tests/test_other.py",
        "tests/test_right.py",
        "--lf",
        "--collect-only",
    ],
)
def test_a_run_of_some_tests_neither_shortens_the_list_nor_asks_for_it(
    small: Small, some: str
) -> None:
    before = small.list.read_text()
    assert "on the list are gone" in small.run("-n", "2")[1]
    ended, said = small.run("-n", "2", PYTEST_ADDOPTS=shlex.quote(some))
    assert ended == 0, said
    ended, said = small.run("-n", "2", PYTEST_ADDOPTS=shlex.quote(some), CLOSER_LOOK="write")
    works = f"TESTS_STAND_ON={WEEKDAY} CLOSER_LOOK=write uv run pytest"
    assert ended == 1 and f"This works on every day of the week: {works}" in said, said
    assert small.list.read_text() == before


@pytest.mark.parametrize(
    "skips",
    [
        "import pytest; pytest.skip('not on this computer')",
        "pass\nimport pytest; pytest.importorskip('no_such_module')",  # the whole file
    ],
)
def test_a_run_with_a_skipped_test_neither_shortens_the_list_nor_asks_for_it(
    small: Small, skips: str
) -> None:
    before = small.list.read_text()
    small.add("test_other", skips)
    ended, said = small.run("-n", "2")
    assert ended == 0 and "40 passed, 1 skipped" in said, said
    ended, said = small.run("-n", "2", CLOSER_LOOK="write")
    assert ended == 1 and "Not written: it was a run of some tests" in said, said
    assert small.list.read_text() == before


def test_a_second_read_in_a_listed_statement_goes_the_whole_way(small: Small) -> None:
    """From the statement through a worker and the list to the message and the exit code."""
    (small.folder / "app").mkdir()
    (small.folder / "app" / "__init__.py").touch()
    page = small.folder / "app" / "page.py"
    page.write_text(PAGE)
    small.add("test_page", *["from app.page import page; page()"] * 2)
    (small.folder / "tests" / "test_page_too.py").write_text("from test_page import *")
    small.list.write_text("")
    assert small.run("-n", "2", CLOSER_LOOK="write")[0] == 0
    assert small.list.read_text().count("look") == 1
    ended, said = small.run("-n", "2")
    assert ended == 0 and "closer look" not in said, said
    page.write_text(PAGE.replace(".where(row.c.organisation_id == 1)", ""))
    ended, said = small.run("-n", "2")
    assert ended == 1 and "45 passed" in said, said
    assert said.count("[own-rows] This reads row without its organisation") == 2, said
    ended, said = small.run("-n", "2", GITHUB_ACTIONS="true")
    assert ended == 1 and "1 new. This log does not say where." in said, said


def test_a_worker_lost_after_its_last_test_is_red_though_no_test_failed(small: Small) -> None:
    (small.folder / "conftest.py").write_text(LOST)
    ended, said = small.run("-n", "2")
    assert "41 passed" in said and "failed" not in said, said
    assert ended == 1 and "This run says nothing: a worker was lost" in said, said


def test_a_run_that_was_stopped_does_not_shorten_the_list(small: Small) -> None:
    before = small.list.read_text()
    small.add("test_more", "import pytest; pytest.exit('enough')")
    ended, said = small.run(CLOSER_LOOK="write")
    assert ended == 2 and "Not written: it ended early" in said, said
    assert small.list.read_text() == before
    small.add("test_more", "pass")
    assert small.run(CLOSER_LOOK="write")[0] == 0
    assert "look" not in small.list.read_text()


LISTS = ("api/tests/closer_look/old_places.txt", "web/e2e/old-cases.txt")


class Branch:
    """A repository with both lists on `main`, and a branch of it with the script."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        for name in LISTS:
            self.write(name, "one\ntwo\nthree\n")
        script = Path(__file__).parents[3] / "scripts/ci/lists-only-shrink.sh"
        (folder / "scripts/ci").mkdir(parents=True)
        shutil.copy(script, folder / "scripts/ci")
        self.git("init", "-q", "-b", "main")
        self.commit()
        self.git("switch", "-q", "-c", "change")

    def git(self, *words: str) -> str:
        # By itself git packs what a test looks for as a file, for one commit in 256.
        named = "user.name=a", "user.email=a@a.example", "commit.gpgsign=false"
        settings = [word for name in (*named, "maintenance.auto=false") for word in ("-c", name)]
        return subprocess.run(
            ["git", *settings, *words], cwd=self.folder, check=True, capture_output=True, text=True
        ).stdout.strip()

    def commit(self) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "a change")

    def write(self, name: str, text: str) -> None:
        (self.folder / name).parent.mkdir(parents=True, exist_ok=True)
        (self.folder / name).write_text(text)

    def check(self, against: str = "main") -> tuple[int, str]:
        done = subprocess.run(
            ["bash", "scripts/ci/lists-only-shrink.sh", against],
            cwd=self.folder,
            capture_output=True,
            text=True,
        )
        return done.returncode, done.stdout + done.stderr


@pytest.fixture
def branch(tmp_path: Path) -> Branch:
    return Branch(tmp_path)


@pytest.mark.parametrize("name", LISTS)
def test_a_list_may_stay_or_get_shorter_and_not_longer(branch: Branch, name: str) -> None:
    assert branch.check()[0] == 0
    branch.write(name, "one\nthree, under a better name\n")
    assert branch.check()[0] == 0
    # The last one without an end of line, which a count of line ends does not see.
    branch.write(name, "one\ntwo\nthree\nfour")
    ended, said = branch.check()
    assert ended == 1 and f"::error::{name} has 4 lines" in said, said


@pytest.mark.parametrize("name", LISTS)
def test_a_list_that_is_gone_or_cannot_be_compared_is_red(branch: Branch, name: str) -> None:
    assert branch.check("no-such-branch")[0] != 0
    (branch.folder / name).unlink()
    ended, said = branch.check()
    assert ended != 0 and name in said, said
    # What git cannot read is not a list that comes in with this change.
    branch.git("restore", name)
    folder = branch.git("rev-parse", f"main:{Path(name).parent}")
    (branch.folder / ".git/objects" / folder[:2] / folder[2:]).unlink()
    assert branch.check()[0] != 0


def test_a_list_that_main_does_not_have_yet_comes_in_and_the_log_says_so(branch: Branch) -> None:
    branch.git("switch", "-q", "main")
    branch.git("rm", "-q", LISTS[1])
    branch.git("commit", "-q", "-m", "only one list")
    branch.git("switch", "-q", "-C", "change")
    branch.write(LISTS[1], "one\n")
    ended, said = branch.check()
    assert ended == 0 and f"{LISTS[1]} is not on main yet" in said, said


def test_main_got_a_shorter_list_since_the_branch_left_it(branch: Branch) -> None:
    branch.git("switch", "-q", "main")
    branch.write(LISTS[0], "one\n")
    branch.commit()
    branch.git("switch", "-q", "change")
    assert branch.check()[0] == 0
    branch.git("merge", "-q", "main")
    branch.write(LISTS[0], "one\ntwo\n")
    assert branch.check()[0] == 1
