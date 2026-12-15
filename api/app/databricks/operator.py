"""Maintenance commands, distributed separately from the Apps source directory."""

from uuid import UUID

from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, select, text
from sqlalchemy.orm import Session

from app import activity
from app.auth.roles import ROLES
from app.databricks.config import Principal
from app.databricks.database import COLUMNS, MAINTENANCE, engine, grants, installed
from app.databricks.volume import Volume
from app.databricks.workspace import Workspace
from app.enums import ActorType, RoleKey
from app.installation.base import Email, Record, Refused
from app.installation.release import add_account, config_for_release, schema_state
from app.models import AgentSettings, Organisation, Role, TickSettings, User


class Account(Record):
    user: Principal
    email: Email
    role: RoleKey


def account(sql: Connection, ws: Workspace, person: Account, *, revoke: bool) -> None:
    org = ws.target.organisation
    subject = f"databricks:{ws.target.workspace}:{person.user}"
    with Session(sql) as db:
        found = db.scalars(
            select(User).where(
                User.organisation_id == org,
                (User.external_subject == subject) | (User.email == person.email),
            )
        ).all()
        if revoke:
            if (
                len(found) != 1
                or found[0].external_subject != subject
                or found[0].email != person.email
                or found[0].role_keys != {person.role}
                or not found[0].is_active
            ):
                raise Refused("Check the active user ID, address and role.")
            user = found[0]
            user.is_active = False
        else:
            if found:
                raise Refused("Account already exists. No identity or grants were changed.")
            role = db.scalars(
                select(Role).where(Role.organisation_id == org, Role.key == person.role)
            ).one()
            user = add_account(db, role, person.email, subject)
        activity.record(
            db,
            organisation_id=org,
            action="installation.revoked" if revoke else "installation.enrolled",
            subject_type="user",
            subject_id=user.id,
            actor_type=ActorType.SYSTEM,
            actor_label=str(ws.principal),
            summary="Disabled a workspace account." if revoke else "Enrolled a workspace account.",
            details={"role": person.role.value, "approved_by": ws.approval["owners"]},
        )
        db.commit()


def initialise(sql: Connection, ws: Workspace) -> None:
    org = ws.target.organisation
    with Session(sql) as db:
        db.add(Organisation(id=org, slug="installed", name="Workbench"))
        db.flush()
        db.add(AgentSettings(organisation_id=org, web_enabled=False))
        db.add(TickSettings(organisation_id=org, standing_and_follow_ups=False))
        for key, name, description in ROLES:
            db.add(Role(organisation_id=org, key=key, name=name, description=description))
        activity.record(
            db,
            organisation_id=org,
            action="installation.initialised",
            subject_type="organisation",
            subject_id=org,
            actor_type=ActorType.SYSTEM,
            actor_label=str(ws.principal),
            summary="Set up the organisation without accounts.",
        )
        db.commit()


def grant(sql: Connection, role: UUID, *, job: bool = False) -> None:
    quote = sql.dialect.identifier_preparer.quote_identifier
    for name, rights in sorted(grants(job=job).items()):
        if not rights:
            continue
        if name == "inbound_email" and not job:
            sql.exec_driver_sql(f"REVOKE UPDATE ON public.inbound_email FROM {quote(str(role))}")
        permissions = sorted(rights)
        if not job and name in COLUMNS:
            permissions.append("UPDATE (" + ", ".join(map(quote, sorted(COLUMNS[name]))) + ")")
        sql.exec_driver_sql(
            f"GRANT {', '.join(permissions)} ON public.{quote(name)} TO {quote(str(role))}"
        )


def maintain(ws: Workspace, action: str, person: Account | None = None) -> str:
    t = ws.target
    if ws.principal != t.migrator:
        raise Refused("Use the migration principal.")
    config = config_for_release()
    head = ScriptDirectory.from_config(config).get_current_head()
    docs = Volume(ws)
    with engine(ws, dedicated=True).begin() as sql:
        if not sql.scalar(text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": MAINTENANCE}):
            raise Refused("Drain app servers and jobs before maintenance.")
        revision = schema_state(sql, t.organisation, config)
        status = docs.state()
        if (revision and status == "empty") or (not revision and status == "complete"):
            raise Refused("Check the paired restore before continuing.")
        if (
            revision
            and status == "pending"
            and sql.scalar(select(User.id).where(User.organisation_id == t.organisation).limit(1))
        ):
            raise Refused("Incomplete markers on a used installation. Recover both stores.")
        if action == "check":
            if not revision:
                return "Ready for initial installation."
            if revision != head:
                return "Upgrade required."
            installed(sql, ws)
            return "Pair checked." if status == "complete" else "Finish initial installation."
        if action in ("enrol", "revoke") and person:
            if status != "complete":
                raise Refused("Complete the installation first.")
            installed(sql, ws)
            account(sql, ws, person, revoke=action == "revoke")
            return "Account change recorded."
        if action != "install" or person:
            raise Refused("Unknown installation command.")
        if status == "empty":
            docs.reserve()
        if revision != head:
            config.attributes["connection"] = sql
            command.upgrade(config, "head")
            if not revision:
                initialise(sql, ws)
        grant(sql, t.runtime)
        if t.job:
            grant(sql, t.job, job=True)
        installed(sql, ws)
    if status != "complete":
        docs.finish()
    return "Installation checked. Remove migration access before startup."
