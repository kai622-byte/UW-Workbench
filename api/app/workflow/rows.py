"""Rows added, removed and restored by hand (depth contract DP12 and section 3): a
premises, a building, an exposure row, an earlier year, an underlying policy, a vehicle
group, a vehicle and a named insured. One action each way; the request names the kind of
row (`app.rows.KINDS`). Allowed from extracted to in review, to a person who reviews
values. None decides anything about the submission.
"""

from __future__ import annotations

from app.auth.permissions import Permission
from app.enums import Stage
from app.models import Submission
from app.workflow.core import Action

ADD_ROW = Action("add_row", "Add a row", Permission.FACT_REVIEW, needs_person=True)
REMOVE_ROW = Action(
    "remove_row", "Remove a row, with a reason", Permission.FACT_REVIEW, needs_person=True
)
RESTORE_ROW = Action(
    "restore_row", "Restore a removed row", Permission.FACT_REVIEW, needs_person=True
)

_STAGES = (Stage.EXTRACTED, Stage.CLEARED, Stage.TRIAGED, Stage.IN_REVIEW)


def actions(submission: Submission) -> list[Action]:
    if submission.stage in _STAGES:
        return [ADD_ROW, REMOVE_ROW, RESTORE_ROW]
    return []
