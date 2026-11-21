"""Stages, actions and the allowed-actions list, shared by every stage's file.

Every submission response carries the list `allowed_actions` computes. The web app
reads that list instead of guessing from the stage. Each stage's actions live in
their own file in this package (`intake.py`, `submission.py`, …), listed in
`STAGE_FILES` in `__init__.py`.
"""

from __future__ import annotations

from collections.abc import Callable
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
    Stage.READY_FOR_RATING,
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
    Stage.READY_FOR_RATING: "Ready for rating",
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
    # under its own rules (for example automatic assignment at triage).
    needs_person: bool
    # Why this person may not take it on this submission although their role allows it,
    # or None if they may.
    refuse: Callable[[Submission, User], str | None] | None = None


# Why an action is refused when the role lacks its permission; any other refusal is the
# stage's own, about this submission and this person.
ROLE_REFUSED = "Your role does not allow this"


@dataclass(frozen=True)
class AllowedAction:
    name: str
    label: str
    needs_person: bool
    allowed: bool  # for the user asking
    reason: str | None  # why not, when not allowed
    # Whether the person's role holds the action's permission. False: the screen leaves
    # the action out. True but not allowed: refused on this submission (it is not theirs,
    # say), and the screen says why.
    role_allows: bool


# A stage's file offers this: the actions the submission's current state permits,
# before looking at who is asking.
StageActions = Callable[[Submission], list[Action]]


def allowed_actions(
    stages: tuple[StageActions, ...], submission: Submission, user: User
) -> list[AllowedAction]:
    result = []
    for actions in stages:
        for action in actions(submission):
            reason = None
            role_allows = has_permission(user.role_keys, action.permission)
            if not role_allows:
                reason = ROLE_REFUSED
            elif action.refuse is not None:
                reason = action.refuse(submission, user)
            result.append(
                AllowedAction(
                    action.name,
                    action.label,
                    action.needs_person,
                    allowed=reason is None,
                    reason=reason,
                    role_allows=role_allows,
                )
            )
    return result
