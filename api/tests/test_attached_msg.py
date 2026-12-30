"""An internal referral carrying the broker's email as an Outlook message file (.msg).

A colleague who refers a broker's email on from desktop Outlook attaches it as a .msg.
The broker's own attachments are taken out of it as documents of the referral, as they
are from an attached .eml.

No file written by Outlook is read here. The .msg files are written by the small writer
below, from the published format documents, apart from the reader in `app.intake.msg`.
The reader opens the container through olefile, so the container layer this writer
gives is checked by a library written by others; the property layer is checked only
against this writer's reading of the same documents, whose sections are named beside
each value in both places.
"""

from __future__ import annotations

import struct
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from email.utils import format_datetime
from typing import Any

import olefile
import pytest
from app import storage
from app.enums import DocumentType, EmailKind, EmailSource, Stage
from app.intake import msg, pipeline
from app.intake.emails import SIMULATED_HEADER, NotAnEmail, ParsedEmail, parse_eml
from app.intake.msg import MAX_ATTACHMENTS, MAX_RECIPIENTS, parse_msg
from app.models import (
    ActivityEvent,
    Broker,
    Document,
    InboundEmail,
    Producer,
    Submission,
    User,
)
from app.seed import EMAIL_DOMAIN
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from uw_evals.answer_key_model import AnswerKeyModel
from uw_evals.dataset import SampleInbox as Inbox

# -- a writer of compound files ([MS-CFB]) --------------------------------------------

SECTOR = 512  # 2.2: a version 3 file, Sector Shift 0x0009
MINI_SECTOR = 64  # 2.2: Mini Sector Shift 0x0006
MINI_STREAM_CUTOFF = 4096  # 2.2: Mini Stream Cutoff Size
FREESECT = 0xFFFFFFFF  # 2.1
ENDOFCHAIN = 0xFFFFFFFE  # 2.1
FATSECT = 0xFFFFFFFD  # 2.1
NOSTREAM = 0xFFFFFFFF  # 2.6.1
STORAGE_OBJECT, STREAM_OBJECT, ROOT_STORAGE_OBJECT = 1, 2, 5  # 2.6.1 Object Type
BLACK = 1  # 2.6.1 Color Flag; 2.6.4 allows every node black
SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # 2.2 Header Signature

Tree = dict[str, Any]  # a storage: a name to the bytes of a stream or a storage of its own


@dataclass(frozen=True)
class Shared:
    """A stream whose directory entry points into another stream's chain of sectors,
    `sector` sectors in, as no well-formed file does: what a crafted file can do to have
    one stretch of bytes read many times. `target` is the other stream's path."""

    target: tuple[str, ...]
    sector: int
    size: int

    def __len__(self) -> int:
        return self.size


def _sibling_order(name: str) -> tuple[int, str]:
    """2.6.4: a shorter name is less; names of one length compare uppercased."""
    return len(name), name.upper()


def _chain(start: int, count: int) -> list[int]:
    return [start + i + 1 for i in range(count - 1)] + [ENDOFCHAIN] if count else []


