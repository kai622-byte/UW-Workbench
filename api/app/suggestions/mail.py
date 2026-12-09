"""Suggestions emailed as written: the connector `suggestion-mail`, the only code in the
workbench that sends mail.

A person's suggestion about the workbench goes, when they press Send, to one inbox: the
setting `SUGGESTION_INBOX`. `send` takes no recipient, so no request or record can name
another. The person's words come first, exactly as given; the lines after them are worded
here, from the signed-in person, the screen and the time. Screenshots go as attachments
named by number.

With every mail setting present the message goes by SMTP submission: STARTTLS with a
context that verifies the server's certificate (`starttls()` given none does not verify),
then the sign-in. With none, the stand-in writes the message as an `.eml` file to
`SUGGESTION_OUTBOX_DIR` when that is set and nowhere otherwise, and the outcome is "not
set up", never "sent". `app.config.check_suggestion_mail` stops the API when only some
are set.

A failure to deliver is an outcome, never an exception. Its reason is a fixed sentence
chosen from the kind of failure and the server's reply code, never the error's own text,
which can carry an address.
"""

from __future__ import annotations

import logging
import smtplib
import ssl
import unicodedata
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from email import policy
from email.message import EmailMessage
from email.utils import format_datetime, formataddr
from enum import StrEnum
from pathlib import Path
from typing import Literal, Protocol

from app.config import SUGGESTION_MAIL_SETTINGS, Settings, get_settings

log = logging.getLogger(__name__)

NAME = "suggestion-mail"
TIMEOUT_SECONDS = 20.0
SENDER_NAME = "Underwriting workbench"


class ImageKind(StrEnum):
    PNG = "png"
    JPEG = "jpeg"


EXTENSIONS = {ImageKind.PNG: "png", ImageKind.JPEG: "jpg"}


@dataclass(frozen=True)
class Screenshot:
    data: bytes
    kind: ImageKind


class State(StrEnum):
    SENT = "sent"  # the mail server accepted it
    FAILED = "failed"
    NOT_SET_UP = "not_set_up"


@dataclass(frozen=True)
class Outcome:
    state: State
    reason: str | None = None  # only when it failed: one of the sentences below


SIGN_IN_REFUSED = "the mail server refused the sign-in"
DAILY_LIMIT = "the mail server's daily limit is reached"
TOO_LARGE = "the message is too large for the mail server"
INBOX_REFUSED = "the mail server refused the inbox's address"
UNREACHABLE = "the mail server could not be reached"
TIMED_OUT = "the mail server did not answer in time, so it may or may not have gone"
ENDED = "the mail server ended the conversation"
REFUSED = "the mail server refused it"
WENT_WRONG = "something went wrong while sending"


class Connection(Protocol):
    """What the sender needs of an SMTP connection: `smtplib.SMTP`, or a test's stand-in."""

    def starttls(self, *, context: ssl.SSLContext) -> object: ...
    def login(self, _user: str, _password: str, /) -> object: ...
    def sendmail(self, _from: str, _to: Sequence[str], _message: bytes, /) -> object: ...
    def quit(self) -> object: ...
    def close(self) -> None: ...


Connect = Callable[[str, int, float], Connection]


def _connect(host: str, port: int, timeout: float) -> Connection:
    return smtplib.SMTP(host, port, timeout=timeout)


# A test puts a stand-in for the server here.
CONNECT: Connect = _connect


def set_up(settings: Settings) -> bool:
    return all(getattr(settings, name) for name in SUGGESTION_MAIL_SETTINGS)


def status() -> Literal["smtp", "not_configured"]:
    """For the health endpoint."""
    return "smtp" if set_up(get_settings()) else "not_configured"


def send(
    text: str,
    *,
    name: str,
    role: str,
    screen: str,
    at: datetime,
    screenshots: Sequence[Screenshot] = (),
) -> Outcome:
    """Send the suggestion to the inbox the settings name, or, with no mail set up, hand
    it to the stand-in. `name` and `role` are the signed-in person's, from the record;
    `screenshots` are in the order pasted."""
    settings = get_settings()
    message = _message(
        text,
        name=name,
        role=role,
        screen=screen,
        at=at,
        screenshots=screenshots,
        origin=settings.suggestion_origin,
    )
    if not set_up(settings):
        _keep_in_outbox(message, settings.suggestion_outbox_dir, at)
        return Outcome(State.NOT_SET_UP)
    return _by_smtp(message, settings)


