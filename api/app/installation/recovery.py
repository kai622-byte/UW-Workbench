"""A stopped, paired snapshot. No original keys or account identifiers in operator output."""

import hashlib
from collections.abc import Callable
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, Text, cast, func, select
from sqlalchemy.orm import Session

from app import assurance, storage
from app.config import get_settings
from app.installation.base import Refused
from app.models import (
    AgentRun,
    Base,
    ConfigMessage,
    Document,
    Erasure,
    GuideDocument,
    InboundEmail,
    IngestionDelivery,
    OutcomeImport,
)


class ReplayInventory:
    """Only the stopped reconciler may match surplus bytes to signed later removals."""

    def __init__(self) -> None:
        self.live: set[str] = set()
        self.remnants: dict[str, tuple[str, str]] = {}


def reconcile(
    sql: Connection,
    store: storage.Store,
    files: set[str],
    org: UUID,
    marker: bytes,
    *,
    replay: "ReplayInventory | None" = None,
) -> str:
    expected: dict[str, str] = {}

    def include(key: str | None, digest: str | None) -> None:
        if not key or not digest or key in expected:
            raise Refused("Missing digest or duplicate inventory entry.")
        expected[key] = digest

    for model in (InboundEmail, Document, GuideDocument, IngestionDelivery, OutcomeImport):
        for key, digest in sql.execute(
            select(model.storage_key, model.sha256).where(model.organisation_id == org)
        ):
            include(key, digest)
    for record, record_digest in sql.execute(
        select(AgentRun.record_key, AgentRun.record_digest).where(
            AgentRun.organisation_id == org, AgentRun.record_key.is_not(None)
        )
    ):
        include(record, record_digest)
    for proposed in sql.scalars(
        select(ConfigMessage.proposed).where(ConfigMessage.organisation_id == org)
    ):
        if isinstance(proposed, dict):
            for item in proposed.get("files", []):
                include(item["key"], item.get("sha256"))
    if not files.issuperset(expected) or (replay is None and files != set(expected)):
        raise Refused("Unmatched originals. Reconcile the paired snapshot.")
    if replay is not None:
        from app.intake.erasure import fingerprint

        replay.live.update(fingerprint(key) for key in expected)
        for key in files.difference(expected):
            replay.remnants[fingerprint(key)] = (key, hashlib.sha256(store.get(key)).hexdigest())
    for key, digest in expected.items():
        try:
            storage.verified(store, key, digest)
        except Exception:
            raise Refused("Stored original failed verification.") from None
    if sql.scalar(
        select(Erasure.id)
        .where(Erasure.organisation_id == org, Erasure.completed_at.is_(None))
        .limit(1)
    ):
        raise Refused("Complete pending erasures before reopening.")
    tables: dict[str, str] = {}
    for table in Base.metadata.tables.values():
        row = cast(func.to_jsonb(table.table_valued()), Text)
        tenant = table.c.id if table.name == "organisation" else table.c.organisation_id
        values = sql.scalars(select(row).where(tenant == org))
        hashes = sorted(hashlib.sha256(value.encode()).digest() for value in values)
        tables[table.name] = hashlib.sha256(b"".join(hashes)).hexdigest()
    snapshot = {
        "files": expected,
        "installation": hashlib.sha256(marker).hexdigest(),
        "records": tables,
    }
    return hashlib.sha256(assurance.canonical(snapshot)).hexdigest()


def writer(db: Session) -> Callable[[dict[str, Any]], None]:
    """Only Apps has an independently operated restoration journal."""
    if get_settings().auth_mode != "databricks" or not get_settings().installed_org:
        return lambda change: None
    from app.databricks import custody

    prior = custody.before(db)
    return lambda change: custody.advance(db, prior, change)
