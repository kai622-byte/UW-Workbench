"""submission version and times: the version guard's counter, completed and closed

`version` rises with every change to a submission or its records (DP18). `completed_at`
is the hand-off ready for rating, `closed_at` the ending (DP1). Both are backfilled from
the activity log's stage changes where they can be found (the synthetic history's
import entry stands for its ending) and left empty where they cannot.

Revision ID: 0013
Revises: 0012
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ENDINGS = "('bound', 'blocked', 'declined', 'lost', 'withdrawn')"


def upgrade() -> None:
    op.add_column(
        "submission", sa.Column("version", sa.Integer(), server_default="1", nullable=False)
    )
    op.add_column(
        "submission", sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("submission", sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True))
    # The last hand-off, for a submission that got there.
    op.execute(
        """
        UPDATE submission s SET completed_at = moved.at
        FROM (
            SELECT submission_id, max(occurred_at) AS at FROM activity_event
            WHERE action = 'submission.stage_changed'
              AND details->>'to_stage' = 'ready_for_rating'
            GROUP BY submission_id
        ) moved
        WHERE moved.submission_id = s.id
        """
    )
    # The ending, for a submission that has ended.
    op.execute(
        f"""
        UPDATE submission s SET closed_at = ended.at
        FROM (
            SELECT submission_id, max(occurred_at) AS at FROM activity_event
            WHERE (action = 'submission.stage_changed' AND details->>'to_stage' IN {_ENDINGS})
               OR action = 'submission.imported'
            GROUP BY submission_id
        ) ended
        WHERE ended.submission_id = s.id AND s.stage IN {_ENDINGS}
        """
    )


def downgrade() -> None:
    op.drop_column("submission", "closed_at")
    op.drop_column("submission", "completed_at")
    op.drop_column("submission", "version")
