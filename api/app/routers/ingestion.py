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
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.enums import DeliveryStatus
from app.ingestion import deliveries, keys, senders
from app.ingestion.schemas import BrokerChoice, DeliveryPage, DeliveryRow, TakeInAgain
from app.models import Broker, IngestionDelivery, IngestionSender, Insured, Submission, User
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


def _sender(db: Session, user: User, sender_id: uuid.UUID) -> IngestionSender:
    sender = db.get(IngestionSender, sender_id)
    if sender is None or sender.organisation_id != user.organisation_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sender not found")
    return sender


@router.get("/senders")
def list_senders(db: DbSession, user: Manager) -> list[SenderOut]:
    found = db.scalars(
        select(IngestionSender)
        .where(IngestionSender.organisation_id == user.organisation_id)
        .order_by(IngestionSender.created_at, IngestionSender.id)
    ).all()
    return [senders.out(s) for s in found]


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

DeliverySort = Literal["received_at", "external_id", "product", "status", "value_count"]
_SORT_COLUMNS = {
    "received_at": IngestionDelivery.received_at,
    "external_id": IngestionDelivery.external_id,
    "product": IngestionDelivery.product,
    "status": IngestionDelivery.status,
    "value_count": IngestionDelivery.value_count,
}


def _waiting(delivery: IngestionDelivery) -> bool:
    return delivery.status == DeliveryStatus.RECEIVED and delivery.submission_id is None


def _row(
    delivery: IngestionDelivery, sender: IngestionSender, reference: str | None, name: str | None
) -> DeliveryRow:
    return DeliveryRow(
        **DeliveryOut.model_validate(delivery).model_dump(),
        sender_id=sender.id,
        sender_name=sender.name,
        submission_reference=reference,
        insured_name=name,
        waiting=_waiting(delivery),
    )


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
    org = IngestionDelivery.organisation_id == user.organisation_id
    conditions = [org]
    if status_filter:
        conditions.append(IngestionDelivery.status.in_(status_filter))
    if sender_id:
        conditions.append(IngestionDelivery.sender_id == sender_id)
    base = (
        select(IngestionDelivery, IngestionSender, Submission.reference, Insured.legal_name)
        .join(IngestionSender, IngestionSender.id == IngestionDelivery.sender_id)
        .outerjoin(Submission, Submission.id == IngestionDelivery.submission_id)
        .outerjoin(Insured, Insured.id == Submission.insured_id)
    )
    if q and q.strip():
        like = f"%{q.strip()}%"
        conditions.append(
            or_(
                IngestionDelivery.external_id.ilike(like),
                IngestionSender.name.ilike(like),
                Submission.reference.ilike(like),
                Insured.legal_name.ilike(like),
            )
        )
    total = db.scalar(select(func.count()).select_from(base.where(*conditions).subquery())) or 0
    waiting = (
        db.scalar(
            select(func.count())
            .select_from(IngestionDelivery)
            .where(
                org,
                IngestionDelivery.status == DeliveryStatus.RECEIVED,
                IngestionDelivery.submission_id.is_(None),
            )
        )
        or 0
    )
    column = _SORT_COLUMNS[sort]
    rows = db.execute(
        base.where(*conditions)
        .order_by(column.asc() if order == "asc" else column.desc(), IngestionDelivery.id)
        .limit(page_size)
        .offset((page - 1) * page_size)
    ).all()
    return DeliveryPage(
        items=[_row(d, s, ref, name) for d, s, ref, name in rows],
        total=total,
        page=page,
        page_size=page_size,
        waiting=waiting,
    )


@router.post("/deliveries/{delivery_id}/retry")
def take_in_again(
    db: DbSession, user: Manager, delivery_id: uuid.UUID, body: TakeInAgain
) -> DeliveryRow:
    """Take a delivery that waits for a person, or failed, in again; name the broker
    when the delivery's contact is not known."""
    delivery = db.get(IngestionDelivery, delivery_id)
    if delivery is None or delivery.organisation_id != user.organisation_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Delivery not found")
    if delivery.status not in (DeliveryStatus.RECEIVED, DeliveryStatus.FAILED):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"The delivery is {delivery.status.value}: there is nothing to take in again",
        )
    broker = None
    if body.broker_id is not None:
        broker = db.get(Broker, body.broker_id)
        if broker is None or broker.organisation_id != user.organisation_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Broker not found")
    deliveries.take_in_again(db, delivery, user, broker)
    db.commit()
    sender = db.get_one(IngestionSender, delivery.sender_id)
    submission = db.get(Submission, delivery.submission_id) if delivery.submission_id else None
    return _row(
        delivery,
        sender,
        submission.reference if submission else None,
        submission.insured.legal_name if submission else None,
    )


@router.get("/brokers")
def list_brokers(db: DbSession, user: Manager) -> list[BrokerChoice]:
    """The brokers a waiting delivery can be placed with."""
    found = db.scalars(
        select(Broker).where(Broker.organisation_id == user.organisation_id).order_by(Broker.name)
    ).all()
    return [BrokerChoice(id=b.id, name=b.name, email_domain=b.email_domain) for b in found]
