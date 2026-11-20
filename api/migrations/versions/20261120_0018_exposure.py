"""exposure: one record for every line, earlier years, vehicles, underlying policies, class tables

Exposure research 6.1 and 6.2, adopted as the depth contract's D2. `liability_exposure`
becomes `exposure`: its rows are kept with line general liability, `exposure_basis` and
`exposure_amount` become `measure` and `amount`, and the facts and rules that named the old
record and fields are carried over. New: `exposure_period`, `vehicle`, `underlying_policy`,
`class_table`, `class_row`; the vehicle group's unit, use, garaging state and total value;
a building's roof year; a loss period's valuation date; the removal mark of DP12 on
premises, buildings and vehicle groups.

Revision ID: 0018
Revises: 0017
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _check(table: str, column: str, name: str, values: Sequence[str]) -> None:
    """Replace the CHECK constraint that limits `column` to a vocabulary's values."""
    listed = ", ".join(f"'{v}'" for v in values)
    op.drop_constraint(op.f(f"ck_{table}_{name}"), table, type_="check")
    op.create_check_constraint(op.f(f"ck_{table}_{name}"), table, f"{column} IN ({listed})")


def upgrade() -> None:
    # liability_exposure becomes exposure, keeping its rows (exposure research 6.1).
    op.rename_table("liability_exposure", "exposure")
    op.execute("ALTER INDEX pk_liability_exposure RENAME TO pk_exposure")
    op.execute(
        "ALTER INDEX ix_liability_exposure_organisation_id RENAME TO ix_exposure_organisation_id"
    )
    op.execute(
        "ALTER INDEX ix_liability_exposure_submission_id RENAME TO ix_exposure_submission_id"
    )
    op.execute(
        "ALTER TABLE exposure RENAME CONSTRAINT fk_liability_exposure_organisation_id_organisation"
        " TO fk_exposure_organisation_id_organisation"
    )
    op.execute(
        "ALTER TABLE exposure RENAME CONSTRAINT fk_liability_exposure_submission_id_submission"
        " TO fk_exposure_submission_id_submission"
    )
    op.drop_constraint(op.f("ck_liability_exposure_exposure_basis"), "exposure", type_="check")
    op.alter_column("exposure", "exposure_basis", new_column_name="measure")
    op.alter_column("exposure", "exposure_amount", new_column_name="amount", nullable=True)
    op.alter_column("exposure", "class_code", nullable=True)
    op.add_column(
        "exposure",
        sa.Column("line", sa.String(40), server_default="general_liability", nullable=False),
    )
    op.alter_column("exposure", "line", server_default=None)
    op.add_column("exposure", sa.Column("state", sa.String(length=2), nullable=True))
    op.add_column("exposure", sa.Column("location_id", sa.UUID(), nullable=True))
    op.add_column("exposure", sa.Column("unit_label", sa.String(length=100), nullable=True))
    op.add_column("exposure", sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("exposure", sa.Column("removed_by_user_id", sa.UUID(), nullable=True))
    op.add_column("exposure", sa.Column("removed_reason", sa.Text(), nullable=True))
    op.create_check_constraint(
        op.f("ck_exposure_line"),
        "exposure",
        "line IN ('general_liability', 'commercial_auto', 'workers_compensation', 'excess', 'property')",
    )
    op.create_check_constraint(
        op.f("ck_exposure_exposure_measure"),
        "exposure",
        "measure IN ('payroll', 'sales', 'area', 'subcontracted_cost', 'admissions', 'units', 'each', 'operating_expenditures', 'employees', 'drivers', 'cost_of_hire', 'miles', 'power_units', 'insured_value')",
    )
    op.create_foreign_key(
        op.f("fk_exposure_location_id_location"),
        "exposure",
        "location",
        ["location_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        op.f("fk_exposure_removed_by_user_id_app_user"),
        "exposure",
        "app_user",
        ["removed_by_user_id"],
        ["id"],
    )
    op.execute(
        "ALTER TABLE exposure ADD CONSTRAINT uq_exposure_one_row UNIQUE NULLS NOT DISTINCT"
        " (submission_id, line, class_code, state, location_id, measure)"
    )
    # The facts, rules and recorded results that named the old record and fields.
    op.execute(
        "UPDATE fact SET subject_type = 'exposure' WHERE subject_type = 'liability_exposure'"
    )
    op.execute(
        "UPDATE fact SET field = 'measure' WHERE subject_type = 'exposure' AND field = 'exposure_basis'"
    )
    op.execute(
        "UPDATE fact SET field = 'amount' WHERE subject_type = 'exposure' AND field = 'exposure_amount'"
    )
    _check(
        "rule",
        "applies_to",
        "rule_subject",
        [
            "submission",
            "line",
            "vehicle_group",
            "liability_exposure",
            "location",
            "building",
            "claim",
            "exposure",
        ],
    )
    op.execute("UPDATE rule SET applies_to = 'exposure' WHERE applies_to = 'liability_exposure'")
    op.execute(
        """
        UPDATE rule SET conditions = (
            SELECT jsonb_agg(
                CASE c->>'field'
                    WHEN 'exposure_basis' THEN jsonb_set(c, '{field}', '"measure"')
                    WHEN 'exposure_amount' THEN jsonb_set(c, '{field}', '"amount"')
                    ELSE c
                END
            )
            FROM jsonb_array_elements(conditions) AS c
        )
        WHERE applies_to = 'exposure' AND jsonb_array_length(conditions) > 0
        """
    )
    _check(
        "rule",
        "applies_to",
        "rule_subject",
        [
            "submission",
            "line",
            "vehicle_group",
            "exposure",
            "location",
            "building",
            "claim",
            "vehicle",
            "underlying_policy",
            "named_insured",
        ],
    )
    op.execute(
        """
        UPDATE rule_result SET subjects = (
            SELECT jsonb_agg(
                CASE WHEN s->>'kind' = 'liability_exposure'
                    THEN jsonb_set(s, '{kind}', '"exposure"') ELSE s END
            )
            FROM jsonb_array_elements(subjects) AS s
        )
        WHERE subjects::text LIKE '%liability_exposure%'
        """
    )
    op.execute(
        """
        UPDATE rule_result SET facts_read = (
            SELECT jsonb_agg(
                CASE WHEN f->>'subject_type' = 'liability_exposure'
                    THEN jsonb_set(
                        jsonb_set(f, '{subject_type}', '"exposure"'),
                        '{field}',
                        to_jsonb(
                            CASE f->>'field'
                                WHEN 'exposure_basis' THEN 'measure'
                                WHEN 'exposure_amount' THEN 'amount'
                                ELSE f->>'field'
                            END
                        )
                    )
                    ELSE f END
            )
            FROM jsonb_array_elements(facts_read) AS f
        )
        WHERE facts_read::text LIKE '%liability_exposure%'
        """
    )
    op.execute(
        """
        UPDATE decision_basis SET facts = (
            SELECT jsonb_agg(
                CASE WHEN f->>'subject_type' = 'liability_exposure'
                    THEN jsonb_set(
                        jsonb_set(f, '{subject_type}', '"exposure"'),
                        '{field}',
                        to_jsonb(
                            CASE f->>'field'
                                WHEN 'exposure_basis' THEN 'measure'
                                WHEN 'exposure_amount' THEN 'amount'
                                ELSE f->>'field'
                            END
                        )
                    )
                    ELSE f END
            )
            FROM jsonb_array_elements(facts) AS f
        )
        WHERE facts::text LIKE '%liability_exposure%'
        """
    )
    op.create_table(
        "class_table",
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
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column(
            "source",
            sa.Enum(
                "own",
                "licensed",
                name="class_table_source",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column(
            "states", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False
        ),
        sa.Column("filename", sa.String(length=300), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("loaded_by_user_id", sa.UUID(), nullable=True),
        sa.Column("row_count", sa.Integer(), nullable=False),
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
        sa.ForeignKeyConstraint(
            ["loaded_by_user_id"],
            ["app_user.id"],
            name=op.f("fk_class_table_loaded_by_user_id_app_user"),
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_class_table_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_class_table")),
    )
    op.create_index(
        op.f("ix_class_table_organisation_id"), "class_table", ["organisation_id"], unique=False
    )
    op.create_table(
        "class_row",
        sa.Column("table_id", sa.UUID(), nullable=False),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("description", sa.String(length=300), nullable=False),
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
        sa.Column("unit_label", sa.String(length=100), nullable=True),
        sa.Column("group", sa.String(length=100), nullable=True),
        sa.Column("hazard_group", sa.String(length=40), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organisation_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_class_row_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["table_id"],
            ["class_table.id"],
            name=op.f("fk_class_row_table_id_class_table"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_class_row")),
        sa.UniqueConstraint("table_id", "code", name=op.f("uq_class_row_table_id")),
    )
    op.create_index(
        op.f("ix_class_row_organisation_id"), "class_row", ["organisation_id"], unique=False
    )
    op.create_index(op.f("ix_class_row_table_id"), "class_row", ["table_id"], unique=False)
    op.create_table(
        "exposure_period",
        sa.Column("submission_id", sa.UUID(), nullable=False),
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
            nullable=False,
        ),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                "estimated",
                "audited",
                "not_stated",
                name="exposure_period_kind",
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
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("removed_by_user_id", sa.UUID(), nullable=True),
        sa.Column("removed_reason", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_exposure_period_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["removed_by_user_id"],
            ["app_user.id"],
            name=op.f("fk_exposure_period_removed_by_user_id_app_user"),
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"],
            ["submission.id"],
            name=op.f("fk_exposure_period_submission_id_submission"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_exposure_period")),
        sa.UniqueConstraint(
            "submission_id",
            "line",
            "measure",
            "period_start",
            name=op.f("uq_exposure_period_submission_id"),
        ),
    )
    op.create_index(
        op.f("ix_exposure_period_organisation_id"),
        "exposure_period",
        ["organisation_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_exposure_period_submission_id"), "exposure_period", ["submission_id"], unique=False
    )
    op.create_table(
        "underlying_policy",
        sa.Column("submission_id", sa.UUID(), nullable=False),
        sa.Column(
            "line",
            sa.Enum(
                "general_liability",
                "commercial_auto",
                "employers_liability",
                "excess",
                "other",
                name="underlying_line",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("description", sa.String(length=300), nullable=True),
        sa.Column("carrier", sa.String(length=200), nullable=True),
        sa.Column("period_start", sa.Date(), nullable=True),
        sa.Column("period_end", sa.Date(), nullable=True),
        sa.Column("limit_each", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("limit_aggregate", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("premium", sa.Numeric(precision=16, scale=2), nullable=True),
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
            name=op.f("fk_underlying_policy_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["removed_by_user_id"],
            ["app_user.id"],
            name=op.f("fk_underlying_policy_removed_by_user_id_app_user"),
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"],
            ["submission.id"],
            name=op.f("fk_underlying_policy_submission_id_submission"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_underlying_policy")),
    )
    op.create_index(
        op.f("ix_underlying_policy_organisation_id"),
        "underlying_policy",
        ["organisation_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_underlying_policy_submission_id"),
        "underlying_policy",
        ["submission_id"],
        unique=False,
    )
    op.create_table(
        "vehicle",
        sa.Column("submission_id", sa.UUID(), nullable=False),
        sa.Column("vehicle_group_id", sa.UUID(), nullable=True),
        sa.Column("vin", sa.String(length=17), nullable=False),
        sa.Column("model_year", sa.Integer(), nullable=True),
        sa.Column(
            "model_year_from",
            sa.Enum(
                "vin",
                "document",
                name="model_year_from",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=True,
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
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("removed_by_user_id", sa.UUID(), nullable=True),
        sa.Column("removed_reason", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_vehicle_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["removed_by_user_id"],
            ["app_user.id"],
            name=op.f("fk_vehicle_removed_by_user_id_app_user"),
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"],
            ["submission.id"],
            name=op.f("fk_vehicle_submission_id_submission"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["vehicle_group_id"],
            ["vehicle_group.id"],
            name=op.f("fk_vehicle_vehicle_group_id_vehicle_group"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_vehicle")),
        sa.UniqueConstraint("submission_id", "vin", name=op.f("uq_vehicle_submission_id")),
    )
    op.create_index(
        op.f("ix_vehicle_organisation_id"), "vehicle", ["organisation_id"], unique=False
    )
    op.create_index(op.f("ix_vehicle_submission_id"), "vehicle", ["submission_id"], unique=False)
    op.add_column(
        "vehicle_group",
        sa.Column(
            "unit",
            sa.Enum(
                "truck",
                "tractor",
                "trailer",
                name="vehicle_unit",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=True,
        ),
    )
    op.add_column(
        "vehicle_group",
        sa.Column(
            "business_use",
            sa.Enum(
                "service",
                "retail",
                "commercial",
                name="business_use",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=True,
        ),
    )
    op.add_column("vehicle_group", sa.Column("garaging_state", sa.String(length=2), nullable=True))
    op.add_column(
        "vehicle_group", sa.Column("total_value", sa.Numeric(precision=16, scale=2), nullable=True)
    )
    op.add_column(
        "vehicle_group", sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("vehicle_group", sa.Column("removed_by_user_id", sa.UUID(), nullable=True))
    op.add_column("vehicle_group", sa.Column("removed_reason", sa.Text(), nullable=True))
    op.create_foreign_key(
        op.f("fk_vehicle_group_removed_by_user_id_app_user"),
        "vehicle_group",
        "app_user",
        ["removed_by_user_id"],
        ["id"],
    )
    op.add_column("building", sa.Column("roof_year", sa.Integer(), nullable=True))
    op.add_column("building", sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("building", sa.Column("removed_by_user_id", sa.UUID(), nullable=True))
    op.add_column("building", sa.Column("removed_reason", sa.Text(), nullable=True))
    op.create_foreign_key(
        op.f("fk_building_removed_by_user_id_app_user"),
        "building",
        "app_user",
        ["removed_by_user_id"],
        ["id"],
    )
    op.add_column("location", sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("location", sa.Column("removed_by_user_id", sa.UUID(), nullable=True))
    op.add_column("location", sa.Column("removed_reason", sa.Text(), nullable=True))
    op.create_foreign_key(
        op.f("fk_location_removed_by_user_id_app_user"),
        "location",
        "app_user",
        ["removed_by_user_id"],
        ["id"],
    )
    op.add_column("loss_period", sa.Column("valuation_date", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("loss_period", "valuation_date")
    op.drop_constraint(
        op.f("fk_location_removed_by_user_id_app_user"), "location", type_="foreignkey"
    )
    op.drop_column("location", "removed_reason")
    op.drop_column("location", "removed_by_user_id")
    op.drop_column("location", "removed_at")
    op.drop_constraint(
        op.f("fk_building_removed_by_user_id_app_user"), "building", type_="foreignkey"
    )
    op.drop_column("building", "removed_reason")
    op.drop_column("building", "removed_by_user_id")
    op.drop_column("building", "removed_at")
    op.drop_column("building", "roof_year")
    op.drop_constraint(
        op.f("fk_vehicle_group_removed_by_user_id_app_user"), "vehicle_group", type_="foreignkey"
    )
    op.drop_column("vehicle_group", "removed_reason")
    op.drop_column("vehicle_group", "removed_by_user_id")
    op.drop_column("vehicle_group", "removed_at")
    op.drop_column("vehicle_group", "total_value")
    op.drop_column("vehicle_group", "garaging_state")
    op.drop_column("vehicle_group", "business_use")
    op.drop_column("vehicle_group", "unit")
    op.drop_index(op.f("ix_vehicle_submission_id"), table_name="vehicle")
    op.drop_index(op.f("ix_vehicle_organisation_id"), table_name="vehicle")
    op.drop_table("vehicle")
    op.drop_index(op.f("ix_underlying_policy_submission_id"), table_name="underlying_policy")
    op.drop_index(op.f("ix_underlying_policy_organisation_id"), table_name="underlying_policy")
    op.drop_table("underlying_policy")
    op.drop_index(op.f("ix_exposure_period_submission_id"), table_name="exposure_period")
    op.drop_index(op.f("ix_exposure_period_organisation_id"), table_name="exposure_period")
    op.drop_table("exposure_period")
    op.drop_index(op.f("ix_class_row_table_id"), table_name="class_row")
    op.drop_index(op.f("ix_class_row_organisation_id"), table_name="class_row")
    op.drop_table("class_row")
    op.drop_index(op.f("ix_class_table_organisation_id"), table_name="class_table")
    op.drop_table("class_table")
    op.execute(
        """
        UPDATE decision_basis SET facts = (
            SELECT jsonb_agg(
                CASE WHEN f->>'subject_type' = 'exposure'
                    THEN jsonb_set(
                        jsonb_set(f, '{subject_type}', '"liability_exposure"'),
                        '{field}',
                        to_jsonb(
                            CASE f->>'field'
                                WHEN 'measure' THEN 'exposure_basis'
                                WHEN 'amount' THEN 'exposure_amount'
                                ELSE f->>'field'
                            END
                        )
                    )
                    ELSE f END
            )
            FROM jsonb_array_elements(facts) AS f
        )
        WHERE facts::text LIKE '%"exposure"%'
        """
    )
    op.execute(
        """
        UPDATE rule_result SET subjects = (
            SELECT jsonb_agg(
                CASE WHEN s->>'kind' = 'exposure'
                    THEN jsonb_set(s, '{kind}', '"liability_exposure"') ELSE s END
            )
            FROM jsonb_array_elements(subjects) AS s
        )
        WHERE subjects::text LIKE '%"exposure"%'
        """
    )
    op.execute(
        """
        UPDATE rule_result SET facts_read = (
            SELECT jsonb_agg(
                CASE WHEN f->>'subject_type' = 'exposure'
                    THEN jsonb_set(
                        jsonb_set(f, '{subject_type}', '"liability_exposure"'),
                        '{field}',
                        to_jsonb(
                            CASE f->>'field'
                                WHEN 'measure' THEN 'exposure_basis'
                                WHEN 'amount' THEN 'exposure_amount'
                                ELSE f->>'field'
                            END
                        )
                    )
                    ELSE f END
            )
            FROM jsonb_array_elements(facts_read) AS f
        )
        WHERE facts_read::text LIKE '%"exposure"%'
        """
    )
    _check(
        "rule",
        "applies_to",
        "rule_subject",
        [
            "submission",
            "line",
            "vehicle_group",
            "liability_exposure",
            "location",
            "building",
            "claim",
            "exposure",
        ],
    )
    op.execute(
        """
        UPDATE rule SET conditions = (
            SELECT jsonb_agg(
                CASE c->>'field'
                    WHEN 'measure' THEN jsonb_set(c, '{field}', '"exposure_basis"')
                    WHEN 'amount' THEN jsonb_set(c, '{field}', '"exposure_amount"')
                    ELSE c
                END
            )
            FROM jsonb_array_elements(conditions) AS c
        )
        WHERE applies_to = 'exposure' AND jsonb_array_length(conditions) > 0
        """
    )
    op.execute("UPDATE rule SET applies_to = 'liability_exposure' WHERE applies_to = 'exposure'")
    op.execute(
        "DELETE FROM rule WHERE applies_to IN ('vehicle', 'underlying_policy', 'named_insured')"
    )
    _check(
        "rule",
        "applies_to",
        "rule_subject",
        [
            "submission",
            "line",
            "vehicle_group",
            "liability_exposure",
            "location",
            "building",
            "claim",
        ],
    )
    op.execute(
        "UPDATE fact SET field = 'exposure_amount' WHERE subject_type = 'exposure' AND field = 'amount'"
    )
    op.execute(
        "UPDATE fact SET field = 'exposure_basis' WHERE subject_type = 'exposure' AND field = 'measure'"
    )
    op.execute(
        "UPDATE fact SET subject_type = 'liability_exposure' WHERE subject_type = 'exposure'"
    )
    # The records that go, and their facts: a fact names its record by id alone.
    op.execute(
        "DELETE FROM fact WHERE subject_type IN ('exposure_period', 'vehicle', 'underlying_policy')"
    )
    op.execute(
        "DELETE FROM fact WHERE subject_type = 'liability_exposure' AND (field IN"
        " ('line', 'state', 'location_number', 'unit_label') OR subject_id IN (SELECT id FROM"
        " exposure WHERE line <> 'general_liability' OR measure NOT IN ('payroll', 'sales',"
        " 'area') OR amount IS NULL OR class_code IS NULL))"
    )
    op.execute(
        "DELETE FROM fact WHERE (subject_type = 'building' AND field = 'roof_year')"
        " OR (subject_type = 'loss_period' AND field = 'valuation_date')"
        " OR (subject_type = 'vehicle_group' AND field IN"
        " ('unit', 'business_use', 'garaging_state', 'total_value'))"
    )
    # Rows of other lines, or with measures the old record did not have, cannot go back.
    op.execute(
        "DELETE FROM exposure WHERE line <> 'general_liability'"
        " OR measure NOT IN ('payroll', 'sales', 'area') OR amount IS NULL OR class_code IS NULL"
    )
    op.drop_constraint(op.f("uq_exposure_one_row"), "exposure", type_="unique")
    op.drop_constraint(
        op.f("fk_exposure_removed_by_user_id_app_user"), "exposure", type_="foreignkey"
    )
    op.drop_constraint(op.f("fk_exposure_location_id_location"), "exposure", type_="foreignkey")
    op.drop_constraint(op.f("ck_exposure_exposure_measure"), "exposure", type_="check")
    op.drop_constraint(op.f("ck_exposure_line"), "exposure", type_="check")
    for column in (
        "removed_reason",
        "removed_by_user_id",
        "removed_at",
        "unit_label",
        "location_id",
        "state",
        "line",
    ):
        op.drop_column("exposure", column)
    op.alter_column("exposure", "class_code", nullable=False)
    op.alter_column("exposure", "amount", new_column_name="exposure_amount", nullable=False)
    op.alter_column("exposure", "measure", new_column_name="exposure_basis")
    op.create_check_constraint(
        op.f("ck_liability_exposure_exposure_basis"),
        "exposure",
        "exposure_basis IN ('payroll', 'sales', 'area')",
    )
    op.execute(
        "ALTER TABLE exposure RENAME CONSTRAINT fk_exposure_submission_id_submission"
        " TO fk_liability_exposure_submission_id_submission"
    )
    op.execute(
        "ALTER TABLE exposure RENAME CONSTRAINT fk_exposure_organisation_id_organisation"
        " TO fk_liability_exposure_organisation_id_organisation"
    )
    op.execute(
        "ALTER INDEX ix_exposure_submission_id RENAME TO ix_liability_exposure_submission_id"
    )
    op.execute(
        "ALTER INDEX ix_exposure_organisation_id RENAME TO ix_liability_exposure_organisation_id"
    )
    op.execute("ALTER INDEX pk_exposure RENAME TO pk_liability_exposure")
    op.rename_table("exposure", "liability_exposure")
