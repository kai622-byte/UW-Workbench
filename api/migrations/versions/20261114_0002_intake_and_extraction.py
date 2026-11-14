"""intake and extraction

Inbound emails and their links to submissions, extraction runs, provider and version
on facts, and the fuller loss record (milestone 1).

Revision ID: 0002
Revises: 0001
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "inbound_email",
        sa.Column(
            "source",
            sa.Enum(
                "upload",
                "mailbox",
                name="email_source",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("message_id", sa.String(length=500), nullable=True),
        sa.Column("in_reply_to", sa.String(length=500), nullable=True),
        sa.Column("references", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("sender", sa.String(length=320), nullable=False),
        sa.Column("sender_name", sa.String(length=200), nullable=True),
        sa.Column("recipient", sa.String(length=320), nullable=True),
        sa.Column("subject", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("storage_key", sa.String(length=500), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("uploaded_by_user_id", sa.UUID(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "received",
                "processed",
                "needs_review",
                "unrelated",
                "failed",
                name="email_status",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column(
            "kind",
            sa.Enum(
                "new_submission",
                "follow_up",
                "unrelated",
                "unknown",
                name="email_kind",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("reading", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "attention",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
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
            name=op.f("fk_inbound_email_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by_user_id"],
            ["app_user.id"],
            name=op.f("fk_inbound_email_uploaded_by_user_id_app_user"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_inbound_email")),
        sa.UniqueConstraint(
            "organisation_id", "sha256", name=op.f("uq_inbound_email_organisation_id")
        ),
    )
    op.create_index(
        op.f("ix_inbound_email_message_id"), "inbound_email", ["message_id"], unique=False
    )
    op.create_index(
        op.f("ix_inbound_email_organisation_id"), "inbound_email", ["organisation_id"], unique=False
    )
    op.create_table(
        "email_submission",
        sa.Column("inbound_email_id", sa.UUID(), nullable=False),
        sa.Column("submission_id", sa.UUID(), nullable=False),
        sa.Column(
            "role",
            sa.Enum(
                "origin",
                "follow_up",
                name="email_link_role",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organisation_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["inbound_email_id"],
            ["inbound_email.id"],
            name=op.f("fk_email_submission_inbound_email_id_inbound_email"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_email_submission_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"],
            ["submission.id"],
            name=op.f("fk_email_submission_submission_id_submission"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_email_submission")),
        sa.UniqueConstraint(
            "inbound_email_id", "submission_id", name=op.f("uq_email_submission_inbound_email_id")
        ),
    )
    op.create_index(
        op.f("ix_email_submission_inbound_email_id"),
        "email_submission",
        ["inbound_email_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_email_submission_organisation_id"),
        "email_submission",
        ["organisation_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_email_submission_submission_id"),
        "email_submission",
        ["submission_id"],
        unique=False,
    )
    op.create_table(
        "extraction_run",
        sa.Column("document_id", sa.UUID(), nullable=False),
        sa.Column("submission_id", sa.UUID(), nullable=True),
        sa.Column(
            "slot",
            sa.Enum(
                "submission_documents",
                "loss_runs",
                name="extraction_slot",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("provider", sa.String(length=100), nullable=False),
        sa.Column("provider_version", sa.String(length=100), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "succeeded",
                "failed",
                "unavailable",
                name="run_status",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("raw_output", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("findings", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("value_count", sa.Integer(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organisation_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["document.id"],
            name=op.f("fk_extraction_run_document_id_document"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_extraction_run_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"],
            ["submission.id"],
            name=op.f("fk_extraction_run_submission_id_submission"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_extraction_run")),
    )
    op.create_index(
        op.f("ix_extraction_run_document_id"), "extraction_run", ["document_id"], unique=False
    )
    op.create_index(
        op.f("ix_extraction_run_organisation_id"),
        "extraction_run",
        ["organisation_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_extraction_run_submission_id"), "extraction_run", ["submission_id"], unique=False
    )
    op.add_column("document", sa.Column("inbound_email_id", sa.UUID(), nullable=True))
    op.add_column(
        "document",
        sa.Column("classification", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.alter_column("document", "submission_id", existing_type=sa.UUID(), nullable=True)
    op.create_index(
        op.f("ix_document_inbound_email_id"), "document", ["inbound_email_id"], unique=False
    )
    op.create_foreign_key(
        op.f("fk_document_inbound_email_id_inbound_email"),
        "document",
        "inbound_email",
        ["inbound_email_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.add_column("fact", sa.Column("cell", sa.String(length=120), nullable=True))
    op.add_column("fact", sa.Column("provider_version", sa.String(length=100), nullable=True))
    op.add_column("fact", sa.Column("extraction_run_id", sa.UUID(), nullable=True))
    op.add_column("fact", sa.Column("source_path", sa.String(length=120), nullable=True))
    op.add_column(
        "fact",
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
            nullable=True,
        ),
    )
    op.add_column(
        "fact",
        sa.Column(
            "flags", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False
        ),
    )
    op.create_index(op.f("ix_fact_extraction_run_id"), "fact", ["extraction_run_id"], unique=False)
    op.create_foreign_key(
        op.f("fk_fact_extraction_run_id_extraction_run"),
        "fact",
        "extraction_run",
        ["extraction_run_id"],
        ["id"],
    )
    op.alter_column("insured", "street", existing_type=sa.VARCHAR(length=200), nullable=True)
    op.alter_column("insured", "city", existing_type=sa.VARCHAR(length=100), nullable=True)
    op.alter_column("insured", "state", existing_type=sa.VARCHAR(length=2), nullable=True)
    op.alter_column("insured", "postal_code", existing_type=sa.VARCHAR(length=10), nullable=True)
    op.add_column("loss", sa.Column("policy_period_start", sa.Date(), nullable=True))
    op.add_column("loss", sa.Column("policy_period_end", sa.Date(), nullable=True))
    op.add_column("loss", sa.Column("date_reported", sa.Date(), nullable=True))
    op.add_column("loss", sa.Column("valuation_date", sa.Date(), nullable=True))
    op.alter_column("loss", "line", existing_type=sa.VARCHAR(length=40), nullable=True)
    op.alter_column("loss", "policy_year", existing_type=sa.INTEGER(), nullable=True)
    op.alter_column("loss", "status", existing_type=sa.VARCHAR(length=40), nullable=True)
    op.add_column(
        "submission",
        sa.Column(
            "attention",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
    )

    # Hand-written: CHECK constraints that autogenerate does not compare.
    op.drop_constraint(op.f("ck_loss_loss_status"), "loss", type_="check")
    op.create_check_constraint(
        op.f("ck_loss_loss_status"), "loss", "status IN ('open', 'closed', 'reopened')"
    )
    op.drop_constraint(op.f("ck_fact_source_complete"), "fact", type_="check")
    # Facts written before this migration came from the seed, never from a document.
    op.create_check_constraint(
        op.f("ck_fact_source_complete"),
        "fact",
        "(source_type = 'document' AND document_id IS NOT NULL AND provider IS NOT NULL"
        " AND evidence IS NOT NULL)"
        " OR (source_type = 'provider' AND provider IS NOT NULL)"
        " OR (source_type = 'user' AND source_user_id IS NOT NULL)",
    )


def downgrade() -> None:
    # The earlier schema cannot hold what intake writes, so going back discards it:
    # facts read from documents, claims without a line, year or status, and documents
    # that belong to no submission. Reopened claims are stored as open.
    op.execute("DELETE FROM fact WHERE source_type = 'document'")
    op.execute("DELETE FROM loss WHERE line IS NULL OR policy_year IS NULL OR status IS NULL")
    op.execute("UPDATE loss SET status = 'open' WHERE status = 'reopened'")
    op.execute("DELETE FROM document WHERE submission_id IS NULL")
    for column in ("street", "city", "state", "postal_code"):
        op.execute(f"UPDATE insured SET {column} = '' WHERE {column} IS NULL")
    op.drop_constraint(op.f("ck_fact_source_complete"), "fact", type_="check")
    op.create_check_constraint(
        op.f("ck_fact_source_complete"),
        "fact",
        "(source_type = 'document' AND document_id IS NOT NULL AND page IS NOT NULL"
        " AND quote IS NOT NULL)"
        " OR (source_type = 'provider' AND provider IS NOT NULL)"
        " OR (source_type = 'user' AND source_user_id IS NOT NULL)",
    )
    op.drop_constraint(op.f("ck_loss_loss_status"), "loss", type_="check")
    op.create_check_constraint(op.f("ck_loss_loss_status"), "loss", "status IN ('open', 'closed')")
    op.drop_column("submission", "attention")
    op.alter_column("loss", "status", existing_type=sa.VARCHAR(length=40), nullable=False)
    op.alter_column("loss", "policy_year", existing_type=sa.INTEGER(), nullable=False)
    op.alter_column("loss", "line", existing_type=sa.VARCHAR(length=40), nullable=False)
    op.drop_column("loss", "valuation_date")
    op.drop_column("loss", "date_reported")
    op.drop_column("loss", "policy_period_end")
    op.drop_column("loss", "policy_period_start")
    op.alter_column("insured", "postal_code", existing_type=sa.VARCHAR(length=10), nullable=False)
    op.alter_column("insured", "state", existing_type=sa.VARCHAR(length=2), nullable=False)
    op.alter_column("insured", "city", existing_type=sa.VARCHAR(length=100), nullable=False)
    op.alter_column("insured", "street", existing_type=sa.VARCHAR(length=200), nullable=False)
    op.drop_constraint(op.f("fk_fact_extraction_run_id_extraction_run"), "fact", type_="foreignkey")
    op.drop_index(op.f("ix_fact_extraction_run_id"), table_name="fact")
    op.drop_column("fact", "flags")
    op.drop_column("fact", "evidence")
    op.drop_column("fact", "source_path")
    op.drop_column("fact", "extraction_run_id")
    op.drop_column("fact", "provider_version")
    op.drop_column("fact", "cell")
    op.drop_constraint(
        op.f("fk_document_inbound_email_id_inbound_email"), "document", type_="foreignkey"
    )
    op.drop_index(op.f("ix_document_inbound_email_id"), table_name="document")
    op.alter_column("document", "submission_id", existing_type=sa.UUID(), nullable=False)
    op.drop_column("document", "classification")
    op.drop_column("document", "inbound_email_id")
    op.drop_index(op.f("ix_extraction_run_submission_id"), table_name="extraction_run")
    op.drop_index(op.f("ix_extraction_run_organisation_id"), table_name="extraction_run")
    op.drop_index(op.f("ix_extraction_run_document_id"), table_name="extraction_run")
    op.drop_table("extraction_run")
    op.drop_index(op.f("ix_email_submission_submission_id"), table_name="email_submission")
    op.drop_index(op.f("ix_email_submission_organisation_id"), table_name="email_submission")
    op.drop_index(op.f("ix_email_submission_inbound_email_id"), table_name="email_submission")
    op.drop_table("email_submission")
    op.drop_index(op.f("ix_inbound_email_organisation_id"), table_name="inbound_email")
    op.drop_index(op.f("ix_inbound_email_message_id"), table_name="inbound_email")
    op.drop_table("inbound_email")
