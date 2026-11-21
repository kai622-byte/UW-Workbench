"""drop the palette: one set of colours (the owner, 20 and 21 November 2026)

The redesign has one navy theme and one way of drawing the exception signals, so the
palette a person could choose goes and nothing takes its place. Light or dark stays.

Revision ID: 0027
Revises: 0026
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0027"
down_revision: str | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Dropping the column drops its CHECK (ck_app_user_palette) with it.
    op.drop_column("app_user", "palette")


def downgrade() -> None:
    # The palette comes back as it stood after 0026: Ciel for every account and by default.
    op.add_column(
        "app_user",
        sa.Column(
            "palette",
            sa.Enum(
                "monochrome",
                "ciel",
                name="palette",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            server_default="ciel",
            nullable=False,
        ),
    )
