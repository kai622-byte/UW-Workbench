"""Email forwarded to the central mailbox, and follow-ups that arrive outside the thread."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from email.message import EmailMessage
from email.utils import format_datetime
from typing import Any

import pytest
from app import llm
from app.intake import reading
from app.intake.emails import parse_eml
from uw_evals.answer_key_model import AnswerKeyModel
from uw_evals.dataset import SampleInbox as Inbox
from uw_synth.documents.package import FORWARDER

Upload = Callable[..., dict[str, Any]]


@pytest.mark.parametrize("style", ["outlook", "gmail", "attachment"])
def test_a_forward_is_read_as_the_original(inbox: Inbox, style: str) -> None:
    original = parse_eml(inbox.standard.data)
    forwarded = parse_eml(inbox.forwarded[style].data)
    assert forwarded.forwarded_by == FORWARDER[1]
    assert forwarded.sender == original.sender
    assert forwarded.sender_name == original.sender_name
    assert forwarded.subject == original.subject
    assert [a.filename for a in forwarded.attachments] == [a.filename for a in original.attachments]
    assert [a.sha256 for a in forwarded.attachments] == [a.sha256 for a in original.attachments]
    # The thread of an inline forward is lost; it is read from the content instead.
    if style != "attachment":
        assert forwarded.in_reply_to is None


def test_a_reply_quoting_earlier_mail_is_not_a_forward() -> None:
    message = EmailMessage()
    message["From"] = "Tamsin Ure <tamsin.ure@hollowell-brokers.example>"
    message["To"] = "submissions@workbench.example"
    message["Subject"] = "RE: New submission: Acme Print LLC"
    message["Date"] = format_datetime(datetime(2026, 11, 10, 9, 0))
    message.set_content(
        "The loss runs are attached.\n\n"
        "________________________________\n"
        "From: Odile Fairweather <odile.fairweather@quillfeather.example>\n"
        "Sent: Monday, November 9, 2026 10:00 AM\n"
        "Subject: New submission: Acme Print LLC\n\n"
        "Could you send the loss runs?"
    )
    parsed = parse_eml(message.as_bytes())
    assert parsed.forwarded_by is None
    assert parsed.sender == "tamsin.ure@hollowell-brokers.example"


def test_a_forwarded_submission_is_opened_for_the_original_broker(
    upload: Upload, model: AnswerKeyModel, inbox: Inbox
) -> None:
    email = upload(inbox.forwarded["outlook"])
    assert email["status"] == "processed", email["attention"]
    assert email["kind"] == "new_submission"
    assert email["forwarded_by"] == FORWARDER[1]
    assert email["sender"] == parse_eml(inbox.standard.data).sender
    assert len(email["submissions"]) == 1


def test_a_follow_up_in_a_new_thread_is_matched_by_its_content(
    upload: Upload, model: AnswerKeyModel, inbox: Inbox
) -> None:
    first, loss_runs = inbox.new_thread_pair
    opened = upload(first)
    assert opened["kind"] == "new_submission"
    calls = len(model.calls)

    late = upload(loss_runs)
    assert late["status"] == "processed", late["attention"]
    assert late["kind"] == "follow_up"
    assert [s["id"] for s in late["submissions"]] == [opened["submissions"][0]["id"]]
    # Not a reply, so the model read it.
    assert "email.read" in model.calls[calls:]


class _Recorder:
    model = "recorder"

    def __init__(self) -> None:
        self.text = ""

    def structured(self, **request: Any) -> llm.Reply:
        self.text = "\n".join(p.text for p in request["parts"])
        return llm.Reply(
            data={"kind": "unrelated", "confidence": 0.9, "reason": "x", "submissions": []},
            model=self.model,
        )


def test_the_reading_sees_broker_dates_and_who_forwarded(monkeypatch: pytest.MonkeyPatch) -> None:
    recorder = _Recorder()
    monkeypatch.setattr(llm, "get_client", lambda: recorder)
    reading.read_email(
        sender="Tamsin Ure <tamsin.ure@hollowell-brokers.example>",
        received="2026-11-12",
        forwarded_by="odile.fairweather@quillfeather.example",
        subject="Loss runs - Acme Print LLC",
        body="Attached.",
        attachments=[],
        open_submissions=[
            {
                "reference": "SUB-2026-00051",
                "insured_name": "Acme Print LLC",
                "effective_date": "2026-12-01",
                "broker": "Hollowell Brokers",
                "first_email": "2026-11-10",
                "last_email": "2026-11-11",
            }
        ],
    )
    assert (
        "- SUB-2026-00051: Acme Print LLC, effective 2026-12-01, broker Hollowell Brokers, "
        "emails received 2026-11-10 to 2026-11-11"
    ) in recorder.text
    assert "Forwarded to the inbox by: odile.fairweather@quillfeather.example" in recorder.text
    assert "Received: 2026-11-12" in recorder.text


def _forward(subject: str, *, plain: str | None = None, html: str | None = None) -> bytes:
    message = EmailMessage()
    message["From"] = "Odile Fairweather <odile.fairweather@quillfeather.example>"
    message["To"] = "submissions@workbench.example"
    message["Subject"] = subject
    message["Date"] = format_datetime(datetime(2026, 11, 9, 10, 0))
    if plain is not None:
        message.set_content(plain)
    else:
        message.set_content(html or "", subtype="html")
    message.add_attachment(
        b"%PDF-1.4 x", maintype="application", subtype="pdf", filename="application.pdf"
    )
    return message.as_bytes()


BROKER = "Tamsin Ure <tamsin.ure@hollowell-brokers.example>"
ORIGINAL_SUBJECT = "New submission: Acme Print LLC"

# Forwards as mail clients write them, beyond the generator's own.
CLIENT_FORWARDS = {
    "outlook, HTML only": _forward(
        f"FW: {ORIGINAL_SUBJECT}",
        html='<div>See below.</div><hr><div id="divRplyFwdMsg"><font><b>From:</b> Tamsin Ure '
        "&lt;tamsin.ure@hollowell-brokers.example&gt;<br><b>Sent:</b> Monday, November 9, "
        f"2026 9:00 AM<br><b>To:</b> Odile<br><b>Subject:</b> {ORIGINAL_SUBJECT}</font></div>"
        "<div>Please quote.</div>",
    ),
    "older outlook, mailto": _forward(
        f"FW: {ORIGINAL_SUBJECT}",
        plain="See below.\n\n-----Original Message-----\n"
        "From: Tamsin Ure [mailto:tamsin.ure@hollowell-brokers.example]\n"
        f"Sent: Monday, November 9, 2026 9:00 AM\nTo: Odile\nSubject: {ORIGINAL_SUBJECT}\n\n"
        "Please quote.",
    ),
    "gmail, no note": _forward(
        f"Fwd: {ORIGINAL_SUBJECT}",
        plain=f"---------- Forwarded message ---------\nFrom: {BROKER}\n"
        f"Date: Mon, Nov 9, 2026 at 9:00 AM\nSubject: {ORIGINAL_SUBJECT}\n"
        "To: <odile@quillfeather.example>\n\nPlease quote.",
    ),
    "apple mail": _forward(
        f"Fwd: {ORIGINAL_SUBJECT}",
        plain=f"Begin forwarded message:\n\nFrom: {BROKER}\nSubject: {ORIGINAL_SUBJECT}\n"
        "Date: November 9, 2026 at 9:00:00 AM EST\nTo: odile@quillfeather.example\n\n"
        "Please quote.",
    ),
}


@pytest.mark.parametrize("client", CLIENT_FORWARDS)
def test_forwards_from_common_mail_clients_are_read_as_the_original(client: str) -> None:
    parsed = parse_eml(CLIENT_FORWARDS[client])
    assert parsed.forwarded_by == "odile.fairweather@quillfeather.example"
    assert parsed.sender == "tamsin.ure@hollowell-brokers.example"
    assert parsed.sender_name == "Tamsin Ure"
    assert parsed.subject == ORIGINAL_SUBJECT
    assert [a.filename for a in parsed.attachments] == ["application.pdf"]
