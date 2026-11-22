"""The records of depth contract 15: the tick's four new numbers, a brief's standing
picture, and one follow-up not yet copied for a user and a broker contact."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from alembic import command
from app.enums import RoleKey
from app.models import (
    Brief,
    Broker,
    BrokerOffice,
    FollowUp,
    FollowUpFile,
    Producer,
    Submission,
    TickSettings,
    User,
)
from app.seed import _alembic_config
from sqlalchemy import Engine, select, text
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
    _follow_up(db, user, broker, office_id=office.id, producer_id=producer.id)
    assert _refused(db, user, broker, office_id=office.id)
    assert _refused(db, user, broker, office_id=office.id, producer_id=producer.id)
    # Another underwriter writing to the same contact has a follow-up of their own.
    other = next(
        u
        for u in db.scalars(select(User).order_by(User.email))
        if RoleKey.UNDERWRITER in u.role_keys and u.id != user.id
    )
    _follow_up(db, other, broker, office_id=office.id, producer_id=producer.id)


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


def test_the_migration_gives_defaults_and_goes_back_down(engine: Engine) -> None:
    """Down to 0028 and up again: the seeded settings take the four defaults, a brief
    written before takes an empty standing picture, and the two tables come and go."""
    config = _alembic_config()

    def scalars(sql: str, **params: Any) -> list[Any]:
        with engine.connect() as connection:
            return list(connection.execute(text(sql), params).scalars())

    tables = "SELECT tablename FROM pg_tables WHERE tablename IN ('follow_up', 'follow_up_file')"
    brief_id = uuid.uuid4()
    try:
        command.downgrade(config, "0028")
        assert scalars(tables) == []
        columns = scalars(
            "SELECT column_name FROM information_schema.columns"
            " WHERE table_name IN ('tick_settings', 'brief')"
        )
        assert not set(columns) & {*NEW_NUMBERS, "standing"}
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO brief (id, organisation_id, user_id, for_date)"
                    " SELECT :id, organisation_id, id, DATE '2026-11-20' FROM app_user"
                    " ORDER BY email LIMIT 1"
                ),
                {"id": brief_id},
            )
        command.upgrade(config, "0029")
        assert sorted(scalars(tables)) == ["follow_up", "follow_up_file"]
        with Session(engine) as session:
            settings = session.scalars(select(TickSettings)).one()
            assert [getattr(settings, c) for c in NEW_NUMBERS] == [2, 7, 5, 14]
            assert session.get_one(Brief, brief_id).standing == {}
    finally:
        command.upgrade(config, "head")
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM brief WHERE id = :id"), {"id": brief_id})
