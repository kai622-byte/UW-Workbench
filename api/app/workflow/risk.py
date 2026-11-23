"""Actions in risk analysis (contract section 3, `m2d-risk`; depth contract section 3,
`m5d-risk`): ask an outside source and hide one of its findings; say who the file waits
on, for what and by when, or clear it; exclude a claim or include it again; add a claim
by hand; have the summary written again; write a draft for the broker and copy it.

Each takes a person. None decides anything about the submission.
"""

from __future__ import annotations

from app.auth.permissions import Permission
from app.enums import Stage
from app.models import Submission
from app.workflow.core import Action

REQUEST_OUTSIDE_DATA = Action(
    "request_outside_data",
    "Look up workplace safety history",
    Permission.OUTSIDE_DATA_REQUEST,
    needs_person=True,
)
HIDE_FINDING = Action(
    "hide_finding",
    "Hide or show an outside finding",
    Permission.OUTSIDE_DATA_REQUEST,
    needs_person=True,
)
SET_WAITING_ON = Action(
    "set_waiting_on",
    "Say who the file waits on, for what and by when; clear it",
    Permission.SUBMISSION_NOTE,
    needs_person=True,
)
COPY_DRAFT = Action(
    "copy_draft",
    "Write a draft for the broker from a template, and mark it copied",
    Permission.SUBMISSION_NOTE,
    needs_person=True,
)
EXCLUDE_CLAIM = Action(
    "exclude_claim",
    "Exclude a claim, or include it again",
    Permission.FACT_REVIEW,
    needs_person=True,
)
ADD_CLAIM = Action("add_claim", "Add a claim", Permission.FACT_REVIEW, needs_person=True)
WRITE_SUMMARY = Action(
    "write_summary", "Write the summary again", Permission.SUMMARY_WRITE, needs_person=True
)

_WAITABLE = (
    Stage.EXTRACTED,
    Stage.CLEARED,
    Stage.TRIAGED,
    Stage.IN_REVIEW,
    Stage.READY_FOR_RATING,
)
_LOSS_HISTORY = (Stage.EXTRACTED, Stage.CLEARED, Stage.TRIAGED, Stage.IN_REVIEW)


def actions(submission: Submission) -> list[Action]:
    found: list[Action] = []
    if submission.stage in _WAITABLE:
        found += [SET_WAITING_ON, COPY_DRAFT]
    if submission.stage in _LOSS_HISTORY:
        if submission.losses:
            found.append(EXCLUDE_CLAIM)
        found.append(ADD_CLAIM)
    if submission.stage == Stage.TRIAGED:
        # While triaged only a web finding can be hidden (depth contract 17, section 3):
        # the route refuses any other.
        found.append(HIDE_FINDING)
    if submission.stage == Stage.IN_REVIEW:
        found += [REQUEST_OUTSIDE_DATA, HIDE_FINDING, WRITE_SUMMARY]
    return found
