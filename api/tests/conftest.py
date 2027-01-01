"""Tests run against a real PostgreSQL with PostGIS (see README for how to start one).

The schema is built once per run by the real migrations and seeded with the
standard 50 submissions, then kept as a template database. Each test then runs
inside a transaction that is rolled back, so tests cannot see each other's
changes; a test that walks the migrations restores the database from the
template when done.
"""

from __future__ import annotations

import gc
import os
import shutil
import sys
import tempfile
import time
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from dotenv import dotenv_values
from sqlalchemy.engine import make_url

# The test database: TEST_DATABASE_URL from the environment (CI), else from the
# repository's .env (each Conductor workspace's own, written by its setup script),
# else the shared default.
os.environ["DATABASE_URL"] = (
    os.environ.get("TEST_DATABASE_URL")
    or dotenv_values(Path(__file__).resolve().parents[2] / ".env").get("TEST_DATABASE_URL")
    or "postgresql+psycopg://workbench:workbench@localhost:5432/workbench_test"
)
# The tests empty the database they run on, so never let it be the development one.
if os.environ["DATABASE_URL"] == (
    dotenv_values(Path(__file__).resolve().parents[2] / ".env").get("DATABASE_URL")
):
    raise RuntimeError("TEST_DATABASE_URL is the development database (DATABASE_URL in .env)")
# With no database named, PostgreSQL would connect to the one named after the role, and
# a `dbname` in the query would override the name each worker's copy is given.
if not make_url(os.environ["DATABASE_URL"]).database or (
    {"dbname", "database"} & set(make_url(os.environ["DATABASE_URL"]).query)
):
    raise RuntimeError("TEST_DATABASE_URL must name its database once, in its path")
# Under pytest-xdist each worker runs on its own copy of the seeded database.
if worker := os.environ.get("PYTEST_XDIST_WORKER"):
    shared = make_url(os.environ["DATABASE_URL"])
    os.environ["DATABASE_URL"] = shared.set(
        database=f"{shared.database}_{worker}"
    ).render_as_string(hide_password=False)
os.environ["AZURE_STORAGE_CONNECTION_STRING"] = ""
# Files go to a throwaway directory; no model is configured unless a test installs one.
os.environ["LOCAL_STORAGE_DIR"] = tempfile.mkdtemp(prefix="uw-test-storage-")
os.environ["ANTHROPIC_API_KEY"] = ""
# A workspace .env naming a Foundry route (and its deployment) cannot reach a test.
os.environ.update(MODEL_ROUTE="anthropic", MODEL_NAME="claude-opus-5-5", MODEL_EFFORT="high")
os.environ["FOUNDRY_API_KEY"] = ""
os.environ.update(FOUNDRY_OPENAI_BASE_URL="", FOUNDRY_ANTHROPIC_BASE_URL="")
os.environ["MODEL_MODE"] = "live"
os.environ.update(
    AGENT_RUNNER="managed", AGENT_INPUT_USD_PER_MILLION="", AGENT_OUTPUT_USD_PER_MILLION=""
)
os.environ["INTELLIGENCE_DEMO_ENABLED"] = "false"
os.environ["INTAKE_RESUME_ON_START"] = "false"
os.environ["SAMPLE_INBOX_ON_FIRST_START"] = "false"
os.environ["LIVE_HAZARD_GRADES"] = "false"  # no test asks a public service (depth contract 16)
os.environ["LIVE_SANCTIONS_LISTS"] = "false"  # no test asks OFAC (depth contract 21, OF2)
os.environ["EXTRACTION_PROVIDER_SUBMISSION_DOCUMENTS"] = "builtin"
os.environ["EXTRACTION_PROVIDER_LOSS_RUNS"] = "builtin"
# No suggestion mail and no outbox folder, whatever a workspace .env holds: a test that
# wants them sets its own (`mail_settings`).
os.environ.update(
    SUGGESTION_INBOX="",
    SUGGESTION_SMTP_HOST="",
    SUGGESTION_SMTP_PORT="587",
    SUGGESTION_SMTP_USERNAME="",
    SUGGESTION_SMTP_PASSWORD="",
    SUGGESTION_MAIL_FROM="",
    SUGGESTION_ORIGIN="",
    SUGGESTION_OUTBOX_DIR="",
)

