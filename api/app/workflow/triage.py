"""Actions at triage (contract section 3): move on to review, send on a submission that
needs information, enter a missing value, decline, withdraw, re-score.

The workbench suggests a decline and never declines: declining and withdrawing are a
person's, with a reason, logged. Sending on a submission that needs information takes a
manager or the CUO and a reason. Moving on to review takes no reason.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app import decisions
from app.auth.permissions import Permission
from app.enums import DecisionKind, ScoreState, Stage
from app.models import Score, Submission, User
from app.workflow.core import Action
from app.workflow.ownership import assigned_to_you

MOVE_TO_REVIEW = Action(
    "move_to_review",
    "Move on to review",
    Permission.TRIAGE_DECIDE,
    needs_person=True,
    refuse=assigned_to_you,
)
SEND_ON = Action(
    "send_on_to_review",
    "Send on to review without the missing information",
    Permission.TRIAGE_SEND_ON,
    needs_person=True,
    refuse=assigned_to_you,
)
ENTER_VALUE = Action(
    "enter_value", "Enter a missing value", Permission.FACT_REVIEW, needs_person=True
)
DECLINE = Action(
    "decline", "Decline", Permission.TRIAGE_DECIDE, needs_person=True, refuse=assigned_to_you
)
WITHDRAW = Action(
    "withdraw", "Withdraw", Permission.TRIAGE_DECIDE, needs_person=True, refuse=assigned_to_you
)
DROP_LINE = Action(
    "drop_line",
    "Drop a line, with a reason",
    Permission.TRIAGE_DECIDE,
    needs_person=True,
    refuse=assigned_to_you,
)
RESTORE_LINE = Action(
    "restore_line",
    "Restore a line",
    Permission.TRIAGE_DECIDE,
    needs_person=True,
    refuse=assigned_to_you,
)
RESCORE = Action(
    "rescore",
    "Re-score against the current versions",
    Permission.TRIAGE_RESCORE,
    needs_person=False,
)

_WITHDRAWABLE = (
    Stage.RECEIVED,
    Stage.EXTRACTED,
    Stage.CLEARED,
    Stage.TRIAGED,
    Stage.IN_REVIEW,
)
_SCORED = (Stage.TRIAGED, Stage.IN_REVIEW)


class Refused(ValueError):
    """Why a triage decision cannot be made, in words for the person who tried."""


class NotYours(Refused):
    """The file is not this person's to give the value on (409, as the action is)."""


def _score(submission: Submission) -> Score | None:
    from sqlalchemy.orm import object_session

    from app.triage.score import current_score

    db = object_session(submission)
    return current_score(db, submission) if db is not None else None


def actions(submission: Submission) -> list[Action]:
    found: list[Action] = []
    if submission.stage == Stage.TRIAGED:
        score = _score(submission)
        state = score.state if score else None
        if state in (ScoreState.SCORED, ScoreState.DECLINE_SUGGESTED):
            found.append(MOVE_TO_REVIEW)
        if state == ScoreState.NEEDS_INFORMATION:
            found.append(SEND_ON)
    if submission.stage in _SCORED:
        found += [ENTER_VALUE, DECLINE]
        remaining = [x for x in submission.lines if x not in submission.dropped]
        if len(remaining) > 1:
            found.append(DROP_LINE)
        if submission.dropped:
            found.append(RESTORE_LINE)
    if submission.stage in _WITHDRAWABLE:
        found.append(WITHDRAW)
    if submission.stage in _SCORED:
        found.append(RESCORE)
    return found


def _reason(reason: str | None) -> str:
    text = (reason or "").strip()
    if not text:
        raise Refused("A reason is required")
    return text


def move_to_review(
    db: Session, submission: Submission, user: User, note: str | None = None
) -> None:
    from app.workflow import moves

    text = (note or "").strip() or None
    moves.move_stage(db, submission, Stage.IN_REVIEW, user=user, reason=text)


def send_on_to_review(db: Session, submission: Submission, user: User, reason: str | None) -> None:
    """Send a submission that needs information on to review, with a reason (P1)."""
    from app.workflow import moves

    text = _reason(reason)
    moves.move_stage(
        db,
        submission,
        Stage.IN_REVIEW,
        user=user,
        reason=f"sent on without the missing information: {text}",
    )


def decline(db: Session, submission: Submission, user: User, reason: str | None) -> None:
    """A person declines the submission, with a reason. Only ever a person (C6)."""
    from app.workflow import moves

    moves.move_stage(db, submission, Stage.DECLINED, user=user, reason=_reason(reason))


def withdraw(db: Session, submission: Submission, user: User, reason: str | None) -> None:
    from app.workflow import moves

    moves.move_stage(db, submission, Stage.WITHDRAWN, user=user, reason=_reason(reason))


def enter_value(
    db: Session, submission: Submission, user: User, path: str, value: Any, estimated: bool = False
) -> None:
    """Give a missing value through the contract's `enter_value`, then score again under
    the versions the submission was triaged under, so the answer shows the new score. A
    line's expiring premium is the assigned underwriter's to give (depth contract T10)."""
    from app import facts
    from app.triage import run
    from app.workflow import ownership

    if ownership.gives_expiring_premium(path):
        refused = ownership.may_give_expiring_premium(submission, user)
        if refused:
            raise Refused(refused)
    try:
        facts.enter_value(db, submission, path, value, user, estimated)
    except facts.PremiumRefused as exc:
        raise NotYours(str(exc)) from None
    except facts.ValueRefused as exc:
        raise Refused(str(exc)) from None
    db.flush()
    run.rerun_kept(db, submission, user)


def rescore(db: Session, submission: Submission, user: User) -> None:
    from app.triage import run

    try:
        if run.rescore(db, submission, user) is not None:
            decisions.clear_stale(submission, DecisionKind.TRIAGE)
    except run.NotReady as exc:
        raise Refused(str(exc)) from None


def drop_line(
    db: Session, submission: Submission, user: User, line: str, reason: str | None
) -> None:
    """Drop one line with a reason (DP10); never the last, which is a decline."""
    from app.risk import ask
    from app.triage import lines

    try:
        lines.drop(db, submission, user, line, reason)
        ask.tick_off(db, submission)
    except lines.Refused as exc:
        raise Refused(str(exc)) from None


def restore_line(db: Session, submission: Submission, user: User, line: str) -> None:
    from app.triage import lines

    try:
        lines.restore(db, submission, user, line)
    except lines.Refused as exc:
        raise Refused(str(exc)) from None
