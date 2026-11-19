"""What several routers do the same way: answers never kept by the browser, a submission
of the person's own organisation or 404, an action refused with 409, and a person named
in an answer."""

from __future__ import annotations

import uuid

from fastapi import HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import workflow
from app.models import Submission, User
from app.schemas import UserSummary


def no_store(response: Response) -> None:
    """For routes whose answer changes under the same address (a version submitted or
    approved, a draft being decided): re-reading after a change must reach the API."""
    response.headers["Cache-Control"] = "no-store"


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


def check_allowed(submission: Submission, user: User, action: workflow.Action) -> None:
    """409 with the reason when the action is not allowed now (`workflow.ensure_allowed`)."""
    reason = workflow.ensure_allowed(submission, user, action)
    if reason is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, reason)


def submission_for(
    db: Session, user: User, submission_id: uuid.UUID, action: workflow.Action
) -> Submission:
    """The submission, or 404; then 409 unless the action is allowed on it now."""
    submission = get_submission_or_404(db, user, submission_id)
    check_allowed(submission, user, action)
    return submission


def conflict(exc: Exception) -> HTTPException:
    """A refusal from a stage's own code, as 409 with its words."""
    return HTTPException(status.HTTP_409_CONFLICT, str(exc))


def user_summary(db: Session, user_id: uuid.UUID | None, org: uuid.UUID) -> UserSummary | None:
    """A person of the organisation, as named in an answer; None when there is none."""
    if user_id is None:
        return None
    found = db.scalar(select(User).where(User.id == user_id, User.organisation_id == org))
    return UserSummary.model_validate(found) if found else None
