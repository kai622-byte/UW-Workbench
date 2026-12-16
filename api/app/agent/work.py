"""A run is background work (depth contract 17, A2, A11).

The endpoint starts each agent the lines call for that is not already working, or the
one agent named, and refuses in words when no version of the skill files is approved,
when no model is configured, when that agent is already working, or when the submission
has no line of that agent's kind. It commits the run (`working`, tied to the approved
skill files' version and stamped with the cap) and then schedules the work, on threads
of the kind `agent`. The work holds no database session while the platform is awaited:
each tool call opens one, runs, commits and closes.

Successful runs retain their tool evidence. Failed stateless runs keep only a status receipt.
A run has ten minutes (amendment points 4 and 18). A `working` run
started more than fifteen minutes ago was left by a stopped workbench and is marked
failed, at start-up and whenever a run is asked for. It is not resumed; nothing retries
by itself.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Any

from fastapi import BackgroundTasks, Depends
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import activity, llm
from app.agent import findings, foundry, kinds, review, steps, tools
from app.agent import settings as agent_settings
from app.agent.definition import Definition, definition_for
from app.agent.ledger import Ledger
from app.agent.managed import ManagedRunner
from app.agent.runner import (
    CheckActive,
    Cost,
    Ending,
    Event,
    PageRead,
    Raw,
    Remote,
    Runner,
    RunnerError,
    Search,
    SessionOpened,
    ToolAnswer,
    ToolCall,
)
from app.agent.tools.base import Refused as ToolRefused
from app.agent.tools.base import ToolContext
from app.background import after_response_each
from app.config import get_settings
from app.db import get_sessionmaker
from app.enums import (
    ActorType,
    AgentDefinitionStatus,
    AgentKind,
    AgentRunStatus,
    ConfigKind,
    Evidence,
    VersionStatus,
)
from app.installation.base import Refused as ApprovalRefused
from app.models import (
    AgentDefinition,
    AgentFinding,
    AgentRun,
    ConfigVersion,
    OutsideFinding,
    Submission,
    User,
)
from app.outside import web
from app.storage import get_store
from app.workflow import agent as agent_actions

log = logging.getLogger(__name__)

# Amendment points 4 and 18: a constant in code, not a setting.
RUN_LIMIT = timedelta(minutes=10)
# A run's own work ends it at ten minutes, but a platform call begun before then may
# take up to three more (a minute, tried three times) and its close a little longer: the
# reaper waits five minutes past the limit, so it never fails a run that is ending on its
# own (amendment point 12).
REAP_AFTER = RUN_LIMIT + timedelta(minutes=5)
# A run's record is written once; storage that does not answer is asked again.
STORE_ATTEMPTS = 3
LEFT_WORKING = "The workbench stopped while this run was working. Run it again."
CLOSE_FAILED = "The run could not be closed; its steps and record of events may be lost"
RECORD_NOT_STORED = "Its record of events could not be stored."
LEFT_STAGES = "The submission left triage and review while the run worked"
NO_SKILLS = "No version of the skill files is approved yet"
ALREADY = "{agent} is already working on this submission"
NO_LINE = "The submission has no line {agent} works on"
SYSTEM = "workbench"

Sessions = Callable[[], AbstractContextManager[Session]]


@contextmanager
def new_session() -> Iterator[Session]:
    with get_sessionmaker()() as db:
        yield db


def get_runner() -> Runner:
    """The live implementation, or `ModelUnavailable` saying why there is none. Tests
    install the replay stand-in in its place; nothing else does."""
    settings = get_settings()
    if settings.auth_mode == "databricks":
        from app.databricks.serving import runner
        from app.databricks.workspace import current

        return runner(current())
    if settings.agent_runner == "foundry-gpt":
        return foundry.configured(settings)
    return ManagedRunner(llm.agent_platform())


# -- starting ----------------------------------------------------------------------------------


@dataclass
class Started:
    runs: list[AgentRun] = field(default_factory=list)
    refused: list[tuple[AgentKind, str]] = field(default_factory=list)


def approved_skills(db: Session, organisation_id: uuid.UUID) -> ConfigVersion | None:
    found: ConfigVersion | None = db.scalar(
        select(ConfigVersion).where(
            ConfigVersion.organisation_id == organisation_id,
            ConfigVersion.kind == ConfigKind.SKILL_FILES,
            ConfigVersion.status == VersionStatus.APPROVED,
        )
    )
    return found


def _eligible(
    db: Session, submission: Submission, agent: AgentKind | None
) -> tuple[ConfigVersion, Runner, list[AgentKind], Decimal]:
    version = approved_skills(db, submission.organisation_id)
    if version is None:
        raise Refused(NO_SKILLS)
    try:
        runner = get_runner()
    except llm.ModelUnavailable as exc:
        raise Refused(str(exc)) from None
    if (
        isinstance(runner, foundry.FoundryRunner)
        and runner.file_only
        and (len(submission.lines) != 1 or submission.dropped)
    ):
        raise Refused("File reviews require a single requested line and no dropped lines")
    wanted = [agent] if agent is not None else kinds.agents_for(submission.lines)
    if not wanted:
        raise Refused("The submission has no line an agent works on")
    settings = agent_settings.read(db, submission.organisation_id)
    if isinstance(runner, foundry.FoundryRunner) and settings.web_enabled:
        raise Refused(foundry.WEB_UNSUPPORTED)
    if get_settings().auth_mode in ("databricks", "gateway") and get_settings().installed_org:
        from app.clearance.engine import missing_minimum
        from app.enums import RunStatus
        from app.intake import coverage
        from app.intake.extraction_runs import is_extractable, latest_run

        if not submission.assigned_underwriter_id or missing_minimum(db, submission):
            raise Refused("Assign this file and complete the clearance information first")
        origin = submission.originating_email
        if not origin or not isinstance(origin.get("body"), str):
            raise Refused("Complete the original email reading before requesting a review")
        if not submission.documents or any(
            not coverage.report(doc).complete
            or (
                is_extractable(doc)
                and (
                    not (last := latest_run(doc))
                    or last.status != RunStatus.SUCCEEDED
                    or not last.value_count
                )
            )
            for doc in submission.documents
        ):
            raise Refused("Complete the document reading before requesting a review")
    return version, runner, wanted, settings.run_cap


def requested_scope(db: Session, submission: Submission, user: User) -> dict[str, Any]:
    """An unsigned request for independent approval. Recomputed and verified on actual start."""
    if get_settings().auth_mode not in ("databricks", "gateway"):
        raise Refused("No workspace review integration")
    version, runner, wanted, cap = _eligible(db, submission, None)
    if not isinstance(runner, foundry.FoundryRunner) or not runner.file_only or len(wanted) != 1:
        raise Refused("A single supported file review is required")
    if working(db, submission.id, wanted[0]):
        raise Refused("This review is already running")
    candidate = AgentRun(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        agent=wanted[0],
        run_cap=cap,
        input_digest=review.generation(db, submission, version.id),
    )
    return review.scope(candidate, user, f"{runner.host}/{runner.model}")


def start(
    db: Session, submission: Submission, user: User, agent: AgentKind | None = None
) -> Started:
    """Start each agent the lines call for that is not working (or the one named). Whole
    refusals raise `Refused`; where some can start, the rest are listed with why."""
    reap(db, submission.organisation_id)
    version, runner, wanted, cap = _eligible(db, submission, agent)
    if get_settings().installed_org:
        try:
            review.reserve(db, submission.organisation_id, cap * len(wanted))
        except ApprovalRefused as exc:
            raise Refused(str(exc)) from None
    started = Started()
    for kind in wanted:
        words = kinds.WORDS[kind].capitalize()
        if not kinds.lines_for(kind, submission.lines):
            started.refused.append((kind, NO_LINE.format(agent=kinds.WORDS[kind])))
            continue
        if working(db, submission.id, kind) is not None:
            started.refused.append((kind, ALREADY.format(agent=words)))
            continue
        run = AgentRun(
            organisation_id=submission.organisation_id,
            submission_id=submission.id,
            agent=kind,
            skill_version_id=version.id,
            requested_by_user_id=user.id,
            # The clock's time, not the transaction's: which run is later decides which
            # findings are current (A16).
            requested_at=datetime.now(UTC),
            status=AgentRunStatus.WORKING,
            run_cap=cap,
            steps=steps.steps([], working=True, finished=False),
        )
        if isinstance(runner, foundry.FoundryRunner) and runner.file_only:
            run.id = uuid.uuid4()
            run.input_digest = review.generation(db, submission, version.id)
            try:
                review.bind(db, run, user, f"{runner.host}/{runner.model}")
            except ApprovalRefused as exc:
                raise Refused(str(exc)) from None
        try:
            with db.begin_nested():  # two presses at once: the second is refused in words
                db.add(run)
                db.flush()
        except IntegrityError:
            review.release(run.id)
            started.refused.append((kind, ALREADY.format(agent=words)))
            continue
        activity.record(
            db,
            organisation_id=submission.organisation_id,
            action="agent.run_started",
            subject_type="agent_run",
            subject_id=run.id,
            submission_id=submission.id,
            summary=f"Started {kinds.WORDS[kind]} (cap ${cap})",
            user=user,
            details={"run_id": str(run.id), "agent": str(kind), "skill_version": version.number},
        )
        started.runs.append(run)
    if not started.runs:
        raise Refused("; ".join(words for _, words in started.refused))
    return started


class Refused(ValueError):
    """A run that cannot start, in words."""


def working(db: Session, submission_id: uuid.UUID, agent: AgentKind) -> AgentRun | None:
    found: AgentRun | None = db.scalar(
        select(AgentRun).where(
            AgentRun.submission_id == submission_id,
            AgentRun.agent == agent,
            AgentRun.status == AgentRunStatus.WORKING,
        )
    )
    return found


def reap(db: Session, organisation_id: uuid.UUID | None = None) -> int:
    """Mark failed every `working` run started more than fifteen minutes ago: no run may
    work longer, so it was left by a workbench that stopped. Not resumed."""
    cutoff = datetime.now(UTC) - REAP_AFTER
    query = select(AgentRun).where(
        AgentRun.status == AgentRunStatus.WORKING, AgentRun.requested_at < cutoff
    )
    if organisation_id is not None:
        query = query.where(AgentRun.organisation_id == organisation_id)
    left = list(db.scalars(query.with_for_update(skip_locked=True)))
    for run in left:
        review.release(run.id)
        run.status = AgentRunStatus.FAILED
        run.failure = LEFT_WORKING
        run.finished_at = datetime.now(UTC)
        _log_end(db, run, "agent.run_failed", LEFT_WORKING, SYSTEM, ActorType.SYSTEM)
    return len(left)


def reap_in_new_session() -> None:
    """At start-up: runs a stopped workbench left working are failed."""
    try:
        with get_sessionmaker()() as db:
            if reap(db):
                db.commit()
    except Exception:
        log.exception("failing the runs left working did not finish")


# -- the work ------------------------------------------------------------------------------------


def first_message(submission: Submission, agent: AgentKind) -> str:
    """The submission's reference and the lines this agent works on, and nothing else."""
    lines = ", ".join(str(line) for line in kinds.lines_for(agent, submission.lines))
    return f"Submission {submission.reference}. Your lines: {lines}. Begin with list_skills."


