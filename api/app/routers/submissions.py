from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import ColumnElement, SQLColumnExpression, and_, case, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app import activity, decisions, queue, workflow
from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.enums import ActorType, FactStatus, Line, QueueTab, RoleKey, ScoreState, Stage, Tier
from app.models import (
    ActivityEvent,
    Broker,
    Fact,
    IndustryType,
    Insured,
    Location,
    Role,
    Score,
    SicMapping,
    Submission,
    User,
    UserRole,
)
from app.portfolio import filters as portfolio_filters
from app.portfolio.filters import LackingFilter, OutcomeFilter
from app.rules.industry import current_appetite_version
from app.schemas import (
    ActivityEventOut,
    AllowedActionOut,
    AssignRequest,
    BrokerSummary,
    FactCounts,
    IndustryOut,
    NoteRequest,
    QueueFilters,
    QueueTabCount,
    ReasonOut,
    StageCount,
    SubmissionDetail,
    SubmissionListItem,
    SubmissionPage,
    UserSummary,
)
from app.workflow import submission as submission_actions

router = APIRouter(prefix="/submissions", tags=["submissions"])

Reader = Annotated[User, Depends(require(Permission.SUBMISSION_READ))]

SortKey = Literal[
    "priority",
    "reference",
    "insured",
    "broker",
    "effective_date",
    "stage",
    "underwriter",
    "time_in_stage",
]

_STAGE_ORDER = case({stage.value: i for i, stage in enumerate(Stage)}, value=Submission.stage)
# Priority: scored submissions by score, then those that need information, then those
# whose decline is suggested, then those not yet scored (contract section 7).
_STATE_ORDER = case(
    {
        ScoreState.SCORED.value: 0,
        ScoreState.NEEDS_INFORMATION.value: 1,
        ScoreState.DECLINE_SUGGESTED.value: 2,
    },
    value=Score.state,
    else_=3,
)


def _sort(key: SortKey, order: Literal["asc", "desc"]) -> list[ColumnElement[Any]]:
    if key == "priority":
        # Highest priority first by default; the opposite order lists the least first.
        if order == "desc":
            return [_STATE_ORDER.asc(), Score.value.desc().nulls_last()]
        return [_STATE_ORDER.desc(), Score.value.asc().nulls_first()]
    columns: dict[str, SQLColumnExpression[Any]] = {
        "reference": Submission.reference,
        "insured": func.lower(Insured.legal_name),
        "broker": func.lower(Broker.name),
        "effective_date": Submission.effective_date,
        "stage": _STAGE_ORDER,
        "underwriter": func.lower(User.name),
        # Longest in stage means earliest entry, so the direction is flipped below.
        "time_in_stage": Submission.stage_entered_at,
    }
    column = columns[key]
    descending = (order == "desc") != (key == "time_in_stage")
    return [column.desc().nulls_last() if descending else column.asc().nulls_last()]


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


QueueFilterQuery = Annotated[QueueFilterParams, Depends()]


def _filters(db: Session, user: User, f: QueueFilterParams) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = [Submission.organisation_id == user.organisation_id]
    if f.stage:
        conditions.append(Submission.stage.in_(f.stage))
    if f.line:
        conditions.append(Submission.lines.contains([f.line.value]))
    if f.broker_id:
        conditions.append(Submission.broker_id == f.broker_id)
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
        ),
    )
    return conditions


def _joined() -> Any:
    return (
        select(Submission)
        .join(Submission.insured)
        .join(Submission.broker)
        .outerjoin(Submission.assigned_underwriter)
        .outerjoin(Score, and_(Score.submission_id == Submission.id, Score.is_current))
    )


