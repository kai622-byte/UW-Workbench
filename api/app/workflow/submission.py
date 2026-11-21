"""Actions on a submission at any stage: assigning it and adding notes."""

from __future__ import annotations

from app.auth.permissions import Permission
from app.models import Submission
from app.workflow.core import ENDED_STAGES, Action
from app.workflow.ownership import may_claim

ASSIGN = Action("assign", "Assign underwriter", Permission.SUBMISSION_ASSIGN, needs_person=False)
CLAIM = Action(
    "claim", "Assign to me", Permission.SUBMISSION_CLAIM, needs_person=True, refuse=may_claim
)
ADD_NOTE = Action("add_note", "Add note", Permission.SUBMISSION_NOTE, needs_person=True)


def actions(submission: Submission) -> list[Action]:
    if submission.stage in ENDED_STAGES:
        return [ADD_NOTE]
    return [ASSIGN, CLAIM, ADD_NOTE]
