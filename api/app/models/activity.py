"""One append-only log of human and machine actions (design decision 8).

Rows are only ever inserted. A database trigger rejects UPDATE and DELETE, so
the rule holds for every client, not just this codebase.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.enums import ActorType, EventActor, EventKind, Line, Stage
from app.models.base import Base, IdMixin, TenantMixin, text_enum
from app.models.org import User


class Erasure(Base, IdMixin, TenantMixin):
    """A pending deletion or its receipt, independent of the deleted records."""

    __tablename__ = "erasure"
    email_id: Mapped[uuid.UUID] = mapped_column(index=True)
    destination: Mapped[str] = mapped_column(String(20))
    target: Mapped[str | None] = mapped_column(Text)
    fingerprint: Mapped[str] = mapped_column(String(64))
    attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ActivityEvent(Base, IdMixin, TenantMixin):
    __tablename__ = "activity_event"
    __table_args__ = (Index("ix_activity_event_submission", "submission_id", "occurred_at"),)

    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    actor_type: Mapped[ActorType] = mapped_column(text_enum(ActorType, "actor_type"))
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    # Name of the system component or model when the actor is not a person.
    actor_label: Mapped[str | None] = mapped_column(String(100))
    # Dotted verb, for example "submission.assigned".
    action: Mapped[str] = mapped_column(String(80), index=True)
    # The record acted on.
    subject_type: Mapped[str] = mapped_column(String(40))
    subject_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    # The submission it belongs to, if any, so one query returns a file's history.
    submission_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("submission.id"))
    summary: Mapped[str] = mapped_column(Text)
    # Before and after values, reasons, and for AI output the model and prompt version.
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)

    actor_user: Mapped[User | None] = relationship(lazy="joined")


class Event(Base, IdMixin, TenantMixin):
    """One thing that happened, to count from (depth contract DP5, section 5).

    Append-only by a database trigger, like the activity log, and with no exception:
    an event holds no words of a person's. Written only through `app.events`, from
    `app.activity.record`. `submission_id` carries no foreign key, so the count
    survives a submission deleted with its email.
    """

    __tablename__ = "event"
    __table_args__ = (
        Index("ix_event_submission", "submission_id", "occurred_at"),
        Index("ix_event_kind", "organisation_id", "kind", "occurred_at"),
    )

    kind: Mapped[EventKind] = mapped_column(text_enum(EventKind, "event_kind"))
    # When it happened; for an import, the time the file reports.
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    submission_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    line: Mapped[Line | None] = mapped_column(text_enum(Line, "line"))
    actor_type: Mapped[EventActor] = mapped_column(text_enum(EventActor, "event_actor"))
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    stage_from: Mapped[Stage | None] = mapped_column(text_enum(Stage, "stage_from"))
    stage_to: Mapped[Stage | None] = mapped_column(text_enum(Stage, "stage_to"))
    subject_type: Mapped[str | None] = mapped_column(String(40))
    subject_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    # A fixed set of keys for each kind (`app.events.MEASURES`).
    measures: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    activity_event_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("activity_event.id"))
