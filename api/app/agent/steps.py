"""The six steps of a run (depth contract 17, A3), worked out by code from the tools the
run has called, never from what the model says.

Step 1 from `get_standing`; step 2 from the reading and recording tools of step 2; step 4
from `get_playbook_flags` and `start_playbook_reading`. A working step is `not_started`,
`working`, `done` or `not_done` with a reason; a step whose tools were never called is
`not_done`, never `done`. Steps 3, 5 and 6 are `not_available` on every run, with no
count and no tool.
"""

from __future__ import annotations

from typing import Any

from app.agent.ledger import Call

WORKING_STEPS = (1, 2, 4)
NOT_AVAILABLE = (3, 5, 6)

TITLES = {
    1: "Where the submission stands",
    2: "Investigate and reconcile",
    3: "Fill gaps from outside data",
    4: "Flags against the playbook",
    5: "Recommend the next step",
    6: "Schedule modification criteria",
}

NEVER_CALLED = "The agent did not do this step"
ENDED_FIRST = "The run ended first"
REFUSED = "A tool was refused"


def steps(
    calls: list[Call],
    *,
    working: bool,
    finished: bool,
    counts: dict[str, int] | None = None,
) -> dict[str, Any]:
    """The steps as stored on the run (`agent_run.steps`)."""
    counts = counts or {}
    worked = [c for c in calls if c.step in WORKING_STEPS]
    at = worked[-1].step if worked else None
    out: dict[str, Any] = {}
    for number in sorted(TITLES):
        if number in NOT_AVAILABLE:
            out[str(number)] = {"title": TITLES[number], "state": "not_available"}
            continue
        mine = [c for c in worked if c.step == number]
        refusals = [c.refused for c in mine if c.refused]
        refused = bool(refusals)
        why_refused = f"{REFUSED}: {refusals[0]}" if refusals else None
        if working:
            if not mine:
                state, reason = "not_started", None
            elif number == at:
                state, reason = "working", None
            else:
                state, reason = ("not_done", why_refused) if refused else ("done", None)
        elif not mine:
            state, reason = "not_done", NEVER_CALLED if finished else ENDED_FIRST
        elif refused:
            state, reason = "not_done", why_refused
        elif not finished and number == at and number != 1:
            # The run ended while at this step. Step 1 has one tool: answered, it is done.
            state, reason = "not_done", ENDED_FIRST
        else:
            state, reason = "done", None
        step: dict[str, Any] = {"title": TITLES[number], "state": state}
        if reason:
            step["reason"] = reason
        if number == 2:
            step["counts"] = {
                "findings": counts.get("findings", 0),
                "web": counts.get("web", 0),
                "source_not_found": counts.get("source_not_found", 0),
            }
        if number == 4:
            step["counts"] = {"flags_spotted": counts.get("flags_spotted", 0)}
        out[str(number)] = step
    return out
