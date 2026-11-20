"""named insureds, broker offices, wholesalers and the new document types

Depth contract 4.1 and 4.2: `named_insured`; `broker_office` between broker and producer;
`broker.kind` (retailer or wholesaler, whole-path B4); the submission's office and retailer;
`DocumentType` gains the schedule of named insureds, the schedule of vehicles and the broker
of record letter.

Revision ID: 0019
Revises: 0018
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _check(table: str, column: str, name: str, values: Sequence[str]) -> None:
    """Replace the CHECK constraint that limits `column` to a vocabulary's values."""
    listed = ", ".join(f"'{v}'" for v in values)
    op.drop_constraint(op.f(f"ck_{table}_{name}"), table, type_="check")
    op.create_check_constraint(op.f(f"ck_{table}_{name}"), table, f"{column} IN ({listed})")


def upgrade() -> None:
    op.create_table(
        "broker_office",
        sa.Column("broker_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("city", sa.String(length=100), nullable=True),
        sa.Column("state", sa.String(length=2), nullable=True),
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
            ["broker_id"], ["broker.id"], name=op.f("fk_broker_office_broker_id_broker")
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_broker_office_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_broker_office")),
    )
    op.create_index(
        op.f("ix_broker_office_broker_id"), "broker_office", ["broker_id"], unique=False
    )
    op.create_index(
        op.f("ix_broker_office_organisation_id"), "broker_office", ["organisation_id"], unique=False
    )
    op.create_table(
        "named_insured",
        sa.Column("submission_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=300), nullable=False),
        sa.Column(
            "relation",
            sa.Enum(
                "first_named",
                "subsidiary",
                "affiliate",
                "parent",
                "joint_venture",
                "trading_name",
                "other",
                name="named_insured_relation",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("relation_note", sa.Text(), nullable=True),
        sa.Column("operations", sa.Text(), nullable=True),
        sa.Column("state", sa.String(length=2), nullable=True),
        sa.Column("tax_id", sa.String(length=20), nullable=True),
        sa.Column("under_named_insured_id", sa.UUID(), nullable=True),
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
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("removed_by_user_id", sa.UUID(), nullable=True),
        sa.Column("removed_reason", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_named_insured_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["removed_by_user_id"],
            ["app_user.id"],
            name=op.f("fk_named_insured_removed_by_user_id_app_user"),
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"],
            ["submission.id"],
            name=op.f("fk_named_insured_submission_id_submission"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["under_named_insured_id"],
            ["named_insured.id"],
            name=op.f("fk_named_insured_under_named_insured_id_named_insured"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_named_insured")),
    )
    op.create_index(
        op.f("ix_named_insured_organisation_id"), "named_insured", ["organisation_id"], unique=False
    )
    op.create_index(
        op.f("ix_named_insured_submission_id"), "named_insured", ["submission_id"], unique=False
    )
    op.create_index(
        "uq_named_insured_one_first",
        "named_insured",
        ["submission_id"],
        unique=True,
        postgresql_where=sa.text("relation = 'first_named' AND removed_at IS NULL"),
    )
    op.add_column(
        "broker",
        sa.Column(
            "kind",
            sa.Enum(
                "retailer",
                "wholesaler",
                name="broker_kind",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            server_default="retailer",
            nullable=False,
        ),
    )
    op.add_column("producer", sa.Column("office_id", sa.UUID(), nullable=True))
    op.create_foreign_key(
        op.f("fk_producer_office_id_broker_office"),
        "producer",
        "broker_office",
        ["office_id"],
        ["id"],
    )
    op.add_column("submission", sa.Column("office_id", sa.UUID(), nullable=True))
    op.add_column("submission", sa.Column("retail_broker_id", sa.UUID(), nullable=True))
    op.create_foreign_key(
        op.f("fk_submission_office_id_broker_office"),
        "submission",
        "broker_office",
        ["office_id"],
        ["id"],
    )
    op.create_foreign_key(
        op.f("fk_submission_retail_broker_id_broker"),
        "submission",
        "broker",
        ["retail_broker_id"],
        ["id"],
    )
    _check(
        "document",
        "type",
        "document_type",
        [
            "broker_email",
            "application",
            "statement_of_values",
            "loss_run",
            "named_insured_schedule",
            "vehicle_schedule",
            "broker_of_record_letter",
            "other",
            "unknown",
        ],
    )
    _check(
        "document",
        "classified_as",
        "document_classified_as",
        [
            "broker_email",
            "application",
            "statement_of_values",
            "loss_run",
            "named_insured_schedule",
            "vehicle_schedule",
            "broker_of_record_letter",
            "other",
            "unknown",
        ],
    )

    # Each submission's insured is its first named insured (depth contract 4.2). Its name
    # fact is the insured's legal name fact, copied; its relation fact says it was worked
    # out from that name.
    op.execute(
        """
        INSERT INTO named_insured (id, organisation_id, submission_id, name, relation)
        SELECT gen_random_uuid(), s.organisation_id, s.id, i.legal_name, 'first_named'
        FROM submission s JOIN insured i ON i.id = s.insured_id
        """
    )
    for field, value, flags in (
        ("name", "f.value", "f.flags"),
        (
            "relation",
            "'\"first_named\"'::jsonb",
            "'[\"The insured\u2019s own name: the first named insured\"]'::jsonb",
        ),
    ):
        op.execute(
            f"""
            INSERT INTO fact (
                id, organisation_id, submission_id, subject_type, subject_id, field, value,
                source_type, document_id, delivery_id, page, quote, cell, provider,
                provider_version, extraction_run_id, source_path, evidence, flags,
                source_user_id, confidence, status, reviewed_by_user_id, reviewed_at
            )
            SELECT gen_random_uuid(), f.organisation_id, f.submission_id, 'named_insured',
                n.id, '{field}', {value}, f.source_type, f.document_id, f.delivery_id,
                f.page, f.quote, f.cell, f.provider, f.provider_version,
                f.extraction_run_id, f.source_path, f.evidence, {flags}, f.source_user_id,
                f.confidence, f.status, f.reviewed_by_user_id, f.reviewed_at
            FROM named_insured n
            JOIN submission s ON s.id = n.submission_id
            JOIN fact f ON f.submission_id = s.id AND f.subject_type = 'insured'
                AND f.subject_id = s.insured_id AND f.field = 'legal_name'
            """
        )


def downgrade() -> None:
    op.execute(
        "UPDATE document SET type = 'other'"
        " WHERE type IN ('named_insured_schedule', 'vehicle_schedule', 'broker_of_record_letter')"
    )
    op.execute(
        "UPDATE document SET classified_as = 'other' WHERE classified_as IN"
        " ('named_insured_schedule', 'vehicle_schedule', 'broker_of_record_letter')"
    )
    _check(
        "document",
        "classified_as",
        "document_classified_as",
        ["broker_email", "application", "statement_of_values", "loss_run", "other", "unknown"],
    )
    _check(
        "document",
        "type",
        "document_type",
        ["broker_email", "application", "statement_of_values", "loss_run", "other", "unknown"],
    )
    op.drop_constraint(
        op.f("fk_submission_retail_broker_id_broker"), "submission", type_="foreignkey"
    )
    op.drop_constraint(
        op.f("fk_submission_office_id_broker_office"), "submission", type_="foreignkey"
    )
    op.drop_column("submission", "retail_broker_id")
    op.drop_column("submission", "office_id")
    op.drop_constraint(op.f("fk_producer_office_id_broker_office"), "producer", type_="foreignkey")
    op.drop_column("producer", "office_id")
    op.drop_column("broker", "kind")
    op.drop_index(
        "uq_named_insured_one_first",
        table_name="named_insured",
        postgresql_where=sa.text("relation = 'first_named' AND removed_at IS NULL"),
    )
    op.drop_index(op.f("ix_named_insured_submission_id"), table_name="named_insured")
    op.drop_index(op.f("ix_named_insured_organisation_id"), table_name="named_insured")
    # Their facts go with them: a fact names its record by id alone.
    op.execute("DELETE FROM fact WHERE subject_type = 'named_insured'")
    op.execute(
        "DELETE FROM fact WHERE subject_type = 'submission'"
        " AND field IN ('broker.office', 'broker.retailer')"
    )
    op.drop_table("named_insured")
    op.drop_index(op.f("ix_broker_office_organisation_id"), table_name="broker_office")
    op.drop_index(op.f("ix_broker_office_broker_id"), table_name="broker_office")
    op.drop_table("broker_office")
