"""continuous inbox: who forwarded an email, and when each mailbox was last checked

An email forwarded to the central mailbox keeps the original sender in `sender`
and the person who forwarded it in `forwarded_by`. `mailbox_status` holds one row
per watched mailbox with its last check, shown on the Intake page.

Revision ID: 0005
Revises: 0004
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "mailbox_status",
        sa.Column("address", sa.String(length=320), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("taken", sa.Integer(), nullable=False),
        sa.Column("last_taken_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organisation_id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_mailbox_status_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mailbox_status")),
        sa.UniqueConstraint(
            "organisation_id", "address", name=op.f("uq_mailbox_status_organisation_id")
        ),
    )
    op.create_index(
        op.f("ix_mailbox_status_organisation_id"),
        "mailbox_status",
        ["organisation_id"],
        unique=False,
    )
    op.add_column("inbound_email", sa.Column("forwarded_by", sa.String(length=320), nullable=True))


def downgrade() -> None:
    op.drop_column("inbound_email", "forwarded_by")
    op.drop_index(op.f("ix_mailbox_status_organisation_id"), table_name="mailbox_status")
    op.drop_table("mailbox_status")
