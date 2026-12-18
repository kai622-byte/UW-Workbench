"""The definition of an agent at the platform (depth contract 17, A6, A10): its
instructions, the tool definitions, the model, the effort and whether the web tools are
on, all from code and from the organisation's settings.

Every built-in tool is off but `web_search` and `web_fetch`, which are on only with the
web switch on; no skill is attached at the platform (the skill files are served by a
workbench tool, A9). `DEFINITION_VERSION` names the instructions and the tool definitions
together; a test holds a hash of both for each version, so a change without a new
version fails.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from app.agent import instructions, tools
from app.enums import AgentKind

DEFINITION_VERSION = "agent-definition-5"  # 5: records sent together; losses through get_losses
MODEL = "claude-opus-5-5"
EFFORT = "high"
TOOLSET = "agent_toolset_20260401"
BUILT_IN = ("bash", "read", "write", "edit", "glob", "grep", "web_fetch", "web_search")
WEB_TOOLS = ("web_search", "web_fetch")


@dataclass(frozen=True)
class Definition:
    agent: AgentKind
    version: str
    model: str
    effort: str
    web_enabled: bool
    system: str
    tools: list[dict[str, Any]]
    resource_host: str | None = None

    @property
    def name(self) -> str:
        return f"Underwriting workbench: {self.agent} agent"

    def same_as(self, row: Any) -> bool:
        """Whether a stored definition row holds this definition."""
        return (
            row is not None
            and row.definition_version == self.version
            and row.model == self.model
            and row.effort == self.effort
            and row.web_enabled == self.web_enabled
            and (self.resource_host is None or row.remote_environment_id == self.resource_host)
        )


def platform_tools(web_enabled: bool) -> list[dict[str, Any]]:
    """The built-in toolset with every tool off but the two web tools (on only with the
    switch on, and run without asking: nobody is there to answer), then the custom
    tools."""
    configs: list[dict[str, Any]] = [
        {"name": name, "enabled": False} for name in BUILT_IN if name not in WEB_TOOLS
    ]
    configs += [
        {
            "name": name,
            "enabled": web_enabled,
            "permission_policy": {"type": "always_allow"},
        }
        for name in WEB_TOOLS
    ]
    toolset = {
        "type": TOOLSET,
        "default_config": {"enabled": False},
        "configs": configs,
    }
    return [toolset, *(tool.platform() for tool in tools.given(web_enabled))]


def definition_for(agent: AgentKind, web_enabled: bool) -> Definition:
    return Definition(
        agent=agent,
        version=DEFINITION_VERSION,
        model=MODEL,
        effort=EFFORT,
        web_enabled=web_enabled,
        system=instructions.instructions(agent, web_enabled),
        tools=platform_tools(web_enabled),
    )


def fingerprint() -> str:
    """A hash of every agent's instructions and tool definitions, both ways of the web
    switch, for the test that holds `DEFINITION_VERSION` to them."""
    whole = [
        {
            "agent": str(agent),
            "web": web,
            "system": instructions.instructions(agent, web),
            "tools": platform_tools(web),
        }
        for agent in AgentKind
        for web in (True, False)
    ]
    return hashlib.sha256(json.dumps(whole, sort_keys=True).encode()).hexdigest()
