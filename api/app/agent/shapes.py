"""The underwriter agent topic as the API gives it (docs/screens.md section 12): for each
agent the lines call for, its runs, latest first, with their steps, versions, cost and
findings. A finding is worded by code from its sides; the agent's sentence is given
apart, for the screen to show as written by a model."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent import checks, kinds, steps
from app.enums import AgentKind, AgentRunStatus, Evidence, FeedbackSubject, Verdict
from app.models import (
    AgentDefinition,
    AgentFinding,
    AgentRun,
    ConfigVersion,
    Feedback,
    OutsideDataResult,
    OutsideFinding,
    Submission,
    User,
)
from app.outside import web
from app.people import user_summary
from app.schemas import UserSummary


class SideOut(BaseModel):
    label: str
    value: Any
    source: dict[str, Any]
    source_words: str
    evidence: Evidence
    why: str | None = None


class AgentFindingOut(BaseModel):
    id: uuid.UUID
    kind: str
    line: str | None
    field: str | None
    sides: list[SideOut]
    worded: str  # by code, from the sides
    statement: str  # the model's sentence
    evidence: Evidence
    as_reported: bool  # a premium, shown "as the submission reports it"
    hidden: bool
    hidden_reason: str | None
    hidden_by: UserSummary | None
    is_current: bool
    stale_since: datetime | None
    my_feedback: Verdict | None
    created_at: datetime


class WebFindingOut(BaseModel):
    id: uuid.UUID
    url: str | None
    title: str | None
    quote: str | None
    statement: str
    matched_name: str | None
    matched_is_insured: bool
    evidence: str | None
    why: str | None
    hidden: bool
    hidden_reason: str | None


class WebAnswerOut(BaseModel):
    outcome: str  # nothing_found, not_reached
    question: str
    words: str
    statement: str | None = None


class RunOut(BaseModel):
    id: uuid.UUID
    agent: AgentKind
    status: AgentRunStatus
    steps: dict[str, Any]
    requested_by: UserSummary | None
    requested_at: datetime
    finished_at: datetime | None
    seconds: int | None
    run_cap: Decimal
    list_cost: Decimal | None  # unknown until the platform reports it, never zero
    failure: str | None
    skill_files_version: int | None
    definition: dict[str, Any] | None
    is_current: bool
    needs_review: bool
    can_stop: bool
    findings: list[AgentFindingOut]
    web_findings: list[WebFindingOut]
    web_answers: list[WebAnswerOut]
    searches: int


class AgentSectionOut(BaseModel):
    agent: AgentKind
    label: str
    lines: list[str]
    runs: list[RunOut]


class AgentViewOut(BaseModel):
    submission_version: int
    agents: list[AgentSectionOut]
    has_runs: bool
    not_available_steps: list[int]
    not_started: list[dict[str, str]] = []  # after a press: who did not start, and why


def source_words(source: dict[str, Any]) -> str:
    """Where a side's value comes from, worded by code."""
    kind = source.get("kind")
    if kind == "page":
        name = (
            "the broker's email"
            if source.get("email")
            else source.get("document_name") or source.get("document")
        )
        return f"{name}, page {source.get('page')}"
    if kind == "fact":
        return f"the workbench's value ({source.get('label')}, {source.get('status', 'proposed')})"
    if kind == "earlier":
        return f"the earlier submission ({source.get('label')})"
    if kind in ("outside", "web"):
        synthetic = " (synthetic)" if source.get("synthetic") else ""
        return f"{source.get('source') or 'an outside source'}{synthetic}"
    if kind == "grade":
        synthetic = " (synthetic)" if source.get("synthetic") else ""
        return f"the grade as held from {source.get('source')}{synthetic}"
    if kind == "loss":
        return f"the loss history ({source.get('label')})"
    return "no source named"


def _shown(value: Any) -> str:
    return "unknown" if value is None or value == "" else str(value)


def worded(sides: list[dict[str, Any]], as_reported: bool) -> str:
    said = "; ".join(
        f"{side.get('label')}: {_shown(side.get('value'))}"
        f" ({source_words(side.get('source') or {})})"
        for side in sides
    )
    return said + (" (premiums as the submission reports them)" if as_reported else "")


