"""The one place the workbench talks to a language model.

Callers ask for a structured answer to a named task and get back a dictionary
that matches the schema they sent. Nothing else in the codebase imports a model
SDK (the `anthropic` package, and `openai` for the GPT route).

Three routes (`MODEL_ROUTE`, `docs/lanes/bg-foundry-route.md`); a route never
stands in for another:

- ``anthropic``       Claude through the Anthropic API (the default);
- ``foundry-claude``  Claude through Microsoft Foundry, the same request without
                      the server-side fallback Foundry does not offer;
- ``foundry-gpt``     a GPT deployment through Foundry's OpenAI v1 address, with the
                      Responses API and a strict JSON schema.

Three modes (`MODEL_MODE`):

- ``live``    call the route's API;
- ``record``  call it and save each response under the recordings directory;
- ``replay``  answer only from saved responses. Tests and CI use this, so they
              need no key and cost nothing. A recording belongs to the route and
              effort it was made on and is never replayed on another.

A model never sets a price and is never the last word on a value: whatever
comes back from here is checked in code and reviewed by a person.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, Protocol

if TYPE_CHECKING:
    from app.databricks.config import Approval
    from app.databricks.workspace import Workspace

from app.config import Settings, get_settings

log = logging.getLogger(__name__)

ANTHROPIC = "anthropic"
FOUNDRY_CLAUDE = "foundry-claude"
FOUNDRY_GPT = "foundry-gpt"
ROUTES = (ANTHROPIC, FOUNDRY_CLAUDE, FOUNDRY_GPT)
# A recording made on the Anthropic route at this effort hashes as it did before there
# were routes, so the recordings made then still answer (D10).
ORIGINAL_EFFORT = "high"

# On GPT, `max_output_tokens` covers the reasoning and the answer together. A caller's
# `max_tokens` is room for the answer; this is added for the reasoning (Microsoft's
# guidance for reasoning models), so a small answer is not cut off before it starts.
GPT_REASONING_RESERVE = 25_000
# What a GPT deployment takes as PDF input: 50 MB a file and 50 MB a request.
GPT_FILE_LIMIT = 50 * 1024 * 1024
GPT_REQUEST_FILE_LIMIT = 50 * 1024 * 1024
# The events a GPT stream ends with, each carrying the whole response.
_GPT_FINISHED = ("response.completed", "response.incomplete", "response.failed")


class ModelUnavailable(Exception):
    """No model can be reached: no key, a wrong setting, no network, or no recording in
    replay mode. Work waits; nothing is marked failed."""


class ModelError(Exception):
    """The model answered, but not with something usable (refused, cut off, not JSON),
    or the request was one the route cannot take."""


@dataclass(frozen=True)
class Part:
    """One piece of what the model is shown: text, or a whole PDF."""

    kind: Literal["text", "pdf"]
    text: str = ""
    data: bytes = b""

    @staticmethod
    def of_text(text: str) -> Part:
        return Part("text", text=text)

    @staticmethod
    def of_pdf(data: bytes) -> Part:
        return Part("pdf", data=data)


@dataclass(frozen=True)
class Reply:
    data: dict[str, Any]
    # The model that answered, as reported (on Foundry, not the deployment's name).
    model: str
    # input_tokens (not read from or written to the cache), output_tokens,
    # cache_read_input_tokens, cache_creation_input_tokens; GPT adds reasoning_tokens.
    usage: dict[str, int] = field(default_factory=dict)


class ModelClient(Protocol):
    @property
    def model(self) -> str: ...

    def structured(
        self,
        *,
        task: str,
        prompt_version: str,
        system: str,
        parts: list[Part],
        schema: dict[str, Any],
        max_tokens: int = 16000,
    ) -> Reply:
        """Answer `task` with JSON that matches `schema`."""
        ...


def request_key(
    *,
    task: str,
    prompt_version: str,
    model: str,
    system: str,
    parts: list[Part],
    schema: Any,
    route: str = ANTHROPIC,
    effort: str = ORIGINAL_EFFORT,
) -> str:
    """A stable name for a request, so a recorded answer can be found again. The route
    and effort are part of it, except on the Anthropic route at the original effort,
    which hashes as it always has."""
    digest = hashlib.sha256()
    pieces = [task, prompt_version, model, system, json.dumps(schema, sort_keys=True)]
    if (route, effort) != (ANTHROPIC, ORIGINAL_EFFORT):
        pieces += [f"route={route}", f"effort={effort}"]
    for piece in pieces:
        digest.update(piece.encode())
        digest.update(b"\x00")
    for part in parts:
        digest.update(part.kind.encode())
        digest.update(part.text.encode() if part.kind == "text" else part.data)
        digest.update(b"\x00")
    return digest.hexdigest()


# -- what a route's structured output takes ----------------------------------------------

# Keywords GPT's strict mode refuses (on Azure), and its size limits.
_GPT_REFUSED = (
    "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf",
    "minLength", "maxLength", "pattern", "format",
    "minItems", "maxItems", "uniqueItems", "contains", "minContains", "maxContains",
    "minProperties", "maxProperties", "patternProperties", "propertyNames",
    "unevaluatedProperties", "unevaluatedItems", "dependentRequired", "dependentSchemas",
    "allOf", "oneOf", "not", "if", "then", "else",
)  # fmt: skip
_GPT_MAX_PROPERTIES = 100
_GPT_MAX_NESTING = 5
# Anthropic's documented limits on structured output.
_CLAUDE_REFUSED = (
    "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf",
    "minLength", "maxLength",
)  # fmt: skip
_CLAUDE_MAX_UNIONS = 16
_CLAUDE_MAX_OPTIONAL = 24


def _types(node: dict[str, Any]) -> list[str]:
    kind = node.get("type")
    return [kind] if isinstance(kind, str) else list(kind or [])


def _children(
    node: dict[str, Any], path: str, *, definitions: bool = True
) -> Iterator[tuple[str, Any]]:
    for name, child in (node.get("properties") or {}).items():
        yield f"{path}.{name}" if path else name, child
    if isinstance(node.get("items"), dict):
        yield f"{path}[]", node["items"]
    if isinstance(node.get("additionalProperties"), dict):
        yield f"{path}{{}}", node["additionalProperties"]
    for word in ("anyOf", "oneOf", "allOf"):
        for n, child in enumerate(node.get(word) or []):
            yield f"{path}({word} {n + 1})", child
    for word in ("$defs", "definitions") if definitions else ():
        for name, child in (node.get(word) or {}).items():
            yield f"{path}#{name}", child


def _is_object(node: dict[str, Any]) -> bool:
    return "object" in _types(node) or "properties" in node


def _gpt_misfits(schema: dict[str, Any]) -> list[str]:
    out: list[str] = []
    if _types(schema) != ["object"]:
        out.append("the root is not an object")
    count = 0

    def walk(node: Any, path: str, depth: int) -> None:
        nonlocal count
        if not isinstance(node, dict):
            return
        where = path or "the root"
        out.extend(f"{where} uses {word}" for word in _GPT_REFUSED if word in node)
        if _is_object(node):
            depth += 1
            if depth == _GPT_MAX_NESTING + 1:
                out.append(f"{where} is nested more than {_GPT_MAX_NESTING} levels deep")
            properties = node.get("properties") or {}
            count += len(properties)
            if node.get("additionalProperties") is not False:
                out.append(
                    f"{where} is an open map"
                    if isinstance(node.get("additionalProperties"), dict)
                    else f"{where} does not set additionalProperties to false"
                )
            required = set(node.get("required") or [])
            out.extend(
                f"{where}: {name} is not required (an optional value is a union with null)"
                for name in properties
                if name not in required
            )
        for child_path, child in _children(node, path):
            walk(child, child_path, depth)

    walk(schema, "", 0)
    if count > _GPT_MAX_PROPERTIES:
        out.append(f"{count} properties, more than {_GPT_MAX_PROPERTIES}")
    return out


def _claude_misfits(schema: dict[str, Any]) -> list[str]:
    out: list[str] = []
    unions = optional = 0
    definitions = {
        **{f"#/$defs/{k}": v for k, v in (schema.get("$defs") or {}).items()},
        **{f"#/definitions/{k}": v for k, v in (schema.get("definitions") or {}).items()},
        "#": schema,
    }

    def walk(node: Any, path: str, refs: tuple[str, ...]) -> None:
        nonlocal unions, optional
        if not isinstance(node, dict):
            return
        where = path or "the root"
        ref = node.get("$ref")
        if isinstance(ref, str):
            if ref in refs:
                out.append(f"{where} refers to itself ({ref}): a recursive schema")
                return
            if ref in definitions:
                walk(definitions[ref], path, (*refs, ref))
        out.extend(f"{where} uses {word}" for word in _CLAUDE_REFUSED if word in node)
        if len(_types(node)) > 1 or "anyOf" in node:
            unions += 1
        if _is_object(node):
            if node.get("additionalProperties") is not False:
                out.append(f"{where} does not set additionalProperties to false")
            required = set(node.get("required") or [])
            optional += sum(1 for name in node.get("properties") or {} if name not in required)
        # Definitions are walked where they are used.
        for child_path, child in _children(node, path, definitions=False):
            walk(child, child_path, refs)

    walk(schema, "", ("#",))
    if unions > _CLAUDE_MAX_UNIONS:
        out.append(f"{unions} union-typed values, more than {_CLAUDE_MAX_UNIONS}")
    if optional > _CLAUDE_MAX_OPTIONAL:
        out.append(f"{optional} optional values, more than {_CLAUDE_MAX_OPTIONAL}")
    return out


def schema_misfits(schema: dict[str, Any], route: str = FOUNDRY_GPT) -> list[str]:
    """Why `schema` does not fit the route's structured output, in words; empty if it
    fits. GPT's strict mode on Azure, or Anthropic's documented rules for the two Claude
    routes. Only the GPT route refuses a request on these grounds before sending it; on
    the Claude routes the API's own answer is the refusal."""
    return _gpt_misfits(schema) if route == FOUNDRY_GPT else _claude_misfits(schema)


