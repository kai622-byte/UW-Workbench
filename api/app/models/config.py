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
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.enums import (
    ApprovalDecision,
    BindModelKind,
    ClassTableSource,
    ConfigKind,
    CustomFieldOrigin,
    CustomFieldScope,
    CustomFieldStatus,
    CustomFieldType,
    Decision,
    ExposureMeasure,
    FactorKind,
    FlagColour,
    GuideNoteKind,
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
    """A statement no rule can express: shown on every submission as needing a person.

    In a playbook version a passage that needs reading is kept as a "look for" (`kind`
    `look_for`), which a model reads submissions against (depth contract D4)."""

    __tablename__ = "guide_note"
    __table_args__ = (
        CheckConstraint("colour IS NULL OR kind = 'look_for'", name="colour_only_on_look_for"),
    )

    version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("config_version.id", ondelete="CASCADE"), index=True
    )
    passage_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("guide_passage.id", ondelete="SET NULL")
    )
    text: Mapped[str] = mapped_column(Text)
    kind: Mapped[GuideNoteKind] = mapped_column(
        text_enum(GuideNoteKind, "guide_note_kind"),
        default=GuideNoteKind.NOTE,
        server_default=GuideNoteKind.NOTE.value,
    )
    # The colour the configuration owner gives a "look for"; empty is red.
    colour: Mapped[FlagColour | None] = mapped_column(text_enum(FlagColour, "flag_colour"))
    origin: Mapped[RuleOrigin] = mapped_column(text_enum(RuleOrigin, "rule_origin"))
    source_message_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("config_message.id"))
    decision: Mapped[Decision] = mapped_column(
        text_enum(Decision, "decision"), default=Decision.UNDECIDED
    )
    decided_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ScoreSettings(Base, IdMixin, TenantMixin):
    """The numbers of a score-settings version: the three weights and the tier points
    under structure 1 (contract section 6), the components and the tier values under
    structure 2 (depth contract section 20)."""

    __tablename__ = "score_settings"
    __table_args__ = (
        CheckConstraint("structure IN (1, 2)", name="structure"),
        # The IS NOT NULL beside each jsonb_typeof is needed: a CHECK passes on NULL.
        CheckConstraint(
            "(structure = 1 AND weight_appetite IS NOT NULL AND weight_profitability IS NOT NULL"
            " AND weight_hit_ratio IS NOT NULL"
            " AND tier_points IS NOT NULL AND jsonb_typeof(tier_points) = 'object'"
            " AND components IS NULL AND tier_values IS NULL)"
            " OR (structure = 2"
            " AND components IS NOT NULL AND jsonb_typeof(components) = 'array'"
            " AND tier_values IS NOT NULL AND jsonb_typeof(tier_values) = 'object'"
            " AND weight_appetite IS NULL AND weight_profitability IS NULL"
            " AND weight_hit_ratio IS NULL AND tier_points IS NULL)",
            name="numbers_of_structure",
        ),
    )

    version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("config_version.id", ondelete="CASCADE"), unique=True
    )
    structure: Mapped[int] = mapped_column(SmallInteger, default=1, server_default="1")
    weight_appetite: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    weight_profitability: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    weight_hit_ratio: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    # The points of a passage whose rule fired Attractive (prefer) and Caution or Adverse on
    # a line (flag) under structure 1; of a green flag and a red flag under structure 2.
    points_prefer: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    points_flag: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    # Tier label -> points. Python's None is stored as SQL NULL, not JSON null, here and
    # in the two below, so the CHECK on structure sees an empty value as empty.
    tier_points: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    # [{"key": ScoreComponent, "on": bool, "weight": number}].
    components: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB(none_as_null=True))
    # Tier -> value, for the average of the lines' tiers.
    tier_values: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    hit_ratio_k: Mapped[Decimal] = mapped_column(Numeric(8, 2))
    hit_ratio_min_quotes: Mapped[int] = mapped_column(Integer)


class BindModel(Base, IdMixin, TenantMixin):
    """The likelihood to bind of one `bind_model` version (depth contract D6). Fitted at
    work; it never refits itself. With no approved version, section 9b's adjusted ratio
    stands."""

    __tablename__ = "bind_model"

    version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("config_version.id", ondelete="CASCADE"), unique=True
    )
    kind: Mapped[BindModelKind] = mapped_column(text_enum(BindModelKind, "bind_model_kind"))
    # The fields it reads, and its coefficients, as fitted.
    inputs: Mapped[list[str]] = mapped_column(JSONB, default=list)
    coefficients: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    # How many outcomes, from when to when, and whether synthetic.
    fitted_on: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    filename: Mapped[str | None] = mapped_column(String(300))
    sha256: Mapped[str | None] = mapped_column(String(64))


