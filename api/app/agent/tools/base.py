"""What every tool shares: who it runs as, the run's ledger, its pages and its refusals.

A tool runs inside the organisation and with the permissions of the person who started
the run, checked at each call (A4): it calls the function the screen's own route calls
and checks the permission that route requires. Another organisation's record answers as
not found; what the person may not read is "not available to the person who started this
run". Every answer is text, in short pages of a fixed size; a document's page is whole.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.agent import kinds
from app.agent.ledger import Ledger
from app.auth.permissions import Permission, has_permission
from app.enums import AgentKind, AgentRunStatus
from app.models import AgentRun, ConfigVersion, Submission, User
from app.workflow import agent as agent_actions

# Items in one page of a tool's answer. A constant: the cost of a run, not its safety.
PAGE_ITEMS = 20

NOT_AVAILABLE = "Not available to the person who started this run"


class Refused(Exception):
    """A call the tool will not answer, in words the agent reads. `not_available` marks a
    refusal for want of a permission, which the step reports."""

    def __init__(self, words: str, *, not_available: bool = False) -> None:
        super().__init__(words)
        self.words = words
        self.not_available = not_available


@dataclass
class ToolContext:
    """One call's world: its own database session, the run and its ledger."""

    db: Session
    run_id: uuid.UUID
    organisation_id: uuid.UUID
    submission_id: uuid.UUID
    user_id: uuid.UUID
    agent: AgentKind
    skill_version_id: uuid.UUID
    web_enabled: bool
    ledger: Ledger
    model: str

    def user(self, permission: Permission) -> User:
        """The person who started the run, if they still may do what the route allows."""
        user = self.db.get(User, self.user_id)
        if user is None or not user.is_active or user.organisation_id != self.organisation_id:
            raise Refused(NOT_AVAILABLE, not_available=True)
        if not has_permission(user.role_keys, permission):
            raise Refused(f"{NOT_AVAILABLE} ({permission.value})", not_available=True)
        return user

    def submission(self, user: User) -> Submission:
        """The run's submission, found as the screen finds it: inside the person's
        organisation, else not found."""
        submission = self.db.get(Submission, self.submission_id)
        if submission is None or submission.organisation_id != user.organisation_id:
            raise Refused("Submission not found")
        return submission

    def active_submission(self, run: AgentRun | None) -> Submission:
        """Stateless turns resend earlier answers, so access must still cover this run."""
        if (
            run is None
            or run.id != self.run_id
            or run.organisation_id != self.organisation_id
            or run.requested_by_user_id != self.user_id
            or run.submission_id != self.submission_id
            or run.skill_version_id != self.skill_version_id
            or run.agent != self.agent
            or run.status != AgentRunStatus.WORKING
        ):
            raise Refused("The agent run is no longer available")
        self.user(Permission.AGENT_RUN)
        submission = self.submission(self.user(Permission.SUBMISSION_READ))
        if submission.stage not in agent_actions.STAGES or not kinds.lines_for(
            self.agent, submission.lines
        ):
            raise Refused("The submission is no longer available for this review")
        return submission

    def skill_version(self) -> ConfigVersion:
        version = self.db.get(ConfigVersion, self.skill_version_id)
        if version is None or version.organisation_id != self.organisation_id:
            raise Refused("The skill files this run started under are not found")
        return version


Handler = Callable[[ToolContext, dict[str, Any]], str]


@dataclass(frozen=True)
class Tool:
    """One of the fourteen tools: its definition for the platform, the step it counts
    for (None: every step, as the skills do) and its handler."""

    name: str
    description: str
    input_schema: dict[str, Any]
    step: int | None
    handler: Handler
    web: bool = False  # given only when the organisation's web switch is on

    def platform(self) -> dict[str, Any]:
        return {
            "type": "custom",
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }


def schema(properties: dict[str, Any], required: tuple[str, ...] = ()) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(required),
        "additionalProperties": False,
    }


PAGE = {"type": "integer", "minimum": 1, "description": "Which page of the answer; 1 first"}


def text(value: Any) -> str:
    """A value as an answer shows it: JSON for structure, missing as "unknown"."""
    return json.dumps(value, default=_plain, ensure_ascii=False, separators=(", ", ": "))


def _plain(value: Any) -> Any:
    if isinstance(value, uuid.UUID):
        return None  # a database id is never served
    return str(value)


def paged(header: dict[str, Any], items: list[Any], page: Any) -> str:
    """One page of `items` under `header`, saying which page of how many."""
    number = int(page or 1)
    pages = max(1, -(-len(items) // PAGE_ITEMS))
    if not 1 <= number <= pages:
        raise Refused(f"There are {pages} pages; there is no page {number}")
    start = (number - 1) * PAGE_ITEMS
    return text(
        {
            **header,
            "page": number,
            "pages": pages,
            "items": items[start : start + PAGE_ITEMS],
        }
    )


def known(value: Any) -> Any:
    """Missing is not zero: a value not held reads "unknown"."""
    return "unknown" if value is None else value