import httpx
import pytest
import time_machine
from alembic import command
from app import clock, llm
from app.auth.deps import SESSION_HEADER
from app.config import get_settings
from app.db import get_db, get_engine
from app.enums import RoleKey
from app.intake import pipeline
from app.intake.jobs import get_scheduler
from app.main import app
from app.models import Document, Fact, InboundEmail, Organisation, Submission, User
from app.seed import EMAIL_DOMAIN, _alembic_config, seed
from app.workflow.version import VERSION_HEADER
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, select, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool
from uw_evals.answer_key_model import AnswerKeyModel, Tamper
from uw_evals.dataset import SampleInbox as Inbox
from uw_synth import Dataset, generate
from uw_synth.documents import RenderedEmail

AS_OF = date(2026, 11, 16)
OFFICE = ZoneInfo("America/New_York")
# Every run of api/tests, and of the whole set, stands in the week of December 14 to 20, 2026:
# WEEK is its Monday, inside the 60 days a clearance of the sample book lasts. The weekday and
# the time of day stay the real ones, so what goes wrong on a weekend still shows. The database
# keeps the real date, and a date read while this file loads is still the real one.
WEEK = AS_OF + timedelta(weeks=4)
CALENDAR_SHIFT = "TEST_CALENDAR_SHIFT_WEEKS"


@pytest.fixture(scope="session")
def dataset() -> Dataset:
    return _seeded_dataset()


@pytest.fixture(scope="session")
def monday(engine: Engine) -> date:
    """The Monday four to five weeks after the organisation's real today, for a test that
    names its own days for the tick and the brief. What the code stamps with the real time
    (a file made, a wait set, the brief the seed wrote for today) then falls before every
    day such a test names, whatever day the suite runs. TEST_CALENDAR_SHIFT_WEEKS moves it
    on by whole weeks, to try those tests at the days they will take later."""
    with Session(engine) as session:
        real = clock.real_today(session, session.scalars(select(Organisation)).one())
    ahead = real + timedelta(weeks=4)
    first = ahead + timedelta(days=-ahead.weekday() % 7)
    return first + timedelta(weeks=int(os.environ.get(CALENDAR_SHIFT, "0")))


@pytest.fixture(scope="session", autouse=True)
def _no_listeners() -> Iterator[None]:
    """Stage and fact listeners run only in the tests that ask for them (`app.listeners`)."""
    from app import listeners

    with listeners.off():
        yield


@pytest.fixture(autouse=True)
def _no_public_service() -> Iterator[None]:
    """No test asks a public hazard service (depth contract 16, H14) or OFAC's list service
    (section 21, OF12): a request that is not given a transport of its own reaches this
    one, and the test fails."""
    import httpx
    from app.outside import ofac, public_hazards

    reached: list[str] = []

    class Refuse(httpx.BaseTransport):
        def handle_request(self, request: httpx.Request) -> httpx.Response:
            reached.append(str(request.url.host))
            raise httpx.ConnectError("no test asks a public service", request=request)

    kept = public_hazards.TRANSPORT, ofac.TRANSPORT
    public_hazards.TRANSPORT = ofac.TRANSPORT = Refuse()
    yield
    public_hazards.TRANSPORT, ofac.TRANSPORT = kept
    assert not reached, f"a test asked a public service: {sorted(set(reached))}"


