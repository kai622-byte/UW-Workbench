"""Ingestion: senders and their keys, and the delivery route an outside product calls.

The delivery route takes no session: it is signed with the sender's key, in the
`X-Workbench-Sender-Key` header (contract section 3). Everything else needs
`ingestion:manage`.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.security import APIKeyHeader
from sqlalchemy.orm import Session

from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.enums import DeliveryStatus
from app.ingestion import deliveries, keys, senders, shapes
from app.ingestion.schemas import BrokerChoice, DeliveryPage, DeliveryRow, TakeInAgain
from app.ingestion.shapes import DeliverySort
from app.models import Broker, IngestionDelivery, IngestionSender, User
from app.models.base import TenantMixin
from app.schemas import DeliveryOut, SenderIn, SenderOut

router = APIRouter(prefix="/ingestion", tags=["ingestion"])

Manager = Annotated[User, Depends(require(Permission.INGESTION_MANAGE))]
_sender_key = APIKeyHeader(name=keys.KEY_HEADER, auto_error=False)


# -- the delivery route -----------------------------------------------------------------


@router.post("/deliveries", status_code=status.HTTP_201_CREATED)
async def deliver(
    request: Request,
    response: Response,
    db: DbSession,
    key: Annotated[str | None, Depends(_sender_key)],
) -> DeliveryOut:
    """Deliver a submission in the published shape (`docs/contracts/delivery.md`). The
    body is stored unchanged, then lands as a submission. A repeat of the sender's own
    `external_id` is answered with the first result (200) and not taken in twice."""
    sender = keys.sender_for(db, key)
    if sender is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "No valid sender key",
            headers={"WWW-Authenticate": keys.KEY_HEADER},
        )
    too_large = HTTPException(
        status.HTTP_413_CONTENT_TOO_LARGE, "The delivery is larger than 40 MB"
    )
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > deliveries.MAX_DELIVERY_BYTES:
        raise too_large
    # Read up to the limit and no further, whatever the headers said.
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > deliveries.MAX_DELIVERY_BYTES:
            raise too_large
    raw = bytes(body)
    try:
        delivery, created = deliveries.receive(db, sender, raw)
    except (deliveries.NotADelivery, deliveries.WrongProduct) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    db.commit()
    if not created:
        response.status_code = status.HTTP_200_OK
    return DeliveryOut.model_validate(delivery)


# -- senders ------------------------------------------------------------------------------


def _owned[T: TenantMixin](
    db: Session, user: User, model: type[T], record_id: uuid.UUID, missing: str
) -> T:
    """A record of the person's own organisation, or 404 with the words given."""
    record = db.get(model, record_id)
    if record is None or record.organisation_id != user.organisation_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, missing)
    return record


def _sender(db: Session, user: User, sender_id: uuid.UUID) -> IngestionSender:
    return _owned(db, user, IngestionSender, sender_id, "Sender not found")


@router.get("/senders")
def list_senders(db: DbSession, user: Manager) -> list[SenderOut]:
    return shapes.sender_list(db, user)


@router.post("/senders", status_code=status.HTTP_201_CREATED)
def create_sender(db: DbSession, user: Manager, body: SenderIn) -> SenderOut:
    """A new sender. Its key is in this answer and is never shown again."""
    out = senders.create(db, user, body.name, body.product)
    db.commit()
    return out


@router.post("/senders/{sender_id}/key")
def issue_key(db: DbSession, user: Manager, sender_id: uuid.UUID) -> SenderOut:
    """A new key for the sender, shown once; the old key stops working."""
    out = senders.issue_key(db, user, _sender(db, user, sender_id))
    db.commit()
    return out


@router.post("/senders/{sender_id}/revoke")
def revoke_key(db: DbSession, user: Manager, sender_id: uuid.UUID) -> SenderOut:
    out = senders.revoke(db, user, _sender(db, user, sender_id))
    db.commit()
    return out


# -- deliveries ---------------------------------------------------------------------------


@router.get("/deliveries")
def list_deliveries(
    db: DbSession,
    user: Manager,
    status_filter: Annotated[list[DeliveryStatus] | None, Query(alias="status")] = None,
    sender_id: uuid.UUID | None = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    sort: DeliverySort = "received_at",
    order: Literal["asc", "desc"] = "desc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> DeliveryPage:
    """Deliveries received, newest first, with what the checks found."""
    return shapes.delivery_page(db, user, status_filter, sender_id, q, sort, order, page, page_size)


@router.post("/deliveries/{delivery_id}/retry")
def take_in_again(
    db: DbSession, user: Manager, delivery_id: uuid.UUID, body: TakeInAgain
) -> DeliveryRow:
    """Take a delivery that waits for a person, or failed, in again; name the broker
    when the delivery's contact is not known."""
    delivery = _owned(db, user, IngestionDelivery, delivery_id, "Delivery not found")
    if delivery.status not in (DeliveryStatus.RECEIVED, DeliveryStatus.FAILED):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"The delivery is {delivery.status.value}: there is nothing to take in again",
        )
    broker = None
    if body.broker_id is not None:
        broker = _owned(db, user, Broker, body.broker_id, "Broker not found")
    deliveries.take_in_again(db, delivery, user, broker)
    db.commit()
    return shapes.delivery_row(db, delivery)


@router.get("/brokers")
def list_brokers(db: DbSession, user: Manager) -> list[BrokerChoice]:
    """The brokers a waiting delivery can be placed with."""
    return shapes.broker_choices(db, user)
