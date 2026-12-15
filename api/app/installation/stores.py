"""Claim a dedicated pair once. A missing half is a restore, never an empty book."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Literal
from uuid import UUID

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from azure.storage.blob import ContainerClient
from sqlalchemy import Connection, create_engine, select, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app import activity, storage
from app.auth.roles import ROLES
from app.config import ROOT
from app.enums import ActorType, RoleKey
from app.installation.profile import Email, Profile, Record, Refused
from app.installation.wizard import write_private
from app.models import AgentSettings, Base, Organisation, Role, TickSettings, User, UserRole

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


def add_account(db: Session, role: Role, email: str, subject: str) -> User:
    user = User(
        organisation_id=role.organisation_id,
        email=email,
        name=email[:200],
        external_subject=subject,
    )
    db.add(user)
    db.flush()
    db.add(UserRole(organisation_id=role.organisation_id, user_id=user.id, role_id=role.id))
    return user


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


def schema_state(sql: Connection, profile: Profile, config: Config) -> str | None:
    # Ignore PostGIS's own relations, never an unrelated customer table.
    tables = set(
        sql.scalars(
            text("""
        SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE c.relkind IN ('r','p','v','m','f','S') AND n.nspname NOT LIKE 'pg_%'
          AND n.nspname <> 'information_schema'
          AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid='pg_class'::regclass
                          AND d.objid=c.oid AND d.deptype='e')
    """)
        )
    )
    if not tables:
        return None
    if not {"organisation", "alembic_version"} <= tables:
        raise Refused("Use a dedicated empty database or this installation's database.")
    if list(sql.scalars(select(Organisation.id))) != [profile.organisation]:
        raise Refused("The records belong to another installation.")
    revision = sql.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one()
    scripts = ScriptDirectory.from_config(config)
    if revision not in {r.revision for r in scripts.walk_revisions()}:
        raise Refused("Unknown database revision. Check the version and paired backup.")
    if revision == scripts.get_current_head() and tables != set(Base.metadata.tables) | {
        "alembic_version"
    }:
        raise Refused("The database tables do not match the installed version.")
    return str(revision)


def grant_runtime(sql: Connection, profile: Profile) -> None:
    runtime = profile.customer.runtime if profile.customer else "workbench"
    quote = sql.dialect.identifier_preparer.quote_identifier
    names = ", ".join(f"public.{quote(name)}" for name in Base.metadata.tables)
    sql.exec_driver_sql(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {names} TO {quote(runtime)}")
    sql.exec_driver_sql(f"GRANT SELECT ON public.alembic_version TO {quote(runtime)}")


def config_for_release() -> Config:
    return Config(str(ROOT / "api" / "alembic.ini"))


def initialise(root: Path, profile: Profile, docs: Documents, *, apply: bool) -> str:
    config = config_for_release()
    head = ScriptDirectory.from_config(config).get_current_head()
    with create_engine(profile.database(root, migrate=True)).begin() as sql:
        if not sql.scalar(text("SELECT pg_try_advisory_xact_lock(582916345825::bigint)")):
            raise Refused("Another installation or server is active.")
        check_database(sql, profile, migrate=True)
        with create_engine(profile.database(root)).connect() as runtime:
            check_database(runtime, profile, migrate=False)
        revision = schema_state(sql, profile, config)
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
        if schema_state(sql, profile, config) != head:
            raise Refused("Migration did not reach the packaged revision.")
    if status != "complete":
        docs.finish()
    return "Installation checked."


@contextmanager
def verified(root: Path, profile: Profile, *, serving: bool = False) -> Iterator[None]:
    docs = Documents(root, profile, storage.get_container())
    if docs.status() != "complete":
        raise Refused("Source store unavailable or incomplete. Check the install and backup.")
    with create_engine(profile.database(root), poolclass=NullPool).connect() as sql:
        if serving and not sql.scalar(text("SELECT pg_try_advisory_lock(582916345825::bigint)")):
            raise Refused("Another server or installer is active.")
        check_database(sql, profile, migrate=False)
        config = config_for_release()
        if (
            schema_state(sql, profile, config)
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
        yield
