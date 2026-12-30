"""What an email carries is taken in as it was sent, however the sender's mail program
nested it and whatever character set it declares."""

from __future__ import annotations

import base64
import hashlib
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from email.headerregistry import HeaderRegistry
from itertools import islice
from pathlib import Path
from typing import Any

import pytest
from app import storage
from app.intake import coverage, pipeline, poll, text
from app.intake.emails import ParsedEmail, parse_eml
from app.intake.mailbox import DirectoryMailbox, MailboxMessage
from app.intake.text import extract_pages
from app.models import InboundEmail, Organisation
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_attached_email import _too_nested
from test_deletion import _delete
from test_deletion import unrelated as unrelated
from test_llm_and_mailbox import _check
from uw_evals.dataset import SampleInbox as Inbox

HEAD = (
    b"From: Tamsin Ure <tamsin.ure@hollowell-brokers.example>\r\n"
    b"To: submissions@quillfeather.example\r\nSubject: Loss runs\r\n"
    b"Date: Mon, 16 Nov 2026 10:00:00 +0000\r\nMIME-Version: 1.0\r\n"
)
WORDS = "Please see attached."


def _part(kind: str, data: bytes, *headers: str) -> bytes:
    lines = [f"Content-Type: {kind}", "Content-Transfer-Encoding: base64", *headers]
    return (
        "\r\n".join(lines).encode() + b"\r\n\r\n" + base64.encodebytes(data).replace(b"\n", b"\r\n")
    )


def _file(name: str, kind: str, data: bytes, disposition: str = "attachment") -> bytes:
    return _part(
        f'{kind}; name="{name}"', data, f'Content-Disposition: {disposition}; filename="{name}"'
    )


def _multi(kind: str, *parts: bytes) -> bytes:
    edge = f"edge-{kind}-{sum(map(len, parts))}".encode()
    inner = b"".join(b"--" + edge + b"\r\n" + part + b"\r\n" for part in parts)
    head = b"Content-Type: multipart/" + kind.encode() + b'; boundary="' + edge + b'"\r\n\r\n'
    return head + inner + b"--" + edge + b"--\r\n"


PLAIN = _part("text/plain; charset=utf-8", WORDS.encode())
HTML = _part("text/html; charset=utf-8", f"<p>{WORDS}</p>".encode())
REGARDS = _part("text/html; charset=utf-8", b"<p>Regards, Tamsin</p>")
BOTH = _multi("alternative", PLAIN, HTML)
BANNER = _part("text/plain; charset=utf-8", b"CAUTION: external email.")
PDF = _file("loss run.pdf", "application/pdf", b"%PDF-1.4 x")
PDF_INLINE = _file("loss run.pdf", "application/pdf", b"%PDF-1.4 x", "inline")
LOGO = _part(
    'image/png; name="logo.png"',
    b"\x89PNG",
    "Content-ID: <logo>",
    'Content-Disposition: inline; filename="logo.png"',
)
PHOTO = _file("roof.jpg", "image/jpeg", b"\xff\xd8", "inline")
SIGNATURE = _file("smime.p7s", "application/pkcs7-signature", b"\x30\x80")
INVITATION = _part("text/calendar; charset=utf-8; method=REQUEST", b"BEGIN:VCALENDAR")
INVITE_FILE = _file("invite.ics", "application/ics", b"BEGIN:VCALENDAR")
NOTES = _file("notes.txt", "text/plain", b"Payroll by class", "inline")
FORWARDED = (
    b'Content-Type: message/rfc822\r\nContent-Disposition: attachment; filename="broker.eml"'
    b"\r\n\r\n" + HEAD + _multi("mixed", PLAIN, PDF)
)
BOTH_TEXTS = f"{WORDS}\n\nCAUTION: external email."

