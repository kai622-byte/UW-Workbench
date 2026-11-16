"""email deletion: one logged exception to the append-only activity log

When a person deletes an email they uploaded (or a manager deletes one), the
events that describe it are redacted, not removed: their summary and details are
replaced and marked as redacted, and a deleted submission's id is cleared from
them. Who did what, when, and to which record stays as it was. Anything else is
still refused, as is every DELETE and TRUNCATE.

Revision ID: 0003
Revises: 0002
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION activity_event_append_only() RETURNS trigger AS $$
        BEGIN
            IF TG_OP = 'UPDATE'
               AND current_setting('workbench.redacting', true) = 'on'
               AND NEW.id = OLD.id
               AND NEW.organisation_id = OLD.organisation_id
               AND NEW.occurred_at = OLD.occurred_at
               AND NEW.actor_type = OLD.actor_type
               AND NEW.actor_user_id IS NOT DISTINCT FROM OLD.actor_user_id
               AND NEW.actor_label IS NOT DISTINCT FROM OLD.actor_label
               AND NEW.action = OLD.action
               AND NEW.subject_type = OLD.subject_type
               AND NEW.subject_id = OLD.subject_id
               AND (NEW.submission_id IS NULL OR NEW.submission_id = OLD.submission_id)
               AND NEW.details ->> 'redacted' = 'true'
            THEN
                RETURN NEW;
            END IF;
            RAISE EXCEPTION 'activity_event is append-only: % is not allowed', TG_OP;
        END;
        $$ LANGUAGE plpgsql
        """
    )


def downgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION activity_event_append_only() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'activity_event is append-only: % is not allowed', TG_OP;
        END;
        $$ LANGUAGE plpgsql
        """
    )