@router.get("")
def list_submissions(
    db: DbSession,
    user: Reader,
    filters: QueueFilterQuery,
    tab: QueueTab | None = None,
    sort: SortKey = "time_in_stage",
    order: Literal["asc", "desc"] = "desc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> SubmissionPage:
    """The work queue, or one of its tabs. Filters combine with AND."""
    conditions = _filters(db, user, filters)
    if tab is not None:
        conditions.append(queue.BY_KEY[tab].condition)
    base = _joined().where(*conditions)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.scalars(
        base.order_by(*_sort(sort, order), Submission.reference)
        .limit(page_size)
        .offset((page - 1) * page_size)
    ).all()
    return SubmissionPage(
        items=_list_items(db, user, list(rows)),
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/tabs")
def queue_tabs(db: DbSession, user: Reader, filters: QueueFilterQuery) -> list[QueueTabCount]:
    """Each tab of the work queue with how many submissions it holds under the same filters."""
    counted = _joined().where(*_filters(db, user, filters)).subquery()
    columns = [func.count().filter(tab.condition).label(tab.key.value) for tab in queue.TABS]
    # The tab conditions name submission columns; read them from the filtered rows.
    row = db.execute(
        select(*columns).select_from(Submission).where(Submission.id.in_(select(counted.c.id)))
    ).one()
    return [
        QueueTabCount(key=tab.key, label=tab.label, count=getattr(row, tab.key.value))
        for tab in queue.TABS
    ]


def _industries(db: Session, organisation_id: uuid.UUID, codes: set[str]) -> dict[str, IndustryOut]:
    """The industry type of each SIC code under the current appetite version."""
    version = current_appetite_version(db, organisation_id)
    if version is None or not codes:
        return {}
    rows = db.execute(
        select(SicMapping.sic_code, IndustryType.key, IndustryType.name, IndustryType.segment)
        .join(
            IndustryType,
            and_(
                IndustryType.version_id == SicMapping.version_id,
                IndustryType.key == SicMapping.industry_type_key,
            ),
        )
        .where(SicMapping.version_id == version.id, SicMapping.sic_code.in_(codes))
    ).all()
    return {r.sic_code: IndustryOut(key=r.key, name=r.name, segment=r.segment) for r in rows}


def _list_items(db: Session, user: User, submissions: list[Submission]) -> list[SubmissionListItem]:
    ids = [s.id for s in submissions]
    scores = {
        score.submission_id: score
        for score in db.scalars(
            select(Score).where(Score.submission_id.in_(ids), Score.is_current)
        )
    } if ids else {}  # fmt: skip
    codes = {s.insured.sic_code for s in submissions if s.insured.sic_code}
    industries = _industries(db, user.organisation_id, codes)
    has_version = current_appetite_version(db, user.organisation_id) is not None
    return [_to_list_item(s, scores.get(s.id), industries, has_version) for s in submissions]


def _to_list_item(
    submission: Submission,
    score: Score | None,
    industries: dict[str, IndustryOut],
    has_version: bool,
) -> SubmissionListItem:
    code = submission.insured.sic_code
    industry = industries.get(code) if code else None
    missing = (
        None
        if industry
        else "no_appetite_version"
        if not has_version
        else "no_sic_code"
        if not code
        else "not_in_mapping"
    )
    factors = (score.factors or {}) if score else {}
    return SubmissionListItem(
        id=submission.id,
        reference=submission.reference,
        version=submission.version,
        insured=submission.insured,
        broker=submission.broker,
        lines=[Line(x) for x in submission.lines],
        effective_date=submission.effective_date,
        stage=submission.stage,
        stage_label=workflow.STAGE_LABELS[submission.stage],
        stage_entered_at=submission.stage_entered_at,
        received_at=submission.received_at,
        assigned_underwriter=submission.assigned_underwriter,
        waiting_on_broker_since=submission.waiting_on_broker_since,
        waiting_reason=submission.waiting_reason,
        is_renewal=submission.is_renewal,
        industry_type=industry,
        industry_missing=missing,
        score=score.value if score else None,
        score_state=score.state if score else None,
        tier=score.tier if score else None,
        reasons=[ReasonOut.model_validate(r) for r in factors.get("reasons", [])[:3]],
    )


def _underwriters(db: Session, organisation_id: uuid.UUID) -> list[User]:
    return list(
        db.scalars(
            select(User)
            .join(UserRole, UserRole.user_id == User.id)
            .join(Role, Role.id == UserRole.role_id)
            .where(
                User.organisation_id == organisation_id,
                User.is_active,
                Role.key == RoleKey.UNDERWRITER,
            )
            .order_by(User.name)
        )
    )


@router.get("/filters")
def queue_filters(db: DbSession, user: Reader) -> QueueFilters:
    counts: dict[Stage, int] = dict(
        db.execute(
            select(Submission.stage, func.count())
            .where(Submission.organisation_id == user.organisation_id)
            .group_by(Submission.stage)
        ).all()
    )
    brokers = db.scalars(
        select(Broker)
        .where(
            Broker.organisation_id == user.organisation_id,
            Broker.id.in_(select(Submission.broker_id)),
        )
        .order_by(Broker.name)
    ).all()
    return QueueFilters(
        stages=[
            StageCount(stage=s, label=workflow.STAGE_LABELS[s], count=counts[s])
            for s in Stage
            if s in counts
        ],
        lines=list(Line),
        brokers=[BrokerSummary.model_validate(b) for b in brokers],
        underwriters=[
            UserSummary.model_validate(u) for u in _underwriters(db, user.organisation_id)
        ],
    )


def get_submission_or_404(db: Session, user: User, submission_id: uuid.UUID) -> Submission:
    submission = db.scalar(
        select(Submission).where(
            Submission.id == submission_id, Submission.organisation_id == user.organisation_id
        )
    )
    if submission is None:
        # Also the answer for another organisation's submission: do not reveal it exists.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Submission not found")
    return submission


def submission_detail(db: Session, user: User, submission: Submission) -> SubmissionDetail:
    locations = db.scalars(
        select(Location)
        .where(Location.submission_id == submission.id)
        .options(selectinload(Location.buildings))
        .order_by(Location.number)
    ).all()
    fact_counts: dict[FactStatus, int] = dict(
        db.execute(
            select(Fact.status, func.count())
            .where(Fact.submission_id == submission.id)
            .group_by(Fact.status)
        ).all()
    )
    buildings = [b for loc in locations for b in loc.buildings]
    totals = [b.total_insured_value for b in buildings]
    known = sum((b.known_insured_value for b in buildings), Decimal(0))
    tiv = (
        sum((t for t in totals if t is not None), Decimal(0))
        if buildings and all(t is not None for t in totals)
        else None
    )
    return SubmissionDetail(
        **_list_items(db, user, [submission])[0].model_dump(exclude={"insured", "broker"}),
        insured=submission.insured,
        broker=submission.broker,
        producer=submission.producer,
        expiration_date=submission.expiration_date,
        prior_carrier=submission.prior_carrier,
        originating_email=submission.originating_email,
        requested_coverage=submission.requested_coverage,
        total_insured_value=tiv,
        known_insured_value=known,
        locations=locations,
        liability_exposures=submission.liability_exposures,
        losses=submission.losses,
        fact_counts=FactCounts(**{FactStatus(k).value: v for k, v in fact_counts.items()}),
        vehicle_groups=submission.vehicle_groups,
        loss_periods=submission.loss_periods,
        attention=submission.attention,
        # The checks across documents: values that disagree. Other attention items
        # (a decision that may no longer hold, intake's own notes) are not conflicts.
        conflict_count=sum(
            1
            for a in submission.attention
            if a.get("code") not in decisions.KEPT_ATTENTION | {"lines_assumed"}
        ),
        custom_values=submission.custom_values or {},
        renewal_of_submission_id=submission.renewal_of_submission_id,
        document_count=len(submission.documents),
        allowed_actions=[
            AllowedActionOut.model_validate(a) for a in workflow.allowed_actions(submission, user)
        ],
    )


@router.get("/{submission_id}")
def get_submission(db: DbSession, user: Reader, submission_id: uuid.UUID) -> SubmissionDetail:
    """One submission, with its stage and the actions allowed next."""
    return submission_detail(db, user, get_submission_or_404(db, user, submission_id))


@router.get("/{submission_id}/activity")
def get_activity(db: DbSession, user: Reader, submission_id: uuid.UUID) -> list[ActivityEventOut]:
    """Everything that has happened to the submission, newest first."""
    submission = get_submission_or_404(db, user, submission_id)
    events = db.scalars(
        select(ActivityEvent)
        .where(
            ActivityEvent.submission_id == submission.id,
            ActivityEvent.organisation_id == user.organisation_id,
        )
        .order_by(ActivityEvent.occurred_at.desc(), ActivityEvent.id)
    ).all()
    return [
        ActivityEventOut(
            id=e.id,
            occurred_at=e.occurred_at,
            actor_type=e.actor_type,
            actor_name=e.actor_user.name if e.actor_user else (e.actor_label or "System"),
            action=e.action,
            summary=e.summary,
            details=e.details,
        )
        for e in events
    ]


def _check(submission: Submission, user: User, action: workflow.Action) -> None:
    reason = workflow.ensure_allowed(submission, user, action)
    if reason is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, reason)


def _set_underwriter(
    db: Session, submission: Submission, actor: User, underwriter: User | None
) -> None:
    previous = submission.assigned_underwriter
    if (previous.id if previous else None) == (underwriter.id if underwriter else None):
        return
    submission.assigned_underwriter = underwriter
    if underwriter is None:
        summary = f"Removed the assignment from {previous.name}" if previous else "Unassigned"
    elif previous is None:
        summary = f"Assigned to {underwriter.name}"
    else:
        summary = f"Reassigned from {previous.name} to {underwriter.name}"
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="submission.assigned" if underwriter else "submission.unassigned",
        subject_type="submission",
        subject_id=submission.id,
        submission_id=submission.id,
        summary=summary,
        user=actor,
        details={
            "from_user_id": str(previous.id) if previous else None,
            "to_user_id": str(underwriter.id) if underwriter else None,
        },
    )


