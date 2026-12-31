"""The records of depth contract 15: the tick's four new numbers, a brief's standing
picture, and one follow-up not yet copied for a user and a broker contact."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from app.enums import RoleKey
from app.followups import records
from app.models import (
    Broker,
    BrokerOffice,
    FollowUp,
    FollowUpFile,
    Producer,
    Submission,
    TickSettings,
    User,
)
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

NEW_NUMBERS = ("follow_up_limit", "broker_contact_days", "quiet_days", "effective_soon_days")


def _follow_up(db: Session, user: User, broker: Broker, **contact: Any) -> FollowUp:
    row = FollowUp(
        organisation_id=user.organisation_id,
        user_id=user.id,
        broker_id=broker.id,
        body="Text",
        **contact,
    )
    db.add(row)
    db.flush()
    return row


def _refused(db: Session, user: User, broker: Broker, **contact: Any) -> bool:
    try:
        with db.begin_nested():
            _follow_up(db, user, broker, **contact)
    except IntegrityError:
        return True
    return False


def test_one_follow_up_not_yet_copied_for_a_user_and_a_contact(db: Session, person: Any) -> None:
    user = person(RoleKey.UNDERWRITER)
    broker = db.scalars(select(Broker).order_by(Broker.name)).first()
    assert broker is not None
    first = _follow_up(db, user, broker)
    # The broker alone, with no office and no producer, is one contact: empty is one value.
    assert _refused(db, user, broker)
    first.copied_at = datetime.now(UTC)
    first.copied_by_user_id = user.id
    db.flush()
    second = _follow_up(db, user, broker)
    assert _refused(db, user, broker)
    # One removed is no longer the one waiting to be copied.
    second.removed_at = datetime.now(UTC)
    db.flush()
    _follow_up(db, user, broker)


def test_only_its_own_organisation_reads_a_follow_up_that_was_removed(
    db: Session, person: Any
) -> None:
    broker = db.scalars(select(Broker).order_by(Broker.name)).first()
    assert broker is not None
    row = _follow_up(db, person(RoleKey.UNDERWRITER), broker, removed_at=datetime.now(UTC))

    def read(org: uuid.UUID) -> list[uuid.UUID]:
        found = select(FollowUp.id).where(FollowUp.id == row.id, records.readable(org))
        return list(db.scalars(found))

    assert read(row.organisation_id) == [row.id]
    assert read(uuid.uuid4()) == []


def test_each_office_and_producer_is_a_contact_of_its_own(db: Session, person: Any) -> None:
    user = person(RoleKey.UNDERWRITER)
    producer = db.scalars(
        select(Producer).where(Producer.office_id.is_not(None)).order_by(Producer.name)
    ).first()
    assert producer is not None and producer.office_id is not None
    office = db.get_one(BrokerOffice, producer.office_id)
    broker = db.get_one(Broker, office.broker_id)
    _follow_up(db, user, broker)
    _follow_up(db, user, broker, office_id=office.id)
    _follow_up(db, user, broker, producer_id=producer.id)
    assert _refused(db, user, broker, office_id=office.id)
    assert _refused(db, user, broker, producer_id=producer.id)
    # A contact is one level: a producer is not also held with an office, so one producer
    # is one contact however its files record their office.
    assert _refused(db, user, broker, office_id=office.id, producer_id=producer.id)
    # Another underwriter writing to the same contact has a follow-up of their own.
    other = next(
        u
        for u in db.scalars(select(User).order_by(User.email))
        if RoleKey.UNDERWRITER in u.role_keys and u.id != user.id
    )
    _follow_up(db, other, broker, producer_id=producer.id)


def test_copied_and_by_whom_are_set_together(db: Session, person: Any) -> None:
    user = person(RoleKey.UNDERWRITER)
    broker = db.scalars(select(Broker).order_by(Broker.name)).first()
    assert broker is not None
    assert _refused(db, user, broker, copied_at=datetime.now(UTC))
    assert _refused(db, user, broker, copied_by_user_id=user.id)
    _follow_up(db, user, broker, copied_at=datetime.now(UTC), copied_by_user_id=user.id)


def test_a_file_is_named_once_in_a_follow_up_from_step_one(db: Session, person: Any) -> None:
    user = person(RoleKey.UNDERWRITER)
    broker = db.scalars(select(Broker).order_by(Broker.name)).first()
    submission = db.scalars(select(Submission).order_by(Submission.reference)).first()
    assert broker is not None and submission is not None
    row = _follow_up(db, user, broker)

    def named(step: int) -> bool:
        try:
            with db.begin_nested():
                db.add(
                    FollowUpFile(
                        organisation_id=user.organisation_id,
                        follow_up_id=row.id,
                        submission_id=submission.id,
                        step=step,
                        items=[],
                    )
                )
                db.flush()
        except IntegrityError:
            return False
        return True

    assert not named(0)
    assert named(1)
    assert not named(2)


@pytest.mark.parametrize("column", NEW_NUMBERS)
def test_each_new_number_of_the_tick_is_one_or_more(db: Session, column: str) -> None:
    settings = db.scalars(select(TickSettings)).one()
    with pytest.raises(IntegrityError), db.begin_nested():
        setattr(settings, column, 0)
        db.flush()