SHAPES: dict[str, tuple[bytes, str, list[str]]] = {
    "empty plain text": (_multi("alternative", _part("text/plain", b""), HTML), WORDS, []),
    "blank plain text": (
        _multi("alternative", _part("text/plain", b" \r\n\t"), _multi("related", HTML, LOGO)),
        WORDS,
        [],
    ),
    "only formatted text": (_multi("alternative", HTML, INVITATION), WORDS, ["invite.ics"]),
    "plain text takes precedence": (_multi("alternative", PLAIN, REGARDS), WORDS, []),
    **{
        kind: (
            _multi("report", PLAIN, f"Content-Type: {kind}\r\n\r\nSubject: Loss runs\r\n".encode()),
            WORDS,
            [],
        )
        for kind in (
            "text/rfc822-headers",
            "message/global-delivery-status",
            "message/global-disposition-notification",
            "message/global-headers",
        )
    },
    "delivery report": (
        _multi("report", PLAIN, b"Content-Type: message/delivery-status\r\n\r\nAction: failed\r\n"),
        WORDS,
        [],
    ),
    "empty body and an empty file": (
        _multi("mixed", _part("text/plain", b""), _file("empty.txt", "text/plain", b"")),
        "",
        ["empty.txt"],
    ),
    "broken base64 beside a file": (
        _multi("mixed", PLAIN, PDF, _file("notes.txt", "text/plain", b"Notes").rstrip(b"=\n")),
        WORDS,
        ["loss run.pdf", "notes.txt"],
    ),
    # As every mail program writes it: nothing changes here.
    "text and a file": (_multi("mixed", PLAIN, PDF), WORDS, ["loss run.pdf"]),
    "Outlook and Gmail": (_multi("mixed", BOTH, PDF), WORDS, ["loss run.pdf"]),
    "Outlook with a logo in the signature": (
        _multi("mixed", _multi("related", BOTH, LOGO), PDF),
        WORDS,
        ["loss run.pdf"],
    ),
    "a photo beside the text": (_multi("mixed", PLAIN, PHOTO), WORDS, ["roof.jpg"]),
    # Nested deeper.
    "Apple Mail, formatted": (
        _multi("alternative", PLAIN, _multi("mixed", HTML, PDF_INLINE, REGARDS)),
        WORDS,
        ["loss run.pdf"],
    ),
    "Apple Mail, formatted, as an attachment": (
        _multi("alternative", PLAIN, _multi("mixed", HTML, PDF, REGARDS)),
        WORDS,
        ["loss run.pdf"],
    ),
    "Apple Mail, text after the file": (
        _multi("mixed", PLAIN, PDF_INLINE, BANNER),
        BOTH_TEXTS,
        ["loss run.pdf"],
    ),
    "Exchange, the file among the pictures": (
        _multi("related", BOTH, LOGO, PDF),
        WORDS,
        ["loss run.pdf"],
    ),
    "Exchange, the same inside another part": (
        _multi("mixed", _multi("related", BOTH, LOGO, PDF)),
        WORDS,
        ["loss run.pdf"],
    ),
    "a footer added on the way": (
        _multi("mixed", _multi("mixed", PLAIN, PDF), BANNER),
        BOTH_TEXTS,
        ["loss run.pdf"],
    ),
    "a banner added on the way": (
        _multi("mixed", BANNER, _multi("mixed", PLAIN, PDF)),
        f"CAUTION: external email.\n\n{WORDS}",
        ["loss run.pdf"],
    ),
    "a banner above formatted text": (
        _multi("mixed", BANNER, _multi("related", BOTH, LOGO), PDF),
        f"CAUTION: external email.\n\n{WORDS}",
        ["loss run.pdf"],
    ),
    "signed": (_multi("signed", _multi("mixed", PLAIN, PDF), SIGNATURE), WORDS, ["loss run.pdf"]),
    "a text file beside formatted text": (_multi("mixed", BOTH, NOTES), WORDS, ["notes.txt"]),
    "plain and formatted text one after the other": (
        _multi("mixed", PLAIN, HTML, PDF),
        WORDS,
        ["loss run.pdf"],
    ),
    # The message is itself the file, as a scanner sends it.
    "only a file": (_multi("mixed", PDF), "", ["loss run.pdf"]),
    "a scan and nothing else": (PDF, "", ["loss run.pdf"]),
    "a scan shown in the message": (PDF_INLINE, "", ["loss run.pdf"]),
    # What offices send besides.
    "a broker's email attached": (_multi("mixed", PLAIN, FORWARDED), WORDS, ["broker.eml"]),
    "a broker's email attached to formatted text": (
        _multi("alternative", PLAIN, _multi("mixed", HTML, FORWARDED)),
        WORDS,
        ["broker.eml"],
    ),
    "an invitation": (_multi("alternative", PLAIN, HTML, INVITATION), WORDS, ["invite.ics"]),
    "an invitation, attached as well": (
        _multi("mixed", _multi("alternative", PLAIN, HTML, INVITATION), INVITE_FILE),
        WORDS,
        ["invite.ics"],
    ),
    # Nothing anybody sent as a file: no document to sort.
    "a logo in a signature": (_multi("related", BOTH, LOGO), WORDS, []),
    "a logo in formatted text only": (
        _multi("alternative", PLAIN, _multi("related", HTML, LOGO)),
        WORDS,
        [],
    ),
    "signed text": (_multi("signed", PLAIN, SIGNATURE), WORDS, []),
    "a banner above text": (
        _multi("mixed", BANNER, BOTH),
        f"CAUTION: external email.\n\n{WORDS}",
        [],
    ),
}


