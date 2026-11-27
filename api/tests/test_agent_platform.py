"""The live implementation's own loop (`app.agent.managed.ManagedRunner.run`), on a fake
platform that answers in the SDK's shapes: no test reaches the platform (A18)."""

from __future__ import annotations

import base64
import multiprocessing
import signal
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
    assert ending.status == "failed" and "ten minutes" in (ending.failure or "")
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


def _page_reading(source: dict[str, Any]) -> Any:
    from app.agent.managed import Follower
    from app.agent.runner import PageRead

    taken: list[Any] = []
    Follower(taken.append).feed(
        [
            {
                "id": "sevt_fetch",
                "type": "agent.tool_use",
                "processed_at": "t1",
                "name": "web_fetch",
                "input": {"url": "https://carrier-registry.example/report.pdf"},
            },
            {
                "id": "sevt_fetched",
                "type": "agent.tool_result",
                "processed_at": "t2",
                "tool_use_id": "sevt_fetch",
                "content": [{"type": "document", "source": source, "title": None, "context": None}],
                "is_error": False,
            },
        ]
    )
    [read] = [e for e in taken if isinstance(e, PageRead)]
    assert multiprocessing.active_children() == []  # no reading's child is left behind
    return read


def _pdf_source(data: bytes | str) -> dict[str, Any]:
    encoded = data if isinstance(data, str) else base64.b64encode(data).decode()
    return {"type": "base64", "media_type": "application/pdf", "data": encoded}


def test_a_pdf_the_page_reading_returns_is_read_as_text() -> None:
    from uw_evals.agent_replay import pdf_of

    pdf = pdf_of(["Harbor Line Freight LLC", "Power units: 19"], ["Drivers: 22"])
    read = _page_reading(_pdf_source(pdf))
    assert read.error is None and read.text is not None
    assert "Power units: 19" in read.text
    first, second = read.text.split("\n\n", 1)
    assert "Drivers" not in first and second.strip() == "Drivers: 22"


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"%PDF-1.7 broken",
        "not base64 at all!",
    ],
)
def test_a_pdf_with_no_text_that_can_be_read_is_a_failed_reading(data: bytes | str) -> None:
    from app.agent.pdf import PDF_UNREAD

    read = _page_reading(_pdf_source(data))
    assert read.text is None and read.error == PDF_UNREAD


def test_a_pdf_of_blank_pages_is_a_failed_reading() -> None:
    from app.agent.pdf import PDF_UNREAD
    from uw_evals.agent_replay import pdf_of

    read = _page_reading(_pdf_source(pdf_of([], [])))
    assert read.text is None and read.error == PDF_UNREAD


def _children(monkeypatch: pytest.MonkeyPatch) -> dict[str, int]:
    """Counts of the reading's child processes started and killed."""
    from multiprocessing.context import SpawnProcess

    counted = {"started": 0, "killed": 0}
    start, kill = SpawnProcess.start, SpawnProcess.kill

    def started(self: SpawnProcess) -> None:
        counted["started"] += 1
        start(self)

    def killed(self: SpawnProcess) -> None:
        counted["killed"] += 1
        kill(self)

    monkeypatch.setattr(SpawnProcess, "start", started)
    monkeypatch.setattr(SpawnProcess, "kill", killed)
    return counted


