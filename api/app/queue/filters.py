"""The work queue's filters, as SQL conditions on the queue's joined query
(`shapes.joined`). The ones after `renewal` are the portfolio's (`app.portfolio.filters`)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date
from typing import Annotated, Any

from fastapi import Query
from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.orm import Session

from app.enums import Line, ScoreState, Stage, Tier
from app.models import Insured, Score, Submission, User
from app.portfolio import filters as portfolio_filters
from app.portfolio.filters import LackingFilter, OutcomeFilter

StageFilter = Annotated[list[Stage] | None, Query()]
SearchText = Annotated[str | None, Query(description="Insured name or reference contains")]


@dataclass
class QueueFilterParams:
    """The work queue's filters, shared by the list and the tab counts. The ones after
    `renewal` are the portfolio's (`app.portfolio.filters`), so a count there opens the
    submissions it counted here."""

    stage: StageFilter = None
    line: Line | None = None
    broker_id: uuid.UUID | None = None
    office_id: uuid.UUID | None = None
    sic_code: Annotated[str | None, Query(max_length=10)] = None
    underwriter_id: uuid.UUID | None = None
    unassigned: bool = False
    q: SearchText = None
    score_state: ScoreState | None = None
    tier: Tier | None = None
    industry_type: Annotated[
        str | None, Query(description='An industry type\'s key, or "unknown"')
    ] = None
    renewal: bool | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    producer_id: uuid.UUID | None = None
    segment: str | None = None
    state: Annotated[
        str | None, Query(description='A two-letter governing state, or "unknown"')
    ] = None
    triaged: bool | None = None
    open: bool = False
    outcome: OutcomeFilter | None = None
    reached: Stage | None = None
    and_line: Line | None = None
    and_state: str | None = None
    lacking: LackingFilter | None = None
    cut: Annotated[str | None, Query(max_length=1000)] = None


def office_of_submission() -> Any:
    """The submission's office, or its producer's when it names none (the closed history
    names the producer only)."""
    from app.models import Producer

    return func.coalesce(
        Submission.office_id,
        select(Producer.office_id)
        .where(Producer.id == Submission.producer_id)
        .correlate(Submission)
        .scalar_subquery(),
    )


def conditions(db: Session, user: User, f: QueueFilterParams) -> list[ColumnElement[bool]]:
    """The filters as conditions, within the user's organisation. They combine with AND."""
    conditions: list[ColumnElement[bool]] = [Submission.organisation_id == user.organisation_id]
    if f.stage:
        conditions.append(Submission.stage.in_(f.stage))
    if f.line:
        conditions.append(Submission.lines.contains([f.line.value]))
    if f.broker_id:
        conditions.append(Submission.broker_id == f.broker_id)
    if f.office_id:
        conditions.append(office_of_submission() == f.office_id)
    if f.sic_code and f.sic_code.strip():
        conditions.append(Insured.sic_code == f.sic_code.strip())
    if f.unassigned:
        conditions.append(Submission.assigned_underwriter_id.is_(None))
    elif f.underwriter_id:
        conditions.append(Submission.assigned_underwriter_id == f.underwriter_id)
    if f.q and f.q.strip():
        pattern = f"%{f.q.strip()}%"
        conditions.append(
            or_(Insured.legal_name.ilike(pattern), Submission.reference.ilike(pattern))
        )
    if f.score_state:
        conditions.append(Score.state == f.score_state)
    if f.tier:
        conditions.append(Score.tier == f.tier)
    if f.renewal is not None:
        conditions.append(Submission.is_renewal.is_(f.renewal))
    if f.industry_type:
        conditions.append(
            portfolio_filters.industry_condition(db, user.organisation_id, f.industry_type)
        )
    conditions += portfolio_filters.range_conditions(f.effective_from, f.effective_to)
    conditions += portfolio_filters.extra_conditions(
        db,
        user.organisation_id,
        portfolio_filters.PortfolioFilters(
            producer_id=f.producer_id,
            segment=f.segment,
            state=f.state,
            triaged=f.triaged,
            open=f.open,
            outcome=f.outcome,
            reached=f.reached,
            and_line=f.and_line,
            and_state=f.and_state,
            lacking=f.lacking,
            cut=f.cut,
        ),
    )
    return conditions
