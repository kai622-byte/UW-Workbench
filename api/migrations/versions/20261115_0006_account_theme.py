"""account theme: light, dark or match the device, saved on each person's account

Everyone starts on "device", which follows the light or dark setting of whatever
they are using.

Revision ID: 0006
Revises: 0005
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "app_user",
        sa.Column(
            "theme",
            sa.Enum(
                "light",
                "dark",
                "device",
                name="theme",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            server_default="device",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("app_user", "theme")
