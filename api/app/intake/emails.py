"""Read an .eml file: headers, body and attachments, exactly as sent."""

from __future__ import annotations

import email
import hashlib
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email import policy
from email.message import EmailMessage, MIMEPart
from email.utils import getaddresses, parseaddr, parsedate_to_datetime
from html import unescape
from typing import Any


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
    # Set when someone forwarded the email to the mailbox: sender and subject are then
    # the original's, read from inside the forward, and this is who forwarded it.
    forwarded_by: str | None = None
    # The email carries `SIMULATED_HEADER: yes`: a demonstration case that names a real
    # business (depth contract A20). Any other value is not yes.
    simulated: bool = False
    # False when the email has no Date header that can be read: `received_at` is then the
    # time it was read, not a date the email gives.
    dated: bool = True
    # What the file holds that was not read, in plain words for a person: an Outlook
    # message file's attachment held by reference, one too deep, a body in rich text.
    notes: list[str] = field(default_factory=list)


# Written by the renderer of the real-business cases into each of their emails, and by
# nothing else (`uw_synth.documents.package.SIMULATED_HEADER`).
SIMULATED_HEADER = "X-Workbench-Simulated"

# How deep attached emails are opened: an email attached to an attached email, and so on.
ATTACHED_EMAIL_DEPTH = 3


class NotAnEmail(ValueError):
    """The file has none of the headers an email must have."""


def message_ids(header: str | None) -> list[str]:
    return re.findall(r"<[^<>\s]+>", header or "")


def _content(part: MIMEPart) -> Any:
    """The part's content, or its raw bytes when the charset or encoding it declares
    cannot be read (an unknown charset raises LookupError). A sender can write anything
    there, and one bad part must not stop the whole email being taken in."""
    try:
        return part.get_content()
    except (LookupError, ValueError):
        payload = part.get_payload(decode=True)
        return payload if isinstance(payload, bytes) else b""


def _body(message: EmailMessage) -> str:
    part = message.get_body(preferencelist=("plain", "html"))
    if part is None:
        return ""
    text = _content(part)
    if isinstance(text, bytes):
        text = text.decode("utf-8", errors="replace")
    if not isinstance(text, str):
        return ""
    if part.get_content_subtype() == "html":
        return html_to_text(text)
    return text.strip()


def html_to_text(html: str) -> str:
    # Block-level tags end a line, so header lines a client writes above a forward
    # ("From: …", "Sent: …") stay on lines of their own.
    text = re.sub(r"(?i)<br\s*/?>|</(?:p|div|tr|li|h\d)>|<hr[^>]*>", "\n", html)
    return unescape(re.sub(r"<[^>]+>", " ", text)).strip()


_FORWARD_SUBJECT = re.compile(r"^\s*(?:fwd?|fw)\s*:\s*", re.IGNORECASE)
_FORWARD_MARKER = re.compile(
    r"^\s*(?:-{2,}\s*(?:Original Message|Forwarded message)\s*-{2,}|Begin forwarded message:"
    r"|_{10,})\s*$",
    re.IGNORECASE | re.MULTILINE,
)
# Words only a forward writes. Replies also quote earlier mail under a line of
# underscores or "Original Message", so those count only when the subject says FW.
_FORWARD_WORDS = re.compile(
    r"^\s*(?:-{2,}\s*Forwarded message\s*-{2,}|Begin forwarded message:)\s*$",
    re.IGNORECASE | re.MULTILINE,
)
_HEADER_LINE = re.compile(r"^\s*\*?(From|Sent|Date|To|Cc|Subject)\*?:\s*(.*)$", re.IGNORECASE)
_ADDRESS = re.compile(r"[\w.+'-]+@[\w-]+(?:\.[\w-]+)+")


def _strip_forward_prefix(subject: str) -> str:
    while _FORWARD_SUBJECT.match(subject):
        subject = _FORWARD_SUBJECT.sub("", subject, count=1)
    return subject.strip()


