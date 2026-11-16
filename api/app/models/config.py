"""What the configuration owner controls, in versions that need approval (contract
section 4.2): the appetite guide and its rules, endorsement rules, score settings,
added fields, and the conversation on a draft."""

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
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.enums import (
    ApprovalDecision,
    ConfigKind,
    CustomFieldOrigin,
    CustomFieldScope,
    CustomFieldStatus,
    CustomFieldType,
    Decision,
    Line,
    MessageAuthor,
    PassageDisposition,
    PassageKind,
    RuleOrigin,
    RuleOutcome,
    RuleSubject,
    VersionOrigin,
    VersionStatus,
)
from app.models.base import Base, IdMixin, TenantMixin, TimestampMixin, text_enum


class ConfigVersion(Base, IdMixin, TenantMixin, TimestampMixin):
    """A version of the appetite rules, the endorsement rules or the score settings."""

    __tablename__ = "config_version"
    __table_args__ = (
        UniqueConstraint("organisation_id", "kind", "number"),
        # At most one current (approved) version of each kind.
        Index(
            "uq_config_version_one_approved",
            "organisation_id",
            "kind",
            unique=True,
            postgresql_where=text("status = 'approved'"),
        ),
    )

    kind: Mapped[ConfigKind] = mapped_column(text_enum(ConfigKind, "config_kind"))
    number: Mapped[int] = mapped_column(Integer)
    status: Mapped[VersionStatus] = mapped_column(
        text_enum(VersionStatus, "version_status"), default=VersionStatus.DRAFT
    )
    origin: Mapped[VersionOrigin] = mapped_column(text_enum(VersionOrigin, "version_origin"))
    based_on_version_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("config_version.id"))
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Approval(Base, IdMixin, TenantMixin, TimestampMixin):
    """One submission of a version for approval, and what the approver decided."""

    __tablename__ = "approval"
    __table_args__ = (
        UniqueConstraint("version_id", "round"),
        # Two people: the person who submitted can never decide (contract C3).
        CheckConstraint(
            "decided_by_user_id IS NULL OR decided_by_user_id <> submitted_by_user_id",
            name="not_own_submission",
        ),
        CheckConstraint(
            "(decision = 'pending') = (decided_by_user_id IS NULL AND decided_at IS NULL)",
            name="decision_recorded",
        ),
    )

    version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("config_version.id"), index=True)
    round: Mapped[int] = mapped_column(Integer)
    submitted_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app_user.id"))
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    submitter_note: Mapped[str | None] = mapped_column(Text)
    decision: Mapped[ApprovalDecision] = mapped_column(
        text_enum(ApprovalDecision, "approval_decision"), default=ApprovalDecision.PENDING
    )
    decided_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    comment: Mapped[str | None] = mapped_column(Text)


class IndustryType(Base, IdMixin, TenantMixin):
    """A sub-industry of an appetite version, with its segment."""

    __tablename__ = "industry_type"
    __table_args__ = (UniqueConstraint("version_id", "key"),)

    version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("config_version.id", ondelete="CASCADE"), index=True
    )
    key: Mapped[str] = mapped_column(String(80))
    name: Mapped[str] = mapped_column(String(200))
    segment: Mapped[str] = mapped_column(String(200))


class SicMapping(Base, IdMixin, TenantMixin):
    """Which industry type a SIC code belongs to, in an appetite version."""

    __tablename__ = "sic_mapping"
    __table_args__ = (UniqueConstraint("version_id", "sic_code"),)

    version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("config_version.id", ondelete="CASCADE"), index=True
    )
    sic_code: Mapped[str] = mapped_column(String(4))
    description: Mapped[str | None] = mapped_column(String(300))
    industry_type_key: Mapped[str] = mapped_column(String(80))


class GuideDocument(Base, IdMixin, TenantMixin, TimestampMixin):
    """An uploaded appetite guide, stored once and never changed."""

    __tablename__ = "guide_document"

    version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("config_version.id", ondelete="CASCADE"), index=True
    )
    filename: Mapped[str] = mapped_column(String(300))
    content_type: Mapped[str] = mapped_column(String(100))
    storage_key: Mapped[str] = mapped_column(String(500))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    # For a workbook, its sheets.
    page_count: Mapped[int | None] = mapped_column(Integer)
    uploaded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))


class GuidePassage(Base, IdMixin, TenantMixin):
    """One statement of the guide: a sentence, a list item, a table cell."""

    __tablename__ = "guide_passage"
    __table_args__ = (UniqueConstraint("version_id", "ordinal"),)

    version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("config_version.id", ondelete="CASCADE"), index=True
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("guide_document.id", ondelete="CASCADE")
    )
    ordinal: Mapped[int] = mapped_column(Integer)
    kind: Mapped[PassageKind] = mapped_column(text_enum(PassageKind, "passage_kind"))
    page: Mapped[int | None] = mapped_column(Integer)
    # For a cell: "Sheet!E6".
    locator: Mapped[str | None] = mapped_column(String(120))
    text: Mapped[str] = mapped_column(Text)
    # For a cell: its row and column headings.
    context: Mapped[str | None] = mapped_column(Text)
    disposition: Mapped[PassageDisposition] = mapped_column(
        text_enum(PassageDisposition, "passage_disposition"),
        default=PassageDisposition.UNDECIDED,
    )
    disposition_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    disposition_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ConfigThread(Base, IdMixin, TenantMixin, TimestampMixin):
    """The conversation on a draft, kept with the version it led to."""

    __tablename__ = "config_thread"

    version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("config_version.id", ondelete="CASCADE"), unique=True
    )