@pytest.fixture
def receive(inbox: Inbox, upload: Callable[..., Any], model: Any) -> Callable[..., Any]:
    original = parse_eml(inbox.standard.data)
    head = HEAD.replace(b"tamsin.ure@hollowell-brokers.example", original.sender.encode()).replace(
        b"Loss runs", original.subject.encode()
    )

    def read(message: bytes, *, notes: list[str] | None = None) -> dict[str, Any]:
        shown: dict[str, Any] = upload(inbox.standard.model_copy(update={"data": head + message}))
        assert [note["message"] for note in shown["attention"]] == (notes or [])
        (submission,) = shown["submissions"]
        assert all(d["submission_id"] == submission["id"] for d in shown["documents"])
        return shown

    return read


@pytest.mark.parametrize("shape", SHAPES)
def test_every_file_is_taken_and_nothing_else(shape: str, receive: Callable[..., Any]) -> None:
    message, body, files = SHAPES[shape]
    shown = receive(message)
    expected = files + (["loss run.pdf"] if "broker.eml" in files else [])
    assert (shown["body"], sorted(d["filename"] for d in shown["documents"])) == (
        body,
        sorted(expected),
    )
    parsed = parse_eml(HEAD + message)
    assert [a.filename for a in parsed.attachments] == files
    for a in parsed.attachments:
        if a.filename == "loss run.pdf":
            assert a.data == b"%PDF-1.4 x"
        if a.filename == "notes.txt":
            assert a.data in (b"Payroll by class", b"Notes")


def _picture(size: int, disposition: str | None = "inline", named: bool = True) -> bytes:
    """A picture; `named` when the formatted text shows it by its name (Content-ID)."""
    headers = ["Content-ID: <x>"] if named else []
    if disposition:
        headers.append(f'Content-Disposition: {disposition}; filename="roof.jpg"')
    return _part('image/jpeg; name="roof.jpg"', b"\xff\xd8\xff" + b"x" * (size - 3), *headers)


SHOWN = _part("text/html; charset=utf-8", f'<p>{WORDS}</p><img src="cid:x">'.encode())
SHOWING = _multi("alternative", PLAIN, SHOWN)
# How mail programs send a picture, and whether a small one is taken: a logo that the text
# shows is not, a picture beside the text is, as every file is.
PICTURES: dict[str, tuple[Callable[[int], bytes], list[str]]] = {
    "Outlook, pasted": (lambda n: _multi("related", SHOWING, _picture(n)), []),
    "Outlook, pasted, with a file": (
        lambda n: _multi("mixed", _multi("related", SHOWING, _picture(n)), PDF),
        ["loss run.pdf"],
    ),
    "Outlook, not said to be inline": (
        lambda n: _multi("related", SHOWING, _picture(n, None)),
        [],
    ),
    "Gmail, in the text": (
        lambda n: _multi("mixed", _multi("related", SHOWING, _picture(n))),
        [],
    ),
    "Apple Mail, formatted": (
        lambda n: _multi("alternative", PLAIN, _multi("related", SHOWN, _picture(n))),
        [],
    ),
    "in the text, sent beside it": (lambda n: _multi("mixed", SHOWING, _picture(n)), []),
    "iPhone, between two lines": (
        lambda n: _multi("mixed", PLAIN, _picture(n, named=False), REGARDS),
        ["roof.jpg"],
    ),
    "attached": (
        lambda n: _multi("mixed", BOTH, _picture(n, "attachment", named=False)),
        ["roof.jpg"],
    ),
}