@pytest.fixture(autouse=True)
def _no_mail_server() -> Iterator[list[str]]:
    """No test reaches a mail server: a send that is not given a stand-in for the server
    of its own (`app.suggestions.mail.CONNECT`) reaches this one, and the test fails. It
    fails at once, past the sender's own handling of failures, and again at the end if
    something swallowed that."""
    from app.suggestions import mail

    reached: list[str] = []

    def refuse(host: str, port: int, timeout: float) -> mail.Connection:
        reached.append(host)
        pytest.fail("a test reached a mail server: give it a stand-in for the server")

    kept = mail.CONNECT
    mail.CONNECT = refuse
    yield reached
    mail.CONNECT = kept
    assert not reached, "a test reached a mail server"


@pytest.fixture
def mail_settings() -> Iterator[Callable[..., None]]:
    """Set suggestion mail settings for one test, by their environment names; the suite's
    own (none) come back after it."""
    with pytest.MonkeyPatch.context() as patch:

        def use(**values: str) -> None:
            for name, value in values.items():
                patch.setenv(name, value)
            get_settings.cache_clear()

        yield use
    get_settings.cache_clear()


_development_url = make_url(
    dotenv_values(Path(__file__).resolve().parents[2] / ".env").get("DATABASE_URL")
    or "postgresql://"
)
TEST_DATABASE = str(make_url(os.environ["DATABASE_URL"]).database)
SHARED_DATABASE = TEST_DATABASE.removesuffix(f"_{worker}") if worker else TEST_DATABASE
SEEDED_TEMPLATE = f"{SHARED_DATABASE}_seeded"
OWN_TEMPLATE = f"{TEST_DATABASE}_seeded"
TEMPLATE = pytest.StashKey[str]()
BUILT_TEMPLATE = pytest.StashKey[str]()
# The tests drop and recreate these, so none may be the development database (refused
# by name, whatever host the URLs give, since one server goes by several names) or one
# of the server's own, and PostgreSQL silently shortens a name past 63 bytes, which
# could make two of them one.
for _name in (SHARED_DATABASE, TEST_DATABASE, SEEDED_TEMPLATE, OWN_TEMPLATE):
    if len(_name.encode()) > 63:
        raise RuntimeError(f"{_name} is longer than PostgreSQL keeps a database name")
    if _name in {_development_url.database, "postgres", "template0", "template1"}:
        raise RuntimeError(f"the tests would replace {_name}, which they must not")


def _server() -> Engine:
    return create_engine(
        make_url(os.environ["DATABASE_URL"]).set(database="postgres"),
        isolation_level="AUTOCOMMIT",
        poolclass=NullPool,
    )


def _quoted(name: str) -> str:
    return _server().dialect.identifier_preparer.quote_identifier(name)


def _copy_database(source: str, target: str) -> None:
    """PostgreSQL copies a database only while nobody is connected to the source, and
    drops one only while nobody is connected to it: stray connections (an Alembic run
    keeps its pool) are ended first."""
    with _server().connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {_quoted(target)} WITH (FORCE)"))
        connection.execute(
            text(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity"
                " WHERE datname = :source AND pid <> pg_backend_pid()"
            ),
            {"source": source},
        )
        connection.execute(text(f"CREATE DATABASE {_quoted(target)} TEMPLATE {_quoted(source)}"))


def _drop_database(name: str) -> None:
    with _server().connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {_quoted(name)} WITH (FORCE)"))


def _seeded_dataset() -> Dataset:
    return generate(as_of=AS_OF, count=50)


def _build_seeded_template(config: pytest.Config, dataset: Dataset) -> None:
    config.stash[BUILT_TEMPLATE] = OWN_TEMPLATE
    if TEST_DATABASE != SHARED_DATABASE:
        _drop_database(TEST_DATABASE)
        with _server().connect() as connection:
            connection.execute(text(f"CREATE DATABASE {_quoted(TEST_DATABASE)}"))
    alembic = _alembic_config()
    command.downgrade(alembic, "base")
    command.upgrade(alembic, "head")
    engine = get_engine()
    # Without workers the first test that needs the database builds this. What the seed reaches
    # is no test's all the same (closer_look/found.py).
    with Session(engine) as session, pytest.MonkeyPatch.context() as environment:
        environment.delenv("PYTEST_CURRENT_TEST", raising=False)
        seed(session, dataset)
        session.commit()
    engine.dispose()
    _copy_database(TEST_DATABASE, OWN_TEMPLATE)


