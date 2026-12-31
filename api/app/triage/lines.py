"""Dropping a line, and restoring it (depth contract DP10).

A person with `triage:decide` drops one requested line with a reason. The line stays on
the file, marked dropped, and leaves the tier, the score and the missing list; the
decision is recorded (`decision_basis`, kind `line_dropped`) so a later change to the
line's values names it. The last remaining line cannot be dropped: that is a decline.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import activity, decisions
from app.enums import DecisionKind, Line
from app.models import DecisionBasis, Fact, Submission, User
from app.risk import ask
from app.rules.values import LINE_LABELS

DROPPED = "submission.line_dropped"
RESTORED = "submission.line_restored"


class Refused(ValueError):
    """Why a line cannot be dropped or restored, in words for the person who tried."""


def _label(line: str) -> str:
    return LINE_LABELS.get(line, line)


def _line(submission: Submission, line: str) -> str:
    try:
        value = Line(line).value
    except ValueError:
        raise Refused("Unknown line") from None
    if value not in submission.lines:
        raise Refused(f"{_label(value)} is not requested on this submission")
    return value


def _record_basis(db: Session, submission: Submission, user: User) -> None:
    """What the dropped lines rest on: the requested lines and each dropped line's own
    values. One current record covers every dropped line; with none, none is current."""
    if not submission.dropped:
        for basis in db.scalars(
            select(DecisionBasis).where(
                DecisionBasis.organisation_id == submission.organisation_id,
                DecisionBasis.submission_id == submission.id,
                DecisionBasis.decision == DecisionKind.LINE_DROPPED,
                DecisionBasis.current.is_(True),
            )
        ):
            basis.current = False
        return
    reads: set[tuple[str, uuid.UUID, str]] = {("submission", submission.id, "lines")}
    for line in submission.dropped:
        for fact in db.scalars(
            select(Fact).where(
                Fact.organisation_id == submission.organisation_id,
                Fact.submission_id == submission.id,
                Fact.field.like(f"requested_coverage.{line}.%"),
            )
        ):
            reads.add((fact.subject_type, fact.subject_id, fact.field))
    ordered = sorted(reads, key=lambda r: (r[0], str(r[1]), r[2]))
    decisions.record_basis(db, submission, DecisionKind.LINE_DROPPED, ordered, user)


def _rescore(db: Session, submission: Submission, user: User) -> None:
    from app.triage import run

    run.rerun_kept(db, submission, user)


def _lock(db: Session, submission: Submission) -> None:
    """Hold the submission, so two drops at once cannot both pass "not the last line"."""
    db.execute(select(Submission.id).where(Submission.id == submission.id).with_for_update())
    db.refresh(submission)


def drop(db: Session, submission: Submission, user: User, line: str, reason: str | None) -> None:
    """Drop `line` with a reason, then score again under the versions triaged under."""
    _lock(db, submission)
    text = (reason or "").strip()
    if not text:
        raise Refused("A reason is required")
    value = _line(submission, line)
    if value in submission.dropped:
        raise Refused(f"{_label(value)} is already dropped")
    if [x for x in submission.lines if x not in submission.dropped] == [value]:
        raise Refused(
            "The last line cannot be dropped: to end the submission, decline it with a reason"
        )
    submission.dropped_lines = [
        *(submission.dropped_lines or []),
        {
            "line": value,
            "reason": text,
            "user_id": str(user.id),
            "user": user.name,
            "at": datetime.now(UTC).isoformat(),
        },
    ]
    _record_basis(db, submission, user)
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action=DROPPED,
        subject_type="submission",
        subject_id=submission.id,
        submission_id=submission.id,
        summary=f"Dropped {_label(value).lower()}: {text}",
        user=user,
        details={"line": value, "reason": text},
    )
    db.flush()
    _rescore(db, submission, user)
    ask.tick_off(db, submission)


def restore(db: Session, submission: Submission, user: User, line: str) -> None:
    """Bring a dropped line back, then score again."""
    _lock(db, submission)
    value = _line(submission, line)
    if value not in submission.dropped:
        raise Refused(f"{_label(value)} is not dropped")
    submission.dropped_lines = [x for x in submission.dropped_lines if x["line"] != value]
    _record_basis(db, submission, user)
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action=RESTORED,
        subject_type="submission",
        subject_id=submission.id,
        submission_id=submission.id,
        summary=f"Restored {_label(value).lower()}",
        user=user,
        details={"line": value},
    )
    db.flush()
    _rescore(db, submission, user)
