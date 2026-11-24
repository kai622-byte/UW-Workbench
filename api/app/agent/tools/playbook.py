"""`start_playbook_reading`: the reading a person's request starts, unchanged (A15).

The code behind `POST …/flags/read`, with its own refusals, under the current approved
playbook. One reading at a time for a submission: where the file was read under that
playbook and nothing the reading reads has changed since (another agent's run has just
had it read, say), the flags held are returned and no reading is started. The reading's
model call is the workbench's, outside the run's cap.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select

from app import llm
from app.agent.tools.base import Refused, Tool, ToolContext, schema, text
from app.agent.tools.reading import flag_items
from app.auth.permissions import Permission
from app.guide import flags, playbook, spotting
from app.models import ActivityEvent


def start_playbook_reading(ctx: ToolContext, args: dict[str, Any]) -> str:
    user = ctx.user(Permission.FACT_REVIEW)
    submission = ctx.submission(user)
    current = playbook.current(ctx.db, submission.organisation_id)
    if current is None:
        raise Refused("There is no approved playbook yet")
    if submission.stage not in spotting.READ_STAGES:
        raise Refused("Only a submission triaged or in review is read")
    last = spotting.last_reading(ctx.db, submission)
    # Once in a run: each reading is a model call on the workbench's key, outside the
    # run's cap, so a run that records more and asks again is not read again.
    read_in_this_run = any(
        c.name == "start_playbook_reading" and c.refused is None for c in ctx.ledger.calls
    )
    already = read_in_this_run or (
        last is not None
        and (last.details or {}).get("version_id") == str(current.id)
        and spotting.version_to_read_again(ctx.db, submission) is None
    )
    started = False
    if not already:
        failures = _failures(ctx, submission)
        try:
            reading = spotting.read(ctx.db, submission, current, user=user)
        except llm.ModelUnavailable as exc:
            raise Refused(f"The playbook reading could not run: {exc}") from None
        if _failures(ctx, submission) > failures:
            # `read` records a model's failure and answers None, as for nothing to read.
            raise Refused("The playbook reading failed; the failure is in the activity log")
        if reading is not None and reading.changed:
            spotting.rescore(ctx.db, submission, user)
        started = True
        ctx.ledger.flags_spotted += reading.kept if reading is not None else 0
    shown = flags.flags_out(ctx.db, user, submission)
    return text(
        {
            "reading": "started"
            if started
            else "not started: it was started once in this run already"
            if read_in_this_run
            else "not started: the file was read under this "
            "playbook and nothing it reads has changed since",
            "flags": flag_items(ctx, shown),
        }
    )


def _failures(ctx: ToolContext, submission: Any) -> int:
    return int(
        ctx.db.scalar(
            select(func.count()).where(
                ActivityEvent.organisation_id == submission.organisation_id,
                ActivityEvent.submission_id == submission.id,
                ActivityEvent.action == spotting.READ_FAILED,
            )
        )
        or 0
    )


TOOLS = (
    Tool(
        "start_playbook_reading",
        "Hand the file to the playbook reading, under the current approved playbook, and get "
        "the flags it spotted. Call it once, after everything of step 2 is recorded.",
        schema({}),
        4,
        start_playbook_reading,
    ),
)
