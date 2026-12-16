"""The erasure ledger survives removal of the email and an interrupted cleanup."""

import hashlib
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import storage
from app.models import Erasure, InboundEmail


def fingerprint(target: str) -> str:
    return hashlib.sha256(target.encode()).hexdigest()


def enqueue(db: Session, org: uuid.UUID, email: uuid.UUID, kind: str, target: str) -> None:
    db.add(
        Erasure(
            organisation_id=org,
            email_id=email,
            destination=kind,
            target=target,
            fingerprint=fingerprint(target),
        )
    )


def _remove(row: Erasure) -> None:
    target = row.target
    if not target or fingerprint(target) != row.fingerprint:
        raise ValueError("Invalid cleanup target")
    if row.destination == "session":
        from app.agent import work

        work.get_runner().forget(target)
        return
    store = storage.get_store()
    if row.destination == "prefix" and target == storage.email_prefix(
        row.organisation_id, row.email_id
    ):
        store.delete_prefix(target)
        return
    parts = target.split("/")
    if (
        row.destination != "object"
        or len(parts) < 3
        or parts[0] != str(row.organisation_id)
        or any(p in ("", ".", "..") or "\\" in p for p in parts)
    ):
        raise ValueError("Invalid storage key")
    store.delete(target)


def drain(db: Session, org: uuid.UUID, email: uuid.UUID | None = None) -> int:
    """Retry after commit under the installation lease. Deletes are idempotent."""
    query = select(Erasure).where(Erasure.organisation_id == org, Erasure.completed_at.is_(None))
    if email is not None:
        query = query.where(Erasure.email_id == email)
    for row in db.scalars(
        query.order_by(Erasure.attempts, Erasure.requested_at)
        .with_for_update(skip_locked=True)
        .limit(500)
    ):
        row.attempts += 1
        try:
            _remove(row)
        except Exception:
            print('{"event":"cleanup_failed"}', flush=True)
        else:
            row.target = None
            row.completed_at = datetime.now(UTC)
    db.commit()
    return db.scalar(select(func.count()).select_from(query.subquery())) or 0


def retry(db: Session, org: uuid.UUID, email: uuid.UUID | None = None) -> int:
    """Operator retry for an existing service, without installed-mode lease authority."""
    from app.config import get_settings
    from app.models import Organisation

    settings = get_settings()
    if settings.installed_org or settings.auth_mode != "dev":
        raise ValueError("Use the installed maintenance command")
    if not db.scalar(select(Organisation.id).where(Organisation.id == org)):
        raise ValueError("Unknown organisation")
    if email is not None and not db.scalar(
        select(Erasure.id).where(Erasure.organisation_id == org, Erasure.email_id == email).limit(1)
    ):
        raise ValueError("No erasure for this email in this organisation")
    if db.scalar(
        select(InboundEmail.id)
        .join(Erasure, Erasure.email_id == InboundEmail.id)
        .where(
            InboundEmail.organisation_id == org,
            Erasure.organisation_id == org,
            Erasure.completed_at.is_(None),
        )
        .limit(1)
    ):
        raise ValueError("An email pending erasure is still present")
    return drain(db, org, email)


def main() -> None:
    import argparse

    from app.db import get_sessionmaker

    parser = argparse.ArgumentParser(description="Retry committed physical removals")
    parser.add_argument("--organisation", type=uuid.UUID, required=True)
    parser.add_argument("--email", type=uuid.UUID)
    args = parser.parse_args()
    with get_sessionmaker()() as db:
        try:
            pending = retry(db, args.organisation, args.email)
        except ValueError as error:
            parser.error(str(error))
    print(f"Pending removals: {pending}")
    if pending:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
