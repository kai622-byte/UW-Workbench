"""tick, brief and suggestion: the scheduled work, each person's daily brief, suggestions

`tick_run` records each day's run of unattended work; `tick_settings` holds its numbers,
one row per organisation, seeded with the depth contract's (90 days for a quote with no
outcome, 7 days to follow up, the brief at 06:00). `brief` is one person's day, the only
notification channel; `suggestion` is a person's suggestion about the workbench.

Revision ID: 0016
Revises: 0015
"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SUBJECTS = ("wording", "layout", "data", "rules_and_scores", "new_feature", "fault", "other")


def _enum(values: Sequence[str], name: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=40)


def _now(name: str) -> Any:
    return sa.Column(
        name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def _tenant(table: str) -> list[Any]:
    return [
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organisation_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f(f"fk_{table}_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{table}")),
    ]


def upgrade() -> None:
    op.create_table(
        "tick_run",
        sa.Column("as_of", sa.Date(), nullable=False),
        _now("started_at"),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", _enum(("running", "done", "failed"), "tick_status"), nullable=False),
        sa.Column(
            "jobs", postgresql.JSONB(astext_type=sa.Text()), server_default="{}", nullable=False
        ),
        *_tenant("tick_run"),
    )
    op.create_index("ix_tick_run_as_of", "tick_run", ["organisation_id", "as_of"])
    op.create_index(op.f("ix_tick_run_organisation_id"), "tick_run", ["organisation_id"])

    op.create_table(
        "tick_settings",
        sa.Column("quote_no_outcome_days", sa.Integer(), server_default="90", nullable=False),
        sa.Column("follow_up_days", sa.Integer(), server_default="7", nullable=False),
        sa.Column("brief_hour", sa.Integer(), server_default="6", nullable=False),
        sa.Column("changed_by_user_id", sa.UUID(), nullable=True),
        _now("created_at"),
        _now("updated_at"),
        *_tenant("tick_settings"),
        sa.ForeignKeyConstraint(
            ["changed_by_user_id"],
            ["app_user.id"],
            name=op.f("fk_tick_settings_changed_by_user_id_app_user"),
        ),
        sa.UniqueConstraint("organisation_id", name=op.f("uq_tick_settings_organisation_id")),
    )
    op.create_index(op.f("ix_tick_settings_organisation_id"), "tick_settings", ["organisation_id"])
    op.execute(
        "INSERT INTO tick_settings (id, organisation_id) "
        "SELECT gen_random_uuid(), id FROM organisation"
    )

    op.create_table(
        "brief",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("for_date", sa.Date(), nullable=False),
        sa.Column(
            "items", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False
        ),
        _now("written_at"),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=True),
        *_tenant("brief"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["app_user.id"], name=op.f("fk_brief_user_id_app_user"), ondelete="CASCADE"
        ),
        sa.UniqueConstraint("user_id", "for_date", name=op.f("uq_brief_user_id")),
    )
    op.create_index(op.f("ix_brief_organisation_id"), "brief", ["organisation_id"])
    op.create_index(op.f("ix_brief_user_id"), "brief", ["user_id"])

    op.create_table(
        "suggestion",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("screen", sa.String(length=300), nullable=False),
        sa.Column("said", sa.Text(), nullable=False),
        sa.Column("restated", sa.Text(), nullable=False),
        sa.Column("subject", _enum(_SUBJECTS, "suggestion_subject"), nullable=False),
        sa.Column("model", sa.String(length=100), nullable=True),
        sa.Column("prompt_version", sa.String(length=40), nullable=True),
        sa.Column(
            "status", _enum(("drafted", "kept", "withdrawn"), "suggestion_status"), nullable=False
        ),
        sa.Column("kept_at", sa.DateTime(timezone=True), nullable=True),
        _now("created_at"),
        _now("updated_at"),
        *_tenant("suggestion"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["app_user.id"],
            name=op.f("fk_suggestion_user_id_app_user"),
            ondelete="CASCADE",
        ),
    )
    op.create_index(op.f("ix_suggestion_organisation_id"), "suggestion", ["organisation_id"])
    op.create_index(op.f("ix_suggestion_user_id"), "suggestion", ["user_id"])


def downgrade() -> None:
    for table, indexes in (
        ("suggestion", ("ix_suggestion_user_id", "ix_suggestion_organisation_id")),
        ("brief", ("ix_brief_user_id", "ix_brief_organisation_id")),
        ("tick_settings", ("ix_tick_settings_organisation_id",)),
        ("tick_run", ("ix_tick_run_organisation_id", "ix_tick_run_as_of")),
    ):
        for index in indexes:
            op.drop_index(index, table_name=table)
        op.drop_table(table)
