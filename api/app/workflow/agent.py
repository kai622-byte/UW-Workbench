"""Only in review may a person start the AI check. A finding may be hidden earlier."""

from __future__ import annotations

from app.auth.permissions import Permission
from app.enums import Stage
from app.models import Submission
from app.workflow.core import Action

RUN_AGENT = Action(
    "run_agent",
    "Run the AI check",
    Permission.AGENT_RUN,
    needs_person=True,
)
HIDE_AGENT_FINDING = Action(
    "hide_agent_finding",
    "Hide a finding of the agent's with a reason; show it again",
    Permission.AGENT_RUN,
    needs_person=True,
)

STAGES = (Stage.IN_REVIEW,)


def actions(submission: Submission) -> list[Action]:
    if submission.stage in STAGES:
        return [RUN_AGENT, HIDE_AGENT_FINDING]
    return [HIDE_AGENT_FINDING] if submission.stage == Stage.TRIAGED else []
