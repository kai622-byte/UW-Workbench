"""where the files stand, and paced follow-ups (depth contract 15, the owner, 22 November 2026)

`tick_settings` gains the four numbers that pace follow-ups and say when a file stands
still or is effective soon, each 1 or more; rows that exist take the defaults. `brief`
gains `standing`, the picture of the person's open files, empty on every brief written
before. `follow_up` is one text from one underwriter to one broker contact, and
`follow_up_file` the files it covers with their step. A follow-up's contact is one
level: the broker, with at most one of office and producer. For a user and a contact at
most one follow-up is neither copied nor removed: a partial unique index, NULLS NOT
DISTINCT so that an empty office or producer is read as one value. Copied and by whom
are set together.

Revision ID: 0029
Revises: 0028
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0029"
down_revision: str | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (column, default): each not null and 1 or more.
_TICK_NUMBERS = (
    ("follow_up_limit", 2),
    ("broker_contact_days", 7),
    ("quiet_days", 5),
    ("effective_soon_days", 14),
)


def upgrade() -> None:
    for column, default in _TICK_NUMBERS:
        op.add_column(
            "tick_settings",
            sa.Column(column, sa.Integer(), server_default=str(default), nullable=False),
        )
        op.create_check_constraint(
            op.f(f"ck_tick_settings_{column}_positive"), "tick_settings", f"{column} >= 1"
        )
    op.add_column(
        "brief",
        sa.Column(
            "standing",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
    )

    op.create_table(
        "follow_up",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("broker_id", sa.UUID(), nullable=False),
        sa.Column("office_id", sa.UUID(), nullable=True),
        sa.Column("producer_id", sa.UUID(), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "written_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("copied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("copied_by_user_id", sa.UUID(), nullable=True),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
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
            ["broker_id"], ["broker.id"], name=op.f("fk_follow_up_broker_id_broker")
        ),
        sa.ForeignKeyConstraint(
            ["copied_by_user_id"],
            ["app_user.id"],
            name=op.f("fk_follow_up_copied_by_user_id_app_user"),
        ),
        sa.ForeignKeyConstraint(
            ["office_id"], ["broker_office.id"], name=op.f("fk_follow_up_office_id_broker_office")
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_follow_up_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["producer_id"], ["producer.id"], name=op.f("fk_follow_up_producer_id_producer")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["app_user.id"], name=op.f("fk_follow_up_user_id_app_user")
        ),
        sa.CheckConstraint(
            "office_id IS NULL OR producer_id IS NULL", name=op.f("ck_follow_up_one_contact")
        ),
        sa.CheckConstraint(
            "(copied_at IS NULL) = (copied_by_user_id IS NULL)",
            name=op.f("ck_follow_up_copied_by_whom"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_follow_up")),
    )
    op.create_index(op.f("ix_follow_up_organisation_id"), "follow_up", ["organisation_id"])
    op.create_index(op.f("ix_follow_up_user_id"), "follow_up", ["user_id"])
    op.create_index(
        "uq_follow_up_ready",
        "follow_up",
        ["user_id", "broker_id", "office_id", "producer_id"],
        unique=True,
        postgresql_where=sa.text("copied_at IS NULL AND removed_at IS NULL"),
        postgresql_nulls_not_distinct=True,
    )

    op.create_table(
        "follow_up_file",
        sa.Column("follow_up_id", sa.UUID(), nullable=False),
        sa.Column("submission_id", sa.UUID(), nullable=False),
        sa.Column("step", sa.Integer(), nullable=False),
        sa.Column(
            "items",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organisation_id", sa.UUID(), nullable=False),
        sa.CheckConstraint("step >= 1", name=op.f("ck_follow_up_file_step_positive")),
        sa.ForeignKeyConstraint(
            ["follow_up_id"],
            ["follow_up.id"],
            name=op.f("fk_follow_up_file_follow_up_id_follow_up"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_follow_up_file_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"],
            ["submission.id"],
            name=op.f("fk_follow_up_file_submission_id_submission"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_follow_up_file")),
        sa.UniqueConstraint(
            "follow_up_id", "submission_id", name=op.f("uq_follow_up_file_follow_up_id")
        ),
    )
    op.create_index(
        op.f("ix_follow_up_file_organisation_id"), "follow_up_file", ["organisation_id"]
    )
    op.create_index(op.f("ix_follow_up_file_submission_id"), "follow_up_file", ["submission_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_follow_up_file_submission_id"), table_name="follow_up_file")
    op.drop_index(op.f("ix_follow_up_file_organisation_id"), table_name="follow_up_file")
    op.drop_table("follow_up_file")
    op.drop_index("uq_follow_up_ready", table_name="follow_up")
    op.drop_index(op.f("ix_follow_up_user_id"), table_name="follow_up")
    op.drop_index(op.f("ix_follow_up_organisation_id"), table_name="follow_up")
    op.drop_table("follow_up")
    op.drop_column("brief", "standing")
    for column, _ in reversed(_TICK_NUMBERS):
        op.drop_constraint(
            op.f(f"ck_tick_settings_{column}_positive"), "tick_settings", type_="check"
        )
        op.drop_column("tick_settings", column)