# -- Claude: the Anthropic API, or Microsoft Foundry ---------------------------------------


def claude_request(
    *,
    model: str,
    effort: str,
    system: str,
    parts: list[Part],
    schema: dict[str, Any],
    max_tokens: int,
    fallbacks: bool,
) -> dict[str, Any]:
    """The one request both Claude routes send, so they cannot drift. `fallbacks` is
    the Anthropic API's server-side fallback, which Foundry does not offer."""
    content: list[dict[str, Any]] = []
    for part in parts:
        if part.kind == "pdf":
            content.append(
                {
                    "type": "document",
                    "source": {
                        "type": "base64",
                        "media_type": "application/pdf",
                        "data": base64.standard_b64encode(part.data).decode("ascii"),
                    },
                }
            )
        else:
            content.append({"type": "text", "text": part.text})
    request: dict[str, Any] = {
        "model": model,
        "max_tokens": max_tokens,
        # The instructions and schema are the same on every call for a task, so they
        # are cached; the document comes after them.
        "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        "messages": [{"role": "user", "content": content}],
        "thinking": {"type": "adaptive"},
        "output_config": {
            "effort": effort,
            "format": {"type": "json_schema", "schema": schema},
        },
    }
    if fallbacks:
        # If a safety classifier declines a request, the API retries it on another
        # model instead of failing the document.
        request["betas"] = ["server-side-fallback-2026-07-01"]
        request["fallbacks"] = "default"
    return request