@dataclass
class _Run:
    """What the work keeps of a run between sessions."""

    id: uuid.UUID
    organisation_id: uuid.UUID
    submission_id: uuid.UUID
    user_id: uuid.UUID
    agent: AgentKind
    skill_version_id: uuid.UUID
    web_enabled: bool
    model: str
    responses: bool
    lines: tuple[str, ...]
    file_only: bool = False
    generation: str | None = None
    ledger: Ledger = field(default_factory=Ledger)
    raw: list[dict[str, Any]] = field(default_factory=list)
    answers: dict[str, dict[str, Any]] = field(default_factory=dict)
    cost: Decimal | None = None
    # Known as soon as the platform opens it, before it is written to the row: a run whose
    # row is gone (its email deleted) still has its session deleted (A19).
    session_id: str | None = None


class _Ended(Exception):
    """The run may write no more: its row is gone, it is no longer working, or its
    submission left the stages a run works in. The session is interrupted."""


def run_in_new_session(run_id: uuid.UUID) -> None:
    """The background entry point: the live runner, sessions of its own."""
    try:
        runner = get_runner()
    except llm.ModelUnavailable as exc:
        review.release(run_id)
        with get_sessionmaker()() as db:
            run = db.get(AgentRun, run_id)
            if run is not None and run.status == AgentRunStatus.WORKING:
                _end(db, run, Ending("failed", str(exc)), None)
                db.commit()
        return
    execute(run_id, runner)