def test_a_pdf_over_the_byte_limit_is_refused_before_it_is_decoded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.agent import pdf as pdf_reading

    children = _children(monkeypatch)
    # Not base64 at all: decoded, it would be a PDF that cannot be read.
    over = "!" * (4 * -(-pdf_reading.MAX_PDF_BYTES // 3) + 1)
    read = _page_reading(_pdf_source(over))
    assert read.text is None and read.error == pdf_reading.PDF_TOO_LARGE
    assert children["started"] == 0


@pytest.mark.parametrize(("limit", "value"), [("MAX_PDF_PAGES", 1), ("MAX_PDF_CHARS", 30)])
def test_a_pdf_past_a_limit_is_refused_whole(
    monkeypatch: pytest.MonkeyPatch, limit: str, value: float
) -> None:
    """Never a part of its text: a quote from a page left out would not be found. The
    child enforces the limit as it reads, and answers."""
    from app.agent import pdf as pdf_reading
    from uw_evals.agent_replay import pdf_of

    pdf = pdf_of(["Harbor Line Freight LLC"], ["Power units: 19", "Drivers: 22"])
    assert _page_reading(_pdf_source(pdf)).text is not None
    monkeypatch.setattr(pdf_reading, limit, value)
    read = _page_reading(_pdf_source(pdf))
    assert read.text is None and read.error == pdf_reading.PDF_TOO_LARGE


def test_a_child_that_reads_past_the_time_is_killed(monkeypatch: pytest.MonkeyPatch) -> None:
    """The time counts from before the child starts: a limit shorter than its start-up
    is passed while it is still alive, and it is killed, not waited on."""
    from app.agent import pdf as pdf_reading
    from uw_evals.agent_replay import pdf_of

    children = _children(monkeypatch)
    monkeypatch.setattr(pdf_reading, "MAX_PDF_SECONDS", 0.02)
    started = time.monotonic()
    read = _page_reading(_pdf_source(pdf_of(["Power units: 19"])))
    assert read.text is None and read.error == pdf_reading.PDF_TOO_LARGE
    assert children == {"started": 1, "killed": 1}
    assert time.monotonic() - started < 2


def test_a_reader_that_cannot_start_is_one_failed_reading(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Never a failed run: the page reading fails, and the run reads on."""
    from multiprocessing.context import SpawnProcess

    from app.agent import pdf as pdf_reading
    from uw_evals.agent_replay import pdf_of

    def refused(self: SpawnProcess) -> None:
        raise OSError("no more processes")

    monkeypatch.setattr(SpawnProcess, "start", refused)
    read = _page_reading(_pdf_source(pdf_of(["Power units: 19"])))
    assert read.text is None and read.error == pdf_reading.PDF_UNREAD


def test_an_answer_that_cannot_be_read_is_one_failed_reading(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import pickle
    from multiprocessing.connection import Connection

    from app.agent import pdf as pdf_reading
    from uw_evals.agent_replay import pdf_of

    def broken(self: Connection) -> Any:
        raise pickle.UnpicklingError("the answer was cut off")

    monkeypatch.setattr(Connection, "recv", broken)
    read = _page_reading(_pdf_source(pdf_of(["Power units: 19"])))
    assert read.text is None and read.error == pdf_reading.PDF_UNREAD


def test_a_child_that_exits_without_answering_is_unread() -> None:
    from app.agent import pdf as pdf_reading
    from uw_evals.pdf_children import exits_without_answering

    outcome = pdf_reading._in_child(b"%PDF-1.7", target=exits_without_answering)
    assert outcome == (pdf_reading._UNREAD, [])
    assert multiprocessing.active_children() == []


@pytest.mark.skipif(not hasattr(signal, "SIGXCPU"), reason="POSIX only")
def test_a_child_ended_by_its_processor_limit_is_too_large() -> None:
    from app.agent import pdf as pdf_reading
    from uw_evals.pdf_children import ends_past_its_processor_time

    outcome = pdf_reading._in_child(b"%PDF-1.7", target=ends_past_its_processor_time)
    assert outcome == (pdf_reading._TOO_LARGE, [])
    assert multiprocessing.active_children() == []


def test_one_pdf_is_read_at_a_time(monkeypatch: pytest.MonkeyPatch) -> None:
    """Several agents' threads in one process: the second waits for the first."""
    import threading

    from app.agent import pdf as pdf_reading

    seen: list[str] = []

    def reading(data: bytes, target: Any = None) -> tuple[str, list[str]]:
        seen.append("in")
        time.sleep(0.05)
        seen.append("out")
        return pdf_reading._TEXT, ["Power units: 19"]

    monkeypatch.setattr(pdf_reading, "_in_child", reading)
    encoded = base64.b64encode(b"%PDF-1.7").decode()
    threads = [threading.Thread(target=pdf_reading.text_of, args=(encoded,)) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=2)
    assert seen == ["in", "out", "in", "out"]


def test_a_text_page_reading_is_read_as_before() -> None:
    read = _page_reading({"type": "text", "media_type": "text/plain", "data": "Power units: 19"})
    assert read.text == "Power units: 19" and read.error is None
    read = _page_reading({"type": "url", "url": "https://carrier-registry.example/"})
    assert read.text is None and read.error == "The page reading returned no text"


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
