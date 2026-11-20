"""Clearance: the queue of flags, a submission's flags and earlier submissions, resolving
a flag, and the renewal mark with the earlier values beside the new ones."""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select

from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.clearance import queries, shapes
from app.clearance.schemas import (
    ClearanceOut,
    ClearancePage,
    ClearanceSort,
    ClearanceTab,
    ReasonIn,
    RenewalIn,
    RenewalOut,
)
from app.models import ClearanceFinding, Submission, User
from app.routers.common import check_allowed, get_submission_or_404
from app.routers.submissions import submission_detail
from app.schemas import ClearanceResolutionIn, SubmissionDetail
from app.workflow import clearance as clearance_actions

router = APIRouter(tags=["clearance"])

Reader = Annotated[User, Depends(require(Permission.SUBMISSION_READ))]
Resolver = Annotated[User, Depends(require(Permission.CLEARANCE_RESOLVE))]


@router.get("/clearance")
def clearance_queue(
    db: DbSession,
    user: Reader,
    tab: ClearanceTab = "waiting",
    q: Annotated[str | None, Query(description="Insured name or reference contains")] = None,
    sort: ClearanceSort = "waiting",
    order: Literal["asc", "desc"] = "desc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> ClearancePage:
    """Flags waiting on a person, flags resolved, and submissions cleared today, each
    beside the submission it clashes with. "waiting" sorts the longest-waiting first."""
    return shapes.queue(db, user, tab, q, sort, order, page, page_size)


@router.get("/submissions/{submission_id}/clearance")
def get_clearance(db: DbSession, user: Reader, submission_id: uuid.UUID) -> ClearanceOut:
    """The submission's flags, how each was resolved, and the same insured's earlier
    submissions from the last three years."""
    return shapes.clearance(db, user, get_submission_or_404(db, user, submission_id))


@router.post("/submissions/{submission_id}/clearance/{finding_id}/resolve")
def resolve(
    db: DbSession,
    user: Resolver,
    submission_id: uuid.UUID,
    finding_id: uuid.UUID,
    body: ClearanceResolutionIn,
) -> SubmissionDetail:
    """Resolve one flag, with a reason. The answer is the submission as it now stands."""
    submission = get_submission_or_404(db, user, submission_id)
    finding = db.scalar(
        select(ClearanceFinding).where(
            ClearanceFinding.id == finding_id,
            ClearanceFinding.submission_id == submission.id,
            ClearanceFinding.organisation_id == user.organisation_id,
        )
    )
    if finding is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Flag not found")
    # Both submissions are locked, in a fixed order, before anything is checked: two
    # people resolving the same clash at once are taken one after the other.
    queries.lock(db, user, {submission.id, finding.other_submission_id})
    db.refresh(submission)
    db.refresh(finding, with_for_update=True)
    check_allowed(submission, user, clearance_actions.RESOLVE)
    try:
        clearance_actions.resolve_clearance(
            db, submission, finding, body.resolution, body.reason, user
        )
    except clearance_actions.Refused as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    db.flush()
    db.refresh(submission)
    return submission_detail(db, user, submission)


@router.get("/submissions/{submission_id}/renewal")
def get_renewal(db: DbSession, user: Reader, submission_id: uuid.UUID) -> RenewalOut:
    """Whether it is a renewal, and if so each earlier value beside the new one."""
    return shapes.renewal_out(db, get_submission_or_404(db, user, submission_id))


@router.put("/submissions/{submission_id}/renewal")
def put_renewal(
    db: DbSession, user: Resolver, submission_id: uuid.UUID, body: RenewalIn
) -> SubmissionDetail:
    """Set or clear the renewal mark."""
    submission = get_submission_or_404(db, user, submission_id)
    queries.lock(db, user, {submission.id})
    db.refresh(submission)
    check_allowed(submission, user, clearance_actions.SET_RENEWAL)
    renewal_of = None
    if body.renewal_of_submission_id is not None:
        renewal_of = db.scalar(
            select(Submission).where(
                Submission.id == body.renewal_of_submission_id,
                Submission.organisation_id == user.organisation_id,
            )
        )
        if renewal_of is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Earlier submission not found")
    try:
        clearance_actions.set_renewal(
            db, submission, body.is_renewal, renewal_of, body.reason, user
        )
    except clearance_actions.Refused as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    db.flush()
    return submission_detail(db, user, submission)


@router.post("/submissions/{submission_id}/clearance/clear-without-minimum")
def clear_without_minimum(
    db: DbSession, user: Resolver, submission_id: uuid.UUID, body: ReasonIn
) -> SubmissionDetail:
    """Clear a submission that lacks the minimum (contract amendment 1, A-P3), with a reason."""
    submission = get_submission_or_404(db, user, submission_id)
    queries.lock(db, user, {submission.id})
    db.refresh(submission)
    check_allowed(submission, user, clearance_actions.CLEAR_WITHOUT_MINIMUM)
    try:
        clearance_actions.clear_without_minimum(db, submission, body.reason, user)
    except clearance_actions.Refused as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    db.flush()
    return submission_detail(db, user, submission)
