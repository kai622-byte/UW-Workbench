"""The Apps boundary, without a workspace or a live credential."""

from datetime import UTC, date, datetime, time, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx
import pytest
from app.config import get_settings
from app.databricks.config import Target
from app.databricks.job import due
from app.databricks.server import Ingress
from app.databricks.workspace import Workspace
from app.installation.profile import Refused
from app.main import app
from app.models import User
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

ORIGIN = "https://work-123.1.azure.databricksapps.com"
HOST = "https://adb-123.1.azuredatabricks.net"
USER = "X-Forwarded-Access-Token"


def target() -> Target:
    return Target(
        organisation=uuid4(),
        workspace="123",
        host=HOST,
        app="work",
        origin=ORIGIN,
        database="work",
        endpoint="projects/demo/branches/main/endpoints/primary",
        pg_host="ep-demo.database.azuredatabricks.net",
        volume_id=uuid4(),
        volume="/Volumes/main/demo/originals",
        runtime=uuid4(),
        migrator=uuid4(),
    )


def test_local_receipt_across_clock_changes(capsys: pytest.CaptureFixture[str]) -> None:
    zone = ZoneInfo("America/New_York")
    spring = datetime(2026, 3, 8, 3, tzinfo=zone)
    assert not due(spring.replace(hour=1), 2, None)
    assert due(spring, 2, date(2026, 3, 6))
    assert capsys.readouterr().out == '{"event":"missed_brief_day"}\n'
    autumn = datetime(2026, 11, 1, 1, tzinfo=zone)
    assert due(autumn, 1, date(2026, 10, 31))
    assert not due(autumn.replace(fold=1), 1, autumn.date())
    with pytest.raises(Refused, match="clock"):
        due(spring, 1, autumn.date())


@pytest.mark.parametrize("offset", [4, 5, 6], ids=["friday", "saturday", "sunday"])
def test_brief_job_checks_daily_recipients_and_replays(
    db: Session, monkeypatch: pytest.MonkeyPatch, monday: date, offset: int
) -> None:
    from contextlib import nullcontext
    from unittest.mock import Mock

    from app.databricks import custody, job
    from app.enums import TickStatus
    from app.models import Brief, Organisation, TickRun, TickSettings

    org = db.scalars(select(Organisation)).one()
    principal = uuid4()
    profile = target().model_copy(update={"organisation": org.id, "job": principal})
    ws = Workspace(profile, principal, "fake", httpx.MockTransport(lambda _: pytest.fail()))
    settings = db.scalars(select(TickSettings).where(TickSettings.organisation_id == org.id)).one()
    settings.standing_and_follow_ups = False
    # An older Sunday run wrote no briefs. A consistent receipt remains final.
    day = monday - timedelta(days=1)
    db.add(
        TickRun(
            organisation_id=org.id,
            as_of=day,
            status=TickStatus.DONE,
            jobs={"write_briefs": {"briefs": 0, "items": 0, "not_a_working_day": 1}},
        )
    )
    db.flush()

    # Use the test transaction for the dedicated job connection and stand in for
    # the installation and custody services. The locks and receipts are real.
    local = Mock()
    local.begin.return_value = nullcontext(db.connection())
    monkeypatch.setattr(job, "engine", lambda *args, **kwargs: local)
    monkeypatch.setattr(job, "installed", Mock())
    monkeypatch.setattr(custody, "check", Mock())
    now = Mock()
    now.now.side_effect = lambda zone: datetime.combine(day, time(12), UTC).astimezone(zone)
    monkeypatch.setattr(job, "datetime", now)
    assert job.run(ws) == "No brief due."
    assert db.scalar(select(Brief).where(Brief.for_date == day)) is None

    day = monday + timedelta(days=offset)
    with monkeypatch.context() as patch:
        patch.setattr(job, "write_briefs", Mock(return_value={"briefs": 0, "items": 0}))
        with pytest.raises(Refused, match="recipient count changed"):
            job.run(ws)
        assert db.scalar(select(TickRun).where(TickRun.as_of == day)) is None

    assert job.run(ws) == "Brief job recorded."
    assert job.run(ws) == "No brief due."
    receipt = db.scalars(select(TickRun).where(TickRun.as_of == day)).one()
    people = set(db.scalars(select(User.id).where(User.is_active)))
    written = db.scalars(select(Brief).where(Brief.for_date == day)).all()
    assert {b.user_id for b in written} == people
    assert all(not b.standing for b in written)
    assert receipt.jobs["write_briefs"]["briefs"] == len(people)
    receipt.jobs = {"write_briefs": {"briefs": len(people) - 1}}
    db.flush()
    with pytest.raises(Refused, match="inconsistent scheduled receipts"):
        job.run(ws)


