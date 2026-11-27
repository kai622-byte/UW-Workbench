"""The model routes (`docs/lanes/bg-foundry-route.md`): Anthropic's API, Claude through
Microsoft Foundry, and a GPT deployment through Foundry.

No test calls a live model. The SDKs are given a stand-in HTTP transport, so the real
address, headers and body are what is checked, and answers come back as the server
streams them.
"""

from __future__ import annotations

import base64
import copy
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any, get_args

import httpx2
import pytest
from app import llm
from app.config import ROOT, Settings
from app.extraction.builtin import prompts as extraction_prompts
from app.guide import prompts as guide_prompts
from app.intake import reading
from app.risk import drafts as risk_drafts
from app.risk import prompts as risk_prompts
from app.suggestions import prompts as suggestion_prompts
from app.triage import assistant
from pydantic import ValidationError
from uw_evals.dataset import build as build_test_set
from uw_evals.dataset import stored

KEY = "test-key-not-real"
GPT_ADDRESS = "https://example-resource.openai.azure.com/openai/v1"
CLAUDE_ADDRESS = "https://example-resource.services.ai.azure.com/anthropic"
SCHEMA = {
    "type": "object",
    "properties": {"values": {"type": "array", "items": {"type": "string"}}},
    "required": ["values"],
    "additionalProperties": False,
}
RECORDED_GPT_ANSWER = Path(__file__).parent / "fixtures" / "foundry_gpt_answer.sse"
CALL: dict[str, Any] = {
    "task": "extract.application",
    "prompt_version": "v1",
    "system": "Read the document.",
    "parts": [llm.Part.of_pdf(b"%PDF-1.4 fake"), llm.Part.of_text("File name: a.pdf")],
    "schema": SCHEMA,
}


def _settings(**values: Any) -> Settings:
    """Settings from these values alone: no .env, no environment."""
    return Settings(_env_file=None, **values)


EVERYTHING = {
    "anthropic_api_key": "sk-ant-not-real",
    "foundry_api_key": KEY,
    "foundry_openai_base_url": GPT_ADDRESS,
    "foundry_anthropic_base_url": CLAUDE_ADDRESS,
    "model_name": "a-deployment",
}


# -- choosing the route ----------------------------------------------------------------


@pytest.fixture
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    for name in (
        "MODEL_ROUTE", "MODEL_NAME", "MODEL_EFFORT", "MODEL_MODE", "ANTHROPIC_API_KEY",
        "FOUNDRY_API_KEY", "FOUNDRY_OPENAI_BASE_URL", "FOUNDRY_ANTHROPIC_BASE_URL",
    ):  # fmt: skip
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


@pytest.mark.parametrize(
    ("route", "client"),
    [
        ("anthropic", llm.AnthropicModelClient),
        ("foundry-claude", llm.FoundryClaudeClient),
        ("foundry-gpt", llm.FoundryGptClient),
    ],
)
def test_each_route_is_chosen_by_model_route_alone(
    clean_environment: pytest.MonkeyPatch, route: str, client: type
) -> None:
    for name, value in EVERYTHING.items():
        clean_environment.setenv(name.upper(), value)
    clean_environment.setenv("MODEL_ROUTE", route)
    settings = _settings()
    chosen = llm.client_for(settings)
    assert type(chosen) is client and chosen.model == "a-deployment"
    assert llm.missing_settings(settings) == []


def test_the_default_route_is_anthropic(clean_environment: pytest.MonkeyPatch) -> None:
    settings = _settings(foundry_api_key=KEY, foundry_openai_base_url=GPT_ADDRESS)
    assert settings.model_route == "anthropic"
    assert isinstance(llm.client_for(settings), llm.NoModelClient)
    assert llm.missing_settings(settings) == ["ANTHROPIC_API_KEY"]