def execute(run_id: uuid.UUID, runner: Runner, sessions: Sessions = new_session) -> None:
    try:
        _execute(run_id, runner, sessions)
    finally:
        review.release(run_id)


def _execute(run_id: uuid.UUID, runner: Runner, sessions: Sessions) -> None:
    """Run one agent on one submission to its end. Whatever goes wrong, the run ends with
    words for a person, and what it wrote before stays."""
    state: _Run | None = None
    try:
        state, definition, _held, remote, title, message, deadline = _prepare(
            run_id, sessions, runner
        )
        if state is None:
            return
        if remote is None:
            remote = _define(sessions, state, definition, runner)
            if remote is None:
                return
        ending = runner.run(
            definition=definition,
            remote=remote,
            title=title,
            first_message=message,
            cap=_cap(sessions, state.id),
            answer=lambda call: _answer(sessions, state, call),
            take=lambda event: _take(sessions, state, event),
            deadline=deadline,
        )
    except _Ended as exc:
        log.warning("the agent run %s ended early: %s", run_id, exc)
        ending = Ending("failed", str(exc))
    except Exception as exc:
        log.exception("the agent run %s failed", run_id)
        ending = Ending("failed", f"The run stopped unexpectedly ({type(exc).__name__})")
    try:
        with sessions() as db:
            # Locked: the reaper and this end never both close the run.
            run = db.get(AgentRun, run_id, with_for_update=True, populate_existing=True)
            gone = run is None
            if run is not None:
                _end(db, run, ending, state)
                db.commit()
    except Exception:
        log.exception("closing the agent run %s failed", run_id)
        gone = _close_failed(sessions, run_id)
    if gone:
        # Its email was deleted while it worked: the session goes too (A19).
        _forget(runner, ending.session_id or (state.session_id if state else None))