def _stands_on(started: float) -> datetime:
    """Where in WEEK a run stands that really starts at `started`: the same weekday and time of
    day in the office. TESTS_STAND_ON names another moment, in the office's time."""
    if named := os.environ.get("TESTS_STAND_ON"):
        return datetime.fromisoformat(named).replace(tzinfo=OFFICE)
    real = datetime.fromtimestamp(started, OFFICE)
    return real + (WEEK - (real.date() - timedelta(days=real.weekday())))


def pytest_configure(config: pytest.Config) -> None:
    # The workers start after the main process has seeded, so all count from its start. The
    # tool puts the process in the zone of the moment it gets. Given in UTC, where GitHub
    # stands, the office's day and UTC's differ in a test run as they do there.
    started = float(os.environ.setdefault("TESTS_STARTED", str(time.time())))
    moment = _stands_on(started).astimezone(UTC) + timedelta(seconds=time.time() - started)
    # What is loaded by now stays, and what the tests make is looked through for cycles less often.
    # In the processes of the tests alone: the app keeps Python's own setting.
    gc.collect()
    gc.freeze()
    gc.set_threshold(100_000, 50, 1000)
    time_machine.travel(moment, tick=True).start()
    # The closer look (closer_look/__init__.py) watches what every test asks for.
    sys.path.insert(0, str(Path(__file__).parent))
    config.pluginmanager.import_plugin("closer_look")
    # And each part of a divided run takes its own tests (parts.py).
    config.pluginmanager.import_plugin("parts")


@pytest.fixture
def stands_on() -> Callable[[float], datetime]:
    """A test cannot import this file: loading it again names the worker's database wrongly."""
    return _stands_on


def pytest_terminal_summary(terminalreporter: pytest.TerminalReporter, exitstatus: int) -> None:
    if exitstatus:
        day = datetime.now(OFFICE).strftime("%A, %B %-d, %Y")
        terminalreporter.write_line(f"These tests ran as if today were {day} (WEEK in {__file__}).")


def pytest_sessionstart(session: pytest.Session) -> None:
    """Under pytest-xdist the main process builds the template before the workers
    start, and each worker copies it."""
    config = session.config
    if config.pluginmanager.has_plugin("dsession") and not config.option.collectonly:
        _build_seeded_template(config, _seeded_dataset())


@pytest.hookimpl(optionalhook=True)
def pytest_configure_node(node: Any) -> None:
    """The seed stored its documents' files in the main process's store: each worker
    starts its own store from a copy of them."""
    node.workerinput["seeded_files"] = os.environ["LOCAL_STORAGE_DIR"]


def pytest_sessionfinish(session: pytest.Session) -> None:
    if built := session.config.stash.get(BUILT_TEMPLATE, None):
        _drop_database(built)
    shutil.rmtree(os.environ["LOCAL_STORAGE_DIR"], ignore_errors=True)


@pytest.fixture(scope="session")
def engine(request: pytest.FixtureRequest, dataset: Dataset) -> Iterator[Engine]:
    """The schema built by the real migrations and the seeded book, kept as a template
    that `restore_seeded_book` copies back in a fraction of a second. A worker whose
    main process did not build the template (it never loaded this file, as when pytest
    is pointed at the repository root) builds one of its own."""
    seeded_files = getattr(request.config, "workerinput", {}).get("seeded_files")
    engine = get_engine()
    try:
        if seeded_files is None:
            _build_seeded_template(request.config, dataset)
            request.config.stash[TEMPLATE] = OWN_TEMPLATE
        else:
            _copy_database(SEEDED_TEMPLATE, TEST_DATABASE)
            shutil.copytree(seeded_files, os.environ["LOCAL_STORAGE_DIR"], dirs_exist_ok=True)
            request.config.stash[TEMPLATE] = SEEDED_TEMPLATE
        yield engine
    finally:
        engine.dispose()
        if TEST_DATABASE != SHARED_DATABASE:
            _drop_database(TEST_DATABASE)


