"""The underwriter agents' actions (depth contract 17, section 3, lane `m5l-agent`): run
an agent, and hide or show one of its findings, while the submission is triaged or in
review. Neither is a deciding action (section 11): running an agent decides nothing, like
asking an outside source, so no refusal is added to `app/workflow/ownership.py`.
"""

from __future__ import annotations

from app.auth.permissions import Permission
from app.enums import Stage
from app.models import Submission
from app.workflow.core import Action

RUN_AGENT = Action(
    "run_agent",
    "Run the underwriter agent (casualty, property, or both as the lines decide)",
    Permission.AGENT_RUN,
    needs_person=True,
)
HIDE_AGENT_FINDING = Action(
    "hide_agent_finding",
    "Hide a finding of the agent's with a reason; show it again",
    Permission.AGENT_RUN,
    needs_person=True,
)

STAGES = (Stage.TRIAGED, Stage.IN_REVIEW)


def actions(submission: Submission) -> list[Action]:
    if submission.stage in STAGES:
        return [RUN_AGENT, HIDE_AGENT_FINDING]
    return []
