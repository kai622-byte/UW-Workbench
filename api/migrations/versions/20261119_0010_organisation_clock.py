"""organisation clock: the organisation's time zone and a settable "today"

The brief's hour, windows and day counts are reckoned in the organisation's time zone
(depth contract DP16). On a review link an administrator may move "today" forward
(DP17); `today_override` holds it and is read only through `app.clock`.

Revision ID: 0010
Revises: 0009
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "organisation",
        sa.Column(
            "timezone", sa.String(length=60), server_default="America/New_York", nullable=False
        ),
    )
    op.add_column("organisation", sa.Column("today_override", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("organisation", "today_override")
    op.drop_column("organisation", "timezone")