class AnthropicModelClient:
    """Claude through the Anthropic API."""

    route = ANTHROPIC
    _service = "The Anthropic API"
    _fallbacks = True

    def __init__(self, api_key: str, model: str, effort: str) -> None:
        import anthropic

        self._anthropic = anthropic
        self._client: Any = anthropic.Anthropic(api_key=api_key)
        self._model = model
        self._effort = effort

    @property
    def model(self) -> str:
        return self._model

    def _unavailable(self, exc: Any) -> str | None:
        """Why an API error means no model can be reached, or None if it does not."""
        anthropic = self._anthropic
        if isinstance(exc, anthropic.AuthenticationError | anthropic.PermissionDeniedError):
            return f"{self._service} rejected the key: {exc.message}"
        return None

    def structured(
        self,
        *,
        task: str,
        prompt_version: str,
        system: str,
        parts: list[Part],
        schema: dict[str, Any],
        max_tokens: int = 16000,
    ) -> Reply:
        anthropic = self._anthropic
        request = claude_request(
            model=self._model,
            effort=self._effort,
            system=system,
            parts=parts,
            schema=schema,
            max_tokens=max_tokens,
            fallbacks=self._fallbacks,
        )
        try:
            # Streamed, so a long extraction does not run into an HTTP timeout.
            with self._client.beta.messages.stream(**request) as stream:
                message = stream.get_final_message()
        except anthropic.APIConnectionError as exc:
            raise ModelUnavailable(f"{self._service} could not be reached") from exc
        except anthropic.APIStatusError as exc:
            reason = self._unavailable(exc)
            if reason is not None:
                raise ModelUnavailable(reason) from exc
            raise ModelError(
                f"{self._service.removeprefix('The ')} error {exc.status_code}: {exc.message}"
            ) from exc

        if message.stop_reason == "refusal":
            raise ModelError(f"The model declined the request for task {task}")
        if message.stop_reason == "max_tokens":
            raise ModelError(
                f"The model's answer for task {task} was cut off at {max_tokens} tokens"
            )
        text = next((block.text for block in message.content if block.type == "text"), None)
        if text is None:
            raise ModelError(f"The model returned no text for task {task}")
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ModelError(f"The model's answer for task {task} was not JSON") from exc
        usage = message.usage
        return Reply(
            data=data,
            # The model that actually answered, which differs after a fallback.
            model=message.model,
            usage={
                "input_tokens": usage.input_tokens,
                "output_tokens": usage.output_tokens,
                "cache_read_input_tokens": usage.cache_read_input_tokens or 0,
                "cache_creation_input_tokens": usage.cache_creation_input_tokens or 0,
            },
        )


