"""What the stages record about a submission (contract section 4.2): rule results,
scores, clearance, outcomes, outside data, the summary, feedback, the decisions and
the facts they rested on, and the lookups triage and the portfolio read."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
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
    ClearanceKind,
    ClearanceResolution,
    DecisionKind,
    EvaluationKind,
    EvaluationTrigger,
    FeedbackSubject,
    FindingStatus,
    Grade,
    GradeKind,
    GradeSubject,
    Line,
    LinkRelation,
    OutcomeKind,
    OutcomeSource,
    OutsideSource,
    OutsideStatus,
    RuleResultKind,
    ScoreState,
    TargetDimension,
    TargetMeasure,
    Tier,
    Verdict,
)
from app.models.base import Base, IdMixin, TenantMixin, TimestampMixin, text_enum

_SUBMISSION = "submission.id"


def _submission() -> Mapped[uuid.UUID]:
    return mapped_column(ForeignKey(_SUBMISSION, ondelete="CASCADE"), index=True)


# -- rules and scores -----------------------------------------------------------------


class RuleEvaluation(Base, IdMixin, TenantMixin):
    """One run of a version's rules on a submission. Earlier runs are kept."""

    __tablename__ = "rule_evaluation"
    __table_args__ = (
        Index(
            "uq_rule_evaluation_current",
            "submission_id",
            "kind",
            unique=True,
            postgresql_where=text("is_current"),
        ),
    )

    submission_id: Mapped[uuid.UUID] = _submission()
    version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("config_version.id"))
    kind: Mapped[EvaluationKind] = mapped_column(text_enum(EvaluationKind, "evaluation_kind"))
    trigger: Mapped[EvaluationTrigger] = mapped_column(
        text_enum(EvaluationTrigger, "evaluation_trigger")
    )
    triggered_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    ran_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)


class RuleResult(Base, IdMixin, TenantMixin):
    """What one rule said on one run (contract section 5)."""

    __tablename__ = "rule_result"
    __table_args__ = (UniqueConstraint("evaluation_id", "rule_id"),)

    evaluation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("rule_evaluation.id", ondelete="CASCADE"), index=True
    )
    rule_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("rule.id"))
    result: Mapped[RuleResultKind] = mapped_column(text_enum(RuleResultKind, "rule_result_kind"))
    # Every record it fired on: [{kind, id, label, line}].
    subjects: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    missing_fields: Mapped[list[str]] = mapped_column(JSONB, default=list)
    # Each fact read and whether it was proposed or confirmed.
    facts_read: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)


class Score(Base, IdMixin, TenantMixin):
    """A priority score with its factors (contract section 6). Earlier scores are kept."""

    __tablename__ = "score"
    __table_args__ = (
        # One current score per submission, so the queue lists each submission once.
        Index(
            "uq_score_current",
            "submission_id",
            unique=True,
            postgresql_where=text("is_current"),
        ),
        CheckConstraint("value IS NULL OR (value >= 0 AND value <= 100)", name="value_range"),
        CheckConstraint("(state = 'scored') = (value IS NOT NULL)", name="value_when_scored"),
    )

    submission_id: Mapped[uuid.UUID] = _submission()
    evaluation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("rule_evaluation.id"))
    settings_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("config_version.id"))
    state: Mapped[ScoreState] = mapped_column(text_enum(ScoreState, "score_state"))
    value: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    tier: Mapped[Tier] = mapped_column(text_enum(Tier, "tier"), default=Tier.NONE)
    factors: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)


class ProfitabilityLoad(Base, IdMixin, TenantMixin, TimestampMixin):
    """One load of the profitability table. The current load's rows are the table."""

    __tablename__ = "profitability_load"
    __table_args__ = (
        Index(
            "uq_profitability_load_current",
            "organisation_id",
            unique=True,
            postgresql_where=text("is_current"),
        ),
    )

    filename: Mapped[str] = mapped_column(String(300))
    loaded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    synthetic: Mapped[bool] = mapped_column(Boolean)
    row_count: Mapped[int] = mapped_column(Integer)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)


class ProfitabilityRow(Base, IdMixin, TenantMixin):
    """A tier label and a note for a line, state and industry type. Never a premium."""

    __tablename__ = "profitability_row"
    __table_args__ = (UniqueConstraint("load_id", "line", "state", "industry_type_key"),)

    load_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("profitability_load.id", ondelete="CASCADE"), index=True
    )
    line: Mapped[Line] = mapped_column(text_enum(Line, "line"))
    state: Mapped[str] = mapped_column(String(2))
    industry_type_key: Mapped[str] = mapped_column(String(80))
    tier: Mapped[str] = mapped_column(String(40))
    note: Mapped[str | None] = mapped_column(Text)


