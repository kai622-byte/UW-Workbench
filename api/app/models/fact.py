"""The fact with provenance: the core record (design decision 1).

A fact says "this field of this record has this value", where the value came
from, how sure we are, and whether a person has accepted it. The typed tables
(building, loss and so on) hold the current value for querying; facts hold why
that value is believed. Screens, rules and pricing check the fact's status
before relying on a value.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.enums import Evidence, FactSource, FactStatus
from app.models.base import Base, IdMixin, TenantMixin, TimestampMixin, text_enum


class Fact(Base, IdMixin, TenantMixin, TimestampMixin):
    __tablename__ = "fact"
    __table_args__ = (
        # Each kind of source must say exactly where the value came from.
        CheckConstraint(
            # A document fact names the extraction provider that read it. Page, cell and
            # quote are its evidence; a provider that gives none is marked unevidenced.
            "(source_type = 'document' AND document_id IS NOT NULL AND provider IS NOT NULL"
            " AND evidence IS NOT NULL)"
            " OR (source_type = 'provider' AND provider IS NOT NULL)"
            " OR (source_type = 'user' AND source_user_id IS NOT NULL)"
            # A delivered value names its delivery and the product that sent it.
            " OR (source_type = 'delivery' AND delivery_id IS NOT NULL AND provider IS NOT NULL"
            " AND evidence IS NOT NULL)",
            name="source_complete",
        ),
        CheckConstraint("confidence BETWEEN 0 AND 1", name="confidence_range"),
        # A confirmed or overridden fact records who reviewed it and when.
        CheckConstraint(
            "status = 'proposed' OR (reviewed_by_user_id IS NOT NULL AND reviewed_at IS NOT NULL)",
            name="review_recorded",
        ),
        # An override keeps the original value and needs a reason.
        CheckConstraint(
            "status <> 'overridden' OR override_reason IS NOT NULL", name="override_has_reason"
        ),
        # Only a person estimates (depth contract T8); the workbench estimates nothing.
        CheckConstraint("NOT estimated OR source_type = 'user'", name="estimated_by_a_person"),
        Index("ix_fact_subject", "subject_type", "subject_id", "field"),
    )

    submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("submission.id", ondelete="CASCADE"), index=True
    )
    # The record the fact is about, for example ("building", <id>, "construction_type").
    subject_type: Mapped[str] = mapped_column(String(40))
    subject_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    field: Mapped[str] = mapped_column(String(80))
    value: Mapped[Any] = mapped_column(JSONB)

    source_type: Mapped[FactSource] = mapped_column(text_enum(FactSource, "fact_source"))
    document_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("document.id"))
    # For a delivered value: the delivery. `provider` is then the product.
    delivery_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ingestion_delivery.id"), index=True
    )
    page: Mapped[int | None] = mapped_column(Integer)
    quote: Mapped[str | None] = mapped_column(Text)
    # Spreadsheet sources: "Sheet!B7". `page` is then the sheet's position, from 1.
    cell: Mapped[str | None] = mapped_column(String(120))
    # A data provider, or for a document fact the extraction provider and its version.
    provider: Mapped[str | None] = mapped_column(String(100))
    provider_version: Mapped[str | None] = mapped_column(String(100))
    extraction_run_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("extraction_run.id"), index=True
    )
    # The provider's own name for the value, for example "claims[3].paid".
    source_path: Mapped[str | None] = mapped_column(String(120))
    evidence: Mapped[Evidence | None] = mapped_column(text_enum(Evidence, "evidence"))
    # What the checks found wrong with it, in words a reviewer can act on.
    flags: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    source_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    # A person gave the value as their own estimate.
    estimated: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))

    confidence: Mapped[Decimal] = mapped_column(Numeric(4, 3))
    status: Mapped[FactStatus] = mapped_column(
        text_enum(FactStatus, "fact_status"), default=FactStatus.PROPOSED
    )
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # When overridden: `value` is what the reviewer set, `original_value` what was proposed.
    original_value: Mapped[Any | None] = mapped_column(JSONB)
    override_reason: Mapped[str | None] = mapped_column(Text)
