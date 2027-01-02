from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import activity
from app.ai_check import check
from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.enums import ActorType, QueueTab
from app.intake import notes
from app.key_figures import KeyFiguresOut, key_figures
from app.models import Submission, User
from app.queue import filters as filtering
from app.queue import needs_you, shapes
from app.queue.filters import QueueFilterParams
from app.queue.shapes import SortKey
from app.risk import shapes as risk_shapes
from app.risk.schemas import FindingsOut, WaitingViewOut
from app.routers.common import check_allowed, get_submission_or_404, no_store
from app.schemas import (
    ActivityEventOut,
    AssignRequest,
    NoteRequest,
    QueueFilters,
    QueueTabCount,
    SubmissionDetail,
    SubmissionPage,
)
from app.triage import shapes as triage_shapes
from app.triage.schemas import TriageOut
from app.workflow import submission as submission_actions

router = APIRouter(prefix="/submissions", tags=["submissions"])

Reader = Annotated[User, Depends(require(Permission.SUBMISSION_READ))]

QueueFilterQuery = Annotated[QueueFilterParams, Depends()]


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
    conditions = filtering.conditions(db, user, filters)
    return shapes.submission_page(db, user, conditions, tab, sort, order, page, page_size)


@router.get("/queue")
def work_queue(
    db: DbSession,
    user: Reader,
    filters: QueueFilterQuery,
    tab: QueueTab | Literal["all"] | None = None,
    sort: SortKey | None = None,
    order: Literal["asc", "desc"] = "desc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
    anyone: bool = False,
    include_filters: bool = True,
) -> shapes.QueueView:
    """The resolved queue. Without filter options, only explicit assignments apply."""
    return shapes.queue_view(
        db, user, filters, tab, sort, order, page, page_size, anyone, include_filters
    )


@router.get("/needs-you", dependencies=[Depends(no_store)])
def my_files(
    db: DbSession, user: Annotated[User, Depends(require(Permission.SUBMISSION_CLAIM))]
) -> needs_you.NeedsYou:
    return needs_you.needs_you(db, user)


@router.get("/tabs")
def queue_tabs(db: DbSession, user: Reader, filters: QueueFilterQuery) -> list[QueueTabCount]:
    """Each tab of the work queue with how many submissions it holds under the same filters."""
    return shapes.tab_counts(db, filtering.conditions(db, user, filters))


@router.get("/filters")
def queue_filters(db: DbSession, user: Reader) -> QueueFilters:
    return shapes.filter_options(db, user)


def submission_detail(db: Session, user: User, submission: Submission) -> SubmissionDetail:
    """One submission in full (`app.queue.shapes`); the stage routers answer with it."""
    found = shapes.submission_detail(db, user, submission)
    for note in (*found.attention, *found.conflicts):
        note.message = notes.on_screen(note.message)
    return found


@router.get("/{submission_id}")
def get_submission(db: DbSession, user: Reader, submission_id: uuid.UUID) -> SubmissionDetail:
    """One submission, with its stage and the actions allowed next."""
    return submission_detail(db, user, get_submission_or_404(db, user, submission_id))


class SubmissionOverview(BaseModel):
    ai_check: check.AiCheckOut
    submission: SubmissionDetail
    findings: FindingsOut
    waiting: WaitingViewOut
    triage: TriageOut
    key_figures: KeyFiguresOut


@router.get("/{submission_id}/overview")
def get_overview(db: DbSession, user: Reader, submission_id: uuid.UUID) -> SubmissionOverview:
    """Read the file, its attention items and the two leading cards in one session."""
    submission = get_submission_or_404(db, user, submission_id)
    return SubmissionOverview(
        ai_check=check.view(db, submission),
        submission=submission_detail(db, user, submission),
        waiting=risk_shapes.waiting_out(db, submission),
        findings=risk_shapes.findings_out(db, submission),
        triage=triage_shapes.triage_out(db, user, submission),
        key_figures=key_figures(db, submission),
    )


@router.get("/{submission_id}/activity")
def get_activity(db: DbSession, user: Reader, submission_id: uuid.UUID) -> list[ActivityEventOut]:
    """Everything that has happened to the submission, newest first."""
    submission = get_submission_or_404(db, user, submission_id)
    return shapes.activity_events(db, user, submission)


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
    check_allowed(submission, user, submission_actions.ASSIGN)
    underwriter = None
    if body.underwriter_id is not None:
        underwriter = next(
            (
                u
                for u in shapes.underwriters(db, user.organisation_id)
                if u.id == body.underwriter_id
            ),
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
    check_allowed(submission, user, submission_actions.CLAIM)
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
    check_allowed(submission, user, submission_actions.ADD_NOTE)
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
