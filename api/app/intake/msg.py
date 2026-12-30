"""Read an Outlook message file (.msg) into the shape an .eml is read into.

The file is a compound file (MS-CFB), opened with olefile. What the compound file holds
is laid out as [MS-OXMSG] says, each property is named by its tag in [MS-OXPROPS], and
each property type is as [MS-OXCDATA] section 2.11.1 gives it.
"""

from __future__ import annotations

import codecs
import io
import mimetypes
import re
import struct
from datetime import UTC, datetime, timedelta
from email import policy
from email.message import Message
from email.parser import HeaderParser
from email.utils import format_datetime, getaddresses, parseaddr, parsedate_to_datetime
from typing import Any

import olefile

from app.intake.emails import (
    ATTACHED_EMAIL_DEPTH,
    SIMULATED_HEADER,
    Attachment,
    NotAnEmail,
    ParsedEmail,
    apply_forward,
    html_to_text,
    message_ids,
)

# [MS-CFB] 2.2: the Header Signature every compound file starts with.
COMPOUND_FILE_SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"

# [MS-OXMSG] 2.4: the property stream every storage holds, a header and then 16-byte
# entries (2.4.2); the header is 32 bytes at the top level (2.4.1.1), 24 in an embedded
# message's storage (2.4.1.2) and 8 in an attachment's or a recipient's (2.4.1.3).
PROPERTY_STREAM = "__properties_version1.0"
ENTRY_SIZE = 16
TOP_LEVEL_HEADER = 32
EMBEDDED_MESSAGE_HEADER = 24
ATTACHMENT_OR_RECIPIENT_HEADER = 8

# [MS-OXMSG] 2.1.3: a variable length value is in the stream named this prefix and the
# property tag in hexadecimal. 2.2.1 and 2.2.2: recipient and attachment storages are
# these prefixes and a number in hexadecimal. 2.2.2.1: an embedded message's properties
# are in this storage under its attachment's storage.
VALUE_STREAM_PREFIX = "__substg1.0_"
RECIPIENT_STORAGE_PREFIX = "__recip_version1.0_#"
ATTACHMENT_STORAGE_PREFIX = "__attach_version1.0_#"
EMBEDDED_MESSAGE_STORAGE = "__substg1.0_3701000D"

# [MS-OXCDATA] 2.11.1: property types.
PTYP_INTEGER32 = 0x0003
PTYP_STRING8 = 0x001E
PTYP_STRING = 0x001F
PTYP_TIME = 0x0040
PTYP_BINARY = 0x0102

# [MS-OXPROPS], the section of each beside it: property ids.
PID_SUBJECT = 0x0037  # 2.1035
PID_CLIENT_SUBMIT_TIME = 0x0039  # 2.636
PID_SENT_REPRESENTING_NAME = 0x0042  # 2.1018
PID_SENT_REPRESENTING_ADDRESS_TYPE = 0x0064  # 2.1014
PID_SENT_REPRESENTING_EMAIL_ADDRESS = 0x0065  # 2.1015
PID_TRANSPORT_MESSAGE_HEADERS = 0x007D  # 2.1052
PID_RECIPIENT_TYPE = 0x0C15  # 2.911
PID_SENDER_NAME = 0x0C1A  # 2.1006
PID_SENDER_ADDRESS_TYPE = 0x0C1E  # 2.1002
PID_SENDER_EMAIL_ADDRESS = 0x0C1F  # 2.1003
PID_MESSAGE_DELIVERY_TIME = 0x0E06  # 2.791
PID_BODY = 0x1000  # 2.618
PID_RTF_COMPRESSED = 0x1009  # 2.943
PID_HTML = 0x1013  # 2.734 as PtypBinary; PidTagBodyHtml, 2.621, as a string
PID_INTERNET_MESSAGE_ID = 0x1035  # 2.749
PID_INTERNET_REFERENCES = 0x1039  # 2.750
PID_IN_REPLY_TO_ID = 0x1042  # 2.743
PID_DISPLAY_NAME = 0x3001  # 2.677
PID_ADDRESS_TYPE = 0x3002  # 2.576
PID_EMAIL_ADDRESS = 0x3003  # 2.682
PID_ATTACH_DATA = 0x3701  # 2.589 PidTagAttachDataBinary
PID_ATTACH_FILENAME = 0x3704  # 2.593
PID_ATTACH_METHOD = 0x3705  # 2.601
PID_ATTACH_LONG_FILENAME = 0x3707  # 2.595
PID_ATTACH_MIME_TAG = 0x370E  # 2.602
PID_SMTP_ADDRESS = 0x39FE  # 2.1022
PID_INTERNET_CODEPAGE = 0x3FDE  # 2.747
PID_MESSAGE_CODEPAGE = 0x3FFD  # 2.790
PID_SENDER_SMTP_ADDRESS = 0x5D01  # 2.1008
PID_SENT_REPRESENTING_SMTP_ADDRESS = 0x5D02  # 2.1020

