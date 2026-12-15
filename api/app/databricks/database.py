"""Direct Lakebase sessions. The server lease must never reconnect."""

import os
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID

import psycopg
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, Engine, create_engine, event, select, text
from sqlalchemy.pool import NullPool

from app.config import get_settings
from app.databricks.workspace import Workspace
from app.installation.base import Refused
from app.installation.release import config_for_release, schema_state
from app.models import AgentSettings, Base, InboundEmail, TickSettings

MAINTENANCE = 582916345825
SERVER = 582916345826
READ_ONLY = {
    "app_user",
    "user_role",
    "role",
    "authority_limit",
    "organisation",
    "alembic_version",
    "tick_run",
}
COLUMNS = {
    "app_user": {"theme", "updated_at"},
    "activity_event": {"summary", "details", "submission_id"},
    "inbound_email": set(InboundEmail.__table__.columns.keys()) - {"retention_hold"},
    "erasure": {"attempts", "target", "completed_at"},
}


def connection_options(ws: Workspace) -> dict[str, Any]:
    t = ws.target
    endpoint = ws.request("GET", "/api/2.0/postgres/" + t.endpoint).raise_for_status().json()
    if endpoint["name"] != t.endpoint or endpoint["status"]["hosts"]["host"] != t.pg_host:
        raise Refused("Lakebase endpoint mismatch.")
    result = ws.request("POST", "/api/2.0/postgres/credentials", json={"endpoint": t.endpoint})
    secret = result.raise_for_status().json()["token"]
    if not isinstance(secret, str) or not secret.strip():
        raise Refused("No Lakebase credential.")
    return {
        "host": t.pg_host,
        "port": 5432,
        "dbname": t.database,
        "user": str(ws.principal),
        "password": secret,
        "sslmode": "verify-full",
        "sslrootcert": "system",
        "gssencmode": "disable",
        "connect_timeout": 8,
        "keepalives_idle": 10,
        "keepalives_interval": 3,
        "keepalives_count": 3,
        "tcp_user_timeout": 15000,
        "options": "-csearch_path=public,pg_temp",
    }


def limited(sql: Connection, role: UUID) -> None:
    if (
        sql.scalar(
            text("""
        SELECT rolcanlogin AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication
          OR rolbypassrls OR has_database_privilege(oid,current_database(),'CREATE')
          OR EXISTS (SELECT FROM pg_namespace n
              WHERE has_schema_privilege(pg_roles.oid,n.oid,'CREATE'))
          OR EXISTS (SELECT FROM pg_auth_members WHERE member=pg_roles.oid)
          OR EXISTS (SELECT FROM pg_class WHERE relowner=pg_roles.oid AND relpersistence!='t'))
          AND has_database_privilege(oid,current_database(),'CONNECT')
          AND has_schema_privilege(oid,'public','USAGE')
        FROM pg_roles WHERE rolname=:role
    """),
            {"role": str(role)},
        )
        is not True
    ):
        raise Refused("Check CONNECT, schema USAGE, memberships, ownership and CREATE grants.")


def identity(sql: Connection, ws: Workspace) -> None:
    role, database, schema, version, extension = sql.execute(
        text("""
        SELECT current_user,current_database(),current_schema(),
            current_setting('server_version_num')::int,
            (SELECT extversion FROM pg_extension WHERE extname='postgis'
             AND extnamespace='public'::regnamespace) WHERE session_user=current_user
    """)
    ).one()
    if (role, database, schema) != (str(ws.principal), ws.target.database, "public"):
        raise Refused("Wrong database or login.")
    if version < 160000 or not extension or int(extension.split(".")[0]) < 3:
        raise Refused("Require PostgreSQL 16+ and PostGIS 3+ in public.")
    limited(sql, ws.target.runtime)
    if ws.target.job and ws.principal != ws.target.runtime:
        limited(sql, ws.target.job)
    if ws.principal == ws.target.migrator:
        if not sql.scalar(text("SELECT has_schema_privilege('public','CREATE')")):
            raise Refused("The migration principal needs CREATE on public.")
    elif ws.principal not in (ws.target.runtime, ws.target.job):
        raise Refused("Unexpected Lakebase login.")


def engine(ws: Workspace, *, dedicated: bool = False) -> Engine:
    if any(
        key.startswith("PG")
        and key not in {"PGAPPNAME", "PGDATABASE", "PGHOST", "PGPORT", "PGUSER", "PGSSLMODE"}
        for key in os.environ
    ):
        raise Refused("Remove unrecognised libpq overrides.")
    pool: dict[str, Any] = (
        {"poolclass": NullPool}
        if dedicated
        else {
            "pool_size": get_settings().db_pool_size,
            "max_overflow": get_settings().db_max_overflow,
            "pool_pre_ping": True,
            "pool_recycle": 2700,
        }
    )
    db = create_engine(
        "postgresql+psycopg://",
        creator=lambda: psycopg.connect(**connection_options(ws)),
        hide_parameters=True,
        **pool,
    )

    @event.listens_for(db, "engine_connect")
    def verify(sql: Connection) -> None:
        identity(sql, ws)
        sql.rollback()

    return db


JOB_READ = {
    "agent_settings",
    "alembic_version",
    "organisation",
    "tick_settings",
    "app_user",
    "role",
    "user_role",
    "authority_limit",
    "event",
    "submission",
    "insured",
    "broker",
    "producer",
    "config_version",
    "approval",
    "brief",
    "tick_run",
}


