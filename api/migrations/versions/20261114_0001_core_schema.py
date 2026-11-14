"""core schema

Revision ID: 0001
Revises:
"""

from collections.abc import Sequence

import geoalchemy2
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.create_table(
        "organisation",
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organisation")),
        sa.UniqueConstraint("slug", name=op.f("uq_organisation_slug")),
    )
    op.create_table(
        "app_user",
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("external_subject", sa.String(length=255), nullable=True),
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
            name=op.f("fk_app_user_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_app_user")),
        sa.UniqueConstraint("external_subject", name=op.f("uq_app_user_external_subject")),
        sa.UniqueConstraint("organisation_id", "email", name=op.f("uq_app_user_organisation_id")),
    )
    op.create_index(
        op.f("ix_app_user_organisation_id"), "app_user", ["organisation_id"], unique=False
    )
    op.create_table(
        "broker",
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("appointed", sa.Boolean(), nullable=False),
        sa.Column("email_domain", sa.String(length=255), nullable=True),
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
        sa.Column("street", sa.String(length=200), nullable=False),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("state", sa.String(length=2), nullable=False),
        sa.Column("postal_code", sa.String(length=10), nullable=False),
        sa.Column("county", sa.String(length=100), nullable=True),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_broker_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_broker")),
    )
    op.create_index(op.f("ix_broker_name"), "broker", ["name"], unique=False)
    op.create_index(op.f("ix_broker_organisation_id"), "broker", ["organisation_id"], unique=False)
    op.create_table(
        "insured",
        sa.Column("legal_name", sa.String(length=300), nullable=False),
        sa.Column("dba", sa.String(length=300), nullable=True),
        sa.Column("tax_id", sa.String(length=20), nullable=True),
        sa.Column("industry_code", sa.String(length=10), nullable=True),
        sa.Column("industry_description", sa.String(length=300), nullable=True),
        sa.Column("year_established", sa.Integer(), nullable=True),
        sa.Column("annual_revenue", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("annual_payroll", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("employees", sa.Integer(), nullable=True),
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
        sa.Column("street", sa.String(length=200), nullable=False),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("state", sa.String(length=2), nullable=False),
        sa.Column("postal_code", sa.String(length=10), nullable=False),
        sa.Column("county", sa.String(length=100), nullable=True),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_insured_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_insured")),
    )
    op.create_index(op.f("ix_insured_legal_name"), "insured", ["legal_name"], unique=False)
    op.create_index(
        op.f("ix_insured_organisation_id"), "insured", ["organisation_id"], unique=False
    )
    op.create_index(op.f("ix_insured_tax_id"), "insured", ["tax_id"], unique=False)
    op.create_table(
        "role",
        sa.Column(
            "key",
            sa.Enum(
                "underwriter",
                "underwriting_assistant",
                "underwriting_manager",
                "pricing_actuary",
                "administrator",
                name="role_key",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("description", sa.String(length=300), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organisation_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_role_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_role")),
        sa.UniqueConstraint("organisation_id", "key", name=op.f("uq_role_organisation_id")),
    )
    op.create_index(op.f("ix_role_organisation_id"), "role", ["organisation_id"], unique=False)
    op.create_table(
        "authority_limit",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column(
            "line",
            sa.Enum(
                "property",
                "general_liability",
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
                "max_total_insured_value",
                "max_liability_limit",
                "max_premium",
                name="authority_kind",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("amount", sa.Numeric(precision=16, scale=2), nullable=False),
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
            name=op.f("fk_authority_limit_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["app_user.id"],
            name=op.f("fk_authority_limit_user_id_app_user"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_authority_limit")),
        sa.UniqueConstraint("user_id", "line", "kind", name=op.f("uq_authority_limit_user_id")),
    )
    op.create_index(
        op.f("ix_authority_limit_organisation_id"),
        "authority_limit",
        ["organisation_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_authority_limit_user_id"), "authority_limit", ["user_id"], unique=False
    )
    op.create_table(
        "producer",
        sa.Column("broker_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("phone", sa.String(length=40), nullable=True),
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
            ["broker_id"], ["broker.id"], name=op.f("fk_producer_broker_id_broker")
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_producer_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_producer")),
    )
    op.create_index(op.f("ix_producer_broker_id"), "producer", ["broker_id"], unique=False)
    op.create_index(op.f("ix_producer_email"), "producer", ["email"], unique=False)
    op.create_index(
        op.f("ix_producer_organisation_id"), "producer", ["organisation_id"], unique=False
    )
    op.create_table(
        "user_role",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("role_id", sa.UUID(), nullable=False),
        sa.Column("organisation_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_user_role_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["role_id"], ["role.id"], name=op.f("fk_user_role_role_id_role"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["app_user.id"],
            name=op.f("fk_user_role_user_id_app_user"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", "role_id", name=op.f("pk_user_role")),
    )
    op.create_index(
        op.f("ix_user_role_organisation_id"), "user_role", ["organisation_id"], unique=False
    )
    op.create_table(
        "submission",
        sa.Column("reference", sa.String(length=30), nullable=False),
        sa.Column("insured_id", sa.UUID(), nullable=False),
        sa.Column("broker_id", sa.UUID(), nullable=False),
        sa.Column("producer_id", sa.UUID(), nullable=True),
        sa.Column("lines", postgresql.ARRAY(sa.String(length=40)), nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=True),
        sa.Column("expiration_date", sa.Date(), nullable=True),
        sa.Column(
            "stage",
            sa.Enum(
                "received",
                "extracted",
                "cleared",
                "triaged",
                "in_review",
                "priced",
                "quoted",
                "bound",
                "blocked",
                "declined",
                "lost",
                "withdrawn",
                name="stage",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column(
            "stage_entered_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("assigned_underwriter_id", sa.UUID(), nullable=True),
        sa.Column("prior_carrier", sa.String(length=200), nullable=True),
        sa.Column("originating_email", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("requested_coverage", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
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
            "cardinality(lines) > 0 AND lines <@ ARRAY['property', 'general_liability']::varchar[]",
            name=op.f("ck_submission_lines_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["assigned_underwriter_id"],
            ["app_user.id"],
            name=op.f("fk_submission_assigned_underwriter_id_app_user"),
        ),
        sa.ForeignKeyConstraint(
            ["broker_id"], ["broker.id"], name=op.f("fk_submission_broker_id_broker")
        ),
        sa.ForeignKeyConstraint(
            ["insured_id"], ["insured.id"], name=op.f("fk_submission_insured_id_insured")
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_submission_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["producer_id"], ["producer.id"], name=op.f("fk_submission_producer_id_producer")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_submission")),
        sa.UniqueConstraint(
            "organisation_id", "reference", name=op.f("uq_submission_organisation_id")
        ),
    )
    op.create_index(
        op.f("ix_submission_assigned_underwriter_id"),
        "submission",
        ["assigned_underwriter_id"],
        unique=False,
    )
    op.create_index(op.f("ix_submission_broker_id"), "submission", ["broker_id"], unique=False)
    op.create_index(op.f("ix_submission_insured_id"), "submission", ["insured_id"], unique=False)
    op.create_index(
        op.f("ix_submission_organisation_id"), "submission", ["organisation_id"], unique=False
    )
    op.create_index(
        "ix_submission_organisation_id_stage",
        "submission",
        ["organisation_id", "stage"],
        unique=False,
    )
    op.create_table(
        "activity_event",
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "actor_type",
            sa.Enum(
                "user",
                "system",
                "model",
                name="actor_type",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("actor_user_id", sa.UUID(), nullable=True),
        sa.Column("actor_label", sa.String(length=100), nullable=True),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("subject_type", sa.String(length=40), nullable=False),
        sa.Column("subject_id", sa.UUID(), nullable=False),
        sa.Column("submission_id", sa.UUID(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organisation_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["app_user.id"],
            name=op.f("fk_activity_event_actor_user_id_app_user"),
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_activity_event_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"],
            ["submission.id"],
            name=op.f("fk_activity_event_submission_id_submission"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_activity_event")),
    )
    op.create_index(op.f("ix_activity_event_action"), "activity_event", ["action"], unique=False)
    op.create_index(
        op.f("ix_activity_event_organisation_id"),
        "activity_event",
        ["organisation_id"],
        unique=False,
    )
    op.create_index(
        "ix_activity_event_submission",
        "activity_event",
        ["submission_id", "occurred_at"],
        unique=False,
    )
    op.create_table(
        "document",
        sa.Column("submission_id", sa.UUID(), nullable=False),
        sa.Column(
            "type",
            sa.Enum(
                "broker_email",
                "application",
                "statement_of_values",
                "loss_run",
                "other",
                "unknown",
                name="document_type",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("filename", sa.String(length=300), nullable=False),
        sa.Column("content_type", sa.String(length=100), nullable=False),
        sa.Column("storage_key", sa.String(length=500), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=True),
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
            name=op.f("fk_document_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"],
            ["submission.id"],
            name=op.f("fk_document_submission_id_submission"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document")),
    )
    op.create_index(
        op.f("ix_document_organisation_id"), "document", ["organisation_id"], unique=False
    )
    op.create_index(op.f("ix_document_submission_id"), "document", ["submission_id"], unique=False)
    op.create_table(
        "liability_exposure",
        sa.Column("submission_id", sa.UUID(), nullable=False),
        sa.Column("class_code", sa.String(length=20), nullable=False),
        sa.Column("class_description", sa.String(length=300), nullable=True),
        sa.Column(
            "exposure_basis",
            sa.Enum(
                "payroll",
                "sales",
                "area",
                name="exposure_basis",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("exposure_amount", sa.Numeric(precision=16, scale=2), nullable=False),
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
            name=op.f("fk_liability_exposure_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"],
            ["submission.id"],
            name=op.f("fk_liability_exposure_submission_id_submission"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_liability_exposure")),
    )
    op.create_index(
        op.f("ix_liability_exposure_organisation_id"),
        "liability_exposure",
        ["organisation_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_liability_exposure_submission_id"),
        "liability_exposure",
        ["submission_id"],
        unique=False,
    )
    op.create_table(
        "location",
        sa.Column("submission_id", sa.UUID(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column(
            "geog",
            geoalchemy2.types.Geography(
                geometry_type="POINT",
                srid=4326,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeogFromText",
                name="geography",
            ),
            sa.Computed(
                "ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)::geography", persisted=True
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
        sa.Column("street", sa.String(length=200), nullable=False),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("state", sa.String(length=2), nullable=False),
        sa.Column("postal_code", sa.String(length=10), nullable=False),
        sa.Column("county", sa.String(length=100), nullable=True),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_location_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"],
            ["submission.id"],
            name=op.f("fk_location_submission_id_submission"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_location")),
        sa.UniqueConstraint("submission_id", "number", name=op.f("uq_location_submission_id")),
    )
    op.create_index("ix_location_geog", "location", ["geog"], unique=False, postgresql_using="gist")
    op.create_index(
        op.f("ix_location_organisation_id"), "location", ["organisation_id"], unique=False
    )
    op.create_index(op.f("ix_location_submission_id"), "location", ["submission_id"], unique=False)
    op.create_table(
        "loss",
        sa.Column("submission_id", sa.UUID(), nullable=False),
        sa.Column(
            "line",
            sa.Enum(
                "property",
                "general_liability",
                name="line",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("policy_year", sa.Integer(), nullable=False),
        sa.Column("carrier", sa.String(length=200), nullable=True),
        sa.Column("claim_number", sa.String(length=60), nullable=True),
        sa.Column("date_of_loss", sa.Date(), nullable=True),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column("paid", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.Column("reserved", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "open",
                "closed",
                name="loss_status",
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
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_loss_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"],
            ["submission.id"],
            name=op.f("fk_loss_submission_id_submission"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_loss")),
    )
    op.create_index(op.f("ix_loss_organisation_id"), "loss", ["organisation_id"], unique=False)
    op.create_index(op.f("ix_loss_submission_id"), "loss", ["submission_id"], unique=False)
    op.create_table(
        "building",
        sa.Column("location_id", sa.UUID(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("description", sa.String(length=200), nullable=True),
        sa.Column(
            "construction_type",
            sa.Enum(
                "frame",
                "joisted_masonry",
                "non_combustible",
                "masonry_non_combustible",
                "modified_fire_resistive",
                "fire_resistive",
                name="construction_type",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=True,
        ),
        sa.Column("occupancy", sa.String(length=200), nullable=True),
        sa.Column("year_built", sa.Integer(), nullable=True),
        sa.Column("stories", sa.Integer(), nullable=True),
        sa.Column("square_feet", sa.Integer(), nullable=True),
        sa.Column("protection_class", sa.Integer(), nullable=True),
        sa.Column("sprinklered", sa.Boolean(), nullable=True),
        sa.Column("building_value", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("contents_value", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("business_income_value", sa.Numeric(precision=16, scale=2), nullable=True),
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
            "protection_class BETWEEN 1 AND 10", name=op.f("ck_building_protection_class_range")
        ),
        sa.ForeignKeyConstraint(
            ["location_id"],
            ["location.id"],
            name=op.f("fk_building_location_id_location"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_building_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_building")),
        sa.UniqueConstraint("location_id", "number", name=op.f("uq_building_location_id")),
    )
    op.create_index(op.f("ix_building_location_id"), "building", ["location_id"], unique=False)
    op.create_index(
        op.f("ix_building_organisation_id"), "building", ["organisation_id"], unique=False
    )
    op.create_table(
        "document_page",
        sa.Column("document_id", sa.UUID(), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organisation_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["document.id"],
            name=op.f("fk_document_page_document_id_document"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_document_page_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_page")),
        sa.UniqueConstraint(
            "document_id", "page_number", name=op.f("uq_document_page_document_id")
        ),
    )
    op.create_index(
        op.f("ix_document_page_document_id"), "document_page", ["document_id"], unique=False
    )
    op.create_index(
        op.f("ix_document_page_organisation_id"), "document_page", ["organisation_id"], unique=False
    )
    op.create_table(
        "fact",
        sa.Column("submission_id", sa.UUID(), nullable=False),
        sa.Column("subject_type", sa.String(length=40), nullable=False),
        sa.Column("subject_id", sa.UUID(), nullable=False),
        sa.Column("field", sa.String(length=80), nullable=False),
        sa.Column("value", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "source_type",
            sa.Enum(
                "document",
                "provider",
                "user",
                name="fact_source",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("document_id", sa.UUID(), nullable=True),
        sa.Column("page", sa.Integer(), nullable=True),
        sa.Column("quote", sa.Text(), nullable=True),
        sa.Column("provider", sa.String(length=100), nullable=True),
        sa.Column("source_user_id", sa.UUID(), nullable=True),
        sa.Column("confidence", sa.Numeric(precision=4, scale=3), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "proposed",
                "confirmed",
                "overridden",
                name="fact_status",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("reviewed_by_user_id", sa.UUID(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("original_value", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("override_reason", sa.Text(), nullable=True),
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
            "(source_type = 'document' AND document_id IS NOT NULL AND page IS NOT NULL AND quote IS NOT NULL) OR (source_type = 'provider' AND provider IS NOT NULL) OR (source_type = 'user' AND source_user_id IS NOT NULL)",
            name=op.f("ck_fact_source_complete"),
        ),
        sa.CheckConstraint(
            "status <> 'overridden' OR override_reason IS NOT NULL",
            name=op.f("ck_fact_override_has_reason"),
        ),
        sa.CheckConstraint(
            "status = 'proposed' OR (reviewed_by_user_id IS NOT NULL AND reviewed_at IS NOT NULL)",
            name=op.f("ck_fact_review_recorded"),
        ),
        sa.CheckConstraint("confidence BETWEEN 0 AND 1", name=op.f("ck_fact_confidence_range")),
        sa.ForeignKeyConstraint(
            ["document_id"], ["document.id"], name=op.f("fk_fact_document_id_document")
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_fact_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_user_id"],
            ["app_user.id"],
            name=op.f("fk_fact_reviewed_by_user_id_app_user"),
        ),
        sa.ForeignKeyConstraint(
            ["source_user_id"], ["app_user.id"], name=op.f("fk_fact_source_user_id_app_user")
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"],
            ["submission.id"],
            name=op.f("fk_fact_submission_id_submission"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_fact")),
    )
    op.create_index(op.f("ix_fact_organisation_id"), "fact", ["organisation_id"], unique=False)
    op.create_index(
        "ix_fact_subject", "fact", ["subject_type", "subject_id", "field"], unique=False
    )
    op.create_index(op.f("ix_fact_submission_id"), "fact", ["submission_id"], unique=False)

    # The activity log is append-only for every client of the database.
    op.execute(
        """
        CREATE FUNCTION activity_event_append_only() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'activity_event is append-only: % is not allowed', TG_OP;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        """
        CREATE TRIGGER activity_event_no_update_delete
        BEFORE UPDATE OR DELETE ON activity_event
        FOR EACH ROW EXECUTE FUNCTION activity_event_append_only()
        """
    )
    op.execute(
        """
        CREATE TRIGGER activity_event_no_truncate
        BEFORE TRUNCATE ON activity_event
        FOR EACH STATEMENT EXECUTE FUNCTION activity_event_append_only()
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER activity_event_no_truncate ON activity_event")
    op.execute("DROP TRIGGER activity_event_no_update_delete ON activity_event")
    op.execute("DROP FUNCTION activity_event_append_only()")
    op.drop_index(op.f("ix_fact_submission_id"), table_name="fact")
    op.drop_index("ix_fact_subject", table_name="fact")
    op.drop_index(op.f("ix_fact_organisation_id"), table_name="fact")
    op.drop_table("fact")
    op.drop_index(op.f("ix_document_page_organisation_id"), table_name="document_page")
    op.drop_index(op.f("ix_document_page_document_id"), table_name="document_page")
    op.drop_table("document_page")
    op.drop_index(op.f("ix_building_organisation_id"), table_name="building")
    op.drop_index(op.f("ix_building_location_id"), table_name="building")
    op.drop_table("building")
    op.drop_index(op.f("ix_loss_submission_id"), table_name="loss")
    op.drop_index(op.f("ix_loss_organisation_id"), table_name="loss")
    op.drop_table("loss")
    op.drop_index(op.f("ix_location_submission_id"), table_name="location")
    op.drop_index(op.f("ix_location_organisation_id"), table_name="location")
    op.drop_index("ix_location_geog", table_name="location", postgresql_using="gist")
    op.drop_table("location")
    op.drop_index(op.f("ix_liability_exposure_submission_id"), table_name="liability_exposure")
    op.drop_index(op.f("ix_liability_exposure_organisation_id"), table_name="liability_exposure")
    op.drop_table("liability_exposure")
    op.drop_index(op.f("ix_document_submission_id"), table_name="document")
    op.drop_index(op.f("ix_document_organisation_id"), table_name="document")
    op.drop_table("document")
    op.drop_index("ix_activity_event_submission", table_name="activity_event")
    op.drop_index(op.f("ix_activity_event_organisation_id"), table_name="activity_event")
    op.drop_index(op.f("ix_activity_event_action"), table_name="activity_event")
    op.drop_table("activity_event")
    op.drop_index("ix_submission_organisation_id_stage", table_name="submission")
    op.drop_index(op.f("ix_submission_organisation_id"), table_name="submission")
    op.drop_index(op.f("ix_submission_insured_id"), table_name="submission")
    op.drop_index(op.f("ix_submission_broker_id"), table_name="submission")
    op.drop_index(op.f("ix_submission_assigned_underwriter_id"), table_name="submission")
    op.drop_table("submission")
    op.drop_index(op.f("ix_user_role_organisation_id"), table_name="user_role")
    op.drop_table("user_role")
    op.drop_index(op.f("ix_producer_organisation_id"), table_name="producer")
    op.drop_index(op.f("ix_producer_email"), table_name="producer")
    op.drop_index(op.f("ix_producer_broker_id"), table_name="producer")
    op.drop_table("producer")
    op.drop_index(op.f("ix_authority_limit_user_id"), table_name="authority_limit")
    op.drop_index(op.f("ix_authority_limit_organisation_id"), table_name="authority_limit")
    op.drop_table("authority_limit")
    op.drop_index(op.f("ix_role_organisation_id"), table_name="role")
    op.drop_table("role")
    op.drop_index(op.f("ix_insured_tax_id"), table_name="insured")
    op.drop_index(op.f("ix_insured_organisation_id"), table_name="insured")
    op.drop_index(op.f("ix_insured_legal_name"), table_name="insured")
    op.drop_table("insured")
    op.drop_index(op.f("ix_broker_organisation_id"), table_name="broker")
    op.drop_index(op.f("ix_broker_name"), table_name="broker")
    op.drop_table("broker")
    op.drop_index(op.f("ix_app_user_organisation_id"), table_name="app_user")
    op.drop_table("app_user")
    op.drop_table("organisation")