def _clean(value: str) -> str:
    """A line the workbench adds stays one line: control characters and line separators
    become spaces."""
    return "".join(" " if unicodedata.category(c) in {"Cc", "Cf", "Zl", "Zp"} else c for c in value)


def _message(
    text: str,
    *,
    name: str,
    role: str,
    screen: str,
    at: datetime,
    screenshots: Sequence[Screenshot],
    origin: str,
) -> EmailMessage:
    name, role, screen, origin = (_clean(value) for value in (name, role, screen, origin))
    added = [
        "Sent from the underwriting workbench. Everything above the line is the person's "
        "own words.",
        f"Signed in as: {name}, {role}",
        f"Screen: {screen}",
        *([f"Workbench: {origin}"] if origin else []),
        f"Time: {at.astimezone(UTC):%Y-%m-%d %H:%M} UTC",
        f"Screenshots: {len(screenshots)} attached" if screenshots else "Screenshots: none",
        "Replies to this address are not read.",
    ]
    message = EmailMessage(policy=policy.SMTP)
    message["Subject"] = f"Workbench suggestion: {name} ({role}) on {screen}"
    message["Date"] = format_datetime(at.astimezone(UTC))
    # Quoted-printable keeps the words exact through any server: a line over SMTP's 998
    # octets is wrapped and unwrapped again, and spaces at a line's end survive.
    message.set_content(text + "\n-- \n" + "\n".join(added) + "\n", cte="quoted-printable")
    for number, shot in enumerate(screenshots, start=1):
        message.add_attachment(
            shot.data,
            maintype="image",
            subtype=shot.kind.value,
            filename=f"screenshot-{number}.{EXTENSIONS[shot.kind]}",
        )
    return message


def _keep_in_outbox(message: EmailMessage, folder: str, at: datetime) -> None:
    if not folder:
        return
    outbox = Path(folder)
    outbox.mkdir(parents=True, exist_ok=True)
    written = f"{at.astimezone(UTC):%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:8]}.eml"
    (outbox / written).write_bytes(message.as_bytes())


def _by_smtp(message: EmailMessage, settings: Settings) -> Outcome:
    message["From"] = formataddr((SENDER_NAME, settings.suggestion_mail_from))
    message["To"] = settings.suggestion_inbox
    try:
        server = CONNECT(
            settings.suggestion_smtp_host, settings.suggestion_smtp_port, TIMEOUT_SECONDS
        )
    except Exception as error:
        return _failed(UNREACHABLE, error)
    try:
        server.starttls(context=ssl.create_default_context())
        server.login(settings.suggestion_smtp_username, settings.suggestion_smtp_password)
        server.sendmail(
            settings.suggestion_mail_from, [settings.suggestion_inbox], message.as_bytes()
        )
    except Exception as error:
        server.close()
        return _failed(_reason(error), error)
    try:
        server.quit()
    except OSError:
        server.close()
    return Outcome(State.SENT)


def _reason(error: Exception) -> str:
    if isinstance(error, smtplib.SMTPAuthenticationError):
        return SIGN_IN_REFUSED
    if isinstance(error, smtplib.SMTPRecipientsRefused):
        replies = error.recipients.values()
        return DAILY_LIMIT if any(_daily_limit(*reply) for reply in replies) else INBOX_REFUSED
    if isinstance(error, TimeoutError):
        return TIMED_OUT
    if isinstance(error, smtplib.SMTPServerDisconnected):
        # smtplib reports a reply that did not come in time as the connection closing,
        # raised while handling the time-out.
        return TIMED_OUT if isinstance(error.__context__, TimeoutError) else ENDED
    if isinstance(error, smtplib.SMTPResponseException):
        if _daily_limit(error.smtp_code, error.smtp_error):
            return DAILY_LIMIT
        return TOO_LARGE if error.smtp_code == 552 else REFUSED
    return WENT_WRONG


def _daily_limit(code: int, reply: bytes | str) -> bool:
    words = reply.decode(errors="replace") if isinstance(reply, bytes) else reply
    return code == 550 and words.startswith("5.4.5")


def _failed(reason: str, error: Exception) -> Outcome:
    log.warning("suggestion mail not sent: %s (%s)", reason, type(error).__name__)
    return Outcome(State.FAILED, reason)
