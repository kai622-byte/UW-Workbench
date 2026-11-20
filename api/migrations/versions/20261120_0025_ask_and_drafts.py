"""the prepared ask and drafts to copy

Depth contract 4.2: `ask_item`, the list of what is missing as it was asked for, and
`draft`, text for a person to copy. A draft has no sent time: nothing is sent (design
decision 17).

Revision ID: 0025
Revises: 0024
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ask_item",
        sa.Column("submission_id", sa.UUID(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                "document",
                "field",
                "loss_run_year",
                "loss_run_by_line",
                "named_insureds",
                name="ask_item_kind",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("field", sa.String(length=200), nullable=True),
        sa.Column(
            "line",
            sa.Enum(
                "general_liability",
                "commercial_auto",
                "workers_compensation",
                "excess",
                "property",
                name="line",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=True,
        ),
        sa.Column("asked_on", sa.Date(), nullable=True),
        sa.Column("received_on", sa.Date(), nullable=True),
        sa.Column(
            "received_by",
            sa.Enum(
                "email",
                "delivery",
                "person",
                name="received_by",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=True,
        ),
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
            name=op.f("fk_ask_item_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"],
            ["submission.id"],
            name=op.f("fk_ask_item_submission_id_submission"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ask_item")),
    )
    op.create_index(
        op.f("ix_ask_item_organisation_id"), "ask_item", ["organisation_id"], unique=False
    )
    op.create_index(op.f("ix_ask_item_submission_id"), "ask_item", ["submission_id"], unique=False)
    op.create_table(
        "draft",
        sa.Column("submission_id", sa.UUID(), nullable=False),
        sa.Column(
            "template",
            sa.Enum(
                "missing_information",
                "missing_loss_runs",
                "missing_named_insureds",
                "follow_up",
                "decline",
                "indication",
                name="draft_template",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("items", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "written_by",
            sa.Enum(
                "code",
                "model",
                name="written_by",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("model", sa.String(length=100), nullable=True),
        sa.Column("prompt_version", sa.String(length=60), nullable=True),
        sa.Column("created_by_user_id", sa.UUID(), nullable=True),
        sa.Column("copied_at", sa.DateTime(timezone=True), nullable=True),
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
            ["created_by_user_id"],
            ["app_user.id"],
            name=op.f("fk_draft_created_by_user_id_app_user"),
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_draft_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"],
            ["submission.id"],
            name=op.f("fk_draft_submission_id_submission"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_draft")),
    )
    op.create_index(op.f("ix_draft_organisation_id"), "draft", ["organisation_id"], unique=False)
    op.create_index(op.f("ix_draft_submission_id"), "draft", ["submission_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_draft_submission_id"), table_name="draft")
    op.drop_index(op.f("ix_draft_organisation_id"), table_name="draft")
    op.drop_table("draft")
    op.drop_index(op.f("ix_ask_item_submission_id"), table_name="ask_item")
    op.drop_index(op.f("ix_ask_item_organisation_id"), table_name="ask_item")
    op.drop_table("ask_item")