@pytest.fixture
def restore_seeded_book(request: pytest.FixtureRequest, engine: Engine) -> Callable[[], None]:
    """Put back the database as the session built it: the schema at head and the seeded
    book, with the same rows and ids. A test that walks the migrations calls it when
    done, so the tests after it see the seeded book. It first takes the schema down to
    base from whatever the test left, so every downgrade still runs over the rows the
    test wrote, as the rebuild it replaces did."""

    def restore() -> None:
        try:
            command.downgrade(_alembic_config(), "base")
        finally:
            engine.dispose()
            _copy_database(request.config.stash[TEMPLATE], TEST_DATABASE)

    return restore


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    with engine.connect() as connection:
        transaction = connection.begin()
        session = Session(
            bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
        )
        try:
            yield session
        finally:
            session.close()
            transaction.rollback()


class InlineScheduler:
    """Runs intake at once on the test's own session, instead of after the response."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def email(self, email_id: uuid.UUID) -> None:
        pipeline.process_email(self._db, self._db.get_one(InboundEmail, email_id))

    def document(self, document_id: uuid.UUID) -> None:
        pipeline.reread_document(self._db, self._db.get_one(Document, document_id))


@pytest.fixture
def api_dependencies(db: Session) -> Iterator[None]:
    def override() -> Iterator[Session]:
        yield db
        db.flush()

    app.dependency_overrides[get_db] = override
    app.dependency_overrides[get_scheduler] = lambda: InlineScheduler(db)
    try:
        yield
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def raw_client(api_dependencies: None) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def client(api_dependencies: None, db: Session) -> Iterator[TestClient]:
    """Act on the fixture's current submission unless the test supplies an older version.
    Tests of the wire protocol use raw_client to send exactly their own headers."""

    def add_version(request: httpx.Request) -> None:
        if (
            request.method not in {"POST", "PUT", "PATCH", "DELETE"}
            or VERSION_HEADER in request.headers
        ):
            return
        parts = request.url.path.strip("/").split("/")
        if (
            len(parts) < 3
            or parts[0] != "api"
            or parts[1] not in {"submissions", "facts", "documents"}
        ):
            return
        try:
            subject_id = uuid.UUID(parts[2])
        except ValueError:
            return
        lookup = select(Submission.version)
        if parts[1] == "submissions":
            lookup = lookup.where(Submission.id == subject_id)
        else:
            record = Fact if parts[1] == "facts" else Document
            lookup = lookup.join(record, record.submission_id == Submission.id).where(
                record.id == subject_id
            )
        version = db.scalar(lookup)
        if version is not None:
            request.headers[VERSION_HEADER] = str(version)

    with TestClient(app) as test_client:
        test_client.event_hooks["request"].append(add_version)
        yield test_client


def email(first_name: str) -> str:
    names = {
        "priya": "priya.venkataraman",
        "tobias": "tobias.ferreira",
        "halima": "halima.osei",
        "dexter": "dexter.lindgren",
        "constance": "constance.achterberg",
        "ignatius": "ignatius.bello",
        "rowan": "rowan.castellane",
        "margarethe": "margarethe.oyelaran",
        "silas": "silas.thorvaldsen",
        "wendeline": "wendeline.marchetti",
    }
    return f"{names[first_name]}@{EMAIL_DOMAIN}"


@pytest.fixture
def assign_to(db: Session) -> Callable[[Submission, str], None]:
    """Assign a submission to a seeded user by first name, as test setup: deciding on a
    submission is its assignee's (depth contract section 11)."""

    def _assign(submission: Submission, first_name: str) -> None:
        user = db.scalar(select(User).where(User.email == email(first_name)))
        assert user is not None
        submission.assigned_underwriter_id = user.id
        db.flush()

    return _assign


