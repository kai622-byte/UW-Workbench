"""Maintenance commands, distributed separately from the Apps source directory."""

import re
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from alembic import command
from alembic.script import ScriptDirectory
from pydantic import Field, StrictBool
from sqlalchemy import Connection, select, text
from sqlalchemy.orm import Session

from app import activity, storage
from app.auth.roles import ROLES
from app.databricks import custody
from app.databricks.config import Principal
from app.databricks.database import COLUMNS, MAINTENANCE, engine, grants, installed
from app.databricks.volume import Volume
from app.databricks.workspace import Workspace
from app.enums import ActorType, RoleKey
from app.installation.base import Email, Record, Refused
from app.installation.recovery import ReplayInventory, reconcile
from app.installation.release import add_account, config_for_release, schema_state
from app.intake import erasure
from app.models import AgentSettings, Erasure, InboundEmail, Organisation, Role, TickSettings, User
from app.outside.custody import DENIED, digest


class Account(Record):
    user: Principal
    email: Email
    role: RoleKey


def account(sql: Connection, ws: Workspace, person: Account, *, revoke: bool) -> None:
    org = ws.target.organisation
    subject = f"databricks:{ws.target.workspace}:{person.user}"
    with Session(sql) as db:
        prior = custody.before(db)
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
        custody.advance(
            db, prior, {"kind": "revoke" if revoke else "enrol", "target": str(user.id)}
        )
        db.commit()


class Hold(Record):
    email_id: UUID
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    held: StrictBool


def _absent(
    db: Session, actor: User, target: UUID, change: dict[str, Any], inventory: ReplayInventory
) -> None:
    """Replay exact receipts, never a wildcard delete over a restored directory."""
    from app.intake import deletion

    org = actor.organisation_id
    prefix = storage.email_prefix(org, target)
    folder = erasure.fingerprint(prefix)
    objects = change.get("objects")
    if (
        not isinstance(objects, dict)
        or not re.fullmatch("[a-f0-9]{64}", change["digest"])
        or objects.get(erasure.fingerprint(prefix + "message.eml")) != change["digest"]
        or folder in objects
        or inventory.live.intersection(objects)
        or db.scalar(
            select(Erasure.id)
            .where(Erasure.organisation_id == org, Erasure.email_id == target)
            .limit(1)
        )
        or "uploader" not in change
    ):
        raise Refused(DENIED)
    owner = UUID(change["uploader"]) if change["uploader"] else None
    if deletion.refusal(actor, InboundEmail(organisation_id=org, uploaded_by_user_id=owner)):
        raise Refused(DENIED)
    pending = {}
    for fingerprint, content in objects.items():
        if not re.fullmatch("[0-9a-f]{64}", fingerprint) or (
            content is not None and not re.fullmatch("[0-9a-f]{64}", content)
        ):
            raise Refused(DENIED)
        if fingerprint in inventory.remnants:
            key, actual = inventory.remnants[fingerprint]
            if (
                erasure.fingerprint(key) != fingerprint
                or actual != content
                or not (key.startswith(prefix) or key.startswith(f"{org}/agent-runs/"))
            ):
                raise Refused(DENIED)
            pending[fingerprint] = key

    # The stopped inventory proves absence for every other key. Any unclaimed
    # surplus object aborts the whole transaction before cleanup can start.
    for pin in [*objects, folder]:
        if pin in pending:
            erasure.enqueue(db, org, target, "object", pending[pin])
            del inventory.remnants[pin]
        else:
            db.add(
                Erasure(
                    organisation_id=org,
                    email_id=target,
                    destination="prefix" if pin == folder else "object",
                    fingerprint=pin,
                    completed_at=datetime.now(UTC),
                )
            )


