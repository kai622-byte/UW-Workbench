"""Actions on property (contract section 3, `m2i-property`): fetch the hazard and crime
grades for the premises, or fetch them again, on a submission with a property or a
general liability line (a rule on a premises may be about either, depth contract 4.4).

It takes a person and decides nothing about the submission.
"""

from __future__ import annotations

from app.auth.permissions import Permission
from app.enums import Stage
from app.models import Submission
from app.property.values import gradable, present_locations
from app.workflow.core import Action

REQUEST_LOCATION_GRADES = Action(
    "request_location_grades",
    "Look up hazard and crime grades",
    Permission.OUTSIDE_DATA_REQUEST,
    needs_person=True,
)


def actions(submission: Submission) -> list[Action]:
    # Only premises a person has not removed are graded.
    if (
        submission.stage == Stage.IN_REVIEW
        and gradable(submission)
        and present_locations(submission)
    ):
        return [REQUEST_LOCATION_GRADES]
    return []