def grants(*, job: bool = False) -> dict[str, set[str]]:
    rights = {}
    for name in set(Base.metadata.tables) | {"alembic_version"}:
        if job:
            rights[name] = {"SELECT"} if name in JOB_READ else set()
            if name in ("tick_run", "brief"):
                rights[name].add("INSERT")
            if name == "brief":
                rights[name].add("UPDATE")
            continue
        allowed = {"SELECT"}
        if name not in READ_ONLY:
            allowed.add("INSERT")
            if name not in {"activity_event", "event", "erasure"}:
                allowed.update(("UPDATE", "DELETE"))
        if name == "inbound_email":
            allowed.discard("UPDATE")
        rights[name] = allowed
    return rights


def check_grants(sql: Connection, role: UUID, *, job: bool = False) -> None:
    expected = grants(job=job)
    rows = sql.execute(
        text("""
        SELECT c.relname,p,
            has_table_privilege(:role,c.oid,p),
            has_table_privilege(:role,c.oid,p || ' WITH GRANT OPTION')
        FROM pg_class c CROSS JOIN unnest(ARRAY['SELECT','INSERT','UPDATE','DELETE',
            'TRUNCATE','TRIGGER','REFERENCES']) p
        WHERE relnamespace='public'::regnamespace AND relname=ANY(:names)
    """),
        {"role": str(role), "names": list(expected)},
    )
    for name, right, allowed, grantable in rows:
        if grantable or allowed != (right in expected[name]):
            raise Refused("Unexpected table permissions. Check the operator grants.")
    columns = sql.execute(
        text("""
        SELECT c.relname,a.attname,p,has_column_privilege(:role,c.oid,a.attnum,p),
            has_column_privilege(:role,c.oid,a.attnum,p || ' WITH GRANT OPTION')
        FROM pg_class c JOIN pg_attribute a ON a.attrelid=c.oid
        CROSS JOIN unnest(ARRAY['SELECT','INSERT','UPDATE','REFERENCES']) p
        WHERE relnamespace='public'::regnamespace AND relname=ANY(:names)
            AND a.attnum>0 AND NOT a.attisdropped
    """),
        {"role": str(role), "names": list(expected)},
    )
    for name, column, right, allowed, grantable in columns:
        specific = not job and right == "UPDATE" and column in COLUMNS.get(name, set())
        if grantable or allowed != (specific or right in expected[name]):
            raise Refused("Unexpected column permissions.")


def installed(sql: Connection, ws: Workspace) -> None:
    config = config_for_release()
    org = ws.target.organisation
    if schema_state(sql, org, config) != ScriptDirectory.from_config(config).get_current_head():
        raise Refused("Install the packaged revision first.")
    if (
        sql.scalar(select(AgentSettings.web_enabled).where(AgentSettings.organisation_id == org))
        is not False
    ):
        raise Refused("The installed agent requires web search off.")
    if (
        sql.scalar(
            text("""
        SELECT count(*) FROM pg_trigger WHERE tgenabled IN ('O','A') AND
        ((tgrelid='activity_event'::regclass AND tgname IN
            ('activity_event_no_update_delete','activity_event_no_truncate','check_email_redaction'))
        OR (tgrelid='event'::regclass AND tgname IN ('event_no_update_delete','event_no_truncate')))
    """)
        )
        != 5
    ):
        raise Refused("Check audit protections.")
    if (
        sql.scalar(
            select(TickSettings.standing_and_follow_ups).where(TickSettings.organisation_id == org)
        )
        is not False
    ):
        raise Refused("Disable file status and follow-ups before startup.")
    check_grants(sql, ws.target.runtime)
    if ws.target.job and ws.principal != ws.target.runtime:
        check_grants(sql, ws.target.job, job=True)


def _watch(sql: Connection, pid: int, stop: threading.Event) -> None:
    while not stop.wait(5):
        deadline = threading.Timer(20, os._exit, args=[70])
        deadline.daemon = True
        deadline.start()
        try:
            # Leave a transaction open during the probe only. A failed connection
            # must terminate this process, even if a replacement login would work.
            with sql.begin():
                if (
                    sql.scalar(
                        text("""
                    SELECT count(*) FROM pg_locks WHERE pid=pg_backend_pid() AND pid=:pid
                    AND locktype='advisory' AND granted AND objsubid=1 AND
                    ((classid::bigint<<32)+objid::bigint) IN (:first,:second)
                """),
                        {"pid": pid, "first": MAINTENANCE, "second": SERVER},
                    )
                    != 2
                ):
                    os._exit(70)
        except Exception:
            os._exit(70)
        finally:
            deadline.cancel()


@contextmanager
def lease(ws: Workspace) -> Iterator[None]:
    with engine(ws, dedicated=True).connect() as sql:
        with sql.begin():
            if not sql.scalar(
                text("SELECT pg_try_advisory_lock_shared(:key)"), {"key": MAINTENANCE}
            ) or not sql.scalar(text("SELECT pg_try_advisory_lock(:key)"), {"key": SERVER}):
                raise Refused("Another server or maintenance session is active.")
            installed(sql, ws)
            pid = sql.scalar(text("SELECT pg_backend_pid()"))
        stop = threading.Event()
        watch = threading.Thread(target=_watch, args=(sql, pid, stop), daemon=True)
        watch.start()
        try:
            yield
        finally:
            stop.set()
            watch.join()
