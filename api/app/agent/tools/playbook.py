"""The agents can read existing flags. The check reads the documents after the agents."""

from __future__ import annotations

from typing import Any

from app.agent.tools.base import Refused, Tool, ToolContext, schema, text
from app.agent.tools.reading import flag_items
from app.auth.permissions import Permission
from app.guide import flags, playbook


def start_playbook_reading(ctx: ToolContext, args: dict[str, Any]) -> str:
    user = ctx.user(Permission.FACT_REVIEW)
    submission = ctx.submission(user)
    current = playbook.current(ctx.db, submission.organisation_id)
    if current is None:
        raise Refused("There is no approved playbook yet")
    shown = flags.flags_out(ctx.db, user, submission)
    return text(
        {
            "reading": "not started: the workbench reads the file once every agent has finished",
            "flags": flag_items(ctx, shown),
        }
    )


TOOLS = (
    Tool(
        "start_playbook_reading",
        "Return flags already held. The workbench checks the file after the agents finish.",
        schema({}),
        4,
        start_playbook_reading,
    ),
)
