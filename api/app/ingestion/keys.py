"""A sender's key: shown once when issued, stored only as a hash.

A key reads ``wbk_<8 hex>_<secret>``. The first part is the sender's `key_prefix`,
stored in the clear so the sender can be found and the key recognised on screen; the
whole key is stored as its SHA-256. The secret is 32 random bytes, so a plain hash
is enough: there is nothing to guess that a slow hash would protect.

The key travels in the `X-Workbench-Sender-Key` header. `Authorization` belongs to
Azure's sign-in layer in front of the review links, and a delivery needs no session.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import IngestionSender

KEY_HEADER = "X-Workbench-Sender-Key"
_SCHEME = "wbk"


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def new_key() -> tuple[str, str, str]:
    """A fresh key: (the key, its prefix, its hash)."""
    prefix = f"{_SCHEME}_{secrets.token_hex(4)}"
    key = f"{prefix}_{secrets.token_urlsafe(32)}"
    return key, prefix, hash_key(key)


def prefix_of(key: str) -> str | None:
    parts = key.split("_", 2)
    if len(parts) != 3 or parts[0] != _SCHEME or len(parts[1]) != 8 or not parts[2]:
        return None
    return f"{parts[0]}_{parts[1]}"


def sender_for(db: Session, key: str | None) -> IngestionSender | None:
    """The active sender whose key this is, or None for no key, a wrong one or a
    revoked one. Senders are looked up across organisations: the key says which."""
    if not key:
        return None
    prefix = prefix_of(key.strip())
    if prefix is None:
        return None
    sender = db.scalar(select(IngestionSender).where(IngestionSender.key_prefix == prefix))
    if sender is None or not sender.active:
        return None
    if not hmac.compare_digest(sender.key_hash, hash_key(key.strip())):
        return None
    return sender
