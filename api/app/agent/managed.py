"""The first implementation of the loop: Managed Agents, through `app/llm.py` (A10, A11).

Before a run it makes sure the platform holds the agent as defined, creating or updating
it, and the one environment. It opens a session pinned to the agent's version, under the
cap, and sends the submission's reference and lines and nothing else. It follows the
session by listing its events every second and answers when the session's last
status is idle with `requires_action`: every pending custom tool call, matched by the
`event_ids` given, run one after the other, all results sent in one request. A tool call
is run once: its result is kept by the call's id and sent again if the send failed. The
run ends when the session is idle with `end_turn` (finished), with `budget_reached`
(stopped at the cap), or on an error or a terminated session (failed). The platform
does not end a session itself.

`Follower` and `Answers` read events and keep answers the same way for any source of
events; the replay stand-in for tests uses them on a recording.
"""

from __future__ import annotations

import base64
import binascii
import logging
import time
from collections.abc import Callable
from decimal import Decimal
from typing import Any

from app import llm
from app.agent.definition import MODEL, Definition
from app.agent.runner import (
    Cost,
    Ending,
    Event,
    PageRead,
    Raw,
    Remote,
    RunnerError,
    Search,
    SessionOpened,
    ToolAnswer,
    ToolCall,
    cents,
    dollars,
)
from app.intake.text import pdf_pages

log = logging.getLogger(__name__)

POLL_SECONDS = 1.0
ENVIRONMENT_NAME = "underwriting-workbench-agents"
WEB_TOOLS = ("web_search", "web_fetch")
PDF = "application/pdf"
PDF_UNREAD = "The page reading returned a PDF with no text that could be read"
PDF_TOO_LARGE = "The page reading returned a PDF too large to read"
# A PDF from the web is an untrusted file, read in the run's own thread, where the run's
# deadline cannot interrupt it: past any of these it is refused whole.
MAX_PDF_BYTES = 10 * 1024 * 1024
MAX_PDF_PAGES = 300
MAX_PDF_CHARS = 2_000_000
MAX_PDF_SECONDS = 20.0


class Follower:
    """Reads a session's events in order, once each, into the vocabulary of the
    interface. It reads the session's status events, never a thread's."""

    def __init__(self, take: Callable[[Event], None]) -> None:
        self._take = take
        self._seen: set[str] = set()
        self._web: dict[str, tuple[str, dict[str, Any]]] = {}
        self.calls: dict[str, ToolCall] = {}
        self.last_status: dict[str, Any] | None = None
        self.last_error: str | None = None
        self.since: str | None = None

    def feed(self, events: list[dict[str, Any]]) -> None:
        for event in events:
            key = event.get("id")
            if not key or (key in self._seen and event.get("processed_at")):
                continue
            if event.get("processed_at") is None:
                continue  # queued, not yet processed: read when it is
            self._seen.add(key)
            self.since = event["processed_at"]
            self._take(Raw(event))
            self._read(event)

    def _read(self, event: dict[str, Any]) -> None:
        kind = event.get("type")
        if kind == "agent.custom_tool_use":
            self.calls[event["id"]] = ToolCall(
                event["id"], event["name"], dict(event.get("input") or {})
            )
        elif kind == "agent.tool_use" and event.get("name") in WEB_TOOLS:
            self._web[event["id"]] = (event["name"], dict(event.get("input") or {}))
        elif kind == "agent.tool_result" and event.get("tool_use_id") in self._web:
            self._web_result(event)
        elif kind == "session.usage":
            amount = ((event.get("usage") or {}).get("list_cost") or {}).get("amount")
            if amount is not None:
                self._take(Cost(dollars(str(amount))))
        elif kind == "session.error":
            error = event.get("error") or {}
            self.last_error = str(error.get("message") or error.get("type") or "an error")
        elif kind in ("session.status_idle", "session.status_terminated", "session.status_running"):
            self.last_status = event

    def _web_result(self, event: dict[str, Any]) -> None:
        name, given = self._web.pop(event["tool_use_id"])
        at = event.get("processed_at") or ""
        content = event.get("content") or []
        error = _error_words(content) if event.get("is_error") else None
        if name == "web_search":
            results = [
                {
                    "url": block.get("source", ""),
                    "title": block.get("title", ""),
                    "extract": " ".join(c.get("text", "") for c in block.get("content") or []),
                }
                for block in content
                if block.get("type") == "search_result"
            ]
            self._take(
                Search(event["tool_use_id"], str(given.get("query", "")), results, at, error)
            )
            return
        url = str(given.get("url", ""))
        text = None
        if error is None and content:
            text, error = _page_text(content[0].get("source") or {})
        self._take(
            PageRead(event["tool_use_id"], url, text, error or (None if text else "no content"), at)
        )

    def waiting_on(self) -> list[ToolCall]:
        """The custom tool calls the last status waits on."""
        status = self.last_status or {}
        stop = status.get("stop_reason") or {}
        if status.get("type") != "session.status_idle" or stop.get("type") != "requires_action":
            return []
        return [self.calls[i] for i in stop.get("event_ids", []) if i in self.calls]

    def ended(self) -> Ending | None:
        """How the session ended, if its last status says it has."""
        status = self.last_status or {}
        if status.get("type") == "session.status_terminated":
            return Ending("failed", self._words("The platform ended the session"))
        if status.get("type") != "session.status_idle":
            return None
        stop = (status.get("stop_reason") or {}).get("type")
        if stop == "end_turn":
            return Ending("finished")
        if stop == "budget_reached":
            return Ending("stopped_at_cap", "The run reached its cap")
        if stop == "requires_action":
            return None
        if stop == "refusal":
            return Ending("failed", "The model declined to go on with this run")
        return Ending("failed", self._words(f"The session stopped ({stop})"))

    def _words(self, first: str) -> str:
        return f"{first}: {self.last_error}" if self.last_error else first