def _close_failed(sessions: Sessions, run_id: uuid.UUID) -> bool:
    """The close itself failed: the run is failed in words, never left working for the
    reaper to misname. Its stored record, if any, is found by its key (`record_key_for`).
    True only when the run's row is known to be gone."""
    try:
        with sessions() as db:
            run = db.get(AgentRun, run_id, with_for_update=True, populate_existing=True)
            if run is not None and run.status == AgentRunStatus.WORKING:
                _end(db, run, Ending("failed", CLOSE_FAILED), None)
                db.commit()
            return run is None
    except Exception:
        log.exception("failing the agent run %s failed too", run_id)
        return False  # not known to be gone: its session is kept


def _forget(runner: Runner, session_id: str | None) -> None:
    if not session_id:
        return
    try:
        runner.forget(session_id)
    except Exception as exc:
        log.warning("the platform did not delete session %s: %s", session_id, exc)


def _prepare(
    run_id: uuid.UUID, sessions: Sessions, runner: Runner | None = None
) -> tuple[Any, ...]:
    with sessions() as db:
        run = db.get(AgentRun, run_id)
        if run is None or run.status != AgentRunStatus.WORKING:
            return (None,) * 7
        submission = db.get_one(Submission, run.submission_id)
        web_enabled = agent_settings.read(db, run.organisation_id).web_enabled
        if submission.organisation_id != run.organisation_id:
            raise _Ended("Submission not found")
        if isinstance(runner, foundry.FoundryRunner):
            if web_enabled:
                raise _Ended(foundry.WEB_UNSUPPORTED)
            definition = runner.definition(run.agent)
        else:
            definition = definition_for(run.agent, web_enabled)
        current: AgentDefinition | None = db.scalar(
            select(AgentDefinition).where(
                AgentDefinition.organisation_id == run.organisation_id,
                AgentDefinition.agent == run.agent,
                AgentDefinition.status == AgentDefinitionStatus.CURRENT,
            )
        )
        remote = None
        if definition.same_as(current):
            assert current is not None
            remote = _remote(current)
            run.definition_id = current.id
            db.commit()
        left = RUN_LIMIT - (datetime.now(UTC) - run.requested_at)
        state = _Run(
            id=run.id,
            organisation_id=run.organisation_id,
            submission_id=run.submission_id,
            user_id=run.requested_by_user_id,
            agent=run.agent,
            skill_version_id=run.skill_version_id,
            web_enabled=web_enabled,
            model=definition.model,
            responses=definition.resource_host is not None,
            file_only=definition.version == foundry.FILE_VERSION,
            lines=tuple(kinds.lines_for(run.agent, submission.lines)),
        )
        if state.file_only != bool(run.input_digest):
            raise _Ended("The review route changed")
        if state.responses:
            # Ordinary Responses runs need freshness checks without entering human approval.
            state.generation = run.input_digest or review.generation(
                db, submission, run.skill_version_id
            )
            state.ledger.pending = []
        return (
            state,
            definition,
            current,
            remote,
            f"{submission.reference}: {run.agent} agent",
            f"Review {run.agent} evidence for {submission.lines[0]}. Begin with list_skills."
            if state.file_only
            else first_message(submission, run.agent),
            time.monotonic() + max(left.total_seconds(), 0),
        )


def _cap(sessions: Sessions, run_id: uuid.UUID) -> Decimal:
    with sessions() as db:
        return db.get_one(AgentRun, run_id).run_cap


# One definition at a time for each organisation in this process (its agents share one
# environment): a run that waited finds the one just made. The platform is awaited while
# it is held, but no database session is; another organisation never waits on it.
_DEFINING: dict[uuid.UUID, threading.Lock] = {}
_DEFINING_GUARD = threading.Lock()


def _defining(organisation_id: uuid.UUID) -> threading.Lock:
    with _DEFINING_GUARD:
        return _DEFINING.setdefault(organisation_id, threading.Lock())


def _define(
    sessions: Sessions, state: _Run, definition: Definition, runner: Runner
) -> Remote | None:
    """The platform's agent as defined: the one held if it matches, else given to the
    platform, creating or updating it, with the organisation's one environment."""
    with _defining(state.organisation_id):
        with sessions() as db:
            held = list(
                db.scalars(
                    select(AgentDefinition).where(
                        AgentDefinition.organisation_id == state.organisation_id,
                        AgentDefinition.status == AgentDefinitionStatus.CURRENT,
                    )
                )
            )
            mine = next((row for row in held if row.agent == state.agent), None)
            if definition.same_as(mine):
                assert mine is not None
                db.get_one(AgentRun, state.id).definition_id = mine.id
                db.commit()
                return _remote(mine)
            managed = [
                row
                for row in held
                if not state.responses
                and not row.definition_version.startswith((foundry.PREFIX, "dbx-"))
            ]
            known = _remote(mine) if mine is not None and mine in managed else None
            environment = next(
                (r.remote_environment_id for r in managed if r.remote_environment_id), None
            )
        try:
            remote = runner.define(definition, known, environment)  # no session open
        except RunnerError as exc:
            _defined(sessions, state, definition, None, str(exc))
            return None
        return _defined(sessions, state, definition, remote, None)


def _remote(row: AgentDefinition) -> Remote:
    return Remote(
        row.remote_agent_id or "", row.remote_agent_version or 0, row.remote_environment_id or ""
    )