def _forwarded_headers(body: str) -> dict[str, str] | None:
    """The first block of From:/Subject: lines that an email client writes above a
    forwarded message, or None. Looked for only after a forward marker, or at the top
    of a message whose subject says it is forwarded."""
    marker = _FORWARD_MARKER.search(body)
    lines = body[marker.end() :].splitlines() if marker else body.splitlines()
    headers: dict[str, str] = {}
    for line in lines[:40]:
        found = _HEADER_LINE.match(line)
        if found:
            name = found.group(1).lower()
            headers.setdefault("date" if name == "sent" else name, found.group(2).strip())
        elif headers and line.strip():
            break  # the header block has ended
    if "from" in headers and _ADDRESS.search(headers["from"]):
        return headers
    return None


def apply_forward(parsed: ParsedEmail) -> ParsedEmail:
    """If the email is a forward, take the sender and subject from the original."""
    looks_forwarded = bool(_FORWARD_SUBJECT.match(parsed.subject))
    # Forwarded as an attachment: the original travels whole, with its own headers.
    inner = [a for a in parsed.attachments if a.content_type == "message/rfc822"]
    if looks_forwarded and len(inner) == 1:
        original = parse_eml(inner[0].data)
        original.forwarded_by = parsed.sender
        original.received_at = parsed.received_at
        original.dated = parsed.dated
        original.message_id = parsed.message_id or original.message_id
        original.recipient = parsed.recipient
        original.body = (parsed.body + "\n\n" + original.body).strip()
        original.notes = parsed.notes + original.notes
        original.attachments = [a for a in parsed.attachments if a is not inner[0]] + list(
            original.attachments
        )
        return original
    # Forwarded inline: the client wrote the original's headers into the body.
    if not (looks_forwarded or _FORWARD_WORDS.search(parsed.body)):
        return parsed
    headers = _forwarded_headers(parsed.body)
    if headers is None:
        return parsed
    # Older Outlook writes "From: Name [mailto:name@example.com]".
    written = re.sub(r"\[mailto:([^\]]+)\]", r"<\1>", headers["from"])
    name, address = parseaddr(written)
    if not address or "@" not in address:
        found = _ADDRESS.search(written)
        address = found.group(0) if found else ""
        name = written.replace(address, "").strip(" <>\"'") or name
    if not address or address.lower() == parsed.sender:
        return parsed
    parsed.forwarded_by = parsed.sender
    parsed.sender = address.lower()
    parsed.sender_name = name or None
    parsed.subject = headers.get("subject") or _strip_forward_prefix(parsed.subject)
    # The original's reply headers are lost in an inline forward; the thread is read
    # from the content instead.
    parsed.in_reply_to = None
    parsed.references = []
    return parsed


def parse_eml(raw: bytes) -> ParsedEmail:
    message = email.message_from_bytes(raw, policy=policy.default)
    assert isinstance(message, EmailMessage)
    sender_name, sender = parseaddr(str(message.get("From", "")))
    if not sender or not (message.get("Subject") or message.get("Date") or message.get("To")):
        raise NotAnEmail("This file is not an email: it has no sender")
    recipients = getaddresses([str(message.get("To", ""))])
    dated = True
    try:
        received_at = parsedate_to_datetime(str(message["Date"]))
        if received_at.tzinfo is None:
            received_at = received_at.replace(tzinfo=UTC)
    except (TypeError, ValueError):
        received_at = datetime.now(UTC)
        dated = False

    attachments = []
    for index, part in enumerate(message.iter_attachments(), start=1):
        content = _content(part)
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
    own_ids = message_ids(str(message.get("Message-ID", "")))
    reply_ids = message_ids(str(message.get("In-Reply-To", "")))
    parsed = ParsedEmail(
        message_id=own_ids[0] if own_ids else None,
        in_reply_to=reply_ids[0] if reply_ids else None,
        references=message_ids(str(message.get("References", ""))),
        sender=sender.lower(),
        sender_name=sender_name or None,
        recipient=recipients[0][1].lower() if recipients and recipients[0][1] else None,
        subject=str(message.get("Subject", "")).strip(),
        body=_body(message),
        received_at=received_at,
        attachments=attachments,
        simulated=str(message.get(SIMULATED_HEADER, "")).strip().lower() == "yes",
        dated=dated,
    )
    return apply_forward(parsed)
