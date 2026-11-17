"""Outside ingestion products that deliver submissions as structured data (plan 9a)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.enums import DeliveryStatus
from app.models.base import Base, IdMixin, TenantMixin, TimestampMixin, text_enum


class IngestionSender(Base, IdMixin, TenantMixin, TimestampMixin):
    """Who may deliver. The key is shown once and stored only as a hash."""

    __tablename__ = "ingestion_sender"
    __table_args__ = (UniqueConstraint("key_prefix"),)

    name: Mapped[str] = mapped_column(String(200))
    product: Mapped[str] = mapped_column(String(200))
    key_prefix: Mapped[str] = mapped_column(String(16))
    key_hash: Mapped[str] = mapped_column(String(200))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    last_delivery_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class IngestionDelivery(Base, IdMixin, TenantMixin):
    """One delivery as received, stored unchanged."""

    __tablename__ = "ingestion_delivery"
    # A repeat of the sender's own reference is not taken in twice.
    __table_args__ = (UniqueConstraint("sender_id", "external_id"),)

    sender_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ingestion_sender.id"), index=True)
    external_id: Mapped[str] = mapped_column(String(200))
    product: Mapped[str] = mapped_column(String(200))
    product_version: Mapped[str | None] = mapped_column(String(100))
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    storage_key: Mapped[str] = mapped_column(String(500))
    sha256: Mapped[str] = mapped_column(String(64))
    status: Mapped[DeliveryStatus] = mapped_column(
        text_enum(DeliveryStatus, "delivery_status"), default=DeliveryStatus.RECEIVED
    )
    findings: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    error: Mapped[str | None] = mapped_column(Text)
    value_count: Mapped[int] = mapped_column(Integer, default=0)
    submission_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("submission.id", ondelete="SET NULL"), index=True
    )