@pytest.mark.parametrize("shape", PICTURES)
def test_a_photo_is_taken_however_it_is_sent_and_a_logo_in_the_text_is_not(
    shape: str, receive: Callable[..., Any]
) -> None:
    build, with_a_logo = PICTURES[shape]
    taken = {
        size: sorted(d["filename"] for d in receive(build(size))["documents"])
        for size in (6_000, 19_999, 20_000, 400_000)
    }
    photo = sorted({*with_a_logo, "roof.jpg"})
    assert taken == {
        6_000: with_a_logo,
        19_999: with_a_logo,
        20_000: photo,
        400_000: photo,
    }


CANNOT_READ = (
    "Part of this email could not be read here: open it in your mail program, and if a file "
    "is missing, attach it to a new email and upload that email in Intake"
)


def _nested(levels: int) -> bytes:
    part = PDF
    for _ in range(levels):
        part = _multi("mixed", part)
    return part


def test_excessive_nesting_is_said_once() -> None:
    part = _nested(70)
    shown = parse_eml(HEAD + _multi("mixed", PLAIN, part, part))
    assert shown.notes == [CANNOT_READ]
    assert shown.subject == "Loss runs"


def test_upload_explains_when_the_reader_cannot_unfold_an_email(
    inbox: Inbox, upload: Callable[..., Any]
) -> None:
    answer = upload(inbox.standard.model_copy(update={"data": _too_nested(300)}), expect=422)
    assert answer["detail"] == (
        "This email cannot be read here: it holds too many emails or parts inside one another"
    )


def test_the_mailbox_sets_aside_an_email_it_cannot_unfold_and_takes_the_next(
    tmp_path: Path, inbox: Inbox, db: Session
) -> None:
    nested_email = _too_nested(300)
    (tmp_path / "first.eml").write_bytes(nested_email)
    (tmp_path / "second.eml").write_bytes(inbox.standard.data)
    mailbox = DirectoryMailbox(tmp_path)
    organisation = db.scalars(select(Organisation)).one()
    (received,) = poll.poll_once(db, mailbox, organisation)
    assert (
        db.get_one(InboundEmail, received).sha256 == hashlib.sha256(inbox.standard.data).hexdigest()
    )
    assert not list(mailbox.fetch())
    assert (tmp_path / "processed/first.eml").read_bytes() == nested_email


def test_a_forward_keeps_its_headers_and_original_file_when_a_header_has_a_zero_character(
    inbox: Inbox, upload: Callable[..., Any], model: Any, db: Session
) -> None:
    original = parse_eml(inbox.standard.data)
    inner = (
        HEAD.replace(b"Tamsin Ure", b"=?utf-8?Q?Tamsin=00_Ure?=")
        .replace(
            b"tamsin.ure@hollowell-brokers.example",
            original.sender.encode().replace(b"@", b"\x00@"),
        )
        .replace(b"Loss runs", b"\x00" + original.subject.encode())
    )
    raw = (
        b"From: priya.\x00venkataraman@quillfeather.example\r\n"
        b"To: sub\x00missions@quillfeather.example\r\nSubject: FW: Loss runs\r\n"
        b"Message-ID: <for\x00ward@quillfeather.example>\r\n"
        b"Content-Type: message/rfc822\r\n\r\n"
        + inner
        + b"In-Reply-To: <pre\x00vious@broker.example>\r\n"
        b"References: <fir\x00st@broker.example> <previous@broker.example>\r\n" + PLAIN
    )
    shown = upload(inbox.standard.model_copy(update={"data": raw}))
    assert shown["subject"] == original.subject and shown["sender_name"] == "Tamsin Ure"
    assert shown["sender"] == original.sender and len(shown["submissions"]) == 1
    assert shown["forwarded_by"] == "priya.venkataraman@quillfeather.example"
    saved = db.get_one(InboundEmail, shown["id"])
    assert saved.recipient == "submissions@quillfeather.example"
    assert saved.message_id == "<forward@quillfeather.example>"
    assert saved.in_reply_to == "<previous@broker.example>"
    assert saved.references == ["<first@broker.example>", "<previous@broker.example>"]
    assert storage.get_store().get(saved.storage_key) == raw


