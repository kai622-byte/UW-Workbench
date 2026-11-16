"""Migrations are written only in contract steps, one after another (AGENTS.md)."""

from __future__ import annotations

from alembic.script import ScriptDirectory
from app.seed import _alembic_config


def test_migrations_have_one_head() -> None:
    # Two heads mean two branches each added a migration after the same one. Rebase the
    # later branch and renumber its migration to follow the other.
    heads = ScriptDirectory.from_config(_alembic_config()).get_heads()
    assert len(heads) == 1, f"Alembic has {len(heads)} heads: {sorted(heads)}"
