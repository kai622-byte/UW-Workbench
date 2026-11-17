"""Senders: who may deliver, and their keys. Every change is logged."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app import activity
from app.ingestion import keys
from app.models import IngestionSender, User
from app.schemas import SenderOut


def _out(sender: IngestionSender, key: str | None = None) -> SenderOut:
    out = SenderOut.model_validate(sender)
    out.key = key
    return out


def out(sender: IngestionSender) -> SenderOut:
    return _out(sender)


def create(db: Session, user: User, name: str, product: str) -> SenderOut:
    """A new sender with a fresh key. The key is in the answer and nowhere else."""
    key, prefix, hashed = keys.new_key()
    sender = IngestionSender(
        organisation_id=user.organisation_id,
        name=name.strip(),
        product=product.strip(),
        key_prefix=prefix,
        key_hash=hashed,
        active=True,
        created_by_user_id=user.id,
    )
    db.add(sender)
    db.flush()
    activity.record(
        db,
        organisation_id=user.organisation_id,
        action="ingestion.sender_created",
        subject_type="ingestion_sender",
        subject_id=sender.id,
        summary=f"Sender {sender.name} ({sender.product}) created with key {prefix}…",
        user=user,
        details={"product": sender.product, "key_prefix": prefix},
    )
    return _out(sender, key)


def issue_key(db: Session, user: User, sender: IngestionSender) -> SenderOut:
    """Replace the sender's key: the old one stops working at once."""
    old = sender.key_prefix
    key, prefix, hashed = keys.new_key()
    sender.key_prefix, sender.key_hash, sender.active = prefix, hashed, True
    db.flush()
    activity.record(
        db,
        organisation_id=user.organisation_id,
        action="ingestion.key_issued",
        subject_type="ingestion_sender",
        subject_id=sender.id,
        summary=f"New key {prefix}… issued to {sender.name}; key {old}… no longer works",
        user=user,
        details={"key_prefix": prefix, "replaced": old},
    )
    return _out(sender, key)


def revoke(db: Session, user: User, sender: IngestionSender) -> SenderOut:
    """The sender's key stops working. Deliveries already taken in are kept."""
    if sender.active:
        sender.active = False
        db.flush()
        activity.record(
            db,
            organisation_id=user.organisation_id,
            action="ingestion.key_revoked",
            subject_type="ingestion_sender",
            subject_id=sender.id,
            summary=f"Key {sender.key_prefix}… of {sender.name} revoked",
            user=user,
            details={"key_prefix": sender.key_prefix},
        )
    return _out(sender)
