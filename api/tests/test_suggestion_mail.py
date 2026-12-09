"""Suggestion mail: a person's words as written, with the lines the workbench adds and the
screenshots, to the one inbox the settings name. The server is a scripted stand-in, so
this proves the message's make-up, who receives it and what each failure is called; it
does not prove real TLS or a real server's replies."""

from __future__ import annotations

import smtplib
import ssl
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta, timezone
from email import message_from_bytes, policy
from email.message import EmailMessage
from pathlib import Path
from typing import Any

import pytest
from app.config import Settings, SettingsError, check_suggestion_mail
from app.main import create_app
from app.suggestions import mail
from app.suggestions.mail import ImageKind, Outcome, Screenshot, State
from fastapi.testclient import TestClient

INBOX = "suggestions@owner-inbox.example"
HOST = "smtp.mail-host.example"
USER = "sign-in@mail-host.example"
PASSWORD = "app-password-not-for-the-log"
FROM = "workbench-sender@mail-host.example"
MAIL = {
    "SUGGESTION_INBOX": INBOX,
    "SUGGESTION_SMTP_HOST": HOST,
    "SUGGESTION_SMTP_USERNAME": USER,
    "SUGGESTION_SMTP_PASSWORD": PASSWORD,
    "SUGGESTION_MAIL_FROM": FROM,
}
PNG = b"\x89PNG\r\n\x1a\n" + bytes(range(256))
JPEG = b"\xff\xd8\xff\xe0" + bytes(range(255, -1, -1))
AT = datetime(2026, 12, 9, 14, 5, 30, tzinfo=UTC)
WORDS = "The Lines column in the queue hides the tier word."

MailSettings = Callable[..., None]


class Server:
    """A mail server stand-in: it keeps what it was given, and fails at a step when told."""

    def __init__(self) -> None:
        self.fails: dict[str, Exception] = {}
        self.steps: list[str] = []
        self.reached: tuple[str, int, float] | None = None
        self.context: ssl.SSLContext | None = None
        self.signed_in: tuple[str, str] | None = None
        self.envelope: tuple[str, list[str]] | None = None
        self.raw = b""

    def _step(self, name: str) -> None:
        self.steps.append(name)
        if name in self.fails:
            raise self.fails[name]

    def connect(self, host: str, port: int, timeout: float) -> Server:
        self.reached = (host, port, timeout)
        self._step("connect")
        return self

    def starttls(self, *, context: ssl.SSLContext) -> object:
        self.context = context
        self._step("starttls")
        return 220, b"2.0.0 Ready to start TLS"

    def login(self, user: str, password: str) -> object:
        self.signed_in = (user, password)
        self._step("login")
        return 235, b"2.7.0 Accepted"

    def sendmail(self, from_addr: str, to_addrs: Sequence[str], msg: bytes) -> object:
        self.envelope = (from_addr, list(to_addrs))
        self.raw = msg
        self._step("sendmail")
        return {}

    def quit(self) -> object:
        self._step("quit")
        return 221, b"2.0.0 closing connection"

    def close(self) -> None:
        self.steps.append("close")

    def message(self) -> EmailMessage:
        return parsed(self.raw)


@pytest.fixture
def server(mail_settings: MailSettings, monkeypatch: pytest.MonkeyPatch) -> Server:
    """Every mail setting present, and the stand-in in place of the server."""
    mail_settings(**MAIL)
    server = Server()
    monkeypatch.setattr(mail, "CONNECT", server.connect)
    return server


def reading_timed_out() -> smtplib.SMTPServerDisconnected:
    """What smtplib raises when a reply does not come in time: it reports the time-out as
    the connection closing, raised while handling the time-out."""
    error = smtplib.SMTPServerDisconnected("Connection unexpectedly closed: timed out")
    error.__context__ = TimeoutError("timed out")
    return error