SENDER = "tamsin.ure@hollowell-brokers.example"
TO = "submissions@quillfeather.example"
LONG_ADDRESS = "agency." * 47 + "office@broker.example"
LONG_ID = "<" + "thread." * 75 + "first@broker.example>"
TEAM = "Tamsin Ure and " + "the Commercial Accounts Team, " * 8 + "East"
THREAD = [f"<message-{i}@broker.example>" for i in range(50)]
DATE = b"Mon, 16 Nov 2026 10:00:00 +0000"
FORWARD = HEAD.replace(b"Loss runs", b"FW: Loss runs")
ENCODED = HEAD.replace(b"Loss runs", b"=?utf-8?Q?Loss_runs?=")
CLEAN = b"X-Copy: 3\r\n" + HEAD + PLAIN


class _TwoAtATime(DirectoryMailbox):
    def fetch(self) -> Iterator[MailboxMessage]:
        return islice(super().fetch(), 2)


MAIL: dict[str, tuple[bytes, dict[str, Any]]] = {
    "agency": (
        HEAD.replace(b"Tamsin Ure", f'"{TEAM}"'.encode()).replace(
            TO.encode(), ", ".join([TO, *(f"team{i}@broker.example" for i in range(40))]).encode()
        )
        + f"References: {' '.join(THREAD)}\r\n".encode()
        + PLAIN,
        {"sender_name": TEAM[:200], "recipient": TO, "references": THREAD},
    ),
    "sender": (
        HEAD.replace(SENDER.encode(), LONG_ADDRESS.encode()) + PLAIN,
        {"sender": LONG_ADDRESS[:320]},
    ),
    "to": (
        HEAD.replace(TO.encode(), LONG_ADDRESS.encode()) + PLAIN,
        {"recipient": LONG_ADDRESS[:320]},
    ),
    "forwarded": (
        FORWARD.replace(SENDER.encode(), LONG_ADDRESS.encode()) + FORWARDED,
        {"forwarded_by": LONG_ADDRESS[:320], "sender": SENDER},
    ),
    "id": (HEAD + f"Message-ID: {LONG_ID}\r\n".encode() + PLAIN, {"message_id": LONG_ID[:500]}),
    "reply": (
        HEAD + f"In-Reply-To: {LONG_ID}\r\n".encode() + PLAIN,
        {"in_reply_to": LONG_ID[:500]},
    ),
    "thread": (
        HEAD + f"References: {LONG_ID}\r\n".encode() + PLAIN,
        {"references": [LONG_ID[:500]]},
    ),
    "early": (HEAD.replace(DATE, b"1 Jan 1970 00:00:00 +0100") + PLAIN, {"received_at": None}),
    "undated": (HEAD.replace(DATE, b"31 Dec 9999 00:00:00 +0000") + PLAIN, {"received_at": None}),
    "out of range": (
        HEAD.replace(DATE, b"31 Dec 9999 23:59:00 -0100") + PLAIN,
        {"received_at": None},
    ),
    "clock ahead": (
        HEAD.replace(DATE, b"1 Jan 9999 00:30:00 +0100") + PLAIN,
        {"received_at": datetime(9998, 12, 31, 23, 30, tzinfo=UTC)},
    ),
    "clock behind": (
        HEAD.replace(DATE, b"1 Jan 1970 01:00:00 +0100") + PLAIN,
        {"received_at": datetime(1970, 1, 1, tzinfo=UTC)},
    ),
    **{
        codec: (HEAD + _part(f"text/plain; charset={codec}", words.encode()), {"body": words})
        for codec, words in (
            ("unicode_escape", r"office\team"),
            ("raw_unicode_escape", r"office\u0041"),
            ("punycode", "office-"),
            ("idna", "xn--caf-dma"),
            ("charmap", "Café"),
        )
    },
    "attachment": (
        FORWARD + _multi("mixed", PLAIN, PDF, FORWARDED.split(b"\r\n\r\n")[0] + b"\r\n\r\nNotes"),
        {"sender": SENDER, "subject": "FW: Loss runs", "body": WORDS, "forwarded_by": None},
    ),
    "From": (
        ENCODED.replace(b">", b">, Team <team@broker.example>") + PLAIN,
        {"sender": SENDER, "sender_name": "Tamsin Ure", "subject": "Loss runs"},
    ),
    "To": (ENCODED + PLAIN, {"recipient": TO, "subject": "Loss runs"}),
    "Content-Disposition": (
        HEAD
        + _multi(
            "mixed", PLAIN, _part("text/plain", b"Payroll", "Content-Disposition: attachment")
        ),
        {"body": WORDS},
    ),
    "Subject": (HEAD + PLAIN, {"subject": "Loss runs"}),
    "text": (
        HEAD + _multi("mixed", PLAIN, PDF),
        {
            "subject": "Loss runs",
            "body": WORDS,
            "sender": SENDER,
            "sender_name": "Tamsin Ure",
            "forwarded_by": "office@broker.example",
            "recipient": TO,
            "message_id": "<this>",
            "in_reply_to": "<last>",
            "references": ["<last>"],
        },
    ),
}