def _defined(
    sessions: Sessions,
    state: _Run,
    definition: Definition,
    remote: Remote | None,
    failure: str | None,
) -> Remote | None:
    """A10: one row for each definition the platform was given; the last one current.
    Returns the remote the run names, which is the one it runs on."""
    with sessions() as db:
        run = db.get_one(AgentRun, state.id)
        if remote is None:
            row = AgentDefinition(
                organisation_id=state.organisation_id,
                agent=state.agent,
                definition_version=definition.version,
                model=definition.model,
                effort=definition.effort,
                web_enabled=definition.web_enabled,
                status=AgentDefinitionStatus.FAILED,
                failure=failure,
            )
            db.add(row)
            _end(db, run, Ending("failed", failure), state)
            db.commit()
            return None
        # One definition at a time for an organisation and an agent; another run may have
        # given the platform this same definition while this one waited.
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
            {"key": f"agent-definition:{state.organisation_id}:{state.agent}"},
        )
        held = db.scalar(
            select(AgentDefinition).where(
                AgentDefinition.organisation_id == state.organisation_id,
                AgentDefinition.agent == state.agent,
                AgentDefinition.status == AgentDefinitionStatus.CURRENT,
            )
        )
        if definition.same_as(held):
            assert held is not None
            log.warning(
                "the %s agent was defined twice at once; %s is not used", state.agent, remote
            )
            run.definition_id = held.id
            db.commit()
            return _remote(held)
        db.execute(
            update(AgentDefinition)
            .where(
                AgentDefinition.organisation_id == state.organisation_id,
                AgentDefinition.agent == state.agent,
                AgentDefinition.status == AgentDefinitionStatus.CURRENT,
            )
            .values(status=AgentDefinitionStatus.SUPERSEDED)
        )
        row = AgentDefinition(
            organisation_id=state.organisation_id,
            agent=state.agent,
            definition_version=definition.version,
            model=definition.model,
            effort=definition.effort,
            web_enabled=definition.web_enabled,
            remote_agent_id=remote.agent_id,
            remote_agent_version=remote.agent_version,
            remote_environment_id=remote.environment_id,
            status=AgentDefinitionStatus.CURRENT,
        )
        db.add(row)
        db.flush()
        run.definition_id = row.id
        activity.record(
            db,
            organisation_id=state.organisation_id,
            action="agent.defined",
            subject_type="agent_definition",
            subject_id=row.id,
            summary=(
                f"The {state.agent} agent uses {definition.version} on {definition.model} (web off)"
                if state.responses
                else f"The platform holds the {state.agent} agent as {definition.version} "
                f"(version {remote.agent_version}, web {'on' if definition.web_enabled else 'off'})"
            ),
            actor_type=ActorType.SYSTEM,
            actor_label=SYSTEM,
            details={"run_id": str(state.id), "started_by": str(state.user_id)},
        )
        db.commit()
        return remote


def _context(db: Session, state: _Run) -> ToolContext:
    return ToolContext(
        db=db,
        run_id=state.id,
        organisation_id=state.organisation_id,
        submission_id=state.submission_id,
        user_id=state.user_id,
        agent=state.agent,
        skill_version_id=state.skill_version_id,
        web_enabled=state.web_enabled,
        ledger=state.ledger,
        model=state.model,
    )


def _answer(sessions: Sessions, state: _Run, call: ToolCall) -> ToolAnswer:
    """One tool call in a session of its own, committed; the run's steps follow it. A run
    that may write no more is ended here, and its session interrupted (`_Ended`).

    The run's row is locked first, before anything the tool touches: every agent
    transaction (this, the close, a deletion's `forgetting.forget`) takes the run before
    the submission, so none of them waits on another in the opposite order."""
    try:
        with sessions() as db:
            run = _still_working(db, state)
            if (
                state.responses
                and call.name == "record_finding"
                and "line" in call.input
                and call.input["line"] not in state.lines
            ):
                raise _Ended("The finding names a line outside this agent's review")
            answer = tools.call(_context(db, state), call.name, call.input)
            if state.responses:
                _still_working(db, state)
            run.steps = steps.steps(
                state.ledger.calls,
                working=True,
                finished=False,
                counts=_counts(db, run, state.ledger),
            )
            db.commit()
    except _Ended:
        raise
    except Exception as exc:
        log.exception("the tool %s failed in run %s", call.name, state.id)
        state.ledger.called(
            call.name,
            tools.REGISTRY[call.name].step if call.name in tools.REGISTRY else None,
            "The tool failed",
        )
        answer = tools.Answer(f"The tool failed ({type(exc).__name__}); nothing was written", True)
    state.answers[call.id] = {"name": call.name, "text": answer.text, "is_error": answer.is_error}
    return ToolAnswer(answer.text, answer.is_error)