class ConfigMessage(Base, IdMixin, TenantMixin, TimestampMixin):
    __tablename__ = "config_message"
    __table_args__ = (UniqueConstraint("thread_id", "ordinal"),)

    thread_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("config_thread.id", ondelete="CASCADE"), index=True
    )
    ordinal: Mapped[int] = mapped_column(Integer)
    author: Mapped[MessageAuthor] = mapped_column(text_enum(MessageAuthor, "message_author"))
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    body: Mapped[str] = mapped_column(Text)
    passage_ids: Mapped[list[str]] = mapped_column(JSONB, default=list)
    # The rules, notes and fields this message created or changed.
    proposed: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    model: Mapped[str | None] = mapped_column(String(100))
    prompt_version: Mapped[str | None] = mapped_column(String(60))


class Endorsement(Base, IdMixin, TenantMixin):
    """The endorsement catalogue. Known by code at home; titles are loaded at work."""

    __tablename__ = "endorsement"
    __table_args__ = (UniqueConstraint("organisation_id", "code"),)

    code: Mapped[str] = mapped_column(String(40))
    title: Mapped[str | None] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text)


class CustomField(Base, IdMixin, TenantMixin, TimestampMixin):
    """A field the configuration owner added, or one the model proposed in a draft."""

    __tablename__ = "custom_field"
    __table_args__ = (
        UniqueConstraint("organisation_id", "key"),
        # Only a field on a line names a line.
        CheckConstraint("scope = 'line' OR line IS NULL", name="line_only_on_a_line"),
    )

    key: Mapped[str] = mapped_column(String(80))
    label: Mapped[str] = mapped_column(String(200))
    type: Mapped[CustomFieldType] = mapped_column(text_enum(CustomFieldType, "custom_field_type"))
    choices: Mapped[list[str]] = mapped_column(JSONB, default=list)
    scope: Mapped[CustomFieldScope] = mapped_column(
        text_enum(CustomFieldScope, "custom_field_scope")
    )
    # For a field on a line: the line it belongs to, or empty for every line.
    line: Mapped[Line | None] = mapped_column(text_enum(Line, "line"))
    status: Mapped[CustomFieldStatus] = mapped_column(
        text_enum(CustomFieldStatus, "custom_field_status"), default=CustomFieldStatus.PROPOSED
    )
    origin: Mapped[CustomFieldOrigin] = mapped_column(
        text_enum(CustomFieldOrigin, "custom_field_origin")
    )
    proposed_in_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("config_version.id")
    )
    source_message_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("config_message.id"))
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))


class Rule(Base, IdMixin, TenantMixin, TimestampMixin):
    """A rule in the rule format (contract section 5): data, no code."""

    __tablename__ = "rule"
    __table_args__ = (
        UniqueConstraint("version_id", "ordinal"),
        CheckConstraint(
            "(outcome = 'recommend') = (endorsement_id IS NOT NULL)", name="endorsement"
        ),
        CheckConstraint("points IS NULL OR points >= 0", name="points_positive"),
        CheckConstraint(
            "decision = 'undecided' OR (decided_by_user_id IS NOT NULL AND decided_at IS NOT NULL)"
            " OR origin = 'carried'",
            name="decision_recorded",
        ),
    )

    version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("config_version.id", ondelete="CASCADE"), index=True
    )
    passage_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("guide_passage.id", ondelete="SET NULL")
    )
    ordinal: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(200))
    rule_set: Mapped[str] = mapped_column(String(120))
    applies_to: Mapped[RuleSubject] = mapped_column(text_enum(RuleSubject, "rule_subject"))
    # Which line a rule on a line is about; empty for every requested line.
    line: Mapped[Line | None] = mapped_column(text_enum(Line, "line"))
    # [{"field": ..., "is": ..., "value": ...}], all of which must hold.
    conditions: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    outcome: Mapped[RuleOutcome] = mapped_column(text_enum(RuleOutcome, "rule_outcome"))
    message: Mapped[str] = mapped_column(Text)
    # This rule's own points in place of the default for its outcome; a magnitude.
    points: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    endorsement_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("endorsement.id"))
    origin: Mapped[RuleOrigin] = mapped_column(text_enum(RuleOrigin, "rule_origin"))
    carried_from_rule_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("rule.id"))
    source_message_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("config_message.id"))
    # For a drafted rule: the model and prompt version.
    drafting: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    decision: Mapped[Decision] = mapped_column(
        text_enum(Decision, "decision"), default=Decision.UNDECIDED
    )
    edited: Mapped[bool] = mapped_column(Boolean, default=False)
    decided_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class GuideNote(Base, IdMixin, TenantMixin, TimestampMixin):
    """A statement no rule can express: shown on every submission as needing a person."""

    __tablename__ = "guide_note"

    version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("config_version.id", ondelete="CASCADE"), index=True
    )
    passage_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("guide_passage.id", ondelete="SET NULL")
    )
    text: Mapped[str] = mapped_column(Text)
    origin: Mapped[RuleOrigin] = mapped_column(text_enum(RuleOrigin, "rule_origin"))
    source_message_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("config_message.id"))
    decision: Mapped[Decision] = mapped_column(
        text_enum(Decision, "decision"), default=Decision.UNDECIDED
    )
    decided_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ScoreSettings(Base, IdMixin, TenantMixin):
    """The numbers of a score-settings version (contract section 6)."""

    __tablename__ = "score_settings"

    version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("config_version.id", ondelete="CASCADE"), unique=True
    )
    weight_appetite: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    weight_profitability: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    weight_hit_ratio: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    points_prefer: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    points_flag: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    # Tier label -> points.
    tier_points: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    hit_ratio_k: Mapped[Decimal] = mapped_column(Numeric(8, 2))
    hit_ratio_min_quotes: Mapped[int] = mapped_column(Integer)