# [MS-OXCMSG] 2.2.2.9: PidTagAttachMethod.
AF_BY_VALUE = 0x00000001
AF_EMBEDDED_MESSAGE = 0x00000005

# [MS-OXOMSG] 2.2.3.1: PidTagRecipientType of a primary recipient; the high bits are
# flags for a resend.
PRIMARY_RECIPIENT = 0x00000001
RECIPIENT_TYPE_MASK = 0x0FFFFFFF

# The most attachment and recipient storages one message may hold. [MS-OXMSG] 2.2.1 and
# 2.2.2 allow 2,048 of each; real mail holds far fewer, and every storage costs a pass.
MAX_ATTACHMENTS = 500
MAX_RECIPIENTS = 2000

# [MS-OXCDATA] 2.11.1: PtypTime counts 100-nanosecond intervals from this moment.
FILETIME_EPOCH = datetime(1601, 1, 1, tzinfo=UTC)

_CODEPAGES = {65001: "utf-8", 20127: "ascii", 1200: "utf-16-le"} | {
    28590 + n: f"iso8859-{n}" for n in range(1, 16)
}
_INTERNET_ADDRESS = re.compile(r"[^@\s/<>]+@[^@\s<>]+\.[^@\s<>]+")


def is_compound_file(data: bytes) -> bool:
    return data[:8] == COMPOUND_FILE_SIGNATURE


def _codec(codepage: int | None) -> str:
    """The Python codec for a Windows code page. A file that names none is read as
    UTF-8, so a character it cannot hold shows as replaced, never as another letter."""
    if codepage is None:
        return "utf-8"
    name = _CODEPAGES.get(codepage, f"cp{codepage}")
    try:
        codecs.lookup(name)
    except LookupError:
        return "utf-8"
    return name


class _Budget:
    """The bytes the values read from one file come to. A well-formed file holds each
    value once, so its values come to less than the file's own length; a crafted one
    can point many streams at one stretch of sectors, and is refused before a stream
    would take it past that length."""

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.taken = 0

    def take(self, size: int) -> None:
        if size > self.limit - self.taken:
            raise NotAnEmail(
                "This Outlook message file cannot be read: its values come to more than"
                " the file holds"
            )
        self.taken += size