class FoundryClaudeClient(AnthropicModelClient):
    """Claude through Microsoft Foundry: the Anthropic request without the server-side
    fallback, so a request a safety classifier declines is an error, and the document
    waits for a person. `model` is the deployment's name."""

    route = FOUNDRY_CLAUDE
    _service = "Microsoft Foundry"
    _fallbacks = False

    def __init__(
        self, api_key: str, base_url: str, model: str, effort: str, *, http_client: Any = None
    ) -> None:
        import anthropic

        self._anthropic = anthropic
        self._client = anthropic.AnthropicFoundry(
            api_key=api_key, base_url=base_url, http_client=http_client
        )
        self._model = model
        self._effort = effort

    def _unavailable(self, exc: Any) -> str | None:
        if isinstance(exc, self._anthropic.NotFoundError):
            return (
                f"Microsoft Foundry has no deployment {self._model} at "
                f"FOUNDRY_ANTHROPIC_BASE_URL: {exc.message}"
            )
        return super()._unavailable(exc)


# -- GPT through Microsoft Foundry ------------------------------------------------------


def _format_name(task: str) -> str:
    """The name strict output carries: letters, digits, _ and -, at most 64."""
    return re.sub(r"[^A-Za-z0-9_-]", "_", task)[:64]


def _megabytes(size: int) -> str:
    return f"{size / (1024 * 1024):.1f} MB"


@dataclass(frozen=True)
class DatabricksResponses:
    workspace: Workspace
    approval: Approval

    @property
    def model(self) -> str:
        return self.approval.name

    def agent_turn(
        self,
        system: str,
        tools: list[dict[str, Any]],
        history: list[dict[str, Any]],
        timeout: float,
    ) -> dict[str, Any]:
        from app.installation.base import Refused

        try:
            response = self.workspace.request(
                "POST",
                "/ai-gateway/openai/v1/responses",
                timeout=timeout,
                json={
                    "model": self.model,
                    "instructions": system,
                    "input": history,
                    "tools": tools,
                    "reasoning": {"effort": self.approval.effort},
                    "include": ["reasoning.encrypted_content"],
                    "store": False,
                    "max_output_tokens": 16000,
                },
            )
            if response.status_code != 200:
                raise ModelUnavailable("The approved endpoint refused the review")
            body = response.json()
        except (ValueError, RecursionError, Refused):
            raise ModelError("The endpoint did not return a usable response") from None
        if not isinstance(body, dict):
            raise ModelError("Invalid endpoint response")
        return body


