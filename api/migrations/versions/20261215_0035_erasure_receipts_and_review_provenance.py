"""erasure receipts and review provenance

Revision ID: 0035
Revises: 0034
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0035"
down_revision: str | None = "0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
        CREATE FUNCTION public.check_email_redaction() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog AS $$
        BEGIN
            IF NEW.summary = 'Removed when the email it concerned was deleted'
               AND EXISTS (
                   SELECT FROM public.activity_event d
                   JOIN public.inbound_email e ON e.id=d.subject_id
                     AND e.organisation_id=d.organisation_id AND NOT e.retention_hold
                   WHERE d.organisation_id=OLD.organisation_id
                     AND d.action='email.deleted' AND d.subject_type='inbound_email'
                     AND d.actor_user_id IS NOT NULL AND d.id <> OLD.id
                     AND (OLD.subject_type='inbound_email' AND OLD.subject_id=e.id
                       OR OLD.details->>'inbound_email_id'=e.id::text
                       OR EXISTS (
                         SELECT FROM public.email_submission s
                         WHERE s.organisation_id=e.organisation_id AND s.inbound_email_id=e.id
                           AND s.submission_id=OLD.submission_id
                           AND (s.role='origin' OR OLD.action LIKE 'agent.%'))
                       OR EXISTS (
                         SELECT FROM public.document f
                         WHERE f.organisation_id=e.organisation_id
                           AND (f.inbound_email_id=e.id OR EXISTS (
                             SELECT FROM public.email_submission l
                             WHERE l.organisation_id=e.organisation_id AND l.inbound_email_id=e.id
                               AND l.submission_id=f.submission_id AND l.role='origin'))
                           AND ((OLD.subject_type='document' AND OLD.subject_id=f.id)
                             OR (OLD.subject_type='fact' AND EXISTS (
                               SELECT FROM public.fact a WHERE a.organisation_id=e.organisation_id
                                 AND a.document_id=f.id AND a.id=OLD.subject_id))))
                       OR (OLD.subject_type='fact' AND EXISTS (
                         SELECT FROM public.fact a JOIN public.email_submission l
                           ON l.submission_id=a.submission_id AND l.organisation_id=a.organisation_id
                         WHERE l.organisation_id=e.organisation_id AND l.inbound_email_id=e.id
                           AND l.role='origin' AND a.id=OLD.subject_id)))
                     AND NEW.details=jsonb_build_object('redacted',true,'deletion_event_id',d.id)
                     AND (NEW.submission_id IS NOT DISTINCT FROM OLD.submission_id OR
                         (NEW.submission_id IS NULL AND EXISTS (
                             SELECT FROM public.email_submission l
                             WHERE l.organisation_id=d.organisation_id AND l.inbound_email_id=e.id
                               AND l.submission_id=OLD.submission_id AND l.role='origin')))
               )
            THEN RETURN NEW;
            END IF;
            RAISE EXCEPTION 'activity_event is append-only outside email deletion';
        END;
        $$;
        CREATE TRIGGER check_email_redaction BEFORE UPDATE ON public.activity_event
        FOR EACH ROW EXECUTE FUNCTION public.check_email_redaction()
    """)
    op.create_table(
        "erasure",
        sa.Column("email_id", sa.Uuid(), nullable=False),
        sa.Column("destination", sa.String(length=20), nullable=False),
        sa.Column("target", sa.Text(), nullable=True),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "requested_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organisation_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_erasure_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_erasure")),
    )
    op.create_index(op.f("ix_erasure_email_id"), "erasure", ["email_id"], unique=False)
    op.create_index(
        op.f("ix_erasure_organisation_id"), "erasure", ["organisation_id"], unique=False
    )
    op.add_column("agent_run", sa.Column("record_digest", sa.String(length=64), nullable=True))
    op.add_column("agent_run", sa.Column("input_digest", sa.String(length=64), nullable=True))
    op.add_column("agent_run", sa.Column("accepted_by", sa.UUID(), nullable=True))
    op.add_column("agent_run", sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key(
        op.f("fk_agent_run_accepted_by_app_user"), "agent_run", "app_user", ["accepted_by"], ["id"]
    )
    op.add_column(
        "inbound_email",
        sa.Column("retention_hold", sa.Boolean(), server_default="false", nullable=False),
    )


def downgrade() -> None:
    config = op.get_context().config
    if config is None or not config.attributes.get("reset_synthetic"):
        op.execute("""
            DO $$ BEGIN
              IF EXISTS (SELECT FROM erasure)
                OR EXISTS (SELECT FROM agent_run WHERE input_digest IS NOT NULL OR accepted_at IS NOT NULL OR record_digest IS NOT NULL)
              THEN RAISE EXCEPTION 'Restore a matched backup and reconcile erasures before rollback';
              END IF;
            END $$
        """)
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT FROM erasure WHERE completed_at IS NULL)
              OR EXISTS (SELECT FROM inbound_email WHERE retention_hold)
          THEN RAISE EXCEPTION 'Unresolved erasures or holds prevent rollback';
          END IF;
        END $$;
        DROP TRIGGER check_email_redaction ON public.activity_event;
        DROP FUNCTION public.check_email_redaction()
    """)
    op.drop_column("inbound_email", "retention_hold")
    op.drop_constraint(op.f("fk_agent_run_accepted_by_app_user"), "agent_run", type_="foreignkey")
    op.drop_column("agent_run", "accepted_at")
    op.drop_column("agent_run", "accepted_by")
    op.drop_column("agent_run", "input_digest")
    op.drop_column("agent_run", "record_digest")
    op.drop_index(op.f("ix_erasure_organisation_id"), table_name="erasure")
    op.drop_index(op.f("ix_erasure_email_id"), table_name="erasure")
    op.drop_table("erasure")
