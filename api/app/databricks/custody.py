"""Compare the rollback pair with the current external, write-ahead obligations."""

from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import Connection, text
from sqlalchemy.orm import Session

from app import activity
from app.config import get_settings
from app.databricks.workspace import Workspace, current
from app.enums import ActorType
from app.installation.base import Refused
from app.outside.custody import DENIED, ask, digest

# Neither names, addresses, document keys nor content leave the database in this query.
# Keep the pending bit separate. Physical retries do not change the logical state.
PROJECTION = """
SELECT o.id AS organisation_id,
 encode(sha256(convert_to(coalesce((
   SELECT string_agg(item, '' ORDER BY item COLLATE "C") FROM (
     SELECT encode(sha256(convert_to(v::text, 'UTF8')), 'hex') AS item FROM (
       SELECT jsonb_build_array('account', u.id, u.email, u.external_subject, u.is_active,
                               r.id, r.key) AS v
       FROM public.app_user u
       LEFT JOIN public.user_role ur ON u.id=ur.user_id AND ur.organisation_id=o.id
       LEFT JOIN public.role r ON r.id=ur.role_id AND r.organisation_id=o.id
       WHERE u.organisation_id=o.id
       UNION ALL
       SELECT jsonb_build_array('hold', id, sha256) FROM public.inbound_email
       WHERE organisation_id=o.id AND retention_hold
       UNION ALL
       SELECT jsonb_build_array('remove', email_id, destination, fingerprint)
       FROM public.erasure WHERE organisation_id=o.id
       UNION ALL
       SELECT jsonb_build_array('approval', a.id, a.version_id, a.round, a.submitted_by_user_id,
                                a.decided_by_user_id, a.decision, v.kind, v.status)
       FROM public.approval a JOIN public.config_version v ON a.version_id=v.id
       WHERE a.organisation_id=o.id AND v.organisation_id=o.id
       UNION ALL
       SELECT jsonb_build_array('change', subject_id) FROM public.activity_event
       WHERE organisation_id=o.id AND action='installation.sealed'
     ) protected
   ) hashed
 ),''), 'UTF8')), 'hex') AS state,
 EXISTS(SELECT FROM public.erasure WHERE organisation_id=o.id AND completed_at IS NULL) AS pending
FROM public.organisation o
"""

LOCK = 582916345829


def project(sql: Connection, ws: Workspace) -> tuple[str, bool]:
    query = "SELECT * FROM public.uw_custody" if ws.principal == ws.target.job else PROJECTION
    org, state, pending = sql.execute(text(query)).one()
    if org != ws.target.organisation:
        raise Refused(DENIED)
    return state, pending


def check(
    sql: Connection,
    ws: Workspace,
    *,
    opening: bool = True,
    clean: bool = False,
    write: bool = False,
) -> dict[str, Any]:
    # Serialize observation with the gap between the independent append and the
    # local commit. After a lost reply the older local copy must fail closed.
    sql.execute(
        text(
            "SELECT pg_advisory_xact_lock(:key)"
            if write
            else "SELECT pg_advisory_xact_lock_shared(:key)"
        ),
        {"key": LOCK},
    )
    proof = ask(ws)
    state, pending = project(sql, ws)
    if (
        proof["state"] != state
        or (opening and proof["head"] != ws.approval.get("head"))
        or (clean and pending)
    ):
        raise Refused(DENIED)
    return proof


def before(db: Session) -> dict[str, Any] | None:
    if get_settings().auth_mode != "databricks" or not get_settings().installed_org:
        return None
    ws = current()
    return check(db.connection(), ws, opening=ws.principal == ws.target.migrator, write=True)


def mark(db: Session, ws: Workspace, event: UUID) -> str:
    activity.record(
        db,
        organisation_id=ws.target.organisation,
        action="installation.sealed",
        subject_type="recovery_change",
        subject_id=event,
        actor_type=ActorType.SYSTEM,
        actor_label=str(ws.principal),
        summary="Recorded a protected change.",
        details={"approval": digest(ws.approval)},
    )
    db.flush()
    return project(db.connection(), ws)[0]


def advance(db: Session, prior: dict[str, Any] | None, change: dict[str, Any]) -> None:
    if prior is None:
        return
    ws = current()
    identifier = uuid4()
    state = mark(db, ws, identifier)
    entry = {
        "previous": prior["head"],
        "before": prior["state"],
        "after": state,
        "id": str(identifier),
        "change": change,
        "approval": digest(ws.approval),
    }
    result = ask(ws, action="append", entry=entry)
    if result["state"] != state or result["head"] != digest(entry):
        raise Refused(DENIED)
    print('{"event":"protected_change_recorded"}', flush=True)


def outstanding(ws: Workspace, state: str) -> list[dict[str, Any]]:
    result = ask(ws, action="history")
    if result["head"] != ws.approval.get("head"):
        raise Refused(DENIED)
    # Walk backwards from the independently witnessed head. Each change's
    # unique local audit marker makes a repeated earlier state unambiguous.
    head, expected = result["head"], result["state"]
    entries: list[dict[str, Any]] = []
    for item in reversed(result["history"]):
        if expected == state:
            break
        if digest(item) != head or item["after"] != expected:
            raise Refused(DENIED)
        head, expected = item["previous"], item["before"]
        entries.append(item)
    if expected != state:
        raise Refused(DENIED)
    return list(reversed(entries))
