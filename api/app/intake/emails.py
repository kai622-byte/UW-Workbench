"""Read an .eml file: headers, body and attachments, exactly as sent."""

from __future__ import annotations

import email
import hashlib
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email import policy
from email.message import EmailMessage
from email.utils import getaddresses, parseaddr, parsedate_to_datetime
from html import unescape


@dataclass
class Attachment:
    filename: str
    content_type: str
    data: bytes

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.data).hexdigest()


@dataclass
class ParsedEmail:
    message_id: str | None
    in_reply_to: str | None
    references: list[str]
    sender: str
    sender_name: str | None
    recipient: str | None
    subject: str
    body: str
    received_at: datetime
    attachments: list[Attachment] = field(default_factory=list)


class NotAnEmail(ValueError):
    """The file has none of the headers an email must have."""


def _ids(header: str | None) -> list[str]:
    return re.findall(r"<[^<>\s]+>", header or "")


def _body(message: EmailMessage) -> str:
    part = message.get_body(preferencelist=("plain", "html"))
    if part is None:
        return ""
    text = part.get_content()
    if not isinstance(text, str):
        return ""
    if part.get_content_subtype() == "html":
        text = unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?i)<br\s*/?>|</p>", "\n", text)))
    return text.strip()


def parse_eml(raw: bytes) -> ParsedEmail:
    message = email.message_from_bytes(raw, policy=policy.default)
    assert isinstance(message, EmailMessage)
    sender_name, sender = parseaddr(str(message.get("From", "")))
    if not sender or not (message.get("Subject") or message.get("Date") or message.get("To")):
        raise NotAnEmail("This file is not an email: it has no sender")
    recipients = getaddresses([str(message.get("To", ""))])
    try:
        received_at = parsedate_to_datetime(str(message["Date"]))
        if received_at.tzinfo is None:
            received_at = received_at.replace(tzinfo=UTC)
    except (TypeError, ValueError):
        received_at = datetime.now(UTC)

    attachments = []
    for index, part in enumerate(message.iter_attachments(), start=1):
        content = part.get_content()
        if isinstance(content, EmailMessage):
            data = content.as_bytes()
        elif isinstance(content, str):
            data = content.encode(part.get_content_charset() or "utf-8", errors="replace")
        else:
            data = bytes(content)
        attachments.append(
            Attachment(
                filename=part.get_filename() or f"attachment-{index}",
                content_type=part.get_content_type(),
                data=data,
            )
        )
    message_ids = _ids(str(message.get("Message-ID", "")))
    reply_ids = _ids(str(message.get("In-Reply-To", "")))
    return ParsedEmail(
        message_id=message_ids[0] if message_ids else None,
        in_reply_to=reply_ids[0] if reply_ids else None,
        references=_ids(str(message.get("References", ""))),
        sender=sender.lower(),
        sender_name=sender_name or None,
        recipient=recipients[0][1].lower() if recipients and recipients[0][1] else None,
        subject=str(message.get("Subject", "")).strip(),
        body=_body(message),
        received_at=received_at,
        attachments=attachments,
    )
