"""The stand-in for the underwriter agents' platform, for tests only (depth contract 17,
A18): it replays a file of `evals/recordings/agent/` through the runner interface.

Each recorded custom tool call is answered by the real tools, through the work's own
`answer`; the recorded tool results are not used. The events are read by the same
`Follower` the live implementation uses, so a recording exercises the code that reads the
platform's events. It is installed by a fixture in `api/tests/conftest.py`, as the
answer-key stand-in is, and is never wired into the product: outside tests there is the
live implementation or the refusal.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.agent.definition import Definition
from app.agent.managed import Answers, Follower
from app.agent.runner import Ending, Event, Remote, RunnerError, SessionOpened, ToolAnswer, ToolCall

RECORDINGS = Path(__file__).resolve().parents[1] / "recordings" / "agent"
MARKS = ("recorded", "edited", "scripted")


def load(name: str) -> dict[str, Any]:
    recording: dict[str, Any] = json.loads((RECORDINGS / name).read_text())
    return recording


@dataclass
class ReplayRunner:
    """Answers as the platform did in a recording. `define_fails` makes defining fail with
    those words; `send_failures` makes that many sends of tool results fail first;
    `on_platform` is called at every step where the live runner would await the
    platform (a test checks no database session is open there)."""

    recording: str
    define_fails: str | None = None
    send_failures: int = 0
    forget_fails: bool = False
    on_platform: Callable[[], None] = lambda: None
    model: str = "claude-opus-5-5"
    defined: list[tuple[Definition, Remote | None]] = field(default_factory=list)
    sent: list[list[dict[str, Any]]] = field(default_factory=list)
    calls_run: list[str] = field(default_factory=list)
    forgotten: list[str] = field(default_factory=list)
    caps: list[Decimal] = field(default_factory=list)

    def define(self, definition: Definition, known: Remote | None) -> Remote:
        self.on_platform()
        self.defined.append((definition, known))
        if self.define_fails:
            raise RunnerError(self.define_fails)
        recorded = load(self.recording).get("platform", {})
        version = (known.agent_version + 1) if known else 1
        return Remote(
            known.agent_id if known else recorded.get("agent_id", "agent_replay"),
            version,
            known.environment_id if known else recorded.get("environment_id", "env_replay"),
        )

    def run(
        self,
        *,
        remote: Remote,
        title: str,
        first_message: str,
        cap: Decimal,
        answer: Callable[[ToolCall], ToolAnswer],
        take: Callable[[Event], None],
        deadline: float,
    ) -> Ending:
        recording = load(self.recording)
        self.caps.append(cap)
        session_id = recording.get("platform", {}).get("session_id", "sesn_replay")
        self.on_platform()
        take(SessionOpened(session_id))

        def counted(call: ToolCall) -> ToolAnswer:
            self.calls_run.append(call.id)
            return answer(call)

        follower = Follower(take)
        answers = Answers(counted)
        for event in recording["events"]:
            self.on_platform()
            follower.feed([event])
            due = answers.due(follower.waiting_on())
            while due:
                self.on_platform()
                if self.send_failures:
                    self.send_failures -= 1  # the send failed: tried again, never run again
                    due = answers.due(follower.waiting_on())
                    continue
                self.sent.append(due)
                answers.mark_sent(due)
                due = []
        ending = follower.ended() or Ending("failed", "The recording ended before the session did")
        ending.session_id = session_id
        return ending

    def forget(self, session_id: str) -> None:
        self.forgotten.append(session_id)
        if self.forget_fails:
            raise RunnerError("The platform did not answer")