def apply_change(
    db: Session, ws: Workspace, change: dict[str, Any], *, inventory: ReplayInventory | None = None
) -> None:
    from app.intake import deletion

    org = ws.target.organisation
    kind, target = change["kind"], UUID(change["target"])
    if kind == "revoke":
        account = db.scalar(select(User).where(User.organisation_id == org, User.id == target))
        if not account or not account.is_active:
            raise Refused(DENIED)
        account.is_active = False
        activity.record(
            db,
            organisation_id=org,
            action="installation.revoked",
            subject_type="user",
            subject_id=target,
            actor_type=ActorType.SYSTEM,
            actor_label=str(ws.principal),
            summary="Reapplied a verified account revocation.",
        )
        return
    if kind not in ("hold", "remove"):
        raise Refused("Access or policy history needs a newer independently verified backup.")
    mail = db.scalar(
        select(InboundEmail)
        .where(InboundEmail.organisation_id == org, InboundEmail.id == target)
        .with_for_update()
    )
    if (mail is None and kind == "hold") or (mail and mail.sha256 != change["digest"]):
        raise Refused(DENIED)
    if kind == "hold":
        if not mail or type(change["held"]) is not bool or mail.retention_hold == change["held"]:
            raise Refused("Check the current retention status.")
        mail.retention_hold = change["held"]
        activity.record(
            db,
            organisation_id=org,
            action="installation.retention",
            subject_type="inbound_email",
            subject_id=target,
            actor_type=ActorType.SYSTEM,
            actor_label=str(ws.principal),
            summary="Changed the retention hold.",
            details={"held": change["held"], "approval": digest(ws.approval)},
        )
        return
    actor = db.scalar(
        select(User).where(User.organisation_id == org, User.id == UUID(change["actor"]))
    )
    if (
        not actor
        or not actor.is_active
        or (mail is not None and deletion.refusal(actor, mail))
        or not deletion.try_lock(db, org)
    ):
        raise Refused(DENIED)
    if mail is None:
        if inventory is None:
            raise Refused(DENIED)
        _absent(db, actor, target, change, inventory)
        return
    try:
        objects: dict[str, str | None] = {}
        deletion.delete_email(
            db, mail, actor, "Reapplied a verified removal after restore", proof=objects
        )
        if "objects" in change and change["objects"] != objects:
            raise Refused(DENIED)
    except deletion.Protected:
        raise Refused(DENIED) from None


def recover(sql: Connection, ws: Workspace, docs: Volume, *, inventory: bool) -> str:
    org = ws.target.organisation
    state, pending = custody.project(sql, ws)
    if pending:
        custody.check(sql, ws)
        return "Physical cleanup pending. Run signed cleanup, then repeat inventory."
    replay = ReplayInventory()
    snapshot = reconcile(
        sql, docs, docs.files(), org, docs.marker, replay=None if inventory else replay
    )
    if inventory:
        return f"Stopped snapshot {snapshot} protected state {state}"
    if ws.approval.get("snapshot") != snapshot:
        raise Refused("Check the stopped snapshot approval.")
    changes = custody.outstanding(ws, state)
    with Session(sql) as db:
        for item in changes:
            apply_change(db, ws, item["change"], inventory=replay)
            if custody.mark(db, ws, UUID(item["id"])) != item["after"]:
                raise Refused(DENIED)
            activity.record(
                db,
                organisation_id=org,
                action="installation.reconciled",
                subject_type="recovery_change",
                subject_id=UUID(item["id"]),
                actor_type=ActorType.SYSTEM,
                actor_label=str(ws.principal),
                summary="Reapplied an independently recorded change.",
                details={
                    "entry": digest(item),
                    "original_approval": item["approval"],
                    "approval": digest(ws.approval),
                },
            )
        if replay.remnants:
            raise Refused(DENIED)
        db.flush()
        custody.check(sql, ws)
        db.commit()
    return f"Reconciled {len(changes)} changes. Run signed cleanup and verify the stopped pair."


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


def maintain(
    ws: Workspace, action: str, person: Account | None = None, hold: Hold | None = None
) -> str:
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
        if action in ("inventory", "reconcile", "hold"):
            if status != "complete":
                raise Refused("Complete the installation first.")
            installed(sql, ws)
            if action != "hold":
                return recover(sql, ws, docs, inventory=action == "inventory")
            if hold is None:
                raise Refused("Specify the hold.")
            change = {
                "kind": "hold",
                "target": str(hold.email_id),
                "digest": hold.sha256,
                "held": hold.held,
            }
            with Session(sql) as db:
                prior = custody.before(db)
                apply_change(db, ws, change)
                custody.advance(db, prior, change)
                db.commit()
            return "Retention change recorded."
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
            sql.exec_driver_sql("CREATE OR REPLACE VIEW public.uw_custody AS " + custody.PROJECTION)
            quote = sql.dialect.identifier_preparer.quote_identifier
            sql.exec_driver_sql(f"GRANT SELECT ON public.uw_custody TO {quote(str(t.job))}")
        installed(sql, ws)
    if status != "complete":
        docs.finish()
    return "Installation checked. Remove migration access before startup."