class _Storage:
    """One object of the file: the message, an embedded message, an attachment or a
    recipient, with the fixed length values of its property stream by tag.

    A stream is read through its own directory entry (olefile's `_open`, which its
    `openstream` calls once it has walked the path from the root): walking from the
    root for every value would cost as much again for each storage beside it."""

    def __init__(
        self, ole: Any, entry: Any, header: int, codepage: int | None, budget: _Budget
    ) -> None:
        self._ole = ole
        self._kids: dict[str, Any] = entry.kids_dict
        self._budget = budget
        self._read_already: dict[str, bytes | None] = {}
        self.values: dict[int, bytes] = {}
        self.has_properties = PROPERTY_STREAM.lower() in self._kids
        if self.has_properties:
            data = self._read(PROPERTY_STREAM) or b""
            for offset in range(header, len(data) - ENTRY_SIZE + 1, ENTRY_SIZE):
                tag, _flags, value = struct.unpack_from("<II8s", data, offset)
                self.values[tag] = value
        self.codepage = self.integer(PID_MESSAGE_CODEPAGE) or codepage

    def has_stream(self, name: str) -> bool:
        kid = self._kids.get(name.lower())
        return kid is not None and kid.entry_type == olefile.STGTY_STREAM

    def _read(self, name: str) -> bytes | None:
        key = name.lower()
        if key in self._read_already:
            return self._read_already[key]
        kid = self._kids.get(key)
        data = None
        if kid is not None and kid.entry_type == olefile.STGTY_STREAM:
            self._budget.take(int(kid.size))
            data = bytes(self._ole._open(kid.isectStart, kid.size).read())
        self._read_already[key] = data
        return data

    def storage(self, name: str, header: int) -> _Storage | None:
        kid = self._kids.get(name.lower())
        if kid is None or kid.entry_type != olefile.STGTY_STORAGE:
            return None
        return _Storage(self._ole, kid, header, self.codepage, self._budget)

    def storages(self, prefix: str, most: int, what: str) -> list[_Storage]:
        names = sorted(
            str(kid.name)
            for key, kid in self._kids.items()
            if key.startswith(prefix.lower()) and kid.entry_type == olefile.STGTY_STORAGE
        )
        if len(names) > most:
            raise NotAnEmail(
                f"This Outlook message file cannot be read: a message in it has more than"
                f" {most} {what}"
            )
        found = (self.storage(name, ATTACHMENT_OR_RECIPIENT_HEADER) for name in names)
        return [storage for storage in found if storage is not None]

    def binary(self, pid: int) -> bytes | None:
        return self._read(f"{VALUE_STREAM_PREFIX}{pid:04X}{PTYP_BINARY:04X}")

    def string(self, pid: int) -> str | None:
        """A string property, held as UTF-16LE (PtypString) in a Unicode file and in the
        message's code page (PtypString8) otherwise ([MS-OXMSG] 2.1.3; PidTagMessageCodepage,
        [MS-OXPROPS] 2.790)."""
        data = self._read(f"{VALUE_STREAM_PREFIX}{pid:04X}{PTYP_STRING:04X}")
        if data is not None:
            text = data.decode("utf-16-le", errors="replace")
        else:
            data = self._read(f"{VALUE_STREAM_PREFIX}{pid:04X}{PTYP_STRING8:04X}")
            if data is None:
                return None
            text = data.decode(_codec(self.codepage), errors="replace")
        return text.rstrip("\x00").strip() or None

    def integer(self, pid: int) -> int | None:
        value = self.values.get(pid << 16 | PTYP_INTEGER32)
        return None if value is None else int(struct.unpack_from("<I", value)[0])

    def time(self, pid: int) -> datetime | None:
        value = self.values.get(pid << 16 | PTYP_TIME)
        if value is None:
            return None
        intervals = int(struct.unpack_from("<Q", value)[0])
        if intervals == 0:
            return None
        try:
            return FILETIME_EPOCH + timedelta(microseconds=intervals // 10)
        except OverflowError:
            return None


def _internet(address: str | None) -> str | None:
    if address and _INTERNET_ADDRESS.fullmatch(address):
        return address.lower()
    return None


def _smtp(storage: _Storage, address_pid: int, type_pid: int) -> str | None:
    """An address property, if it is an internet one. Within one Exchange organisation
    it is often an X.500 address (address type "EX"), which no one can write to."""
    address_type = storage.string(type_pid)
    if address_type is not None and address_type.upper() != "SMTP":
        return None
    return _internet(storage.string(address_pid))


def _sender(storage: _Storage, headers: Message) -> tuple[str, str | None]:
    """The address and name of the From of the email, as `parse_eml` reads From. MAPI
    holds From as the "sent representing" properties and the mailbox that sent it, the
    Sender header, as the "sender" ones ([MS-OXCMAIL] 2.1.3.1.3 and 2.1.3.1.4): they
    name the same person unless one sent on behalf of the other. When the file holds
    no internet address the address is left empty, never made up."""
    header_name, header_address = parseaddr(str(headers.get("From", "")))
    name = (
        header_name
        or storage.string(PID_SENT_REPRESENTING_NAME)
        or storage.string(PID_SENDER_NAME)
        or None
    )
    candidates = (
        _internet(header_address),
        _internet(storage.string(PID_SENT_REPRESENTING_SMTP_ADDRESS)),
        _smtp(storage, PID_SENT_REPRESENTING_EMAIL_ADDRESS, PID_SENT_REPRESENTING_ADDRESS_TYPE),
        _internet(storage.string(PID_SENDER_SMTP_ADDRESS)),
        _smtp(storage, PID_SENDER_EMAIL_ADDRESS, PID_SENDER_ADDRESS_TYPE),
    )
    return next((c for c in candidates if c), ""), name


def _recipient(recipients: list[_Storage], headers: Message) -> str | None:
    """The first To address, as `parse_eml` reads it: from the transport headers, else
    the first primary recipient that holds an internet address."""
    for _name, address in getaddresses([str(headers.get("To", ""))]):
        if found := _internet(address):
            return found
    for recipient in recipients:
        kind = recipient.integer(PID_RECIPIENT_TYPE)
        if kind is None or kind & RECIPIENT_TYPE_MASK != PRIMARY_RECIPIENT:
            continue
        found = _internet(recipient.string(PID_SMTP_ADDRESS)) or _smtp(
            recipient, PID_EMAIL_ADDRESS, PID_ADDRESS_TYPE
        )
        if found:
            return found
    return None


def _date(storage: _Storage, headers: Message) -> datetime | None:
    """When the email was sent: the client's submit time, else the transport headers'
    Date, else when it was delivered. None when the file gives none of them."""
    submitted = storage.time(PID_CLIENT_SUBMIT_TIME)
    if submitted is not None:
        return submitted
    try:
        dated = parsedate_to_datetime(str(headers["Date"]))
        return dated if dated.tzinfo else dated.replace(tzinfo=UTC)
    except (TypeError, ValueError):
        return storage.time(PID_MESSAGE_DELIVERY_TIME)


def _text(storage: _Storage, name: str, notes: list[str]) -> str:
    """The plain body, else the HTML body reduced to text. A string body is in the
    message's code page; only the HTML body, held as bytes, is in the internet code page
    (PidTagInternetCodepage, [MS-OXPROPS] 2.747). A body held only as compressed rich
    text is not decoded here, and a note says so."""
    plain = storage.string(PID_BODY)
    if plain:
        return plain
    html = storage.binary(PID_HTML)
    if html is not None:
        codepage = storage.integer(PID_INTERNET_CODEPAGE) or storage.codepage
        return html_to_text(html.decode(_codec(codepage), errors="replace"))
    html_string = storage.string(PID_HTML)
    if html_string:
        return html_to_text(html_string)
    if storage.has_stream(f"{VALUE_STREAM_PREFIX}{PID_RTF_COMPRESSED:04X}{PTYP_BINARY:04X}"):
        notes.append(f"{name}'s text is held only as rich text and was not read")
    return ""


def _first_id(storage: _Storage, pid: int, headers: Message, header: str) -> str | None:
    found = message_ids(storage.string(pid) or str(headers.get(header, "")))
    return found[0] if found else None


def _embedded_text(name: str, inner: ParsedEmail) -> str:
    sender = inner.sender_name or ""
    if inner.sender:
        sender = f"{sender} <{inner.sender}>" if sender else inner.sender
    lines = [
        f"----- Attached Outlook message: {name} -----",
        f"From: {sender or 'unknown'}",
        f"Date: {format_datetime(inner.received_at) if inner.dated else 'unknown'}",
        f"Subject: {inner.subject}",
        "",
        inner.body,
    ]
    return "\n".join(lines).strip()


def _message(storage: _Storage, level: int, name: str) -> ParsedEmail:
    """One message of the file, `name` being what a person knows it by. An Outlook
    message attached inside it is held as a storage, not a file of its own, so it cannot
    be passed on as a file without being rewritten: its attachments are taken as this
    message's, and who sent it, when, its subject and its text are added to this
    message's text, to the depth emails inside emails are opened. What is not taken is
    said in `notes`, for a person."""
    recipients = storage.storages(RECIPIENT_STORAGE_PREFIX, MAX_RECIPIENTS, "recipients")
    attached_storages = storage.storages(ATTACHMENT_STORAGE_PREFIX, MAX_ATTACHMENTS, "attachments")
    raw_headers = storage.string(PID_TRANSPORT_MESSAGE_HEADERS) or ""
    headers = HeaderParser(policy=policy.default).parsestr(raw_headers)
    sender, sender_name = _sender(storage, headers)
    sent = _date(storage, headers)
    notes: list[str] = []
    texts = [_text(storage, name, notes)]
    attachments: list[Attachment] = []
    for index, attached in enumerate(attached_storages, start=1):
        attachment_name = (
            attached.string(PID_ATTACH_LONG_FILENAME)
            or attached.string(PID_ATTACH_FILENAME)
            or attached.string(PID_DISPLAY_NAME)
            or f"attachment-{index}"
        )
        method = attached.integer(PID_ATTACH_METHOD)
        embedded = attached.storage(EMBEDDED_MESSAGE_STORAGE, EMBEDDED_MESSAGE_HEADER)
        if method == AF_EMBEDDED_MESSAGE or embedded is not None:
            if embedded is None or not embedded.has_properties:
                notes.append(
                    f"{attachment_name} in {name} could not be opened: the message is not"
                    " in the file"
                )
            elif level >= ATTACHED_EMAIL_DEPTH:
                notes.append(
                    f"{attachment_name} in {name} was not opened: it sits more than three"
                    " emails deep"
                )
            else:
                inner = _message(embedded, level + 1, attachment_name)
                attachments.extend(inner.attachments)
                notes.extend(inner.notes)
                texts.append(_embedded_text(attachment_name, inner))
            continue
        data = attached.binary(PID_ATTACH_DATA)
        if data is None or method not in (None, AF_BY_VALUE):
            notes.append(
                f"{attachment_name} in {name} is not held in the file, so it was not taken: "
                "ask the sender to attach it"
            )
            continue
        content_type = (
            attached.string(PID_ATTACH_MIME_TAG)
            or mimetypes.guess_type(attachment_name)[0]
            or "application/octet-stream"
        )
        attachments.append(
            Attachment(filename=attachment_name, content_type=content_type, data=data)
        )
    in_reply_to = _first_id(storage, PID_IN_REPLY_TO_ID, headers, "In-Reply-To")
    references = message_ids(
        storage.string(PID_INTERNET_REFERENCES) or str(headers.get("References", ""))
    )
    return ParsedEmail(
        message_id=_first_id(storage, PID_INTERNET_MESSAGE_ID, headers, "Message-ID"),
        in_reply_to=in_reply_to,
        references=references,
        sender=sender,
        sender_name=sender_name,
        recipient=_recipient(recipients, headers),
        subject=storage.string(PID_SUBJECT) or str(headers.get("Subject", "")).strip(),
        body="\n\n".join(t for t in texts if t).strip(),
        received_at=sent or datetime.now(UTC),
        attachments=attachments,
        simulated=str(headers.get(SIMULATED_HEADER, "")).strip().lower() == "yes",
        dated=sent is not None,
        notes=notes,
    )


def parse_msg(raw: bytes, name: str = "The Outlook message") -> ParsedEmail:
    """An Outlook message file read as an email; `name`, the file's name, words its
    notes. Raises NotAnEmail for bytes that are not one, or are one that is damaged: a
    stream cut short is refused rather than read as far as it goes, so no attachment is
    taken in part, and a file whose values would come to more than it holds is refused
    (`_Budget`)."""
    if not is_compound_file(raw):
        raise NotAnEmail("This file is not an Outlook message file")
    try:
        with olefile.OleFileIO(io.BytesIO(raw), raise_defects=olefile.DEFECT_INCORRECT) as ole:
            root = _Storage(ole, ole.root, TOP_LEVEL_HEADER, None, _Budget(len(raw)))
            if not root.has_properties:
                raise NotAnEmail("This compound file is not an Outlook message")
            parsed = _message(root, 1, name)
    except NotAnEmail:
        raise
    except (OSError, ValueError, struct.error, IndexError, EOFError) as exc:
        raise NotAnEmail(f"This Outlook message file cannot be read: {exc}") from exc
    return apply_forward(parsed)
