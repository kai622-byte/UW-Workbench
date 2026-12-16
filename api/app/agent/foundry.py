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
from app.agent.tools.reading import TOPICS
from app.config import Settings
from app.enums import AgentKind

FILE_TOOLS = frozenset(
    {
        "list_skills",
        "read_skill",
        "get_standing",
        "list_documents",
        "read_page",
        "get_facts",
        "get_losses",
        "get_conflicts",
        "record_finding",
        "get_playbook_flags",
    }
)
FILE_REQUIRED = {
    "list_skills",
    "read_skill",
    "get_standing",
    "list_documents",
    "read_page",
    "get_playbook_flags",
}
COMPARISONS = {"get_losses", "get_conflicts", "get_facts"}
FILE_VERSION = f"dbx-{instructions.FILE_VERSION}-{DEFINITION_VERSION}"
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


class Comparisons:
    """Require every topic, including an explicit empty page. Repeats never fill a gap."""

    def __init__(self) -> None:
        self.required = {"get_losses", "get_conflicts", *TOPICS, "other"}
        self.counts: dict[str, int] = {}
        self.read: dict[str, set[int]] = {}

    def record(self, call: ToolCall, result: ToolAnswer) -> None:
        try:
            data = json.loads(result.text)
            topic = call.input["topic"] if call.name == "get_facts" else call.name
            page, pages = data["page"], data["pages"]
            if (
                result.is_error
                or topic not in self.required
                or (call.name == "get_facts" and data["topic"] != topic)
                or type(page) is not int
                or type(pages) is not int
                or not 1 <= page <= pages <= MAX_CALLS
                or page != call.input.get("page", 1)
                or not isinstance(data["items"], list)
                or self.counts.setdefault(topic, pages) != pages
            ):
                raise ValueError
            self.read.setdefault(topic, set()).add(page)
        except (KeyError, TypeError, ValueError):
            raise RunnerError("Incomplete comparison page") from None

    def complete(self) -> bool:
        return self.required == self.read.keys() and all(
            len(self.read[name]) == self.counts[name] for name in self.required
        )


def _remaining(deadline: float) -> float:
    left = deadline - time.monotonic()
    if left <= 0:
        raise RunnerError("The agent reached its time limit")
    return min(left, 60.0)


@dataclass
class FoundryRunner:
    client: llm.FoundryGptClient | llm.DatabricksResponses
    host: str
    effort: str
    input_rate: Decimal
    output_rate: Decimal
    restricted: bool = False

    @property
    def file_only(self) -> bool:
        return self.restricted or isinstance(self.client, llm.DatabricksResponses)

    @property
    def model(self) -> str:
        return self.client.model

    def definition(self, agent: AgentKind) -> Definition:
        return Definition(
            agent,
            FILE_VERSION if self.file_only else VERSION,
            self.model,
            self.effort,
            False,
            instructions.file_review(agent)
            if self.file_only
            else instructions.instructions(agent, False),
            [
                {
                    "type": "function",
                    "name": t.name,
                    "description": t.description,
                    "parameters": _parameters(t),
                    "strict": False,
                }
                for t in tools.given(False)
                if not self.file_only or t.name in FILE_TOOLS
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
        comparisons = Comparisons()
        total = Decimal(0)
        cost = None
        take(
            Raw(
                {
                    "type": "databricks.configuration"
                    if self.file_only
                    else "foundry.configuration",
                    **(
                        {"endpoint": self.host, "snapshot": self.client.approval.model}
                        if isinstance(self.client, llm.DatabricksResponses)
                        else {}
                    ),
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
                if self.file_only:
                    # Reserve the entire approved context plus the requested output.
                    reserve = (400000 * self.input_rate + 16000 * self.output_rate) / 1000000
                    if total + reserve > cap:
                        return Ending("stopped_at_cap", cost=cost or Decimal(0))
                if isinstance(self.client, llm.DatabricksResponses):
                    from app.databricks.serving import verify

                    verify(self.client.workspace, self.client.approval)
                take(CheckActive(outbound=True))
                timeout = _remaining(deadline)
                cost = None
                take(Cost(None))
                if self.file_only:
                    print('{"event":"review_dispatch"}', flush=True)
                body = self.client.agent_turn(definition.system, definition.tools, history, timeout)
                take(Raw(body))
                if self.file_only:
                    print('{"event":"review_response"}', flush=True)
                total += self._charge(body.get("usage"))
                if self.file_only and (
                    body["usage"]["input_tokens"] > 400000
                    or type(body["usage"]["total_tokens"]) is not int
                ):
                    raise RunnerError("Unexpected model usage. The total cost is unknown.")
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
                if (
                    isinstance(self.client, llm.DatabricksResponses)
                    and body.get("model") != self.client.approval.model
                ):
                    raise RunnerError("The response does not name the approved model")
                calls = _calls(body.get("output"), seen)
                if self.file_only and any(c.name not in FILE_TOOLS for c in calls):
                    raise RunnerError("A tool was outside the approved file review")
                if not calls:
                    if self.file_only:
                        if not succeeded >= FILE_REQUIRED or not comparisons.complete():
                            raise RunnerError("The file review ended before the required reads")
                    elif not (
                        {"list_skills", "get_standing", "start_playbook_reading"} <= succeeded
                        and any(
                            tools.REGISTRY[n].step == 2 and n != "record_finding" for n in succeeded
                        )
                    ):
                        raise RunnerError("The agent ended before working through the review")
                    return Ending("finished", cost=cost)
                history.extend(
                    item
                    for item in body["output"]
                    if item["type"] in ("reasoning", "function_call")
                )
                for call in calls:
                    _remaining(deadline)
                    result = answer(call)
                    if self.file_only and result.is_error:
                        raise RunnerError("A required file review tool was refused")
                    if self.file_only and call.name in COMPARISONS:
                        comparisons.record(call, result)
                    if self.file_only and call.name == "read_skill":
                        if (
                            call.input.get("skill") == "recording-findings"
                            and call.input.get("path", "SKILL.md") == "SKILL.md"
                            and call.input.get("page", 1) == 1
                        ):
                            succeeded.add(call.name)
                    elif not result.is_error or call.name == "start_playbook_reading":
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
            message = str(exc)
            if self.file_only:
                print('{"event":"review_failed"}', flush=True)
                message = message.replace("The Foundry", "Foundry").replace(
                    "Foundry", "The model endpoint"
                )
            return Ending("failed", message, cost=cost)


def rate(value: str, name: str) -> Decimal:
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
    sent = rate(settings.agent_input_usd_per_million, "AGENT_INPUT_USD_PER_MILLION")
    received = rate(settings.agent_output_usd_per_million, "AGENT_OUTPUT_USD_PER_MILLION")
    return match[1], sent, received


def configured(settings: Settings) -> FoundryRunner:
    host, sent, received = validate_settings(settings)
    client = llm.live_client(settings)
    if not isinstance(client, llm.FoundryGptClient):
        raise llm.ModelUnavailable("The Foundry Responses client is unavailable")
    return FoundryRunner(
        client, host, settings.model_effort, sent, received, restricted=bool(settings.installed_org)
    )
