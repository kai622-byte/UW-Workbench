"""clearance Part B and sanctions screening

Whole-path 10.3, B1 to B5 (depth contract D1): `broker_of_record_letter`;
`clearance_settings`, one row per organisation with the contract's numbers; the
submission's `cleared_until` and the escalation and revocation fields; `ClearanceKind`
gains `too_early` and `second_wholesaler`. Sanctions (DP6): `OutsideSource` gains
`sanctions`, and an outside finding takes the named insured screened and a person's
resolution.

Revision ID: 0020
Revises: 0019
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _check(table: str, column: str, name: str, values: Sequence[str]) -> None:
    """Replace the CHECK constraint that limits `column` to a vocabulary's values."""
    listed = ", ".join(f"'{v}'" for v in values)
    op.drop_constraint(op.f(f"ck_{table}_{name}"), table, type_="check")
    op.create_check_constraint(op.f(f"ck_{table}_{name}"), table, f"{column} IN ({listed})")


def upgrade() -> None:
    op.create_table(
        "broker_of_record_letter",
        sa.Column("insured_id", sa.UUID(), nullable=False),
        sa.Column("submission_id", sa.UUID(), nullable=True),
        sa.Column("from_broker_id", sa.UUID(), nullable=True),
        sa.Column("to_broker_id", sa.UUID(), nullable=False),
        sa.Column("lines", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("document_id", sa.UUID(), nullable=True),
        sa.Column("on_letterhead", sa.Boolean(), nullable=False),
        sa.Column("signed_by", sa.String(length=200), nullable=True),
        sa.Column("signer_title", sa.String(length=200), nullable=True),
        sa.Column("letter_date", sa.Date(), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_on", sa.Date(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "effective",
                "rescinded",
                "rejected",
                name="letter_status",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("status_reason", sa.Text(), nullable=True),
        sa.Column("rescinding_document_id", sa.UUID(), nullable=True),
        sa.Column("recorded_by_user_id", sa.UUID(), nullable=False),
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
            ["document_id"],
            ["document.id"],
            name=op.f("fk_broker_of_record_letter_document_id_document"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["from_broker_id"],
            ["broker.id"],
            name=op.f("fk_broker_of_record_letter_from_broker_id_broker"),
        ),
        sa.ForeignKeyConstraint(
            ["insured_id"],
            ["insured.id"],
            name=op.f("fk_broker_of_record_letter_insured_id_insured"),
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_broker_of_record_letter_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["recorded_by_user_id"],
            ["app_user.id"],
            name=op.f("fk_broker_of_record_letter_recorded_by_user_id_app_user"),
        ),
        sa.ForeignKeyConstraint(
            ["rescinding_document_id"],
            ["document.id"],
            name=op.f("fk_broker_of_record_letter_rescinding_document_id_document"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"],
            ["submission.id"],
            name=op.f("fk_broker_of_record_letter_submission_id_submission"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["to_broker_id"],
            ["broker.id"],
            name=op.f("fk_broker_of_record_letter_to_broker_id_broker"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_broker_of_record_letter")),
    )
    op.create_index(
        op.f("ix_broker_of_record_letter_insured_id"),
        "broker_of_record_letter",
        ["insured_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_broker_of_record_letter_organisation_id"),
        "broker_of_record_letter",
        ["organisation_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_broker_of_record_letter_submission_id"),
        "broker_of_record_letter",
        ["submission_id"],
        unique=False,
    )
    op.create_table(
        "clearance_settings",
        sa.Column("window_days", sa.Integer(), server_default="90", nullable=False),
        sa.Column("rescission_business_days", sa.Integer(), server_default="5", nullable=False),
        sa.Column("renewal_days", sa.Integer(), server_default="60", nullable=False),
        sa.Column("duplicate_days", sa.Integer(), server_default="60", nullable=False),
        sa.Column("expiry_days", sa.Integer(), server_default="60", nullable=False),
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
        sa.ForeignKeyConstraint(
            ["changed_by_user_id"],
            ["app_user.id"],
            name=op.f("fk_clearance_settings_changed_by_user_id_app_user"),
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_clearance_settings_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_clearance_settings")),
        sa.UniqueConstraint("organisation_id", name=op.f("uq_clearance_settings_organisation_id")),
    )
    op.create_index(
        op.f("ix_clearance_settings_organisation_id"),
        "clearance_settings",
        ["organisation_id"],
        unique=False,
    )
    op.add_column("submission", sa.Column("cleared_until", sa.Date(), nullable=True))
    op.add_column(
        "submission", sa.Column("clearance_escalated_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "submission", sa.Column("clearance_escalated_by_user_id", sa.UUID(), nullable=True)
    )
    op.add_column("submission", sa.Column("clearance_escalation_reason", sa.Text(), nullable=True))
    op.add_column(
        "submission", sa.Column("clearance_revoked_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("submission", sa.Column("clearance_revoked_by_user_id", sa.UUID(), nullable=True))
    op.add_column("submission", sa.Column("clearance_revocation_reason", sa.Text(), nullable=True))
    op.create_foreign_key(
        op.f("fk_submission_clearance_escalated_by_user_id_app_user"),
        "submission",
        "app_user",
        ["clearance_escalated_by_user_id"],
        ["id"],
    )
    op.create_foreign_key(
        op.f("fk_submission_clearance_revoked_by_user_id_app_user"),
        "submission",
        "app_user",
        ["clearance_revoked_by_user_id"],
        ["id"],
    )
    op.add_column("outside_finding", sa.Column("named_insured_id", sa.UUID(), nullable=True))
    op.add_column(
        "outside_finding",
        sa.Column(
            "resolution",
            sa.Enum(
                "not_a_match",
                "confirmed_match",
                name="sanctions_resolution",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=True,
        ),
    )
    op.add_column("outside_finding", sa.Column("resolved_by_user_id", sa.UUID(), nullable=True))
    op.add_column(
        "outside_finding", sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("outside_finding", sa.Column("resolution_reason", sa.Text(), nullable=True))
    op.create_foreign_key(
        op.f("fk_outside_finding_named_insured_id_named_insured"),
        "outside_finding",
        "named_insured",
        ["named_insured_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        op.f("fk_outside_finding_resolved_by_user_id_app_user"),
        "outside_finding",
        "app_user",
        ["resolved_by_user_id"],
        ["id"],
    )
    op.create_check_constraint(
        op.f("ck_outside_finding_resolution_recorded"),
        "outside_finding",
        "resolution IS NULL OR (resolved_by_user_id IS NOT NULL AND resolved_at IS NOT NULL"
        " AND resolution_reason IS NOT NULL)",
    )
    _check(
        "clearance_finding",
        "kind",
        "clearance_kind",
        ["same_insured", "duplicate", "competing_broker", "too_early", "second_wholesaler"],
    )
    _check(
        "outside_data_result",
        "source",
        "outside_source",
        ["workplace_safety", "location_grades", "sanctions"],
    )
    op.execute(
        "INSERT INTO clearance_settings (id, organisation_id) SELECT gen_random_uuid(), id FROM organisation"
    )


def downgrade() -> None:
    op.execute("DELETE FROM outside_data_result WHERE source = 'sanctions'")
    _check(
        "outside_data_result", "source", "outside_source", ["workplace_safety", "location_grades"]
    )
    op.execute("DELETE FROM clearance_finding WHERE kind IN ('too_early', 'second_wholesaler')")
    _check(
        "clearance_finding",
        "kind",
        "clearance_kind",
        ["same_insured", "duplicate", "competing_broker"],
    )
    op.drop_constraint(
        op.f("ck_outside_finding_resolution_recorded"), "outside_finding", type_="check"
    )
    op.drop_constraint(
        op.f("fk_outside_finding_resolved_by_user_id_app_user"),
        "outside_finding",
        type_="foreignkey",
    )
    op.drop_constraint(
        op.f("fk_outside_finding_named_insured_id_named_insured"),
        "outside_finding",
        type_="foreignkey",
    )
    op.drop_column("outside_finding", "resolution_reason")
    op.drop_column("outside_finding", "resolved_at")
    op.drop_column("outside_finding", "resolved_by_user_id")
    op.drop_column("outside_finding", "resolution")
    op.drop_column("outside_finding", "named_insured_id")
    op.drop_constraint(
        op.f("fk_submission_clearance_revoked_by_user_id_app_user"),
        "submission",
        type_="foreignkey",
    )
    op.drop_constraint(
        op.f("fk_submission_clearance_escalated_by_user_id_app_user"),
        "submission",
        type_="foreignkey",
    )
    op.drop_column("submission", "clearance_revocation_reason")
    op.drop_column("submission", "clearance_revoked_by_user_id")
    op.drop_column("submission", "clearance_revoked_at")
    op.drop_column("submission", "clearance_escalation_reason")
    op.drop_column("submission", "clearance_escalated_by_user_id")
    op.drop_column("submission", "clearance_escalated_at")
    op.drop_column("submission", "cleared_until")
    op.drop_index(op.f("ix_clearance_settings_organisation_id"), table_name="clearance_settings")
    op.drop_table("clearance_settings")
    op.drop_index(
        op.f("ix_broker_of_record_letter_submission_id"), table_name="broker_of_record_letter"
    )
    op.drop_index(
        op.f("ix_broker_of_record_letter_organisation_id"), table_name="broker_of_record_letter"
    )
    op.drop_index(
        op.f("ix_broker_of_record_letter_insured_id"), table_name="broker_of_record_letter"
    )
    op.drop_table("broker_of_record_letter")
