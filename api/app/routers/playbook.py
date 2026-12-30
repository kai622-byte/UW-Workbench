"""Read the playbook flags, confirm one or dismiss it with a reason."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.guide import flags, spotting
from app.models import SpottedFlag, User
from app.routers.common import check_allowed, get_submission_or_404, no_store
from app.workflow import playbook as actions

router = APIRouter(tags=["playbook"], dependencies=[Depends(no_store)])

Reader = Annotated[User, Depends(require(Permission.SUBMISSION_READ))]
Reviewer = Annotated[User, Depends(require(Permission.FACT_REVIEW))]

FLAGS = "/submissions/{submission_id}/flags"


class DismissIn(BaseModel):
    reason: str = Field(min_length=1, max_length=2000, pattern=r"\S")


@router.get(FLAGS)
def list_flags(db: DbSession, user: Reader, submission_id: uuid.UUID) -> flags.FlagsOut:
    """The flags spotted on the submission, those of the current reading first."""
    return flags.flags_out(db, user, get_submission_or_404(db, user, submission_id))


def _flag(db: DbSession, user: User, submission_id: uuid.UUID, flag_id: uuid.UUID) -> SpottedFlag:
    found = db.scalar(
        select(SpottedFlag).where(
            SpottedFlag.id == flag_id,
            SpottedFlag.submission_id == submission_id,
            SpottedFlag.organisation_id == user.organisation_id,
        )
    )
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such flag")
    return found


@router.post(FLAGS + "/{flag_id}/confirm")
def confirm_flag(
    db: DbSession, user: Reviewer, submission_id: uuid.UUID, flag_id: uuid.UUID
) -> flags.FlagsOut:
    """Confirm a flag the model spotted; the score is worked out again."""
    submission = get_submission_or_404(db, user, submission_id)
    check_allowed(submission, user, actions.CONFIRM_FLAG)
    try:
        spotting.decide(db, user, _flag(db, user, submission_id, flag_id), confirm=True)
    except spotting.NotDecidable as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    db.commit()
    return flags.flags_out(db, user, submission)


@router.post(FLAGS + "/{flag_id}/dismiss")
def dismiss_flag(
    db: DbSession, user: Reviewer, submission_id: uuid.UUID, flag_id: uuid.UUID, body: DismissIn
) -> flags.FlagsOut:
    """Dismiss a flag the model spotted, with a reason: it moves nothing."""
    submission = get_submission_or_404(db, user, submission_id)
    check_allowed(submission, user, actions.DISMISS_FLAG)
    try:
        spotting.decide(
            db, user, _flag(db, user, submission_id, flag_id), confirm=False, reason=body.reason
        )
    except spotting.NotDecidable as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    db.commit()
    return flags.flags_out(db, user, submission)
