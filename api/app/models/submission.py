"""The submission and what it describes: documents, exposures and losses."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from geoalchemy2 import Geography
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, deferred, mapped_column, relationship

from app.enums import ConstructionType, DocumentType, ExposureBasis, Line, LossStatus, Stage
from app.models.base import Base, IdMixin, TenantMixin, TimestampMixin, text_enum
from app.models.market import AddressMixin, Broker, Insured, Producer
from app.models.org import User

_LINES = ", ".join(f"'{line.value}'" for line in Line)


class Submission(Base, IdMixin, TenantMixin, TimestampMixin):
    __tablename__ = "submission"
    __table_args__ = (
        UniqueConstraint("organisation_id", "reference"),
        CheckConstraint(
            f"cardinality(lines) > 0 AND lines <@ ARRAY[{_LINES}]::varchar[]", name="lines_valid"
        ),
        Index("ix_submission_organisation_id_stage", "organisation_id", "stage"),
    )

    reference: Mapped[str] = mapped_column(String(30))
    insured_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("insured.id"), index=True)
    broker_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("broker.id"), index=True)
    producer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("producer.id"))
    lines: Mapped[list[str]] = mapped_column(ARRAY(String(40)))
    effective_date: Mapped[date | None] = mapped_column(Date)
    expiration_date: Mapped[date | None] = mapped_column(Date)
    stage: Mapped[Stage] = mapped_column(text_enum(Stage, "stage"), default=Stage.RECEIVED)
    stage_entered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    assigned_underwriter_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id"), index=True
    )
    prior_carrier: Mapped[str | None] = mapped_column(String(200))
    # The email that started it: message_id, sender, recipient, subject, body, received_at.
    originating_email: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # Limits and deductibles the broker asked for, by line.
    requested_coverage: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)

    insured: Mapped[Insured] = relationship(lazy="joined")
    broker: Mapped[Broker] = relationship(lazy="joined")
    producer: Mapped[Producer | None] = relationship(lazy="joined")
    assigned_underwriter: Mapped[User | None] = relationship(lazy="joined")
    locations: Mapped[list[Location]] = relationship(
        back_populates="submission", order_by="Location.number"
    )
    liability_exposures: Mapped[list[LiabilityExposure]] = relationship(
        order_by="LiabilityExposure.class_code"
    )
    losses: Mapped[list[Loss]] = relationship(order_by="Loss.date_of_loss.desc()")
    documents: Mapped[list[Document]] = relationship(order_by="Document.created_at")


class Document(Base, IdMixin, TenantMixin, TimestampMixin):
    """An original file, kept unchanged in object storage."""

    __tablename__ = "document"

    submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("submission.id", ondelete="CASCADE"), index=True
    )
    type: Mapped[DocumentType] = mapped_column(
        text_enum(DocumentType, "document_type"), default=DocumentType.UNKNOWN
    )
    filename: Mapped[str] = mapped_column(String(300))
    content_type: Mapped[str] = mapped_column(String(100))
    storage_key: Mapped[str] = mapped_column(String(500))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    page_count: Mapped[int | None] = mapped_column(Integer)

    pages: Mapped[list[DocumentPage]] = relationship(order_by="DocumentPage.page_number")


class DocumentPage(Base, IdMixin, TenantMixin):
    """Page text, so a quoted piece of evidence can be checked against its page."""

    __tablename__ = "document_page"
    __table_args__ = (UniqueConstraint("document_id", "page_number"),)

    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("document.id", ondelete="CASCADE"), index=True
    )
    page_number: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)


class Location(Base, IdMixin, TenantMixin, TimestampMixin, AddressMixin):
    __tablename__ = "location"
    __table_args__ = (
        UniqueConstraint("submission_id", "number"),
        Index("ix_location_geog", "geog", postgresql_using="gist"),
    )

    submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("submission.id", ondelete="CASCADE"), index=True
    )
    number: Mapped[int] = mapped_column(Integer)
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    # PostGIS point derived from latitude and longitude, for accumulation queries (M5).
    geog: Mapped[Any] = deferred(
        mapped_column(
            Geography("POINT", srid=4326, spatial_index=False),
            Computed(
                "ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)::geography", persisted=True
            ),
        )
    )

    submission: Mapped[Submission] = relationship(back_populates="locations")
    buildings: Mapped[list[Building]] = relationship(
        back_populates="location", order_by="Building.number", lazy="selectin"
    )


class Building(Base, IdMixin, TenantMixin, TimestampMixin):
    __tablename__ = "building"
    __table_args__ = (
        UniqueConstraint("location_id", "number"),
        CheckConstraint("protection_class BETWEEN 1 AND 10", name="protection_class_range"),
    )

    location_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("location.id", ondelete="CASCADE"), index=True
    )
    number: Mapped[int] = mapped_column(Integer)
    description: Mapped[str | None] = mapped_column(String(200))
    construction_type: Mapped[ConstructionType | None] = mapped_column(
        text_enum(ConstructionType, "construction_type")
    )
    occupancy: Mapped[str | None] = mapped_column(String(200))
    year_built: Mapped[int | None] = mapped_column(Integer)
    stories: Mapped[int | None] = mapped_column(Integer)
    square_feet: Mapped[int | None] = mapped_column(Integer)
    protection_class: Mapped[int | None] = mapped_column(Integer)
    sprinklered: Mapped[bool | None] = mapped_column(Boolean)
    building_value: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    contents_value: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    business_income_value: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))

    location: Mapped[Location] = relationship(back_populates="buildings")

    @property
    def total_insured_value(self) -> Decimal:
        return (
            (self.building_value or Decimal(0))
            + (self.contents_value or Decimal(0))
            + (self.business_income_value or Decimal(0))
        )


class LiabilityExposure(Base, IdMixin, TenantMixin, TimestampMixin):
    __tablename__ = "liability_exposure"

    submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("submission.id", ondelete="CASCADE"), index=True
    )
    class_code: Mapped[str] = mapped_column(String(20))
    class_description: Mapped[str | None] = mapped_column(String(300))
    exposure_basis: Mapped[ExposureBasis] = mapped_column(
        text_enum(ExposureBasis, "exposure_basis")
    )
    exposure_amount: Mapped[Decimal] = mapped_column(Numeric(16, 2))


class Loss(Base, IdMixin, TenantMixin, TimestampMixin):
    __tablename__ = "loss"

    submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("submission.id", ondelete="CASCADE"), index=True
    )
    line: Mapped[Line] = mapped_column(text_enum(Line, "line"))
    policy_year: Mapped[int] = mapped_column(Integer)
    carrier: Mapped[str | None] = mapped_column(String(200))
    claim_number: Mapped[str | None] = mapped_column(String(60))
    date_of_loss: Mapped[date | None] = mapped_column(Date)
    description: Mapped[str | None] = mapped_column(String(500))
    paid: Mapped[Decimal] = mapped_column(Numeric(16, 2), default=Decimal(0))
    reserved: Mapped[Decimal] = mapped_column(Numeric(16, 2), default=Decimal(0))
    status: Mapped[LossStatus] = mapped_column(text_enum(LossStatus, "loss_status"))