class FoundryGptClient:
    """A GPT deployment through Foundry's OpenAI v1 address, with the Responses API.
    `model` is the deployment's name."""

    route = FOUNDRY_GPT

    def __init__(
        self, api_key: str, base_url: str, deployment: str, effort: str, *, http_client: Any = None
    ) -> None:
        import openai

        self._openai = openai
        self._client: Any = openai.OpenAI(
            api_key=api_key,
            base_url=base_url,
            http_client=http_client or openai.DefaultHttpxClient(follow_redirects=False),
        )
        self._deployment = deployment
        self._effort = effort

    @property
    def model(self) -> str:
        return self._deployment

    def agent_turn(
        self,
        system: str,
        tools: list[dict[str, Any]],
        history: list[dict[str, Any]],
        timeout: float,
    ) -> dict[str, Any]:
        """Keep the complete ordered output for stateless continuation, without SDK defaults."""
        try:
            response = self._client.with_options(
                max_retries=0, timeout=timeout
            ).responses.with_raw_response.create(
                model=self._deployment,
                instructions=system,
                input=history,
                tools=tools,
                reasoning={"effort": self._effort},
                include=["reasoning.encrypted_content"],
                store=False,
                max_output_tokens=16000,
            )
            body = response.http_response.json()
        except (self._openai.AuthenticationError, self._openai.PermissionDeniedError):
            raise ModelUnavailable("Foundry refused access to the agent deployment") from None
        except self._openai.APIStatusError as exc:
            raise ModelUnavailable(
                f"Foundry refused the Responses request (HTTP {exc.status_code}). "
                "Check the deployment and supported capabilities."
            ) from None
        except self._openai.APIError:
            raise ModelUnavailable("The Foundry Responses request failed") from None
        except (ValueError, RecursionError):
            raise ModelError("Foundry returned invalid JSON") from None
        if not isinstance(body, dict):
            raise ModelError("Foundry returned an invalid response")
        return body

    def request(
        self,
        *,
        task: str,
        prompt_version: str,
        system: str,
        parts: list[Part],
        schema: dict[str, Any],
        max_tokens: int = 16000,
    ) -> dict[str, Any]:
        """What is sent, or `ModelError` if the route cannot take it (nothing is sent)."""
        misfits = schema_misfits(schema, FOUNDRY_GPT)
        if misfits:
            raise ModelError(
                f"The schema of task {task} does not fit route {FOUNDRY_GPT}: " + "; ".join(misfits)
            )
        content: list[dict[str, Any]] = []
        files = documents = 0
        for part in parts:
            if part.kind == "pdf":
                if len(part.data) > GPT_FILE_LIMIT:
                    raise ModelError(
                        f"A document for task {task} is {_megabytes(len(part.data))}; route "
                        f"{FOUNDRY_GPT} takes at most {_megabytes(GPT_FILE_LIMIT)} a file"
                    )
                files += len(part.data)
                documents += 1
                encoded = base64.standard_b64encode(part.data).decode("ascii")
                # The real file name is already in the text part; this one is neutral.
                content.append(
                    {
                        "type": "input_file",
                        "filename": f"document-{documents}.pdf",
                        "file_data": f"data:application/pdf;base64,{encoded}",
                    }
                )
            else:
                content.append({"type": "input_text", "text": part.text})
        if files > GPT_REQUEST_FILE_LIMIT:
            raise ModelError(
                f"The documents for task {task} come to {_megabytes(files)}; route "
                f"{FOUNDRY_GPT} takes at most {_megabytes(GPT_REQUEST_FILE_LIMIT)} a request"
            )
        return {
            "model": self._deployment,
            "instructions": system,
            "input": [{"role": "user", "content": content}],
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": _format_name(task),
                    "schema": schema,
                    "strict": True,
                }
            },
            "reasoning": {"effort": self._effort},
            "max_output_tokens": max_tokens + GPT_REASONING_RESERVE,
            # Without it the service keeps each response for 30 days.
            "store": False,
            "prompt_cache_key": f"{task}:{prompt_version}"[:64],
        }

    def _final(self, request: dict[str, Any], task: str) -> Any:
        """The response the stream ended with: completed, incomplete or failed. The raw
        events are read here, not through the SDK's stream helper, so an error the server
        sends at any point keeps its code and message."""
        openai = self._openai
        final = None
        done: dict[int, Any] = {}
        try:
            # Streamed, so a long extraction does not run into an HTTP timeout.
            with self._client.responses.create(**request, stream=True) as stream:
                for event in stream:
                    if event.type == "response.output_item.done":
                        done[event.output_index] = event.item
                    elif event.type in _GPT_FINISHED:
                        final = event.response
                    elif event.type == "error":
                        raise ModelError(
                            f"Microsoft Foundry stopped the answer for task {task}: "
                            f"{getattr(event, 'code', None) or 'error'}: "
                            f"{getattr(event, 'message', '')}"
                        )
        except (openai.AuthenticationError, openai.PermissionDeniedError) as exc:
            raise ModelUnavailable(f"Microsoft Foundry rejected the key: {exc.message}") from exc
        except openai.NotFoundError as exc:
            raise ModelUnavailable(
                f"Microsoft Foundry has no deployment {self._deployment} at "
                f"FOUNDRY_OPENAI_BASE_URL: {exc.message}"
            ) from exc
        except openai.APIConnectionError as exc:
            raise ModelUnavailable("Microsoft Foundry could not be reached") from exc
        except openai.APIStatusError as exc:
            if exc.code == "content_filter":
                raise ModelError(
                    f"The model declined the request for task {task}: the content filter "
                    f"stopped it: {exc.message}"
                ) from exc
            raise ModelError(f"Microsoft Foundry error {exc.status_code}: {exc.message}") from exc
        except openai.APIError as exc:  # an error the stream carried
            raise ModelError(
                f"Microsoft Foundry stopped the answer for task {task}: {exc}"
            ) from exc
        if final is None:
            raise ModelError(f"The answer for task {task} ended before it was complete")
        if not getattr(final, "output", None) and done:
            # The finished response may leave out what the stream already sent.
            final.output = [done[index] for index in sorted(done)]
        return final

    def reply_from(self, response: Any, *, task: str, max_tokens: int) -> Reply:
        """The reply in a finished response, or `ModelError` saying why there is none."""
        status = getattr(response, "status", None)
        if status == "incomplete":
            details = getattr(response, "incomplete_details", None)
            reason = getattr(details, "reason", None)
            if reason == "max_output_tokens":
                raise ModelError(
                    f"The model's answer for task {task} was cut off at "
                    f"{max_tokens + GPT_REASONING_RESERVE} tokens ({max_tokens} for the answer "
                    f"and {GPT_REASONING_RESERVE} for reasoning)"
                )
            if reason == "content_filter":
                raise ModelError(
                    f"The model declined the request for task {task}: the content filter "
                    "stopped the answer"
                )
            raise ModelError(f"The model's answer for task {task} is incomplete ({reason})")
        if status == "failed":
            error = getattr(response, "error", None)
            raise ModelError(
                f"Microsoft Foundry failed the answer for task {task}: "
                f"{getattr(error, 'code', None) or 'error'}: {getattr(error, 'message', '')}"
            )
        if status != "completed":
            raise ModelError(f"The model's answer for task {task} is {status}")
        texts: list[str] = []
        for item in response.output or []:
            # A message the model meant as its answer: not a reasoning item, not commentary.
            if item.type != "message" or getattr(item, "phase", None) not in (None, "final_answer"):
                continue
            for content in item.content or []:
                if content.type == "refusal":
                    raise ModelError(
                        f"The model declined the request for task {task}: {content.refusal}"
                    )
                if content.type == "output_text" and content.text:
                    texts.append(content.text)
        if not texts:
            raise ModelError(f"The model returned no text for task {task}")
        try:
            data = json.loads("".join(texts))
        except json.JSONDecodeError as exc:
            raise ModelError(f"The model's answer for task {task} was not JSON") from exc
        return Reply(data=data, model=response.model, usage=_gpt_usage(response.usage))

    def structured(
        self,
        *,
        task: str,
        prompt_version: str,
        system: str,
        parts: list[Part],
        schema: dict[str, Any],
        max_tokens: int = 16000,
    ) -> Reply:
        request = self.request(
            task=task,
            prompt_version=prompt_version,
            system=system,
            parts=parts,
            schema=schema,
            max_tokens=max_tokens,
        )
        return self.reply_from(self._final(request, task), task=task, max_tokens=max_tokens)


