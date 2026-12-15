"""Workbench owns the conversation, function dispatch and spend limit on Azure Responses."""

from __future__ import annotations

import json
import math
import re
import time
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass
from decimal import ROUND_UP, Decimal
from typing import Any

from app import llm
from app.agent import instructions, tools
from app.agent.definition import DEFINITION_VERSION, Definition
from app.agent.runner import (
    CENT,
    CheckActive,
    Cost,
    Ending,
    Event,
    Raw,
    Remote,
    RunnerError,
    ToolAnswer,
    ToolCall,
)
from app.agent.tools.base import Tool
from app.config import Settings
from app.enums import AgentKind

MAX_TURNS = 64
MAX_CALLS = 256
PREFIX = "foundry-"
VERSION = f"{PREFIX}v2-{DEFINITION_VERSION}"
WEB_UNSUPPORTED = "Turn off the agent web search before using the Foundry runner"
JSON = dict[str, Any]


def _parameters(tool: Tool) -> JSON:
    """Azure needs a schema for the evidence value even though its scalar type varies."""
    if tool.name != "record_finding":
        return tool.input_schema
    schema = deepcopy(tool.input_schema)
    value = schema["properties"]["sides"]["items"]["properties"]["value"]
    value["anyOf"] = [{"type": t} for t in ("string", "number", "boolean", "null")]
    return schema


def _matches(value: Any, schema: JSON) -> bool:
    """The subset used by the Workbench tools. Optional arguments require strict=False."""
    match schema.get("type"):
        case "object":
            fields = schema["properties"]
            return (
                isinstance(value, dict)
                and set(schema["required"]) <= value.keys() <= fields.keys()
                and all(_matches(v, fields[k]) for k, v in value.items())
            )
        case "array":
            return (
                isinstance(value, list)
                and len(value) >= schema.get("minItems", 0)
                and all(_matches(v, schema["items"]) for v in value)
            )
        case "string":
            return (
                isinstance(value, str)
                and len(value) <= schema.get("maxLength", 100000)
                and ("enum" not in schema or value in schema["enum"])
            )
        case "integer":
            return type(value) is int and schema.get("minimum", 1) <= value <= 2**31 - 1
        case None:
            # A quoted value has no fixed type. The evidence checker compares it to the page.
            return not isinstance(value, (dict, list)) and (
                not isinstance(value, float) or math.isfinite(value)
            )
        case _:
            return False


def _unique(pairs: list[tuple[str, Any]]) -> JSON:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def _calls(output: Any, seen: set[str]) -> list[ToolCall]:
    """Check the entire batch before allowing any side effect."""
    if not isinstance(output, list) or not output:
        raise RunnerError("Foundry returned no agent output")
    calls = []
    finished = False
    for item in output:
        if not isinstance(item, dict) or item.get("status", "completed") != "completed":
            raise RunnerError("Foundry returned an incomplete item")
        match item.get("type"):
            case "reasoning":
                if not item.get("encrypted_content"):
                    raise RunnerError("Foundry did not supply encrypted reasoning for continuation")
            case "message":
                content = item.get("content")
                if (
                    item.get("role") != "assistant"
                    or not isinstance(content, list)
                    or not content
                    or not all(
                        isinstance(c, dict)
                        and c.get("type") == "output_text"
                        and isinstance(c.get("text"), str)
                        and c["text"].strip()
                        for c in content
                    )
                ):
                    raise RunnerError("Foundry refused or did not complete the review")
                finished = True
            case "function_call":
                key, name, args = item.get("call_id"), item.get("name"), item.get("arguments")
                if not isinstance(key, str) or not 1 <= len(key) <= 64 or key in seen:
                    raise RunnerError("Foundry returned a missing or repeated tool call ID")
                if len(seen) >= MAX_CALLS:
                    raise RunnerError("The agent reached its tool call limit")
                seen.add(key)
                tool = tools.REGISTRY.get(name) if isinstance(name, str) else None
                if tool is None or tool.web:
                    raise RunnerError("Foundry requested a tool unavailable to this agent")
                try:
                    if not isinstance(args, str):
                        raise ValueError
                    given = json.loads(args, object_pairs_hook=_unique)
                    if not _matches(given, tool.input_schema):
                        raise ValueError
                except (ValueError, RecursionError):
                    raise RunnerError("Foundry returned invalid tool arguments") from None
                calls.append(ToolCall(key, tool.name, given))
            case _:
                raise RunnerError("Foundry returned an unsupported output item")
    if not calls and not finished:
        raise RunnerError("Foundry did not complete the review")
    return calls


def _remaining(deadline: float) -> float:
    left = deadline - time.monotonic()
    if left <= 0:
        raise RunnerError("The agent reached its time limit")
    return min(left, 60.0)


