"""Time and the brief (depth contract section 4.2): who a file waits on, the scheduled
work's runs and settings, each person's daily brief, and suggestions about the workbench."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.enums import (
    SuggestionStatus,
    SuggestionSubject,
    TickStatus,
    WaitingEndedBy,
    WaitingParty,
)
from app.models.base import Base, IdMixin, TenantMixin, TimestampMixin, text_enum


class WaitingOn(Base, IdMixin, TenantMixin, TimestampMixin):
    """Who a submission waits on, for what, and by when. Written only by `app.waiting`.

    For each submission at most one row has not ended (a partial unique index)."""

    __tablename__ = "waiting_on"
    __table_args__ = (
        Index(
            "uq_waiting_on_open",
            "submission_id",
            unique=True,
            postgresql_where=text("ended_at IS NULL"),
        ),
    )

    submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("submission.id", ondelete="CASCADE"), index=True
    )
    party: Mapped[WaitingParty] = mapped_column(text_enum(WaitingParty, "waiting_party"))
    thing: Mapped[str | None] = mapped_column(Text)
    due_on: Mapped[date | None] = mapped_column(Date)
    since: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Empty when the system set it.
    set_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_by: Mapped[WaitingEndedBy | None] = mapped_column(
        text_enum(WaitingEndedBy, "waiting_ended_by")
    )


class TickRun(Base, IdMixin, TenantMixin):
    """One run of the scheduled work for one day. Safe to run again for the same day."""

    __tablename__ = "tick_run"
    __table_args__ = (Index("ix_tick_run_as_of", "organisation_id", "as_of"),)

    as_of: Mapped[date] = mapped_column(Date)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[TickStatus] = mapped_column(text_enum(TickStatus, "tick_status"))
    # {job: {counts…} or {"error": "…"}}: what each job did.
    jobs: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")


class TickSettings(Base, IdMixin, TenantMixin, TimestampMixin):
    """The numbers of unattended work, one row per organisation; changed by the
    configuration owner and logged, without approval."""

    __tablename__ = "tick_settings"
    __table_args__ = (UniqueConstraint("organisation_id"),)

    quote_no_outcome_days: Mapped[int] = mapped_column(Integer, default=90, server_default="90")
    follow_up_days: Mapped[int] = mapped_column(Integer, default=7, server_default="7")
    brief_hour: Mapped[int] = mapped_column(Integer, default=6, server_default="6")
    changed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))


class Brief(Base, IdMixin, TenantMixin):
    """One person's brief for one day: the only notification channel (design decision 16)."""

    __tablename__ = "brief"
    __table_args__ = (UniqueConstraint("user_id", "for_date"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    for_date: Mapped[date] = mapped_column(Date)
    # [{kind, submission_id, reference, insured, text, source, at}], worded by code.
    items: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default="[]")
    written_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Suggestion(Base, IdMixin, TenantMixin, TimestampMixin):
    """A person's suggestion about the workbench. Kept once they confirm the wording;
    nothing acts on one."""

    __tablename__ = "suggestion"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    # The screen they were on, as its path.
    screen: Mapped[str] = mapped_column(String(300))
    said: Mapped[str] = mapped_column(Text)  # the person's own words
    restated: Mapped[str] = mapped_column(Text)  # the model's restatement, or `said`
    subject: Mapped[SuggestionSubject] = mapped_column(
        text_enum(SuggestionSubject, "suggestion_subject")
    )
    # Empty when no model restated it and the person's words were kept as written.
    model: Mapped[str | None] = mapped_column(String(100))
    prompt_version: Mapped[str | None] = mapped_column(String(40))
    status: Mapped[SuggestionStatus] = mapped_column(
        text_enum(SuggestionStatus, "suggestion_status"), default=SuggestionStatus.DRAFTED
    )
    kept_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
