"""Risk analysis (contract section 3, `m2d-risk`): the loss runs and their claims, the
findings and what is missing, waiting on the broker, and outside data."""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import llm, workflow
from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.enums import FeedbackSubject, OutsideSource
from app.models import Feedback, Loss, Submission, SubmissionSummary, User
from app.outside import sources
from app.risk import claims as claim_actions
from app.risk import findings as risk_findings
from app.risk import outside, waiting
from app.risk import summary as summaries
from app.risk.grid import loss_grid
from app.risk.schemas import (
    ClaimIn,
    ClaimOut,
    ClaimSourceOut,
    ExcludeIn,
    FindingsOut,
    FindingWithFeedbackOut,
    FiredRuleOut,
    HideIn,
    LossesOut,
    NoteOut,
    RepliedIn,
    SummaryViewOut,
    UnevaluatedOut,
    WaitingIn,
    WorkplaceSafetyOut,
)
from app.routers.submissions import get_submission_or_404, submission_detail
from app.schemas import (
    LossOut,
    OutsideDataResultOut,
    OutsideFindingOut,
    SubmissionDetail,
    SummaryOut,
)
from app.triage.score import current_score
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


def _do(db: Session, user: User, submission_id: uuid.UUID, action: workflow.Action) -> Submission:
    submission = get_submission_or_404(db, user, submission_id)
    reason = workflow.ensure_allowed(submission, user, action)
    if reason is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, reason)
    return submission


def _conflict(exc: Exception) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, str(exc))


# -- loss runs ---------------------------------------------------------------------------


def losses_out(
    db: Session,
    submission: Submission,
    q: str | None = None,
    sort: str = "date_of_loss",
    order: str = "desc",
    page: int = 1,
    page_size: int = 50,
) -> LossesOut:
    grid = loss_grid(submission)
    found = claim_actions.rows(db, submission)
    matched = claim_actions.search_and_sort(found, q, sort, order != "asc")
    shown = matched[(page - 1) * page_size : page * page_size]
    return LossesOut(
        effective_date=submission.effective_date,
        grid=grid.out if grid else None,
        totals=grid.totals if grid else {},
        unplaced=len(grid.unplaced) if grid else 0,
        outside_years=len(grid.outside) if grid else 0,
        excluded=sum(1 for r in found if r.claim.excluded),
        claims=[
            ClaimOut(
                **LossOut.model_validate(r.claim).model_dump(),
                source=ClaimSourceOut(**vars(r.source)),
                excluded_by=r.excluded_by,
                excluded_at=r.claim.excluded_at,
                proposed=r.proposed,
            )
            for r in shown
        ],
        total=len(found),
        matched=len(matched),
        page=page,
        page_size=page_size,
    )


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
    return losses_out(db, submission, q, sort, order, page, page_size)


def _claim(db: Session, submission: Submission, loss_id: uuid.UUID) -> Loss:
    claim = db.scalar(
        select(Loss).where(
            Loss.id == loss_id,
            Loss.submission_id == submission.id,
            Loss.organisation_id == submission.organisation_id,
        )
    )
    if claim is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Claim not found")
    return claim


@router.post(f"{SUBMISSION}/claims/{{loss_id}}/exclude")
def exclude_claim(
    db: DbSession, user: Reviewer, submission_id: uuid.UUID, loss_id: uuid.UUID, body: ExcludeIn
) -> LossesOut:
    """Exclude a claim from the loss history, or include it again, with a reason."""
    submission = _do(db, user, submission_id, actions.EXCLUDE_CLAIM)
    claim = _claim(db, submission, loss_id)
    try:
        claim_actions.set_excluded(db, submission, claim, user, body.excluded, body.reason)
    except claim_actions.Refused as exc:
        raise _conflict(exc) from None
    db.flush()
    summaries.mark_if_changed(db, submission)
    return losses_out(db, submission)


