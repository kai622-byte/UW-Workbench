"""The three things the schema must get right from the start."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from app import activity
from app.enums import ActorType, FactSource, FactStatus
from app.models import ActivityEvent, Base, Fact, Location, Organisation, Submission, User
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session


def _fact(db: Session, **overrides: Any) -> Fact:
    submission = db.scalars(select(Submission).limit(1)).one()
    values: dict[str, Any] = {
        "organisation_id": submission.organisation_id,
        "submission_id": submission.id,
        "subject_type": "submission",
        "subject_id": submission.id,
        "field": "effective_date",
        "value": "2027-01-01",
        "source_type": FactSource.PROVIDER,
        "provider": "test",
        "confidence": Decimal("0.9"),
    }
    values.update(overrides)
    return Fact(**values)


def test_every_table_carries_its_organisation() -> None:
    for table in Base.metadata.sorted_tables:
        if table.name == "organisation":
            continue
        column = table.columns.get("organisation_id")
        assert column is not None, f"{table.name} has no organisation_id"
        assert not column.nullable, f"{table.name}.organisation_id is nullable"
        assert column.foreign_keys, f"{table.name}.organisation_id is not a foreign key"


def test_seed_filled_every_table_for_one_organisation(db: Session) -> None:
    organisation_id = db.scalars(select(Organisation.id)).one()
    for name in ["submission", "location", "building", "loss", "fact", "activity_event"]:
        table = Base.metadata.tables[name]
        total = db.scalar(select(func.count()).select_from(table))
        mine = db.scalar(
            select(func.count())
            .select_from(table)
            .where(table.c.organisation_id == organisation_id)
        )
        assert total and total == mine, name


# -- facts ---------------------------------------------------------------------


def test_a_fact_can_come_from_a_provider_a_user_or_a_document(db: Session) -> None:
    user = db.scalars(select(User).limit(1)).one()
    db.add(_fact(db))
    db.add(_fact(db, source_type=FactSource.USER, provider=None, source_user_id=user.id))
    db.flush()


@pytest.mark.parametrize(
    "overrides",
    [
        {"provider": None},  # a provider fact must name the provider
        {"source_type": FactSource.USER, "provider": None},  # a user fact must name the user
        # a document fact must give the document, page and quote
        {"source_type": FactSource.DOCUMENT, "provider": None, "page": 2, "quote": "TIV $1m"},
        {"confidence": Decimal("1.5")},
        {"status": FactStatus.CONFIRMED},  # confirmed without a reviewer
    ],
)
def test_a_fact_without_complete_provenance_is_rejected(
    db: Session, overrides: dict[str, Any]
) -> None:
    db.add(_fact(db, **overrides))
    with pytest.raises(IntegrityError):
        db.flush()


def test_an_override_needs_a_reason(db: Session) -> None:
    user = db.scalars(select(User).limit(1)).one()
    reviewed = {"reviewed_by_user_id": user.id, "reviewed_at": datetime.now(UTC)}
    db.add(
        _fact(
            db,
            status=FactStatus.OVERRIDDEN,
            original_value="2027-01-01",
            value="2027-02-01",
            override_reason="Broker confirmed a later start by phone",
            **reviewed,
        )
    )
    db.flush()
    db.add(_fact(db, status=FactStatus.OVERRIDDEN, **reviewed))
    with pytest.raises(IntegrityError):
        db.flush()


def test_seeded_fact_status_follows_the_stage(db: Session) -> None:
    rows = db.execute(
        select(Submission.stage, Fact.status, func.count())
        .join(Fact, Fact.submission_id == Submission.id)
        .where(Submission.reference.startswith("SUB-"))
        .group_by(Submission.stage, Fact.status)
    ).all()
    by_stage = {(stage.value, status.value) for stage, status, _ in rows}
    # The seeded book was read, cleared, triaged and handed off by each stage's own seed step, and
    # nobody has reviewed a value: everything read is still proposed.
    assert {status for _, status in by_stage} == {"proposed"}
    assert {stage for stage, _ in by_stage} <= {
        "received",
        "extracted",
        "cleared",
        "triaged",
        "in_review",
        "declined",
        "ready_for_rating",  # m2e-handoff: handed off, and some with outcomes
        "bound",
        "lost",
        "withdrawn",
    }


# -- activity log --------------------------------------------------------------


def test_activity_log_rejects_update_delete_and_truncate(db: Session) -> None:
    event_id = db.scalars(select(ActivityEvent.id).limit(1)).one()
    for statement in [
        "UPDATE activity_event SET summary = 'rewritten' WHERE id = :id",
        "DELETE FROM activity_event WHERE id = :id",
        # CASCADE, so the event record that refers to it is what refuses (also append-only).
        "TRUNCATE activity_event CASCADE",
    ]:
        with pytest.raises(DBAPIError, match="append-only"), db.begin_nested():
            db.execute(text(statement), {"id": event_id})
    assert db.get(ActivityEvent, event_id) is not None


def test_a_logged_submission_cannot_be_deleted(db: Session) -> None:
    submission_id = db.scalars(select(Submission.id).limit(1)).one()
    with pytest.raises(DBAPIError), db.begin_nested():
        db.execute(text("DELETE FROM submission WHERE id = :id"), {"id": submission_id})


def test_log_records_people_and_machines(db: Session) -> None:
    submission = db.scalars(select(Submission).limit(1)).one()
    common: dict[str, Any] = {
        "organisation_id": submission.organisation_id,
        "subject_type": "submission",
        "subject_id": submission.id,
        "submission_id": submission.id,
    }
    model_event = activity.record(
        db,
        action="fact.proposed",
        summary="Extracted 14 values",
        actor_type=ActorType.MODEL,
        actor_label="extractor",
        details={"model": "example-model", "prompt_version": "3"},
        **common,
    )
    db.flush()
    assert model_event.actor_type is ActorType.MODEL
    assert model_event.occurred_at is not None
    with pytest.raises(ValueError):
        activity.record(db, action="x", summary="nobody did this", **common)

    kinds = set(db.scalars(select(ActivityEvent.actor_type).distinct()))
    assert {ActorType.SYSTEM, ActorType.MODEL} <= kinds


def test_every_seeded_submission_has_a_history(db: Session) -> None:
    without = db.scalar(
        select(func.count())
        .select_from(Submission)
        .where(
            ~select(ActivityEvent.id).where(ActivityEvent.submission_id == Submission.id).exists()
        )
    )
    assert without == 0


# -- geography -----------------------------------------------------------------


def test_locations_have_a_postgis_point(db: Session) -> None:
    location = db.scalars(select(Location).limit(1)).one()
    longitude, latitude = db.execute(
        text("SELECT ST_X(geog::geometry), ST_Y(geog::geometry) FROM location WHERE id = :id"),
        {"id": location.id},
    ).one()
    assert (longitude, latitude) == (location.longitude, location.latitude)
    nearby = db.scalar(
        text(
            "SELECT count(*) FROM location WHERE ST_DWithin(geog,"
            " (SELECT geog FROM location WHERE id = :id), 50000)"
        ),
        {"id": location.id},
    )
    assert nearby >= 1
    assert isinstance(location.id, uuid.UUID)
