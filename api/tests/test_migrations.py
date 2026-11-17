"""Migrations are written only in contract steps, one after another (AGENTS.md)."""

from __future__ import annotations

from alembic import command
from alembic.script import ScriptDirectory
from app.seed import _alembic_config
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session
from uw_synth import Dataset


def _rebuild(engine: Engine, dataset: Dataset) -> None:
    """A round trip down and up loses what the older schema could not hold (new roles,
    new lines): rebuild and reseed, so the tests after these see the seeded book."""
    from app.seed import seed

    config = _alembic_config()
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    with Session(engine) as session:
        seed(session, dataset)
        session.commit()


def test_migrations_have_one_head() -> None:
    # Two heads mean two branches each added a migration after the same one. Rebase the
    # later branch and renumber its migration to follow the other.
    heads = ScriptDirectory.from_config(_alembic_config()).get_heads()
    assert len(heads) == 1, f"Alembic has {len(heads)} heads: {sorted(heads)}"


def test_0007_moves_retired_stages_both_ways(engine: Engine, dataset: Dataset) -> None:
    """Rows in "rated" or "quoted" become "ready_for_rating", and back on a downgrade."""
    config = _alembic_config()

    def stage_of(submission_id: object) -> str:
        with engine.connect() as connection:
            return str(
                connection.execute(
                    text("SELECT stage FROM submission WHERE id = :id"), {"id": submission_id}
                ).scalar_one()
            )

    def set_stage(submission_id: object, stage: str) -> None:
        with engine.begin() as connection:
            connection.execute(
                text("UPDATE submission SET stage = :stage WHERE id = :id"),
                {"stage": stage, "id": submission_id},
            )

    with engine.connect() as connection:
        submission_id = connection.execute(
            text("SELECT id FROM submission ORDER BY reference LIMIT 1")
        ).scalar_one()
    try:
        command.downgrade(config, "0006")
        set_stage(submission_id, "quoted")
        command.upgrade(config, "0007")
        assert stage_of(submission_id) == "ready_for_rating"
        command.downgrade(config, "0006")
        assert stage_of(submission_id) == "quoted"
    finally:
        _rebuild(engine, dataset)


def test_0009_makes_a_zero_amount_with_no_fact_missing(engine: Engine, dataset: Dataset) -> None:
    config = _alembic_config()
    with engine.connect() as connection:
        loss_id = connection.execute(
            text("SELECT id FROM loss ORDER BY claim_number LIMIT 1")
        ).scalar_one()
    try:
        command.downgrade(config, "0008")
        with engine.begin() as connection:
            connection.execute(text("UPDATE loss SET paid = 0 WHERE id = :id"), {"id": loss_id})
            connection.execute(
                text("DELETE FROM fact WHERE subject_id = :id AND field = 'paid'"), {"id": loss_id}
            )
        command.upgrade(config, "0009")
        with engine.connect() as connection:
            now = connection.execute(
                text("SELECT paid FROM loss WHERE id = :id"), {"id": loss_id}
            ).scalar_one()
        assert now is None
    finally:
        _rebuild(engine, dataset)
