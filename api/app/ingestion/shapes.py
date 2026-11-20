"""What the ingestion answers show: the senders, the page of deliveries with what each
became, and the brokers a waiting delivery can be placed with, built from the records."""

from __future__ import annotations

import uuid
from typing import Literal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.enums import DeliveryStatus
from app.ingestion import senders
from app.ingestion.schemas import BrokerChoice, DeliveryPage, DeliveryRow
from app.models import Broker, IngestionDelivery, IngestionSender, Insured, Submission, User
from app.schemas import DeliveryOut, SenderOut

DeliverySort = Literal["received_at", "external_id", "product", "status", "value_count"]
_SORT_COLUMNS = {
    "received_at": IngestionDelivery.received_at,
    "external_id": IngestionDelivery.external_id,
    "product": IngestionDelivery.product,
    "status": IngestionDelivery.status,
    "value_count": IngestionDelivery.value_count,
}


def sender_list(db: Session, user: User) -> list[SenderOut]:
    """The organisation's senders, oldest first."""
    found = db.scalars(
        select(IngestionSender)
        .where(IngestionSender.organisation_id == user.organisation_id)
        .order_by(IngestionSender.created_at, IngestionSender.id)
    ).all()
    return [senders.out(s) for s in found]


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


def delivery_row(db: Session, delivery: IngestionDelivery) -> DeliveryRow:
    """One delivery as the list shows it: who sent it, and the submission it became."""
    sender = db.get_one(IngestionSender, delivery.sender_id)
    submission = db.get(Submission, delivery.submission_id) if delivery.submission_id else None
    return _row(
        delivery,
        sender,
        submission.reference if submission else None,
        submission.insured.legal_name if submission else None,
    )


def delivery_page(
    db: Session,
    user: User,
    status_filter: list[DeliveryStatus] | None,
    sender_id: uuid.UUID | None,
    q: str | None,
    sort: DeliverySort,
    order: Literal["asc", "desc"],
    page: int,
    page_size: int,
) -> DeliveryPage:
    """A page of the organisation's deliveries, searched, filtered and sorted, with how
    many wait for a person."""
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


def broker_choices(db: Session, user: User) -> list[BrokerChoice]:
    """The organisation's brokers by name."""
    found = db.scalars(
        select(Broker).where(Broker.organisation_id == user.organisation_id).order_by(Broker.name)
    ).all()
    return [BrokerChoice(id=b.id, name=b.name, email_domain=b.email_domain) for b in found]