class PortfolioTarget(Base, IdMixin, TenantMixin, TimestampMixin):
    """A count to aim for, by line, industry type or state, for a year."""

    __tablename__ = "portfolio_target"
    __table_args__ = (
        UniqueConstraint("organisation_id", "year", "dimension", "key", "measure"),
        CheckConstraint("target >= 0", name="target_positive"),
    )

    year: Mapped[int] = mapped_column(Integer)
    dimension: Mapped[TargetDimension] = mapped_column(
        text_enum(TargetDimension, "target_dimension")
    )
    key: Mapped[str] = mapped_column(String(80))
    measure: Mapped[TargetMeasure] = mapped_column(text_enum(TargetMeasure, "target_measure"))
    target: Mapped[int] = mapped_column(Integer)


# -- clearance --------------------------------------------------------------------------


class ClearanceFinding(Base, IdMixin, TenantMixin, TimestampMixin):
    __tablename__ = "clearance_finding"
    __table_args__ = (
        CheckConstraint(
            "(status = 'resolved') = (resolution IS NOT NULL AND resolved_at IS NOT NULL)",
            name="resolution_recorded",
        ),
    )

    submission_id: Mapped[uuid.UUID] = _submission()
    kind: Mapped[ClearanceKind] = mapped_column(text_enum(ClearanceKind, "clearance_kind"))
    other_submission_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(_SUBMISSION))
    other_insured_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("insured.id"))
    # What matched and how closely.
    basis: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    status: Mapped[FindingStatus] = mapped_column(
        text_enum(FindingStatus, "finding_status"), default=FindingStatus.OPEN
    )
    resolution: Mapped[ClearanceResolution | None] = mapped_column(
        text_enum(ClearanceResolution, "clearance_resolution")
    )
    reason: Mapped[str | None] = mapped_column(Text)
    # Empty when the system resolved it.
    resolved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SubmissionLink(Base, IdMixin, TenantMixin):
    """The same insured's earlier submissions from the last three years."""

    __tablename__ = "submission_link"
    __table_args__ = (UniqueConstraint("submission_id", "earlier_submission_id"),)

    submission_id: Mapped[uuid.UUID] = _submission()
    earlier_submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(_SUBMISSION, ondelete="CASCADE")
    )
    relation: Mapped[LinkRelation] = mapped_column(text_enum(LinkRelation, "link_relation"))


# -- hand-off and outcomes --------------------------------------------------------------


class EndorsementSelection(Base, IdMixin, TenantMixin, TimestampMixin):
    """An endorsement recommended for, or added to, one line of a submission."""

    __tablename__ = "endorsement_selection"
    __table_args__ = (
        UniqueConstraint("submission_id", "line", "endorsement_id"),
        # A change from what was recommended needs its reason and who made it.
        CheckConstraint(
            "selected = recommended OR (change_reason IS NOT NULL"
            " AND changed_by_user_id IS NOT NULL)",
            name="change_explained",
        ),
    )

    submission_id: Mapped[uuid.UUID] = _submission()
    line: Mapped[Line] = mapped_column(text_enum(Line, "line"))
    endorsement_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("endorsement.id"))
    recommended: Mapped[bool] = mapped_column(Boolean)
    rule_result_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("rule_result.id"))
    selected: Mapped[bool] = mapped_column(Boolean)
    change_reason: Mapped[str | None] = mapped_column(Text)
    changed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Outcome(Base, IdMixin, TenantMixin, TimestampMixin):
    """Quoted, bound, lost or withdrawn. The only place a premium may be stored."""

    __tablename__ = "outcome"
    __table_args__ = (
        # At most one quoted outcome and one ending per submission.
        Index(
            "uq_outcome_one_quote",
            "submission_id",
            unique=True,
            postgresql_where=text("kind = 'quoted'"),
        ),
        Index(
            "uq_outcome_one_ending",
            "submission_id",
            unique=True,
            postgresql_where=text("kind <> 'quoted'"),
        ),
        CheckConstraint(
            "source <> 'person' OR recorded_by_user_id IS NOT NULL", name="person_named"
        ),
    )

    submission_id: Mapped[uuid.UUID] = _submission()
    kind: Mapped[OutcomeKind] = mapped_column(text_enum(OutcomeKind, "outcome_kind"))
    occurred_on: Mapped[date] = mapped_column(Date)
    # Exactly as the existing system reported it, if the person has it. Never computed.
    premium: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    source: Mapped[OutcomeSource] = mapped_column(text_enum(OutcomeSource, "outcome_source"))
    recorded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    note: Mapped[str | None] = mapped_column(Text)