def finding_out(
    finding: AgentFinding,
    mine: dict[uuid.UUID, Verdict],
    people: dict[uuid.UUID, UserSummary | None],
) -> AgentFindingOut:
    sides = [
        checks.Side(
            label=s.get("label", ""),
            value=s.get("value"),
            source=s.get("source") or {},
            evidence=Evidence(s.get("evidence", Evidence.UNEVIDENCED)),
            why=s.get("why"),
        )
        for s in finding.sides
    ]
    as_reported = checks.is_premium_finding(finding.field, sides)
    return AgentFindingOut(
        id=finding.id,
        kind=str(finding.kind),
        line=None if finding.line is None else str(finding.line),
        field=finding.field,
        sides=[
            SideOut(
                label=s.label,
                value=s.value,
                source={k: v for k, v in s.source.items() if k != "record_id"} | _link(s.source),
                source_words=source_words(s.source),
                evidence=s.evidence,
                why=s.why,
            )
            for s in sides
        ],
        worded=worded(finding.sides, as_reported),
        statement=finding.statement,
        evidence=finding.evidence,
        as_reported=as_reported,
        hidden=finding.hidden,
        hidden_reason=finding.hidden_reason,
        hidden_by=people.get(finding.hidden_by_user_id) if finding.hidden_by_user_id else None,
        is_current=finding.is_current,
        stale_since=finding.stale_since,
        my_feedback=mine.get(finding.id),
        created_at=finding.created_at,
    )


def _link(source: dict[str, Any]) -> dict[str, Any]:
    """Where a side leads on screen: a document's page, or the topic that holds it."""
    kind = source.get("kind")
    if kind == "page" and source.get("document_id"):
        return {"link": {"document_id": source["document_id"], "page": source.get("page")}}
    if kind == "fact":
        if source.get("document_id"):
            # The page the fact was read from; a fact a person entered has none.
            return {"link": {"document_id": source["document_id"], "page": source.get("page")}}
        return {"link": {"topic": "overview"}}
    if kind in ("outside", "web"):
        return {"link": {"topic": "findings"}}
    if kind == "grade":
        return {"link": {"topic": "grades"}}
    if kind == "loss":
        return {"link": {"topic": "loss_runs"}}
    if kind == "earlier":
        return {"link": {"topic": "clearance"}}
    return {}


def _web_out(finding: OutsideFinding) -> WebFindingOut:
    details = finding.details or {}
    return WebFindingOut(
        id=finding.id,
        url=details.get("url"),
        title=details.get("title"),
        quote=details.get("quote"),
        statement=finding.summary,
        matched_name=finding.matched_name,
        matched_is_insured=finding.matched_is_insured,
        evidence=details.get("evidence"),
        why=details.get("why"),
        hidden=finding.hidden,
        hidden_reason=finding.hidden_reason,
    )


def _answer_words(answer: dict[str, Any]) -> str:
    if answer.get("outcome") == web.NOTHING_FOUND:
        searched = ", ".join(
            q if q.startswith(('"', "“")) else f"“{q}”" for q in answer.get("searched", [])
        )
        return f"Nothing found for this insured ({answer.get('question')}); searched {searched}"
    return (
        f"Not reached: {answer.get('url') or 'the source'} ({answer.get('error') or 'no answer'})"
    )