@dataclass
class FoundryRunner:
    client: llm.FoundryGptClient
    host: str
    effort: str
    input_rate: Decimal
    output_rate: Decimal

    @property
    def model(self) -> str:
        return self.client.model

    def definition(self, agent: AgentKind) -> Definition:
        return Definition(
            agent,
            VERSION,
            self.model,
            self.effort,
            False,
            instructions.instructions(agent, False),
            [
                {
                    "type": "function",
                    "name": t.name,
                    "description": t.description,
                    "parameters": _parameters(t),
                    "strict": False,
                }
                for t in tools.given(False)
            ],
            resource_host=self.host,
        )

    def define(
        self, definition: Definition, known: Remote | None, environment_id: str | None = None
    ) -> Remote:
        return Remote(self.model, 1, self.host)

    def forget(self, session_id: str) -> None:
        raise RunnerError("Stateless Responses cannot delete a Managed Agents session")

    def _charge(self, usage: Any) -> Decimal:
        if not isinstance(usage, dict):
            raise RunnerError("Foundry omitted token usage. The total cost is unknown.")
        sent, received = usage.get("input_tokens"), usage.get("output_tokens")
        if (
            type(sent) is not int
            or type(received) is not int
            or not 0 < sent <= 100_000_000
            or not 0 < received <= 16000
            or usage.get("total_tokens") != sent + received
        ):
            raise RunnerError("Foundry returned invalid token usage. The total cost is unknown.")
        return (self.input_rate * sent + self.output_rate * received) / 1_000_000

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
        history: list[JSON] = [{"role": "user", "content": first_message}]
        seen: set[str] = set()
        succeeded: set[str] = set()
        total = Decimal(0)
        cost = None
        take(
            Raw(
                {
                    "type": "foundry.configuration",
                    "deployment": self.model,
                    "version": definition.version,
                    "input_usd_per_million": str(self.input_rate),
                    "output_usd_per_million": str(self.output_rate),
                }
            )
        )
        try:
            if remote != self.define(definition, None) or definition != self.definition(
                definition.agent
            ):
                raise RunnerError("The Foundry deployment or definition changed")
            for _ in range(MAX_TURNS):
                _remaining(deadline)
                take(CheckActive())
                timeout = _remaining(deadline)
                cost = None
                take(Cost(None))
                body = self.client.agent_turn(definition.system, definition.tools, history, timeout)
                take(Raw(body))
                total += self._charge(body.get("usage"))
                cost = total.quantize(CENT, rounding=ROUND_UP)
                take(Cost(cost))
                _remaining(deadline)
                take(CheckActive())
                if total >= cap:
                    return Ending("stopped_at_cap", cost=cost)
                if (
                    body.get("status") != "completed"
                    or body.get("error")
                    or body.get("incomplete_details")
                ):
                    raise RunnerError("Foundry did not complete the response")
                calls = _calls(body.get("output"), seen)
                if not calls:
                    if not (
                        {"list_skills", "get_standing", "start_playbook_reading"} <= succeeded
                        and any(
                            tools.REGISTRY[n].step == 2 and n != "record_finding" for n in succeeded
                        )
                    ):
                        raise RunnerError("The agent ended before working through the review")
                    return Ending("finished", cost=cost)
                history.extend(body["output"])
                for call in calls:
                    _remaining(deadline)
                    result = answer(call)
                    if not result.is_error or call.name == "start_playbook_reading":
                        succeeded.add(call.name)
                    history.append(
                        {
                            "type": "function_call_output",
                            "call_id": call.id,
                            "output": "Tool refused: " + result.text
                            if result.is_error
                            else result.text,
                        }
                    )
            raise RunnerError("The agent reached its turn limit")
        except (llm.ModelError, llm.ModelUnavailable, RunnerError) as exc:
            return Ending("failed", str(exc), cost=cost)


def _rate(value: str, name: str) -> Decimal:
    if not re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,6})?", value) or Decimal(value) <= 0:
        raise llm.ModelUnavailable(f"Set {name} to a positive USD rate per million tokens")
    return Decimal(value)


def validate_settings(settings: Settings) -> tuple[str, Decimal, Decimal]:
    if settings.model_route != llm.FOUNDRY_GPT or settings.model_mode != "live":
        raise llm.ModelUnavailable(
            "The Foundry runner requires MODEL_ROUTE=foundry-gpt and MODEL_MODE=live"
        )
    missing = llm.missing_settings(settings)
    if missing:
        raise llm.ModelUnavailable("The Foundry runner needs " + ", ".join(missing))
    if not re.fullmatch(r"[!-~]+", settings.foundry_api_key):
        raise llm.ModelUnavailable("Check FOUNDRY_API_KEY")
    match = re.fullmatch(
        r"https://([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.(?:openai|services\.ai)\.azure\.com)/openai/v1/?",
        settings.foundry_openai_base_url,
    )
    if not match:
        raise llm.ModelUnavailable(
            "Set FOUNDRY_OPENAI_BASE_URL to an HTTPS Azure OpenAI v1 resource endpoint"
        )
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,99}", settings.model_name):
        raise llm.ModelUnavailable("Check the deployment name in MODEL_NAME")
    if settings.model_effort == "max":
        raise llm.ModelUnavailable("The Foundry runner does not support MODEL_EFFORT=max")
    sent = _rate(settings.agent_input_usd_per_million, "AGENT_INPUT_USD_PER_MILLION")
    received = _rate(settings.agent_output_usd_per_million, "AGENT_OUTPUT_USD_PER_MILLION")
    return match[1], sent, received


def configured(settings: Settings) -> FoundryRunner:
    host, sent, received = validate_settings(settings)
    client = llm.live_client(settings)
    if not isinstance(client, llm.FoundryGptClient):
        raise llm.ModelUnavailable("The Foundry Responses client is unavailable")
    return FoundryRunner(client, host, settings.model_effort, sent, received)
