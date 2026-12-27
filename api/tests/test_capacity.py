"""How many requests hold a database session at once, when a request's session closes, and
the threads that work left for after a response runs on.

The load test of 22 November 2026 found that, with no limit, about 55 requests at once
left every thread waiting for a database connection and every connection held by a
request waiting for a thread (`app.auth.deps.DbSession`).
"""

from __future__ import annotations

import asyncio
import threading
import time
import uuid
from collections.abc import Iterator
from typing import Any, get_args

import anyio.to_thread
import httpx
import pytest
from app import background
from app import main as app_main
from app.auth.deps import DbSession
from app.config import Settings, SettingsError, check_connections, get_settings
from app.db import get_db
from app.guide import upload as guide_upload
from app.intake import jobs
from app.triage import assistant, replay
from fastapi import BackgroundTasks, FastAPI
from fastapi.routing import iter_route_contexts
from pydantic import ValidationError


class Sessions:
    """Stands in for `get_db`: counts the sessions open at once and records each close."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.open = 0
        self.most = 0
        self.closed = 0

    def __call__(self) -> Iterator[str]:
        with self.lock:
            self.open += 1
            self.most = max(self.most, self.open)
        try:
            yield "session"
        finally:
            with self.lock:
                self.open -= 1
                self.closed += 1


def _app(sessions: Sessions) -> FastAPI:
    app = FastAPI()
    app.dependency_overrides[get_db] = sessions

    @app.get("/read")
    def read(db: DbSession) -> dict[str, str]:
        time.sleep(0.02)  # a route holding its session for a while
        return {"ok": "yes"}

    @app.post("/schedule")
    def schedule(db: DbSession, tasks: BackgroundTasks) -> dict[str, str]:
        def work() -> None:
            seen.append(sessions.closed)

        background.after_response(tasks, work)
        return {"ok": "yes"}

    seen: list[int] = []
    app.state.seen = seen
    return app


async def _call(app: FastAPI, method: str, path: str, times: int) -> list[int]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        answers = await asyncio.gather(*(client.request(method, path) for _ in range(times)))
    return [a.status_code for a in answers]


def test_no_more_sessions_at_once_than_the_limit() -> None:
    sessions = Sessions()
    codes = asyncio.run(_call(_app(sessions), "GET", "/read", 30))
    assert codes == [200] * 30  # every one waited its turn, none was refused
    # Never more than the limit; more than one, so the limit is not one by mistake.
    assert 1 < sessions.most <= get_settings().max_concurrent_requests
    assert sessions.open == 0


def test_a_session_is_closed_before_the_work_left_for_after_the_response() -> None:
    """The request's connection is back in the pool before its background work starts,
    however long that work waits for a thread or runs."""
    sessions = Sessions()
    app = _app(sessions)
    assert asyncio.run(_call(app, "POST", "/schedule", 1)) == [200]
    assert app.state.seen == [1]  # the one session had closed when the work ran


def test_work_after_the_response_has_threads_of_its_own(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        background,
        "get_settings",
        lambda: Settings(_env_file=None, intake_threads=1, background_threads=2),
    )
    lock = threading.Lock()
    running = {"intake": 0, "other": 0}
    most = {"intake": 0, "other": 0}
    release_intake = threading.Event()

    def work(kind: str) -> None:
        with lock:
            running[kind] += 1
            most[kind] = max(most[kind], running[kind])
        if kind == "intake":
            release_intake.wait(5)  # an email waiting on the intake lock or the model
        else:
            time.sleep(0.05)
        with lock:
            running[kind] -= 1

    async def scenario() -> bool:
        # Every thread requests use is taken: the background work must not need one.
        requests_threads = anyio.to_thread.current_default_thread_limiter()
        requests_threads.total_tokens = 1
        await requests_threads.acquire()
        intake = [BackgroundTasks() for _ in range(3)]
        other = [BackgroundTasks() for _ in range(6)]
        for tasks in intake:
            background.after_response(tasks, work, "intake", kind="intake")
        for tasks in other:
            background.after_response(tasks, work, "other")
        queued_emails = [asyncio.create_task(t()) for t in intake]
        # Queued emails hold up nothing else: the other work finishes while they wait.
        await asyncio.wait_for(asyncio.gather(*(t() for t in other)), timeout=5)
        other_finished_first = not all(t.done() for t in queued_emails)
        release_intake.set()
        await asyncio.wait_for(asyncio.gather(*queued_emails), timeout=5)
        requests_threads.release()
        return other_finished_first

    assert asyncio.run(scenario())
    assert most == {"intake": 1, "other": 2}


@pytest.mark.parametrize(
    ("values", "refused_by"),
    [
        ({}, None),  # 7 + 2 + 2 + 4, plus 4 for listeners, start-up and health = 19 of 5 + 14
        ({"max_concurrent_requests": 8}, SettingsError),
        ({"max_concurrent_requests": 20, "db_pool_size": 10, "db_max_overflow": 22}, None),
        ({"agent_threads": 0}, ValidationError),
        ({"intake_threads": 0}, ValidationError),
        ({"background_threads": 0}, ValidationError),
        ({"db_pool_size": 0}, ValidationError),
        # SQLAlchemy reads a negative overflow as no limit, so it is refused, not counted.
        ({"db_pool_size": 30, "db_max_overflow": -1}, ValidationError),
    ],
)
def test_sessions_and_background_threads_fit_in_the_pool(
    values: dict[str, Any], refused_by: type[Exception] | None
) -> None:
    if refused_by is None:
        check_connections(Settings(_env_file=None, **values))
    else:
        with pytest.raises(refused_by):
            check_connections(Settings(_env_file=None, **values))


def test_a_refused_setting_carries_no_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    """The check across settings must not carry their values into a log or an error
    report: not in its message and not in its details (the model key and the database
    password among them)."""
    secrets = {
        "ANTHROPIC_API_KEY": "sk-not-for-the-log",
        "SESSION_SECRET": "session-not-for-the-log",
        "DATABASE_URL": "postgresql+psycopg://workbench:password-not-for-the-log@db/workbench",
        "GRAPH_CLIENT_SECRET": "graph-not-for-the-log",
    }
    for name, value in {**secrets, "MAX_CONCURRENT_REQUESTS": "12"}.items():
        monkeypatch.setenv(name, value)
    with pytest.raises(SettingsError) as refused:
        check_connections(Settings(_env_file=None))
    everything = " ".join([str(refused.value), repr(refused.value), repr(refused.value.args)])
    assert "is more than DB_POOL_SIZE + DB_MAX_OVERFLOW (19)" in everything
    assert not [name for name, value in secrets.items() if value in everything]


def test_every_session_goes_through_the_one_limit() -> None:
    """A route or dependency with its own `Depends(get_db)` would have no limit and a
    session that outlives the response."""
    limit = get_args(DbSession)[1]
    found = 0

    def walk(dependant: Any) -> None:
        nonlocal found
        for sub in dependant.dependencies:
            if sub.call is get_db:
                found += 1
                assert sub.scope == "function", sub.path
                assert sub.concurrency is limit._concurrency, sub.path
            walk(sub)

    # FastAPI keeps an included router as one entry; this lists the routes inside them.
    for context in iter_route_contexts(app_main.app.routes):
        if hasattr(context.route, "dependant"):
            walk(context.route.dependant)
    assert found > 100  # every route that reads the database


def test_each_scheduler_picks_its_threads(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []
    real = background._limiter

    def recording(kind: background.Kind) -> Any:
        asked.append(kind)
        return real(kind)

    monkeypatch.setattr(background, "_limiter", recording)
    for module, name in [
        (jobs, "process_in_new_session"),
        (jobs, "reread_in_new_session"),
        (guide_upload, "draft_in_new_session"),
        (guide_upload, "ask_in_new_session"),
        (guide_upload, "reply_in_new_session"),
        (assistant, "reply_in_new_session"),
        (replay, "run_in_new_session"),
    ]:
        monkeypatch.setattr(module, name, lambda *args: None)
    tasks = BackgroundTasks()
    some = uuid.uuid4()
    jobs.Scheduler(tasks).email(some)
    jobs.Scheduler(tasks).document(some)
    guide_upload.Scheduler(tasks).draft(some)
    guide_upload.Scheduler(tasks).ask(some)
    guide_upload.Scheduler(tasks).reply(some, some)
    assistant.Scheduler(tasks).reply(some, some)
    replay.Scheduler(tasks).replay(some)
    asyncio.run(tasks())
    assert asked == ["intake", "intake", *["other"] * 5]


def test_the_health_check_reads_the_database_one_call_at_a_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lock = threading.Lock()
    state = {"open": 0, "most": 0}

    class Connection:
        def __enter__(self) -> Connection:
            with lock:
                state["open"] += 1
                state["most"] = max(state["most"], state["open"])
            return self

        def __exit__(self, *exc: object) -> None:
            with lock:
                state["open"] -= 1

        def execute(self, statement: object) -> None:
            time.sleep(0.01)

    class Engine:
        def connect(self) -> Connection:
            return Connection()

    monkeypatch.setattr(app_main, "get_engine", lambda: Engine())
    codes = asyncio.run(_call(app_main.app, "GET", "/api/health", 20))
    assert codes == [200] * 20
    assert state["most"] == 1
