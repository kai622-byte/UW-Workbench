"""triage: assignment rules, dropped lines, the likelihood model, replays, the memo

Depth contract DP7, DP10, DP15 and D6: `assignment_rule`; `submission.dropped_lines`;
`DecisionKind` gains `line_dropped`; `bind_model`; `replay_run` and `replay_result`;
`calibration_memo`.

Revision ID: 0023
Revises: 0022
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _check(table: str, column: str, name: str, values: Sequence[str]) -> None:
    """Replace the CHECK constraint that limits `column` to a vocabulary's values."""
    listed = ", ".join(f"'{v}'" for v in values)
    op.drop_constraint(op.f(f"ck_{table}_{name}"), table, type_="check")
    op.create_check_constraint(op.f(f"ck_{table}_{name}"), table, f"{column} IN ({listed})")


def upgrade() -> None:
    op.create_table(
        "assignment_rule",
        sa.Column("ordinal", sa.Integer(), nullable=False),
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
        sa.Column("industry_segment", sa.String(length=200), nullable=True),
        sa.Column("industry_type_key", sa.String(length=80), nullable=True),
        sa.Column("state", sa.String(length=2), nullable=True),
        sa.Column("broker_id", sa.UUID(), nullable=True),
        sa.Column("assign_to_user_id", sa.UUID(), nullable=True),
        sa.Column("team", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("changed_by_user_id", sa.UUID(), nullable=True),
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
        sa.CheckConstraint(
            "(assign_to_user_id IS NULL) <> (team IS NULL)",
            name=op.f("ck_assignment_rule_one_underwriter_or_a_team"),
        ),
        sa.ForeignKeyConstraint(
            ["assign_to_user_id"],
            ["app_user.id"],
            name=op.f("fk_assignment_rule_assign_to_user_id_app_user"),
        ),
        sa.ForeignKeyConstraint(
            ["broker_id"], ["broker.id"], name=op.f("fk_assignment_rule_broker_id_broker")
        ),
        sa.ForeignKeyConstraint(
            ["changed_by_user_id"],
            ["app_user.id"],
            name=op.f("fk_assignment_rule_changed_by_user_id_app_user"),
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_assignment_rule_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_assignment_rule")),
        sa.UniqueConstraint(
            "organisation_id", "ordinal", name=op.f("uq_assignment_rule_organisation_id")
        ),
    )
    op.create_index(
        op.f("ix_assignment_rule_organisation_id"),
        "assignment_rule",
        ["organisation_id"],
        unique=False,
    )
    op.add_column(
        "submission",
        sa.Column(
            "dropped_lines",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
    )
    op.create_table(
        "bind_model",
        sa.Column("version_id", sa.UUID(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                "adjusted_ratio",
                "fitted",
                name="bind_model_kind",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("inputs", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("coefficients", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("fitted_on", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("filename", sa.String(length=300), nullable=True),
        sa.Column("sha256", sa.String(length=64), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organisation_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_bind_model_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["version_id"],
            ["config_version.id"],
            name=op.f("fk_bind_model_version_id_config_version"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_bind_model")),
        sa.UniqueConstraint("version_id", name=op.f("uq_bind_model_version_id")),
    )
    op.create_index(
        op.f("ix_bind_model_organisation_id"), "bind_model", ["organisation_id"], unique=False
    )
    op.create_table(
        "replay_run",
        sa.Column("requested_by_user_id", sa.UUID(), nullable=True),
        sa.Column("versions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "scope",
            sa.Enum(
                "open_book",
                "closed_history",
                name="replay_scope",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column(
            "ran_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "status",
            sa.Enum(
                "running",
                "done",
                "failed",
                name="replay_status",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("counts", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organisation_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_replay_run_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["requested_by_user_id"],
            ["app_user.id"],
            name=op.f("fk_replay_run_requested_by_user_id_app_user"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_replay_run")),
    )
    op.create_index(
        op.f("ix_replay_run_organisation_id"), "replay_run", ["organisation_id"], unique=False
    )
    op.create_table(
        "replay_result",
        sa.Column("run_id", sa.UUID(), nullable=False),
        sa.Column("submission_id", sa.UUID(), nullable=False),
        sa.Column(
            "state",
            sa.Enum(
                "scored",
                "needs_information",
                "decline_suggested",
                name="score_state",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("value", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column(
            "tier",
            sa.Enum(
                "attractive",
                "caution",
                "adverse",
                "none",
                name="tier",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("factors", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organisation_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_replay_result_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["replay_run.id"],
            name=op.f("fk_replay_result_run_id_replay_run"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"],
            ["submission.id"],
            name=op.f("fk_replay_result_submission_id_submission"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_replay_result")),
        sa.UniqueConstraint("run_id", "submission_id", name=op.f("uq_replay_result_run_id")),
    )
    op.create_index(
        op.f("ix_replay_result_organisation_id"), "replay_result", ["organisation_id"], unique=False
    )
    op.create_index(op.f("ix_replay_result_run_id"), "replay_result", ["run_id"], unique=False)
    op.create_table(
        "calibration_memo",
        sa.Column("for_week", sa.Date(), nullable=False),
        sa.Column("sections", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "written_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organisation_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_calibration_memo_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_calibration_memo")),
        sa.UniqueConstraint(
            "organisation_id", "for_week", name=op.f("uq_calibration_memo_organisation_id")
        ),
    )
    op.create_index(
        op.f("ix_calibration_memo_organisation_id"),
        "calibration_memo",
        ["organisation_id"],
        unique=False,
    )
    _check(
        "decision_basis",
        "decision",
        "decision_kind",
        ["clearance", "triage", "endorsement_selection", "hand_off", "line_dropped"],
    )


def downgrade() -> None:
    op.execute("DELETE FROM decision_basis WHERE decision = 'line_dropped'")
    _check(
        "decision_basis",
        "decision",
        "decision_kind",
        ["clearance", "triage", "endorsement_selection", "hand_off"],
    )
    op.drop_index(op.f("ix_calibration_memo_organisation_id"), table_name="calibration_memo")
    op.drop_table("calibration_memo")
    op.drop_index(op.f("ix_replay_result_run_id"), table_name="replay_result")
    op.drop_index(op.f("ix_replay_result_organisation_id"), table_name="replay_result")
    op.drop_table("replay_result")
    op.drop_index(op.f("ix_replay_run_organisation_id"), table_name="replay_run")
    op.drop_table("replay_run")
    op.drop_index(op.f("ix_bind_model_organisation_id"), table_name="bind_model")
    op.drop_table("bind_model")
    op.drop_column("submission", "dropped_lines")
    op.drop_index(op.f("ix_assignment_rule_organisation_id"), table_name="assignment_rule")
    op.drop_table("assignment_rule")