@router.post("/{submission_id}/assign")
def assign(
    db: DbSession,
    user: Annotated[User, Depends(require(Permission.SUBMISSION_ASSIGN))],
    submission_id: uuid.UUID,
    body: AssignRequest,
) -> SubmissionDetail:
    """Assign, reassign or unassign the underwriter."""
    submission = get_submission_or_404(db, user, submission_id)
    _check(submission, user, submission_actions.ASSIGN)
    underwriter = None
    if body.underwriter_id is not None:
        underwriter = next(
            (u for u in _underwriters(db, user.organisation_id) if u.id == body.underwriter_id),
            None,
        )
        if underwriter is None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "That user is not an active underwriter"
            )
    _set_underwriter(db, submission, user, underwriter)
    db.flush()
    return submission_detail(db, user, submission)


@router.post("/{submission_id}/claim")
def claim(
    db: DbSession,
    user: Annotated[User, Depends(require(Permission.SUBMISSION_CLAIM))],
    submission_id: uuid.UUID,
) -> SubmissionDetail:
    """Assign the submission to yourself."""
    submission = get_submission_or_404(db, user, submission_id)
    _check(submission, user, submission_actions.CLAIM)
    _set_underwriter(db, submission, user, user)
    db.flush()
    return submission_detail(db, user, submission)


@router.post("/{submission_id}/notes", status_code=status.HTTP_201_CREATED)
def add_note(
    db: DbSession,
    user: Annotated[User, Depends(require(Permission.SUBMISSION_NOTE))],
    submission_id: uuid.UUID,
    body: NoteRequest,
) -> ActivityEventOut:
    submission = get_submission_or_404(db, user, submission_id)
    _check(submission, user, submission_actions.ADD_NOTE)
    event = activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="submission.note_added",
        subject_type="submission",
        subject_id=submission.id,
        submission_id=submission.id,
        summary="Added a note",
        user=user,
        details={"note": body.text.strip()},
    )
    db.flush()
    return ActivityEventOut(
        id=event.id,
        occurred_at=event.occurred_at,
        actor_type=ActorType.USER,
        actor_name=user.name,
        action=event.action,
        summary=event.summary,
        details=event.details,
    )