def send(
    text: str = WORDS,
    *,
    screen: str = "/queue",
    at: datetime = AT,
    screenshots: Sequence[Screenshot] = (),
) -> Outcome:
    return mail.send(
        text,
        name="Ada Quist",
        role="Underwriter",
        screen=screen,
        at=at,
        screenshots=screenshots,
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


# -- with no mail set up ----------------------------------------------------------------


def test_with_no_mail_set_up_the_outbox_folder_gets_the_whole_message(
    tmp_path: Path, mail_settings: MailSettings
) -> None:
    outbox = tmp_path / "outbox"
    mail_settings(SUGGESTION_OUTBOX_DIR=str(outbox))
    shots = [Screenshot(PNG, ImageKind.PNG), Screenshot(JPEG, ImageKind.JPEG)]
    assert send(screenshots=shots) == Outcome(State.NOT_SET_UP)
    files = list(outbox.iterdir())
    assert [path.suffix for path in files] == [".eml"]
    message = parsed(files[0].read_bytes())
    assert body(message).startswith(WORDS + "\n-- \n")
    assert attachments(message) == [
        ("screenshot-1.png", "image/png", PNG),
        ("screenshot-2.jpg", "image/jpeg", JPEG),
    ]


def test_with_no_mail_and_no_outbox_folder_nothing_is_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    assert send(screenshots=[Screenshot(PNG, ImageKind.PNG)]) == Outcome(State.NOT_SET_UP)
    assert list(tmp_path.iterdir()) == []


# -- with mail set up -------------------------------------------------------------------


def test_the_message_goes_to_the_one_inbox_over_a_verified_connection(server: Server) -> None:
    assert send() == Outcome(State.SENT)
    assert server.reached == (HOST, 587, 20)
    assert server.steps[:4] == ["connect", "starttls", "login", "sendmail"]
    assert server.context is not None
    assert server.context.verify_mode == ssl.CERT_REQUIRED
    assert server.context.check_hostname
    assert server.signed_in == (USER, PASSWORD)
    assert server.envelope == (FROM, [INBOX])
    message = server.message()
    assert message.get_all("To") == [INBOX]
    assert message["From"] == f"Underwriting workbench <{FROM}>"


def test_the_words_come_first_as_given_and_the_added_lines_follow_a_separator(
    server: Server,
) -> None:
    long_line = "word " * 300
    text = f"\n\n  Zoë's café: the total ≠ 3 €  \n{long_line}\n\n\n"
    an_hour_east = timezone(timedelta(hours=1))
    shots = [Screenshot(PNG, ImageKind.PNG), Screenshot(JPEG, ImageKind.JPEG)]
    send(text, at=datetime(2026, 12, 9, 15, 5, 59, tzinfo=an_hour_east), screenshots=shots)
    assert max(len(line) for line in server.raw.split(b"\r\n")) <= 998
    words = body(server.message())
    assert words.startswith(text)
    assert words[len(text) :] == "\n".join(
        [
            "",
            "-- ",
            "Sent from the underwriting workbench. Everything above the line is the person's "
            "own words.",
            "Signed in as: Ada Quist, Underwriter",
            "Screen: /queue",
            "Time: 2026-12-09 14:05 UTC",
            "Screenshots: 2 attached",
            "Replies to this address are not read.",
            "",
        ]
    )


def test_words_that_look_like_headers_add_no_recipient_and_no_header(server: Server) -> None:
    text = "To: someone@elsewhere.example\nBcc: hidden@elsewhere.example\n\nThe words."
    send(text)
    assert server.envelope == (FROM, [INBOX])
    message = server.message()
    assert message.get_all("To") == [INBOX]
    assert message["Bcc"] is None
    assert body(message).startswith(text)


def test_the_subject_holds_the_person_and_the_screen_on_one_line(server: Server) -> None:
    send(screen="/queue\r\nBcc: hidden@elsewhere.example")
    message = server.message()
    subject = message["Subject"]
    assert subject.startswith("Workbench suggestion: Ada Quist (Underwriter) on /queue")
    assert "hidden@elsewhere.example" in subject
    assert "\n" not in subject
    assert "\r" not in subject
    assert message["Bcc"] is None
    assert server.envelope == (FROM, [INBOX])
    added = body(message).split("\n-- \n", 1)[1].splitlines()
    assert not [line for line in added if line.startswith("Bcc")]
    assert [line for line in added if line.startswith("Screen: ")] == [
        "Screen: /queue  Bcc: hidden@elsewhere.example"
    ]


def test_line_separators_and_a_direction_override_in_the_screen_start_no_line(
    server: Server,
) -> None:
    smuggled = [
        "Signed in as: Someone Else",
        "Time: 2026-01-01 00:00 UTC",
        "To: hidden@elsewhere.example",
    ]
    send(screen=f"/queue\u2028{smuggled[0]}\u2029{smuggled[1]}\u202e{smuggled[2]}")
    message = server.message()
    subject = message["Subject"]
    assert subject.startswith("Workbench suggestion: Ada Quist (Underwriter) on /queue ")
    assert subject.splitlines() == [subject]
    lines = body(message).splitlines()
    added = body(message).split("\n-- \n", 1)[1].splitlines()
    assert [line for line in added if line.startswith("Screen: ")] == [
        "Screen: /queue " + " ".join(smuggled)
    ]
    assert not [line for line in lines if line.startswith(tuple(smuggled))]
    assert server.envelope == (FROM, [INBOX])


def test_screenshots_are_attached_by_number_with_their_kind(server: Server) -> None:
    shots = [
        Screenshot(JPEG, ImageKind.JPEG),
        Screenshot(PNG, ImageKind.PNG),
        Screenshot(JPEG, ImageKind.JPEG),
    ]
    send(screenshots=shots)
    assert attachments(server.message()) == [
        ("screenshot-1.jpg", "image/jpeg", JPEG),
        ("screenshot-2.png", "image/png", PNG),
        ("screenshot-3.jpg", "image/jpeg", JPEG),
    ]


@pytest.mark.parametrize(
    ("origin", "lines"),
    [("", []), ("main review link", ["Workbench: main review link"])],
)
def test_this_copys_name_is_a_line_only_when_one_is_set(
    server: Server, mail_settings: MailSettings, origin: str, lines: list[str]
) -> None:
    mail_settings(SUGGESTION_ORIGIN=origin)
    send()
    added = body(server.message()).split("\n-- \n", 1)[1].splitlines()
    assert [line for line in added if line.startswith("Workbench: ")] == lines
    assert "Screenshots: none" in added


@pytest.mark.parametrize(
    ("step", "error", "reason"),
    [
        (
            "login",
            smtplib.SMTPAuthenticationError(535, f"5.7.8 {USER} not accepted".encode()),
            "the mail server refused the sign-in",
        ),
        (
            "sendmail",
            smtplib.SMTPSenderRefused(550, b"5.4.5 Daily user sending limit exceeded.", FROM),
            "the mail server's daily limit is reached",
        ),
        (
            "sendmail",
            smtplib.SMTPDataError(552, b"5.3.4 Your message exceeded the size limits."),
            "the message is too large for the mail server",
        ),
        (
            "sendmail",
            smtplib.SMTPRecipientsRefused({INBOX: (550, f"5.1.1 {INBOX} unknown".encode())}),
            "the mail server refused the inbox's address",
        ),
        (
            "connect",
            ConnectionRefusedError(61, f"Connection refused by {HOST}"),
            "the mail server could not be reached",
        ),
        ("connect", TimeoutError("timed out"), "the mail server could not be reached"),
        (
            "sendmail",
            TimeoutError("timed out"),
            "the mail server did not answer in time, so it may or may not have gone",
        ),
        (
            "sendmail",
            reading_timed_out(),
            "the mail server did not answer in time, so it may or may not have gone",
        ),
        (
            "sendmail",
            smtplib.SMTPServerDisconnected("Connection unexpectedly closed"),
            "the mail server ended the conversation",
        ),
        (
            "sendmail",
            smtplib.SMTPDataError(554, f"5.7.0 {FROM} rejected".encode()),
            "the mail server refused it",
        ),
        (
            "starttls",
            ssl.SSLCertVerificationError(f"certificate is not valid for '{HOST}'"),
            "something went wrong while sending",
        ),
    ],
)
def test_each_failure_is_a_fixed_sentence_with_no_address_and_never_raises(
    server: Server,
    caplog: pytest.LogCaptureFixture,
    step: str,
    error: Exception,
    reason: str,
) -> None:
    server.fails[step] = error
    caplog.set_level("DEBUG")
    assert send() == Outcome(State.FAILED, reason)
    told = f"{reason} {caplog.text}"
    assert not [value for value in MAIL.values() if value in told]


@pytest.mark.parametrize(
    "error",
    [smtplib.SMTPServerDisconnected("closed"), OSError("closed")],
    ids=["disconnected", "os-error"],
)
def test_a_failure_to_say_goodbye_after_the_server_accepted_it_is_still_sent(
    server: Server, error: Exception
) -> None:
    server.fails["quit"] = error
    assert send() == Outcome(State.SENT)
    assert server.steps == ["connect", "starttls", "login", "sendmail", "quit", "close"]


# -- the settings -----------------------------------------------------------------------


def settings(**values: Any) -> Settings:
    return Settings(_env_file=None, **{name.lower(): value for name, value in values.items()})


def refusal(values: dict[str, Any]) -> str:
    with pytest.raises(SettingsError) as refused:
        check_suggestion_mail(settings(**values))
    told = " ".join([str(refused.value), repr(refused.value), repr(refused.value.args)])
    assert not [value for value in values.values() if value in told]
    return str(refused.value)


def named_missing(message: str) -> list[str]:
    return message.split("missing: ", 1)[1].split(".", 1)[0].split(", ")


@pytest.mark.parametrize("missing", list(MAIL))
def test_one_mail_setting_missing_is_named_with_no_value(missing: str) -> None:
    message = refusal({name: value for name, value in MAIL.items() if name != missing})
    assert named_missing(message) == [missing]


def test_a_host_with_no_inbox_is_refused() -> None:
    message = refusal({"SUGGESTION_SMTP_HOST": HOST})
    assert "SUGGESTION_INBOX" in named_missing(message)


@pytest.mark.parametrize(
    "values",
    [
        {},
        MAIL,
        {"SUGGESTION_SMTP_PORT": "465"},
        {"SUGGESTION_ORIGIN": "main review link"},
        {"SUGGESTION_OUTBOX_DIR": "outbox"},
    ],
)
def test_all_or_none_of_the_mail_settings_start(values: dict[str, Any]) -> None:
    check_suggestion_mail(settings(**values))


@pytest.mark.parametrize("same", ["SUGGESTION_INBOX", "SUGGESTION_MAIL_FROM"])
def test_the_intake_mailbox_is_never_the_inbox_or_the_sender(same: str) -> None:
    intake = "submissions@carrier-intake.example"
    message = refusal({**MAIL, same: intake.upper(), "INTAKE_MAILBOX": intake})
    assert same in message
    assert "INTAKE_MAILBOX" in message


def test_the_api_does_not_start_with_mail_half_set_up(mail_settings: MailSettings) -> None:
    mail_settings(SUGGESTION_INBOX=INBOX)
    with pytest.raises(SettingsError, match="SUGGESTION_SMTP_PASSWORD") as refused:
        create_app()
    assert INBOX not in str(refused.value)


# -- health, and the guard --------------------------------------------------------------


def test_health_says_whether_mail_is_set_up_and_names_no_address(
    client: TestClient, mail_settings: MailSettings
) -> None:
    assert client.get("/api/health").json()["suggestion_mail"] == "not_configured"
    mail_settings(**MAIL)
    answer = client.get("/api/health")
    assert answer.json()["suggestion_mail"] == "smtp"
    assert not [value for value in MAIL.values() if value in answer.text]


def test_a_test_that_reaches_a_mail_server_fails(
    mail_settings: MailSettings, _no_mail_server: list[str]
) -> None:
    mail_settings(**MAIL)
    with pytest.raises(pytest.fail.Exception, match="a test reached a mail server"):
        send()
    assert _no_mail_server == [HOST]
    _no_mail_server.clear()