def _gpt_usage(usage: Any) -> dict[str, int]:
    """GPT's usage with the meaning the Anthropic route's has: `input_tokens` is what was
    neither read from nor written to the cache (GPT's figure includes both)."""
    if usage is None:
        return {}
    details = getattr(usage, "input_tokens_details", None)
    cached = getattr(details, "cached_tokens", None) or 0
    written = getattr(details, "cache_write_tokens", None) or 0
    reasoning = getattr(getattr(usage, "output_tokens_details", None), "reasoning_tokens", None)
    return {
        "input_tokens": max(usage.input_tokens - cached - written, 0),
        "output_tokens": usage.output_tokens,
        "cache_read_input_tokens": cached,
        "cache_creation_input_tokens": written,
        "reasoning_tokens": reasoning or 0,
    }


# -- no model, and recordings --------------------------------------------------------------


class NoModelClient:
    """Stands in when the chosen route lacks a setting. Every call says which."""

    def __init__(
        self, model: str, route: str = ANTHROPIC, missing: tuple[str, ...] = ("ANTHROPIC_API_KEY",)
    ) -> None:
        self._model = model
        self._route = route
        self._missing = missing

    @property
    def model(self) -> str:
        return self._model

    def structured(self, **_: Any) -> Reply:
        if not self._missing:
            raise ModelUnavailable("AI is off for this installation. Review the file manually.")
        raise ModelUnavailable(
            f"No language model is configured for route {self._route} "
            f"(set {', '.join(self._missing)})"
        )


class RecordedModelClient:
    """Answers from saved responses; with `live`, also calls the API and saves new ones.
    A recording belongs to its route and effort, from the settings unless given. An
    answer the model gave that could not be used (refused, cut off) is saved too, and
    raised again on replay, so a report replays as it was measured; delete its file to
    ask again. No model being reachable is never saved."""

    def __init__(
        self,
        directory: Path,
        model: str,
        live: ModelClient | None = None,
        *,
        route: str | None = None,
        effort: str | None = None,
    ) -> None:
        self._directory = directory
        self._model = model
        self._live = live
        self._route = route or get_settings().model_route
        self._effort = effort or get_settings().model_effort

    @property
    def model(self) -> str:
        return self._model

    def _path(self, task: str, key: str) -> Path:
        return self._directory / task / f"{key}.json"

    def structured(
        self,
        *,
        task: str,
        prompt_version: str,
        system: str,
        parts: list[Part],
        schema: dict[str, Any],
        max_tokens: int = 16000,
    ) -> Reply:
        key = request_key(
            task=task,
            prompt_version=prompt_version,
            model=self._model,
            system=system,
            parts=parts,
            schema=schema,
            route=self._route,
            effort=self._effort,
        )
        path = self._path(task, key)
        if path.exists():
            saved = json.loads(path.read_text())
            if saved.get("route", ANTHROPIC) == self._route:
                if "error" in saved:
                    raise ModelError(saved["error"])
                return Reply(data=saved["data"], model=saved["model"], usage=saved.get("usage", {}))
        if self._live is None:
            raise ModelUnavailable(
                f"No recorded response for task {task} on route {self._route} ({key[:12]})"
            )
        saved = {
            "task": task,
            "prompt_version": prompt_version,
            "route": self._route,
            "effort": self._effort,
        }
        try:
            reply = self._live.structured(
                task=task,
                prompt_version=prompt_version,
                system=system,
                parts=parts,
                schema=schema,
                max_tokens=max_tokens,
            )
        except ModelError as exc:
            self._save(path, {**saved, "model": self._model, "error": str(exc)})
            raise
        self._save(path, {**saved, "model": reply.model, "usage": reply.usage, "data": reply.data})
        return reply

    @staticmethod
    def _save(path: Path, recording: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(recording, indent=2, sort_keys=True) + "\n")


