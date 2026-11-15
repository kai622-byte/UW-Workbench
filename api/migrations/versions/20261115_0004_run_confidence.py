"""run confidence: how sure each extraction run was of the values it read

Adds the average confidence of a run's values and how many fell below 70%
(`app.extraction.confidence`). Runs recorded before this are filled in from the
facts they wrote.

Revision ID: 0004
Revises: 0003
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "extraction_run", sa.Column("confidence", sa.Numeric(precision=4, scale=3), nullable=True)
    )
    op.add_column(
        "extraction_run",
        sa.Column("low_confidence_count", sa.Integer(), server_default="0", nullable=False),
    )
    op.execute(
        """
        UPDATE extraction_run AS r
        SET confidence = round(f.average, 3), low_confidence_count = f.low
        FROM (
            SELECT extraction_run_id,
                   avg(confidence) AS average,
                   count(*) FILTER (WHERE confidence < 0.7) AS low
            FROM fact
            WHERE extraction_run_id IS NOT NULL
            GROUP BY extraction_run_id
        ) AS f
        WHERE f.extraction_run_id = r.id
        """
    )


def downgrade() -> None:
    op.drop_column("extraction_run", "low_confidence_count")
    op.drop_column("extraction_run", "confidence")
