"""Brokers, producers and insureds."""

from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import Boolean, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, IdMixin, TenantMixin, TimestampMixin


class AddressMixin:
    street: Mapped[str] = mapped_column(String(200))
    city: Mapped[str] = mapped_column(String(100))
    state: Mapped[str] = mapped_column(String(2))
    postal_code: Mapped[str] = mapped_column(String(10))
    county: Mapped[str | None] = mapped_column(String(100))


class Broker(Base, IdMixin, TenantMixin, TimestampMixin, AddressMixin):
    __tablename__ = "broker"

    name: Mapped[str] = mapped_column(String(200), index=True)
    appointed: Mapped[bool] = mapped_column(Boolean)
    email_domain: Mapped[str | None] = mapped_column(String(255))

    producers: Mapped[list[Producer]] = relationship(back_populates="broker")


class Producer(Base, IdMixin, TenantMixin, TimestampMixin):
    __tablename__ = "producer"

    broker_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("broker.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(320), index=True)
    phone: Mapped[str | None] = mapped_column(String(40))

    broker: Mapped[Broker] = relationship(back_populates="producers")


class Insured(Base, IdMixin, TenantMixin, TimestampMixin, AddressMixin):
    """The target of duplicate matching in clearance (M2)."""

    __tablename__ = "insured"

    # Unknown until the application has been read, for a submission that came in by email.
    street: Mapped[str | None] = mapped_column(String(200))  # type: ignore[assignment]
    city: Mapped[str | None] = mapped_column(String(100))  # type: ignore[assignment]
    state: Mapped[str | None] = mapped_column(String(2))  # type: ignore[assignment]
    postal_code: Mapped[str | None] = mapped_column(String(10))  # type: ignore[assignment]

    legal_name: Mapped[str] = mapped_column(String(300), index=True)
    dba: Mapped[str | None] = mapped_column(String(300))
    tax_id: Mapped[str | None] = mapped_column(String(20), index=True)
    industry_code: Mapped[str | None] = mapped_column(String(10))  # NAICS
    # The SIC code as given; it decides the industry type (contract P6).
    sic_code: Mapped[str | None] = mapped_column(String(4), index=True)
    # Set at clearance when this record is an insured the workbench already knows.
    same_as_insured_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("insured.id"))
    industry_description: Mapped[str | None] = mapped_column(String(300))
    year_established: Mapped[int | None] = mapped_column(Integer)
    annual_revenue: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    annual_payroll: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    employees: Mapped[int | None] = mapped_column(Integer)
