"""Underwriter agent records (depth contract section 17). Findings are checked readings.
No rule, score or summary consumes them (A12, A13)."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.enums import (
    AgentDefinitionStatus,
    AgentFindingKind,
    AgentKind,
    AgentRunStatus,
    Evidence,
    Line,
)
from app.models.base import Base, IdMixin, TenantMixin, TimestampMixin, text_enum

# A8: a skill file larger than this is refused at load; the database holds the same line.
SKILL_FILE_MAX_CHARS = 100_000


class SkillFile(Base, IdMixin, TenantMixin):
    """One Markdown file of one skill of one agent, in a version of kind `skill_files`
    (A7, A8). Every skill has one `SKILL.md`; the rest sit under `references/`."""

    __tablename__ = "skill_file"
    __table_args__ = (
        UniqueConstraint("version_id", "agent", "skill", "path"),
        CheckConstraint(f"char_length(content) <= {SKILL_FILE_MAX_CHARS}", name="content_size"),
        CheckConstraint("right(path, 3) = '.md'", name="markdown_only"),
    )

    version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("config_version.id", ondelete="CASCADE"), index=True
    )
    agent: Mapped[AgentKind] = mapped_column(text_enum(AgentKind, "agent_kind"))
    skill: Mapped[str] = mapped_column(String(100))  # the folder's name
    path: Mapped[str] = mapped_column(String(200))  # `SKILL.md`, or `references/<name>.md`
    content: Mapped[str] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(String(64))


class AgentDefinition(Base, IdMixin, TenantMixin):
    """What the platform holds for one of the two agents (A10). One row for each
    definition the platform was given (amendment point 1): a run names the row it ran
    under, so a later definition supersedes this one and never changes it."""

    __tablename__ = "agent_definition"
    __table_args__ = (
        Index(
            "uq_agent_definition_current",
            "organisation_id",
            "agent",
            unique=True,
            postgresql_where=text("status = 'current'"),
        ),
        # A definition the platform took holds its agent and environment; one it refused
        # says why.
        CheckConstraint(
            "status = 'failed' OR (remote_agent_id IS NOT NULL"
            " AND remote_agent_version IS NOT NULL AND remote_environment_id IS NOT NULL)",
            name="defined_at_platform",
        ),
        CheckConstraint("status <> 'failed' OR failure IS NOT NULL", name="failure_said"),
    )

    agent: Mapped[AgentKind] = mapped_column(text_enum(AgentKind, "agent_kind"))
    # The version of the instructions and tool definitions, from code.
    definition_version: Mapped[str] = mapped_column(String(40))
    model: Mapped[str] = mapped_column(String(100))
    effort: Mapped[str] = mapped_column(String(20))
    web_enabled: Mapped[bool] = mapped_column(Boolean)
    remote_agent_id: Mapped[str | None] = mapped_column(String(100))
    remote_agent_version: Mapped[int | None] = mapped_column(Integer)
    remote_environment_id: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[AgentDefinitionStatus] = mapped_column(
        text_enum(AgentDefinitionStatus, "agent_definition_status")
    )
    failure: Mapped[str | None] = mapped_column(Text)
    defined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AgentSettings(Base, IdMixin, TenantMixin, TimestampMixin):
    """The cap on a run and the web switch, one row an organisation, changed by the
    configuration owner and logged, without approval. Where an organisation has no row
    the defaults are the columns' (A11, A14)."""

    __tablename__ = "agent_settings"
    __table_args__ = (
        UniqueConstraint("organisation_id"),
        CheckConstraint("run_cap > 0", name="run_cap_positive"),
    )

    # At list prices, in dollars. The model's cost, never a premium.
    run_cap: Mapped[Decimal] = mapped_column(
        Numeric(16, 2), default=Decimal("3.00"), server_default="3.00"
    )
    web_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")


