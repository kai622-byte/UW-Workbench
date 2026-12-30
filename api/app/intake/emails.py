"""Read an .eml file: headers, body and attachments, exactly as sent."""

from __future__ import annotations

import email
import hashlib
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email import policy
from email.message import EmailMessage, MIMEPart
from email.utils import getaddresses, parseaddr, parsedate_to_datetime
from html import unescape

from app.intake.text import decoded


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
    """The file cannot be read as an email."""


def message_ids(header: str | None) -> list[str]:
    return re.findall(r"<[^<>\s]+>", header or "")


# An estimate: keep screenshots and photographs, leave small signature images out.
PICTURE_BYTES = 20_000
# MIME containers are independent of the limit on opening attached emails.
MIME_DEPTH = 64
PART_UNREAD = (
    "Part of this email could not be read here: open it in your mail program, and if a file "
    "is missing, attach it to a new email and upload that email in Intake"
)
_ADDED_BY_THE_PROGRAM = {
    "application/pkcs7-signature",
    "application/x-pkcs7-signature",
    "application/pgp-signature",
    "message/delivery-status",
    "message/disposition-notification",
    "message/global-delivery-status",
    "message/global-disposition-notification",
    "message/global-headers",
    "text/rfc822-headers",
}


def may_hold_files(data: bytes) -> bool:
    """A TNEF attribute has a level, a tag, a length, its value and a two-byte checksum.
    Only a complete sequence of message-level attributes rules out attachments."""
    if not data.startswith(b"\x78\x9f\x3e\x22") or len(data) <= 6:
        return True
    pos = 6
    while pos < len(data):
        if data[pos] != 1 or pos + 11 > len(data):
            return True
        pos += 11 + int.from_bytes(data[pos + 5 : pos + 9], "little")
    return pos != len(data)


def _data(part: MIMEPart) -> bytes:
    payload = part.get_payload(decode=True)
    if isinstance(payload, bytes):
        return payload
    inner = part.get_payload(0)
    return inner.as_bytes() if isinstance(inner, EmailMessage) else b""


def _text(part: MIMEPart) -> str:
    return decoded(_data(part), part.get_content_charset())


def _beside_the_body(
    part: MIMEPart,
    notes: list[str],
    related: bool = False,
    depth: int = 0,
    alternative: MIMEPart | None = None,
) -> Iterator[tuple[MIMEPart, bool, bool]]:
    """Yield each leaf, whether it is a related part, and whether it contributes text.
    Even a version of the text we pass over can carry files of its own."""
    if depth > MIME_DEPTH:
        if PART_UNREAD not in notes:
            notes.append(PART_UNREAD)
        return
    kind = part.get_content_type()
    if kind in _ADDED_BY_THE_PROGRAM:
        return
    if part.get_content_maintype() == "multipart" and part.is_multipart():
        if kind == "multipart/alternative" and alternative is None:
            alternative = part.get_body(("plain",))
            if alternative is None or not _text(alternative).strip():
                alternative = part.get_body(("html",))
        for child in part.iter_parts():
            yield from _beside_the_body(
                child, notes, related or kind == "multipart/related", depth + 1, alternative
            )
    elif kind in ("text/plain", "text/html") and not (part.is_attachment() or part.get_filename()):
        yield part, related, alternative is None or part is alternative
    else:
        yield part, related, False


def _shown_in_the_text(part: MIMEPart, related: bool, cids: set[str]) -> bool:
    cid = str(part.get("Content-ID", "")).strip("<>").lower()
    return (
        part.get_content_maintype() == "image"
        and not part.is_attachment()
        and (related or cid in cids)
    )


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
        try:
            original = parse_eml(inner[0].data)
        except NotAnEmail:
            return parsed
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
    try:
        return _parse_eml(raw)
    except RecursionError:
        raise NotAnEmail(
            "This email cannot be read here: it holds too many emails or parts inside one another"
        ) from None


class _PlainHeader(str):
    # EmailMessage.is_attachment reads this attribute even on an unreadable header.
    @property
    def content_disposition(self) -> str:
        return self.partition(";")[0].strip().lower()


def _header(name: str, value: str) -> str:
    """Use the older reader for just the header the structured reader could not read."""
    try:
        header: str = policy.default.header_factory(name, value)
        return header
    except (LookupError, UnicodeError):
        return _PlainHeader(policy.compat32.header_fetch_parse(name, value))


def _parse_eml(raw: bytes) -> ParsedEmail:
    style = policy.default.clone(
        linesep="\r\n" if b"\r\n" in raw else "\n", refold_source="none", header_factory=_header
    )
    message = email.message_from_bytes(raw, policy=style)
    assert isinstance(message, EmailMessage)
    written = message.get("From", "")
    sender_name, sender = parseaddr(str(written), strict=not isinstance(written, _PlainHeader))
    if not sender or not (message.get("Subject") or message.get("Date") or message.get("To")):
        raise NotAnEmail("This file is not an email: it has no sender")
    to = message.get("To", "")
    recipients = getaddresses([str(to)], strict=not isinstance(to, _PlainHeader))
    dated = True
    try:
        received_at = parsedate_to_datetime(str(message["Date"]))
        if received_at.tzinfo is None:
            received_at = received_at.replace(tzinfo=UTC)
        received_at = received_at.astimezone(UTC)
        if not 1970 <= received_at.year <= 9998:
            raise ValueError
    except (TypeError, ValueError, OverflowError):
        received_at = datetime.now(UTC)
        dated = False

    notes: list[str] = []
    parts = list(_beside_the_body(message, notes))
    cids = {
        cid.lower()
        for p, _, _ in parts
        if p.get_content_type() == "text/html"
        for cid in re.findall(r"""(?i)cid:([^"'<>\s]+)""", _text(p))
    }
    invitation = any((p.get_filename() or "").lower().endswith(".ics") for p, _, _ in parts)
    words: list[str] = []
    attachments: list[Attachment] = []
    for part, related, body in parts:
        kind, name = part.get_content_type(), part.get_filename()
        if body:
            content = _text(part)
            words.append(html_to_text(content) if kind == "text/html" else content.strip())
            continue
        if kind in ("text/plain", "text/html") and not (name or part.is_attachment()):
            continue
        if kind == "text/calendar" and not name:
            if invitation:
                continue
            name = "invite.ics"
        data = _data(part)
        if (not data and not name) or (
            len(data) < PICTURE_BYTES and _shown_in_the_text(part, related, cids)
        ):
            continue
        attachments.append(Attachment(name or f"attachment-{len(attachments) + 1}", kind, data))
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
        body="\n\n".join(dict.fromkeys(filter(None, words))),
        notes=notes,
        received_at=received_at,
        attachments=attachments,
        simulated=str(message.get(SIMULATED_HEADER, "")).strip().lower() == "yes",
        dated=dated,
    )
    return apply_forward(parsed)
