"""Stages and the actions allowed next (design decision 7).

Each stage's actions live in their own file in this package. `STAGE_FILES` lists
them in the order their actions are shown; a lane adds its stage's file with one
line there. Everything else is in `core.py`.
"""

from __future__ import annotations

from importlib import import_module

from app.models import Submission, User
from app.workflow import core, version
from app.workflow.core import (
    ENDED_STAGES,
    OPEN_STAGES,
    STAGE_LABELS,
    Action,
    AllowedAction,
    StageActions,
)

STAGE_FILES = (
    "submission",  # assign, claim, notes: any stage
    "intake",  # review what was read, manage documents
    "clearance",  # resolve a clearance flag, set or clear the renewal mark
    "triage",  # move on to review, send on, enter a value, decline, withdraw, re-score
    "rows",  # add, remove or restore a row by hand (DP12): every kind, one action each way
    "risk",  # outside data, waiting on the broker, the loss history, the summary
    "handoff",  # adjust endorsements, hand off ready for rating, record an outcome
    "property",  # hazard and crime grades for the premises
    "playbook",  # confirm or dismiss a flag the model spotted for the playbook
    "agent",  # run an underwriter agent, hide or show one of its findings
)

# Work a lane does when a submission changes stage, as "module:function"; each is
# called as function(db, submission, move) after the move has committed
# (`app.workflow.moves`). A lane adds its listener with one line.
STAGE_LISTENERS: tuple[str, ...] = (
    "app.clearance.engine:on_stage",  # clearance runs on entering extracted
    "app.triage.run:on_stage",  # triage runs on entering cleared
    "app.risk.summary:on_stage",  # the summary is written on entering in review
    "app.handoff.endorsements:on_stage",  # endorsements are recommended on entering in review
    "app.guide.spotting:on_stage",  # the documents are read for the playbook on entering review
)

STAGES: tuple[StageActions, ...] = tuple(
    import_module(f"app.workflow.{name}").actions for name in STAGE_FILES
)


def allowed_actions(submission: Submission, user: User) -> list[AllowedAction]:
    return core.allowed_actions(STAGES, submission, user)


def ensure_allowed(submission: Submission, user: User, action: Action) -> str | None:
    """Return None if `user` may take `action` now, otherwise the reason they may not.

    Raises `version.FileChanged` (409 `file_changed`) first when the request was drawn
    from another version of the submission (DP18)."""
    version.check(submission)
    for candidate in allowed_actions(submission, user):
        if candidate.name == action.name:
            return candidate.reason
    return f"Not available while the submission is {STAGE_LABELS[submission.stage].lower()}"


__all__ = [
    "ENDED_STAGES",
    "OPEN_STAGES",
    "STAGE_LABELS",
    "STAGE_LISTENERS",
    "Action",
    "AllowedAction",
    "allowed_actions",
    "ensure_allowed",
]
