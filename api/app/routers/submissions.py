from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import ColumnElement, SQLColumnExpression, case, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app import activity, queue, workflow
from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.enums import ActorType, FactStatus, Line, QueueTab, RoleKey, Stage
from app.models import (
    ActivityEvent,
    Broker,
    Fact,
    Insured,
    Location,
    Role,
    Submission,
    User,
    UserRole,
)
from app.schemas import (
    ActivityEventOut,
    AllowedActionOut,
    AssignRequest,
    BrokerSummary,
    FactCounts,
    NoteRequest,
    QueueFilters,
    QueueTabCount,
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
    "reference", "insured", "broker", "effective_date", "stage", "underwriter", "time_in_stage"
]

_STAGE_ORDER = case({stage.value: i for i, stage in enumerate(Stage)}, value=Submission.stage)


def _sort_column(key: SortKey) -> SQLColumnExpression[Any]:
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
    return columns[key]


def _filters(
    user: User,
    stage: list[Stage] | None,
    line: Line | None,
    broker_id: uuid.UUID | None,
    underwriter_id: uuid.UUID | None,
    unassigned: bool,
    q: str | None,
) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = [Submission.organisation_id == user.organisation_id]
    if stage:
        conditions.append(Submission.stage.in_(stage))
    if line:
        conditions.append(Submission.lines.contains([line.value]))
    if broker_id:
        conditions.append(Submission.broker_id == broker_id)
    if unassigned:
        conditions.append(Submission.assigned_underwriter_id.is_(None))
    elif underwriter_id:
        conditions.append(Submission.assigned_underwriter_id == underwriter_id)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        conditions.append(
            or_(Insured.legal_name.ilike(pattern), Submission.reference.ilike(pattern))
        )
    return conditions


def _joined() -> Any:
    return (
        select(Submission)
        .join(Submission.insured)
        .join(Submission.broker)
        .outerjoin(Submission.assigned_underwriter)
    )


StageFilter = Annotated[list[Stage] | None, Query()]
SearchText = Annotated[str | None, Query(description="Insured name or reference contains")]


@router.get("")
def list_submissions(
    db: DbSession,
    user: Reader,
    tab: QueueTab | None = None,
    stage: StageFilter = None,
    line: Line | None = None,
    broker_id: uuid.UUID | None = None,
    underwriter_id: uuid.UUID | None = None,
    unassigned: bool = False,
    q: SearchText = None,
    sort: SortKey = "time_in_stage",
    order: Literal["asc", "desc"] = "desc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> SubmissionPage:
    """The work queue, or one of its tabs. Filters combine with AND."""
    conditions = _filters(user, stage, line, broker_id, underwriter_id, unassigned, q)
    if tab is not None:
        conditions.append(queue.BY_KEY[tab].condition)
    base = _joined().where(*conditions)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0

    column = _sort_column(sort)
    descending = (order == "desc") != (sort == "time_in_stage")
    ordering = column.desc().nulls_last() if descending else column.asc().nulls_last()
    rows = db.scalars(
        base.order_by(ordering, Submission.reference)
        .limit(page_size)
        .offset((page - 1) * page_size)
    ).all()
    return SubmissionPage(
        items=[_to_list_item(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/tabs")
def queue_tabs(
    db: DbSession,
    user: Reader,
    stage: StageFilter = None,
    line: Line | None = None,
    broker_id: uuid.UUID | None = None,
    underwriter_id: uuid.UUID | None = None,
    unassigned: bool = False,
    q: SearchText = None,
) -> list[QueueTabCount]:
    """Each tab of the work queue with how many submissions it holds under the same filters."""
    conditions = _filters(user, stage, line, broker_id, underwriter_id, unassigned, q)
    counted = _joined().where(*conditions).subquery()
    columns = [func.count().filter(tab.condition).label(tab.key.value) for tab in queue.TABS]
    # The tab conditions name submission columns; read them from the filtered rows.
    row = db.execute(
        select(*columns).select_from(Submission).where(Submission.id.in_(select(counted.c.id)))
    ).one()
    return [
        QueueTabCount(key=tab.key, label=tab.label, count=getattr(row, tab.key.value))
        for tab in queue.TABS
    ]


def _to_list_item(submission: Submission) -> SubmissionListItem:
    return SubmissionListItem(
        id=submission.id,
        reference=submission.reference,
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
        **_to_list_item(submission).model_dump(exclude={"insured", "broker"}),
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
        attention=submission.attention,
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
