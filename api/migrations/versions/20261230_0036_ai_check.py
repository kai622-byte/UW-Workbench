"""ai check

Revision ID: 0036
Revises: 0035
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0036"
down_revision: str | None = "0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ai_check",
        sa.Column("submission_id", sa.UUID(), nullable=False),
        sa.Column("started_by_user_id", sa.UUID(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("inputs", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("parts", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("score_before", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("score_after", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("flags_before", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("flags_after", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("gap", sa.String(length=40), nullable=True),
        sa.Column("seen_version", sa.Integer(), nullable=True),
        sa.Column("seen_playbook_id", sa.UUID(), nullable=True),
        sa.Column("seen_appetite_id", sa.UUID(), nullable=True),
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
            name=op.f("fk_ai_check_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["seen_appetite_id"],
            ["config_version.id"],
            name=op.f("fk_ai_check_seen_appetite_id_config_version"),
        ),
        sa.ForeignKeyConstraint(
            ["seen_playbook_id"],
            ["config_version.id"],
            name=op.f("fk_ai_check_seen_playbook_id_config_version"),
        ),
        sa.ForeignKeyConstraint(
            ["started_by_user_id"],
            ["app_user.id"],
            name=op.f("fk_ai_check_started_by_user_id_app_user"),
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"],
            ["submission.id"],
            name=op.f("fk_ai_check_submission_id_submission"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_check")),
    )
    op.create_index(
        "ix_ai_check_history", "ai_check", ["submission_id", "started_at"], unique=False
    )
    op.create_index(
        op.f("ix_ai_check_organisation_id"), "ai_check", ["organisation_id"], unique=False
    )
    op.create_index(
        "uq_ai_check_working",
        "ai_check",
        ["submission_id"],
        unique=True,
        postgresql_where=sa.text("finished_at IS NULL"),
    )
    # Older runs kept neither the insured nor the lines. Keep today's for those two,
    # but exclude documents that arrived later. Leave interrupted runs to the agent reaper.
    op.execute("""
        INSERT INTO ai_check (id, organisation_id, submission_id, started_by_user_id,
                              started_at, finished_at, inputs, parts, score_before, score_after)
        SELECT gen_random_uuid(), r.organisation_id, s.id, r.requested_by_user_id,
               r.requested_at, coalesce(r.finished_at, now()),
               jsonb_build_object('insured', s.insured_id, 'lines', s.lines,
                   'documents', ARRAY(
                       SELECT d.id FROM document d
                       WHERE d.organisation_id = s.organisation_id AND d.submission_id = s.id
                         AND d.created_at <= r.requested_at AND EXISTS (
                             SELECT FROM document_page p WHERE p.document_id = d.id
                                AND p.organisation_id = d.organisation_id)
                       ORDER BY d.id)),
               jsonb_build_object(r.agent, jsonb_build_object('run_id', r.id)),
               (SELECT value FROM score WHERE organisation_id = s.organisation_id
                    AND submission_id = s.id AND computed_at <= r.requested_at
                    ORDER BY computed_at DESC LIMIT 1),
               (SELECT value FROM score WHERE organisation_id = s.organisation_id
                    AND submission_id = s.id AND computed_at <= coalesce(r.finished_at, now())
                    ORDER BY computed_at DESC LIMIT 1)
        FROM agent_run r JOIN submission s ON r.submission_id = s.id
            AND r.organisation_id = s.organisation_id
    """)


def downgrade() -> None:
    op.drop_table("ai_check")
