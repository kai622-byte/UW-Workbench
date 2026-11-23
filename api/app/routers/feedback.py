"""Thumbs up or down on a score, a summary or an outside finding (contract P25, P30).

Stored with who and when, for the configuration owner to read. It changes no score
and no rule. One per person and subject: giving it again replaces it.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

from app import activity
from app.auth.deps import DbSession, require, require_any
from app.auth.permissions import Permission
from app.enums import FeedbackSubject
from app.models import (
    AgentFinding,
    Feedback,
    OutsideDataResult,
    OutsideFinding,
    Score,
    SubmissionSummary,
    User,
)
from app.schemas import FeedbackIn, FeedbackOut, UserSummary

router = APIRouter(prefix="/feedback", tags=["feedback"])

# How the activity history names each subject.
SUBJECT_WORDS = {
    FeedbackSubject.SCORE: "score",
    FeedbackSubject.SUMMARY: "summary",
    FeedbackSubject.FINDING: "finding",
    FeedbackSubject.AGENT_FINDING: "agent's finding",
}

Giver = Annotated[User, Depends(require(Permission.FEEDBACK_GIVE))]
# The configuration view reads it; so does the technical lead, who has no such view.
Reader = Annotated[User, Depends(require_any(Permission.CONFIG_READ, Permission.FEEDBACK_READ))]


def _subject_submission(db: DbSession, user: User, body: FeedbackIn) -> object | None:
    """The submission the subject belongs to, in the person's organisation, or None."""
    if body.subject_type == FeedbackSubject.SCORE:
        return db.scalar(
            select(Score.submission_id).where(
                Score.id == body.subject_id, Score.organisation_id == user.organisation_id
            )
        )
    if body.subject_type == FeedbackSubject.SUMMARY:
        return db.scalar(
            select(SubmissionSummary.submission_id).where(
                SubmissionSummary.id == body.subject_id,
                SubmissionSummary.organisation_id == user.organisation_id,
            )
        )
    if body.subject_type == FeedbackSubject.AGENT_FINDING:  # depth contract A17
        return db.scalar(
            select(AgentFinding.submission_id).where(
                AgentFinding.id == body.subject_id,
                AgentFinding.organisation_id == user.organisation_id,
            )
        )
    return db.scalar(
        select(OutsideDataResult.submission_id)
        .join(OutsideFinding, OutsideFinding.result_id == OutsideDataResult.id)
        .where(
            OutsideFinding.id == body.subject_id,
            OutsideFinding.organisation_id == user.organisation_id,
        )
    )


def _out(feedback: Feedback, user: User | None) -> FeedbackOut:
    out = FeedbackOut.model_validate(feedback)
    out.user = UserSummary.model_validate(user) if user else None
    return out


@router.put("")
def give_feedback(db: DbSession, user: Giver, body: FeedbackIn) -> FeedbackOut:
    """Record your thumbs up or down, replacing any you gave on the same thing."""
    submission_id = _subject_submission(db, user, body)
    if submission_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nothing to give feedback on")
    feedback = db.scalar(
        select(Feedback).where(
            Feedback.organisation_id == user.organisation_id,
            Feedback.user_id == user.id,
            Feedback.subject_type == body.subject_type,
            Feedback.subject_id == body.subject_id,
        )
    )
    if feedback is None:
        feedback = Feedback(
            organisation_id=user.organisation_id,
            user_id=user.id,
            subject_type=body.subject_type,
            subject_id=body.subject_id,
            submission_id=submission_id,
        )
        db.add(feedback)
    feedback.verdict = body.verdict
    feedback.comment = (body.comment or "").strip() or None
    db.flush()
    activity.record(
        db,
        organisation_id=user.organisation_id,
        action="feedback.given",
        subject_type=body.subject_type.value,
        subject_id=body.subject_id,
        submission_id=feedback.submission_id,
        summary=f"Gave a thumbs {body.verdict.value} on the {SUBJECT_WORDS[body.subject_type]}",
        user=user,
        details={"verdict": body.verdict.value, "comment": feedback.comment},
    )
    db.refresh(feedback)
    return _out(feedback, user)


@router.get("")
def list_feedback(
    db: DbSession, user: Reader, subject_type: FeedbackSubject | None = None
) -> list[FeedbackOut]:
    """What people said, newest first, for the configuration owner's view."""
    query = (
        select(Feedback, User)
        .join(User, User.id == Feedback.user_id)
        .where(Feedback.organisation_id == user.organisation_id)
        .order_by(Feedback.updated_at.desc())
        .limit(500)
    )
    if subject_type is not None:
        query = query.where(Feedback.subject_type == subject_type)
    return [_out(f, u) for f, u in db.execute(query).all()]
