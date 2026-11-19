"""waiting on: who a submission waits on, for what and by when

Replaces `submission.waiting_on_broker_since` and `waiting_reason` (depth contract 4.1):
each submission waiting on the broker gets an open row with party `broker`, and the two
columns go. At most one row per submission has not ended (a partial unique index).

Revision ID: 0015
Revises: 0014
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PARTIES = ("broker", "underwriter", "manager", "configuration_owner", "outside_source")
_ENDED_BY = ("reply", "delivery", "person", "tick")


def _enum(values: Sequence[str], name: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=40)


def upgrade() -> None:
    op.create_table(
        "waiting_on",
        sa.Column("submission_id", sa.UUID(), nullable=False),
        sa.Column("party", _enum(_PARTIES, "waiting_party"), nullable=False),
        sa.Column("thing", sa.Text(), nullable=True),
        sa.Column("due_on", sa.Date(), nullable=True),
        sa.Column(
            "since", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("set_by_user_id", sa.UUID(), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_by", _enum(_ENDED_BY, "waiting_ended_by"), nullable=True),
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
            name=op.f("fk_waiting_on_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["set_by_user_id"], ["app_user.id"], name=op.f("fk_waiting_on_set_by_user_id_app_user")
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"],
            ["submission.id"],
            name=op.f("fk_waiting_on_submission_id_submission"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_waiting_on")),
    )
    op.create_index(op.f("ix_waiting_on_organisation_id"), "waiting_on", ["organisation_id"])
    op.create_index(op.f("ix_waiting_on_submission_id"), "waiting_on", ["submission_id"])
    op.create_index(
        "uq_waiting_on_open",
        "waiting_on",
        ["submission_id"],
        unique=True,
        postgresql_where=sa.text("ended_at IS NULL"),
    )
    # Who set it: the person in the activity entry that started the wait, if one is found.
    op.execute(
        """
        INSERT INTO waiting_on (id, organisation_id, submission_id, party, thing, since,
                                set_by_user_id)
        SELECT gen_random_uuid(), s.organisation_id, s.id, 'broker', s.waiting_reason,
               s.waiting_on_broker_since,
               (SELECT a.actor_user_id FROM activity_event a
                WHERE a.submission_id = s.id AND a.action = 'submission.waiting_on_broker'
                ORDER BY a.occurred_at DESC LIMIT 1)
        FROM submission s
        WHERE s.waiting_on_broker_since IS NOT NULL
        """
    )
    op.drop_column("submission", "waiting_reason")
    op.drop_column("submission", "waiting_on_broker_since")


def downgrade() -> None:
    op.add_column(
        "submission",
        sa.Column(
            "waiting_on_broker_since",
            postgresql.TIMESTAMP(timezone=True),
            autoincrement=False,
            nullable=True,
        ),
    )
    op.add_column(
        "submission", sa.Column("waiting_reason", sa.TEXT(), autoincrement=False, nullable=True)
    )
    op.execute(
        """
        UPDATE submission s SET waiting_on_broker_since = w.since, waiting_reason = w.thing
        FROM waiting_on w
        WHERE w.submission_id = s.id AND w.ended_at IS NULL AND w.party = 'broker'
        """
    )
    op.drop_index("uq_waiting_on_open", table_name="waiting_on")
    op.drop_index(op.f("ix_waiting_on_submission_id"), table_name="waiting_on")
    op.drop_index(op.f("ix_waiting_on_organisation_id"), table_name="waiting_on")
    op.drop_table("waiting_on")