# -- outside data and the summary -------------------------------------------------------


class OutsideDataResult(Base, IdMixin, TenantMixin):
    """One answer from an outside source, with when it was fetched."""

    __tablename__ = "outside_data_result"

    submission_id: Mapped[uuid.UUID] = _submission()
    insured_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("insured.id"))
    source: Mapped[OutsideSource] = mapped_column(text_enum(OutsideSource, "outside_source"))
    connector: Mapped[str] = mapped_column(String(100))
    connector_version: Mapped[str | None] = mapped_column(String(60))
    requested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    status: Mapped[OutsideStatus] = mapped_column(text_enum(OutsideStatus, "outside_status"))
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    synthetic: Mapped[bool] = mapped_column(Boolean)


class OutsideFinding(Base, IdMixin, TenantMixin):
    """One thing an outside source reported, and which name it was matched to."""

    __tablename__ = "outside_finding"
    __table_args__ = (
        CheckConstraint("NOT hidden OR hidden_reason IS NOT NULL", name="hidden_has_reason"),
    )

    result_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("outside_data_result.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(40))
    occurred_on: Mapped[date | None] = mapped_column(Date)
    summary: Mapped[str] = mapped_column(Text)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    source_reference: Mapped[str | None] = mapped_column(String(300))
    matched_name: Mapped[str | None] = mapped_column(String(300))
    matched_is_insured: Mapped[bool] = mapped_column(Boolean, default=True)
    hidden: Mapped[bool] = mapped_column(Boolean, default=False)
    hidden_reason: Mapped[str | None] = mapped_column(Text)
    hidden_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))


class LocationGrade(Base, IdMixin, TenantMixin):
    """A hazard or crime grade for one location. Synthetic at home."""

    __tablename__ = "location_grade"
    __table_args__ = (UniqueConstraint("result_id", "location_id", "subject"),)

    location_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("location.id", ondelete="CASCADE"), index=True
    )
    result_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("outside_data_result.id", ondelete="CASCADE")
    )
    kind: Mapped[GradeKind] = mapped_column(text_enum(GradeKind, "grade_kind"))
    subject: Mapped[GradeSubject] = mapped_column(text_enum(GradeSubject, "grade_subject"))
    grade: Mapped[Grade] = mapped_column(text_enum(Grade, "grade"))


class SubmissionSummary(Base, IdMixin, TenantMixin):
    """The summary a model wrote, each sentence with the sources it cites."""

    __tablename__ = "submission_summary"
    __table_args__ = (
        Index(
            "uq_submission_summary_current",
            "submission_id",
            unique=True,
            postgresql_where=text("is_current"),
        ),
    )

    submission_id: Mapped[uuid.UUID] = _submission()
    sections: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    model: Mapped[str] = mapped_column(String(100))
    prompt_version: Mapped[str] = mapped_column(String(60))
    written_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Empty when the system asked for it.
    requested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)
    # Set when a value it cites changes; it is never rewritten silently.
    stale_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# -- shared -----------------------------------------------------------------------------


class Feedback(Base, IdMixin, TenantMixin, TimestampMixin):
    """A person's thumbs up or down. It changes no score and no rule."""

    __tablename__ = "feedback"
    __table_args__ = (UniqueConstraint("user_id", "subject_type", "subject_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app_user.id"), index=True)
    subject_type: Mapped[FeedbackSubject] = mapped_column(
        text_enum(FeedbackSubject, "feedback_subject")
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    submission_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(_SUBMISSION, ondelete="CASCADE"), index=True
    )
    verdict: Mapped[Verdict] = mapped_column(text_enum(Verdict, "verdict"))
    comment: Mapped[str | None] = mapped_column(Text)


class DecisionBasis(Base, IdMixin, TenantMixin):
    """A completed decision and the values it rested on (contract P19)."""

    __tablename__ = "decision_basis"
    __table_args__ = (Index("ix_decision_basis_current", "submission_id", "current"),)

    submission_id: Mapped[uuid.UUID] = _submission()
    decision: Mapped[DecisionKind] = mapped_column(text_enum(DecisionKind, "decision_kind"))
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    decided_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    # [{subject_type, subject_id, field, value}] as they were when it was decided.
    facts: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    current: Mapped[bool] = mapped_column(Boolean, default=True)
