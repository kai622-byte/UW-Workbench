"""Suggestions sent as written (depth contract section 22): one post keeps the person's
words exactly as typed and emails them, with the screenshots pasted, to the one inbox; the
outcome is an entry in the activity log, and both lists read each row's email state from
it. These tests prove the route, the record and the log together, with a stand-in for the
mail server or for the sender; they do not prove the browser's form."""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import runpy
import uuid
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from email import message_from_bytes, policy
from email.message import EmailMessage
from pathlib import Path
from typing import Any

import pytest
from app import llm
from app.db import get_db
from app.enums import SuggestionStatus, SuggestionSubject
from app.main import app
from app.models import ActivityEvent, Suggestion, User
from app.suggestions import mail
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, func, select
from sqlalchemy.orm import Session

SignIn = Callable[[str], dict[str, str]]
MailSettings = Callable[..., None]
ONLY_PNG_AND_JPEG = "Only PNG and JPEG screenshots can be sent"

INBOX = "suggestions@owner-inbox.example"
FROM = "workbench-sender@mail-host.example"
USER = "sign-in@mail-host.example"
MAIL = {
    "SUGGESTION_INBOX": INBOX,
    "SUGGESTION_SMTP_HOST": "smtp.mail-host.example",
    "SUGGESTION_SMTP_USERNAME": USER,
    "SUGGESTION_SMTP_PASSWORD": "app-password-not-for-the-log",
    "SUGGESTION_MAIL_FROM": FROM,
}
PNG = b"\x89PNG\r\n\x1a\n" + bytes(range(256))
OTHER_PNG = b"\x89PNG\r\n\x1a\n" + bytes(range(255, -1, -1)) * 2
JPEG = b"\xff\xd8\xff\xe0" + bytes(range(255, -1, -1))
WORDS = "The Lines column in the queue hides the tier word."


class Server:
    """A mail server stand-in that accepts every message and keeps the last one."""

    def __init__(self) -> None:
        self.raw: list[bytes] = []

    def connect(self, host: str, port: int, timeout: float) -> Server:
        return self

    def starttls(self, *, context: object) -> object:
        return 220, b"2.0.0 Ready to start TLS"

    def login(self, user: str, password: str) -> object:
        return 235, b"2.7.0 Accepted"

    def sendmail(self, from_addr: str, to_addrs: Sequence[str], msg: bytes) -> object:
        self.raw.append(msg)
        return {}

    def quit(self) -> object:
        return 221, b"2.0.0 closing connection"

    def close(self) -> None:
        return None


class Sender:
    """A sender stand-in that gives the outcome it is told to and keeps each text."""

    def __init__(self) -> None:
        self.outcome = mail.Outcome(mail.State.SENT)
        self.texts: list[str] = []

    def __call__(self, text: str, **_: object) -> mail.Outcome:
        self.texts.append(text)
        return self.outcome


@pytest.fixture
def sender(monkeypatch: pytest.MonkeyPatch) -> Sender:
    sender = Sender()
    monkeypatch.setattr(mail, "send", sender)
    return sender


@pytest.fixture
def server(mail_settings: MailSettings, monkeypatch: pytest.MonkeyPatch) -> Server:
    """Every mail setting present, and a server that accepts in place of the real one."""
    mail_settings(**MAIL)
    server = Server()
    monkeypatch.setattr(mail, "CONNECT", server.connect)
    return server


def post(
    client: TestClient,
    headers: dict[str, str],
    said: str = WORDS,
    *,
    screen: str = "/queue",
    shots: Sequence[bytes] = (),
) -> Any:
    files = [
        ("screenshots", (f"image-{number}.png", content, "image/png"))
        for number, content in enumerate(shots, start=1)
    ]
    return client.post(
        "/api/suggestions",
        headers=headers,
        data={"said": said, "screen": screen},
        files=files or None,
    )


def entries(db: Session, suggestion_id: uuid.UUID) -> list[ActivityEvent]:
    return list(
        db.scalars(
            select(ActivityEvent)
            .where(
                ActivityEvent.subject_type == "suggestion",
                ActivityEvent.subject_id == suggestion_id,
            )
            .order_by(ActivityEvent.occurred_at)
        )
    )


