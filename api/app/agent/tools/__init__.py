"""The fourteen tools of depth contract 17, and no other (A4). One registry holds each
tool's name, its definition for the platform, the step it counts for and its handler.

A lane may not add a tool: `test_the_tool_list_is_section_17s` holds the list itself.
There is no tool that confirms, corrects or enters a value; moves, declines, withdraws or
hands off a submission; changes a rule, its points or a setting; writes or copies a
draft; asks an outside source; or returns a recorded outcome.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from app.agent.tools import playbook, reading, recording, skills
from app.agent.tools.base import NOT_AVAILABLE, Refused, Tool, ToolContext

log = logging.getLogger(__name__)

# The tools whose refusal means their step's work did not happen.
DECISIVE = ("start_playbook_reading",)

REGISTRY: dict[str, Tool] = {
    tool.name: tool for tool in (*skills.TOOLS, *reading.TOOLS, *recording.TOOLS, *playbook.TOOLS)
}


def given(web_enabled: bool) -> list[Tool]:
    """The tools a run is given: all fourteen, less `record_web_finding` with the web off."""
    return [tool for tool in REGISTRY.values() if web_enabled or not tool.web]


@dataclass(frozen=True)
class Answer:
    text: str
    is_error: bool = False


def call(ctx: ToolContext, name: str, args: dict[str, Any]) -> Answer:
    """Run one call of a tool as the person who started the run. A refusal is an answer
    in words; it is noted for the steps. The caller commits or rolls back."""
    tool = REGISTRY.get(name)
    if tool is None or tool not in given(ctx.web_enabled):
        ctx.ledger.called(name, None, "no such tool")
        return Answer(f"There is no tool {name} on this run", is_error=True)
    try:
        answer = tool.handler(ctx, args if isinstance(args, dict) else {})
    except Refused as exc:
        # A refusal for want of a permission leaves its step not done; so does a refused
        # playbook reading, which is the whole of step 4's work. A reading tool asked for
        # a page that is not there is the agent's slip, not the step's failure.
        refused = None
        if exc.not_available:
            refused = NOT_AVAILABLE
        elif tool.name in DECISIVE:
            refused = exc.words
        ctx.ledger.called(name, tool.step, refused)
        return Answer(exc.words, is_error=True)
    ctx.ledger.called(name, tool.step)
    return Answer(answer)
