"""Migrations are written only in contract steps, one after another (AGENTS.md)."""

from __future__ import annotations

from alembic import command
from alembic.script import ScriptDirectory
from app.seed import _alembic_config
from sqlalchemy import Engine, text


def test_migrations_have_one_head() -> None:
    # Two heads mean two branches each added a migration after the same one. Rebase the
    # later branch and renumber its migration to follow the other.
    heads = ScriptDirectory.from_config(_alembic_config()).get_heads()
    assert len(heads) == 1, f"Alembic has {len(heads)} heads: {sorted(heads)}"


def test_0007_moves_retired_stages_both_ways(engine: Engine) -> None:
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
        submission_id, original = connection.execute(
            text("SELECT id, stage FROM submission ORDER BY reference LIMIT 1")
        ).one()
    try:
        command.downgrade(config, "0006")
        set_stage(submission_id, "quoted")
        command.upgrade(config, "0007")
        assert stage_of(submission_id) == "ready_for_rating"
        command.downgrade(config, "0006")
        assert stage_of(submission_id) == "quoted"
    finally:
        command.upgrade(config, "head")
        set_stage(submission_id, original)
