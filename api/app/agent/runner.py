"""The loop behind one interface (depth contract 17, A18): "run this agent on this
submission with these tools".

The interface takes the definition, the first message, the cap, a function that answers
a tool call and a function that takes each event, and returns how the run ended. It
speaks a small vocabulary of its own (a tool call, a search with its results, a page read
with its address and text or its failure, the cost so far, the session opened) and
passes each raw event through for the record. Nothing in the tools, the checks or the
records knows which implementation ran: `managed.py` on Managed Agents, `foundry.py` on Responses,
or the test replay kept with the recordings under `evals/`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal, Protocol

from app.agent.definition import Definition

CENT = Decimal("0.01")


def cents(dollars: Decimal) -> str:
    """A cap in dollars as the platform takes it: whole cents as an integer string."""
    whole = (dollars / CENT).to_integral_value()
    if whole != dollars / CENT or whole <= 0:
        raise ValueError(f"A cap is a positive whole number of cents, not {dollars}")
    return str(int(whole))


def dollars(amount: str) -> Decimal:
    """A cost the platform reports in cents, as an integer string, in dollars."""
    if not amount.isdigit():
        raise ValueError(f"A cost in cents is a whole number, not {amount!r}")
    return (Decimal(int(amount)) * CENT).quantize(CENT)


# -- the vocabulary --------------------------------------------------------------------------


@dataclass(frozen=True)
class Remote:
    """A hosted agent, version and environment, or an Azure deployment, protocol and host."""

    agent_id: str
    agent_version: int
    environment_id: str


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    input: dict[str, Any]


@dataclass(frozen=True)
class ToolAnswer:
    text: str
    is_error: bool = False


@dataclass(frozen=True)
class SessionOpened:
    session_id: str


@dataclass(frozen=True)
class Search:
    id: str
    query: str
    results: list[dict[str, str]]  # url, title, extract
    at: str
    error: str | None = None  # the search did not answer


@dataclass(frozen=True)
class PageRead:
    id: str
    url: str
    text: str | None  # None when the reading failed
    error: str | None
    at: str


@dataclass(frozen=True)
class Cost:
    amount: Decimal | None  # unknown during an unmetered request


@dataclass(frozen=True)
class CheckActive:
    """Recheck the run and caller before transmitting any more case data."""

    outbound: bool = False


@dataclass(frozen=True)
class Raw:
    """An event as the platform gave it, for the run's record."""

    event: dict[str, Any]


Event = SessionOpened | Search | PageRead | Cost | Raw | CheckActive


@dataclass
class Ending:
    status: Literal["finished", "stopped_at_cap", "failed"]
    failure: str | None = None
    cost: Decimal | None = None
    session_id: str | None = None


class RunnerError(Exception):
    """The platform could not do what a run needs; words for a person."""


class Runner(Protocol):
    @property
    def model(self) -> str: ...

    def define(
        self, definition: Definition, known: Remote | None, environment_id: str | None = None
    ) -> Remote:
        """Make sure the platform holds the agent as defined, creating or updating it.
        `known` is what it held for the last definition; `environment_id` the
        organisation's one environment, if the other agent already made it."""

    def run(
        self,
        *,
        definition: Definition,
        remote: Remote,
        title: str,
        first_message: str,
        cap: Decimal,
        answer: Callable[[ToolCall], ToolAnswer],
        take: Callable[[Event], None],
        deadline: float,
    ) -> Ending:
        """Open a session under the cap, send the first message, follow the session,
        answer each tool call and pass on each event, until the session ends or the
        deadline (`time.monotonic()`) passes."""

    def forget(self, session_id: str) -> None:
        """Ask the platform to delete a session."""
