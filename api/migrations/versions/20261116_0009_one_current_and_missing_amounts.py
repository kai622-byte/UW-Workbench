"""one current score, evaluation and summary per submission; missing claim amounts

A submission has at most one current score, one current evaluation of each kind and one
current summary, so a list joining "the current one" lists each submission once.

Before 0008 a claim's paid and reserved defaulted to zero when the loss run gave none.
A zero with no fact behind it was never read from anything: it becomes missing.

Revision ID: 0009
Revises: 0008
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CURRENT = (
    ("score", "ix_score_current", "uq_score_current", ["submission_id"]),
    (
        "rule_evaluation",
        "ix_rule_evaluation_current",
        "uq_rule_evaluation_current",
        ["submission_id", "kind"],
    ),
    (
        "submission_summary",
        "ix_submission_summary_current",
        "uq_submission_summary_current",
        ["submission_id"],
    ),
)


def upgrade() -> None:
    for table, old, new, columns in _CURRENT:
        op.drop_index(old, table_name=table)
        op.create_index(new, table, columns, unique=True, postgresql_where=sa.text("is_current"))
    for amount in ("paid", "reserved"):
        op.execute(
            f"UPDATE loss SET {amount} = NULL WHERE {amount} = 0 AND NOT EXISTS ("
            "SELECT 1 FROM fact WHERE fact.subject_type = 'loss'"
            f" AND fact.subject_id = loss.id AND fact.field = '{amount}')"
        )


def downgrade() -> None:
    for table, old, new, columns in _CURRENT:
        op.drop_index(new, table_name=table, postgresql_where=sa.text("is_current"))
        op.create_index(old, table, [*columns, "is_current"])
