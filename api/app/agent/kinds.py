"""Which agents a submission calls for (depth contract 17, A1). Code picks from the
submission's lines; no model chooses, and neither agent calls the other."""

from __future__ import annotations

from collections.abc import Iterable

from app.enums import AgentKind, Line

LINES_OF: dict[AgentKind, tuple[Line, ...]] = {
    AgentKind.CASUALTY: (
        Line.GENERAL_LIABILITY,
        Line.COMMERCIAL_AUTO,
        Line.WORKERS_COMPENSATION,
        Line.EXCESS,
    ),
    AgentKind.PROPERTY: (Line.PROPERTY,),
}

WORDS: dict[AgentKind, str] = {
    AgentKind.CASUALTY: "the casualty agent",
    AgentKind.PROPERTY: "the property agent",
}


def lines_for(agent: AgentKind, lines: Iterable[Line | str]) -> list[Line]:
    """The submission's lines that `agent` works on, in the order of `Line`."""
    held = {Line(line) for line in lines}
    return [line for line in LINES_OF[agent] if line in held]


def agents_for(lines: Iterable[Line | str]) -> list[AgentKind]:
    """Every agent the lines call for: casualty, property, or both."""
    held = list(lines)
    return [agent for agent in AgentKind if lines_for(agent, held)]