def parsed(raw: bytes) -> EmailMessage:
    return message_from_bytes(raw, policy=policy.default)


def body(message: EmailMessage) -> str:
    """The text as a mail reader shows it: mail carries each line break as CR LF."""
    part = message.get_body(preferencelist=("plain",))
    assert part is not None
    content = part.get_content()
    assert isinstance(content, str)
    return content.replace("\r\n", "\n")


def attachments(message: EmailMessage) -> list[tuple[str | None, str, bytes]]:
    return [
        (part.get_filename(), part.get_content_type(), part.get_content())
        for part in message.iter_attachments()
    ]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# -- sending ------------------------------------------------------------------------------


def test_a_suggestion_with_two_screenshots_is_kept_as_written_and_emailed(
    client: TestClient, sign_in: SignIn, db: Session, server: Server
) -> None:
    response = post(client, sign_in("priya"), shots=[PNG, OTHER_PNG])
    assert response.status_code == 201, response.text
    answer = response.json()
    assert answer["email"] == {"state": "sent", "reason": None}
    assert answer["said"] == answer["restated"] == WORDS
    assert answer["status"] == "kept" and answer["model"] is None
    assert answer["kept_at"] is not None
    assert "subject" not in answer and "prompt_version" not in answer
    row = db.get_one(Suggestion, uuid.UUID(answer["id"]))
    assert (row.said, row.restated, row.status) == (WORDS, WORDS, SuggestionStatus.KEPT)
    assert (row.subject, row.model, row.prompt_version) == (SuggestionSubject.OTHER, None, None)
    writer = uuid.UUID(answer["user"]["id"])
    assert [(e.action, e.actor_user_id) for e in entries(db, row.id)] == [
        ("suggestion.kept", writer),
        ("suggestion.emailed", writer),
    ]
    [raw] = server.raw
    message = parsed(raw)
    assert body(message).startswith(WORDS + "\n-- \n")
    assert attachments(message) == [
        ("screenshot-1.png", "image/png", PNG),
        ("screenshot-2.png", "image/png", OTHER_PNG),
    ]


def test_the_outcome_entry_says_what_left_and_holds_none_of_it(
    client: TestClient, sign_in: SignIn, db: Session, server: Server
) -> None:
    answer = post(client, sign_in("priya"), shots=[PNG, OTHER_PNG]).json()
    outcome = entries(db, uuid.UUID(answer["id"]))[-1]
    assert outcome.details == {
        "connector": mail.NAME,
        "screenshot_count": 2,
        "screenshots": [
            {"bytes": len(PNG), "sha256": sha256(PNG)},
            {"bytes": len(OTHER_PNG), "sha256": sha256(OTHER_PNG)},
        ],
    }
    logged = json.dumps([outcome.details, outcome.summary])
    for kept_out in (INBOX, FROM, USER, WORDS, PNG.hex(), base64.b64encode(PNG).decode()):
        assert kept_out not in logged


def test_a_send_that_fails_still_keeps_and_lists_the_suggestion(
    client: TestClient, sign_in: SignIn, db: Session, sender: Sender
) -> None:
    sender.outcome = mail.Outcome(mail.State.FAILED, mail.SIGN_IN_REFUSED)
    response = post(client, sign_in("priya"))
    assert response.status_code == 201, response.text
    answer = response.json()
    assert answer["email"] == {"state": "failed", "reason": mail.SIGN_IN_REFUSED}
    assert db.get_one(Suggestion, uuid.UUID(answer["id"])).status == SuggestionStatus.KEPT
    assert [e.action for e in entries(db, uuid.UUID(answer["id"]))] == [
        "suggestion.kept",
        "suggestion.email_failed",
    ]
    listed = client.get("/api/suggestions", headers=sign_in("margarethe")).json()
    assert [(s["id"], s["email"]) for s in listed] == [(answer["id"], answer["email"])]


