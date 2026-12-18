"""The underwriter agent topic's routes (depth contract 17): read the
runs and findings, start a run, hide or show a finding of the agent's."""

from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from app.agent import findings, shapes, work
from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.enums import AgentKind
from app.models import User
from app.risk.schemas import HideIn
from app.routers.common import conflict, get_submission_or_404, submission_for
from app.workflow import agent as actions

router = APIRouter(tags=["agent"])

SUBMISSION = "/submissions/{submission_id}"

Reader = Annotated[User, Depends(require(Permission.SUBMISSION_READ))]
Runner = Annotated[User, Depends(require(Permission.AGENT_RUN))]


class RunIn(BaseModel):
    agent: AgentKind | None = None  # None: every agent the lines call for


@router.get(f"{SUBMISSION}/agent")
def agent_view(db: DbSession, user: Reader, submission_id: uuid.UUID) -> shapes.AgentViewOut:
    """Each agent the lines call for, with its runs (latest first), their steps and their
    findings."""
    submission = get_submission_or_404(db, user, submission_id)
    # A run a stopped worker left working is failed here too, so the topic that polls it
    # is never left waiting on it (amendment point 4).
    work.reap(db, submission.organisation_id)
    return shapes.view(db, user, submission)


@router.get(f"{SUBMISSION}/agent/review-scope")
def review_scope(db: DbSession, user: Runner, submission_id: uuid.UUID) -> dict[str, Any]:
    submission = submission_for(db, user, submission_id, actions.RUN_AGENT)
    try:
        return work.requested_scope(db, submission, user)
    except work.Refused as exc:
        raise conflict(exc) from None


@router.post(f"{SUBMISSION}/agent/runs", status_code=status.HTTP_202_ACCEPTED)
def run_agent(
    db: DbSession,
    user: Runner,
    submission_id: uuid.UUID,
    body: RunIn,
    scheduler: work.AgentScheduler,
) -> shapes.AgentViewOut:
    """Start each agent the lines call for that is not already working, or the one named.
    The runs are committed, then worked after the response."""
    submission = submission_for(db, user, submission_id, actions.RUN_AGENT)
    try:
        started = work.start(db, submission, user, body.agent)
    except work.Refused as exc:
        db.commit()  # a run left working that was failed on the way stays failed
        raise conflict(exc) from None
    db.commit()
    # The answer is made before the work is scheduled: work scheduled for a response that
    # then fails is never run, and its runs would wait for the reaper.
    shown = shapes.view(db, user, submission)
    shown.not_started = [{"agent": str(kind), "reason": words} for kind, words in started.refused]
    scheduler.run([run.id for run in started.runs])
    return shown


class ReviewIn(BaseModel):
    decision: Literal["accept", "cancel"]


@router.post(f"{SUBMISSION}/agent/runs/{{run_id}}/review")
def review_run(
    db: DbSession, user: Runner, submission_id: uuid.UUID, run_id: uuid.UUID, body: ReviewIn
) -> shapes.AgentViewOut:
    submission = submission_for(db, user, submission_id, actions.RUN_AGENT)
    try:
        work.review_result(db, submission, user, run_id, cancel=body.decision == "cancel")
    except work.Refused as exc:
        raise conflict(exc) from None
    return shapes.view(db, user, submission)


@router.post(f"{SUBMISSION}/agent/findings/{{finding_id}}/hide")
def hide_agent_finding(
    db: DbSession, user: Runner, submission_id: uuid.UUID, finding_id: uuid.UUID, body: HideIn
) -> shapes.AgentViewOut:
    """Hide a finding of the agent's with a reason, or show it again."""
    submission = submission_for(db, user, submission_id, actions.HIDE_AGENT_FINDING)
    finding = findings.finding_of(db, submission, finding_id)
    if finding is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Finding not found")
    try:
        findings.set_hidden(db, submission, finding, user, body.hidden, body.reason)
    except findings.Refused as exc:
        raise conflict(exc) from None
    db.flush()
    return shapes.view(db, user, submission)
