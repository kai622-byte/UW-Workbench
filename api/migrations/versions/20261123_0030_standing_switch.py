"""a switch for file status and follow-ups (depth contract 18, the owner, 23 November 2026)

`tick_settings` gains `standing_and_follow_ups`: one switch for the organisation, on by
default, so a row that exists stays on and an organisation with no row reads as on. Off,
the tick prepares no follow-up and writes no standing picture (`app.followups.switch`).

Revision ID: 0030
Revises: 0029
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0030"
down_revision: str | None = "0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tick_settings",
        sa.Column(
            "standing_and_follow_ups", sa.Boolean(), server_default=sa.true(), nullable=False
        ),
    )


def downgrade() -> None:
    op.drop_column("tick_settings", "standing_and_follow_ups")
