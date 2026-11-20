"""outcomes: indicated, time of day, line premiums, the import, the snapshot at the quote

Depth contract DP2, DP3, DP8, DP14 and exposure research 6.2: `OutcomeKind` gains
`indicated` (at most one per submission; it is not an ending); an outcome's time of day and
the import it came from; `OutcomeSource` gains `system_of_record`; `outcome_import`,
`outcome_line_premium`, `quote_snapshot`.

Revision ID: 0021
Revises: 0020
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _check(table: str, column: str, name: str, values: Sequence[str]) -> None:
    """Replace the CHECK constraint that limits `column` to a vocabulary's values."""
    listed = ", ".join(f"'{v}'" for v in values)
    op.drop_constraint(op.f(f"ck_{table}_{name}"), table, type_="check")
    op.create_check_constraint(op.f(f"ck_{table}_{name}"), table, f"{column} IN ({listed})")


def upgrade() -> None:
    _check("outcome", "kind", "outcome_kind", ["quoted", "bound", "lost", "withdrawn", "indicated"])
    _check(
        "outcome",
        "source",
        "outcome_source",
        ["person", "import", "synthetic_history", "system_of_record"],
    )
    op.drop_index("uq_outcome_one_ending", table_name="outcome")
    op.create_index(
        "uq_outcome_one_ending",
        "outcome",
        ["submission_id"],
        unique=True,
        postgresql_where=sa.text("kind NOT IN ('quoted', 'indicated')"),
    )
    op.create_table(
        "outcome_import",
        sa.Column("filename", sa.String(length=300), nullable=False),
        sa.Column("storage_key", sa.String(length=500), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("loaded_by_user_id", sa.UUID(), nullable=True),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("matched", sa.Integer(), nullable=False),
        sa.Column("unmatched", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "loaded",
                "unsettled",
                "failed",
                name="import_status",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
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
            ["loaded_by_user_id"],
            ["app_user.id"],
            name=op.f("fk_outcome_import_loaded_by_user_id_app_user"),
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_outcome_import_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_outcome_import")),
    )
    op.create_index(
        op.f("ix_outcome_import_organisation_id"),
        "outcome_import",
        ["organisation_id"],
        unique=False,
    )
    op.add_column("outcome", sa.Column("occurred_at", sa.Time(), nullable=True))
    op.add_column("outcome", sa.Column("import_id", sa.UUID(), nullable=True))
    op.create_index(
        "uq_outcome_one_indication",
        "outcome",
        ["submission_id"],
        unique=True,
        postgresql_where=sa.text("kind = 'indicated'"),
    )
    op.create_foreign_key(
        op.f("fk_outcome_import_id_outcome_import"),
        "outcome",
        "outcome_import",
        ["import_id"],
        ["id"],
    )
    op.create_table(
        "outcome_line_premium",
        sa.Column("outcome_id", sa.UUID(), nullable=False),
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
            nullable=False,
        ),
        sa.Column("premium", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.Column(
            "source",
            sa.Enum(
                "person",
                "import",
                "synthetic_history",
                "system_of_record",
                name="outcome_source",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("recorded_by_user_id", sa.UUID(), nullable=True),
        sa.Column("reported_on", sa.Date(), nullable=True),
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
            name=op.f("fk_outcome_line_premium_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["outcome_id"],
            ["outcome.id"],
            name=op.f("fk_outcome_line_premium_outcome_id_outcome"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["recorded_by_user_id"],
            ["app_user.id"],
            name=op.f("fk_outcome_line_premium_recorded_by_user_id_app_user"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_outcome_line_premium")),
        sa.UniqueConstraint("outcome_id", "line", name=op.f("uq_outcome_line_premium_outcome_id")),
    )
    op.create_index(
        op.f("ix_outcome_line_premium_organisation_id"),
        "outcome_line_premium",
        ["organisation_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_outcome_line_premium_outcome_id"),
        "outcome_line_premium",
        ["outcome_id"],
        unique=False,
    )
    op.create_table(
        "quote_snapshot",
        sa.Column("submission_id", sa.UUID(), nullable=False),
        sa.Column("outcome_id", sa.UUID(), nullable=False),
        sa.Column(
            "taken_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("known", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("reconstructed", sa.Boolean(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organisation_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_quote_snapshot_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["outcome_id"],
            ["outcome.id"],
            name=op.f("fk_quote_snapshot_outcome_id_outcome"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"],
            ["submission.id"],
            name=op.f("fk_quote_snapshot_submission_id_submission"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quote_snapshot")),
        sa.UniqueConstraint("outcome_id", name=op.f("uq_quote_snapshot_outcome_id")),
    )
    op.create_index(
        op.f("ix_quote_snapshot_organisation_id"),
        "quote_snapshot",
        ["organisation_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_quote_snapshot_submission_id"), "quote_snapshot", ["submission_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_quote_snapshot_submission_id"), table_name="quote_snapshot")
    op.drop_index(op.f("ix_quote_snapshot_organisation_id"), table_name="quote_snapshot")
    op.drop_table("quote_snapshot")
    op.drop_index(op.f("ix_outcome_line_premium_outcome_id"), table_name="outcome_line_premium")
    op.drop_index(
        op.f("ix_outcome_line_premium_organisation_id"), table_name="outcome_line_premium"
    )
    op.drop_table("outcome_line_premium")
    op.drop_constraint(op.f("fk_outcome_import_id_outcome_import"), "outcome", type_="foreignkey")
    op.drop_index(
        "uq_outcome_one_indication",
        table_name="outcome",
        postgresql_where=sa.text("kind = 'indicated'"),
    )
    op.drop_column("outcome", "import_id")
    op.drop_column("outcome", "occurred_at")
    op.drop_index(op.f("ix_outcome_import_organisation_id"), table_name="outcome_import")
    op.drop_table("outcome_import")
    op.execute("DELETE FROM outcome WHERE kind = 'indicated'")
    op.execute("UPDATE outcome SET source = 'import' WHERE source = 'system_of_record'")
    op.drop_index("uq_outcome_one_ending", table_name="outcome")
    op.create_index(
        "uq_outcome_one_ending",
        "outcome",
        ["submission_id"],
        unique=True,
        postgresql_where=sa.text("kind <> 'quoted'"),
    )
    _check("outcome", "source", "outcome_source", ["person", "import", "synthetic_history"])
    _check("outcome", "kind", "outcome_kind", ["quoted", "bound", "lost", "withdrawn"])
