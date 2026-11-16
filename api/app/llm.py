"""The one place the workbench talks to a language model.

Callers ask for a structured answer to a named task and get back a dictionary
that matches the schema they sent. Nothing else in the codebase imports the
Anthropic SDK, so a carrier can later switch to Claude through Microsoft
Foundry by changing this module only.

Three modes (`MODEL_MODE`):

- ``live``    call the Anthropic API with the key in ``ANTHROPIC_API_KEY``;
- ``record``  call the API and save each response under the recordings directory;
- ``replay``  answer only from saved responses. Tests and CI use this, so they
              need no key and cost nothing.

A model never sets a price and is never the last word on a value: whatever
comes back from here is checked in code and reviewed by a person.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal, Protocol

from app.config import get_settings

log = logging.getLogger(__name__)


class ModelUnavailable(Exception):
    """No model can be reached: no key, no network, or no recording in replay mode."""


class ModelError(Exception):
    """The model answered, but not with something usable (refused, cut off, not JSON)."""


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
    model: str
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
    *, task: str, prompt_version: str, model: str, system: str, parts: list[Part], schema: Any
) -> str:
    """A stable name for a request, so a recorded answer can be found again."""
    digest = hashlib.sha256()
    for piece in (task, prompt_version, model, system, json.dumps(schema, sort_keys=True)):
        digest.update(piece.encode())
        digest.update(b"\x00")
    for part in parts:
        digest.update(part.kind.encode())
        digest.update(part.text.encode() if part.kind == "text" else part.data)
        digest.update(b"\x00")
    return digest.hexdigest()


class AnthropicModelClient:
    """Claude through the Anthropic API."""

    def __init__(self, api_key: str, model: str, effort: str) -> None:
        import anthropic

        self._anthropic = anthropic
        self._client = anthropic.Anthropic(api_key=api_key)
        self._model = model
        self._effort = effort

    @property
    def model(self) -> str:
        return self._model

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
            "model": self._model,
            "max_tokens": max_tokens,
            # The instructions and schema are the same on every call for a task, so they
            # are cached; the document comes after them.
            "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": content}],
            "thinking": {"type": "adaptive"},
            "output_config": {
                "effort": self._effort,
                "format": {"type": "json_schema", "schema": schema},
            },
            # If a safety classifier declines a request, the API retries it on another
            # model instead of failing the document.
            "betas": ["server-side-fallback-2026-07-01"],
            "fallbacks": "default",
        }
        try:
            # Streamed, so a long extraction does not run into an HTTP timeout.
            with self._client.beta.messages.stream(**request) as stream:
                message = stream.get_final_message()
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as exc:
            raise ModelUnavailable(f"The Anthropic API rejected the key: {exc.message}") from exc
        except anthropic.APIConnectionError as exc:
            raise ModelUnavailable("The Anthropic API could not be reached") from exc
        except anthropic.APIStatusError as exc:
            raise ModelError(f"Anthropic API error {exc.status_code}: {exc.message}") from exc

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


class NoModelClient:
    """Stands in when no key is configured. Every call says so."""

    def __init__(self, model: str) -> None:
        self._model = model

    @property
    def model(self) -> str:
        return self._model

    def structured(self, **_: Any) -> Reply:
        raise ModelUnavailable("No language model is configured (set ANTHROPIC_API_KEY)")


class RecordedModelClient:
    """Answers from saved responses; with `live`, also calls the API and saves new ones."""

    def __init__(self, directory: Path, model: str, live: ModelClient | None = None) -> None:
        self._directory = directory
        self._model = model
        self._live = live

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
        )
        path = self._path(task, key)
        if path.exists():
            saved = json.loads(path.read_text())
            return Reply(data=saved["data"], model=saved["model"], usage=saved.get("usage", {}))
        if self._live is None:
            raise ModelUnavailable(f"No recorded response for task {task} ({key[:12]})")
        reply = self._live.structured(
            task=task,
            prompt_version=prompt_version,
            system=system,
            parts=parts,
            schema=schema,
            max_tokens=max_tokens,
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(
                {
                    "task": task,
                    "prompt_version": prompt_version,
                    "model": reply.model,
                    "usage": reply.usage,
                    "data": reply.data,
                },
                indent=2,
                sort_keys=True,
            )
            + "\n"
        )
        return reply


@lru_cache
def get_client() -> ModelClient:
    settings = get_settings()
    live: ModelClient
    if settings.anthropic_api_key:
        live = AnthropicModelClient(
            settings.anthropic_api_key, settings.model_name, settings.model_effort
        )
    else:
        live = NoModelClient(settings.model_name)
    if settings.model_mode == "live":
        return live
    directory = Path(settings.model_recordings_dir)
    if settings.model_mode == "record":
        return RecordedModelClient(directory, settings.model_name, live)
    return RecordedModelClient(directory, settings.model_name)


def status() -> str:
    """ "configured", "replay" or "not_configured", for the health endpoint."""
    settings = get_settings()
    if settings.model_mode == "replay":
        return "replay"
    return "configured" if settings.anthropic_api_key else "not_configured"
