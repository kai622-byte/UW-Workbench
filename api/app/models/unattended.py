"""Time and the brief (depth contract section 4.2): who a file waits on, the scheduled
work's runs and settings, each person's daily brief, and suggestions about the workbench."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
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
    configuration owner and logged, without approval. The last four pace follow-ups and
    say when a file stands still or is effective soon (depth contract 15, F5 to F8)."""

    __tablename__ = "tick_settings"
    __table_args__ = (
        UniqueConstraint("organisation_id"),
        CheckConstraint("follow_up_limit >= 1", name="follow_up_limit_positive"),
        CheckConstraint("broker_contact_days >= 1", name="broker_contact_days_positive"),
        CheckConstraint("quiet_days >= 1", name="quiet_days_positive"),
        CheckConstraint("effective_soon_days >= 1", name="effective_soon_days_positive"),
    )

    quote_no_outcome_days: Mapped[int] = mapped_column(Integer, default=90, server_default="90")
    follow_up_days: Mapped[int] = mapped_column(Integer, default=7, server_default="7")
    brief_hour: Mapped[int] = mapped_column(Integer, default=6, server_default="6")
    # Copied follow-ups that may name one ask item; after them the tick prepares none.
    follow_up_limit: Mapped[int] = mapped_column(Integer, default=2, server_default="2")
    # Days after a follow-up is copied to a contact before the next to that contact.
    broker_contact_days: Mapped[int] = mapped_column(Integer, default=7, server_default="7")
    # Calendar days with no movement before a file says "nothing has moved".
    quiet_days: Mapped[int] = mapped_column(Integer, default=5, server_default="5")
    # Days to the effective date within which a file is "effective soon".
    effective_soon_days: Mapped[int] = mapped_column(Integer, default=14, server_default="14")
    # File status and follow-ups (depth contract 18): one switch for the organisation, on
    # until a person who holds `config:edit` changes it. Off, the tick prepares no
    # follow-up and writes no standing picture (`app.followups.switch`).
    standing_and_follow_ups: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true"
    )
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
    # Where the person's files stand that day (depth contract 15, F2 to F4): `files`, and
    # for a person who assigns `team`. Empty on a brief written before it was kept.
    standing: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")


class FollowUp(Base, IdMixin, TenantMixin, TimestampMixin):
    """One follow-up text from one underwriter to one broker contact, written by code,
    naming every file of theirs at that contact with items due (depth contract 15, F7 to
    F10). Rewritten until it is copied, never after. There is no sent time.

    The contact is one level (F8): the producer, else the office, else the broker alone.
    A row holds the broker and at most one of office and producer, so one producer is
    one contact however a file records its office. For a user and a contact at most one
    row is neither copied nor removed (a partial unique index, with an empty office or
    producer read as one value). A removed row still counts as a step for the files it
    keeps."""

    __tablename__ = "follow_up"
    __table_args__ = (
        Index(
            "uq_follow_up_ready",
            "user_id",
            "broker_id",
            "office_id",
            "producer_id",
            unique=True,
            postgresql_where=text("copied_at IS NULL AND removed_at IS NULL"),
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint("office_id IS NULL OR producer_id IS NULL", name="one_contact"),
        CheckConstraint("(copied_at IS NULL) = (copied_by_user_id IS NULL)", name="copied_by_whom"),
    )

    # Whose mail it is.
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app_user.id"), index=True)
    # The contact: the broker, and the office or the producer when the contact is one.
    broker_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("broker.id"))
    office_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("broker_office.id"))
    producer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("producer.id"))
    body: Mapped[str] = mapped_column(Text)
    written_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    copied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    copied_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    # Set when a deleted email took a file it named and its body was blanked.
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FollowUpFile(Base, IdMixin, TenantMixin):
    """A file a follow-up covers, at which step, with the ask items it names: where the
    file's next step is counted from."""

    __tablename__ = "follow_up_file"
    __table_args__ = (
        UniqueConstraint("follow_up_id", "submission_id"),
        CheckConstraint("step >= 1", name="step_positive"),
    )

    follow_up_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("follow_up.id", ondelete="CASCADE"))
    submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("submission.id", ondelete="CASCADE"), index=True
    )
    step: Mapped[int] = mapped_column(Integer)
    # The ids of the ask items it names.
    items: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")


class Suggestion(Base, IdMixin, TenantMixin, TimestampMixin):
    """A person's suggestion about the workbench. Kept at once, exactly as typed, when they
    press Send; nothing acts on one."""

    __tablename__ = "suggestion"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    # The screen they were on, as its path.
    screen: Mapped[str] = mapped_column(String(300))
    said: Mapped[str] = mapped_column(Text)  # the person's own words
    # Equal to `said`, except on a row a model restated before suggestions were sent as
    # written (depth contract section 22, SM3).
    restated: Mapped[str] = mapped_column(Text)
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