@pytest.mark.parametrize(
    ("values", "missing"),
    [
        # An Anthropic key is never used on a Foundry route, nor a Foundry key on Anthropic's.
        ({"model_route": "foundry-gpt", "anthropic_api_key": "sk-ant-not-real",
          "foundry_openai_base_url": GPT_ADDRESS, "model_name": "gpt-x"}, ["FOUNDRY_API_KEY"]),
        ({"model_route": "foundry-claude", "anthropic_api_key": "sk-ant-not-real",
          "foundry_anthropic_base_url": CLAUDE_ADDRESS}, ["FOUNDRY_API_KEY"]),
        ({"model_route": "anthropic", "foundry_api_key": KEY}, ["ANTHROPIC_API_KEY"]),
        # Each route's own address.
        ({"model_route": "foundry-gpt", "foundry_api_key": KEY,
          "foundry_anthropic_base_url": CLAUDE_ADDRESS, "model_name": "gpt-x"},
         ["FOUNDRY_OPENAI_BASE_URL"]),
        ({"model_route": "foundry-claude", "foundry_api_key": KEY,
          "foundry_openai_base_url": GPT_ADDRESS}, ["FOUNDRY_ANTHROPIC_BASE_URL"]),
        # The code holds no GPT deployment's name: MODEL_NAME is set outright or missing.
        ({"model_route": "foundry-gpt", "foundry_api_key": KEY,
          "foundry_openai_base_url": GPT_ADDRESS}, ["MODEL_NAME"]),
        # Nor is the Anthropic route's default model, copied from .env.example or compose.
        ({"model_route": "foundry-gpt", "foundry_api_key": KEY,
          "foundry_openai_base_url": GPT_ADDRESS, "model_name": "claude-opus-5-5"},
         ["MODEL_NAME"]),
        ({"model_route": "foundry-gpt"},
         ["FOUNDRY_API_KEY", "FOUNDRY_OPENAI_BASE_URL", "MODEL_NAME"]),
    ],
)  # fmt: skip
def test_a_route_missing_a_setting_has_no_model_and_names_the_setting(
    clean_environment: pytest.MonkeyPatch,
    values: dict[str, str],
    missing: list[str],
) -> None:
    settings = _settings(**values)
    assert llm.missing_settings(settings) == missing
    client = llm.client_for(settings)
    assert isinstance(client, llm.NoModelClient)
    clean_environment.setattr(llm, "get_settings", lambda: settings)
    assert llm.status() == "not_configured" and llm.route() == values["model_route"]
    with pytest.raises(llm.ModelUnavailable) as raised:
        client.structured(**CALL)
    message = str(raised.value)
    assert values["model_route"] in message and all(name in message for name in missing)
    # The setting's name, never a value.
    assert all(v not in message for k, v in values.items() if k != "model_route")


def test_with_the_route_complete_the_model_is_configured(
    clean_environment: pytest.MonkeyPatch,
) -> None:
    settings = _settings(model_route="foundry-gpt", **EVERYTHING)
    clean_environment.setattr(llm, "get_settings", lambda: settings)
    assert llm.status() == "configured" and llm.route() == "foundry-gpt"
    replay = _settings(model_route="foundry-gpt", model_mode="replay")
    clean_environment.setattr(llm, "get_settings", lambda: replay)
    assert llm.status() == "replay"
    assert isinstance(llm.client_for(replay), llm.RecordedModelClient)


