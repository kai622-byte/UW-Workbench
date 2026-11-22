"""a vehicle's make and model (depth contract 14, the owner, 22 November 2026)

As the schedule of vehicles prints them or a person types them: shown on the list of
vehicles, never read by a rule or a score. Both may be empty; nothing is backfilled.

Revision ID: 0028
Revises: 0027
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("vehicle", sa.Column("make", sa.String(length=100), nullable=True))
    op.add_column("vehicle", sa.Column("model", sa.String(length=100), nullable=True))


def downgrade() -> None:
    op.drop_column("vehicle", "model")
    op.drop_column("vehicle", "make")
