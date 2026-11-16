"""queue tabs and saved views: "ready for rating", waiting on the broker, named views

The first migration of the whole-path contract (Step 2), the part the new screens
need. "Ready for rating" is the workbench's last stage; "rated" and "quoted" are
retired (a quote is an outcome, recorded on a submission that is ready for rating),
so any row in either moves to "ready_for_rating". A submission can be marked as
waiting on the broker. A person can save named views of a table.

Revision ID: 0007
Revises: 0006
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OLD_STAGES = (
    "received", "extracted", "cleared", "triaged", "in_review", "rated", "quoted",
    "bound", "blocked", "declined", "lost", "withdrawn",
)  # fmt: skip
_NEW_STAGES = (
    "received", "extracted", "cleared", "triaged", "in_review", "ready_for_rating",
    "bound", "blocked", "declined", "lost", "withdrawn",
)  # fmt: skip


def _restage(stages: Sequence[str], update: str) -> None:
    """Move rows to new stage values with the check off, then check against the new list."""
    op.drop_constraint(op.f("ck_submission_stage"), "submission", type_="check")
    op.execute(update)
    listed = ", ".join(f"'{s}'" for s in stages)
    op.create_check_constraint(op.f("ck_submission_stage"), "submission", f"stage IN ({listed})")


def upgrade() -> None:
    _restage(
        _NEW_STAGES,
        "UPDATE submission SET stage = 'ready_for_rating' WHERE stage IN ('rated', 'quoted')",
    )

    op.add_column("submission", sa.Column("waiting_on_broker_since", sa.DateTime(timezone=True)))
    op.add_column("submission", sa.Column("waiting_reason", sa.Text()))

    op.create_table(
        "saved_view",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column(
            "screen",
            sa.Enum(
                "queue",
                "clearance",
                "rules",
                "loss_runs",
                "premises",
                "portfolio",
                "deliveries",
                name="view_screen",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("state", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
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
            name=op.f("fk_saved_view_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["app_user.id"],
            name=op.f("fk_saved_view_user_id_app_user"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_saved_view")),
        sa.UniqueConstraint("user_id", "screen", "name", name=op.f("uq_saved_view_user_id")),
    )
    op.create_index(op.f("ix_saved_view_organisation_id"), "saved_view", ["organisation_id"])
    op.create_index(op.f("ix_saved_view_user_id"), "saved_view", ["user_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_saved_view_user_id"), table_name="saved_view")
    op.drop_index(op.f("ix_saved_view_organisation_id"), table_name="saved_view")
    op.drop_table("saved_view")
    op.drop_column("submission", "waiting_reason")
    op.drop_column("submission", "waiting_on_broker_since")
    # Nothing records whether a submission was rated or quoted, so both come back as quoted.
    _restage(_OLD_STAGES, "UPDATE submission SET stage = 'quoted' WHERE stage = 'ready_for_rating'")
