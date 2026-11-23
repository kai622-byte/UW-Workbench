"""The contact a follow-up is written to (depth contract 15, F8): the submission's
producer; with none, its office; with none, its broker. Exactly one level, as the
`follow_up` record holds it (`ck_follow_up_one_contact`): a producer is one contact
however a file records its office."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import ColumnElement, and_
from sqlalchemy.orm import Session

from app.models import Broker, BrokerOffice, FollowUp, Producer, Submission


@dataclass(frozen=True)
class Contact:
    broker_id: uuid.UUID
    office_id: uuid.UUID | None = None
    producer_id: uuid.UUID | None = None


def of(submission: Submission) -> Contact | None:
    """The submission's contact; None when it names no broker."""
    if submission.broker_id is None:
        return None
    if submission.producer_id is not None:
        return Contact(submission.broker_id, producer_id=submission.producer_id)
    if submission.office_id is not None:
        return Contact(submission.broker_id, office_id=submission.office_id)
    return Contact(submission.broker_id)


def of_follow_up(follow_up: FollowUp) -> Contact:
    return Contact(follow_up.broker_id, follow_up.office_id, follow_up.producer_id)


def submissions_at(contact: Contact) -> ColumnElement[bool]:
    """A filter on `Submission` for the files whose contact is `contact`."""
    if contact.producer_id is not None:
        return and_(
            Submission.broker_id == contact.broker_id,
            Submission.producer_id == contact.producer_id,
        )
    if contact.office_id is not None:
        return and_(
            Submission.broker_id == contact.broker_id,
            Submission.producer_id.is_(None),
            Submission.office_id == contact.office_id,
        )
    return and_(
        Submission.broker_id == contact.broker_id,
        Submission.producer_id.is_(None),
        Submission.office_id.is_(None),
    )


def follow_ups_at(contact: Contact) -> ColumnElement[bool]:
    """A filter on `FollowUp` for the follow-ups written to `contact`."""
    return and_(
        FollowUp.broker_id == contact.broker_id,
        FollowUp.office_id.is_(None)
        if contact.office_id is None
        else FollowUp.office_id == contact.office_id,
        FollowUp.producer_id.is_(None)
        if contact.producer_id is None
        else FollowUp.producer_id == contact.producer_id,
    )


def words(db: Session, contact: Contact) -> str:
    """The contact in words: "Dana Reyes at Calloway Risk", "the Austin office of
    Calloway Risk", or the broker's name."""
    broker = db.get(Broker, contact.broker_id)
    broker_name = broker.name if broker else "the broker"
    if contact.producer_id is not None:
        producer = db.get(Producer, contact.producer_id)
        if producer is not None and producer.name:
            return f"{producer.name} at {broker_name}"
    if contact.office_id is not None:
        office = db.get(BrokerOffice, contact.office_id)
        if office is not None and office.name:
            return f"the {office.name} office of {broker_name}"
    return broker_name


def greeting(db: Session, contact: Contact) -> str:
    """ "Hello Dana," for a producer; "Hello," for an office or a broker."""
    if contact.producer_id is not None:
        producer = db.get(Producer, contact.producer_id)
        first = (producer.name.split()[0] if producer and producer.name else "").strip()
        if first:
            return f"Hello {first},"
    return "Hello,"