def view(db: Session, user: User, submission: Submission) -> AgentViewOut:
    runs = list(
        db.scalars(
            select(AgentRun)
            .where(
                AgentRun.submission_id == submission.id,
                AgentRun.organisation_id == submission.organisation_id,
            )
            .order_by(AgentRun.requested_at.desc())
        )
    )
    run_ids = [r.id for r in runs]
    found = (
        list(
            db.scalars(
                select(AgentFinding)
                .where(AgentFinding.run_id.in_(run_ids))
                .order_by(AgentFinding.created_at, AgentFinding.id)
            )
        )
        if run_ids
        else []
    )
    mine = (
        {
            f.subject_id: f.verdict
            for f in db.scalars(
                select(Feedback).where(
                    Feedback.user_id == user.id,
                    Feedback.subject_type == FeedbackSubject.AGENT_FINDING,
                    Feedback.subject_id.in_([f.id for f in found]),
                )
            )
        }
        if found
        else {}
    )
    org = submission.organisation_id
    people_ids = {r.requested_by_user_id for r in runs} | {
        f.hidden_by_user_id for f in found if f.hidden_by_user_id
    }
    people = {pid: user_summary(db, pid, org) for pid in people_ids}
    # A run's findings stop being current only when a later run of the same agent
    # finished (A16, amendment point 2).
    current_runs = {
        run.id
        for run in runs
        if (not run.input_digest or run.accepted_at)
        and not any(
            (not other.input_digest or other.accepted_at)
            and other.agent == run.agent
            and other.requested_at > run.requested_at
            and other.status == AgentRunStatus.FINISHED
            for other in runs
        )
    }
    sections: dict[AgentKind, AgentSectionOut] = {}
    for kind in kinds.agents_for(submission.lines):
        sections[kind] = AgentSectionOut(
            agent=kind,
            label=kinds.WORDS[kind].capitalize(),
            lines=[str(line) for line in kinds.lines_for(kind, submission.lines)],
            runs=[],
        )
    for run in runs:
        section = sections.get(run.agent)
        if section is None:  # a line since dropped: its runs still show
            section = sections[run.agent] = AgentSectionOut(
                agent=run.agent, label=kinds.WORDS[run.agent].capitalize(), lines=[], runs=[]
            )
        section.runs.append(_run_out(db, run, found, mine, people, run.id in current_runs))
    return AgentViewOut(
        submission_version=submission.version,
        agents=list(sections.values()),
        has_runs=bool(runs),
        not_available_steps=list(steps.NOT_AVAILABLE),
    )


def _own(record: Any, organisation_id: uuid.UUID) -> Any:
    """The record if it is the organisation's, else None: never another's."""
    return record if record is not None and record.organisation_id == organisation_id else None


def _run_out(
    db: Session,
    run: AgentRun,
    found: list[AgentFinding],
    mine: dict[uuid.UUID, Verdict],
    people: dict[uuid.UUID, UserSummary | None],
    is_current: bool,
) -> RunOut:
    org = run.organisation_id
    # Each record the run points to, inside the run's organisation only.
    version = _own(db.get(ConfigVersion, run.skill_version_id), org)
    definition = (
        _own(db.get(AgentDefinition, run.definition_id), org) if run.definition_id else None
    )
    web_findings: list[OutsideFinding] = []
    answers: list[dict[str, Any]] = []
    searches = 0
    result = (
        _own(db.get(OutsideDataResult, run.web_result_id), org)
        if run.web_result_id is not None
        else None
    )
    if result is not None and result.submission_id == run.submission_id:
        web_findings = list(
            db.scalars(
                select(OutsideFinding)
                .where(
                    OutsideFinding.organisation_id == org,
                    OutsideFinding.result_id == result.id,
                )
                .order_by(OutsideFinding.id)
            )
        )
        payload = (result.payload if result else None) or {}
        answers = list(payload.get("answers", []))
        searches = len(payload.get("searches", []))
    ended = run.finished_at
    mine_findings = [f for f in found if f.run_id == run.id]
    return RunOut(
        id=run.id,
        agent=run.agent,
        status=run.status,
        steps=run.steps or {},
        requested_by=people.get(run.requested_by_user_id),
        requested_at=run.requested_at,
        finished_at=ended,
        seconds=None if ended is None else int((ended - run.requested_at).total_seconds()),
        run_cap=run.run_cap,
        list_cost=run.list_cost,
        failure=run.failure,
        skill_files_version=None if version is None else version.number,
        definition=None
        if definition is None
        else {
            "version": definition.definition_version,
            "model": definition.model,
            "effort": definition.effort,
            "web": definition.web_enabled,
            "platform_version": definition.remote_agent_version,
        },
        is_current=is_current,
        needs_review=bool(
            run.input_digest and run.status == AgentRunStatus.FINISHED and not run.accepted_at
        ),
        can_stop=bool(run.input_digest and run.status == AgentRunStatus.WORKING),
        findings=[finding_out(f, mine, people) for f in mine_findings],
        web_findings=[_web_out(f) for f in web_findings],
        web_answers=[
            WebAnswerOut(
                outcome=a.get("outcome", ""),
                question=a.get("question", ""),
                words=_answer_words(a),
                statement=a.get("statement"),
            )
            for a in answers
        ],
        searches=searches,
    )