def test_with_no_mail_set_up_the_outbox_folder_gets_the_message(
    client: TestClient, sign_in: SignIn, mail_settings: MailSettings, tmp_path: Path
) -> None:
    mail_settings(SUGGESTION_OUTBOX_DIR=str(tmp_path))
    answer = post(client, sign_in("priya"), shots=[PNG, JPEG]).json()
    assert answer["email"] == {"state": "not_set_up", "reason": None}
    [written] = list(tmp_path.iterdir())
    message = parsed(written.read_bytes())
    assert body(message).startswith(WORDS + "\n-- \n")
    assert attachments(message) == [
        ("screenshot-1.png", "image/png", PNG),
        ("screenshot-2.jpg", "image/jpeg", JPEG),
    ]


def test_with_no_mail_and_no_outbox_folder_nothing_is_written_and_the_log_says_what_left(
    client: TestClient,
    sign_in: SignIn,
    db: Session,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    answer = post(client, sign_in("priya"), shots=[PNG]).json()
    assert answer["email"] == {"state": "not_set_up", "reason": None}
    assert list(tmp_path.iterdir()) == []
    outcome = entries(db, uuid.UUID(answer["id"]))[-1]
    assert outcome.action == "suggestion.email_not_set_up"
    assert outcome.details["screenshots"] == [{"bytes": len(PNG), "sha256": sha256(PNG)}]


def test_a_send_that_raises_is_a_failed_send_logged_by_its_kind_alone(
    client: TestClient,
    sign_in: SignIn,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def raises(text: str, **_: object) -> mail.Outcome:
        raise RuntimeError(f"no answer from {INBOX}")

    monkeypatch.setattr(mail, "send", raises)
    with caplog.at_level(logging.WARNING):
        response = post(client, sign_in("priya"))
    assert response.status_code == 201, response.text
    answer = response.json()
    assert answer["email"] == {"state": "failed", "reason": mail.WENT_WRONG}
    assert entries(db, uuid.UUID(answer["id"]))[-1].action == "suggestion.email_failed"
    assert "RuntimeError" in caplog.text
    assert INBOX not in caplog.text


def test_the_row_is_committed_before_the_send(
    client: TestClient, sign_in: SignIn, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers = sign_in("priya")
    said = f"Kept before the send: {uuid.uuid4()}"
    seen: list[uuid.UUID] = []

    def send(text: str, **_: object) -> mail.Outcome:
        with Session(engine) as elsewhere:
            seen.extend(elsewhere.scalars(select(Suggestion.id).where(Suggestion.said == said)))
        return mail.Outcome(mail.State.SENT)

    monkeypatch.setattr(mail, "send", send)
    # The request's own session, which commits as it does when the API runs. Its activity
    # entries stay in the test database: the log refuses deletes.
    app.dependency_overrides.pop(get_db)
    try:
        response = post(client, headers, said)
    finally:
        with Session(engine) as elsewhere:
            elsewhere.execute(delete(Suggestion).where(Suggestion.said == said))
            elsewhere.commit()
    assert response.status_code == 201, response.text
    assert seen == [uuid.UUID(response.json()["id"])]


# -- the words as typed -------------------------------------------------------------------


def test_spaces_and_blank_lines_are_kept_in_the_record_and_the_message(
    client: TestClient, sign_in: SignIn, mail_settings: MailSettings, tmp_path: Path
) -> None:
    mail_settings(SUGGESTION_OUTBOX_DIR=str(tmp_path))
    typed = "\n\n   The tier word is hidden.   \n\n  Please show it.  \n\n"
    answer = post(client, sign_in("priya"), typed).json()
    assert answer["said"] == answer["restated"] == typed
    [written] = list(tmp_path.iterdir())
    assert body(parsed(written.read_bytes())).startswith(typed + "\n-- \n")


def test_line_breaks_sent_as_cr_lf_are_kept_as_typed_and_counted_once(
    client: TestClient, sign_in: SignIn, sender: Sender
) -> None:
    typed = ("a" * 99 + "\n") * 40
    assert len(typed) == 4000
    response = post(client, sign_in("priya"), typed.replace("\n", "\r\n"))
    assert response.status_code == 201, response.text
    assert response.json()["said"] == typed


def png(size: int) -> bytes:
    return PNG[:8] + bytes(size - 8)


TOGETHER = 10 * 1024 * 1024
GIF = b"GIF89a" + bytes(64)
PDF = b"%PDF-1.7\n" + bytes(64)
WEBP = b"RIFF" + (76).to_bytes(4, "little") + b"WEBPVP8 " + bytes(64)


@pytest.mark.parametrize(
    ("said", "shots", "words"),
    [
        pytest.param(" \n  \n\t ", lambda: [], "Write the suggestion first", id="only spaces"),
        pytest.param("a" * 4001, lambda: [], "Keep it under 4000 characters", id="4,001"),
        pytest.param(WORDS, lambda: [PNG] * 5, "At most 4 screenshots", id="five screenshots"),
        pytest.param(
            WORDS,
            lambda: [png(TOGETHER // 2), png(TOGETHER // 2 + 1)],
            "Screenshots can be 10 MB together at most",
            id="over 10 MB together",
        ),
        pytest.param(WORDS, lambda: [PNG, GIF], ONLY_PNG_AND_JPEG, id="a GIF"),
        pytest.param(WORDS, lambda: [PDF], ONLY_PNG_AND_JPEG, id="a PDF"),
        pytest.param(WORDS, lambda: [WEBP], ONLY_PNG_AND_JPEG, id="a WebP named .png"),
    ],
)
def test_a_refused_suggestion_is_refused_in_words_and_nothing_is_kept_or_sent(
    client: TestClient,
    sign_in: SignIn,
    db: Session,
    sender: Sender,
    said: str,
    shots: Callable[[], list[bytes]],
    words: str,
) -> None:
    before = db.scalar(select(func.count()).select_from(Suggestion))
    response = post(client, sign_in("priya"), said, shots=shots())
    assert response.status_code == 409
    assert response.json() == {"detail": words}
    assert db.scalar(select(func.count()).select_from(Suggestion)) == before
    assert sender.texts == []


def test_the_limits_themselves_are_allowed(
    client: TestClient, sign_in: SignIn, db: Session, sender: Sender
) -> None:
    shots = [png(TOGETHER // 4)] * 4
    response = post(client, sign_in("priya"), "a" * 4000, shots=shots)
    assert response.status_code == 201, response.text
    outcome = entries(db, uuid.UUID(response.json()["id"]))[-1]
    assert outcome.details["screenshot_count"] == 4
    assert sum(shot["bytes"] for shot in outcome.details["screenshots"]) == TOGETHER


def test_a_post_with_no_body_is_refused_by_the_form_before_anything_else(
    client: TestClient, sign_in: SignIn, monkeypatch: pytest.MonkeyPatch
) -> None:
    def never(text: str, **_: object) -> mail.Outcome:
        pytest.fail("nothing is sent for a post with no text")

    monkeypatch.setattr(mail, "send", never)
    for first_name in ("priya", "dexter", "constance", "ignatius", "rowan", "margarethe",
                       "silas", "wendeline"):  # fmt: skip
        response = client.post("/api/suggestions", headers=sign_in(first_name))
        assert response.status_code == 422, first_name


def test_no_model_is_asked(
    client: TestClient, sign_in: SignIn, sender: Sender, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Failing:
        model = "failing"

        def structured(self, **_: object) -> object:
            pytest.fail("no model reads a suggestion")

    monkeypatch.setattr(llm, "get_client", Failing)
    response = post(client, sign_in("priya"))
    assert response.status_code == 201, response.text
    assert response.json()["model"] is None


# -- the lists and withdrawing ------------------------------------------------------------


def _row(
    db: Session, first_name: str, status: SuggestionStatus, at: datetime, **values: object
) -> Suggestion:
    writer = db.scalars(select(User).where(User.email.startswith(f"{first_name}."))).one()
    row = Suggestion(
        organisation_id=writer.organisation_id,
        user_id=writer.id,
        screen="/queue",
        said=f"{first_name} wrote this",
        restated=f"{first_name} wrote this",
        subject=SuggestionSubject.OTHER,
        status=status,
        created_at=at,
        kept_at=at if status != SuggestionStatus.DRAFTED else None,
    )
    for name, value in values.items():
        setattr(row, name, value)
    db.add(row)
    db.flush()
    return row


def test_a_row_a_model_restated_before_lists_both_wordings_and_no_email_on_record(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    row = _row(
        db,
        "priya",
        SuggestionStatus.KEPT,
        datetime(2026, 12, 1, 9, tzinfo=UTC),
        said="can we see which office the broker is in",
        restated="Show the broker's office on the submission file.",
        subject=SuggestionSubject.LAYOUT,
        model="claude-model-before",
        prompt_version="suggestion-restate-3",
    )
    [listed] = client.get("/api/suggestions", headers=sign_in("margarethe")).json()
    assert listed["id"] == str(row.id)
    assert listed["said"] == "can we see which office the broker is in"
    assert listed["restated"] == "Show the broker's office on the submission file."
    assert listed["model"] == "claude-model-before"
    assert listed["email"] == {"state": "none", "reason": None}


def test_readers_see_kept_rows_newest_first_and_the_writer_sees_all_of_their_own(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    day = datetime(2026, 12, 1, 9, tzinfo=UTC)
    older = _row(db, "priya", SuggestionStatus.KEPT, day, subject=SuggestionSubject.LAYOUT)
    drafted = _row(db, "priya", SuggestionStatus.DRAFTED, day + timedelta(hours=1))
    withdrawn = _row(db, "priya", SuggestionStatus.WITHDRAWN, day + timedelta(hours=2))
    newer = _row(db, "priya", SuggestionStatus.KEPT, day + timedelta(hours=3))
    other = _row(db, "halima", SuggestionStatus.KEPT, day + timedelta(hours=4))
    newest_first = [str(other.id), str(newer.id), str(older.id)]
    for reader in ("margarethe", "silas", "wendeline"):
        listed = client.get("/api/suggestions", headers=sign_in(reader))
        assert [s["id"] for s in listed.json()] == newest_first, reader
    # The readers' list has no subject filter (depth contract section 22, SM2).
    by_subject = client.get("/api/suggestions?subject=layout", headers=sign_in("margarethe"))
    assert [s["id"] for s in by_subject.json()] == newest_first
    assert client.get("/api/suggestions", headers=sign_in("priya")).status_code == 403
    mine = client.get("/api/suggestions/mine", headers=sign_in("priya")).json()
    assert [(s["id"], s["status"]) for s in mine] == [
        (str(newer.id), "kept"),
        (str(withdrawn.id), "withdrawn"),
        (str(drafted.id), "drafted"),
        (str(older.id), "kept"),
    ]


def test_the_writer_withdraws_their_own_and_an_email_already_sent_stays_sent(
    client: TestClient, sign_in: SignIn, db: Session, sender: Sender
) -> None:
    priya = sign_in("priya")
    sent = post(client, priya).json()
    assert (
        client.post(
            f"/api/suggestions/{sent['id']}/withdraw", headers=sign_in("halima")
        ).status_code
        == 404
    )
    withdrawn = client.post(f"/api/suggestions/{sent['id']}/withdraw", headers=priya)
    assert withdrawn.status_code == 200
    assert withdrawn.json()["status"] == "withdrawn"
    assert withdrawn.json()["email"] == {"state": "sent", "reason": None}
    assert client.get("/api/suggestions", headers=sign_in("margarethe")).json() == []
    drafted = _row(db, "priya", SuggestionStatus.DRAFTED, datetime(2026, 12, 1, 9, tzinfo=UTC))
    left = client.post(f"/api/suggestions/{drafted.id}/withdraw", headers=priya)
    assert left.status_code == 200
    assert left.json()["status"] == "withdrawn"


def test_confirming_a_models_wording_is_gone(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    drafted = _row(db, "priya", SuggestionStatus.DRAFTED, datetime(2026, 12, 1, 9, tzinfo=UTC))
    kept = client.post(f"/api/suggestions/{drafted.id}/keep", headers=sign_in("priya"), json={})
    assert kept.status_code in (404, 405)
    db.refresh(drafted)
    assert drafted.status == SuggestionStatus.DRAFTED
    assert "/api/suggestions/{suggestion_id}/keep" not in app.openapi()["paths"]
    rows = runpy.run_path(str(Path(__file__).parent / "access" / "rows_suggestions.py"))["ROWS"]
    assert not [row for row in rows if row[1].endswith("/keep")]