def _reader(case: str, monkeypatch: pytest.MonkeyPatch) -> None:
    # Exercise the two readers' failure modes independently of the Python and PDF versions.
    errors = {
        "From": IndexError(),
        "To": UnicodeEncodeError("ascii", "é", 0, 1, "To"),
        "Subject": LookupError(),
        "Content-Disposition": LookupError(),
    }
    if case in errors:
        read = HeaderRegistry.__call__

        def header(self: HeaderRegistry, name: str, value: str) -> Any:
            if name == case:
                raise errors[case]
            return read(self, name, value)

        monkeypatch.setattr(HeaderRegistry, "__call__", header)
    if case == "text":
        extra = "\udfff\x00\ud800"

        def parsed(data: bytes) -> ParsedEmail:
            email = parse_eml(data)
            if email.attachments:
                for key, value in MAIL[case][1].items():
                    setattr(
                        email, key, [extra + value[0]] if key == "references" else extra + value
                    )
                email.notes = ["Part" + extra + " unread"]
                email.attachments[0].filename = extra + "loss run.pdf"
                email.attachments[0].content_type = "application/" + extra + "pdf"
            return email

        monkeypatch.setattr(pipeline, "parse_eml", parsed)
        monkeypatch.setattr(text, "extract_pages", lambda *args: ["Loss" + extra + "es"])