def test_bindings() -> None:
    t = target()
    env = {
        "DATABRICKS_APP_NAME": "work",
        "DATABRICKS_APP_URL": ORIGIN,
        "DATABRICKS_HOST": HOST,
        "DATABRICKS_WORKSPACE_ID": "123",
        "DATABRICKS_APP_PORT": "8000",
        "DATABRICKS_CLIENT_ID": str(t.runtime),
        "UW_VOLUME": t.volume,
        "UW_ENDPOINT": t.endpoint,
        "PGHOST": t.pg_host,
        "PGPORT": "5432",
        "PGUSER": str(t.runtime),
        "PGDATABASE": "work",
    }
    assert t.check_app(env) == 8000
    for name in env:
        with pytest.raises(Refused):
            t.check_app({**env, name: "other"})
    with pytest.raises(Refused):
        t.check_app({**env, "UW_MODEL": "unapproved"})


def test_current_person(client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    def respond(req: httpx.Request) -> httpx.Response:
        assert str(req.url) == HOST + "/api/2.0/preview/scim/v2/Me"
        token = req.headers["Authorization"].split()[1]
        if token == "bad":
            return httpx.Response(302, headers={"Location": "https://not-approved.example"})
        return httpx.Response(
            200,
            json={
                "id": token,
                "active": token != "789",
                "userName": "example@carrier.example",
                "schemas": ["urn:ietf:params:scim:schemas:core:2.0:User"],
            },
        )

    user = db.scalars(select(User).where(User.name == "Priya Venkataraman")).one()
    user.external_subject = "databricks:123:456"
    db.flush()
    monkeypatch.setattr(get_settings(), "auth_mode", "databricks")
    monkeypatch.setattr(get_settings(), "installed_org", str(user.organisation_id))
    t = target()
    ws = Workspace(t, t.runtime, "fake", httpx.MockTransport(respond))
    browser = TestClient(
        Ingress(app, ws),
        base_url=ORIGIN,
        headers={"X-Forwarded-Host": ORIGIN[8:], "Origin": ORIGIN},
    )
    path = "/api/auth/session"
    assert browser.post(path, headers={USER: "456"}).status_code == 503
    # This unit isolates caller identity from the separately exercised launch lease.
    monkeypatch.setattr("app.databricks.server.authorized", lambda received: received is ws)
    for token in ("", "bad", "789", "457"):
        assert (
            browser.post(path, headers={USER: token, "X-Forwarded-User": "456"}).status_code == 401
        )
    assert browser.post(path, headers=[(USER, "456"), (USER, "456")]).status_code == 401
    assert (
        browser.post(path, headers={USER: "456", "Origin": "https://outside.example"}).status_code
        == 403
    )
    headers = {USER: "456"}
    result = browser.post(path, headers=headers)
    assert result.status_code == 200
    headers["X-Workbench-Session"] = result.json()["access_token"]
    assert browser.get("/api/me", headers=headers).json()["id"] == str(user.id)
    assert browser.get("/api/me", headers={**headers, USER: "457"}).status_code == 401
    for suffix in ("deliveries", "senders", "senders/123/key"):
        assert browser.post("/api/ingestion/" + suffix, headers=headers).status_code == 404
    assert browser.post("/api/auth/logout", headers=headers).status_code == 204
    assert browser.get("/api/me", headers=headers).status_code == 401
    headers["X-Workbench-Session"] = browser.post(path, headers={USER: "456"}).json()[
        "access_token"
    ]
    user.is_active = False
    db.flush()
    assert browser.get("/api/me", headers=headers).status_code == 401


def test_volume_confines_originals_and_deletes_only_one_email() -> None:
    from app.databricks.volume import Volume

    t = target()
    folder = f"{t.organisation}/emails/{uuid4()}/"
    files: dict[str, bytes] = {}
    registered = str(t.volume_id)
    retained = False

    def respond(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/oidc/v1/token":
            return httpx.Response(200, json={"access_token": "service", "expires_in": 3600})
        assert req.headers["authorization"] == "Bearer service"
        if req.url.path == "/api/2.1/unity-catalog/volumes/main.demo.originals":
            return httpx.Response(
                200, json={"full_name": "main.demo.originals", "volume_id": registered}
            )
        prefix = "/api/2.0/fs/"
        path = req.url.path.removeprefix(prefix)
        if path.startswith("directories"):
            if req.method == "GET":
                offset = int(req.url.params.get("page_token", "0"))
                names = sorted(k for k in files if k.startswith(folder))
                data: dict[str, object] = {
                    "contents": [
                        {
                            "name": k.split("/")[-1],
                            "is_directory": False,
                            "path": t.volume + "/" + k,
                        }
                        for k in names[offset : offset + 1]
                    ]
                }
                if len(names) > offset + 1:
                    data["next_page_token"] = str(offset + 1)
                return httpx.Response(200, json=data)
            return httpx.Response(204)
        assert path.startswith("files" + t.volume + "/")
        key = path.removeprefix("files" + t.volume + "/")
        if req.method == "PUT":
            assert req.url.params["overwrite"] == "false"
            assert req.headers["content-type"] == "application/octet-stream"
            if key in files:
                return httpx.Response(409)
            files[key] = req.content
            return httpx.Response(204)
        if key not in files:
            return httpx.Response(404)
        if req.method == "DELETE":
            if not retained:
                del files[key]
            return httpx.Response(204)
        return httpx.Response(200, content=files[key])

    store = Volume(Workspace(t, t.runtime, "fake", httpx.MockTransport(respond)))
    store.put(folder + "a", b"one", "text/plain")
    store.put(folder + "a", b"one", "text/plain")
    with pytest.raises(Refused):
        store.put(folder + "a", b"two", "text/plain")
    assert store.get(folder + "a") == b"one"
    for bad in ("../x", "%2e%2e", "/x", "a?b", "a#b", "a\\b"):
        with pytest.raises(Refused):
            store.get(folder + bad)
    with pytest.raises(Refused):
        store.get(f"{uuid4()}/emails/x")
    with pytest.raises(Refused):
        store.delete_prefix(str(t.organisation) + "/")
    store.put(folder + "b", b"two", "text/plain")
    other = f"{t.organisation}/emails/{uuid4()}/c"
    store.put(other, b"three", "text/plain")
    retained = True
    with pytest.raises(Refused, match="verify removal"):
        store.delete_prefix(folder)
    retained = False
    store.delete_prefix(folder)
    store.delete(folder + "a")
    assert files == {other: b"three"}
    registered = str(uuid4())
    with pytest.raises(Refused):
        store.put(folder + "new", b"private", "text/plain")
    with pytest.raises(Refused):
        store.delete(other)
    assert files == {other: b"three"}


def test_lakebase_reconnect_verifies_destination_and_renews_password() -> None:
    from app.databricks.database import connection_options

    t = target()
    issued = []
    host = t.pg_host

    def respond(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/oidc/v1/token":
            return httpx.Response(200, json={"access_token": "service", "expires_in": 3600})
        if req.method == "GET":
            assert req.url.path == "/api/2.0/postgres/" + t.endpoint
            return httpx.Response(
                200, json={"name": t.endpoint, "status": {"hosts": {"host": host}}}
            )
        assert req.url.path == "/api/2.0/postgres/credentials"
        issued.append(str(uuid4()))
        return httpx.Response(200, json={"token": issued[-1]})

    ws = Workspace(t, t.runtime, "fake", httpx.MockTransport(respond))
    first = connection_options(ws)
    assert first["sslmode"] == "verify-full" and first["sslrootcert"] == "system"
    assert (
        first["user"] == str(t.runtime) and first["password"] != connection_options(ws)["password"]
    )
    host = "ep-wrong.databricks.com"
    with pytest.raises(Refused):
        connection_options(ws)
    assert len(issued) == 2


def test_optional_services_require_approval(monkeypatch: pytest.MonkeyPatch) -> None:
    from app import llm
    from app.databricks import job, workspace
    from app.databricks.serving import runner
    from pydantic import ValidationError

    t = target()

    def reject(req: httpx.Request) -> httpx.Response:
        pytest.fail("Unconfigured services must not contact a workspace")

    ws = Workspace(t, t.runtime, "fake", httpx.MockTransport(reject))
    monkeypatch.setattr(workspace, "_workspace", ws)
    with pytest.raises(llm.ModelUnavailable):
        runner(ws)
    with pytest.raises(Refused):
        job.run(ws)
    with pytest.raises(ValidationError):
        Target.model_validate({**t.model_dump(), "job": t.runtime})
    with pytest.raises(ValidationError):
        Target.model_validate({**t.model_dump(), "ai": {"name": "anything"}})


def test_replay_of_absent_mail_requires_exact_objects(db: Session) -> None:
    import hashlib
    from types import SimpleNamespace
    from typing import Any

    from app.databricks import operator
    from app.installation.recovery import ReplayInventory
    from app.models import Erasure
    from app.storage import email_prefix

    actor = db.scalars(select(User)).first()
    assert actor
    org, identifier = actor.organisation_id, uuid4()
    prefix = email_prefix(org, identifier)
    message, attachment = prefix + "message.eml", prefix + "01-schedule.txt"
    record = f"{org}/agent-runs/{uuid4()}/events.json"

    def pin(value: str) -> str:
        return hashlib.sha256(value.encode()).hexdigest()

    ws: Any = SimpleNamespace(target=SimpleNamespace(organisation=org))
    change = {
        "kind": "remove",
        "actor": str(actor.id),
        "uploader": str(actor.id),
        "target": str(identifier),
        "digest": pin("email"),
        "objects": {
            pin(message): pin("email"),
            pin(attachment): pin("sheet"),
            pin(record): pin("transcript"),
        },
    }
    for invalid in (None, {}, {pin(message): pin("changed")}, {"broken": pin("email")}):
        with pytest.raises(Refused):
            operator.apply_change(
                db, ws, {**change, "objects": invalid}, inventory=ReplayInventory()
            )
    replay = ReplayInventory()
    replay.remnants[pin(record)] = (record, pin("changed"))
    with pytest.raises(Refused):
        operator.apply_change(db, ws, change, inventory=replay)
    replay.live.add(pin(attachment))
    replay.remnants.clear()
    with pytest.raises(Refused):
        operator.apply_change(db, ws, change, inventory=replay)
    replay.live.clear()
    remnants = {
        pin(record): (record, pin("transcript")),
        pin(attachment): (attachment, pin("sheet")),
    }
    replay.remnants = remnants
    operator.apply_change(db, ws, change, inventory=replay)
    assert not remnants
    rows = db.scalars(select(Erasure).where(Erasure.email_id == identifier)).all()
    assert len(rows) == 4
    assert {r.target for r in rows if not r.completed_at} == {record, attachment}
    assert {r.fingerprint for r in rows if r.completed_at} == {pin(prefix), pin(message)}
    with pytest.raises(Refused):
        operator.apply_change(db, ws, change, inventory=replay)
