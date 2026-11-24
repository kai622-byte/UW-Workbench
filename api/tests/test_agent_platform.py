"""The live implementation's own loop (`app.agent.managed.ManagedRunner.run`), on a fake
platform that answers in the SDK's shapes: no test reaches the platform (A18)."""

from __future__ import annotations

import time
from decimal import Decimal
from typing import Any

import pytest
from app import llm
from app.agent.managed import ManagedRunner
from app.agent.runner import Remote, ToolAnswer, ToolCall

REMOTE = Remote("agent_test", 1, "env_test")


def idle(reason: str, ids: list[str] | None = None, n: int = 0) -> dict[str, Any]:
    stop: dict[str, Any] = {"type": reason}
    if ids is not None:
        stop["event_ids"] = ids
    return {
        "id": f"sevt_idle{n}",
        "type": "session.status_idle",
        "processed_at": f"t{n}",
        "stop_reason": stop,
    }


def call(n: int, name: str = "get_standing") -> dict[str, Any]:
    return {
        "id": f"sevt_call{n}",
        "type": "agent.custom_tool_use",
        "processed_at": f"t{n}",
        "name": name,
        "input": {},
    }


class Platform:
    """Gives out its events a batch at a time: the next batch once the last was answered."""

    def __init__(self, batches: list[list[dict[str, Any]]], send_failures: int = 0) -> None:
        self.batches = batches
        self.shown: list[dict[str, Any]] = list(batches.pop(0)) if batches else []
        self.sent: list[list[dict[str, Any]]] = []
        self.send_failures = send_failures
        self.opened = 0
        self.interrupted = 0

    def create_session(self, **_: Any) -> dict[str, Any]:
        self.opened += 1
        return {"id": "sesn_test"}

    def list_events(self, session_id: str, *, since: str | None = None) -> list[dict[str, Any]]:
        return list(self.shown)

    def send_events(self, session_id: str, events: list[dict[str, Any]]) -> None:
        if events and events[0]["type"] == "user.interrupt":
            self.interrupted += 1
            return
        if self.send_failures:
            self.send_failures -= 1
            raise llm.AgentPlatformError("The Anthropic API could not be reached to send")
        self.sent.append(events)
        if self.batches:
            self.shown += self.batches.pop(0)

    def retrieve_session(self, session_id: str) -> dict[str, Any]:
        return {"usage": {"list_cost": {"amount": "7", "currency": "USD"}}}


def run(platform: Platform, answer: Any = None, deadline: float | None = None) -> Any:
    ran: list[str] = []

    def answering(c: ToolCall) -> ToolAnswer:
        ran.append(c.id)
        return answer(c) if answer else ToolAnswer("an answer")

    ending = ManagedRunner(platform, poll=0).run(  # type: ignore[arg-type]
        remote=REMOTE,
        title="t",
        first_message="m",
        cap=Decimal("3.00"),
        answer=answering,
        take=lambda event: None,
        deadline=deadline if deadline is not None else time.monotonic() + 60,
    )
    return ending, ran


def test_a_tool_call_is_answered_once_though_its_send_fails_and_is_tried_again() -> None:
    platform = Platform(
        [
            [
                call(1),
                call(2, "list_documents"),
                idle("requires_action", ["sevt_call1", "sevt_call2"], 1),
            ],
            [idle("end_turn", n=2)],
        ],
        send_failures=2,
    )
    ending, ran = run(platform)
    assert ending.status == "finished"
    assert ran == ["sevt_call1", "sevt_call2"]  # each run once
    assert len(platform.sent) == 1 and len(platform.sent[0]) == 2  # both in one request
    assert ending.cost == Decimal("0.07")


def test_the_stop_at_a_cap_and_a_refusal_end_the_run() -> None:
    ending, _ = run(Platform([[idle("budget_reached")]]))
    assert ending.status == "stopped_at_cap"
    ending, _ = run(Platform([[idle("refusal")]]))
    assert ending.status == "failed"
    ending, _ = run(
        Platform([[{"id": "e1", "type": "session.status_terminated", "processed_at": "t"}]])
    )
    assert ending.status == "failed"


def test_a_run_past_its_time_opens_no_session() -> None:
    platform = Platform([[idle("end_turn")]])
    ending, _ = run(platform, deadline=time.monotonic() - 1)
    assert ending.status == "failed" and "could not start" in (ending.failure or "")
    assert platform.opened == 0


def test_a_run_that_does_not_end_in_time_is_interrupted() -> None:
    platform = Platform([[{"id": "e1", "type": "session.status_running", "processed_at": "t"}]])
    ending, _ = run(platform, deadline=time.monotonic() + 0.05)
    assert ending.status == "failed" and "five minutes" in (ending.failure or "")
    assert platform.interrupted == 1


def test_an_unexpected_failure_interrupts_the_session() -> None:
    def broken(_: ToolCall) -> ToolAnswer:
        raise RuntimeError("the database went away")

    platform = Platform([[call(1), idle("requires_action", ["sevt_call1"], 1)]])
    with pytest.raises(RuntimeError):
        run(platform, answer=broken)
    assert platform.interrupted == 1


def test_the_event_reader_reads_the_live_runs_events() -> None:
    """The first live run's events, as the platform gave them (edited only to replace
    four search results and the platform's ids): read to the same ending and cost."""
    from app.agent.managed import Follower
    from app.agent.runner import Cost, PageRead, Search
    from uw_evals.agent_replay import load

    taken: list[Any] = []
    follower = Follower(taken.append)
    follower.feed(load("live-case-4.json")["events"])
    ending = follower.ended()
    assert ending is not None and ending.status == "finished"
    costs = [e.amount for e in taken if isinstance(e, Cost)]
    assert costs[-1] == Decimal("1.43")
    assert len(follower.calls) == 64
    searches = [e for e in taken if isinstance(e, Search)]
    assert len(searches) == 4 and sum(len(s.results) for s in searches) == 4
    [read] = [e for e in taken if isinstance(e, PageRead)]
    assert read.text is None and "url_not_in_prior_context" in (read.error or "")


def test_a_session_is_opened_without_the_clients_retries() -> None:
    """The platform takes no idempotency key: a retry after a lost answer would open a
    second session with a cap of its own, so opening one is tried once."""
    from types import SimpleNamespace

    from app.llm import AgentPlatform

    platform = AgentPlatform("sk-test-not-a-key")
    asked: list[int] = []
    opened = SimpleNamespace(id="sesn_1", model_dump=lambda **_: {"id": "sesn_1"})

    def with_options(*, max_retries: int) -> object:
        asked.append(max_retries)
        create = lambda **_: opened  # noqa: E731
        return SimpleNamespace(beta=SimpleNamespace(sessions=SimpleNamespace(create=create)))

    platform._client = SimpleNamespace(with_options=with_options)
    platform.create_session(
        agent_id="agent_1",
        agent_version=1,
        environment_id="env_1",
        cap_cents="300",
        title="SUB-1: casualty agent",
        first_message="Begin.",
    )
    assert asked == [0]