def _require_file(submission: Submission, ledger: Ledger) -> None:
    from app.intake.text import is_spreadsheet

    invalid = "The review did not cover the submitted sources"
    expected: dict[uuid.UUID | None, int] = {}
    if tools.reading.email_text(submission) is not None:
        expected[None] = 1
    for document in submission.documents:
        if document.organisation_id != submission.organisation_id or not document.page_count:
            raise _Ended(invalid)
        expected[document.id] = document.page_count
    seen: dict[uuid.UUID | None, set[int]] = {}
    for (ref, page), words in ledger.pages.items():
        entry = ledger.get(ref)
        if not entry or entry.kind != "document" or not words.strip():
            raise _Ended(invalid)
        seen.setdefault(entry.record_id, set()).add(page)
    sheets = {d.id for d in submission.documents if is_spreadsheet(d.filename)}
    for key, count in expected.items():
        pages = seen.get(key, set())
        for number in range(1, count + 1):
            if number not in pages:
                part = "sheet" if key in sheets else "page"
                source = str(key) if key else "the original email"
                raise _Ended(f"The review skipped {part} {number} of {source}")
        if len(pages) != count:
            raise _Ended(invalid)
    if not expected or seen.keys() != expected.keys():
        raise _Ended(invalid)


def _still_working(
    db: Session, state: _Run, *, closing: bool = False, outbound: bool = False
) -> AgentRun:
    """The run's row, locked. A reaped or failed run writes nothing more, nor one whose
    submission was deleted, declined, withdrawn or handed off while it worked (run only
    while triaged or in review, section 3)."""
    run = db.get(AgentRun, state.id, with_for_update=True, populate_existing=True)
    if run is None:
        raise _Ended("The run's submission was deleted")
    if run.status != AgentRunStatus.WORKING:
        raise _Ended("The run had already ended")
    if state.responses:
        try:
            submission = _context(db, state).active_submission(run)
        except ToolRefused as exc:
            raise _Ended(exc.words) from None
        actor = db.get_one(User, state.user_id)
        version = approved_skills(db, state.organisation_id)
        if (
            not review.active(run, actor)
            or version is None
            or version.id != state.skill_version_id
            or datetime.now(UTC) - run.requested_at >= RUN_LIMIT
            or (state.file_only and run.input_digest != state.generation)
        ):
            raise _Ended("Review authority or evidence changed")
        # Tools read the pinned database pages locally. Before each transmission and
        # transcript write, independently verify the originals behind those pages.
        try:
            current = review.generation(
                db, submission, state.skill_version_id, originals=outbound or closing
            )
        except Exception:
            raise _Ended("Review originals could not be verified") from None
        if current != state.generation or ((outbound or closing) and not review.active(run, actor)):
            raise _Ended("Review authority or evidence changed")
        if state.file_only:
            from app.auth.deps import assigned

            if (
                len(submission.lines) != 1
                or not assigned(db, db.get_one(User, state.user_id))
                or submission.dropped
                or agent_settings.read(db, state.organisation_id).web_enabled
            ):
                raise _Ended("The file review scope or approved skills changed")
            if closing:
                _require_file(submission, state.ledger)
        if tuple(kinds.lines_for(state.agent, submission.lines)) != state.lines:
            raise _Ended("The requested lines changed during the review")
        return run
    stage = db.scalar(select(Submission.stage).where(Submission.id == state.submission_id))
    if stage not in agent_actions.STAGES:
        raise _Ended(LEFT_STAGES)
    return run


def _take(sessions: Sessions, state: _Run, event: Event) -> None:
    if isinstance(event, CheckActive):
        with sessions() as db:
            _still_working(db, state, outbound=event.outbound)
    elif isinstance(event, Raw):
        state.raw.append(event.event)
    elif isinstance(event, SessionOpened):
        state.session_id = event.session_id
        with sessions() as db:
            run = db.get(AgentRun, state.id)
            if run is None:
                raise _Ended("The run's submission was deleted")
            run.remote_session_id = event.session_id
            db.commit()
    elif isinstance(event, Search):
        state.ledger.searched(event.id, event.query, event.results, event.at, event.error)
    elif isinstance(event, PageRead):
        state.ledger.read(event.id, event.url, event.text, event.error, event.at)
    elif isinstance(event, Cost):
        state.cost = event.amount


def _counts(db: Session, run: AgentRun, ledger: Ledger) -> dict[str, int]:
    rows = db.execute(
        select(AgentFinding.evidence, func.count())
        .where(AgentFinding.run_id == run.id)
        .group_by(AgentFinding.evidence)
    ).all()
    found = {str(evidence): count for evidence, count in rows}
    web_rows: list[dict[str, Any]] = []
    if run.web_result_id is not None:
        web_rows = [
            f.details
            for f in db.scalars(
                select(OutsideFinding).where(OutsideFinding.result_id == run.web_result_id)
            )
        ]
    return {
        "findings": sum(found.values()),
        "web": len(web_rows),
        "source_not_found": sum(c for e, c in found.items() if e != Evidence.VERIFIED)
        + sum(1 for d in web_rows if d.get("evidence") != Evidence.VERIFIED),
        "flags_spotted": ledger.flags_spotted,
    }


