"""The model client module, and the mailbox interface behind polling."""

from __future__ import annotations

import base64
import json
import uuid
from collections.abc import Callable, Iterator
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from app import llm
from app.config import get_settings
from app.enums import EmailKind, EmailSource, EmailStatus
from app.intake import pipeline, poll
from app.intake.mailbox import (
    DirectoryMailbox,
    GraphMailbox,
    Mailbox,
    MailboxError,
    MailboxMessage,
)
from app.models import InboundEmail, MailboxStatus
from fastapi.testclient import TestClient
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


def _check(db: Session, mailbox: Mailbox) -> int:
    def work(email_id: uuid.UUID) -> None:
        pipeline.process_email(db, db.get_one(InboundEmail, email_id))
        db.commit()  # as process_in_new_session does

    return poll.check(mailbox=mailbox, sessions=lambda: nullcontext(db), work=work)


def test_polling_a_mailbox_takes_in_what_is_waiting_once(
    tmp_path: Path, inbox: Inbox, model: AnswerKeyModel, db: Session
) -> None:
    rendered = inbox.standard
    (tmp_path / rendered.filename).write_bytes(rendered.data)
    (tmp_path / "junk.eml").write_bytes(b"this is not an email\n")
    (tmp_path / "ignored.txt").write_text("not an .eml file")
    mailbox = DirectoryMailbox(tmp_path)

    assert _check(db, mailbox) == 1
    email = db.scalars(select(InboundEmail)).one()
    assert email.source == EmailSource.MAILBOX and email.uploaded_by_user_id is None
    assert email.status == EmailStatus.PROCESSED and email.kind == EmailKind.NEW_SUBMISSION
    assert len(email.links) == 1

    # Acknowledged messages are moved aside, so the next poll finds nothing.
    assert sorted(p.name for p in (tmp_path / "processed").iterdir()) == [
        "junk.eml",
        rendered.filename,
    ]
    assert _check(db, mailbox) == 0
    assert db.scalar(select(func.count()).select_from(InboundEmail)) == 1

    # Each check is recorded, so people can see the mailbox is being watched.
    status = db.scalars(select(MailboxStatus)).one()
    assert status.address == f"folder {tmp_path}"
    assert status.taken == 0 and status.last_taken_at is not None and status.error is None


def test_a_failed_check_is_recorded_with_its_reason(db: Session) -> None:
    class Broken:
        address = "submissions@quillfeather.example"

        def fetch(self) -> Iterator[MailboxMessage]:
            raise MailboxError("Microsoft Graph answered 401: token expired")

        def acknowledge(self, message: MailboxMessage) -> None:
            raise AssertionError

    with pytest.raises(MailboxError):
        _check(db, Broken())
    status = db.scalars(select(MailboxStatus)).one()
    assert status.error == "MailboxError: Microsoft Graph answered 401: token expired"


def test_one_message_that_cannot_be_taken_in_does_not_stop_the_rest(
    tmp_path: Path,
    inbox: Inbox,
    model: AnswerKeyModel,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rendered = inbox.standard
    (tmp_path / "a-broken.eml").write_bytes(b"From: x@broker.example\nSubject: s\n\nbody\n")
    (tmp_path / rendered.filename).write_bytes(rendered.data)
    receive = pipeline.receive_email

    def fails_on_the_broken_one(db: Session, organisation_id, raw: bytes, *args, **kwargs):  # type: ignore[no-untyped-def]
        if raw.startswith(b"From: x@broker.example"):
            raise RuntimeError("something no one expected")
        return receive(db, organisation_id, raw, *args, **kwargs)

    monkeypatch.setattr(pipeline, "receive_email", fails_on_the_broken_one)
    assert _check(db, DirectoryMailbox(tmp_path)) == 1
    # The good one came in and was worked; the broken one waits in the inbox.
    assert db.scalars(select(InboundEmail)).one().status == EmailStatus.PROCESSED
    assert (tmp_path / "a-broken.eml").exists()
    assert [p.name for p in (tmp_path / "processed").iterdir()] == [rendered.filename]
    status = db.scalars(select(MailboxStatus)).one()
    assert status.taken == 1
    assert status.error == "1 message(s) could not be taken in and were left in the inbox"


def test_an_empty_or_missing_mailbox_folder_is_not_an_error(tmp_path: Path) -> None:
    assert list(DirectoryMailbox(tmp_path / "nowhere").fetch()) == []


def _graph(handler: Callable[[httpx.Request], httpx.Response]) -> GraphMailbox:
    return GraphMailbox(
        "submissions@quillfeather.example",
        token=lambda: "token",
        transport=httpx.MockTransport(handler),
    )


def test_the_graph_mailbox_reads_the_inbox_and_moves_what_it_took_in(inbox: Inbox) -> None:
    raw = inbox.standard.data
    moved: list[tuple[str, str]] = []
    folders: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer token"
        path = request.url.path
        assert path.startswith("/v1.0/users/submissions@quillfeather.example/")
        if path.endswith("/mailFolders/inbox/messages"):
            if "skiptoken" in str(request.url):
                return httpx.Response(200, json={"value": [{"id": "m2"}]})
            assert request.url.params["$orderby"] == "receivedDateTime asc"
            return httpx.Response(
                200,
                json={
                    "value": [{"id": "m1"}],
                    "@odata.nextLink": "https://graph.microsoft.com/v1.0/users/"
                    "submissions%40quillfeather.example/mailFolders/inbox/messages?$skiptoken=x",
                },
            )
        if path.endswith("/$value"):
            return httpx.Response(200, content=raw)
        if path.endswith("/mailFolders") and request.method == "GET":
            return httpx.Response(200, json={"value": []})
        if path.endswith("/mailFolders") and request.method == "POST":
            folders.append(json.loads(request.content)["displayName"])
            return httpx.Response(201, json={"id": "done"})
        if path.endswith("/move"):
            moved.append((path.split("/")[-2], json.loads(request.content)["destinationId"]))
            return httpx.Response(201, json={})
        raise AssertionError(path)

    mailbox = _graph(handler)
    messages = list(mailbox.fetch())
    assert [m.key for m in messages] == ["m1", "m2"]
    assert all(m.raw == raw for m in messages)
    for message in messages:
        mailbox.acknowledge(message)
    assert folders == ["Taken in"]  # made once, then reused
    assert moved == [("m1", "done"), ("m2", "done")]


def test_the_graph_mailbox_says_why_it_cannot_read() -> None:
    mailbox = _graph(lambda request: httpx.Response(403, json={"error": "Access denied"}))
    with pytest.raises(MailboxError, match="403"):
        list(mailbox.fetch())


def test_the_intake_page_shows_the_last_mailbox_check(
    tmp_path: Path,
    db: Session,
    client: TestClient,
    sign_in: Callable[[str], dict[str, str]],
) -> None:
    config = client.get("/api/intake/config", headers=sign_in("priya")).json()
    assert config["mailbox"] is None  # nothing connected, nothing checked

    _check(db, DirectoryMailbox(tmp_path))
    mailbox = client.get("/api/intake/config", headers=sign_in("priya")).json()["mailbox"]
    assert mailbox["address"] == f"folder {tmp_path}"
    assert mailbox["checked_at"] and mailbox["error"] is None and mailbox["taken"] == 0