@router.post(f"{SUBMISSION}/claims")
def add_claim(db: DbSession, user: Reviewer, submission_id: uuid.UUID, body: ClaimIn) -> LossesOut:
    """Add a claim by hand. Each value is a fact naming the person."""
    submission = _do(db, user, submission_id, actions.ADD_CLAIM)
    values = body.model_dump(exclude_none=True)
    try:
        claim_actions.add_claim(db, submission, user, values)
    except claim_actions.Refused as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    db.flush()
    db.expire(submission, ["losses"])
    summaries.mark_if_changed(db, submission)
    return losses_out(db, submission)


# -- findings ----------------------------------------------------------------------------


@router.get(f"{SUBMISSION}/findings")
def findings(db: DbSession, user: Reader, submission_id: uuid.UUID) -> FindingsOut:
    """What the appetite rules found, the notes that need a person, what is missing and
    which documents have not arrived."""
    submission = get_submission_or_404(db, user, submission_id)
    score = current_score(db, submission)
    found = risk_findings.findings(db, submission, score, loss_grid(submission))
    labels = {
        m["field"]: m["label"] for m in ((score.factors or {}) if score else {}).get("missing", [])
    }
    return FindingsOut(
        triaged=found.triaged,
        state=found.state,
        appetite_version=found.appetite_version,
        rules=[FiredRuleOut.model_validate(r) for r in found.rules],
        comments=[FiredRuleOut.model_validate(r) for r in found.comments],
        unevaluated=[
            UnevaluatedOut(
                **u, missing_labels=[labels.get(k, k) for k in u.get("missing_fields", [])]
            )
            for u in found.unevaluated
        ],
        notes=[NoteOut.model_validate(n) for n in found.notes],
        missing=found.missing,
        documents=found.documents,
        proposed_total=found.proposed_total,
        needs_attention=found.needs_attention,
    )


# -- waiting on the broker ---------------------------------------------------------------


@router.post(f"{SUBMISSION}/waiting")
def mark_waiting(
    db: DbSession, user: Noter, submission_id: uuid.UUID, body: WaitingIn
) -> SubmissionDetail:
    """Mark the submission as waiting on the broker, saying what was asked for."""
    submission = _do(db, user, submission_id, actions.MARK_WAITING)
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
    submission = _do(db, user, submission_id, actions.MARK_REPLIED)
    try:
        waiting.mark_replied(db, submission, user, body.note)
    except waiting.Refused as exc:
        raise _conflict(exc) from None
    db.flush()
    return submission_detail(db, user, submission)


# -- outside data ------------------------------------------------------------------------


def workplace_safety_out(db: Session, user: User, submission: Submission) -> WorkplaceSafetyOut:
    source = sources()[OutsideSource.WORKPLACE_SAFETY]
    result = outside.latest(db, submission, OutsideSource.WORKPLACE_SAFETY)
    if result is None:
        return WorkplaceSafetyOut(source_name=source.name, synthetic=source.synthetic, result=None)
    found = outside.results_findings(db, result)
    mine = {
        f.subject_id: f.verdict
        for f in db.scalars(
            select(Feedback).where(
                Feedback.organisation_id == user.organisation_id,
                Feedback.user_id == user.id,
                Feedback.subject_type == FeedbackSubject.FINDING,
                Feedback.subject_id.in_([f.id for f in found]),
            )
        )
    }
    people = {
        u.id: u.name
        for u in db.scalars(
            select(User).where(
                User.organisation_id == user.organisation_id,
                User.id.in_(
                    {f.hidden_by_user_id for f in found if f.hidden_by_user_id}
                    | ({result.requested_by_user_id} if result.requested_by_user_id else set())
                ),
            )
        )
    }
    return WorkplaceSafetyOut(
        source_name=source.name,
        synthetic=result.synthetic,
        result=OutsideDataResultOut.model_validate(result),
        findings=[
            FindingWithFeedbackOut(
                **OutsideFindingOut.model_validate(f).model_dump(),
                my_feedback=mine.get(f.id),
                hidden_by=people.get(f.hidden_by_user_id) if f.hidden_by_user_id else None,
            )
            for f in found
        ],
        requested_by=people.get(result.requested_by_user_id)
        if result.requested_by_user_id
        else None,
        fetches=outside.fetch_count(db, submission, OutsideSource.WORKPLACE_SAFETY),
    )