ENDED = {
    "finished": (AgentRunStatus.FINISHED, "agent.run_finished"),
    "failed": (AgentRunStatus.FAILED, "agent.run_failed"),
    "stopped_at_cap": (AgentRunStatus.STOPPED_AT_CAP, "agent.run_stopped_at_cap"),
}


def _end(db: Session, run: AgentRun, ending: Ending, state: _Run | None) -> None:
    """Close the run: its status, cost, steps and stored record; a finished run retires
    the same agent's earlier findings (kept)."""
    if state and state.responses and ending.status == "finished":
        try:
            _still_working(db, state, closing=True)
            if (
                state.file_only
                and state.ledger.pending
                and not any(row.evidence == Evidence.VERIFIED for row in state.ledger.pending or ())
            ):
                raise _Ended("No supported finding was recorded")
        except _Ended as exc:
            ending = Ending("failed", str(exc), cost=ending.cost)
    status, action = ENDED[ending.status]
    ended_here = run.status == AgentRunStatus.WORKING
    if ended_here:
        run.status = status
        run.finished_at = datetime.now(UTC)
        run.failure = ending.failure if status != AgentRunStatus.FINISHED else None
        if status == AgentRunStatus.FAILED and not run.failure:
            run.failure = "The run failed"
    cost = ending.cost if ending.cost is not None else (state.cost if state else None)
    if cost is not None:
        run.list_cost = cost
    if ending.session_id and not run.remote_session_id:
        run.remote_session_id = ending.session_id
    if state is not None:
        if state.ledger.searches or state.ledger.reads:
            web.ensure_result(db, run, state.ledger)
        run.record_key = _store(run, state, ending)
        if run.record_key is None:
            if state.responses and ended_here:
                run.status, action = ENDED["failed"]
            # Said on the run, never silent: its events could not be kept (A19).
            said = (run.failure or "").rstrip(". ")
            run.failure = (said + ". " if said else "") + RECORD_NOT_STORED
        elif run.status == AgentRunStatus.FINISHED:
            for pending in state.ledger.pending or ():
                findings.save(db, run, pending, state.model)
        run.steps = steps.steps(
            state.ledger.calls,
            working=False,
            finished=run.status == AgentRunStatus.FINISHED,
            counts=_counts(db, run, state.ledger),
        )
        if state.file_only:
            run.steps["4"]["title"] = "Read existing playbook flags"
    else:
        run.steps = steps.steps([], working=False, finished=False)
    if not ended_here:
        return  # failed already, as left working; its record is kept all the same
    findings.retire_earlier(db, run)
    if run.status == AgentRunStatus.FINISHED and not run.input_digest:
        # The earlier runs' web findings stop being read: a flag that rested on one stops
        # counting and the score follows, by code alone.
        from app.guide import spotting  # the playbook's lane

        spotting.drop_unshown(db, db.get_one(Submission, run.submission_id))
    _log_end(
        db,
        run,
        action,
        run.failure,
        state.model if state else SYSTEM,
        ActorType.MODEL if state else ActorType.SYSTEM,
    )


def review_result(
    db: Session, submission: Submission, user: User, run_id: uuid.UUID, *, cancel: bool
) -> None:
    from app.storage import verified

    run = db.scalar(
        select(AgentRun)
        .where(
            AgentRun.id == run_id,
            AgentRun.organisation_id == user.organisation_id,
            AgentRun.submission_id == submission.id,
        )
        .with_for_update()
    )
    if not run or not run.input_digest:
        raise Refused("Review not available")
    if cancel:
        if run.status != AgentRunStatus.WORKING:
            raise Refused("This run already ended")
        run.status = AgentRunStatus.FAILED
        run.failure = "A person stopped this review"
        run.finished_at = datetime.now(UTC)
        review.release(run.id)
    else:
        latest = db.scalar(
            select(AgentRun.id)
            .where(
                AgentRun.organisation_id == run.organisation_id,
                AgentRun.submission_id == submission.id,
                AgentRun.agent == run.agent,
                AgentRun.accepted_at.is_not(None),
                AgentRun.requested_at >= run.requested_at,
            )
            .limit(1)
        )
        version = approved_skills(db, run.organisation_id)
        if (
            run.status != AgentRunStatus.FINISHED
            or latest
            or not run.record_key
            or not run.record_digest
            or user.id != run.requested_by_user_id
            or not review.may_accept(db, run, user)
            or not version
            or version.id != run.skill_version_id
        ):
            raise Refused("The review is incomplete, superseded or out of date")
        try:
            current = review.generation(db, submission, version.id)
        except Exception:
            raise Refused("The review originals could not be verified") from None
        if current != run.input_digest:
            raise Refused("The review is incomplete, superseded or out of date")
        evidence = list(
            db.scalars(
                select(AgentFinding)
                .where(
                    AgentFinding.organisation_id == run.organisation_id,
                    AgentFinding.submission_id == submission.id,
                    AgentFinding.run_id == run.id,
                )
                .with_for_update()
            )
        )
        if any(
            row.evidence != Evidence.VERIFIED
            or row.stale_since
            or row.hidden
            or row.line not in kinds.lines_for(run.agent, submission.lines)
            or findings.DECIDING.search(row.statement)
            or len({json.dumps(side.get("source"), sort_keys=True) for side in row.sides}) < 2
            for row in evidence
        ):
            raise Refused(
                "Every finding needs two verified sources, a requested line and a neutral statement"
            )
        try:
            record = json.loads(verified(get_store(), run.record_key, run.record_digest))
            if (
                record.get("run_id") != str(run.id)
                or record.get("status") != "finished"
                or record.get("review") != _manifest(run, evidence)
            ):
                raise ValueError
        except Exception:
            raise Refused("The record of this review could not be verified") from None
        if not review.may_accept(db, run, user):
            raise Refused("The review authority has ended")
        run.accepted_by = user.id
        run.accepted_at = datetime.now(UTC)
        for item in evidence:
            item.is_current = True
        findings.retire_earlier(db, run)
    activity.record(
        db,
        organisation_id=run.organisation_id,
        submission_id=run.submission_id,
        user=user,
        action="agent.cancelled" if cancel else "agent.accepted",
        subject_type="agent_run",
        subject_id=run.id,
        summary="Stopped a review" if cancel else "Accepted the reviewed evidence",
    )
    db.flush()