def _page_text(source: dict[str, Any]) -> tuple[str | None, str | None]:
    """A page reading's text, or why there is none. The platform gives a PDF as base64;
    it is read by the workbench's own reader, so a quote from it can be checked
    (amendment point 19)."""
    if source.get("type") == "text" and source.get("data") is not None:
        return str(source["data"]), None
    if source.get("type") == "base64" and source.get("media_type") == PDF:
        return _pdf_text(str(source.get("data") or ""))
    return None, "The page reading returned no text"


def _pdf_text(encoded: str) -> tuple[str | None, str | None]:
    """A PDF's text whole, or why there is none. Past a limit the whole PDF is refused,
    never cut short: a quote from a page left out would read as "source not found"."""
    if len(encoded) > 4 * -(-MAX_PDF_BYTES // 3):  # the base64 length of MAX_PDF_BYTES
        return None, PDF_TOO_LARGE
    try:
        data = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        return None, PDF_UNREAD
    started = time.monotonic()
    texts: list[str] = []
    try:
        count, pages = pdf_pages(data)
        if count > MAX_PDF_PAGES:
            return None, PDF_TOO_LARGE
        chars = 0
        for page in pages:
            texts.append(page)
            chars += len(page)
            if chars > MAX_PDF_CHARS or time.monotonic() - started > MAX_PDF_SECONDS:
                return None, PDF_TOO_LARGE
    except Exception as exc:  # pypdf raises many kinds for a damaged file
        log.warning("could not read text from a PDF the page reading returned: %s", exc)
        return None, PDF_UNREAD
    if not any(text.strip() for text in texts):
        return None, PDF_UNREAD
    return "\n\n".join(texts), None


def _error_words(content: list[dict[str, Any]]) -> str:
    for block in content:
        if block.get("type") == "text" and block.get("text"):
            return str(block["text"])[:300]
        if block.get("error_code"):
            return str(block["error_code"])
    return "The tool returned an error"


class Answers:
    """Each tool call run once, its result kept by the call's id, and sent again until a
    send succeeds."""

    def __init__(self, answer: Callable[[ToolCall], ToolAnswer]) -> None:
        self._answer = answer
        self.results: dict[str, ToolAnswer] = {}
        self.sent: set[str] = set()

    def due(self, calls: list[ToolCall]) -> list[dict[str, Any]]:
        events = []
        for call in calls:
            if call.id in self.sent:
                continue
            if call.id not in self.results:
                self.results[call.id] = self._answer(call)
            result = self.results[call.id]
            events.append(
                {
                    "type": "user.custom_tool_result",
                    "custom_tool_use_id": call.id,
                    "content": [{"type": "text", "text": result.text}],
                    "is_error": result.is_error,
                }
            )
        return events

    def mark_sent(self, events: list[dict[str, Any]]) -> None:
        self.sent.update(e["custom_tool_use_id"] for e in events)


class ManagedRunner:
    """Runs an agent on Managed Agents. Never holds a database session: the work that
    calls it opens one for each tool call and closes it before the platform is asked."""

    def __init__(
        self, platform: llm.AgentPlatform | None = None, poll: float = POLL_SECONDS
    ) -> None:
        self._platform = platform
        self._poll = poll
        self.model = MODEL

    @property
    def platform(self) -> llm.AgentPlatform:
        if self._platform is None:
            self._platform = llm.agent_platform()
        return self._platform

    def define(
        self, definition: Definition, known: Remote | None, environment_id: str | None = None
    ) -> Remote:
        self.model = definition.model
        try:
            if known is None:
                agent = self.platform.create_agent(
                    name=definition.name,
                    model=definition.model,
                    effort=definition.effort,
                    system=definition.system,
                    tools=definition.tools,
                )
                if environment_id is None:
                    environment_id = self.platform.create_environment(name=ENVIRONMENT_NAME)["id"]
                return Remote(agent["id"], int(agent["version"]), environment_id)
            agent = self.platform.update_agent(
                known.agent_id,
                model=definition.model,
                effort=definition.effort,
                system=definition.system,
                tools=definition.tools,
            )
            return Remote(agent["id"], int(agent["version"]), known.environment_id)
        except llm.ModelError as exc:
            raise RunnerError(f"The platform could not be given the agent: {exc}") from exc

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
        if time.monotonic() > deadline:
            # It waited for a thread past its ten minutes: no session is opened.
            return Ending("failed", "The run could not start within ten minutes. Run it again.")
        try:
            session = self.platform.create_session(
                agent_id=remote.agent_id,
                agent_version=remote.agent_version,
                environment_id=remote.environment_id,
                cap_cents=cents(cap),
                title=title,
                first_message=first_message,
            )
        except llm.ModelError as exc:
            return Ending("failed", f"The platform could not open a session: {exc}")
        session_id = str(session["id"])
        try:
            ending = self._follow(session_id, answer, take, deadline)
        except BaseException:
            # Whatever stopped the work, the session is not left running.
            self._interrupt(session_id)
            raise
        ending.session_id = session_id
        ending.cost = self._cost(session_id)
        return ending

    def _follow(
        self,
        session_id: str,
        answer: Callable[[ToolCall], ToolAnswer],
        take: Callable[[Event], None],
        deadline: float,
    ) -> Ending:
        take(SessionOpened(session_id))
        follower = Follower(take)
        answers = Answers(answer)
        ending: Ending | None = None
        while ending is None:
            if time.monotonic() > deadline:
                self._interrupt(session_id)
                ending = Ending("failed", "The run did not end within ten minutes and was stopped")
                break
            try:
                follower.feed(self.platform.list_events(session_id, since=follower.since))
            except llm.ModelError as exc:
                log.warning("listing the events of %s failed: %s", session_id, exc)
                time.sleep(self._poll)
                continue
            due = answers.due(follower.waiting_on())
            if due:
                try:
                    self.platform.send_events(session_id, due)
                    answers.mark_sent(due)
                except llm.ModelError as exc:
                    # Kept, and sent again at the next look; never run again.
                    log.warning("sending tool results to %s failed: %s", session_id, exc)
                    time.sleep(self._poll)
                continue
            ending = follower.ended()
            if ending is None:
                time.sleep(self._poll)
        return ending

    def _interrupt(self, session_id: str) -> None:
        try:
            self.platform.send_events(session_id, [{"type": "user.interrupt"}])
        except Exception:
            log.warning("interrupting %s failed", session_id)

    def _cost(self, session_id: str) -> Decimal | None:
        try:
            usage = self.platform.retrieve_session(session_id).get("usage") or {}
            amount = (usage.get("list_cost") or {}).get("amount")
            return None if amount is None else dollars(str(amount))
        except Exception:
            log.warning("reading the cost of %s failed", session_id)
            return None  # unknown, never zero

    def forget(self, session_id: str) -> None:
        self.platform.delete_session(session_id)