# -- choosing the route -------------------------------------------------------------------


def missing_settings(settings: Settings) -> list[str]:
    """The settings the chosen route lacks, by name (never a value)."""
    route = settings.model_route
    if route == ANTHROPIC:
        return [] if settings.anthropic_api_key else ["ANTHROPIC_API_KEY"]
    missing = [] if settings.foundry_api_key else ["FOUNDRY_API_KEY"]
    if route == FOUNDRY_CLAUDE:
        if not settings.foundry_anthropic_base_url:
            missing.append("FOUNDRY_ANTHROPIC_BASE_URL")
        return missing
    if not settings.foundry_openai_base_url:
        missing.append("FOUNDRY_OPENAI_BASE_URL")
    # A deployment's name belongs to its resource: the code holds no default for it, and
    # the Anthropic route's default model (a line copied from .env.example or compose.yaml)
    # does not name one.
    if (
        "model_name" not in settings.model_fields_set
        or not settings.model_name
        or settings.model_name == Settings.model_fields["model_name"].default
    ):
        missing.append("MODEL_NAME")
    return missing


def live_client(settings: Settings) -> ModelClient:
    """The chosen route's client, or one that says which setting it lacks. No route
    stands in for another."""
    if settings.auth_mode == "databricks":
        return NoModelClient("", "disabled", ())
    missing = missing_settings(settings)
    if missing:
        return NoModelClient(
            settings.model_name,
            settings.model_route,
            () if settings.installed_org else tuple(missing),
        )
    if settings.model_route == ANTHROPIC:
        return AnthropicModelClient(
            settings.anthropic_api_key, settings.model_name, settings.model_effort
        )
    if settings.model_route == FOUNDRY_CLAUDE:
        return FoundryClaudeClient(
            settings.foundry_api_key,
            settings.foundry_anthropic_base_url,
            settings.model_name,
            settings.model_effort,
        )
    return FoundryGptClient(
        settings.foundry_api_key,
        settings.foundry_openai_base_url,
        settings.model_name,
        settings.model_effort,
    )


def client_for(settings: Settings) -> ModelClient:
    # A signed file review permits individual agent turns only.
    if settings.installed_org:
        return NoModelClient("", "disabled", ())
    live = live_client(settings)
    if settings.model_mode == "live":
        return live
    directory = Path(settings.model_recordings_dir)
    return RecordedModelClient(
        directory,
        settings.model_name,
        live if settings.model_mode == "record" else None,
        route=settings.model_route,
        effort=settings.model_effort,
    )


@lru_cache
def get_client() -> ModelClient:
    return client_for(get_settings())


def route() -> str:
    """The route in use: anthropic, foundry-claude or foundry-gpt."""
    settings = get_settings()
    return (
        "disabled"
        if settings.installed_org or settings.auth_mode == "databricks"
        else settings.model_route
    )


def status() -> str:
    """ "configured", "replay" or "not_configured", for the health endpoint."""
    settings = get_settings()
    if settings.installed_org:
        return "not_configured"
    if settings.model_mode == "replay":
        return "replay"
    return "not_configured" if missing_settings(settings) else "configured"


# -- the underwriter agents' platform (depth contract 17: A10, A11, A18, A19) ---------------
#
# Managed Agents, through Anthropic's own API: it is not offered on Foundry (plan point
# 29), and no route stands in for another. These are thin calls that return plain data;
# everything else of a run lives in `app/agent/`. Shapes from the Managed Agents
# reference and the SDK's own types (`anthropic` 2.8.0, `client.beta.agents`,
# `.environments`, `.sessions`, `.sessions.events`).


class AgentPlatformError(ModelError):
    """The platform answered with an error, or could not be reached. Words for a person."""


