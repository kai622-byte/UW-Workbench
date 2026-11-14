"""The model client module, and the mailbox interface behind polling."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from app import llm
from app.config import get_settings
from app.enums import EmailKind, EmailSource, EmailStatus
from app.intake import poll
from app.intake.mailbox import DirectoryMailbox, GraphMailbox
from app.models import InboundEmail, Organisation
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from uw_evals.answer_key_model import AnswerKeyModel
from uw_evals.dataset import SampleInbox as Inbox

SCHEMA = {"type": "object", "properties": {}, "required": [], "additionalProperties": False}
CALL: dict[str, Any] = {
    "task": "extract.application",
    "prompt_version": "v1",
    "system": "Read the document.",
    "parts": [llm.Part.of_pdf(b"%PDF-1.4 fake"), llm.Part.of_text("File name: a.pdf")],
    "schema": SCHEMA,
}


def test_with_no_key_every_call_says_the_model_is_not_configured() -> None:
    llm.get_client.cache_clear()
    client = llm.get_client()
    assert isinstance(client, llm.NoModelClient)
    assert llm.status() == "not_configured"
    with pytest.raises(llm.ModelUnavailable, match="ANTHROPIC_API_KEY"):
        client.structured(**CALL)


def test_a_request_key_is_stable_and_sensitive_to_every_part() -> None:
    base = {**CALL, "model": "m"}
    key = llm.request_key(**base)
    assert key == llm.request_key(**base)
    for change in (
        {"task": "other"},
        {"prompt_version": "v2"},
        {"model": "n"},
        {"system": "Read it."},
        {"parts": [llm.Part.of_pdf(b"%PDF-1.4 other"), CALL["parts"][1]]},
        {"schema": {**SCHEMA, "title": "x"}},
    ):
        assert llm.request_key(**{**base, **change}) != key


class _Live:
    model = "claude-test"

    def __init__(self) -> None:
        self.calls = 0

    def structured(self, **_: Any) -> llm.Reply:
        self.calls += 1
        return llm.Reply(data={"values": [1]}, model="claude-test", usage={"input_tokens": 5})


def test_record_saves_each_answer_and_replay_serves_it_without_a_model(tmp_path: Path) -> None:
    live = _Live()
    recorder = llm.RecordedModelClient(tmp_path, "claude-test", live)
    first = recorder.structured(**CALL)
    again = recorder.structured(**CALL)
    assert first.data == again.data == {"values": [1]}
    assert live.calls == 1  # the second answer came from the recording

    saved = list((tmp_path / "extract.application").glob("*.json"))
    assert len(saved) == 1
    assert json.loads(saved[0].read_text())["prompt_version"] == "v1"

    replay = llm.RecordedModelClient(tmp_path, "claude-test")
    assert replay.structured(**CALL).data == {"values": [1]}
    with pytest.raises(llm.ModelUnavailable, match="No recorded response"):
        replay.structured(**{**CALL, "prompt_version": "v2"})


class _Stream:
    def __init__(self, message: Any) -> None:
        self._message = message

    def __enter__(self) -> _Stream:
        return self

    def __exit__(self, *_: Any) -> None:
        return None

    def get_final_message(self) -> Any:
        return self._message


def _message(text: str, stop_reason: str = "end_turn") -> Any:
    return SimpleNamespace(
        stop_reason=stop_reason,
        model="claude-opus-5-5",
        content=[
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(type="text", text=text),
        ],
        usage=SimpleNamespace(
            input_tokens=100,
            output_tokens=20,
            cache_read_input_tokens=80,
            cache_creation_input_tokens=None,
        ),
    )


def test_the_anthropic_request_is_built_as_documented(monkeypatch: pytest.MonkeyPatch) -> None:
    client = llm.AnthropicModelClient("sk-test-not-a-real-key", "claude-opus-5-5", "high")
    sent: dict[str, Any] = {}

    def stream(**request: Any) -> _Stream:
        sent.update(request)
        return _Stream(_message('{"values": []}'))

    monkeypatch.setattr(client._client.beta.messages, "stream", stream)
    reply = client.structured(**CALL, max_tokens=64000)

    assert reply.data == {"values": []} and reply.model == "claude-opus-5-5"
    assert reply.usage["cache_read_input_tokens"] == 80
    assert sent["model"] == "claude-opus-5-5" and sent["max_tokens"] == 64000
    assert sent["thinking"] == {"type": "adaptive"}
    assert sent["output_config"] == {
        "effort": "high",
        "format": {"type": "json_schema", "schema": SCHEMA},
    }
    # The instructions are a cacheable prefix; the document comes after, before the text.
    assert sent["system"][0]["cache_control"] == {"type": "ephemeral"}
    document, text = sent["messages"][0]["content"]
    assert document["type"] == "document"
    assert document["source"]["media_type"] == "application/pdf"
    assert base64.standard_b64decode(document["source"]["data"]) == b"%PDF-1.4 fake"
    assert text == {"type": "text", "text": "File name: a.pdf"}
    assert "temperature" not in sent and "budget_tokens" not in str(sent)


@pytest.mark.parametrize(
    ("message", "error"),
    [
        (_message("{}", "refusal"), "declined"),
        (_message('{"values": [', "max_tokens"), "cut off"),
        (_message("not json"), "not JSON"),
    ],
)
def test_an_unusable_answer_is_an_error_not_a_value(
    monkeypatch: pytest.MonkeyPatch, message: Any, error: str
) -> None:
    client = llm.AnthropicModelClient("sk-test-not-a-real-key", "claude-opus-5-5", "high")
    monkeypatch.setattr(client._client.beta.messages, "stream", lambda **_: _Stream(message))
    with pytest.raises(llm.ModelError, match=error):
        client.structured(**CALL)


def test_the_key_is_read_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-a-real-key")
    get_settings.cache_clear()
    llm.get_client.cache_clear()
    try:
        assert isinstance(llm.get_client(), llm.AnthropicModelClient)
        assert llm.status() == "configured"
        monkeypatch.setenv("MODEL_MODE", "replay")
        get_settings.cache_clear()
        llm.get_client.cache_clear()
        assert isinstance(llm.get_client(), llm.RecordedModelClient)
        assert llm.status() == "replay"
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()
        llm.get_client.cache_clear()


# -- mailbox ---------------------------------------------------------------------


def test_polling_a_mailbox_takes_in_what_is_waiting_once(
    tmp_path: Path, inbox: Inbox, model: AnswerKeyModel, db: Session
) -> None:
    rendered = inbox.standard
    (tmp_path / rendered.filename).write_bytes(rendered.data)
    (tmp_path / "junk.eml").write_bytes(b"this is not an email\n")
    (tmp_path / "ignored.txt").write_text("not an .eml file")
    mailbox = DirectoryMailbox(tmp_path)
    organisation = db.scalars(select(Organisation)).one()

    assert poll.poll_once(db, mailbox, organisation) == 1
    email = db.scalars(select(InboundEmail)).one()
    assert email.source == EmailSource.MAILBOX and email.uploaded_by_user_id is None
    assert email.status == EmailStatus.PROCESSED and email.kind == EmailKind.NEW_SUBMISSION
    assert len(email.links) == 1

    # Acknowledged messages are moved aside, so the next poll finds nothing.
    assert sorted(p.name for p in (tmp_path / "processed").iterdir()) == [
        "junk.eml",
        rendered.filename,
    ]
    assert poll.poll_once(db, mailbox, organisation) == 0
    assert db.scalar(select(func.count()).select_from(InboundEmail)) == 1


def test_an_empty_or_missing_mailbox_folder_is_not_an_error(tmp_path: Path) -> None:
    assert list(DirectoryMailbox(tmp_path / "nowhere").fetch()) == []


def test_the_graph_mailbox_says_plainly_that_it_is_not_built() -> None:
    with pytest.raises(NotImplementedError, match="not built yet"):
        list(GraphMailbox("submissions@quillfeather.example").fetch())
