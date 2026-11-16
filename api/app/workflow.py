"""Stages and the actions allowed next (design decision 6).

Every submission response carries the list this module computes. The web app
and, from M7, the agent read that list instead of guessing from the stage.
Each milestone adds its actions here.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.auth.permissions import Permission, has_permission
from app.enums import Stage
from app.models import Submission, User

OPEN_STAGES: tuple[Stage, ...] = (
    Stage.RECEIVED,
    Stage.EXTRACTED,
    Stage.CLEARED,
    Stage.TRIAGED,
    Stage.IN_REVIEW,
    Stage.RATED,
    Stage.QUOTED,
)
ENDED_STAGES: tuple[Stage, ...] = (
    Stage.BOUND,
    Stage.BLOCKED,
    Stage.DECLINED,
    Stage.LOST,
    Stage.WITHDRAWN,
)

STAGE_LABELS: dict[Stage, str] = {
    Stage.RECEIVED: "Received",
    Stage.EXTRACTED: "Extracted",
    Stage.CLEARED: "Cleared",
    Stage.TRIAGED: "Triaged",
    Stage.IN_REVIEW: "In review",
    Stage.RATED: "Rated",
    Stage.QUOTED: "Quoted",
    Stage.BOUND: "Bound",
    Stage.BLOCKED: "Blocked at clearance",
    Stage.DECLINED: "Declined",
    Stage.LOST: "Lost",
    Stage.WITHDRAWN: "Withdrawn",
}


@dataclass(frozen=True)
class Action:
    name: str
    label: str
    permission: Permission
    # True when only a person may take this action; False when the system may also take it
    # under its own rules (for example automatic assignment at triage, from M2).
    needs_person: bool


ASSIGN = Action("assign", "Assign underwriter", Permission.SUBMISSION_ASSIGN, needs_person=False)
CLAIM = Action("claim", "Assign to me", Permission.SUBMISSION_CLAIM, needs_person=True)
ADD_NOTE = Action("add_note", "Add note", Permission.SUBMISSION_NOTE, needs_person=True)
# Confirming or overriding a value is always a person's decision.
REVIEW_FACTS = Action(
    "review_facts", "Confirm or correct extracted values", Permission.FACT_REVIEW, needs_person=True
)
MANAGE_DOCUMENTS = Action(
    "manage_documents",
    "Reclassify or re-read documents",
    Permission.INTAKE_MANAGE,
    needs_person=True,
)


@dataclass(frozen=True)
class AllowedAction:
    name: str
    label: str
    needs_person: bool
    allowed: bool  # for the user asking
    reason: str | None  # why not, when not allowed


def _stage_actions(submission: Submission) -> list[Action]:
    """Actions the submission's current state permits, before looking at who is asking."""
    if submission.stage in ENDED_STAGES:
        return [ADD_NOTE]
    return [ASSIGN, CLAIM, ADD_NOTE, REVIEW_FACTS, MANAGE_DOCUMENTS]


def allowed_actions(submission: Submission, user: User) -> list[AllowedAction]:
    result = []
    for action in _stage_actions(submission):
        reason = None
        if not has_permission(user.role_keys, action.permission):
            reason = "Your role does not allow this"
        elif action is CLAIM and submission.assigned_underwriter_id == user.id:
            reason = "Already assigned to you"
        result.append(
            AllowedAction(action.name, action.label, action.needs_person, reason is None, reason)
        )
    return result


def ensure_allowed(submission: Submission, user: User, action: Action) -> str | None:
    """Return None if `user` may take `action` now, otherwise the reason they may not."""
    for candidate in allowed_actions(submission, user):
        if candidate.name == action.name:
            return candidate.reason
    return f"Not available while the submission is {STAGE_LABELS[submission.stage].lower()}"
