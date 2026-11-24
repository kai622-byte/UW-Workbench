"""Work an endpoint leaves to run after its response, on threads of its own.

Starlette runs a background function on the thread pool requests use. Reading an email
waits for the organisation's intake lock and then for the model, holding its thread and a
database connection for minutes; a burst of uploads could take every thread the requests
need. Here that work waits for a thread of its own kind instead, holding nothing while it
waits: the request's session is closed before the work starts (`app.auth.deps.DbSession`).

Reading emails has its threads (`intake_threads`), everything else shares the others
(`background_threads`), so queued emails cannot hold up a draft or an assistant reply.
Runs of the underwriter agents have theirs (`agent_threads`), so two agents working on
one file hold up neither.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from typing import Any, Literal

import anyio.to_thread
from anyio import CapacityLimiter
from anyio.lowlevel import RunVar
from fastapi import BackgroundTasks

from app.config import get_settings

Kind = Literal["intake", "other", "agent"]

# The limiters, kept with the event loop (each test client runs a loop of its own).
_limiters: RunVar[dict[Kind, CapacityLimiter]] = RunVar("workbench_background_limiters")


def _limiter(kind: Kind) -> CapacityLimiter:
    limiters = _limiters.get(None)
    if limiters is None:
        settings = get_settings()
        limiters = {
            "intake": CapacityLimiter(settings.intake_threads),
            "other": CapacityLimiter(settings.background_threads),
            "agent": CapacityLimiter(settings.agent_threads),
        }
        _limiters.set(limiters)
    return limiters[kind]


def after_response_each(
    background: BackgroundTasks,
    work: Callable[[Any], None],
    items: list[Any],
    kind: Kind = "other",
) -> None:
    """Run `work(item)` for each item once the response has been sent, side by side, each
    on a thread of `kind` (Starlette runs its background tasks one after the other)."""

    async def run() -> None:
        async with anyio.create_task_group() as group:
            for item in items:
                group.start_soon(
                    partial(anyio.to_thread.run_sync, partial(work, item), limiter=_limiter(kind))
                )

    background.add_task(run)


def after_response(
    background: BackgroundTasks, work: Callable[..., None], *args: Any, kind: Kind = "other"
) -> None:
    """Run `work(*args)` once the response has been sent, on a thread of `kind`."""

    async def run() -> None:
        await anyio.to_thread.run_sync(partial(work, *args), limiter=_limiter(kind))

    background.add_task(run)
