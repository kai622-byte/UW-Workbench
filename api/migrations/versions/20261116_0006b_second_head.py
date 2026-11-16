"""Deliberately a second head, to show CI refuses it. Never merged.

Revision ID: 0006b
Revises: 0005
"""

from collections.abc import Sequence

revision: str = "0006b"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