class AgentPlatform:
    """The calls a run of an underwriter agent needs, each returning plain data."""

    def __init__(self, api_key: str) -> None:
        import anthropic

        self._anthropic = anthropic
        # Each call answers within a minute or fails, well inside a run's ten minutes.
        self._client: Any = anthropic.Anthropic(api_key=api_key, timeout=60.0, max_retries=2)

    def _call(self, what: str, call: Any) -> Any:
        anthropic = self._anthropic
        try:
            return call()
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as exc:
            raise AgentPlatformError(f"The Anthropic API rejected the key: {exc.message}") from exc
        except anthropic.APIStatusError as exc:
            raise AgentPlatformError(
                f"The Anthropic API refused to {what} ({exc.status_code}): {exc.message}"
            ) from exc
        except anthropic.APIConnectionError as exc:
            raise AgentPlatformError(f"The Anthropic API could not be reached to {what}") from exc

    @staticmethod
    def _plain(value: Any) -> dict[str, Any]:
        # `to_dict()` keeps datetimes; JSON mode writes them as text.
        return dict(value.model_dump(mode="json"))

    def create_agent(
        self, *, name: str, model: str, effort: str, system: str, tools: list[dict[str, Any]]
    ) -> dict[str, Any]:
        return self._plain(
            self._call(
                "make the agent",
                lambda: self._client.beta.agents.create(
                    name=name, model={"id": model, "effort": effort}, system=system, tools=tools
                ),
            )
        )

    def update_agent(
        self,
        agent_id: str,
        *,
        model: str,
        effort: str,
        system: str,
        tools: list[dict[str, Any]],
    ) -> dict[str, Any]:
        # No `version`: the workbench owns the agent, and an unchanged definition returns
        # the version there is.
        return self._plain(
            self._call(
                "update the agent",
                lambda: self._client.beta.agents.update(
                    agent_id,
                    model={"id": model, "effort": effort},
                    system=system,
                    tools=tools,
                    skills=[],
                ),
            )
        )

    def create_environment(self, *, name: str) -> dict[str, Any]:
        # The platform's default kind with open networking (A10): with limited networking
        # and no sites listed, every web search is refused.
        return self._plain(
            self._call(
                "make the environment",
                lambda: self._client.beta.environments.create(
                    name=name, config={"type": "cloud", "networking": {"type": "unrestricted"}}
                ),
            )
        )

    def create_session(
        self,
        *,
        agent_id: str,
        agent_version: int,
        environment_id: str,
        cap_cents: str,
        title: str,
        first_message: str,
    ) -> dict[str, Any]:
        return self._plain(
            self._call(
                "open a session",
                # Never retried by the client: the platform takes no idempotency key, so a
                # retry after a lost answer would open a second session with a cap of its
                # own. A session that could not be opened is said; a person runs it again.
                lambda: self._client.with_options(max_retries=0).beta.sessions.create(
                    agent={"type": "agent", "id": agent_id, "version": agent_version},
                    environment_id=environment_id,
                    title=title,
                    budget={
                        "type": "limit",
                        "max_list_cost": {"amount": cap_cents, "currency": "USD"},
                    },
                    initial_events=[
                        {
                            "type": "user.message",
                            "content": [{"type": "text", "text": first_message}],
                        }
                    ],
                ),
            )
        )

    def list_events(self, session_id: str, *, since: str | None = None) -> list[dict[str, Any]]:
        """A session's events in the order processed, from `since` (an event's
        `processed_at`, inclusive) when given. The SDK follows the pages."""
        kwargs: dict[str, Any] = {"order": "asc"}
        if since:
            kwargs["created_at_gte"] = since
        events: list[dict[str, Any]] = self._call(
            "list the session's events",
            lambda: [
                self._plain(event)
                for event in self._client.beta.sessions.events.list(session_id, **kwargs)
            ],
        )
        return events

    def send_events(self, session_id: str, events: list[dict[str, Any]]) -> None:
        self._call(
            "send to the session",
            lambda: self._client.beta.sessions.events.send(session_id, events=events),
        )

    def retrieve_session(self, session_id: str) -> dict[str, Any]:
        return self._plain(
            self._call("read the session", lambda: self._client.beta.sessions.retrieve(session_id))
        )

    def delete_session(self, session_id: str) -> None:
        self._call("delete the session", lambda: self._client.beta.sessions.delete(session_id))


def agent_platform() -> AgentPlatform:
    """The platform the agents run on, or `ModelUnavailable` saying why there is none: a
    run needs Anthropic's own route, live mode and a key. Recordings stand in only in
    tests, through `app.agent.runner`, never here."""
    settings = get_settings()
    if settings.model_route != ANTHROPIC:
        raise ModelUnavailable(
            f"Managed Agents requires Anthropic's own route. This workbench uses "
            f"{settings.model_route}, which does not offer Managed Agents"
        )
    if settings.model_mode != "live":
        raise ModelUnavailable(
            f"The underwriter agents need the live model; MODEL_MODE is {settings.model_mode}"
        )
    if not settings.anthropic_api_key:
        raise ModelUnavailable("No model is configured for the agents (set ANTHROPIC_API_KEY)")
    return AgentPlatform(settings.anthropic_api_key)
