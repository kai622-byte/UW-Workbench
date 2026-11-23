"""the underwriter agents' records (depth contract section 17, the owner, 23 November 2026)

Five new records: `skill_file` (A7, A8), `agent_definition` (A10; one row for each
definition, `current`, `superseded` or `failed`, amendment point 1), `agent_settings`
(the cap on a run and the web switch), `agent_run` (A11) and `agent_finding` (A12, A16,
A17). `submission.simulated` (A20). Three vocabularies grow: `config_version.kind` gains
`skill_files`, `outside_data_result.source` gains `web` and `feedback.subject` gains
`agent_finding`. Nothing is written into the new tables here.

Revision ID: 0031
Revises: 0030
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0031"
down_revision: str | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CONFIG_KINDS = ["appetite_rules", "endorsement_rules", "score_settings", "playbook", "bind_model"]
_SOURCES = ["workplace_safety", "location_grades", "sanctions"]
_FEEDBACK_SUBJECTS = ["score", "summary", "finding"]


def _check(table: str, column: str, name: str, values: Sequence[str]) -> None:
    """Replace the CHECK constraint that limits `column` to a vocabulary's values."""
    listed = ", ".join(f"'{v}'" for v in values)
    op.drop_constraint(op.f(f"ck_{table}_{name}"), table, type_="check")
    op.create_check_constraint(op.f(f"ck_{table}_{name}"), table, f"{column} IN ({listed})")


