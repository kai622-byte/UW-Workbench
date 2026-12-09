"""Migrations are written only in contract steps, one after another (AGENTS.md)."""

from __future__ import annotations

from collections.abc import Callable

from alembic import command
from alembic.script import ScriptDirectory
from app.seed import _alembic_config
from sqlalchemy import Engine, text


def test_migrations_have_one_head() -> None:
    # Two heads mean two branches each added a migration after the same one. Rebase the
    # later branch and renumber its migration to follow the other.
    heads = ScriptDirectory.from_config(_alembic_config()).get_heads()
    assert len(heads) == 1, f"Alembic has {len(heads)} heads: {sorted(heads)}"


def test_every_migration_goes_down_from_the_seeded_book_and_up_again(
    engine: Engine, restore_seeded_book: Callable[[], None]
) -> None:
    """The whole chain, down to base with the seeded book's rows in it and back to head."""
    config = _alembic_config()
    (head,) = ScriptDirectory.from_config(config).get_heads()

    def one(sql: str) -> object:
        with engine.connect() as connection:
            return connection.execute(text(sql)).scalar()

    try:
        command.downgrade(config, "base")
        assert one("SELECT to_regclass('submission')") is None
        assert one("SELECT count(*) FROM alembic_version") == 0
        command.upgrade(config, "head")
        assert one("SELECT version_num FROM alembic_version") == head
        assert one("SELECT count(*) FROM submission") == 0
    finally:
        restore_seeded_book()


def test_0007_moves_retired_stages_both_ways(
    engine: Engine, restore_seeded_book: Callable[[], None]
) -> None:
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
        restore_seeded_book()


def test_0009_makes_a_zero_amount_with_no_fact_missing(
    engine: Engine, restore_seeded_book: Callable[[], None]
) -> None:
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
        restore_seeded_book()


def test_0018_carries_liability_exposures_over(
    engine: Engine, restore_seeded_book: Callable[[], None]
) -> None:
    """`liability_exposure` becomes `exposure` (exposure research 6.1): its rows, facts and
    rules are kept, as general liability, with `measure` and `amount`."""
    config = _alembic_config()
    try:
        command.downgrade(config, "0017")
        with engine.begin() as connection:
            row = connection.execute(
                text(
                    "SELECT id, organisation_id, exposure_basis, exposure_amount"
                    " FROM liability_exposure ORDER BY class_code LIMIT 1"
                )
            ).one()
            version_id = connection.execute(
                text("SELECT id FROM config_version WHERE kind = 'appetite_rules' LIMIT 1")
            ).scalar_one()
            connection.execute(
                text(
                    "INSERT INTO rule (id, organisation_id, version_id, ordinal, name, rule_set,"
                    " applies_to, conditions, outcome, message, origin, decision, edited)"
                    " VALUES (gen_random_uuid(), :org, :version, 9999, 'Migrated', 'Tests',"
                    " 'liability_exposure',"
                    ' \'[{"field": "exposure_amount", "is": "greater_than", "value": 1}]\','
                    " 'flag', 'Test', 'manual', 'undecided', false)"
                ),
                {"org": row.organisation_id, "version": version_id},
            )
        command.upgrade(config, "0018")
        with engine.connect() as connection:
            moved = connection.execute(
                text("SELECT line, measure, amount FROM exposure WHERE id = :id"), {"id": row.id}
            ).one()
            fact_fields = set(
                connection.execute(
                    text("SELECT field FROM fact WHERE subject_id = :id"), {"id": row.id}
                ).scalars()
            )
            rule = connection.execute(
                text("SELECT applies_to, conditions FROM rule WHERE ordinal = 9999")
            ).one()
        assert (moved.line, moved.measure, moved.amount) == (
            "general_liability",
            row.exposure_basis,
            row.exposure_amount,
        )
        assert "measure" in fact_fields and "exposure_basis" not in fact_fields
        assert rule.applies_to == "exposure"
        assert rule.conditions[0]["field"] == "amount"
    finally:
        restore_seeded_book()


def test_0019_makes_each_insured_its_submissions_first_named_insured(
    engine: Engine, restore_seeded_book: Callable[[], None]
) -> None:
    config = _alembic_config()
    try:
        command.downgrade(config, "0018")
        command.upgrade(config, "0019")
        with engine.connect() as connection:
            submissions = connection.execute(text("SELECT count(*) FROM submission")).scalar_one()
            first = connection.execute(
                text("SELECT count(*) FROM named_insured WHERE relation = 'first_named'")
            ).scalar_one()
            facts = connection.execute(
                text(
                    "SELECT count(*) FROM fact WHERE subject_type = 'named_insured'"
                    " AND field = 'name'"
                )
            ).scalar_one()
        assert first == submissions
        assert facts > 0
    finally:
        restore_seeded_book()


def test_0029_gives_the_tick_numbers_their_defaults_and_goes_back_down(
    engine: Engine, restore_seeded_book: Callable[[], None]
) -> None:
    """Settings that exist take the four new numbers' defaults, a brief written before
    takes an empty standing picture, and the follow-up tables come and go."""
    config = _alembic_config()

    def rows(sql: str, **params: object) -> list[tuple[object, ...]]:
        with engine.connect() as connection:
            return [tuple(row) for row in connection.execute(text(sql), params)]

    numbers = "follow_up_limit, broker_contact_days, quiet_days, effective_soon_days"
    tables = (
        "SELECT tablename FROM pg_tables WHERE tablename IN ('follow_up', 'follow_up_file')"
        " ORDER BY tablename"
    )
    try:
        command.downgrade(config, "0028")
        assert rows(tables) == []
        assert not rows(
            "SELECT column_name FROM information_schema.columns"
            " WHERE table_name = 'brief' AND column_name = 'standing'"
        )
        with engine.begin() as connection:
            brief_id = connection.execute(
                text(
                    "INSERT INTO brief (id, organisation_id, user_id, for_date)"
                    " SELECT gen_random_uuid(), organisation_id, id, DATE '2026-11-20'"
                    " FROM app_user ORDER BY email LIMIT 1 RETURNING id"
                )
            ).scalar_one()
        command.upgrade(config, "0029")
        assert rows(tables) == [("follow_up",), ("follow_up_file",)]
        assert rows(f"SELECT {numbers} FROM tick_settings") == [(2, 7, 5, 14)]
        assert rows("SELECT standing FROM brief WHERE id = :id", id=brief_id) == [({},)]
    finally:
        restore_seeded_book()
