"""Actions on the flags a model spotted for the playbook (depth contract section 3,
`m5h-playbook`): confirm one, or dismiss it with a reason, while the submission is
triaged or in review. Either writes the event and scores again; neither declines or
moves anything.
"""

from __future__ import annotations

from app.auth.permissions import Permission
from app.enums import Stage
from app.models import Submission
from app.workflow.core import Action

CONFIRM_FLAG = Action(
    "confirm_flag", "Confirm a flag the model spotted", Permission.FACT_REVIEW, needs_person=True
)
DISMISS_FLAG = Action(
    "dismiss_flag",
    "Dismiss a flag the model spotted, with a reason",
    Permission.FACT_REVIEW,
    needs_person=True,
)

STAGES = (Stage.TRIAGED, Stage.IN_REVIEW)


def actions(submission: Submission) -> list[Action]:
    if submission.stage in STAGES:
        return [CONFIRM_FLAG, DISMISS_FLAG]
    return []
