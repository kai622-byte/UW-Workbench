"""Actions on a submission at any stage: assigning it and adding notes."""

from __future__ import annotations

from app.auth.permissions import Permission
from app.models import Submission, User
from app.workflow.core import ENDED_STAGES, Action


def _already_yours(submission: Submission, user: User) -> str | None:
    if submission.assigned_underwriter_id == user.id:
        return "Already assigned to you"
    return None


ASSIGN = Action("assign", "Assign underwriter", Permission.SUBMISSION_ASSIGN, needs_person=False)
CLAIM = Action(
    "claim", "Assign to me", Permission.SUBMISSION_CLAIM, needs_person=True, refuse=_already_yours
)
ADD_NOTE = Action("add_note", "Add note", Permission.SUBMISSION_NOTE, needs_person=True)


def actions(submission: Submission) -> list[Action]:
    if submission.stage in ENDED_STAGES:
        return [ADD_NOTE]
    return [ASSIGN, CLAIM, ADD_NOTE]
