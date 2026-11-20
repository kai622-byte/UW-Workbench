"""the playbook: versions, look-fors, spotted flags, grades

Depth contract D4, DP11 and exposure research 6.10: `ConfigKind` gains `playbook` (and
`bind_model`, whose record is the next migration's); a guide note's `kind` says whether it is
a note or a playbook "look for"; `spotted_flag`; `EvaluationKind` gains `playbook_rules`; a
score names the playbook and likelihood model versions it used; `GradeSubject` gains
`wildfire`, `robbery` and `assault`.

Revision ID: 0022
Revises: 0021
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _check(table: str, column: str, name: str, values: Sequence[str]) -> None:
    """Replace the CHECK constraint that limits `column` to a vocabulary's values."""
    listed = ", ".join(f"'{v}'" for v in values)
    op.drop_constraint(op.f(f"ck_{table}_{name}"), table, type_="check")
    op.create_check_constraint(op.f(f"ck_{table}_{name}"), table, f"{column} IN ({listed})")


def upgrade() -> None:
    _check(
        "config_version",
        "kind",
        "config_kind",
        ["appetite_rules", "endorsement_rules", "score_settings", "playbook", "bind_model"],
    )
    _check(
        "rule_evaluation",
        "kind",
        "evaluation_kind",
        ["appetite_rules", "endorsement_rules", "playbook_rules"],
    )
    _check(
        "location_grade",
        "subject",
        "grade_subject",
        [
            "flood",
            "hail",
            "lightning",
            "tornado",
            "storm_surge",
            "earthquake",
            "wildfire",
            "burglary",
            "theft",
            "vandalism",
            "robbery",
            "assault",
        ],
    )
    op.add_column(
        "guide_note",
        sa.Column(
            "kind",
            sa.Enum(
                "note",
                "look_for",
                name="guide_note_kind",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            server_default="note",
            nullable=False,
        ),
    )
    op.create_table(
        "spotted_flag",
        sa.Column("submission_id", sa.UUID(), nullable=False),
        sa.Column("version_id", sa.UUID(), nullable=False),
        sa.Column("passage_id", sa.UUID(), nullable=False),
        sa.Column("document_id", sa.UUID(), nullable=True),
        sa.Column("outside_finding_id", sa.UUID(), nullable=True),
        sa.Column("page", sa.Integer(), nullable=True),
        sa.Column("quote", sa.Text(), nullable=False),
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
        sa.Column("statement", sa.Text(), nullable=False),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("prompt_version", sa.String(length=60), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "recorded",
                "confirmed",
                "dismissed",
                name="spotted_flag_status",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("decided_by_user_id", sa.UUID(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("is_current", sa.Boolean(), nullable=False),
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
            "status <> 'dismissed' OR reason IS NOT NULL",
            name=op.f("ck_spotted_flag_dismissal_reason"),
        ),
        sa.CheckConstraint(
            "status = 'recorded' OR (decided_by_user_id IS NOT NULL AND decided_at IS NOT NULL)",
            name=op.f("ck_spotted_flag_decision_recorded"),
        ),
        sa.CheckConstraint(
            "(document_id IS NULL) <> (outside_finding_id IS NULL)",
            name=op.f("ck_spotted_flag_one_source"),
        ),
        sa.ForeignKeyConstraint(
            ["decided_by_user_id"],
            ["app_user.id"],
            name=op.f("fk_spotted_flag_decided_by_user_id_app_user"),
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["document.id"],
            name=op.f("fk_spotted_flag_document_id_document"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_spotted_flag_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["outside_finding_id"],
            ["outside_finding.id"],
            name=op.f("fk_spotted_flag_outside_finding_id_outside_finding"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["passage_id"],
            ["guide_passage.id"],
            name=op.f("fk_spotted_flag_passage_id_guide_passage"),
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"],
            ["submission.id"],
            name=op.f("fk_spotted_flag_submission_id_submission"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["version_id"],
            ["config_version.id"],
            name=op.f("fk_spotted_flag_version_id_config_version"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_spotted_flag")),
    )
    op.create_index(
        "ix_spotted_flag_current", "spotted_flag", ["submission_id", "is_current"], unique=False
    )
    op.create_index(
        op.f("ix_spotted_flag_organisation_id"), "spotted_flag", ["organisation_id"], unique=False
    )
    op.create_index(
        op.f("ix_spotted_flag_submission_id"), "spotted_flag", ["submission_id"], unique=False
    )
    op.add_column("score", sa.Column("playbook_version_id", sa.UUID(), nullable=True))
    op.add_column("score", sa.Column("bind_model_version_id", sa.UUID(), nullable=True))
    op.create_foreign_key(
        op.f("fk_score_playbook_version_id_config_version"),
        "score",
        "config_version",
        ["playbook_version_id"],
        ["id"],
    )
    op.create_foreign_key(
        op.f("fk_score_bind_model_version_id_config_version"),
        "score",
        "config_version",
        ["bind_model_version_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_score_bind_model_version_id_config_version"), "score", type_="foreignkey"
    )
    op.drop_constraint(
        op.f("fk_score_playbook_version_id_config_version"), "score", type_="foreignkey"
    )
    op.drop_column("score", "bind_model_version_id")
    op.drop_column("score", "playbook_version_id")
    op.drop_index(op.f("ix_spotted_flag_submission_id"), table_name="spotted_flag")
    op.drop_index(op.f("ix_spotted_flag_organisation_id"), table_name="spotted_flag")
    op.drop_index("ix_spotted_flag_current", table_name="spotted_flag")
    op.drop_table("spotted_flag")
    op.drop_column("guide_note", "kind")
    op.execute("DELETE FROM location_grade WHERE subject IN ('wildfire', 'robbery', 'assault')")
    _check(
        "location_grade",
        "subject",
        "grade_subject",
        [
            "flood",
            "hail",
            "lightning",
            "tornado",
            "storm_surge",
            "earthquake",
            "burglary",
            "theft",
            "vandalism",
        ],
    )
    op.execute("DELETE FROM rule_evaluation WHERE kind = 'playbook_rules'")
    _check("rule_evaluation", "kind", "evaluation_kind", ["appetite_rules", "endorsement_rules"])
    # What refers to those versions without cascading goes first: their approvals, and
    # the link from a field proposed in one of their conversations.
    gone = "SELECT id FROM config_version WHERE kind IN ('playbook', 'bind_model')"
    op.execute(f"DELETE FROM approval WHERE version_id IN ({gone})")
    op.execute(
        "UPDATE custom_field SET proposed_in_version_id = NULL, source_message_id = NULL"
        f" WHERE proposed_in_version_id IN ({gone})"
    )
    op.execute("DELETE FROM config_version WHERE kind IN ('playbook', 'bind_model')")
    _check(
        "config_version",
        "kind",
        "config_kind",
        ["appetite_rules", "endorsement_rules", "score_settings"],
    )