class AssignmentRule(Base, IdMixin, TenantMixin, TimestampMixin):
    """One entry of the manager's ordered list (depth contract DP7). Each criterion may be
    empty, meaning any; the first rule that matches assigns an unassigned submission when
    it is triaged, to one underwriter or a team taken in turn."""

    __tablename__ = "assignment_rule"
    __table_args__ = (
        UniqueConstraint("organisation_id", "ordinal"),
        CheckConstraint(
            "(assign_to_user_id IS NULL) <> (team IS NULL)", name="one_underwriter_or_a_team"
        ),
    )

    ordinal: Mapped[int] = mapped_column(Integer)
    line: Mapped[Line | None] = mapped_column(text_enum(Line, "line"))
    industry_segment: Mapped[str | None] = mapped_column(String(200))
    industry_type_key: Mapped[str | None] = mapped_column(String(80))
    state: Mapped[str | None] = mapped_column(String(2))
    broker_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("broker.id"))
    assign_to_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    # A list of user ids, taken in turn.
    team: Mapped[list[str] | None] = mapped_column(JSONB)
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    changed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))


class ClearanceSettings(Base, IdMixin, TenantMixin, TimestampMixin):
    """The numbers of clearance (whole-path 10.3, B5), one row per organisation; changed
    by the configuration owner and logged, without approval."""

    __tablename__ = "clearance_settings"
    __table_args__ = (UniqueConstraint("organisation_id"),)

    window_days: Mapped[int] = mapped_column(Integer, default=90, server_default="90")
    rescission_business_days: Mapped[int] = mapped_column(Integer, default=5, server_default="5")
    renewal_days: Mapped[int] = mapped_column(Integer, default=60, server_default="60")
    duplicate_days: Mapped[int] = mapped_column(Integer, default=60, server_default="60")
    # How long a clearance lasts (A-C4).
    expiry_days: Mapped[int] = mapped_column(Integer, default=60, server_default="60")
    changed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))


class ClassTable(Base, IdMixin, TenantMixin, TimestampMixin):
    """One load of a class table (exposure research 6.2). At most one current table per
    line and state; `states` empty means every state with no table of its own."""

    __tablename__ = "class_table"

    line: Mapped[Line] = mapped_column(text_enum(Line, "line"))
    name: Mapped[str] = mapped_column(String(200))
    source: Mapped[ClassTableSource] = mapped_column(
        text_enum(ClassTableSource, "class_table_source")
    )
    states: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    filename: Mapped[str] = mapped_column(String(300))
    sha256: Mapped[str] = mapped_column(String(64))
    # Empty for the seed.
    loaded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    row_count: Mapped[int] = mapped_column(Integer)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)


class ClassRow(Base, IdMixin, TenantMixin):
    """What a class code means, what the class is measured by, and its grouping. Labels
    only: no rate, no loss cost, no factor."""

    __tablename__ = "class_row"
    __table_args__ = (UniqueConstraint("table_id", "code"),)

    table_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("class_table.id", ondelete="CASCADE"), index=True
    )
    code: Mapped[str] = mapped_column(String(20))
    description: Mapped[str] = mapped_column(String(300))
    measure: Mapped[ExposureMeasure | None] = mapped_column(
        text_enum(ExposureMeasure, "exposure_measure")
    )
    unit_label: Mapped[str | None] = mapped_column(String(100))
    group: Mapped[str | None] = mapped_column(String(100))
    hazard_group: Mapped[str | None] = mapped_column(String(40))


class FactorLoad(Base, IdMixin, TenantMixin, TimestampMixin):
    """One numbered load of the development and trend factors (depth contract DP13), by
    the pricing actuary alone, logged without approval. It moves no score and never feeds
    a premium."""

    __tablename__ = "factor_load"
    __table_args__ = (
        UniqueConstraint("organisation_id", "number"),
        Index(
            "uq_factor_load_current",
            "organisation_id",
            unique=True,
            postgresql_where=text("is_current"),
        ),
    )

    number: Mapped[int] = mapped_column(Integer)
    filename: Mapped[str] = mapped_column(String(300))
    sha256: Mapped[str] = mapped_column(String(64))
    loaded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    note: Mapped[str | None] = mapped_column(Text)
    row_count: Mapped[int] = mapped_column(Integer)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)
    # True for the generated table at home: labelled synthetic on screen.
    synthetic: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")


class FactorRow(Base, IdMixin, TenantMixin):
    """A lookup: a development factor by line and maturity, or an annual trend rate by line
    (and, for exposure, by money measure)."""

    __tablename__ = "factor_row"
    __table_args__ = (
        # A development row holds a factor at a maturity; a trend row an annual rate only.
        CheckConstraint(
            "CASE WHEN kind = 'development'"
            " THEN factor IS NOT NULL AND maturity_months IS NOT NULL AND annual_rate IS NULL"
            " ELSE annual_rate IS NOT NULL AND factor IS NULL AND maturity_months IS NULL END",
            name="factor_or_rate",
        ),
        # Only an exposure trend names its measure, and it always does.
        CheckConstraint(
            "(kind = 'exposure_trend') = (measure IS NOT NULL)", name="measure_for_exposure"
        ),
    )

    load_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("factor_load.id", ondelete="CASCADE"), index=True
    )
    line: Mapped[Line] = mapped_column(text_enum(Line, "line"))
    kind: Mapped[FactorKind] = mapped_column(text_enum(FactorKind, "factor_kind"))
    maturity_months: Mapped[int | None] = mapped_column(Integer)
    measure: Mapped[ExposureMeasure | None] = mapped_column(
        text_enum(ExposureMeasure, "exposure_measure")
    )
    factor: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))
    annual_rate: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))