def compound_file(tree: Tree) -> bytes:
    """A version 3 compound file holding `tree`, laid out as FAT sectors, directory,
    mini FAT, mini stream, then each stream of the cutoff size or more (2.2 to 2.6)."""
    entries: list[dict[str, Any]] = [{"name": "Root Entry", "type": ROOT_STORAGE_OBJECT}]

    by_path: dict[tuple[str, ...], dict[str, Any]] = {}

    def add(storage_tree: Tree, parent: dict[str, Any], path: tuple[str, ...]) -> None:
        ids = []
        for name in sorted(storage_tree, key=_sibling_order):
            value = storage_tree[name]
            entry: dict[str, Any] = {"name": name}
            entries.append(entry)
            ids.append(len(entries) - 1)
            by_path[(*path, name)] = entry
            if isinstance(value, dict):
                entry["type"] = STORAGE_OBJECT
                add(value, entry, (*path, name))
            elif isinstance(value, Shared):
                entry["type"], entry["shared"] = STREAM_OBJECT, value
            else:
                entry["type"], entry["data"] = STREAM_OBJECT, bytes(value)
        parent["child"] = _tree_of(ids, entries)

    add(tree, entries[0], ())

    mini = bytearray()
    mini_fat: list[int] = []
    big: list[dict[str, Any]] = []
    for entry in entries:
        data = entry.get("data")
        if data is None:
            continue
        if not data:
            entry["start"] = ENDOFCHAIN
        elif len(data) < MINI_STREAM_CUTOFF:
            count = -(-len(data) // MINI_SECTOR)
            entry["start"] = len(mini_fat)
            mini_fat += _chain(len(mini_fat), count)
            mini += data.ljust(count * MINI_SECTOR, b"\x00")
        else:
            big.append(entry)

    per_sector = SECTOR // 4
    directory_sectors = -(-len(entries) // (SECTOR // 128))
    mini_fat_sectors = -(-len(mini_fat) // per_sector)
    mini_sectors = -(-len(mini) // SECTOR)
    big_sectors = [-(-len(e["data"]) // SECTOR) for e in big]
    others = directory_sectors + mini_fat_sectors + mini_sectors + sum(big_sectors)
    fat_sectors = 1
    while fat_sectors * per_sector < fat_sectors + others:
        fat_sectors += 1
    assert fat_sectors <= 109, "the writer keeps every FAT sector in the header's DIFAT"

    fat = [FATSECT] * fat_sectors
    first_directory = len(fat)
    fat += _chain(first_directory, directory_sectors)
    first_mini_fat = len(fat) if mini_fat_sectors else ENDOFCHAIN
    fat += _chain(len(fat), mini_fat_sectors)
    first_mini = len(fat) if mini_sectors else ENDOFCHAIN
    fat += _chain(len(fat), mini_sectors)
    for entry, count in zip(big, big_sectors, strict=True):
        entry["start"] = len(fat)
        fat += _chain(len(fat), count)
    entries[0]["start"], entries[0]["size"] = first_mini, len(mini)
    for entry in entries:
        if shared := entry.get("shared"):
            entry["start"] = by_path[shared.target]["start"] + shared.sector
            entry["size"] = shared.size

    def directory_entry(entry: dict[str, Any] | None) -> bytes:
        if entry is None:  # 2.6.3: an unused entry
            return struct.pack(
                "<64sHBBIII16sIQQIQ", b"", 0, 0, 0, *[NOSTREAM] * 3, b"", 0, 0, 0, 0, 0
            )
        name = (entry["name"] + "\x00").encode("utf-16-le")
        return struct.pack(
            "<64sHBBIII16sIQQIQ",
            name,
            len(name),
            entry["type"],
            BLACK,
            entry.get("left", NOSTREAM),
            entry.get("right", NOSTREAM),
            entry.get("child", NOSTREAM),
            b"",
            0,
            0,
            0,
            entry.get("start", 0) if entry["type"] != STORAGE_OBJECT else 0,
            entry.get("size", len(entry.get("data", b""))),
        )

    slots = directory_sectors * (SECTOR // 128)
    directory = b"".join(
        directory_entry(entries[i] if i < len(entries) else None) for i in range(slots)
    )
    difat = [*range(fat_sectors)] + [FREESECT] * (109 - fat_sectors)
    header = struct.pack(
        "<8s16sHHHHH6sIIIIIIIII109I",
        SIGNATURE,
        b"",
        0x003E,
        0x0003,
        0xFFFE,
        9,
        6,
        b"",
        0,
        fat_sectors,
        first_directory,
        0,
        MINI_STREAM_CUTOFF,
        first_mini_fat,
        mini_fat_sectors,
        ENDOFCHAIN,
        0,
        *difat,
    )

    def sectors(data: bytes, count: int) -> bytes:
        return data.ljust(count * SECTOR, b"\x00")

    def table(values: list[int], count: int) -> bytes:
        padded = values + [FREESECT] * (count * per_sector - len(values))
        return struct.pack(f"<{len(padded)}I", *padded)

    return b"".join(
        [
            header,
            table(fat, fat_sectors),
            directory,
            table(mini_fat, mini_fat_sectors),
            sectors(bytes(mini), mini_sectors),
            *(sectors(e["data"], n) for e, n in zip(big, big_sectors, strict=True)),
        ]
    )


def _tree_of(ids: list[int], entries: list[dict[str, Any]]) -> int:
    """A binary search tree of sibling entries, already in sibling order (2.6.4)."""
    if not ids:
        return NOSTREAM
    middle = len(ids) // 2
    node = entries[ids[middle]]
    node["left"] = _tree_of(ids[:middle], entries)
    node["right"] = _tree_of(ids[middle + 1 :], entries)
    return ids[middle]


# -- what an Outlook message file holds ([MS-OXMSG], [MS-OXPROPS], [MS-OXCDATA]) ------

PTYP_INTEGER32, PTYP_STRING8, PTYP_STRING = 0x0003, 0x001E, 0x001F  # [MS-OXCDATA] 2.11.1
PTYP_TIME, PTYP_BINARY, PTYP_OBJECT = 0x0040, 0x0102, 0x000D  # [MS-OXCDATA] 2.11.1
READABLE_WRITABLE = 0x00000006  # [MS-OXMSG] 2.4.2.1 PROPATTR_READABLE | PROPATTR_WRITABLE
STORE_UNICODE_OK = 0x00040000  # [MS-OXMSG] 2.1.1.1
ATTACH_BY_VALUE, ATTACH_BY_REFERENCE, ATTACH_EMBEDDED_MSG = 1, 2, 5  # [MS-OXCMSG] 2.2.2.9
ATTACH_LONG_PATHNAME = 0x370D  # [MS-OXPROPS] 2.596
PRIMARY_RECIPIENT = 1  # [MS-OXOMSG] 2.2.3.1

# [MS-OXPROPS], the section of each beside it.
MESSAGE_CLASS = 0x001A  # 2.789
SUBJECT = 0x0037  # 2.1035
CLIENT_SUBMIT_TIME = 0x0039  # 2.636
SENT_REPRESENTING_NAME = 0x0042  # 2.1018
SENT_REPRESENTING_ADDRESS_TYPE = 0x0064  # 2.1014
SENT_REPRESENTING_EMAIL_ADDRESS = 0x0065  # 2.1015
TRANSPORT_MESSAGE_HEADERS = 0x007D  # 2.1052
RECIPIENT_TYPE = 0x0C15  # 2.911
SENDER_NAME = 0x0C1A  # 2.1006
SENDER_ADDRESS_TYPE = 0x0C1E  # 2.1002
SENDER_EMAIL_ADDRESS = 0x0C1F  # 2.1003
BODY = 0x1000  # 2.618
RTF_COMPRESSED = 0x1009  # 2.943
HTML = 0x1013  # 2.734
INTERNET_MESSAGE_ID = 0x1035  # 2.749
DISPLAY_NAME = 0x3001  # 2.677
ADDRESS_TYPE = 0x3002  # 2.576
EMAIL_ADDRESS = 0x3003  # 2.682
STORE_SUPPORT_MASK = 0x340D  # 2.1032
ATTACH_DATA = 0x3701  # 2.589 PidTagAttachDataBinary, 2.590 PidTagAttachDataObject
ATTACH_FILENAME = 0x3704  # 2.593
ATTACH_METHOD = 0x3705  # 2.601
ATTACH_LONG_FILENAME = 0x3707  # 2.595
ATTACH_MIME_TAG = 0x370E  # 2.602
SMTP_ADDRESS = 0x39FE  # 2.1022
INTERNET_CODEPAGE = 0x3FDE  # 2.747
MESSAGE_CODEPAGE = 0x3FFD  # 2.790
SENDER_SMTP_ADDRESS = 0x5D01  # 2.1008

Property = tuple[int, int, Any]  # id, type, value


def _filetime(moment: datetime) -> int:
    """[MS-OXCDATA] 2.11.1 PtypTime: 100-nanosecond intervals since 1 January 1601."""
    return (moment - datetime(1601, 1, 1, tzinfo=UTC)) // timedelta(microseconds=1) * 10


def _object(properties: list[Property], header: bytes, codepage: int = 1252) -> Tree:
    """A storage holding `properties`: its property stream, the header then a 16-byte
    entry for each (MS-OXMSG 2.4, 2.4.2.1, 2.4.2.2), and a stream for each variable
    length value, named by its tag (2.1.3)."""
    entries = [header]
    tree: Tree = {}
    for pid, ptype, value in properties:
        tag = pid << 16 | ptype
        if ptype == PTYP_INTEGER32:
            fixed = struct.pack("<I4x", value)
        elif ptype == PTYP_TIME:
            fixed = struct.pack("<Q", _filetime(value))
        else:
            if ptype == PTYP_STRING:
                data = value.encode("utf-16-le")
                size = len(data) + 2  # 2.4.2.2: the stream holds no terminating null
            elif ptype == PTYP_STRING8:
                data = value.encode(f"cp{codepage}")
                size = len(data) + 1
            else:
                data = value
                size = len(data)
            tree[f"__substg1.0_{tag:08X}"] = data
            fixed = struct.pack("<II", size, 0)
        entries.append(struct.pack("<II", tag, READABLE_WRITABLE) + fixed)
    tree["__properties_version1.0"] = b"".join(entries)
    return tree


def _message_header(recipients: int, attachments: int, *, top_level: bool) -> bytes:
    """MS-OXMSG 2.4.1.1 (top level, 32 bytes) and 2.4.1.2 (embedded, 24 bytes)."""
    counts = struct.pack("<8xIIII", recipients, attachments, recipients, attachments)
    return counts + (b"\x00" * 8 if top_level else b"")


def outlook_message(
    *,
    subject: str = "Hollowell brokers: a new account",
    sender: str | None = "tamsin.ure@hollowell-brokers.example",
    sender_name: str | None = "Tamsin Ure",
    address_type: str = "SMTP",
    sender_smtp: str | None = None,
    sent: datetime | None = datetime(2026, 11, 10, 14, 30, tzinfo=UTC),
    body: str | None = "Please find the account attached.",
    html: bytes | None = None,
    headers: str | None = None,
    recipient: str | None = "priya.venkataraman@quillfeather.example",
    attachments: Sequence[tuple[str, str, bytes | Shared]] = (),
    by_reference: Sequence[str] = (),
    embedded: Sequence[tuple[str, Tree]] = (),
    rtf: bytes | None = None,
    message_id: str | None = "<msg-1@hollowell-brokers.example>",
    string_type: int = PTYP_STRING,
    codepage: int = 1252,
    internet_codepage: int | None = None,
    top_level: bool = True,
) -> Tree:
    """The storage of one message: its properties, a storage for each recipient and
    attachment (MS-OXMSG 2.2.1, 2.2.2), each embedded message in its attachment's
    `__substg1.0_3701000D` storage (2.2.2.1) and, at the top, the named property
    mapping storage (2.2.3) with its three streams, empty. A non-Unicode message's
    strings are in `codepage`; an HTML body, held as bytes, says its own code page in
    `internet_codepage` (UTF-8 when not given)."""
    properties: list[Property] = [
        (MESSAGE_CLASS, string_type, "IPM.Note"),
        (SUBJECT, string_type, subject),
    ]
    if string_type == PTYP_STRING:
        properties.append((STORE_SUPPORT_MASK, PTYP_INTEGER32, STORE_UNICODE_OK))
    else:
        properties += [(MESSAGE_CODEPAGE, PTYP_INTEGER32, codepage)]
    if sender_name:
        properties += [
            (SENDER_NAME, string_type, sender_name),
            (SENT_REPRESENTING_NAME, string_type, sender_name),
        ]
    if sender:
        properties += [
            (SENDER_EMAIL_ADDRESS, string_type, sender),
            (SENDER_ADDRESS_TYPE, string_type, address_type),
            (SENT_REPRESENTING_EMAIL_ADDRESS, string_type, sender),
            (SENT_REPRESENTING_ADDRESS_TYPE, string_type, address_type),
        ]
    if sender_smtp:
        properties.append((SENDER_SMTP_ADDRESS, string_type, sender_smtp))
    if sent:
        properties.append((CLIENT_SUBMIT_TIME, PTYP_TIME, sent))
    if body:
        properties.append((BODY, string_type, body))
    if html is not None:
        properties.append((HTML, PTYP_BINARY, html))
    if html is not None or internet_codepage is not None:
        properties.append((INTERNET_CODEPAGE, PTYP_INTEGER32, internet_codepage or 65001))
    if rtf is not None:
        properties.append((RTF_COMPRESSED, PTYP_BINARY, rtf))
    if headers:
        properties.append((TRANSPORT_MESSAGE_HEADERS, string_type, headers))
    if message_id:
        properties.append((INTERNET_MESSAGE_ID, string_type, message_id))
    children = len(attachments) + len(by_reference) + len(embedded)
    tree = _object(
        properties,
        _message_header(1 if recipient else 0, children, top_level=top_level),
        codepage,
    )
    if recipient:
        tree["__recip_version1.0_#00000000"] = _object(
            [
                (RECIPIENT_TYPE, PTYP_INTEGER32, PRIMARY_RECIPIENT),
                (DISPLAY_NAME, string_type, recipient),
                (EMAIL_ADDRESS, string_type, recipient),
                (ADDRESS_TYPE, string_type, "SMTP"),
                (SMTP_ADDRESS, string_type, recipient),
            ],
            b"\x00" * 8,  # 2.4.1.3
            codepage,
        )
    number = 0
    for name, content_type, data in attachments:
        tree[f"__attach_version1.0_#{number:08X}"] = _object(
            [
                (ATTACH_METHOD, PTYP_INTEGER32, ATTACH_BY_VALUE),
                (ATTACH_LONG_FILENAME, string_type, name),
                (ATTACH_FILENAME, string_type, name[:12]),
                (ATTACH_MIME_TAG, string_type, content_type),
                (DISPLAY_NAME, string_type, name),
                (ATTACH_DATA, PTYP_BINARY, data),
            ],
            b"\x00" * 8,
            codepage,
        )
        number += 1
    for name in by_reference:
        tree[f"__attach_version1.0_#{number:08X}"] = _object(
            [
                (ATTACH_METHOD, PTYP_INTEGER32, ATTACH_BY_REFERENCE),
                (ATTACH_LONG_FILENAME, string_type, name),
                (ATTACH_LONG_PATHNAME, string_type, f"\\\\files.quillfeather.example\\{name}"),
                (DISPLAY_NAME, string_type, name),
            ],
            b"\x00" * 8,
            codepage,
        )
        number += 1
    for name, inner in embedded:
        attachment = _object(
            [
                (ATTACH_METHOD, PTYP_INTEGER32, ATTACH_EMBEDDED_MSG),
                (DISPLAY_NAME, string_type, name),
            ],
            b"\x00" * 8,
            codepage,
        )
        # 2.4.2.2: an embedded message's entry has size 0xFFFFFFFF and reserved 0x01.
        attachment["__properties_version1.0"] += struct.pack(
            "<IIII", ATTACH_DATA << 16 | PTYP_OBJECT, READABLE_WRITABLE, 0xFFFFFFFF, 0x01
        )
        attachment["__substg1.0_3701000D"] = inner
        tree[f"__attach_version1.0_#{number:08X}"] = attachment
        number += 1
    if top_level:
        tree["__nameid_version1.0"] = {
            "__substg1.0_00020102": b"",
            "__substg1.0_00030102": b"",
            "__substg1.0_00040102": b"",
        }
    return tree


def msg_file(**kwargs: Any) -> bytes:
    return compound_file(outlook_message(**kwargs))


def _broker_msg(broker: ParsedEmail, **kwargs: Any) -> bytes:
    """The sample inbox's broker email, as Outlook would hold it."""
    values: dict[str, Any] = {
        "subject": broker.subject,
        "sender": broker.sender,
        "sender_name": broker.sender_name,
        "sent": broker.received_at,
        "body": broker.body,
        "recipient": broker.recipient,
        "message_id": broker.message_id,
        "attachments": [(a.filename, a.content_type, a.data) for a in broker.attachments],
    }
    return msg_file(**(values | kwargs))


# -- the workbench's side ---------------------------------------------------------------

SignIn = Callable[[str], dict[str, str]]
OUTLOOK = "application/vnd.ms-outlook"
ATTACHED_NAME = "broker-email.msg"
_FULL_NAMES = {"priya": "priya.venkataraman", "dexter": "dexter.lindgren"}


def address_of(first_name: str) -> str:
    return f"{_FULL_NAMES[first_name]}@{EMAIL_DOMAIN}"


def _referral(*files: tuple[str, str, bytes]) -> bytes:
    """A colleague's email, its subject not a forward's, carrying the given files."""
    message = EmailMessage()
    message["From"] = f"Priya Venkataraman <{address_of('priya')}>"
    message["To"] = address_of("dexter")
    message["Subject"] = "Referral: a new account from a broker"
    message["Date"] = format_datetime(datetime(2026, 11, 12, 9, 0, tzinfo=UTC))
    message["Message-ID"] = "<referral-msg@quillfeather.example>"
    message.set_content("Dexter, the broker sent me this one. Could you set it up?")
    for name, content_type, data in files:
        maintype, subtype = content_type.split("/")
        message.add_attachment(data, maintype=maintype, subtype=subtype, filename=name)
    return message.as_bytes()


def _upload(client: TestClient, sign_in: SignIn, raw: bytes) -> dict[str, Any]:
    response = client.post(
        "/api/intake/emails",
        headers=sign_in("dexter"),
        files={"file": ("referral.eml", raw, "message/rfc822")},
    )
    assert response.status_code == 201, response.text
    shown = client.get(f"/api/intake/emails/{response.json()['id']}", headers=sign_in("dexter"))
    assert shown.status_code == 200, shown.text
    return shown.json()  # type: ignore[no-any-return]


def _read_as(kind: str, submissions: list[dict[str, Any]]) -> Callable[..., dict[str, Any]]:
    """The answer key does not know the referral, so its reading is given here."""

    def answer(task: str, data: dict[str, Any]) -> dict[str, Any]:
        if task == "email.read":
            return {
                "kind": kind,
                "confidence": 0.95,
                "reason": "A colleague passes on a broker's email",
                "submissions": submissions,
            }
        return data

    return answer


def _opened_events(db: Session, email_id: uuid.UUID) -> list[ActivityEvent]:
    return list(
        db.scalars(
            select(ActivityEvent).where(
                ActivityEvent.action == "email.attachment_opened",
                ActivityEvent.subject_id == email_id,
            )
        )
    )


def _document(db: Session, email: dict[str, Any], filename: str) -> Document:
    found = next(d["id"] for d in email["documents"] if d["filename"] == filename)
    return db.get_one(Document, uuid.UUID(found))


def _stored(key: str) -> bool:
    try:
        storage.get_store().get(key)
    except FileNotFoundError:
        return False
    return True


def _dexter(db: Session) -> User:
    return db.scalars(select(User).where(User.email == address_of("dexter"))).one()


# -- reading the file ---------------------------------------------------------------------


def test_an_outlook_message_file_is_read_like_an_email(inbox: Inbox) -> None:
    broker = parse_eml(inbox.standard.data)
    parsed = parse_msg(_broker_msg(broker))
    assert parsed.sender == broker.sender
    assert parsed.sender_name == broker.sender_name
    assert parsed.recipient == broker.recipient
    assert parsed.subject == broker.subject
    assert parsed.body == broker.body
    assert parsed.dated and parsed.received_at == broker.received_at
    assert parsed.message_id == broker.message_id
    assert parsed.simulated is False
    assert [(a.filename, a.content_type, a.sha256) for a in parsed.attachments] == [
        (a.filename, a.content_type, a.sha256) for a in broker.attachments
    ]


@pytest.mark.parametrize(
    ("given", "address"),
    [
        ({"sender_smtp": "tamsin.ure@hollowell-brokers.example"}, "the sender SMTP property"),
        (
            {"headers": "From: Tamsin Ure <tamsin.ure@hollowell-brokers.example>\r\n\r\n"},
            "the transport headers",
        ),
    ],
)
def test_an_exchange_sender_is_read_by_its_internet_address(
    given: dict[str, Any], address: str
) -> None:
    exchange = "/O=HOLLOWELL/OU=EXCHANGE ADMINISTRATIVE GROUP/CN=RECIPIENTS/CN=TAMSIN.URE"
    parsed = parse_msg(msg_file(sender=exchange, address_type="EX", **given))
    assert parsed.sender == "tamsin.ure@hollowell-brokers.example", address
    assert parsed.sender_name == "Tamsin Ure"


def test_an_exchange_sender_with_no_internet_address_is_left_without_one() -> None:
    exchange = "/O=HOLLOWELL/OU=EXCHANGE ADMINISTRATIVE GROUP/CN=RECIPIENTS/CN=TAMSIN.URE"
    parsed = parse_msg(msg_file(sender=exchange, address_type="EX"))
    assert parsed.sender == ""
    assert parsed.sender_name == "Tamsin Ure"


def test_a_message_with_only_an_html_body_gives_its_text() -> None:
    html = "<html><body><p>Café owners&nbsp;need cover.</p><p>Thanks,<br>Tamsin</p>"
    parsed = parse_msg(msg_file(body=None, html=html.encode("utf-8")))
    assert parsed.body.splitlines()[0].strip() == "Café owners\xa0need cover."
    assert "Thanks," in parsed.body and "Tamsin" in parsed.body
    assert "<p>" not in parsed.body


def test_a_non_unicode_message_is_read_in_its_code_page() -> None:
    parsed = parse_msg(
        msg_file(subject="Café Lumière: renewal", body="Naïve cover.", string_type=PTYP_STRING8)
    )
    assert parsed.subject == "Café Lumière: renewal"
    assert parsed.body == "Naïve cover."
    assert parsed.sender == "tamsin.ure@hollowell-brokers.example"


def test_an_embedded_message_gives_its_attachments_and_its_text() -> None:
    inner = outlook_message(
        subject="Barrowmere Joinery: application",
        sender="ivo.marsh@hollowell-brokers.example",
        sender_name="Ivo Marsh",
        body="The application and loss runs are attached.",
        attachments=[("application.pdf", "application/pdf", b"%PDF-1.4 application")],
        top_level=False,
    )
    outer = parse_msg(
        msg_file(
            subject="Passing this on",
            sender="oren.pike@quillfeather.example",
            sender_name="Oren Pike",
            body="This came to me.",
            attachments=[("notes.txt", "text/plain", b"call the broker")],
            embedded=[("Barrowmere Joinery: application", inner)],
        )
    )
    assert outer.sender == "oren.pike@quillfeather.example"
    assert [a.filename for a in outer.attachments] == ["notes.txt", "application.pdf"]
    assert outer.body.startswith("This came to me.")
    assert "----- Attached Outlook message: Barrowmere Joinery: application -----" in outer.body
    assert "From: Ivo Marsh <ivo.marsh@hollowell-brokers.example>" in outer.body
    assert f"Date: {format_datetime(datetime(2026, 11, 10, 14, 30, tzinfo=UTC))}" in outer.body
    assert "Subject: Barrowmere Joinery: application" in outer.body
    assert "The application and loss runs are attached." in outer.body


def test_a_message_forwarded_as_an_outlook_attachment_names_the_original_sender() -> None:
    """As for an .eml: a forward's subject and the original's headers in its text make
    the original's sender the sender, and the forwarder the one who forwarded it."""
    inner = outlook_message(
        subject="Barrowmere Joinery: application",
        sender="ivo.marsh@hollowell-brokers.example",
        sender_name="Ivo Marsh",
        top_level=False,
    )
    parsed = parse_msg(
        msg_file(
            subject="FW: Barrowmere Joinery: application",
            sender="oren.pike@quillfeather.example",
            sender_name="Oren Pike",
            body="See below.",
            embedded=[("Barrowmere Joinery: application", inner)],
        )
    )
    assert parsed.sender == "ivo.marsh@hollowell-brokers.example"
    assert parsed.forwarded_by == "oren.pike@quillfeather.example"


def test_embedded_messages_are_opened_to_a_bound() -> None:
    message = outlook_message(
        subject="level 4",
        attachments=[("deepest.pdf", "application/pdf", b"%PDF-1.4 4")],
        top_level=False,
    )
    for level in (3, 2):
        message = outlook_message(
            subject=f"level {level}",
            attachments=[(f"level-{level}.pdf", "application/pdf", b"%PDF-1.4 " + bytes([level]))],
            embedded=[(f"level {level + 1}", message)],
            top_level=False,
        )
    parsed = parse_msg(msg_file(subject="level 1", embedded=[("level 2", message)]))
    assert [a.filename for a in parsed.attachments] == ["level-2.pdf", "level-3.pdf"]
    assert parsed.notes == [
        "level 4 in level 3 was not opened: it sits more than three emails deep"
    ]
    assert "was not opened" not in parsed.body


@pytest.mark.parametrize(
    "data",
    [
        b"Just some notes about the account, not an email.",
        b"",
        compound_file({"WordDocument": b"\x00" * 100}),
    ],
)
def test_what_is_not_an_outlook_message_file_is_refused(data: bytes) -> None:
    with pytest.raises(NotAnEmail):
        parse_msg(data)


def test_a_damaged_outlook_message_file_is_refused(inbox: Inbox) -> None:
    raw = _broker_msg(parse_eml(inbox.standard.data))
    with pytest.raises(NotAnEmail):
        parse_msg(raw[: len(raw) // 2])


# -- the pipeline ---------------------------------------------------------------------------


def test_a_referral_carrying_an_outlook_message_gives_up_the_broker_documents(
    inbox: Inbox,
    use_model: Callable[..., AnswerKeyModel],
    db: Session,
    client: TestClient,
    sign_in: SignIn,
) -> None:
    use_model(_read_as("unrelated", []))
    broker = parse_eml(inbox.standard.data)
    assert len(broker.attachments) == 3
    email = _upload(client, sign_in, _referral((ATTACHED_NAME, OUTLOOK, _broker_msg(broker))))

    assert email["status"] == "unrelated"
    assert email["sender"] == address_of("priya")
    documents = {d["filename"]: d for d in email["documents"]}
    assert set(documents) == {ATTACHED_NAME, *(a.filename for a in broker.attachments)}
    for attachment in broker.attachments:
        row = _document(db, email, attachment.filename)
        assert row.sha256 == attachment.sha256
        assert storage.get_store().get(row.storage_key) == attachment.data
        assert row.type == DocumentType.UNKNOWN

    attached = _document(db, email, ATTACHED_NAME)
    assert attached.content_type == OUTLOOK
    assert pipeline.was_opened(attached)
    assert attached.type == DocumentType.OTHER and attached.classified_as is None
    assert attached.page_count == 1
    page = attached.pages[0].text
    assert f"From: {broker.sender_name} <{broker.sender}>" in page
    assert f"Subject: {broker.subject}" in page
    assert f"Date: {format_datetime(broker.received_at)}" in page

    stored = db.get_one(InboundEmail, uuid.UUID(email["id"]))
    (event,) = _opened_events(db, stored.id)
    assert event.details["sender"] == broker.sender
    assert event.details["subject"] == broker.subject
    assert len(event.details["document_ids"]) == 3

    pipeline.process_email(db, stored)
    db.expire_all()
    stored = db.get_one(InboundEmail, stored.id)
    assert len(stored.documents) == 4
    assert len(_opened_events(db, stored.id)) == 1

    truth, insured = inbox.truth(inbox.standard.submission_references[0])
    response = client.post(
        f"/api/intake/emails/{email['id']}/resolve",
        headers=sign_in("dexter"),
        json={
            "kind": "new_submission",
            "broker_id": str(truth.broker_id),
            "insured_name": insured.legal_name,
        },
    )
    assert response.status_code == 200, response.text
    done = client.get(f"/api/intake/emails/{email['id']}", headers=sign_in("dexter")).json()
    assert done["status"] == "processed", done["attention"]
    submission = db.get_one(Submission, uuid.UUID(done["submissions"][0]["id"]))
    assert submission.broker_id == truth.broker_id
    assert submission.stage == Stage.EXTRACTED
    assert submission.simulated is False
    assert {d["type"] for d in done["documents"]} == {
        "application",
        "statement_of_values",
        "loss_run",
        "other",
    }
    read = [d for d in done["documents"] if d["type"] != "other"]
    assert all(d["latest_run"]["status"] == "succeeded" for d in read)
    assert len(submission.losses) == len(truth.losses)


def test_an_outlook_message_under_another_name_is_read_by_its_bytes(
    db: Session, client: TestClient, sign_in: SignIn, use_model: Callable[..., AnswerKeyModel]
) -> None:
    use_model(_read_as("unrelated", []))
    raw = msg_file(
        body=None,
        html=b"<p>Please quote the attached.</p>",
        attachments=[("application.pdf", "application/pdf", b"%PDF-1.4 an application")],
    )
    email = _upload(client, sign_in, _referral(("forwarded.eml", "application/octet-stream", raw)))
    assert {d["filename"] for d in email["documents"]} == {"forwarded.eml", "application.pdf"}
    page = _document(db, email, "forwarded.eml").pages[0].text
    assert "From: Tamsin Ure <tamsin.ure@hollowell-brokers.example>" in page
    assert "Please quote the attached." in page
    assert "attached_email_unreadable" not in {a["code"] for a in email["attention"]}


def test_an_outlook_message_without_a_date_says_its_date_is_unknown(
    db: Session, client: TestClient, sign_in: SignIn, use_model: Callable[..., AnswerKeyModel]
) -> None:
    raw = msg_file(sent=None)
    assert parse_msg(raw).dated is False
    use_model(_read_as("unrelated", []))
    email = _upload(client, sign_in, _referral((ATTACHED_NAME, OUTLOOK, raw)))
    page = _document(db, email, ATTACHED_NAME).pages[0].text
    assert "Date: unknown" in page
    assert page.count("Date:") == 1


def test_an_outlook_message_with_no_internet_address_is_said_to_have_none(
    db: Session, client: TestClient, sign_in: SignIn, use_model: Callable[..., AnswerKeyModel]
) -> None:
    raw = msg_file(sender="/O=HOLLOWELL/CN=RECIPIENTS/CN=TAMSIN.URE", address_type="EX")
    use_model(_read_as("unrelated", []))
    email = _upload(client, sign_in, _referral((ATTACHED_NAME, OUTLOOK, raw)))
    page = _document(db, email, ATTACHED_NAME).pages[0].text
    assert "From: Tamsin Ure (no internet address in the file)" in page
    assert "/O=HOLLOWELL" not in page
    (event,) = _opened_events(db, uuid.UUID(email["id"]))
    assert event.details["sender"] == ""
    assert "an email from Tamsin Ure (no internet address in the file)" in event.summary
    assert [
        (a["filename"], a["sender"], a["sender_name"], a["internal"], a["broker"])
        for a in email["attached_emails"]
    ] == [(ATTACHED_NAME, None, "Tamsin Ure", False, None)]
    assert email["suggested_broker"] is None
    record = _document(db, email, ATTACHED_NAME).classification
    assert record is not None
    assert record["attached_email"]["sender"] is None


def test_a_referral_carrying_an_outlook_message_from_a_contact_suggests_its_broker(
    inbox: Inbox,
    use_model: Callable[..., AnswerKeyModel],
    db: Session,
    client: TestClient,
    sign_in: SignIn,
) -> None:
    truth, insured = inbox.truth(inbox.standard.submission_references[0])
    broker = parse_eml(inbox.standard.data)
    use_model(
        _read_as(
            "new_submission",
            [
                {
                    "insured_name": insured.legal_name,
                    "lines": list(truth.lines),
                    "effective_date": truth.effective_date.isoformat(),
                    "attachments": [],
                    "existing_reference": "",
                }
            ],
        )
    )
    email = _upload(client, sign_in, _referral((ATTACHED_NAME, OUTLOOK, _broker_msg(broker))))
    assert [a["code"] for a in email["attention"]] == ["unknown_sender"]
    assert email["sender_broker"] is None
    contact = db.scalars(select(Producer).where(func.lower(Producer.email) == broker.sender)).one()
    suggested = {"id": str(truth.broker_id), "name": contact.broker.name}
    assert [
        (a["filename"], a["sender"], a["sender_name"], a["internal"], a["broker"])
        for a in email["attached_emails"]
    ] == [(ATTACHED_NAME, broker.sender, broker.sender_name, False, suggested)]
    assert email["suggested_broker"] == suggested

    response = client.post(
        f"/api/intake/emails/{email['id']}/resolve",
        headers=sign_in("dexter"),
        json={"kind": "new_submission", "broker_id": str(truth.broker_id)},
    )
    assert response.status_code == 200, response.text
    done = client.get(f"/api/intake/emails/{email['id']}", headers=sign_in("dexter")).json()
    assert done["status"] == "processed", done["attention"]
    submission = db.get_one(Submission, uuid.UUID(done["submissions"][0]["id"]))
    assert (submission.broker_id, submission.producer_id) == (truth.broker_id, contact.id)
    assert contact.office_id is not None and submission.office_id == contact.office_id


def test_an_embedded_message_in_a_referral_gives_up_the_broker_documents(
    inbox: Inbox,
    use_model: Callable[..., AnswerKeyModel],
    db: Session,
    client: TestClient,
    sign_in: SignIn,
) -> None:
    use_model(_read_as("unrelated", []))
    broker = parse_eml(inbox.standard.data)
    inner = outlook_message(
        subject=broker.subject,
        sender=broker.sender,
        sender_name=broker.sender_name,
        sent=broker.received_at,
        body=broker.body,
        attachments=[(a.filename, a.content_type, a.data) for a in broker.attachments],
        top_level=False,
    )
    raw = msg_file(
        subject="Referral: see the broker's email",
        sender="oren.pike@quillfeather.example",
        sender_name="Oren Pike",
        body="Priya, this one is for your team.",
        embedded=[(broker.subject, inner)],
    )
    email = _upload(client, sign_in, _referral(("oren.msg", OUTLOOK, raw)))
    assert {d["filename"] for d in email["documents"]} == {
        "oren.msg",
        *(a.filename for a in broker.attachments),
    }
    page = _document(db, email, "oren.msg").pages[0].text
    assert "From: Oren Pike <oren.pike@quillfeather.example>" in page
    assert f"From: {broker.sender_name} <{broker.sender}>" in page
    assert f"Subject: {broker.subject}" in page
    (event,) = _opened_events(db, uuid.UUID(email["id"]))
    assert len(event.details["document_ids"]) == 3


def test_a_damaged_outlook_message_stays_a_document_and_the_rest_is_worked(
    inbox: Inbox,
    use_model: Callable[..., AnswerKeyModel],
    db: Session,
    client: TestClient,
    sign_in: SignIn,
) -> None:
    truth, insured = inbox.truth(inbox.standard.submission_references[0])
    use_model(
        _read_as(
            "new_submission",
            [
                {
                    "insured_name": insured.legal_name,
                    "lines": list(truth.lines),
                    "effective_date": truth.effective_date.isoformat(),
                    "attachments": [],
                    "existing_reference": "",
                }
            ],
        )
    )
    raw = _broker_msg(parse_eml(inbox.standard.data))
    email = _upload(
        client,
        sign_in,
        _referral(
            ("broken.msg", "application/octet-stream", raw[: len(raw) // 2]),
            ("application.pdf", "application/pdf", b"%PDF-1.4 x"),
        ),
    )
    assert email["status"] == "needs_review"
    assert (
        "attached_email_unreadable",
        "broken.msg could not be opened as an email; it is kept as a document",
    ) in {(a["code"], a["message"]) for a in email["attention"]}
    assert sorted(d["filename"] for d in email["documents"]) == ["application.pdf", "broken.msg"]
    broken = _document(db, email, "broken.msg")
    assert not pipeline.was_opened(broken)
    assert broken.pages == []
    assert _opened_events(db, uuid.UUID(email["id"])) == []


def test_deleting_a_referral_removes_the_documents_taken_from_its_outlook_message(
    inbox: Inbox,
    use_model: Callable[..., AnswerKeyModel],
    db: Session,
    client: TestClient,
    sign_in: SignIn,
) -> None:
    use_model(_read_as("unrelated", []))
    raw = _broker_msg(parse_eml(inbox.standard.data))
    email = _upload(client, sign_in, _referral((ATTACHED_NAME, OUTLOOK, raw)))
    stored = db.get_one(InboundEmail, uuid.UUID(email["id"]))
    keys = [stored.storage_key, *(d.storage_key for d in stored.documents)]
    assert len(keys) == 5 and all(_stored(key) for key in keys)

    response = client.post(
        f"/api/intake/emails/{email['id']}/delete",
        headers=sign_in("dexter"),
        json={"reason": "Uploaded by mistake"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["documents_deleted"] == 4
    db.expire_all()
    assert db.get(InboundEmail, stored.id) is None
    assert not db.scalars(select(Document).where(Document.storage_key.in_(keys))).all()
    assert not any(_stored(key) for key in keys)


# -- the simulated mark (depth contract A20) ---------------------------------------------


@pytest.mark.parametrize(
    ("header", "source", "marked"),
    [
        (f"{SIMULATED_HEADER}: yes\r\n", EmailSource.UPLOAD, True),
        ("", EmailSource.UPLOAD, False),
        (f"{SIMULATED_HEADER}: no\r\n", EmailSource.UPLOAD, False),
        (f"{SIMULATED_HEADER}: yes\r\n", EmailSource.MAILBOX, False),
    ],
)
def test_an_outlook_message_is_simulated_only_by_its_transport_headers(
    inbox: Inbox,
    db: Session,
    use_model: Callable[..., AnswerKeyModel],
    header: str,
    source: EmailSource,
    marked: bool,
) -> None:
    use_model(_read_as("unrelated", []))
    dexter = _dexter(db)
    broker = parse_eml(inbox.standard.data)
    headers = f"From: {broker.sender}\r\n{header}\r\n"
    raw = _referral((ATTACHED_NAME, OUTLOOK, _broker_msg(broker, headers=headers)))
    email, _ = pipeline.receive_email(
        db, dexter.organisation_id, raw, source, dexter if source == EmailSource.UPLOAD else None
    )
    pipeline.process_email(db, email)
    truth, insured = inbox.truth(inbox.standard.submission_references[0])
    pipeline.resolve_email(
        db,
        email,
        dexter,
        kind=EmailKind.NEW_SUBMISSION,
        broker=db.get_one(Broker, truth.broker_id),
        insured_name=insured.legal_name,
    )
    pipeline.process_email(db, email)
    (link,) = email.links
    assert link.submission.simulated is marked


# -- a crafted file, and what a file does not give up ------------------------------------

_FIRST_DATA = ("__attach_version1.0_#00000000", "__substg1.0_37010102")


def _overlapping(copies: int) -> bytes:
    """A message whose first attachment holds 64 KiB, and `copies` more whose data
    streams start at its 2nd, 3rd ... sector and run to its end."""
    data = b"%PDF-1.4 " + bytes(65536 - 9)
    attachments: list[tuple[str, str, bytes | Shared]] = [("form-0.pdf", "application/pdf", data)]
    for k in range(1, copies + 1):
        shared = Shared(target=_FIRST_DATA, sector=k, size=len(data) - k * SECTOR)
        attachments.append((f"form-{k}.pdf", "application/pdf", shared))
    return msg_file(attachments=attachments)


def test_streams_that_share_sectors_are_refused_before_they_are_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = _overlapping(copies=40)
    held = 65536 + sum(65536 - k * SECTOR for k in range(1, 41))
    assert held > 10 * len(raw)
    budgets: list[msg._Budget] = []

    class Counted(msg._Budget):
        def __init__(self, limit: int) -> None:
            super().__init__(limit)
            budgets.append(self)

    monkeypatch.setattr(msg, "_Budget", Counted)
    with pytest.raises(NotAnEmail, match="its values come to more than the file holds"):
        parse_msg(raw)
    (budget,) = budgets
    assert budget.limit == len(raw)
    assert 65536 <= budget.taken <= len(raw)

    # One reading of the same sectors is a well-formed file, and is read.
    whole = parse_msg(_overlapping(copies=0))
    assert [len(a.data) for a in whole.attachments] == [65536]


def test_a_file_whose_streams_share_sectors_stays_a_document(
    db: Session, client: TestClient, sign_in: SignIn, use_model: Callable[..., AnswerKeyModel]
) -> None:
    use_model(_read_as("unrelated", []))
    email = _upload(client, sign_in, _referral(("forms.msg", OUTLOOK, _overlapping(copies=40))))
    assert [d["filename"] for d in email["documents"]] == ["forms.msg"]
    assert email["status"] == "needs_review"
    assert [(a["code"], a["message"]) for a in email["attention"]] == [
        (
            "attached_email_unreadable",
            "forms.msg could not be opened as an email; it is kept as a document",
        )
    ]


def _with_recipients(count: int) -> bytes:
    tree = outlook_message()
    for number in range(1, count):
        tree[f"__recip_version1.0_#{number:08X}"] = {"__properties_version1.0": bytes(8)}
    return compound_file(tree)


def test_a_message_with_more_attachments_or_recipients_than_the_bound_is_refused() -> None:
    assert (MAX_ATTACHMENTS, MAX_RECIPIENTS) == (500, 2000)

    def attached(count: int) -> bytes:
        return msg_file(attachments=[(f"a{i}.txt", "text/plain", b"x") for i in range(count)])

    assert len(parse_msg(attached(MAX_ATTACHMENTS)).attachments) == MAX_ATTACHMENTS
    with pytest.raises(NotAnEmail, match="a message in it has more than 500 attachments"):
        parse_msg(attached(MAX_ATTACHMENTS + 1))
    assert parse_msg(_with_recipients(MAX_RECIPIENTS)).recipient is not None
    with pytest.raises(NotAnEmail, match="a message in it has more than 2000 recipients"):
        parse_msg(_with_recipients(MAX_RECIPIENTS + 1))


def test_an_embedded_message_is_held_to_the_bound_too() -> None:
    inner = outlook_message(
        attachments=[(f"a{i}.txt", "text/plain", b"x") for i in range(MAX_ATTACHMENTS + 1)],
        top_level=False,
    )
    with pytest.raises(NotAnEmail, match="more than 500 attachments"):
        parse_msg(msg_file(embedded=[("inner", inner)]))


def test_a_stream_is_read_by_its_directory_entry(
    inbox: Inbox, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reading a value by its path walks the directory from the root each time."""

    def walked(*args: Any) -> None:
        raise AssertionError("a stream was found by walking its path from the root")

    monkeypatch.setattr(olefile.OleFileIO, "openstream", walked)
    parsed = parse_msg(_broker_msg(parse_eml(inbox.standard.data)))
    assert len(parsed.attachments) == 3


def test_what_an_outlook_message_does_not_give_up_is_noted() -> None:
    rich_only = parse_msg(msg_file(body=None, rtf=b"LZFu" + bytes(28)), "fwd.msg")
    assert rich_only.body == ""
    assert rich_only.notes == ["fwd.msg's text is held only as rich text and was not read"]

    by_reference = parse_msg(msg_file(by_reference=["site-plans.pdf"]), "fwd.msg")
    assert by_reference.attachments == []
    assert by_reference.notes == [
        "site-plans.pdf in fwd.msg is not held in the file, so it was not taken: "
        "ask the sender to attach it"
    ]

    inner = outlook_message(body=None, rtf=b"LZFu" + bytes(28), top_level=False)
    embedded = parse_msg(msg_file(embedded=[("site visit", inner)]), "fwd.msg")
    assert embedded.notes == ["site visit's text is held only as rich text and was not read"]

    assert parse_msg(msg_file(body=None)).notes == []
    assert parse_msg(msg_file(body=None, rtf=b"LZFu")).notes == [
        "The Outlook message's text is held only as rich text and was not read"
    ]


def _partly_readable() -> bytes:
    deepest = outlook_message(subject="level 4", top_level=False)
    level_3 = outlook_message(subject="level 3", embedded=[("level 4", deepest)], top_level=False)
    level_2 = outlook_message(subject="level 2", embedded=[("level 3", level_3)], top_level=False)
    return msg_file(
        body=None,
        rtf=b"LZFu" + bytes(28),
        by_reference=["site-plans.pdf"],
        attachments=[("application.pdf", "application/pdf", b"%PDF-1.4 an application")],
        embedded=[("level 2", level_2)],
    )


PARTLY_READ = [
    "broker-email.msg's text is held only as rich text and was not read",
    "site-plans.pdf in broker-email.msg is not held in the file, so it was not taken: "
    "ask the sender to attach it",
    "level 4 in level 3 was not opened: it sits more than three emails deep",
]


def test_what_an_outlook_message_does_not_give_up_reaches_a_person(
    db: Session, client: TestClient, sign_in: SignIn, use_model: Callable[..., AnswerKeyModel]
) -> None:
    use_model(_read_as("unrelated", []))
    email = _upload(client, sign_in, _referral((ATTACHED_NAME, OUTLOOK, _partly_readable())))
    assert {d["filename"] for d in email["documents"]} == {ATTACHED_NAME, "application.pdf"}
    notes = [(a["code"], a["message"]) for a in email["attention"]]
    assert sorted(notes) == sorted(("attached_email_partly_read", m) for m in PARTLY_READ)
    # Read as unrelated by the model, it waits for a person, since it was not seen whole.
    assert (email["kind"], email["status"]) == ("unrelated", "needs_review")

    stored = db.get_one(InboundEmail, uuid.UUID(email["id"]))
    pipeline.process_email(db, stored)
    assert sorted(n["message"] for n in stored.attention) == sorted(PARTLY_READ)
    assert len(_opened_events(db, stored.id)) == 1

    response = client.post(
        f"/api/intake/emails/{email['id']}/resolve",
        headers=sign_in("dexter"),
        json={"kind": "unrelated"},
    )
    assert response.status_code == 200, response.text
    done = client.get(f"/api/intake/emails/{email['id']}", headers=sign_in("dexter")).json()
    assert (done["kind"], done["status"], done["attention"]) == ("unrelated", "unrelated", [])


def test_a_non_unicode_message_is_read_in_its_own_code_page_not_the_internet_one() -> None:
    parsed = parse_msg(
        msg_file(
            subject="\u041f\u0440\u0438\u0432\u0435\u0442",
            body="\u041f\u0440\u0438\u0432\u0435\u0442",
            string_type=PTYP_STRING8,
            codepage=1251,
            internet_codepage=28595,
        )
    )
    assert parsed.subject == "\u041f\u0440\u0438\u0432\u0435\u0442"
    assert parsed.body == "\u041f\u0440\u0438\u0432\u0435\u0442"

    html = "<p>\u041f\u0440\u0438\u0432\u0435\u0442</p>".encode("iso8859-5")
    as_html = parse_msg(
        msg_file(
            body=None,
            html=html,
            string_type=PTYP_STRING8,
            codepage=1251,
            internet_codepage=28595,
        )
    )
    assert as_html.body == "\u041f\u0440\u0438\u0432\u0435\u0442"


def test_a_nul_in_an_outlook_attachments_name_or_type_is_not_stored(
    db: Session, client: TestClient, sign_in: SignIn, use_model: Callable[..., AnswerKeyModel]
) -> None:
    use_model(_read_as("unrelated", []))
    raw = msg_file(
        attachments=[
            ("a\x00b.pdf", "application/\x00pdf", b"%PDF-1.4 a"),
            ("notes.txt", "text/plain; charset=utf-8", b"call the broker"),
            ("site.jpg", "image jpeg", b"\xff\xd8\xff"),
        ]
    )
    assert parse_msg(raw).attachments[0].filename == "a\x00b.pdf"
    email = _upload(client, sign_in, _referral((ATTACHED_NAME, OUTLOOK, raw)))
    held = {d["filename"]: d["content_type"] for d in email["documents"]}
    assert held == {
        ATTACHED_NAME: OUTLOOK,
        "ab.pdf": "application/pdf",
        "notes.txt": "application/octet-stream",
        "site.jpg": "application/octet-stream",
    }
    stored = _document(db, email, "ab.pdf")
    assert storage.get_store().get(stored.storage_key) == b"%PDF-1.4 a"
