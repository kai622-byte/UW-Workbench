"""Start only the parts shown to the person, and save each result as it arrives."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from fastapi import BackgroundTasks
from pydantic import BaseModel
from sqlalchemy import ColumnElement, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import activity, llm
from app.agent import kinds, settings, work
from app.ai_check import coverage
from app.background import after_response, after_response_each
from app.enums import ActorType, AgentKind, AgentRunStatus, AiCheckPart, Stage
from app.followups import switch
from app.guide import spotting
from app.intake.deletion import DECIDED
from app.models import AgentFinding, AgentRun, AiCheck, Organisation, Submission, User
from app.people import user_summary
from app.risk import summary
from app.schemas import UserSummary
from app.triage.score import current_score


class Scheduler:
    def __init__(self, background: BackgroundTasks) -> None:
        self.background = background

    def run(self, check_id: uuid.UUID, run_ids: list[uuid.UUID]) -> None:
        after_response_each(self.background, work.run_in_new_session, run_ids, kind="agent")
        after_response(self.background, finish, check_id)


def get_scheduler(background: BackgroundTasks) -> Scheduler:
    return Scheduler(background)


ALREADY = "The AI check is already running on this file"
CHANGED = "What this file needs has changed since you opened it"
LEFT_AFTER = timedelta(minutes=10)
LEFT = "The workbench stopped while this was working"
STOPPED = "The review ended first"
HERE = "not available here"
WORDS: dict[str, str] = {
    **{str(k): v for k, v in kinds.WORDS.items()},
    "playbook": "the check against the playbook",
    "summary": "the summary",
}


class Start(BaseModel):
    parts: list[AiCheckPart]
    seen: uuid.UUID | None
    again: bool = False


class Part(BaseModel):
    part: AiCheckPart
    state: str
    reason: str | None = None
    unavailable: str | None
    latest: bool
    stands: bool
    findings: int | None = None


class AiCheckOut(BaseModel):
    version: int
    running: bool
    id: uuid.UUID | None
    started_by: UserSummary | None
    started_at: datetime | None
    finished_at: datetime | None
    # Whose list the file returns to when the check ends; nobody's while that list is off.
    comes_back_to: UserSummary | None
    parts: list[Part]
    gap: str | None
    gap_words: str | None
    unchecked: str | None
    before_first: Decimal | None
    before: Decimal | None
    after: Decimal | None
    red_moved: int
    green_moved: int
    red: int
    green: int
    undecided: int
    run_cap: Decimal
    ai_on: bool


def _score(db: Session, file: Submission) -> tuple[Decimal | None, dict[str, int]]:
    score = current_score(db, file)
    factors = score.factors if score else {}
    flags = factors.get("flags") or {}
    return score.value if score else None, {
        "red": flags.get("red", 0),
        "green": flags.get("green", 0),
        "undecided": sum(
            p.get("confirmation") == "not yet confirmed" for p in factors.get("playbook_flags", [])
        ),
    }


def _part(
    db: Session,
    file: Submission,
    checks: list[AiCheck],
    name: str,
    stands: bool,
    unavailable: str | None,
    runs: dict[str, AgentRun],
) -> Part:
    last = next((c for c in checks if name in c.parts), None)
    data = last.parts[name] if last else {}
    state, reason = data.get("state"), data.get("reason")
    count = None
    if (run := runs.get(data.get("run_id", ""))) is not None:
        state, reason = str(run.status), run.failure
        if run.status == AgentRunStatus.FINISHED:
            state = "review" if run.input_digest and not run.accepted_at else "done"
            count = db.scalar(
                select(func.count())
                .select_from(AgentFinding)
                .where(
                    AgentFinding.organisation_id == file.organisation_id,
                    AgentFinding.run_id == run.id,
                )
            )
        elif run.status == AgentRunStatus.STOPPED_AT_CAP:
            state = "limit"
    if file.stage in DECIDED and (
        ("run_id" in data and run is None)
        or (name == "summary" and state == "done" and summary.current(db, file) is None)
    ):
        state, reason = "deleted", None
    elif state not in ("working", "waiting", "review"):
        if unavailable and (not stands or state in ("failed", "limit")):
            state, reason = (
                ("empty" if unavailable == "this file has no documents" else "unavailable"),
                unavailable,
            )
        elif state not in ("failed", "limit"):
            state = "done" if stands else "missing"
    return Part(
        part=AiCheckPart(name),
        state=state,
        reason=reason,
        unavailable=None if state == "empty" else unavailable,
        findings=count,
        stands=stands,
        latest=last is not None and last is checks[0],
    )


def view(db: Session, file: Submission) -> AiCheckOut:
    checks = reap(db, file)
    last = checks[0] if checks else None
    if last and coverage.stale(last, file, coverage.guides(db, file.organisation_id)):
        coverage.settle(db, file, checks)
    now = coverage.inputs(db, file)
    runs = coverage.runs_of(db, checks)
    agents = work.unavailable(db, file)
    model = HERE if llm.status() == "not_configured" else None
    parts = [
        _part(db, file, checks, a, coverage.covered(a, now, checks, runs), agents, runs)
        for a in kinds.agents_for(now["lines"])
    ]
    missing = spotting.nothing(db, file)
    read = coverage.playbook_covers(checks, now) if file.stage in DECIDED else None
    parts.append(
        _part(
            db,
            file,
            checks,
            "playbook",
            read if read is not None else not missing and not spotting.gap(db, file),
            model or missing,
            runs,
        )
    )
    parts.append(
        _part(db, file, checks, "summary", _summary_current(db, file) is True, model, runs)
    )
    gap = last.gap if last else "not_run"
    before = last.flags_before if last and last.flags_before else {}
    after = last.flags_after if last and last.flags_after else {}
    _, flags = _score(db, file)
    org = file.organisation_id
    comes_back_to = file.assigned_underwriter_id if switch.is_on(db, org) else None
    return AiCheckOut(
        version=file.version,
        running=bool(last and not last.finished_at),
        id=last.id if last else None,
        started_by=user_summary(db, last.started_by_user_id, org) if last else None,
        started_at=last.started_at if last else None,
        finished_at=last.finished_at if last else None,
        comes_back_to=user_summary(db, comes_back_to, org),
        before_first=checks[-1].score_before if checks else None,
        before=last.score_before if last else None,
        after=last.score_after if last else None,
        parts=parts,
        gap=gap,
        gap_words=coverage.GAPS.get(gap or ""),
        unchecked=spotting.unchecked(db, file),
        red_moved=after.get("red", 0) - before.get("red", 0) if after else 0,
        green_moved=after.get("green", 0) - before.get("green", 0) if after else 0,
        run_cap=settings.read(db, org).run_cap,
        ai_on=not model or agents != HERE,
        **flags,
    )


def _record(db: Session, row: AiCheck, words: str, user: User | None = None) -> None:
    activity.record(
        db,
        organisation_id=row.organisation_id,
        submission_id=row.submission_id,
        action="ai_check.started" if user else "ai_check.finished",
        subject_type="ai_check",
        subject_id=row.id,
        summary=words,
        user=user,
        actor_type=None if user else ActorType.SYSTEM,
        actor_label=None if user else "workbench",
        details={"parts": list(row.parts)},
    )


def start(
    db: Session, file: Submission, user: User, body: Start
) -> tuple[AiCheck, list[uuid.UUID]]:
    # Serialize the comparison too. An earlier request can finish while a second waits.
    db.refresh(file, ["stage", "version"], with_for_update=True)
    shown = view(db, file)
    if shown.running:
        raise work.Refused(ALREADY)
    asked = set(body.parts)
    if (
        file.stage != Stage.IN_REVIEW
        or body.seen != shown.id
        or not asked
        or len(asked) != len(body.parts)
    ):
        raise work.Refused(CHANGED)
    for p in shown.parts:
        if p.part in asked and (p.unavailable or p.state == "empty"):
            raise work.Refused(f"{WORDS[p.part].capitalize()}: {p.unavailable or p.reason}")
    missing = {p.part for p in shown.parts if p.state in ("missing", "failed", "limit")}
    if body.again:
        if not asked <= missing | {p.part for p in shown.parts if p.state in ("done", "review")}:
            raise work.Refused(CHANGED)
    elif asked != missing:
        raise work.Refused(CHANGED)
    before, flags = _score(db, file)
    inputs = coverage.inputs(db, file)
    inputs["follow"] = [
        p.part
        for p in shown.parts
        if p.part in ("playbook", "summary")
        and not p.unavailable
        and p.state in ("done", "empty")
        and p.part not in asked
    ]
    inputs["left"] = sorted(missing - asked)
    agents = [a for a in AgentKind if a.value in asked]
    row = AiCheck(
        organisation_id=file.organisation_id,
        submission_id=file.id,
        started_at=datetime.now(UTC),
        started_by_user_id=user.id,
        inputs=inputs,
        score_before=before,
        flags_before=flags,
        parts={},
        gap="incomplete" if shown.gap == "not_run" else shown.gap,
        seen_version=file.version,
    )
    try:
        with db.begin_nested():
            db.add(row)
            db.flush()
            started = work.start(db, file, user, agents) if agents else work.Started()
            row.parts = {
                **{str(r.agent): {"run_id": str(r.id)} for r in started.runs},
                **{str(a): {"state": "failed", "reason": why} for a, why in started.refused},
                **{name: {"state": "waiting"} for name in ("playbook", "summary") if name in asked},
            }
            _record(
                db, row, "Started the AI check: " + ", ".join(WORDS[p] for p in body.parts), user
            )
    except IntegrityError:
        raise work.Refused(ALREADY) from None
    return row, [r.id for r in started.runs]


def _save(row: AiCheck, name: str, state: str, reason: str | None = None) -> None:
    row.parts = {**row.parts, name: {"state": state, "reason": reason}}


def _end(db: Session, row: AiCheck, file: Submission, reason: str) -> None:
    row.finished_at = datetime.now(UTC)
    row.score_after, row.flags_after = _score(db, file)
    runs = coverage.runs_of(db, [row])
    failed = []
    for name, part in row.parts.items():
        if part.get("state") in ("working", "waiting"):
            _save(row, name, "failed", reason)
        run = runs.get(part.get("run_id"))
        if row.parts[name].get("state") == "failed" or (
            run and run.status != AgentRunStatus.FINISHED
        ):
            failed.append(WORDS[name])
    db.flush()
    coverage.settle(db, file, coverage.checks_of(db, file))
    words = "The AI check is not complete" if failed or row.gap else "The AI check is done"
    if failed:
        words += ": " + ", ".join(failed) + " did not finish"
    _record(db, row, words)
    db.flush()


def reap(db: Session, file: Submission) -> list[AiCheck]:
    checks = coverage.checks_of(db, file)
    # Imported runs have a closed history row without a snapshot of the flag counts.
    imported = tuple(
        uuid.UUID(p["run_id"])
        for c in checks
        if c.flags_before is None
        for p in c.parts.values()
        if "run_id" in p
    )
    if imported or (checks and not checks[0].finished_at):
        work.reap(db, file.organisation_id, interrupted=imported)
    if checks and not checks[0].finished_at:
        row = checks[0]
        runs = coverage.runs_of(db, [row]).values()
        if not any(r.status == AgentRunStatus.WORKING for r in runs):
            # Giving up a run does not buy the abandoned check another ten minutes.
            ended = [
                r.finished_at for r in runs if r.finished_at and r.failure != work.LEFT_WORKING
            ]
            cutoff = datetime.now(UTC) - LEFT_AFTER
            if (
                max([row.updated_at, *ended]) < cutoff
                and (pair := _locked(db, row.id))
                and pair[1].updated_at < cutoff
            ):
                _end(db, pair[1], pair[0], LEFT)
    return checks


def reap_left(db: Session, *files: ColumnElement[bool]) -> int:
    """End the checks the workbench left on these files when it stopped, before anybody says
    how the files stand; returns how many have ended. It locks those files: whoever needs the
    follow-up lock too takes that one after them, as a deletion does. The caller commits."""
    left = AiCheck.finished_at.is_(None) & (AiCheck.updated_at < datetime.now(UTC) - LEFT_AFTER)
    found = select(Submission).join(AiCheck, AiCheck.submission_id == Submission.id)
    old = db.scalars(found.where(left, *files).order_by(Submission.id)).all()
    return sum(c.finished_at is not None for file in old for c in reap(db, file)[:1])


def reap_job(db: Session, organisation: Organisation, as_of: date) -> dict[str, int]:
    """Tick job (`JOBS`), before the standing picture: a step of its own, so that no file is
    locked while the picture waits for the follow-up lock."""
    if not switch.is_on(db, organisation.id):
        return {"ended": 0, "switched_off": 1}
    return {"ended": reap_left(db, Submission.organisation_id == organisation.id)}


def _summary_current(db: Session, file: Submission) -> bool | None:
    saved = summary.current(db, file)
    if saved is None:
        return None
    return not (saved.stale_since or summary.changed_sources(db, file, saved))


def _follows(db: Session, file: Submission, row: AiCheck, name: str) -> bool:
    if name not in row.inputs["follow"]:
        return False
    if name == "summary":
        return _summary_current(db, file) is False
    results = {run.web_result_id for run in coverage.runs_of(db, [row]).values()}
    return any(f.result_id in results for f in spotting.findings(db, file))


def _locked(db: Session, check_id: uuid.UUID) -> tuple[Submission, AiCheck] | None:
    current = db.get(AiCheck, check_id)
    if not current:
        return None
    file = db.get(
        Submission,
        current.submission_id,
        with_for_update={"of": Submission},
        populate_existing=True,
    )
    row = db.get(AiCheck, check_id, with_for_update=True, populate_existing=True)
    if not file or not row or row.finished_at:
        return None
    return file, row


class _Stopped(Exception):
    pass


def _run(db: Session, file: Submission, row: AiCheck, name: str) -> None:
    key = row.id

    def after_answer(more: bool = False) -> None:
        # No lock across a model call. A decision, deletion or timeout can win the race.
        pair = _locked(db, key)
        if not pair or pair[0].stage != Stage.IN_REVIEW:
            raise _Stopped
        if more:
            row.updated_at = datetime.now(UTC)
            db.commit()

    try:
        if name == "playbook":
            reading = spotting.read(db, file, after_answer=after_answer)
            if reading and reading.changed:
                spotting.rescore(db, file)
        else:
            summary.write(
                db, file, db.get_one(User, row.started_by_user_id), before_store=after_answer
            )
        _save(row, name, "done")
    except spotting.NotRead as exc:
        # read has already logged the unsuccessful reading under the same lock.
        _save(row, name, "failed", str(exc))
    except _Stopped:
        raise
    except Exception as exc:
        db.rollback()
        after_answer()
        known = isinstance(exc, (llm.ModelError, llm.ModelUnavailable, summary.NothingKept))
        _save(row, name, "failed", str(exc) if known else "It stopped unexpectedly")


def finish(check_id: uuid.UUID, sessions: work.Sessions = work.new_session) -> None:
    for name in ("playbook", "summary"):
        with sessions() as db:
            pair = _locked(db, check_id)
            if not pair or pair[0].stage != Stage.IN_REVIEW:
                break
            file, row = pair
            if name not in row.parts and not _follows(db, file, row, name):
                continue
            _save(row, name, "working")
            db.commit()
            if not db.get(AiCheck, check_id, populate_existing=True) or row.finished_at:
                return
            if not db.get(Submission, row.submission_id, populate_existing=True):
                return
            if file.stage != Stage.IN_REVIEW:
                break
            try:
                _run(db, file, row, name)
            except _Stopped:
                db.commit()
                break
            db.commit()
    with sessions() as db:
        if pair := _locked(db, check_id):
            _end(db, pair[1], pair[0], STOPPED)
            db.commit()