@router.get(f"{SUBMISSION}/outside/workplace-safety")
def workplace_safety(db: DbSession, user: Reader, submission_id: uuid.UUID) -> WorkplaceSafetyOut:
    """The latest workplace safety answer for the insured, with its findings."""
    submission = get_submission_or_404(db, user, submission_id)
    return workplace_safety_out(db, user, submission)


@router.post(f"{SUBMISSION}/outside/workplace-safety")
def request_workplace_safety(
    db: DbSession, user: Requester, submission_id: uuid.UUID
) -> WorkplaceSafetyOut:
    """Ask the workplace safety source about the insured, or ask again."""
    submission = _do(db, user, submission_id, actions.REQUEST_OUTSIDE_DATA)
    try:
        outside.request(db, submission, user, OutsideSource.WORKPLACE_SAFETY)
    except outside.Refused as exc:
        raise _conflict(exc) from None
    db.flush()
    summaries.mark_if_changed(db, submission)
    return workplace_safety_out(db, user, submission)


@router.post(f"{SUBMISSION}/outside/findings/{{finding_id}}/hide")
def hide_finding(
    db: DbSession, user: Requester, submission_id: uuid.UUID, finding_id: uuid.UUID, body: HideIn
) -> WorkplaceSafetyOut:
    """Hide a finding that is not about this insured, or show it again, with a reason."""
    submission = _do(db, user, submission_id, actions.HIDE_FINDING)
    finding = outside.finding_of(db, submission, finding_id)
    if finding is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Finding not found")
    try:
        outside.set_hidden(db, submission, finding, user, body.hidden, body.reason)
    except outside.Refused as exc:
        raise _conflict(exc) from None
    db.flush()
    summaries.mark_if_changed(db, submission)
    return workplace_safety_out(db, user, submission)


# -- the summary -------------------------------------------------------------------------


def summary_out(db: Session, user: User, submission: Submission) -> SummaryViewOut:
    configured = llm.status() != "not_configured"
    found = summaries.current(db, submission)
    if found is None:
        return SummaryViewOut(model_configured=configured)
    mine = db.scalar(
        select(Feedback.verdict).where(
            Feedback.organisation_id == user.organisation_id,
            Feedback.user_id == user.id,
            Feedback.subject_type == FeedbackSubject.SUMMARY,
            Feedback.subject_id == found.id,
        )
    )
    who = (
        db.scalar(
            select(User.name).where(
                User.id == found.requested_by_user_id,
                User.organisation_id == user.organisation_id,
            )
        )
        if found.requested_by_user_id
        else None
    )
    earlier = len(
        db.scalars(
            select(SubmissionSummary.id).where(
                SubmissionSummary.organisation_id == user.organisation_id,
                SubmissionSummary.submission_id == submission.id,
                SubmissionSummary.is_current.is_(False),
            )
        ).all()
    )
    return SummaryViewOut(
        model_configured=configured,
        summary=SummaryOut.model_validate(found),
        requested_by=who,
        my_feedback=mine,
        earlier=earlier,
    )


@router.get(f"{SUBMISSION}/summary")
def summary(db: DbSession, user: Reader, submission_id: uuid.UUID) -> SummaryViewOut:
    """The current summary written by a model, with what each sentence cites."""
    submission = get_submission_or_404(db, user, submission_id)
    # A source it cites may have changed in a way no fact records (a re-score): look.
    summaries.mark_if_changed(db, submission)
    return summary_out(db, user, submission)


@router.post(f"{SUBMISSION}/summary")
def write_summary(db: DbSession, user: Writer, submission_id: uuid.UUID) -> SummaryViewOut:
    """Have the summary written again from the submission as it stands."""
    submission = _do(db, user, submission_id, actions.WRITE_SUMMARY)
    try:
        summaries.write(db, submission, user)
    except llm.ModelUnavailable as exc:
        raise _conflict(exc) from None
    except (llm.ModelError, summaries.NothingKept) as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from None
    db.flush()
    return summary_out(db, user, submission)
