"""The parts of a file covered by earlier checks (depth contract section 24)."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from app.agent import kinds
from app.enums import AgentKind, AgentRunStatus, Stage
from app.guide import playbook, spotting
from app.models import AgentRun, AiCheck, Score, Submission
from app.rules.industry import current_appetite_version

if TYPE_CHECKING:
    from app.workflow.moves import Move

GAPS = {
    "insured": "The insured changed after the AI check.",
    "documents": "The documents changed after the AI check.",
    "lines": "A line was added after the AI check.",
    "playbook": "A new playbook was approved after the AI check.",
    "findings": "New findings from outside sources arrived after the AI check.",
    "passages": "Other parts of the playbook apply to this file since the AI check.",
}


def inputs(db: Session, submission: Submission) -> dict[str, Any]:
    return {
        "insured": str(submission.insured_id),
        "documents": sorted(str(d.id) for d in spotting.documents(db, submission) if d.pages),
        "lines": sorted(set(submission.lines) - submission.dropped),
    }


def checks_of(db: Session, submission: Submission) -> list[AiCheck]:
    return list(
        db.scalars(
            select(AiCheck)
            .where(
                AiCheck.organisation_id == submission.organisation_id,
                AiCheck.submission_id == submission.id,
            )
            .order_by(AiCheck.started_at.desc())
        )
    )


def runs_of(db: Session, checks: list[AiCheck]) -> dict[str, AgentRun]:
    ids = [uuid.UUID(p["run_id"]) for row in checks for p in row.parts.values() if "run_id" in p]
    if not ids:
        return {}
    return {
        str(r.id): r
        for r in db.scalars(
            select(AgentRun).where(
                AgentRun.organisation_id == checks[0].organisation_id,
                AgentRun.submission_id == checks[0].submission_id,
                AgentRun.id.in_(ids),
            )
        )
    }


def changed(now: dict[str, Any], then: dict[str, Any]) -> str | None:
    for key in ("insured", "documents"):
        if now[key] != then[key]:
            return key
    return "lines" if set(now["lines"]).difference(then["lines"]) else None


def covered(
    agent: AgentKind, now: dict[str, Any], checks: list[AiCheck], runs: dict[str, AgentRun]
) -> bool:
    # A failed repeat does not retire the last successful run.
    for row in checks:
        key = row.parts.get(agent, {}).get("run_id")
        if (
            key
            and (run := runs.get(key))
            and run.status == AgentRunStatus.FINISHED
            and (not run.input_digest or run.accepted_at)
        ):
            return changed(now, row.inputs) is None
    return False


def playbook_covers(checks: list[AiCheck], now: dict[str, Any]) -> bool | None:
    """A decided file may have fewer papers. None means no finished playbook reading."""
    row = next((c for c in checks if c.parts.get("playbook", {}).get("state") == "done"), None)
    if row is None:
        return None
    return checks[0].gap in (None, "documents") and set(now["documents"]).issubset(
        row.inputs["documents"]
    )


def settle(
    db: Session,
    submission: Submission,
    checks: list[AiCheck],
    *,
    leaving: bool = False,
    cache: bool = True,
) -> str | None:
    row = checks[0]
    if not leaving and (
        row.finished_at is None
        or (
            submission.stage not in (Stage.TRIAGED, Stage.IN_REVIEW)
            and row.seen_version is not None
        )
    ):
        reason = row.gap
        if row.finished_at and reason in (None, "documents"):
            read = playbook_covers(checks, inputs(db, submission))
            if read is not None:
                reason = None if read else "documents"
        if cache and row.finished_at:
            row.gap = reason
            row.seen_version = submission.version
            row.seen_playbook_id, row.seen_appetite_id = guides(db, submission.organisation_id)
        return reason
    current = guides(db, submission.organisation_id)
    now = inputs(db, submission)
    runs = runs_of(db, checks)
    reason = changed(now, row.inputs) or spotting.gap(db, submission)
    if not reason and (
        spotting.unchecked(db, submission)
        or any(not covered(agent, now, checks, runs) for agent in kinds.agents_for(now["lines"]))
    ):
        reason = "incomplete"
    if cache:
        row.gap = reason
        row.seen_version = submission.version
        row.seen_playbook_id, row.seen_appetite_id = current
    return reason


def guides(db: Session, org: uuid.UUID) -> tuple[uuid.UUID | None, uuid.UUID | None]:
    book, appetite = playbook.current(db, org), current_appetite_version(db, org)
    return (book.id if book else None, appetite.id if appetite else None)


def stale(
    row: AiCheck, file: Submission, current: tuple[uuid.UUID | None, uuid.UUID | None]
) -> bool:
    return (
        row.seen_version != file.version or (row.seen_playbook_id, row.seen_appetite_id) != current
    )


def labels(
    db: Session, org: uuid.UUID, rows: list[tuple[Submission, Score | None]]
) -> dict[uuid.UUID, str]:
    files = {
        s.id: s for s, score in rows if score and score.value is not None and score.structure == 2
    }
    result = dict.fromkeys(files, "preliminary")
    latest = db.scalars(
        select(AiCheck)
        .where(AiCheck.organisation_id == org, AiCheck.submission_id.in_(files))
        .ext(distinct_on(AiCheck.submission_id))
        .order_by(AiCheck.submission_id, AiCheck.started_at.desc())
    ).all()
    if latest:
        current = guides(db, org)
        for row in latest:
            file = files[row.submission_id]
            gap = row.gap
            if stale(row, file, current):
                # A second queue can compute its answer without waiting to cache it.
                locked = db.scalar(
                    select(AiCheck.id)
                    .where(AiCheck.organisation_id == org, AiCheck.id == row.id)
                    .with_for_update(skip_locked=True)
                )
                gap = settle(db, file, checks_of(db, file), cache=locked is not None)
            if not gap:
                result[file.id] = "recalculated"
    return result


def on_stage(db: Session, submission: Submission, move: Move) -> None:
    if move.moved_from != Stage.IN_REVIEW:
        return
    db.flush()
    db.refresh(submission, ["stage", "version"], with_for_update=True)
    if checks := checks_of(db, submission):
        db.refresh(checks[0], with_for_update=True)
        settle(db, submission, checks, leaving=True)
