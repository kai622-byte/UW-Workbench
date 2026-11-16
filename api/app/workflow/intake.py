"""Actions at intake and extraction: reviewing what was read, managing documents."""

from __future__ import annotations

from app.auth.permissions import Permission
from app.models import Submission
from app.workflow.core import ENDED_STAGES, Action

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


def actions(submission: Submission) -> list[Action]:
    if submission.stage in ENDED_STAGES:
        return []
    return [REVIEW_FACTS, MANAGE_DOCUMENTS]