class AgentRun(Base, IdMixin, TenantMixin, TimestampMixin):
    """One run of one agent on one submission (A11). At most one is working for a
    submission and an agent (a partial unique index). What it wrote before a failure or
    the cap stays."""

    __tablename__ = "agent_run"
    __table_args__ = (
        Index(
            "uq_agent_run_working",
            "submission_id",
            "agent",
            unique=True,
            postgresql_where=text("status = 'working'"),
        ),
        CheckConstraint("(status = 'working') = (finished_at IS NULL)", name="finished_when_ended"),
        CheckConstraint("status <> 'failed' OR failure IS NOT NULL", name="failure_said"),
        CheckConstraint("run_cap > 0", name="run_cap_positive"),
        CheckConstraint("list_cost IS NULL OR list_cost >= 0", name="list_cost_not_negative"),
        # A run that ended other than failed names the definition it ran under (point 11).
        CheckConstraint(
            "status IN ('working', 'failed') OR definition_id IS NOT NULL",
            name="defined_when_ran",
        ),
        # The target of a finding's composite key: a finding is on its run's submission.
        UniqueConstraint("id", "submission_id"),
    )

    submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("submission.id", ondelete="CASCADE"), index=True
    )
    agent: Mapped[AgentKind] = mapped_column(text_enum(AgentKind, "agent_kind"))
    # The approved skill files it started under, and the definition it ran under.
    skill_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("config_version.id", ondelete="RESTRICT")
    )
    # Empty until the work has given the platform the definition; a run that failed there
    # has none and its failure says why.
    definition_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("agent_definition.id", ondelete="RESTRICT")
    )
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app_user.id"))
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    status: Mapped[AgentRunStatus] = mapped_column(
        text_enum(AgentRunStatus, "agent_run_status"), default=AgentRunStatus.WORKING
    )
    # For each of the six steps, its state and its counts.
    steps: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    remote_session_id: Mapped[str | None] = mapped_column(String(100))
    # The run's web searching, if it searched (A14).
    web_result_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("outside_data_result.id", ondelete="SET NULL"), index=True
    )
    # The cap it ran under, and the cost the platform reported: unknown until then, never zero.
    run_cap: Mapped[Decimal] = mapped_column(Numeric(16, 2))
    list_cost: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failure: Mapped[str | None] = mapped_column(Text)
    # Where its events are stored, written once through `app.storage` (A19).
    record_key: Mapped[str | None] = mapped_column(String(500))
    record_digest: Mapped[str | None] = mapped_column(String(64))
    input_digest: Mapped[str | None] = mapped_column(String(64))
    accepted_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AgentFinding(Base, IdMixin, TenantMixin, TimestampMixin):
    """One thing an agent set against the submission, after the checks of A12. Read by no
    rule, no score and no summary. A side that does not check makes the finding
    `not_found`: it is kept, shown apart, and counts for nothing."""

    __tablename__ = "agent_finding"
    __table_args__ = (
        CheckConstraint("NOT hidden OR hidden_reason IS NOT NULL", name="hidden_has_reason"),
        Index("ix_agent_finding_current", "submission_id", "is_current"),
        # A finding is on the submission its run worked on, never another file.
        ForeignKeyConstraint(
            ["run_id", "submission_id"],
            ["agent_run.id", "agent_run.submission_id"],
            ondelete="CASCADE",
            name="fk_agent_finding_run_on_its_submission",
        ),
    )

    run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("submission.id", ondelete="CASCADE")
    )
    kind: Mapped[AgentFindingKind] = mapped_column(
        text_enum(AgentFindingKind, "agent_finding_kind")
    )
    line: Mapped[Line | None] = mapped_column(text_enum(Line, "line"))
    field: Mapped[str | None] = mapped_column(String(200))  # a field path, where one applies
    # Each side: a label, a value and its source (a document's page and quote, a fact, an
    # earlier submission's fact, an outside finding, or a grade as held).
    sides: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    statement: Mapped[str] = mapped_column(Text)  # the model's sentence
    # The weakest of its sides.
    evidence: Mapped[Evidence] = mapped_column(text_enum(Evidence, "evidence"))
    hidden: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    hidden_reason: Mapped[str | None] = mapped_column(Text)
    hidden_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    # When a fact it cites changed (A16).
    stale_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AiCheck(Base, IdMixin, TenantMixin, TimestampMixin):
    """A person's request and the two readings of the score on either side of it."""

    __tablename__ = "ai_check"
    __table_args__ = (
        Index(
            "uq_ai_check_working",
            "submission_id",
            unique=True,
            postgresql_where=text("finished_at IS NULL"),
        ),
        Index("ix_ai_check_history", "submission_id", "started_at"),
    )

    submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("submission.id", ondelete="CASCADE")
    )
    started_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app_user.id"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    inputs: Mapped[dict[str, Any]] = mapped_column(JSONB)
    parts: Mapped[dict[str, Any]] = mapped_column(JSONB)
    score_before: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    score_after: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    flags_before: Mapped[dict[str, int] | None] = mapped_column(JSONB)
    flags_after: Mapped[dict[str, int] | None] = mapped_column(JSONB)
    gap: Mapped[str | None] = mapped_column(String(40))
    seen_version: Mapped[int | None] = mapped_column(Integer)
    seen_playbook_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("config_version.id"))
    seen_appetite_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("config_version.id"))
