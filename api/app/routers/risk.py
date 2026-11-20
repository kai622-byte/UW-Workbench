"""Risk analysis (contract section 3, `m2d-risk`): the loss runs and their claims, the
findings and what is missing, waiting on the broker, and outside data."""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app import llm
from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.enums import OutsideSource
from app.models import User
from app.risk import claims as claim_actions
from app.risk import outside, shapes, waiting
from app.risk import summary as summaries
from app.risk.schemas import (
    ClaimIn,
    ExcludeIn,
    FindingsOut,
    HideIn,
    LossesOut,
    RepliedIn,
    SummaryViewOut,
    WaitingIn,
    WorkplaceSafetyOut,
)
from app.routers.common import conflict, get_submission_or_404, submission_for
from app.routers.submissions import submission_detail
from app.schemas import SubmissionDetail
from app.workflow import risk as actions

router = APIRouter(tags=["risk"])

Reader = Annotated[User, Depends(require(Permission.SUBMISSION_READ))]
Noter = Annotated[User, Depends(require(Permission.SUBMISSION_NOTE))]
Reviewer = Annotated[User, Depends(require(Permission.FACT_REVIEW))]
Requester = Annotated[User, Depends(require(Permission.OUTSIDE_DATA_REQUEST))]
Writer = Annotated[User, Depends(require(Permission.SUMMARY_WRITE))]

SUBMISSION = "/submissions/{submission_id}"
ClaimSort = Literal[
    "claim_number", "line", "date_of_loss", "status", "paid", "reserved", "incurred",
    "source", "description",
]  # fmt: skip


# -- loss runs ---------------------------------------------------------------------------


@router.get(f"{SUBMISSION}/losses")
def losses(
    db: DbSession,
    user: Reader,
    submission_id: uuid.UUID,
    q: str | None = None,
    sort: ClaimSort = "date_of_loss",
    order: Literal["asc", "desc"] = "desc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=500)] = 50,
) -> LossesOut:
    """The loss grid by line and policy year, and one page of the claims with their
    sources."""
    submission = get_submission_or_404(db, user, submission_id)
    return shapes.losses_out(db, submission, q, sort, order, page, page_size)


@router.post(f"{SUBMISSION}/claims/{{loss_id}}/exclude")
def exclude_claim(
    db: DbSession, user: Reviewer, submission_id: uuid.UUID, loss_id: uuid.UUID, body: ExcludeIn
) -> LossesOut:
    """Exclude a claim from the loss history, or include it again, with a reason."""
    submission = submission_for(db, user, submission_id, actions.EXCLUDE_CLAIM)
    claim = claim_actions.claim_of(db, submission, loss_id)
    if claim is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Claim not found")
    try:
        claim_actions.set_excluded(db, submission, claim, user, body.excluded, body.reason)
    except claim_actions.Refused as exc:
        raise conflict(exc) from None
    db.flush()
    summaries.mark_if_changed(db, submission)
    return shapes.losses_out(db, submission)


@router.post(f"{SUBMISSION}/claims")
def add_claim(db: DbSession, user: Reviewer, submission_id: uuid.UUID, body: ClaimIn) -> LossesOut:
    """Add a claim by hand. Each value is a fact naming the person."""
    submission = submission_for(db, user, submission_id, actions.ADD_CLAIM)
    values = body.model_dump(exclude_none=True)
    try:
        claim_actions.add_claim(db, submission, user, values)
    except claim_actions.Refused as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    db.flush()
    db.expire(submission, ["losses"])
    summaries.mark_if_changed(db, submission)
    return shapes.losses_out(db, submission)


# -- findings ----------------------------------------------------------------------------


@router.get(f"{SUBMISSION}/findings")
def findings(db: DbSession, user: Reader, submission_id: uuid.UUID) -> FindingsOut:
    """What the appetite rules found, the notes that need a person, what is missing and
    which documents have not arrived."""
    submission = get_submission_or_404(db, user, submission_id)
    return shapes.findings_out(db, submission)