def upgrade() -> None:
    _check("config_version", "kind", "config_kind", [*_CONFIG_KINDS, "skill_files"])
    _check("outside_data_result", "source", "outside_source", [*_SOURCES, "web"])
    _check("feedback", "subject_type", "feedback_subject", [*_FEEDBACK_SUBJECTS, "agent_finding"])
    op.create_table(
        "agent_definition",
        sa.Column(
            "agent",
            sa.Enum(
                "casualty",
                "property",
                name="agent_kind",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("definition_version", sa.String(length=40), nullable=False),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("effort", sa.String(length=20), nullable=False),
        sa.Column("web_enabled", sa.Boolean(), nullable=False),
        sa.Column("remote_agent_id", sa.String(length=100), nullable=True),
        sa.Column("remote_agent_version", sa.Integer(), nullable=True),
        sa.Column("remote_environment_id", sa.String(length=100), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "current",
                "superseded",
                "failed",
                name="agent_definition_status",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("failure", sa.Text(), nullable=True),
        sa.Column(
            "defined_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organisation_id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "status <> 'failed' OR failure IS NOT NULL",
            name=op.f("ck_agent_definition_failure_said"),
        ),
        sa.CheckConstraint(
            "status = 'failed' OR (remote_agent_id IS NOT NULL AND remote_agent_version IS NOT NULL AND remote_environment_id IS NOT NULL)",
            name=op.f("ck_agent_definition_defined_at_platform"),
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_agent_definition_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agent_definition")),
    )
    op.create_index(
        op.f("ix_agent_definition_organisation_id"),
        "agent_definition",
        ["organisation_id"],
        unique=False,
    )
    op.create_index(
        "uq_agent_definition_current",
        "agent_definition",
        ["organisation_id", "agent"],
        unique=True,
        postgresql_where=sa.text("status = 'current'"),
    )
    op.create_table(
        "agent_settings",
        sa.Column(
            "run_cap", sa.Numeric(precision=16, scale=2), server_default="3.00", nullable=False
        ),
        sa.Column("web_enabled", sa.Boolean(), server_default="true", nullable=False),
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
        sa.CheckConstraint("run_cap > 0", name=op.f("ck_agent_settings_run_cap_positive")),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_agent_settings_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agent_settings")),
        sa.UniqueConstraint("organisation_id", name=op.f("uq_agent_settings_organisation_id")),
    )
    op.create_index(
        op.f("ix_agent_settings_organisation_id"),
        "agent_settings",
        ["organisation_id"],
        unique=False,
    )
    op.create_table(
        "skill_file",
        sa.Column("version_id", sa.UUID(), nullable=False),
        sa.Column(
            "agent",
            sa.Enum(
                "casualty",
                "property",
                name="agent_kind",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("skill", sa.String(length=100), nullable=False),
        sa.Column("path", sa.String(length=200), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organisation_id", sa.UUID(), nullable=False),
        sa.CheckConstraint("right(path, 3) = '.md'", name=op.f("ck_skill_file_markdown_only")),
        sa.CheckConstraint(
            "char_length(content) <= 100000", name=op.f("ck_skill_file_content_size")
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_skill_file_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["version_id"],
            ["config_version.id"],
            name=op.f("fk_skill_file_version_id_config_version"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_skill_file")),
        sa.UniqueConstraint(
            "version_id", "agent", "skill", "path", name=op.f("uq_skill_file_version_id")
        ),
    )
    op.create_index(
        op.f("ix_skill_file_organisation_id"), "skill_file", ["organisation_id"], unique=False
    )
    op.create_index(op.f("ix_skill_file_version_id"), "skill_file", ["version_id"], unique=False)
    op.create_table(
        "agent_run",
        sa.Column("submission_id", sa.UUID(), nullable=False),
        sa.Column(
            "agent",
            sa.Enum(
                "casualty",
                "property",
                name="agent_kind",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("skill_version_id", sa.UUID(), nullable=False),
        sa.Column("definition_id", sa.UUID(), nullable=False),
        sa.Column("requested_by_user_id", sa.UUID(), nullable=False),
        sa.Column(
            "requested_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "working",
                "finished",
                "failed",
                "stopped_at_cap",
                name="agent_run_status",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column(
            "steps", postgresql.JSONB(astext_type=sa.Text()), server_default="{}", nullable=False
        ),
        sa.Column("remote_session_id", sa.String(length=100), nullable=True),
        sa.Column("web_result_id", sa.UUID(), nullable=True),
        sa.Column("run_cap", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.Column("list_cost", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failure", sa.Text(), nullable=True),
        sa.Column("record_key", sa.String(length=500), nullable=True),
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
            "(status = 'working') = (finished_at IS NULL)",
            name=op.f("ck_agent_run_finished_when_ended"),
        ),
        sa.CheckConstraint(
            "status <> 'failed' OR failure IS NOT NULL", name=op.f("ck_agent_run_failure_said")
        ),
        sa.CheckConstraint(
            "list_cost IS NULL OR list_cost >= 0", name=op.f("ck_agent_run_list_cost_not_negative")
        ),
        sa.CheckConstraint("run_cap > 0", name=op.f("ck_agent_run_run_cap_positive")),
        sa.ForeignKeyConstraint(
            ["definition_id"],
            ["agent_definition.id"],
            name=op.f("fk_agent_run_definition_id_agent_definition"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_agent_run_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["requested_by_user_id"],
            ["app_user.id"],
            name=op.f("fk_agent_run_requested_by_user_id_app_user"),
        ),
        sa.ForeignKeyConstraint(
            ["skill_version_id"],
            ["config_version.id"],
            name=op.f("fk_agent_run_skill_version_id_config_version"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"],
            ["submission.id"],
            name=op.f("fk_agent_run_submission_id_submission"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["web_result_id"],
            ["outside_data_result.id"],
            name=op.f("fk_agent_run_web_result_id_outside_data_result"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agent_run")),
        # The target of a finding's composite key: a finding is on its run's submission.
        sa.UniqueConstraint("id", "submission_id", name=op.f("uq_agent_run_id")),
    )
    op.create_index(
        op.f("ix_agent_run_organisation_id"), "agent_run", ["organisation_id"], unique=False
    )
    op.create_index(
        op.f("ix_agent_run_submission_id"), "agent_run", ["submission_id"], unique=False
    )
    op.create_index(
        op.f("ix_agent_run_web_result_id"), "agent_run", ["web_result_id"], unique=False
    )
    op.create_index(
        "uq_agent_run_working",
        "agent_run",
        ["submission_id", "agent"],
        unique=True,
        postgresql_where=sa.text("status = 'working'"),
    )
    op.create_table(
        "agent_finding",
        sa.Column("run_id", sa.UUID(), nullable=False),
        sa.Column("submission_id", sa.UUID(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                "disagreement",
                "term_change",
                "left_out",
                "outside_discrepancy",
                "other",
                name="agent_finding_kind",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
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
        sa.Column("field", sa.String(length=200), nullable=True),
        sa.Column("sides", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("statement", sa.Text(), nullable=False),
        sa.Column(
            "evidence",
            sa.Enum(
                "verified",
                "not_found",
                "unevidenced",
                name="evidence",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("hidden", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("hidden_reason", sa.Text(), nullable=True),
        sa.Column("hidden_by_user_id", sa.UUID(), nullable=True),
        sa.Column("is_current", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("stale_since", sa.DateTime(timezone=True), nullable=True),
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
            "NOT hidden OR hidden_reason IS NOT NULL",
            name=op.f("ck_agent_finding_hidden_has_reason"),
        ),
        sa.ForeignKeyConstraint(
            ["hidden_by_user_id"],
            ["app_user.id"],
            name=op.f("fk_agent_finding_hidden_by_user_id_app_user"),
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_agent_finding_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        # A finding is on the submission its run worked on, never another file.
        sa.ForeignKeyConstraint(
            ["run_id", "submission_id"],
            ["agent_run.id", "agent_run.submission_id"],
            name="fk_agent_finding_run_on_its_submission",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"],
            ["submission.id"],
            name=op.f("fk_agent_finding_submission_id_submission"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agent_finding")),
    )
    op.create_index(
        "ix_agent_finding_current", "agent_finding", ["submission_id", "is_current"], unique=False
    )
    op.create_index(
        op.f("ix_agent_finding_organisation_id"), "agent_finding", ["organisation_id"], unique=False
    )
    op.create_index(op.f("ix_agent_finding_run_id"), "agent_finding", ["run_id"], unique=False)
    op.add_column(
        "submission", sa.Column("simulated", sa.Boolean(), server_default="false", nullable=False)
    )


def downgrade() -> None:
    # Rows of the new kinds go first, or the narrower CHECKs would refuse them.
    op.execute("DELETE FROM feedback WHERE subject_type = 'agent_finding'")
    op.execute("DELETE FROM outside_data_result WHERE source = 'web'")
    op.drop_column("submission", "simulated")
    op.drop_index(op.f("ix_agent_finding_run_id"), table_name="agent_finding")
    op.drop_index(op.f("ix_agent_finding_organisation_id"), table_name="agent_finding")
    op.drop_index("ix_agent_finding_current", table_name="agent_finding")
    op.drop_table("agent_finding")
    op.drop_index(
        "uq_agent_run_working",
        table_name="agent_run",
        postgresql_where=sa.text("status = 'working'"),
    )
    op.drop_index(op.f("ix_agent_run_web_result_id"), table_name="agent_run")
    op.drop_index(op.f("ix_agent_run_submission_id"), table_name="agent_run")
    op.drop_index(op.f("ix_agent_run_organisation_id"), table_name="agent_run")
    op.drop_table("agent_run")
    op.drop_index(op.f("ix_skill_file_version_id"), table_name="skill_file")
    op.drop_index(op.f("ix_skill_file_organisation_id"), table_name="skill_file")
    op.drop_table("skill_file")
    op.drop_index(op.f("ix_agent_settings_organisation_id"), table_name="agent_settings")
    op.drop_table("agent_settings")
    op.drop_index(
        "uq_agent_definition_current",
        table_name="agent_definition",
        postgresql_where=sa.text("status = 'current'"),
    )
    op.drop_index(op.f("ix_agent_definition_organisation_id"), table_name="agent_definition")
    op.drop_table("agent_definition")
    # A skill files version's approval rounds hold it without a cascade.
    op.execute(
        "DELETE FROM approval WHERE version_id IN"
        " (SELECT id FROM config_version WHERE kind = 'skill_files')"
    )
    op.execute("DELETE FROM config_version WHERE kind = 'skill_files'")
    _check("feedback", "subject_type", "feedback_subject", _FEEDBACK_SUBJECTS)
    _check("outside_data_result", "source", "outside_source", _SOURCES)
    _check("config_version", "kind", "config_kind", _CONFIG_KINDS)