@pytest.fixture
def sign_in(client: TestClient) -> Callable[[str], dict[str, str]]:
    """Sign in as a seeded user by first name; returns the session header."""

    def _sign_in(first_name: str) -> dict[str, str]:
        response = client.post("/api/auth/dev-login", json={"email": email(first_name)})
        assert response.status_code == 200, response.text
        return {SESSION_HEADER: response.json()["access_token"]}

    return _sign_in


@pytest.fixture
def person(db: Session) -> Callable[[RoleKey], User]:
    """The first seeded user who holds a role, found in the test's session."""

    def _person(key: RoleKey) -> User:
        return next(u for u in db.scalars(select(User)) if key in u.role_keys)

    return _person


# -- intake ----------------------------------------------------------------------


@pytest.fixture(scope="session")
def inbox() -> Inbox:
    return Inbox(AS_OF)


@pytest.fixture
def use_model(inbox: Inbox, monkeypatch: pytest.MonkeyPatch) -> Callable[..., AnswerKeyModel]:
    """Install the answer-key stand-in as the language model, optionally tampered with."""

    def install(tamper: Tamper | None = None) -> AnswerKeyModel:
        model = AnswerKeyModel(inbox.dataset, inbox.emails + inbox.extra, tamper)
        monkeypatch.setattr(llm, "get_client", lambda: model)
        return model

    return install


@pytest.fixture
def model(use_model: Callable[..., AnswerKeyModel]) -> AnswerKeyModel:
    return use_model()


@pytest.fixture
def upload(client: TestClient, sign_in: Callable[[str], dict[str, str]]) -> Callable[..., dict]:  # type: ignore[type-arg]
    """Upload a rendered email as the underwriting assistant; returns the email as JSON."""

    def _upload(email: RenderedEmail, who: str = "dexter", expect: int = 201) -> dict:  # type: ignore[type-arg]
        response = client.post(
            "/api/intake/emails",
            headers=sign_in(who),
            files={"file": (email.filename, email.data, "message/rfc822")},
        )
        assert response.status_code == expect, response.text
        if expect != 201:
            return response.json()  # type: ignore[no-any-return]
        fresh = client.get(f"/api/intake/emails/{response.json()['id']}", headers=sign_in(who))
        return fresh.json()  # type: ignore[no-any-return]

    return _upload


# -- the underwriter agents ------------------------------------------------------------


@pytest.fixture
def agent_replay(db: Session, monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[..., Any]]:
    """Install the replay stand-in as the agents' platform (depth contract 17, A18): it
    replays a file of `evals/recordings/agent/`, answering each recorded tool call with
    the real tools, and a run is worked at once on the test's session, which is never
    open while the platform is awaited. No test reaches the platform."""
    from app.agent import work
    from app.ai_check import check
    from uw_evals.agent_replay import InlineCheck, ReplayRunner, Sessions

    sessions = Sessions(db)

    def install(recording: str, **options: Any) -> ReplayRunner:
        options.setdefault("on_platform", sessions.closed)
        runner = ReplayRunner(recording, **options)
        monkeypatch.setattr(work, "get_runner", lambda: runner)
        app.dependency_overrides[check.get_scheduler] = lambda: InlineCheck(sessions)
        return runner

    yield install
    app.dependency_overrides.pop(check.get_scheduler, None)


@pytest.fixture
def committed_client(restore_seeded_book: Callable[[], None]) -> Iterator[TestClient]:
    """Each request needs its own committed transaction for races between writers."""
    # A test before it that signed in as an installation does may have left its session here.
    app.dependency_overrides.pop(get_db, None)
    try:
        with TestClient(app) as requests:
            yield requests
    finally:
        restore_seeded_book()
