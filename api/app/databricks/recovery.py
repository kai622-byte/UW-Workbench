"""A stopped, paired snapshot. No original keys or account identifiers in operator output."""

import hashlib

from sqlalchemy import Connection, select

from app import assurance, storage
from app.databricks.volume import Volume
from app.installation.base import Refused
from app.models import (
    ActivityEvent,
    AgentRun,
    ConfigMessage,
    Document,
    Erasure,
    GuideDocument,
    InboundEmail,
    IngestionDelivery,
    OutcomeImport,
    User,
)


def reconcile(sql: Connection, volume: Volume) -> str:
    org = volume.ws.target.organisation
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
    if volume.files() != set(expected):
        raise Refused("Unmatched originals. Reconcile the paired snapshot.")
    for key, digest in expected.items():
        try:
            storage.verified(volume, key, digest)
        except Exception:
            raise Refused("Stored original failed verification.") from None
    if sql.scalar(
        select(Erasure.id)
        .where(Erasure.organisation_id == org, Erasure.completed_at.is_(None))
        .limit(1)
    ):
        raise Refused("Complete pending erasures before reopening.")
    snapshot = {
        "files": expected,
        "installation": hashlib.sha256(volume.marker).hexdigest(),
        "active": sorted(
            str(i)
            for i in sql.scalars(select(User.id).where(User.organisation_id == org, User.is_active))
        ),
        "audit": sorted(
            str(i)
            for i in sql.scalars(
                select(ActivityEvent.id).where(ActivityEvent.organisation_id == org)
            )
        ),
        "removed": sorted(
            str(i) for i in sql.scalars(select(Erasure.id).where(Erasure.organisation_id == org))
        ),
    }
    return hashlib.sha256(assurance.canonical(snapshot)).hexdigest()
