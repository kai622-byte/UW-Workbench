"""the development and trend factors

Depth contract DP13: `factor_load` and `factor_row`, loaded by the pricing actuary alone,
logged without approval. A lookup that moves no score and never feeds a premium.

Revision ID: 0024
Revises: 0023
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "factor_load",
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("filename", sa.String(length=300), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("loaded_by_user_id", sa.UUID(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("is_current", sa.Boolean(), nullable=False),
        sa.Column("synthetic", sa.Boolean(), server_default="false", nullable=False),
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
            name=op.f("fk_factor_load_loaded_by_user_id_app_user"),
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_factor_load_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_factor_load")),
        sa.UniqueConstraint(
            "organisation_id", "number", name=op.f("uq_factor_load_organisation_id")
        ),
    )
    op.create_index(
        op.f("ix_factor_load_organisation_id"), "factor_load", ["organisation_id"], unique=False
    )
    op.create_index(
        "uq_factor_load_current",
        "factor_load",
        ["organisation_id"],
        unique=True,
        postgresql_where=sa.text("is_current"),
    )
    op.create_table(
        "factor_row",
        sa.Column("load_id", sa.UUID(), nullable=False),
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
        sa.Column(
            "kind",
            sa.Enum(
                "development",
                "loss_trend",
                "exposure_trend",
                name="factor_kind",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("maturity_months", sa.Integer(), nullable=True),
        sa.Column(
            "measure",
            sa.Enum(
                "payroll",
                "sales",
                "area",
                "subcontracted_cost",
                "admissions",
                "units",
                "each",
                "operating_expenditures",
                "employees",
                "drivers",
                "cost_of_hire",
                "miles",
                "power_units",
                "insured_value",
                name="exposure_measure",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=True,
        ),
        sa.Column("factor", sa.Numeric(precision=8, scale=4), nullable=True),
        sa.Column("annual_rate", sa.Numeric(precision=8, scale=4), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organisation_id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "CASE WHEN kind = 'development'"
            " THEN factor IS NOT NULL AND maturity_months IS NOT NULL AND annual_rate IS NULL"
            " ELSE annual_rate IS NOT NULL AND factor IS NULL AND maturity_months IS NULL END",
            name=op.f("ck_factor_row_factor_or_rate"),
        ),
        sa.CheckConstraint(
            "(kind = 'exposure_trend') = (measure IS NOT NULL)",
            name=op.f("ck_factor_row_measure_for_exposure"),
        ),
        sa.ForeignKeyConstraint(
            ["load_id"],
            ["factor_load.id"],
            name=op.f("fk_factor_row_load_id_factor_load"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_factor_row_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_factor_row")),
    )
    op.create_index(op.f("ix_factor_row_load_id"), "factor_row", ["load_id"], unique=False)
    op.create_index(
        op.f("ix_factor_row_organisation_id"), "factor_row", ["organisation_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_factor_row_organisation_id"), table_name="factor_row")
    op.drop_index(op.f("ix_factor_row_load_id"), table_name="factor_row")
    op.drop_table("factor_row")
    op.drop_index(
        "uq_factor_load_current", table_name="factor_load", postgresql_where=sa.text("is_current")
    )
    op.drop_index(op.f("ix_factor_load_organisation_id"), table_name="factor_load")
    op.drop_table("factor_load")
