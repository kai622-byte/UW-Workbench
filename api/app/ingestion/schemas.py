"""Shapes only this stage's routes return, built from the contract's (contract section 7)."""

from __future__ import annotations

import uuid

from pydantic import BaseModel

from app.schemas import DeliveryOut


class DeliveryRow(DeliveryOut):
    """A delivery as the list shows it: who sent it, and what it became."""

    sender_id: uuid.UUID
    sender_name: str
    submission_reference: str | None
    insured_name: str | None
    # A delivery waiting for a person (an unknown broker contact).
    waiting: bool


class DeliveryPage(BaseModel):
    items: list[DeliveryRow]
    total: int
    page: int
    page_size: int
    # How many deliveries wait for a person, whatever the filter.
    waiting: int


class TakeInAgain(BaseModel):
    """Take a waiting or failed delivery in again; name the broker if its contact is
    not known."""

    broker_id: uuid.UUID | None = None


class BrokerChoice(BaseModel):
    id: uuid.UUID
    name: str
    email_domain: str | None
