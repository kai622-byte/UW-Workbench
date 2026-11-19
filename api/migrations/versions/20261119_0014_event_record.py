"""event record: one append-only row per thing that happened, to count from (DP5)

Written only by `app.activity.record` through `app.events`. A trigger refuses UPDATE,
DELETE and TRUNCATE with no exception: an event holds no words of a person's, so there is
nothing to redact. `submission_id` carries no foreign key, so a count survives a
submission deleted with its email.

The history is backfilled from the activity log for the kinds that exist today, with a
frozen copy of the mapping in `app.events` as it stands at this revision. The synthetic
history's import entry gives each closed submission its opening, its quote and its ending
at the dates the history has.

Revision ID: 0014
Revises: 0013
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_KINDS = (
    "email_received", "delivery_received", "document_received", "document_read",
    "submission_opened", "extracted", "clearance_flag_opened", "clearance_flag_resolved",
    "cleared", "clearance_lapsed", "clearance_revoked", "sanctions_screened", "triaged",
    "scored", "assigned", "line_dropped", "moved_to_review", "declined", "withdrawn",
    "blocked", "waiting_started", "waiting_ended", "draft_copied", "ask_item_received",
    "summary_written", "value_confirmed", "value_corrected", "flag_spotted", "flag_decided",
    "completed", "indicated", "quoted", "bound", "lost", "file_opened", "version_submitted",
    "version_approved", "table_loaded",
)  # fmt: skip
_LINES = ("general_liability", "commercial_auto", "workers_compensation", "excess", "property")
_STAGES = (
    "received", "extracted", "cleared", "triaged", "in_review", "ready_for_rating", "bound",
    "blocked", "declined", "lost", "withdrawn",
)  # fmt: skip


def _enum(values: Sequence[str], name: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=40)


# Activity action -> event kind, for actions whose kind does not depend on their details.
_PLAIN = {
    "email.received": "email_received",
    "delivery.received": "delivery_received",
    "submission.document_added": "document_received",
    "document.extracted": "document_read",
    "submission.received": "submission_opened",
    "clearance.flag_raised": "clearance_flag_opened",
    "clearance.flag_resolved": "clearance_flag_resolved",
    "triage.scored": "scored",
    "submission.assigned": "assigned",
    "submission.waiting_on_broker": "waiting_started",
    "submission.broker_replied": "waiting_ended",
    "summary.written": "summary_written",
    "fact.confirmed": "value_confirmed",
    "fact.overridden": "value_corrected",
    "fact.entered": "value_corrected",
    "config.submitted": "version_submitted",
    "config.approved": "version_approved",
    "config.loaded": "table_loaded",
    "profitability.loaded": "table_loaded",
}
# A stage change -> the kind for the stage moved to.
_STAGE_KINDS = {
    "extracted": "extracted",
    "cleared": "cleared",
    "triaged": "triaged",
    "in_review": "moved_to_review",
    "ready_for_rating": "completed",
    "declined": "declined",
    "withdrawn": "withdrawn",
    "blocked": "blocked",
    "bound": "bound",
    "lost": "lost",
}
_ACTOR = "CASE a.actor_type WHEN 'user' THEN 'person' WHEN 'model' THEN 'model' ELSE 'system' END"


def _values(mapping: dict[str, str]) -> str:
    return ", ".join(f"('{k}', '{v}')" for k, v in mapping.items())


def upgrade() -> None:
    op.create_table(
        "event",
        sa.Column("kind", _enum(_KINDS, "event_kind"), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("submission_id", sa.UUID(), nullable=True),
        sa.Column("line", _enum(_LINES, "line"), nullable=True),
        sa.Column(
            "actor_type",
            _enum(("person", "system", "model", "import"), "event_actor"),
            nullable=False,
        ),
        sa.Column("actor_user_id", sa.UUID(), nullable=True),
        sa.Column("stage_from", _enum(_STAGES, "stage_from"), nullable=True),
        sa.Column("stage_to", _enum(_STAGES, "stage_to"), nullable=True),
        sa.Column("subject_type", sa.String(length=40), nullable=True),
        sa.Column("subject_id", sa.UUID(), nullable=True),
        sa.Column(
            "measures",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.Column("activity_event_id", sa.UUID(), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organisation_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["activity_event_id"],
            ["activity_event.id"],
            name=op.f("fk_event_activity_event_id_activity_event"),
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"], ["app_user.id"], name=op.f("fk_event_actor_user_id_app_user")
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisation.id"],
            name=op.f("fk_event_organisation_id_organisation"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_event")),
    )
    op.create_index("ix_event_kind", "event", ["organisation_id", "kind", "occurred_at"])
    op.create_index(op.f("ix_event_organisation_id"), "event", ["organisation_id"])
    op.create_index("ix_event_submission", "event", ["submission_id", "occurred_at"])
    op.execute(
        """
        CREATE FUNCTION event_append_only() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'event is append-only: % is not allowed', TG_OP;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        """
        CREATE TRIGGER event_no_update_delete BEFORE UPDATE OR DELETE ON event
        FOR EACH ROW EXECUTE FUNCTION event_append_only()
        """
    )
    op.execute(
        """
        CREATE TRIGGER event_no_truncate BEFORE TRUNCATE ON event
        FOR EACH STATEMENT EXECUTE FUNCTION event_append_only()
        """
    )
    _backfill()


