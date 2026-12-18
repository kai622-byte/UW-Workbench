"""Claim a dedicated pair once. A missing half is a restore, never an empty book."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Literal
from uuid import UUID

from alembic import command
from alembic.script import ScriptDirectory
from azure.storage.blob import ContainerClient
from sqlalchemy import Connection, create_engine, select, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app import activity, storage
from app.auth.roles import ROLES
from app.enums import ActorType, RoleKey
from app.installation.profile import Email, Profile, Record, Refused
from app.installation.release import add_account, config_for_release, schema_state
from app.installation.wizard import write_private
from app.models import AgentSettings, Base, Organisation, Role, TickSettings, User

IDENTITY = "installation.id"
COMPLETE = "installation.complete"
Status = Literal["empty", "pending", "complete"]


class Documents:
    def __init__(self, root: Path, profile: Profile, container: ContainerClient | None):
        if bool(profile.customer) != (container is not None):
            raise Refused("Storage does not match this profile.")
        self.path = root / "originals"
        self.container = container
        self.identity = str(profile.organisation)

    def _matches(self, key: str) -> bool:
        if self.container is not None:
            blob = self.container.get_blob_client(key)
            if not blob.exists():
                return False
            data = blob.download_blob(offset=0, length=37).readall()
        else:
            path = self.path / key
            if path.is_symlink():
                raise Refused("Unexpected link in source files.")
            if not path.exists():
                return False
            with path.open("rb") as f:
                data = f.read(37)
        if data != self.identity.encode():
            raise Refused("Source files belong to another installation.")
        return True

    def status(self) -> Status:
        if self.container is not None:
            if self.container.get_container_properties().public_access:
                raise Refused("Use a private Blob container.")
        elif self.path.is_symlink():
            raise Refused("Use a local directory for rehearsal files.")
        claimed = self._matches(IDENTITY)
        if claimed and self._matches(COMPLETE):
            return "complete"
        if self.container is not None:
            names = iter(self.container.list_blob_names())
        else:
            names = (p.name for p in self.path.iterdir()) if self.path.exists() else iter(())
        if any(name != IDENTITY or not claimed for name in names):
            raise Refused("Unrecognised or incomplete source store. Check the paired backup.")
        return "pending" if claimed else "empty"

    def files(self) -> set[str]:
        if self.container is not None:
            files = set(self.container.list_blob_names())
        else:
            files = set()
            for path in self.path.rglob("*"):
                if path.is_symlink() or not (path.is_dir() or path.is_file()):
                    raise Refused("Unexpected entry in source files.")
                if path.is_file():
                    files.add(path.relative_to(self.path).as_posix())
        return files - {IDENTITY, COMPLETE}

    def _write(self, key: str) -> None:
        if self.container is not None:
            self.container.upload_blob(key, self.identity.encode(), overwrite=False)
        else:
            self.path.mkdir(mode=0o700, exist_ok=True)
            write_private(self.path / key, self.identity)

    def claim(self) -> None:
        self._write(IDENTITY)

    def finish(self) -> None:
        self._write(COMPLETE)


def check_pair(status: Status, *, populated: bool) -> None:
    if (populated and status == "empty") or (not populated and status == "complete"):
        raise Refused("One store is missing. Restore records and originals together.")


class Mapping(Record):
    object_id: UUID
    email: Email
    role: RoleKey


def enrol(db: Session, profile: Profile, person: Mapping) -> None:
    if not profile.customer or not person.object_id.int:
        raise Refused("Enrolment requires a customer profile and Entra user object ID.")
    org = profile.organisation
    subject = f"{profile.customer.tenant}:{person.object_id}"
    if db.scalar(
        select(User.id).where(
            User.organisation_id == org,
            (User.email == person.email) | (User.external_subject == subject),
        )
    ):
        raise Refused("Account already exists. No roles or addresses were changed.")
    role = db.scalars(
        select(Role).where(Role.organisation_id == org, Role.key == person.role)
    ).one()
    user = add_account(db, role, person.email, subject)
    activity.record(
        db,
        organisation_id=org,
        action="installation.enrolled",
        subject_type="user",
        subject_id=user.id,
        actor_type=ActorType.SYSTEM,
        actor_label="Installer",
        summary="Added a gateway account.",
        details={"role": person.role.value},
    )


def revoke(db: Session, profile: Profile, person: Mapping) -> None:
    if not profile.customer:
        raise Refused("A gateway account is required.")
    user = db.scalar(
        select(User)
        .where(
            User.organisation_id == profile.organisation,
            User.is_active,
            User.external_subject == f"{profile.customer.tenant}:{person.object_id}",
            User.email == person.email,
        )
        .with_for_update(of=User)
    )
    if user is None or user.role_keys != {person.role}:
        raise Refused("Check the current person and role.")
    user.is_active = False
    activity.record(
        db,
        organisation_id=profile.organisation,
        action="installation.revoked",
        subject_type="user",
        subject_id=user.id,
        actor_type=ActorType.SYSTEM,
        actor_label="Installer",
        summary="Disabled a gateway account.",
        details={"role": person.role.value},
    )


def bootstrap(sql: Connection, profile: Profile) -> None:
    org = profile.organisation
    customer = profile.customer
    people = {
        RoleKey.ADMINISTRATOR: (customer.admin_email, f"{customer.tenant}:{customer.admin}")
        if customer
        else ("admin@carrier.example", "rehearsal:administrator"),
        RoleKey.UNDERWRITER: (
            customer.underwriter_email,
            f"{customer.tenant}:{customer.underwriter}",
        )
        if customer
        else ("reader@carrier.example", "rehearsal:underwriter"),
    }
    with Session(sql) as db:
        db.add(
            Organisation(id=org, slug="installed", name="Workbench" if customer else "Rehearsal")
        )
        db.flush()
        db.add(AgentSettings(organisation_id=org, web_enabled=False))
        db.add(TickSettings(organisation_id=org, standing_and_follow_ups=profile.tick))
        for key, name, description in ROLES:
            role = Role(organisation_id=org, key=key, name=name, description=description)
            db.add(role)
            if key in people:
                email, subject = people[key]
                add_account(db, role, email, subject)
        activity.record(
            db,
            organisation_id=org,
            action="installation.initialised",
            subject_type="organisation",
            subject_id=org,
            actor_type=ActorType.SYSTEM,
            actor_label="Installer",
            summary="Set up the organisation and two accounts.",
        )
        db.commit()


def check_database(sql: Connection, profile: Profile, *, migrate: bool) -> None:
    c = profile.customer
    expected = (
        (c.migrator if migrate else c.runtime) if c else ("installer" if migrate else "workbench")
    )
    version, database, role, extension, schema = sql.execute(
        text("""
        SELECT current_setting('server_version_num')::int, current_database(),current_user,
          (SELECT extversion FROM pg_extension
           WHERE extname='postgis' AND extnamespace='public'::regnamespace),current_schema()
    """)
    ).one()
    if role != expected or database != (c.database if c else "postgres") or schema != "public":
        raise Refused("Check the selected database, login and public search path.")
    if version < 160000 or not extension or int(extension.split(".")[0]) < 3:
        raise Refused("Require PostgreSQL 16+ with PostGIS 3+ in public.")
    if not migrate and sql.scalar(
        text("""
        SELECT rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls
          OR has_schema_privilege('public','CREATE')
          OR has_database_privilege(current_database(),'CREATE')
          OR EXISTS (SELECT FROM pg_auth_members WHERE member=pg_roles.oid)
        FROM pg_roles WHERE rolname=current_user
    """)
    ):
        raise Refused("Use a runtime role without memberships, elevated rights or CREATE.")
    if migrate and not sql.scalar(text("SELECT has_schema_privilege('public','CREATE')")):
        raise Refused("The migration role needs CREATE on the public schema.")


def grant_runtime(sql: Connection, profile: Profile) -> None:
    runtime = profile.customer.runtime if profile.customer else "workbench"
    quote = sql.dialect.identifier_preparer.quote_identifier
    restricted = {
        "activity_event": {"summary", "details", "submission_id"},
        "inbound_email": set(Base.metadata.tables["inbound_email"].columns.keys())
        - {"retention_hold"},
        "erasure": {"target", "attempts", "completed_at"},
        "event": set(),
        "app_user": {"theme", "updated_at"},
        "user_role": set(),
        "role": set(),
        "organisation": set(),
        "authority_limit": set(),
    }
    for name in Base.metadata.tables:
        table = f"public.{quote(name)}"
        if name not in restricted:
            rights = "SELECT, INSERT, UPDATE, DELETE"
        else:
            sql.exec_driver_sql(f"REVOKE INSERT, UPDATE, DELETE ON {table} FROM {quote(runtime)}")
            rights = "SELECT"
            if name in ("activity_event", "inbound_email", "erasure", "event"):
                rights += ", INSERT"
            if name == "inbound_email":
                rights += ", DELETE"
            if restricted[name]:
                rights += ", UPDATE (" + ", ".join(map(quote, sorted(restricted[name]))) + ")"
        sql.exec_driver_sql(f"GRANT {rights} ON {table} TO {quote(runtime)}")
    sql.exec_driver_sql(f"GRANT SELECT ON public.alembic_version TO {quote(runtime)}")


def initialise(root: Path, profile: Profile, docs: Documents, *, apply: bool) -> str:
    config = config_for_release()
    head = ScriptDirectory.from_config(config).get_current_head()
    with create_engine(profile.database(root, migrate=True)).begin() as sql:
        if not sql.scalar(text("SELECT pg_try_advisory_xact_lock(582916345825::bigint)")):
            raise Refused("Another installation or server is active.")
        check_database(sql, profile, migrate=True)
        with create_engine(profile.database(root)).connect() as runtime:
            check_database(runtime, profile, migrate=False)
        revision = schema_state(sql, profile.organisation, config)
        status = docs.status()
        check_pair(status, populated=revision is not None)
        if not apply:
            return (
                "Ready for first install."
                if not revision
                else (
                    "Ready for upgrade."
                    if revision != head
                    else "Matching installation. Run install to verify."
                )
            )
        if status == "empty":
            docs.claim()
        if revision != head:
            config.attributes["connection"] = sql
            command.upgrade(config, "head")
            if not revision:
                bootstrap(sql, profile)
        grant_runtime(sql, profile)
        if schema_state(sql, profile.organisation, config) != head:
            raise Refused("Migration did not reach the packaged revision.")
    if status != "complete":
        docs.finish()
    return "Installation checked."


def check_originals(sql: Connection, docs: Documents, profile: Profile, *, cleanup: bool) -> str:
    from app.db import get_sessionmaker
    from app.installation.recovery import reconcile
    from app.intake.erasure import drain

    if cleanup:
        with get_sessionmaker()() as db:
            if drain(db, profile.organisation):
                raise Refused("Pending removals. Retry cleanup before starting.")
    return reconcile(
        sql, storage.get_store(), docs.files(), profile.organisation, docs.identity.encode()
    )


@contextmanager
def verified(root: Path, profile: Profile, *, serving: bool = False) -> Iterator[Connection]:
    docs = Documents(root, profile, storage.get_container())
    if docs.status() != "complete":
        raise Refused("Source store unavailable or incomplete. Check the install and backup.")
    with create_engine(profile.database(root), poolclass=NullPool).connect() as sql:
        if serving and not sql.scalar(text("SELECT pg_try_advisory_lock(582916345825::bigint)")):
            raise Refused("Another server or installer is active.")
        check_database(sql, profile, migrate=False)
        config = config_for_release()
        if (
            schema_state(sql, profile.organisation, config)
            != ScriptDirectory.from_config(config).get_current_head()
        ):
            raise Refused("Run install with this release before starting.")
        if (
            sql.scalar(
                select(AgentSettings.web_enabled).where(
                    AgentSettings.organisation_id == profile.organisation
                )
            )
            is not False
        ):
            raise Refused("An installed agent requires web access to be switched off.")
        sql.commit()
        yield sql