# -- waiting on the broker ---------------------------------------------------------------


@router.post(f"{SUBMISSION}/waiting")
def mark_waiting(
    db: DbSession, user: Noter, submission_id: uuid.UUID, body: WaitingIn
) -> SubmissionDetail:
    """Mark the submission as waiting on the broker, saying what was asked for."""
    submission = submission_for(db, user, submission_id, actions.MARK_WAITING)
    try:
        waiting.mark_waiting(db, submission, user, body.reason)
    except waiting.Refused as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    db.flush()
    return submission_detail(db, user, submission)


@router.post(f"{SUBMISSION}/replied")
def mark_replied(
    db: DbSession, user: Noter, submission_id: uuid.UUID, body: RepliedIn
) -> SubmissionDetail:
    """The broker replied: the submission is no longer waiting."""
    submission = submission_for(db, user, submission_id, actions.MARK_REPLIED)
    try:
        waiting.mark_replied(db, submission, user, body.note)
    except waiting.Refused as exc:
        raise conflict(exc) from None
    db.flush()
    return submission_detail(db, user, submission)


# -- outside data ------------------------------------------------------------------------


@router.get(f"{SUBMISSION}/outside/workplace-safety")
def workplace_safety(db: DbSession, user: Reader, submission_id: uuid.UUID) -> WorkplaceSafetyOut:
    """The latest workplace safety answer for the insured, with its findings."""
    submission = get_submission_or_404(db, user, submission_id)
    return shapes.workplace_safety_out(db, user, submission)


@router.post(f"{SUBMISSION}/outside/workplace-safety")
def request_workplace_safety(
    db: DbSession, user: Requester, submission_id: uuid.UUID
) -> WorkplaceSafetyOut:
    """Ask the workplace safety source about the insured, or ask again."""
    submission = submission_for(db, user, submission_id, actions.REQUEST_OUTSIDE_DATA)
    try:
        outside.request(db, submission, user, OutsideSource.WORKPLACE_SAFETY)
    except outside.Refused as exc:
        raise conflict(exc) from None
    db.flush()
    summaries.mark_if_changed(db, submission)
    return shapes.workplace_safety_out(db, user, submission)


@router.post(f"{SUBMISSION}/outside/findings/{{finding_id}}/hide")
def hide_finding(
    db: DbSession, user: Requester, submission_id: uuid.UUID, finding_id: uuid.UUID, body: HideIn
) -> WorkplaceSafetyOut:
    """Hide a finding that is not about this insured, or show it again, with a reason."""
    submission = submission_for(db, user, submission_id, actions.HIDE_FINDING)
    finding = outside.finding_of(db, submission, finding_id)
    if finding is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Finding not found")
    try:
        outside.set_hidden(db, submission, finding, user, body.hidden, body.reason)
    except outside.Refused as exc:
        raise conflict(exc) from None
    db.flush()
    summaries.mark_if_changed(db, submission)
    return shapes.workplace_safety_out(db, user, submission)


# -- the summary -------------------------------------------------------------------------


@router.get(f"{SUBMISSION}/summary")
def summary(db: DbSession, user: Reader, submission_id: uuid.UUID) -> SummaryViewOut:
    """The current summary written by a model, with what each sentence cites."""
    submission = get_submission_or_404(db, user, submission_id)
    # A source it cites may have changed in a way no fact records (a re-score): look.
    summaries.mark_if_changed(db, submission)
    return shapes.summary_out(db, user, submission)


@router.post(f"{SUBMISSION}/summary")
def write_summary(db: DbSession, user: Writer, submission_id: uuid.UUID) -> SummaryViewOut:
    """Have the summary written again from the submission as it stands."""
    submission = submission_for(db, user, submission_id, actions.WRITE_SUMMARY)
    try:
        summaries.write(db, submission, user)
    except llm.ModelUnavailable as exc:
        raise conflict(exc) from None
    except (llm.ModelError, summaries.NothingKept) as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from None
    db.flush()
    return shapes.summary_out(db, user, submission)
