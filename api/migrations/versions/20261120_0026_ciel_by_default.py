"""Ciel by default: the owner, 20 November 2026

A new account starts in Ciel, and every account there is now moves to it; monochrome stays
the other choice, a person's own to make again.

Revision ID: 0026
Revises: 0025
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("app_user", "palette", server_default="ciel")
    op.execute("UPDATE app_user SET palette = 'ciel' WHERE palette = 'monochrome'")


def downgrade() -> None:
    # Each account keeps the palette it has; only a new account's default goes back.
    op.alter_column("app_user", "palette", server_default="monochrome")