@pytest.mark.parametrize("route", ["upload", "mailbox"])
@pytest.mark.parametrize("case", MAIL)
@pytest.mark.usefixtures("unrelated")
def test_intake_keeps_what_can_be_read(
    case: str,
    route: str,
    db: Session,
    client: TestClient,
    sign_in: Callable[[str], dict[str, str]],
    tmp_path: Path,
    inbox: Inbox,
    upload: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw, expected = MAIL[case]
    before = datetime.now(UTC)
    originals = [raw]
    with monkeypatch.context() as reader:
        _reader(case, reader)
        if route == "upload":
            upload(inbox.standard.model_copy(update={"data": raw}))
        else:
            originals.extend([b"X-Copy: 2\r\n" + raw, CLEAN])
            for i, data in enumerate(originals):
                (tmp_path / f"{i}.eml").write_bytes(data)
            mailbox = _TwoAtATime(tmp_path)
            assert _check(db, mailbox) == 2
    if route == "mailbox":
        assert _check(db, mailbox) == 1
        assert not list(mailbox.fetch())
    headers = sign_in("constance")
    url = "/api/intake/emails"
    assert client.get(url, headers=headers).json()["total"] == len(originals)
    held = {storage.get_store().get(e.storage_key): e for e in db.scalars(select(InboundEmail))}
    assert set(held) == set(originals)
    for data, email in held.items():
        path = f"{url}/{email.id}"
        page = client.get(path, headers=headers)
        assert page.status_code == 200
        if data == CLEAN:
            assert email.body == WORDS and email.sender == SENDER
        else:
            for key, value in expected.items():
                if key == "received_at" and value is None:
                    assert before <= email.received_at <= datetime.now(UTC)
                else:
                    assert getattr(email, key) == value
            notes = [n["message"] for n in page.json()["attention"]]
            if case == "Content-Disposition":
                assert [d.filename for d in email.documents] == ["attachment-1"]
            if case == "attachment":
                assert sorted(d.filename for d in email.documents) == ["broker.eml", "loss run.pdf"]
                assert (
                    "broker.eml could not be opened as an email; it is kept as a document" in notes
                )
            if case == "text":
                assert "Part unread" in notes
                (doc,) = email.documents
                assert (doc.filename, doc.content_type) == ("loss run.pdf", "application/pdf")
                assert [p.text for p in doc.pages] == ["Losses"]
        assert _delete(client, headers, str(email.id), "Sample").status_code == 200
        assert client.get(path, headers=headers).status_code == 404


@pytest.mark.parametrize("header", ["In-Reply-To", "References"])
def test_a_reply_still_finds_an_email_with_a_long_id(
    header: str,
    inbox: Inbox,
    upload: Callable[..., Any],
    model: Any,
) -> None:
    first, _ = inbox.late_pair
    original = parse_eml(first.data).message_id
    assert original
    opened = upload(
        first.model_copy(update={"data": first.data.replace(original.encode(), LONG_ID.encode())})
    )
    before = len(model.calls)
    reply = HEAD + f"{header}: {LONG_ID}\r\n".encode() + PLAIN
    late = upload(first.model_copy(update={"data": reply}))
    assert late["kind"] == "follow_up"
    assert late["submissions"][0]["id"] == opened["submissions"][0]["id"]
    assert "email.read" not in model.calls[before:]


def test_an_attached_message_keeps_its_bytes() -> None:
    original = HEAD + _multi("mixed", PLAIN, PDF)
    (file,) = parse_eml(HEAD + _multi("mixed", PLAIN, FORWARDED)).attachments
    assert file.data == original


TOWNS = "Café Montréal, Zoë\u2019s Tile"


@pytest.mark.parametrize(
    ("declared", "data"),
    [
        ("text/plain; charset=utf-8", TOWNS.encode()),
        ("text/plain", TOWNS.encode()),
        ("text/plain", TOWNS.encode("cp1252")),
        ("text/plain; charset=us-ascii", TOWNS.encode()),
        ("text/plain; charset=iso-8859-1", TOWNS.encode("cp1252")),
        ("text/plain; charset=utf-8", TOWNS.encode("cp1252")),
        ("text/plain; charset=x-unknown", TOWNS.encode()),
        ("text/plain; charset=utf-16", TOWNS.encode("utf-16")),
    ],
)
def test_the_text_is_read_whatever_it_says_it_is_written_in(declared: str, data: bytes) -> None:
    assert parse_eml(HEAD + _part(declared, data)).body == TOWNS


@pytest.mark.parametrize("written", ["utf-8", "cp1252"])
@pytest.mark.parametrize("declares", ["", "; charset=us-ascii", "; charset=utf-8"])
def test_a_text_file_is_stored_as_it_was_sent_and_shown_with_its_letters(
    written: str, declares: str
) -> None:
    data = f"Location,TIV\r\n{TOWNS},100000\r\n".encode(written)
    part = _part(f"text/csv{declares}", data, 'Content-Disposition: attachment; filename="sov.csv"')
    (file,) = parse_eml(HEAD + _multi("mixed", PLAIN, part)).attachments
    assert file.data == data
    (page,) = extract_pages(file.filename, file.content_type, file.data)
    assert TOWNS in page


def test_a_picture_that_calls_itself_text_shows_no_page() -> None:
    assert extract_pages("scan.txt", "text/plain", b"\xff\xd8\xff\xe0\x00\x10JFIF") == []


def test_a_windows_file_and_its_page_agree() -> None:
    (portion,) = coverage.inspect_source("sov.csv", "text/csv", TOWNS.encode("cp1252"))
    assert portion["status"] == "read"
    assert portion["digest"] == hashlib.sha256(TOWNS.encode()).hexdigest()


def test_the_email_and_stored_schedule_keep_the_brokers_letters(
    receive: Callable[..., Any], client: Any, sign_in: Callable[..., Any]
) -> None:
    data = TOWNS.encode("cp1252")
    shown = receive(
        _multi(
            "mixed",
            _part("text/plain; charset=x-unknown", data),
            _file("sov.csv", "text/csv", data),
        )
    )
    (file,) = shown["documents"]
    content = client.get(f"/api/documents/{file['id']}/content", headers=sign_in("dexter"))
    assert (shown["body"], content.content, file["page_count"]) == (TOWNS, data, 1)


def _outlooks_own(*attributes: tuple[int, bytes]) -> bytes:
    """A winmail.dat of these attributes, each by its level (2 is an attachment's)."""
    written = (
        bytes([level]) + b"\x05\x80\x01\x00" + len(value).to_bytes(4, "little") + value + b"\0\0"
        for level, value in attributes
    )
    return b"\x78\x9f\x3e\x22\x01\x00" + b"".join(written)


BOLD_ONLY = _outlooks_own((1, b"\x02" * 40), (1, b""))
HOLDS_A_FILE = _outlooks_own((1, b"\x02" * 40), (2, b"loss run.pdf\0"))


WINMAIL = (
    "winmail.dat may hold files that cannot be opened here: open the email in your mail "
    "program, attach the files to a new email and upload that email in Intake"
)
ENCRYPTED = (
    "This email is encrypted and cannot be read here: open it in your mail program, copy "
    "it into a new email and upload that email in Intake"
)


@pytest.mark.parametrize(
    ("data", "may"),
    [
        (BOLD_ONLY, False),
        (HOLDS_A_FILE, True),
        (HOLDS_A_FILE[:30], True),  # cut off on the way
        (b"something else", True),
        (b"", True),
    ],
)
def test_outlooks_own_file_shows_whether_it_holds_files(
    receive: Callable[..., Any], data: bytes, may: bool
) -> None:
    file = _file("winmail.dat", "application/octet-stream", data)
    shown = receive(_multi("mixed", PLAIN, file), notes=[WINMAIL] if may else [])
    assert shown["documents"][0]["size_bytes"] == len(data)
    assert shown["status"] == ("needs_review" if may else "processed")


@pytest.mark.parametrize(
    ("file", "says"),
    [
        (_file("mail.dat", "application/ms-tnef", HOLDS_A_FILE), WINMAIL),
        (_file("winmail.dat", "application/octet-stream", BOLD_ONLY), None),
        (_file("smime.p7m", "application/pkcs7-mime", b"\x30\x80"), ENCRYPTED),
    ],
)
def test_a_file_only_a_mail_program_opens_is_kept_and_the_way_round_it_is_said(
    receive: Callable[..., Any], file: bytes, says: str | None
) -> None:
    shown = receive(_multi("mixed", PLAIN, file), notes=[says] if says else [])
    assert len(shown["documents"]) == 1
    assert shown["status"] == ("needs_review" if says else "processed")


def test_a_deep_part_is_named_once_beside_the_files_that_were_read(
    receive: Callable[..., Any],
) -> None:
    shown = receive(_multi("mixed", PLAIN, PDF, _nested(70), _nested(71)), notes=[CANNOT_READ])
    assert [d["filename"] for d in shown["documents"]] == ["loss run.pdf"]