def test_another_word_for_the_route_stops_the_settings_without_showing_values(
    clean_environment: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(ValidationError) as raised:
        _settings(model_route="gpt-route-xyz", foundry_api_key="secret-xyz")
    assert "gpt-route-xyz" not in str(raised.value) and "secret-xyz" not in str(raised.value)


# -- GPT through Foundry: the request ------------------------------------------------------


def _gpt(handler: Callable[[httpx2.Request], httpx2.Response]) -> llm.FoundryGptClient:
    transport = httpx2.MockTransport(handler)
    client = llm.FoundryGptClient(
        KEY, GPT_ADDRESS, "gpt-test", "high", http_client=httpx2.Client(transport=transport)
    )
    client._client = client._client.with_options(max_retries=0)
    return client


def _response(
    output: list[dict[str, Any]],
    *,
    status: str = "completed",
    incomplete: str | None = None,
    error: dict[str, Any] | None = None,
    usage: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "id": "resp_test",
        "object": "response",
        "created_at": 1763900000,
        "model": "gpt-test-2025-08-07",
        "status": status,
        "incomplete_details": {"reason": incomplete} if incomplete else None,
        "error": error,
        "output": output,
        "parallel_tool_calls": True,
        "tool_choice": "auto",
        "tools": [],
        "usage": usage
        or {
            "input_tokens": 1000,
            "input_tokens_details": {"cached_tokens": 800},
            "output_tokens": 300,
            "output_tokens_details": {"reasoning_tokens": 200},
            "total_tokens": 1300,
        },
    }


def _message(*content: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "status": "completed",
        "content": list(content),
    }


def _text(text: str) -> dict[str, Any]:
    return {"type": "output_text", "text": text, "annotations": [], "logprobs": []}


REASONING = {"id": "rs_test", "type": "reasoning", "summary": []}


def _sse(final: dict[str, Any]) -> bytes:
    """The events a Responses stream sends for `final`, as the server sends them."""
    terminal = {"completed": "response.completed", "incomplete": "response.incomplete"}.get(
        final["status"], "response.failed"
    )
    events: list[dict[str, Any]] = [
        {"type": "response.created", "response": {**final, "status": "in_progress", "output": []}}
    ]
    for index, item in enumerate(final["output"]):
        started = {**item, "status": "in_progress"} if "status" in item else dict(item)
        if item["type"] == "message":
            started["content"] = []
        events.append(
            {"type": "response.output_item.added", "output_index": index, "item": started}
        )
        for n, part in enumerate(item.get("content") or [] if item["type"] == "message" else []):
            where = {"item_id": item["id"], "output_index": index, "content_index": n}
            if part["type"] == "output_text":
                events.append(
                    {"type": "response.content_part.added", **where, "part": {**part, "text": ""}}
                )
                events.append(
                    {"type": "response.output_text.delta", **where, "delta": part["text"],
                     "logprobs": []}
                )  # fmt: skip
                events.append(
                    {"type": "response.output_text.done", **where, "text": part["text"],
                     "logprobs": []}
                )  # fmt: skip
            else:
                events.append({"type": "response.content_part.added", **where, "part": part})
            events.append({"type": "response.content_part.done", **where, "part": part})
        events.append({"type": "response.output_item.done", "output_index": index, "item": item})
    events.append({"type": terminal, "response": final})
    lines = []
    for number, event in enumerate(events):
        event["sequence_number"] = number
        lines.append(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n")
    return "".join(lines).encode()


def _streams(final: dict[str, Any], sent: list[httpx2.Request] | None = None) -> Any:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if sent is not None:
            sent.append(request)
        return httpx2.Response(
            200, content=_sse(final), headers={"content-type": "text/event-stream"}
        )

    return handler


def test_the_gpt_request_is_built_as_documented() -> None:
    sent: list[httpx2.Request] = []
    client = _gpt(_streams(_response([REASONING, _message(_text('{"values": ["a"]}'))]), sent))
    reply = client.structured(**CALL, max_tokens=8000)
    assert reply.data == {"values": ["a"]} and reply.model == "gpt-test-2025-08-07"

    [request] = sent
    assert request.method == "POST"
    assert str(request.url) == f"{GPT_ADDRESS}/responses"
    assert request.headers["authorization"] == f"Bearer {KEY}"
    body = json.loads(request.content)
    assert body["model"] == "gpt-test" and body["instructions"] == "Read the document."
    assert body["stream"] is True
    # The response is not kept by the service.
    assert body["store"] is False
    assert body["reasoning"] == {"effort": "high"}
    # Room for the answer, and the reserve for reasoning on top.
    assert body["max_output_tokens"] == 8000 + llm.GPT_REASONING_RESERVE == 33000
    assert body["text"] == {
        "format": {
            "type": "json_schema",
            "name": "extract_application",
            "schema": SCHEMA,
            "strict": True,
        }
    }
    assert body["prompt_cache_key"] == "extract.application:v1"
    # The document, then the text, in the order given; the file under a neutral name.
    [message] = body["input"]
    assert message["role"] == "user"
    document, text = message["content"]
    assert document["type"] == "input_file" and document["filename"] == "document-1.pdf"
    prefix = "data:application/pdf;base64,"
    assert document["file_data"].startswith(prefix)
    assert base64.standard_b64decode(document["file_data"][len(prefix) :]) == b"%PDF-1.4 fake"
    assert text == {"type": "input_text", "text": "File name: a.pdf"}
    for absent in ("temperature", "top_p", "previous_response_id", "tools"):
        assert absent not in body


def test_usage_has_one_meaning_on_every_route() -> None:
    client = _gpt(_streams(_response([_message(_text('{"values": []}'))])))
    usage = client.structured(**CALL).usage
    # GPT's input figure includes what was read from the cache; here it does not.
    assert usage == {
        "input_tokens": 200,
        "cache_read_input_tokens": 800,
        "cache_creation_input_tokens": 0,
        "output_tokens": 300,
        "reasoning_tokens": 200,
    }
    claude = _claude_reply().usage
    assert set(claude) == set(usage) - {"reasoning_tokens"}
    # What was written to the cache is reported as such and is not counted again as input.
    written = _response([_message(_text('{"values": []}'))])
    written["usage"]["input_tokens_details"]["cache_write_tokens"] = 150
    usage = _gpt(_streams(written)).structured(**CALL).usage
    assert (usage["input_tokens"], usage["cache_creation_input_tokens"]) == (50, 150)


@pytest.mark.parametrize(
    ("final", "error"),
    [
        (_response([_message({"type": "refusal", "refusal": "I can't help with that."})]),
         "declined the request for task extract.application: I can't help"),
        (_response([REASONING], status="incomplete", incomplete="max_output_tokens"),
         f"cut off at {16000 + llm.GPT_REASONING_RESERVE} tokens \\(16000 for the answer and "
         f"{llm.GPT_REASONING_RESERVE} for reasoning\\)"),
        (_response([], status="incomplete", incomplete="content_filter"),
         "declined the request .* content filter"),
        (_response([], status="failed", error={"code": "server_error", "message": "it broke"}),
         "failed the answer for task extract.application: server_error: it broke"),
        (_response([REASONING]), "no text"),
        (_response([_message(_text('{"values": ['))]), "not JSON"),
    ],
)  # fmt: skip
def test_an_unusable_gpt_answer_is_an_error_not_a_value(final: dict[str, Any], error: str) -> None:
    with pytest.raises(llm.ModelError, match=error):
        _gpt(_streams(final)).structured(**CALL)


def _raw(body: bytes) -> Callable[[httpx2.Request], httpx2.Response]:
    return lambda request: httpx2.Response(
        200, content=body, headers={"content-type": "text/event-stream"}
    )


def _event(kind: str, **data: Any) -> str:
    return f"event: {kind}\ndata: {json.dumps({'type': kind, 'sequence_number': 0, **data})}\n\n"


def test_a_gpt_stream_that_stops_says_why_and_is_never_a_value() -> None:
    created = _event("response.created", response={**_response([]), "status": "in_progress"})
    # The server's own error, before the answer started or part way through.
    for body in (
        _event("error", code="server_error", message="The model broke"),
        created + _event("error", code="server_error", message="The model broke"),
    ):
        with pytest.raises(llm.ModelError, match=r"stopped the answer .* server_error: The model"):
            _gpt(_raw(body.encode())).structured(**CALL)
    # A stream cut off before it finished.
    with pytest.raises(llm.ModelError, match="ended before it was complete"):
        _gpt(_raw(created.encode())).structured(**CALL)


def test_only_the_final_answer_is_read_and_a_finished_response_may_leave_out_its_output() -> None:
    commentary = {**_message(_text("Thinking about it")), "id": "msg_c", "phase": "commentary"}
    final = {**_message(_text('{"values": ["b"]}')), "phase": "final_answer"}
    answer = _response([REASONING, commentary, final])
    assert _gpt(_streams(answer)).structured(**CALL).data == {"values": ["b"]}
    # The items the stream sent are the answer when the finished response leaves them out.
    body = _sse(answer).decode()
    last = body.rindex("event: response.completed")
    finished = {k: v for k, v in answer.items() if k != "output"}
    body = body[:last] + _event("response.completed", response=finished)
    assert _gpt(_raw(body.encode())).structured(**CALL).data == {"values": ["b"]}


def _refuses(status: int, body: dict[str, Any]) -> Callable[[httpx2.Request], httpx2.Response]:
    return lambda request: httpx2.Response(status, json=body)


def _no_connection(request: httpx2.Request) -> httpx2.Response:
    raise httpx2.ConnectError("no route to host", request=request)


@pytest.mark.parametrize(
    ("handler", "error"),
    [
        (_refuses(401, {"error": {"code": "401", "message": "Access denied"}}),
         "rejected the key: .*Access denied"),
        (_refuses(403, {"error": {"code": "PermissionDenied", "message": "No access"}}),
         "rejected the key"),
        (_refuses(404, {"error": {"code": "DeploymentNotFound", "message": "No deployment"}}),
         "no deployment gpt-test at FOUNDRY_OPENAI_BASE_URL"),
        (_no_connection, "could not be reached"),
    ],
)  # fmt: skip
def test_a_wrong_setting_or_no_connection_means_no_model_so_work_waits(
    handler: Callable[[httpx2.Request], httpx2.Response], error: str
) -> None:
    with pytest.raises(llm.ModelUnavailable, match=error) as raised:
        _gpt(handler).structured(**CALL)
    assert KEY not in str(raised.value)


@pytest.mark.parametrize(
    ("body", "error"),
    [
        ({"error": {"code": "content_filter", "message": "The prompt was filtered"}},
         "declined the request for task extract.application: the content filter stopped it"),
        ({"error": {"code": "invalid_value", "message": "Unsupported value: 'max'"}},
         "Microsoft Foundry error 400: .*Unsupported value"),
    ],
)  # fmt: skip
def test_a_request_the_api_refuses_is_an_error(body: dict[str, Any], error: str) -> None:
    with pytest.raises(llm.ModelError, match=error):
        _gpt(_refuses(400, body)).structured(**CALL)


def _never(request: httpx2.Request) -> httpx2.Response:
    raise AssertionError("nothing is sent")


def test_a_schema_gpt_cannot_take_is_refused_before_anything_is_sent() -> None:
    open_map = {
        "type": "object",
        "properties": {
            "points": {"type": ["object", "null"], "additionalProperties": {"type": "number"}},
            "name": {"type": "string", "maxLength": 40},
        },
        "required": ["points"],
        "additionalProperties": False,
    }
    with pytest.raises(llm.ModelError) as raised:
        _gpt(_never).structured(**{**CALL, "schema": open_map})
    message = str(raised.value)
    assert "task extract.application" in message and "route foundry-gpt" in message
    assert "points is an open map" in message
    assert "name uses maxLength" in message
    assert "name is not required" in message


def test_a_pdf_over_the_limit_is_refused_before_sending_and_no_text_goes_instead(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(llm, "GPT_FILE_LIMIT", 10)
    with pytest.raises(llm.ModelError, match=r"takes at most .* a file"):
        _gpt(_never).structured(**CALL)
    monkeypatch.setattr(llm, "GPT_FILE_LIMIT", 100)
    monkeypatch.setattr(llm, "GPT_REQUEST_FILE_LIMIT", 20)
    two = [llm.Part.of_pdf(b"%PDF-1.4 fake"), llm.Part.of_pdf(b"%PDF-1.4 more")]
    with pytest.raises(llm.ModelError, match=r"takes at most .* a request"):
        _gpt(_never).structured(**{**CALL, "parts": two})


def test_a_recorded_gpt_answer_reads_as_it_did() -> None:
    """A raw streamed answer from the first live call on the GPT route (23 November 2026:
    gpt-5-mini classifying a synthetic application), its ids and reasoning blob replaced,
    played back as the server sent it, events and all."""
    raw = RECORDED_GPT_ANSWER.read_bytes()
    events = [
        json.loads(line[6:]) for line in raw.decode().splitlines() if line.startswith("data: ")
    ]
    final = events[-1]["response"]
    assert events[-1]["type"] == "response.completed" and final["store"] is False
    [message] = [item for item in final["output"] if item["type"] == "message"]
    reply = _gpt(_raw(raw)).structured(**{**CALL, "task": "document.classify"})
    assert reply.data == json.loads(message["content"][0]["text"])
    assert reply.data["type"] == "application"
    assert reply.model == "gpt-5-mini"
    usage = final["usage"]
    assert reply.usage == {
        "input_tokens": usage["input_tokens"] - usage["input_tokens_details"]["cached_tokens"],
        "output_tokens": usage["output_tokens"],
        "cache_read_input_tokens": usage["input_tokens_details"]["cached_tokens"],
        "cache_creation_input_tokens": usage["input_tokens_details"]["cache_write_tokens"],
        "reasoning_tokens": usage["output_tokens_details"]["reasoning_tokens"],
    }


# -- Claude through Foundry ------------------------------------------------------------------


def _claude_sse(text: str, stop_reason: str = "end_turn") -> bytes:
    message: dict[str, Any] = {
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "model": "claude-test-reported",
        "content": [],
        "stop_reason": None,
        "stop_sequence": None,
        "usage": {
            "input_tokens": 100,
            "output_tokens": 1,
            "cache_read_input_tokens": 80,
            "cache_creation_input_tokens": 0,
        },
    }
    events = [
        ("message_start", {"type": "message_start", "message": message}),
        ("content_block_start", {"type": "content_block_start", "index": 0,
                                 "content_block": {"type": "text", "text": ""}}),
        ("content_block_delta", {"type": "content_block_delta", "index": 0,
                                 "delta": {"type": "text_delta", "text": text}}),
        ("content_block_stop", {"type": "content_block_stop", "index": 0}),
        ("message_delta", {"type": "message_delta",
                           "delta": {"stop_reason": stop_reason, "stop_sequence": None},
                           "usage": {"output_tokens": 20}}),
        ("message_stop", {"type": "message_stop"}),
    ]  # fmt: skip
    return "".join(f"event: {e}\ndata: {json.dumps(d)}\n\n" for e, d in events).encode()


def _foundry_claude(
    handler: Callable[[httpx2.Request], httpx2.Response],
) -> llm.FoundryClaudeClient:
    client = llm.FoundryClaudeClient(
        KEY,
        CLAUDE_ADDRESS,
        "claude-deployment",
        "high",
        http_client=httpx2.Client(transport=httpx2.MockTransport(handler)),
    )
    client._client = client._client.with_options(max_retries=0)
    return client


def _claude_reply(sent: list[httpx2.Request] | None = None, **call: Any) -> llm.Reply:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if sent is not None:
            sent.append(request)
        return httpx2.Response(
            200,
            content=_claude_sse('{"values": []}'),
            headers={"content-type": "text/event-stream"},
        )

    return _foundry_claude(handler).structured(**{**CALL, **call})


def test_the_claude_through_foundry_request_is_anthropics_without_the_fallback() -> None:
    sent: list[httpx2.Request] = []
    reply = _claude_reply(sent, max_tokens=64000)
    assert reply.data == {"values": []} and reply.model == "claude-test-reported"
    assert reply.usage["cache_read_input_tokens"] == 80 and reply.usage["output_tokens"] == 20

    [request] = sent
    assert str(request.url).startswith(f"{CLAUDE_ADDRESS}/v1/messages")
    assert request.headers["x-api-key"] == KEY and request.headers["api-key"] == KEY
    assert "anthropic-beta" not in request.headers and "authorization" not in request.headers
    body = json.loads(request.content)
    anthropic = llm.claude_request(
        model="claude-deployment",
        effort="high",
        system=CALL["system"],
        parts=CALL["parts"],
        schema=SCHEMA,
        max_tokens=64000,
        fallbacks=True,
    )
    # The Anthropic route's request, with only the fallback and its beta flag left out.
    assert anthropic.pop("fallbacks") == "default"
    assert anthropic.pop("betas") == ["server-side-fallback-2026-07-01"]
    assert body == {**json.loads(json.dumps(anthropic)), "stream": True}
    assert "fallbacks" not in body and "temperature" not in body


def test_claude_through_foundry_says_when_the_deployment_is_not_there() -> None:
    client = _foundry_claude(_refuses(404, {"error": {"message": "Deployment not found"}}))
    with pytest.raises(llm.ModelUnavailable, match="no deployment claude-deployment"):
        client.structured(**CALL)
    client = _foundry_claude(_refuses(401, {"error": {"message": "Access denied"}}))
    with pytest.raises(llm.ModelUnavailable, match="Microsoft Foundry rejected the key"):
        client.structured(**CALL)
    refused = _refuses(400, {"error": {"type": "invalid_request_error", "message": "bad"}})
    with pytest.raises(llm.ModelError, match="Microsoft Foundry error 400"):
        _foundry_claude(refused).structured(**CALL)


# -- the schemas the product sends -----------------------------------------------------------

# Every schema the product sends a model, by where it is defined.
PRODUCT_SCHEMAS: dict[str, dict[str, Any]] = {
    "extraction VALUES_SCHEMA": extraction_prompts.VALUES_SCHEMA,
    "extraction MAPPING_SCHEMA": extraction_prompts.MAPPING_SCHEMA,
    "extraction CELLS_SCHEMA": extraction_prompts.CELLS_SCHEMA,
    "guide DRAFT_SCHEMA": guide_prompts.DRAFT_SCHEMA,
    "guide ASK_SCHEMA": guide_prompts.ASK_SCHEMA,
    "guide REPLY_SCHEMA": guide_prompts.REPLY_SCHEMA,
    "guide PLAYBOOK_DRAFT_SCHEMA": guide_prompts.PLAYBOOK_DRAFT_SCHEMA,
    "guide SPOT_SCHEMA": guide_prompts.SPOT_SCHEMA,
    "guide PLAYBOOK_REPLY_SCHEMA": guide_prompts.PLAYBOOK_REPLY_SCHEMA,
    "intake EMAIL_SCHEMA": reading.EMAIL_SCHEMA,
    "intake CLASSIFY_SCHEMA": reading.CLASSIFY_SCHEMA,
    "intake JUDGE_SCHEMA": reading.JUDGE_SCHEMA,
    "risk drafts SCHEMA": risk_drafts.SCHEMA,
    "risk summary SCHEMA": risk_prompts.SCHEMA,
    "suggestions SCHEMA": suggestion_prompts.SCHEMA,
    "triage assistant SCHEMA": assistant.SCHEMA,
}
# A schema known not to fit a route, by name and route, with why. Empty since the triage
# assistant's tier points became a list (23 November 2026).
KNOWN_MISFITS: dict[tuple[str, str], list[str]] = {}
# Where product code passes a schema to a model (`schema=`), by file, and the names it
# passes there: each is in PRODUCT_SCHEMAS above.
SENT_FROM = {
    "extraction/builtin/pdf.py": {"prompts.VALUES_SCHEMA"},
    "extraction/builtin/spreadsheet.py": {"prompts.CELLS_SCHEMA", "prompts.MAPPING_SCHEMA"},
    "guide/drafting.py": {"prompts.DRAFT_SCHEMA", "prompts.PLAYBOOK_DRAFT_SCHEMA"},
    "guide/chat.py": {
        "prompts.ASK_SCHEMA",
        "prompts.REPLY_SCHEMA",
        "prompts.PLAYBOOK_REPLY_SCHEMA",
    },
    "guide/spotting.py": {"prompts.SPOT_SCHEMA"},
    "intake/reading.py": {"EMAIL_SCHEMA", "CLASSIFY_SCHEMA", "JUDGE_SCHEMA"},
    "risk/drafts.py": {"SCHEMA"},
    "risk/summary.py": {"SCHEMA"},
    "suggestions/__init__.py": {"prompts.SCHEMA"},
    "triage/assistant.py": {"SCHEMA"},
}


@pytest.mark.parametrize("route", llm.ROUTES)
@pytest.mark.parametrize("name", sorted(PRODUCT_SCHEMAS))
def test_every_schema_the_product_sends_fits_each_route(route: str, name: str) -> None:
    assert llm.schema_misfits(PRODUCT_SCHEMAS[name], route) == KNOWN_MISFITS.get((name, route), [])


def test_no_schema_is_sent_that_the_list_above_does_not_check() -> None:
    import re

    app = ROOT / "api" / "app"
    found: dict[str, set[str]] = {}
    for path in app.rglob("*.py"):
        if path.name == "llm.py":
            continue
        text = path.read_text()
        for match in re.finditer(r"\bschema=(.*)", text):
            # A name, or a choice between two names; never a schema written in the call.
            names = re.fullmatch(
                r"([A-Za-z_][\w.]*)(?: if .* else ([A-Za-z_][\w.]*))?,?\s*", match.group(1)
            )
            where = str(path.relative_to(app))
            assert names, f"{where}: schema={match.group(1)} is not a name PRODUCT_SCHEMAS checks"
            found.setdefault(where, set()).update(n for n in names.groups() if n)
    assert found == SENT_FROM, "add the new schema to PRODUCT_SCHEMAS and SENT_FROM"


def test_the_misfit_rules_say_what_each_route_refuses() -> None:
    recursive = {
        "type": "object",
        "properties": {"node": {"$ref": "#/$defs/node"}},
        "required": ["node"],
        "additionalProperties": False,
        "$defs": {
            "node": {
                "type": "object",
                "properties": {"child": {"$ref": "#/$defs/node"}},
                "required": ["child"],
                "additionalProperties": False,
            }
        },
    }
    assert any("recursive" in m for m in llm.schema_misfits(recursive, "anthropic"))
    many = {
        "type": "object",
        "properties": {f"v{n}": {"type": ["string", "null"]} for n in range(17)},
        "required": [f"v{n}" for n in range(17)],
        "additionalProperties": False,
    }
    assert llm.schema_misfits(many, "anthropic") == ["17 union-typed values, more than 16"]
    assert llm.schema_misfits(many, "foundry-gpt") == []
    deep: dict[str, Any] = {"type": "string"}
    for _ in range(6):
        deep = {
            "type": "object",
            "properties": {"x": deep},
            "required": ["x"],
            "additionalProperties": False,
        }
    assert llm.schema_misfits(deep, "foundry-gpt") == [
        "x.x.x.x.x is nested more than 5 levels deep"
    ]
    assert llm.schema_misfits({"type": "array", "items": {"type": "string"}}, "foundry-gpt") == [
        "the root is not an object"
    ]


# -- recordings, per route -------------------------------------------------------------------


def test_a_request_key_is_unchanged_on_the_anthropic_route_and_differs_by_route_and_effort() -> (
    None
):
    base = {**CALL, "model": "m"}
    original = llm.request_key(**base)
    assert llm.request_key(**base, route="anthropic", effort="high") == original
    efforts = get_args(Settings.model_fields["model_effort"].annotation)
    assert "minimal" in efforts  # a GPT deployment's lowest
    keys = {
        llm.request_key(**base, route=route, effort=effort)
        for route in llm.ROUTES
        for effort in efforts
    }
    assert len(keys) == len(llm.ROUTES) * len(efforts) and original in keys


def _classify_first_document(client: llm.ModelClient, monkeypatch: pytest.MonkeyPatch) -> Any:
    document = build_test_set().documents[0]
    monkeypatch.setattr(llm, "get_client", lambda: client)
    return reading.classify_document(document.filename, [p.text for p in stored(document).pages])


def test_a_recording_in_the_repository_still_answers_on_the_anthropic_route(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recordings = ROOT / "evals" / "recordings"
    model = Settings.model_fields["model_name"].default
    answer = _classify_first_document(
        llm.RecordedModelClient(recordings, model, route="anthropic", effort="high"), monkeypatch
    )
    assert answer["type"]
    # Not on another route, nor at another effort, even under the same model's name.
    for route, effort in (
        ("foundry-claude", "high"),
        ("foundry-gpt", "high"),
        ("anthropic", "low"),
    ):
        other = llm.RecordedModelClient(recordings, model, route=route, effort=effort)
        with pytest.raises(llm.ModelUnavailable, match=f"No recorded response .* route {route}"):
            _classify_first_document(other, monkeypatch)


class _Live:
    model = "gpt-test"

    def __init__(self) -> None:
        self.calls = 0

    def structured(self, **_: Any) -> llm.Reply:
        self.calls += 1
        return llm.Reply(data={"values": ["x"]}, model="gpt-test-2025-08-07", usage={})


def test_a_recording_names_its_route_and_effort_and_is_not_replayed_on_another(
    tmp_path: Path,
) -> None:
    live = _Live()
    recorder = llm.RecordedModelClient(tmp_path, "m", live, route="foundry-gpt", effort="low")
    recorder.structured(**CALL)
    [saved] = (tmp_path / "extract.application").glob("*.json")
    assert json.loads(saved.read_text())["route"] == "foundry-gpt"
    assert json.loads(saved.read_text())["effort"] == "low"
    again = llm.RecordedModelClient(tmp_path, "m", route="foundry-gpt", effort="low")
    assert again.structured(**CALL).data == {"values": ["x"]}
    for route in ("anthropic", "foundry-claude"):
        with pytest.raises(llm.ModelUnavailable):
            llm.RecordedModelClient(tmp_path, "m", route=route, effort="low").structured(**CALL)
    # A file that says it belongs to another route is not served, whatever its name.
    moved = copy.deepcopy(json.loads(saved.read_text()))
    moved["route"] = "anthropic"
    saved.write_text(json.dumps(moved))
    with pytest.raises(llm.ModelUnavailable):
        again.structured(**CALL)


def test_the_accuracy_report_on_the_anthropic_route_measures_every_document(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """What `make eval` replays with nothing set: every document of the test set, and every
    intake step, answered from the recordings in the repository, as on main."""
    from uw_evals import report

    settings = _settings(model_mode="replay")
    assert settings.model_route == "anthropic"
    monkeypatch.setattr(llm, "get_client", lambda: llm.client_for(settings))
    test_set = build_test_set()
    scores = report.run_provider(test_set, "builtin")
    assert [s.filename for s in scores if not s.measured] == []
    assert len(scores) == len(test_set.documents)
    steps = report.run_steps(test_set)
    assert [(s.name, s.not_measured, s.failed) for s in steps if s.not_measured or s.failed] == []


def test_the_report_counts_answers_that_could_not_be_used_per_task() -> None:
    from uw_evals import report
    from uw_evals.scoring import DocumentScore

    cut = "ModelError: The model's answer for task extract.loss_run was cut off at 89000 tokens"
    scores = [
        DocumentScore("a.pdf", "loss_run", "x", reason=f"{report.FAILED}{cut}"),
        DocumentScore("b.pdf", "loss_run", "x", reason=f"{report.FAILED}{cut}"),
        DocumentScore("c.pdf", "application", "x"),
    ]
    step = report.StepScore("Document classification", total=3, failed=1)
    step.failed_reasons.append("The model declined the request for task document.classify")
    meta = {
        "documents": 3, "submissions": 1, "generator_version": "x", "seed": 1,
        "as_of": "2026-11-23", "model_route": "foundry-gpt", "model": "gpt-5-mini",
        "model_effort": "high", "model_mode": "record", "model_status": "configured",
    }  # fmt: skip
    markdown = report.to_markdown(report.Report(meta, {"builtin": scores}, [step]))
    assert markdown.splitlines()[0] == (
        "# Extraction accuracy report: route `foundry-gpt`, model `gpt-5-mini`, effort "
        "`high`, mode `record`"
    )
    assert f"- builtin, loss run: 2. {cut} (2)" in markdown
    assert (
        "- Document classification: 1. The model declined the request for task "
        "document.classify (1)" in markdown
    )


def test_an_answer_that_could_not_be_used_is_recorded_and_replays_as_it_was(
    tmp_path: Path,
) -> None:
    class Refuses:
        model = "gpt-test"
        calls = 0

        def structured(self, **_: Any) -> llm.Reply:
            Refuses.calls += 1
            raise llm.ModelError("The model declined the request for task extract.application")

    recorder = llm.RecordedModelClient(tmp_path, "m", Refuses(), route="foundry-gpt", effort="high")
    for _ in range(2):
        with pytest.raises(llm.ModelError, match="declined"):
            recorder.structured(**CALL)
    assert Refuses.calls == 1  # the second came from the recording
    [saved] = (tmp_path / "extract.application").glob("*.json")
    assert json.loads(saved.read_text())["error"].startswith("The model declined")
    replay = llm.RecordedModelClient(tmp_path, "m", route="foundry-gpt", effort="high")
    with pytest.raises(llm.ModelError, match="declined"):
        replay.structured(**CALL)

    # No model being reachable is never recorded: the next run asks again.
    class Unreachable(Refuses):
        def structured(self, **_: Any) -> llm.Reply:
            raise llm.ModelUnavailable("Microsoft Foundry could not be reached")

    other = llm.RecordedModelClient(tmp_path, "m", Unreachable(), route="foundry-claude")
    with pytest.raises(llm.ModelUnavailable):
        other.structured(**CALL)
    assert len(list((tmp_path / "extract.application").glob("*.json"))) == 1