def record_key_for(organisation_id: uuid.UUID, run_id: uuid.UUID) -> str:
    """Where a run's record is stored: fixed by the run, so a deletion finds it even
    before `record_key` is written, or when the close that would write it failed."""
    return f"{organisation_id}/agent-runs/{run_id}/events.json"


def _manifest(run: AgentRun, evidence: list[AgentFinding]) -> dict[str, Any]:
    """Bind even an empty set to this coverage contract and the reviewed sources."""
    rows = sorted(
        json.dumps(
            [row.kind, row.line, row.field, row.statement, row.sides, row.evidence],
            sort_keys=True,
            default=str,
        )
        for row in evidence
    )
    return {
        "version": foundry.FILE_VERSION,
        "input": run.input_digest,
        "findings": hashlib.sha256(json.dumps(rows).encode()).hexdigest(),
    }


def _store(run: AgentRun, state: _Run, ending: Ending) -> str | None:
    """Keep failed stateless runs free of the evidence they could no longer use."""
    key = record_key_for(run.organisation_id, run.id)
    record = {
        "run_id": str(run.id),
        "agent": str(run.agent),
        "status": ending.status,
        "events": state.raw,
        "answers": state.answers,
        "pages_served": [
            {"document": ref, "page": page, "text": text}
            for (ref, page), text in state.ledger.pages.items()
        ],
        "web": {"searches": state.ledger.searches, "reads": state.ledger.reads},
    }
    if state.file_only:
        record["review"] = _manifest(run, state.ledger.pending or [])
    if state.responses and run.status != AgentRunStatus.FINISHED:
        record = {"run_id": str(run.id), "status": str(run.status), "answers": {}, "events": []}
    data = json.dumps(record, default=str).encode()
    for attempt in range(STORE_ATTEMPTS):
        try:
            get_store().put(key, data, "application/json")
            run.record_digest = hashlib.sha256(data).hexdigest()
            return key
        except Exception:
            log.exception("storing the record of run %s failed (try %d)", run.id, attempt + 1)
            if attempt + 1 < STORE_ATTEMPTS:
                time.sleep(2**attempt)
    return None


def _log_end(
    db: Session, run: AgentRun, action: str, failure: str | None, actor: str, actor_type: ActorType
) -> None:
    words = {
        "agent.run_finished": "finished",
        "agent.run_failed": "failed",
        "agent.run_stopped_at_cap": "reached its limit",
    }[action]
    activity.record(
        db,
        organisation_id=run.organisation_id,
        action=action,
        subject_type="agent_run",
        subject_id=run.id,
        submission_id=run.submission_id,
        summary=f"The {run.agent} agent's run {words}"
        + (f": {failure}" if failure and action != "agent.run_finished" else ""),
        actor_type=actor_type,
        actor_label=actor[:100],
        details={
            "run_id": str(run.id),
            "started_by": str(run.requested_by_user_id),
            "list_cost": None if run.list_cost is None else str(run.list_cost),
        },
    )


# -- scheduling --------------------------------------------------------------------------------


class Scheduler:
    """Runs an agent after the response, on a thread of the kind `agent`. Tests replace it."""

    def __init__(self, background: BackgroundTasks) -> None:
        self._background = background

    def run(self, run_ids: list[uuid.UUID]) -> None:
        """Each run at the same time, on threads of the kind `agent`: both agents on one
        file work side by side, not one after the other."""
        after_response_each(self._background, run_in_new_session, run_ids, kind="agent")


def get_scheduler(background: BackgroundTasks) -> Scheduler:
    return Scheduler(background)


AgentScheduler = Annotated[Scheduler, Depends(get_scheduler)]
