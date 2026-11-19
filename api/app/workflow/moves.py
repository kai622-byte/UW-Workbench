"""Every stage change goes through `move_stage` (contract section 3).

It sets the stage and logs the move in the caller's transaction. Once that commits,
the lanes listed in `STAGE_LISTENERS` (`app/workflow/__init__.py`) each run for the
submission in a session of their own (`app.listeners`): that is how one stage starts
the next without a lane editing another lane's file.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app import activity, listeners
from app.enums import ActorType, Stage
from app.models import Submission, User


@dataclass(frozen=True)
class Move:
    """What a stage listener is told."""

    moved_from: Stage
    moved_to: Stage


def move_stage(
    db: Session,
    submission: Submission,
    to: Stage,
    *,
    user: User | None = None,
    actor_label: str | None = None,
    reason: str | None = None,
) -> None:
    """Move `submission` to `to`, logged as `user`'s doing or, with no user, the system's
    under `actor_label`. A reason, when the move needs one, is logged with it."""
    from app.workflow import ENDED_STAGES, STAGE_LABELS, STAGE_LISTENERS

    moved_from = submission.stage
    if moved_from == to:
        return
    submission.stage = to
    submission.stage_entered_at = datetime.now(UTC)
    # Completed is the hand-off, closed the ending (DP1); the event is written with the log.
    if to == Stage.READY_FOR_RATING:
        submission.completed_at = submission.stage_entered_at
    if to in ENDED_STAGES:
        submission.closed_at = submission.stage_entered_at
    summary = f"Moved to {STAGE_LABELS[to].lower()}"
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="submission.stage_changed",
        subject_type="submission",
        subject_id=submission.id,
        submission_id=submission.id,
        summary=f"{summary}: {reason}" if reason else summary,
        user=user,
        actor_type=None if user else ActorType.SYSTEM,
        actor_label=None if user else (actor_label or "workflow"),
        details={
            "from_stage": moved_from.value,
            "to_stage": to.value,
            **({"reason": reason} if reason else {}),
        },
    )
    listeners.queue(
        db,
        [
            listeners.Pending(
                target, submission.id, submission.organisation_id, Move(moved_from, to)
            )
            for target in STAGE_LISTENERS
        ],
    )
