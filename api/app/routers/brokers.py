"""The list of brokers, and removing a broker nothing refers to from it."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app import brokers
from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.models import User
from app.schemas import BrokerRemoved, ListedBroker, RemoveBrokerRequest

router = APIRouter(prefix="/brokers", tags=["brokers"])

Remover = Annotated[User, Depends(require(Permission.BROKER_REMOVE))]


@router.get("")
def list_brokers(db: DbSession, user: Remover) -> list[ListedBroker]:
    """Every broker of the organisation by name, with its offices and contacts, and
    whether it can be removed or, when it cannot, why."""
    return brokers.list_brokers(db, user.organisation_id)


@router.post("/{broker_id}/remove")
def remove_broker(
    db: DbSession, user: Remover, broker_id: uuid.UUID, body: RemoveBrokerRequest | None = None
) -> BrokerRemoved:
    """Remove a broker that no record refers to, with its offices and contacts, for good.
    The removal is logged with the reason."""
    try:
        removed = brokers.remove_broker(db, user, broker_id, body.reason if body else None)
    except brokers.Refused as exc:
        raise HTTPException(exc.status_code, exc.message) from exc
    db.commit()
    return removed
