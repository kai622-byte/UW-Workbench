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

from app.enums import ActorType
from app.models.base import Base, IdMixin, TenantMixin, text_enum
from app.models.org import User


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