def _backfill() -> None:
    insert = (
        "INSERT INTO event (id, organisation_id, kind, occurred_at, submission_id, actor_type,"
        " actor_user_id, stage_from, stage_to, subject_type, subject_id, measures,"
        " activity_event_id)"
    )
    # Actions whose kind is fixed.
    op.execute(
        f"""
        {insert}
        SELECT gen_random_uuid(), a.organisation_id, m.kind, a.occurred_at, a.submission_id,
               {_ACTOR}, a.actor_user_id, NULL, NULL, a.subject_type, a.subject_id,
               CASE WHEN m.kind = 'scored' THEN jsonb_build_object(
                        'state', a.details->'state', 'value', a.details->'value',
                        'tier', a.details->'tier')
                    WHEN m.kind = 'clearance_flag_opened' THEN jsonb_build_object(
                        'finding_kind', a.details->'kind')
                    WHEN m.kind IN ('version_submitted', 'version_approved') THEN
                        jsonb_build_object('config_kind', a.details->'kind')
                    ELSE '{{}}'::jsonb END,
               a.id
        FROM activity_event a JOIN (VALUES {_values(_PLAIN)}) AS m(action, kind)
          ON m.action = a.action
        """
    )
    # Stage changes, by the stage moved to.
    op.execute(
        f"""
        {insert}
        SELECT gen_random_uuid(), a.organisation_id, m.kind, a.occurred_at, a.submission_id,
               {_ACTOR}, a.actor_user_id, a.details->>'from_stage', a.details->>'to_stage',
               a.subject_type, a.subject_id, '{{}}'::jsonb, a.id
        FROM activity_event a JOIN (VALUES {_values(_STAGE_KINDS)}) AS m(stage, kind)
          ON m.stage = a.details->>'to_stage'
        WHERE a.action = 'submission.stage_changed'
          -- An ending from ready for rating comes from an outcome, counted below.
          AND NOT (a.details->>'from_stage' = 'ready_for_rating'
                   AND a.details->>'to_stage' IN ('bound', 'lost', 'withdrawn', 'declined',
                                                  'blocked'))
        """
    )
    # An outcome a person recorded, at the date it happened, not when it was entered.
    op.execute(
        f"""
        {insert}
        SELECT gen_random_uuid(), a.organisation_id, a.details->>'kind',
               ((a.details->>'occurred_on')::date + time '12:00') AT TIME ZONE 'UTC',
               a.submission_id, {_ACTOR}, a.actor_user_id,
               CASE WHEN a.details->>'kind' = 'quoted' THEN NULL ELSE 'ready_for_rating' END,
               CASE WHEN a.details->>'kind' = 'quoted' THEN NULL ELSE a.details->>'kind' END,
               a.subject_type, a.subject_id, '{{}}'::jsonb, a.id
        FROM activity_event a
        WHERE a.action = 'outcome.recorded'
          AND a.details->>'kind' IN ('quoted', 'bound', 'lost', 'withdrawn')
        """
    )
    # The synthetic history: opened when received, quoted when quoted, and its ending.
    imported = (
        "FROM activity_event a JOIN submission s ON s.id = a.submission_id"
        " WHERE a.action = 'submission.imported'"
    )
    op.execute(
        f"""
        {insert}
        SELECT gen_random_uuid(), a.organisation_id, 'submission_opened', s.received_at, s.id,
               'import', NULL, NULL, NULL, 'submission', s.id, '{{}}'::jsonb, a.id
        {imported}
        """
    )
    op.execute(
        f"""
        {insert}
        SELECT gen_random_uuid(), a.organisation_id, 'quoted',
               (o.occurred_on + time '12:00') AT TIME ZONE 'UTC', s.id,
               'import', NULL, NULL, NULL, 'outcome', o.id, '{{}}'::jsonb, a.id
        {imported.replace(" WHERE", " JOIN outcome o ON o.submission_id = s.id WHERE")}
          AND o.kind = 'quoted'
        """
    )
    op.execute(
        f"""
        {insert}
        SELECT gen_random_uuid(), a.organisation_id, s.stage, a.occurred_at, s.id,
               'import', NULL, NULL, s.stage, 'submission', s.id, '{{}}'::jsonb, a.id
        {imported}
          AND s.stage IN ('bound', 'lost', 'declined', 'withdrawn', 'blocked')
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER event_no_truncate ON event")
    op.execute("DROP TRIGGER event_no_update_delete ON event")
    op.execute("DROP FUNCTION event_append_only()")
    op.drop_index("ix_event_submission", table_name="event")
    op.drop_index(op.f("ix_event_organisation_id"), table_name="event")
    op.drop_index("ix_event_kind", table_name="event")
    op.drop_table("event")
