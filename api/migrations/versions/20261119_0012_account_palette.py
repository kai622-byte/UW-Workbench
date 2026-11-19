"""account palette: monochrome or Ciel, saved on the account beside the theme (DP19)

Revision ID: 0012
Revises: 0011
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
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
            server_default="monochrome",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("app_user", "palette")
