"""What brings a file back to its underwriter until they open it (depth contract 15, F3)."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest
import time_machine
from app import activity, llm, tick
from app.ai_check import check
from app.clearance import engine
from app.config import get_settings
from app.enums import EventActor, EventKind, ScoreState, Stage
from app.main import app
from app.models import (
    AiCheck,
    Brief,
    Document,
    Event,
    InboundEmail,
    Score,
    Submission,
    User,
)
from app.queue import needs_you
from app.tick import standing
from app.tick.shapes import brief_out
from app.workflow import OPEN_STAGES
from sqlalchemy import event, func, select, update
from test_after_a_deletion import ALDER, BIRCH, File, Office
from test_after_a_deletion import office as office
from test_after_a_hand_off import NOTHING, Desk
from test_after_a_hand_off import asked_behind_a_gateway_too as asked_behind_a_gateway_too
from test_ai_check import PLAYBOOK_TASK, SUMMARY_TASK, Later, Model, Page
from test_ai_check import ai as ai
from test_needs_you import Book
from test_needs_you import book as book
from test_requests_that_end import scores_the_book
from test_sorted_emails import _written
from uw_evals.agent_replay import skill_files
from uw_synth.documents.model import RenderedEmail
from uw_synth.documents.package import forward

Row = dict[str, Any]
RESTS: tuple[str, str, list[str]] = ("moving", "In review", [])


class Reader(Desk):
    """Priya's file, what others do on it, and what her list says of it."""

    replay: Callable[..., Any]
    ai: Model

    def __init__(self, book: Book, office: Office, file: Submission) -> None:
        super().__init__(book, office, file)
        last = book.db.scalar(select(func.max(Event.occurred_at)))
        assert last
        while self.day <= last.date():
            self.day += timedelta(weeks=1)
        self.takes(file)

    def takes(self, file: Submission) -> Submission:
        """Nothing is due on it."""
        self.file = file
        file.effective_date = self.day + timedelta(days=50)
        file.cleared_until = self.day + timedelta(days=60)
        return file

    def waits(self, thing: str = "loss runs") -> None:
        self.book.post(self.file, "waiting-on", party="broker", thing=thing)

    def papers(self, count: int) -> list[File]:
        """They say what the file says."""
        name = self.file.insured.legal_name
        return [self.office.application(insured__legal_name=name) for _ in range(count)]

    def comes(
        self,
        *papers: File,
        by: str = "dexter",
        sorted_by: str = "dexter",
        wrap: Callable[[bytes], bytes] = bytes,
    ) -> uuid.UUID:
        """An email nobody can place: one person uploads it, one ties it to the file."""
        email = self.uploads({}, papers=papers, by=by, wrap=wrap)
        self.office.headers = self.book.sign_in(sorted_by)
        self.office.sort(email, kind="follow_up", submission_id=str(self.file.id))
        return uuid.UUID(email["id"])

    def uploads(
        self,
        *read: Row,
        papers: Any = (),
        by: str = "dexter",
        wrap: Callable[[bytes], bytes] = bytes,
    ) -> Row:
        """`read`: what a model reads of each file the email is about."""
        office = self.office
        office.headers = self.book.sign_in(by)
        nothing = {"insured_name": "", "lines": [], "effective_date": "", "attachments": [],
                   "existing_reference": "", "expiring_premiums": []}  # fmt: skip
        office.said = {
            "kind": "follow_up",
            "confidence": 0.95 if any(read) else 0.15,
            "reason": "It says so",
            "submissions": [nothing | entry for entry in read],
        }
        assert office.sender
        raw = _written(str(office.sender.email), f"Papers {next(office.numbers)}", *papers)
        sent = self.book.client.post(
            "/api/intake/emails",
            headers=office.headers,
            files={"file": ("m.eml", wrap(raw), "message/rfc822")},
        )
        assert sent.status_code == 201, sent.text
        # The database keeps a date of its own.
        self.book.db.execute(
            update(InboundEmail)
            .where(InboundEmail.id == uuid.UUID(sent.json()["id"]))
            .values(created_at=datetime.now(UTC))
        )
        return office.shown(sent.json()["id"])

    def checks(
        self,
        recording: str = "main.json",
        *fails: str,
        parts: Any = None,
        by: str = "priya",
        ends: bool = True,
    ) -> Page:
        """An AI check: what the agents replay, and which other parts answer with an error.
        One that does not end stays as the click left it."""
        self.replay(recording)
        if not ends:
            app.dependency_overrides[check.get_scheduler] = Later
        self.ai.fails = set(fails)
        page = Page(self.book.client, self.book.sign_in(by), self.file)
        pressed = page.press(parts, again=parts is not None)
        assert pressed.status_code == 202, pressed.text
        return page

    def news(self) -> tuple[str, str]:
        """The reason and what came of it, of something new; the brief and the manager agree."""
        self.says()
        row = self.book.row(self.file)
        assert row["new"] and row["group"] == "needs_you"
        assert datetime.fromisoformat(row["at"]) <= datetime.now(UTC)
        return row["title"], row["text"]

    def written(self) -> Row:
        """The file in the brief as it stands, not written again."""
        files = self.book.picture()["files"]
        return next(f for f in files if f["submission_id"] == str(self.file.id))

    def others(self) -> list[User]:
        users = self.book.db.scalars(select(User).where(User.is_active))
        return [u for u in users if u.id != self.book.uw.id]

    def given(self, to: User | None) -> None:
        """A manager gives the file to somebody, who has not looked at it since."""
        done = self.book.client.post(
            f"/api/submissions/{self.file.id}/assign",
            headers=self.book.sign_in("constance"),
            json={"underwriter_id": str(to.id) if to else None},
        )
        assert done.is_success, done.text

    def also(self) -> list[str]:
        also: list[str] = self.book.row(self.file)["also"]
        return also


@pytest.fixture
def reader(
    book: Book,
    office: Office,
    ai: Model,
    agent_replay: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[Reader]:
    """One stand-in reads the papers, another works the AI check."""

    def structured(*, task: str, **request: Any) -> llm.Reply:
        model: Any = ai if task in (PLAYBOOK_TASK, SUMMARY_TASK) else office
        reply: llm.Reply = model.structured(task=task, **request)
        return reply

    both = SimpleNamespace(model="stand-in", structured=structured)
    monkeypatch.setattr(llm, "get_client", lambda: both)
    skill_files(book.db)
    made = Reader(book, office, book.assign(41))
    made.replay, made.ai = agent_replay, ai
    with made.later(0):
        yield made


# -- the broker's answer ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("papers", "came"),
    [
        (2, "2 documents arrived"),
        (1, "1 document arrived"),
        (0, "an answer without a document"),
    ],
)
def test_the_brokers_answer_is_news_until_the_file_is_opened(
    reader: Reader, papers: int, came: str
) -> None:
    reader.waits()
    reader.comes(*reader.papers(papers))
    assert reader.news() == ("Broker replied", f"You waited for loss runs · {came}")
    # Another person's look says nothing and takes nothing from its underwriter.
    assert reader.opens("constance") == NOTHING
    assert reader.news()[0] == "Broker replied"
    assert reader.opens() == NOTHING | {"replied": True, "documents": papers}
    assert reader.opens() == NOTHING
    assert reader.says() == RESTS


@pytest.mark.parametrize("second_look", ["answers", "fails", "is off", "has nothing to look at"])
def test_an_answer_is_news_from_when_its_documents_were_read(
    reader: Reader, monkeypatch: pytest.MonkeyPatch, second_look: str
) -> None:
    """The wait ends when the email is placed. Whoever opens the file while its papers are
    still being read, or their values looked at a second time, sees none of them."""
    office, opened = reader.office, []
    structured = office.structured

    def slow(*, task: str, **request: Any) -> llm.Reply:
        if task not in ("email.read", "document.classify"):
            assert reader.file.waiting is None
            reader.opens()
            opened.append(task)
            if task == "judge.critical" and second_look == "fails":
                raise llm.ModelError("the answer was cut off")
            if task == "judge.critical" and second_look == "is off":
                raise llm.ModelUnavailable("no model")
        return structured(task=task, **request)

    monkeypatch.setattr(office, "structured", slow)
    (paper,) = reader.papers(1)
    if second_look == "has nothing to look at":
        paper = office.application(insured__dba="Office")
    reader.waits()
    reader.comes(paper)
    assert ("judge.critical" in opened) == (second_look != "has nothing to look at") and opened
    assert reader.news() == ("Broker replied", "You waited for loss runs · 1 document arrived")
    reader.opens()
    assert reader.says() == RESTS


def test_reading_a_paper_again_brings_no_news(reader: Reader) -> None:
    office = reader.office
    (paper,) = reader.papers(1)
    reading = office.read.pop(paper[0])
    office.read[paper[0]] = (reading[0], {"cells": "cut off"})
    reader.waits()
    email = reader.comes(paper)
    assert reader.news()[0] == "Broker replied"
    reader.opens()
    (shown,) = office.shown(email)["documents"]
    assert shown["latest_run"]["status"] == "failed"
    office.read[paper[0]] = reading
    again = reader.book.client.post(f"/api/documents/{shown['id']}/extract", headers=office.headers)
    assert again.status_code == 202
    assert office.shown(email)["documents"][0]["latest_run"]["status"] == "succeeded"
    assert reader.says() == RESTS


def test_an_answer_deleted_since_says_nothing_it_cannot_know(reader: Reader) -> None:
    reader.waits()
    email = reader.comes()
    reader.office.deletes(email)
    assert reader.news() == ("Broker replied", "")
    assert reader.opens() == NOTHING | {"replied": True}


@pytest.mark.parametrize(("papers", "came"), [(0, ""), (1, " · 1 document arrived")])
def test_beside_a_deleted_answer_one_without_a_document_says_no_number(
    reader: Reader, papers: int, came: str
) -> None:
    """The deleted one may have brought some."""
    reader.waits()
    email = reader.comes(*reader.papers(2))
    reader.waits("a drawing")
    reader.comes(*reader.papers(papers))
    reader.office.deletes(email)
    assert reader.news() == ("Broker replied", f"You waited for a drawing{came}")
    assert reader.opens() == NOTHING | {"replied": True, "documents": papers or None}


@pytest.mark.parametrize(
    ("asked", "said"),
    [
        (["loss runs", "a statement of values"], "loss runs and a statement of values"),
        (["loss runs", "payroll", "a drawing"], "loss runs, payroll and a drawing"),
        (["loss runs", "loss runs"], "loss runs"),
    ],
)
def test_every_answer_since_the_last_look_is_told(
    reader: Reader, asked: list[str], said: str
) -> None:
    before = datetime.now(UTC)
    for papers, thing in enumerate(asked, 1):
        reader.waits(thing)
        before = datetime.now(UTC)
        reader.comes(*reader.papers(papers))
    count = sum(range(len(asked) + 1))
    assert reader.news() == ("Broker replied", f"You waited for {said} · {count} documents arrived")
    assert reader.also() == []
    # The time of the newest.
    assert datetime.fromisoformat(reader.book.row(reader.file)["at"]) > before
    assert reader.opens() == NOTHING | {"replied": True, "documents": count}
    assert reader.says() == RESTS


def test_an_answer_they_have_seen_is_not_told_with_the_next(reader: Reader) -> None:
    reader.waits()
    reader.comes(*reader.papers(2))
    reader.opens()
    reader.waits("a drawing")
    reader.comes(*reader.papers(1))
    assert reader.news() == ("Broker replied", "You waited for a drawing · 1 document arrived")
    assert reader.also() == []


def test_a_later_wait_hides_no_answer(reader: Reader) -> None:
    """Even of an email they forwarded themselves, which without the wait is no news."""
    reader.waits()
    reader.comes(*reader.papers(1), by="priya")
    reader.waits("a signature")
    reader.book.post(reader.file, "waiting-on/clear", note="Signed")
    assert reader.news() == ("Broker replied", "You waited for loss runs · 1 document arrived")
    assert reader.opens() == NOTHING | {"replied": True, "documents": 1}


def test_an_earlier_answer_read_only_now_is_no_email_nobody_waited_for(reader: Reader) -> None:
    """Its paper could not be sorted by itself, and the next answer came first."""
    office = reader.office
    (paper,) = reader.papers(1)
    office.read[paper[0]] = ("other", office.read[paper[0]][1])
    reader.waits()
    reader.comes(paper)
    reader.waits("a drawing")
    reader.comes()
    reader.opens()
    found = reader.book.db.scalars(select(Document.id).where(Document.filename == paper[0])).one()
    done = reader.book.client.post(
        f"/api/documents/{found}/type",
        headers=reader.book.sign_in("dexter"),
        json={"type": "application"},
    )
    assert done.status_code == 200, done.text
    assert reader.news() == ("Broker replied", "You waited for loss runs · 1 document arrived")
    assert reader.also() == []


def test_a_wait_a_person_ended_is_no_news(reader: Reader) -> None:
    reader.waits()
    reader.comes()
    reader.opens()
    reader.waits("a signature")
    reader.book.post(reader.file, "waiting-on/clear", note="Signed")
    assert reader.says() == RESTS


# -- an email nobody waited for --------------------------------------------------------------


@pytest.mark.parametrize(
    ("brought", "said"),
    [
        ([2], ("Email arrived", "With 2 documents")),
        ([1], ("Email arrived", "With 1 document")),
        ([0], ("Email arrived", "No document for this file")),
        ([1, 0, 2], ("3 emails arrived", "With 3 documents")),
        ([0, 0], ("2 emails arrived", "No document for this file")),
    ],
)
def test_an_email_nobody_waited_for_is_news_until_the_file_is_opened(
    reader: Reader, brought: list[int], said: tuple[str, str]
) -> None:
    before = datetime.now(UTC)
    for papers in brought:
        before = datetime.now(UTC)
        reader.comes(*reader.papers(papers))
    assert reader.news() == said and reader.also() == []
    # The time of the newest.
    assert datetime.fromisoformat(reader.book.row(reader.file)["at"]) > before
    came = {"emails": len(brought), "email_documents": sum(brought)}
    assert reader.opens("constance") == NOTHING
    assert reader.opens() == NOTHING | came
    assert reader.opens() == NOTHING
    assert reader.says() == RESTS


def test_an_email_is_no_news_to_whoever_brought_it(reader: Reader) -> None:
    """Who uploaded, forwarded or sorted it knows of it. To be named among those it was sent
    to does not say that it was read."""
    me = reader.book.uw

    def forwards(raw: bytes) -> bytes:
        original = RenderedEmail(
            filename="m.eml",
            data=raw,
            message_id="<papers@broker.example>",
            expected="follow_up",
            submission_references=[],
            documents=[],
        )
        return forward(original, "outlook", (me.name, me.email.upper())).data

    def names_them(raw: bytes) -> bytes:
        return raw.replace(b"To: submissions@quillfeather.example", b"To: " + me.email.encode())

    reader.comes(*reader.papers(1), by="priya")
    reader.comes(*reader.papers(1), wrap=forwards)
    reader.comes(*reader.papers(1), sorted_by="priya")
    me.email = me.email.capitalize()  # as an account can spell it; an email's is kept small
    reader.book.db.flush()
    assert reader.says() == RESTS
    reader.comes(*reader.papers(1), wrap=names_them)
    assert reader.news()[0] == "Email arrived"


def test_the_email_that_started_the_file_is_no_news(reader: Reader) -> None:
    """Its paper is read after its underwriter opened the file, once somebody says what it is.
    The same paper of a later email is news from then."""
    book, office = reader.book, reader.office

    def is_read_now(paper: File) -> None:
        reader.opens()
        assert reader.says() == ("moving", "Arriving", [])
        found = book.db.scalars(select(Document.id).where(Document.filename == paper[0])).one()
        done = book.client.post(
            f"/api/documents/{found}/type",
            headers=book.sign_in("dexter"),
            json={"type": "application"},
        )
        assert done.status_code == 200, done.text

    def says_too_little(paper: File) -> File:
        office.read[paper[0]] = ("other", office.read[paper[0]][1])
        return paper

    office.headers = book.sign_in("dexter")
    first = says_too_little(office.application(insured__legal_name=ALDER))
    reader.takes(office.opens(first))
    reader.given(book.uw)
    is_read_now(first)
    assert reader.says() == ("moving", "Arriving", [])
    later = says_too_little(*reader.papers(1))
    reader.comes(later)
    is_read_now(later)
    assert reader.news() == ("Email arrived", "With 1 document")


def test_an_email_about_two_files_says_of_each_what_it_brought(reader: Reader) -> None:
    book, first = reader.book, reader.file
    second = reader.takes(book.file(52))
    reader.given(book.uw)
    reader.opens()
    papers = reader.papers(2)
    reader.uploads(
        {"existing_reference": first.reference, "attachments": [name for name, *_ in papers]},
        {"existing_reference": second.reference},
        papers=papers,
    )
    reader.file = first
    assert reader.news() == ("Email arrived", "With 2 documents")
    reader.file = second
    assert reader.news() == ("Email arrived", "No document for this file")


def test_an_email_that_ended_a_wait_is_said_once(reader: Reader) -> None:
    reader.waits()
    reader.comes(*reader.papers(1))
    assert reader.news()[0] == "Broker replied" and reader.also() == []
    reader.comes(*reader.papers(2))
    assert reader.news()[0] == "Broker replied" and reader.also() == ["an email arrived"]
    reader.comes()
    assert reader.news()[0] == "Broker replied" and reader.also() == ["2 emails arrived"]
    answer = {"replied": True, "documents": 1, "emails": 2, "email_documents": 2}
    assert reader.opens() == NOTHING | answer


def test_an_email_the_log_speaks_of_again_is_no_news(reader: Reader) -> None:
    """Only what brings an email to the file says when it came."""
    email = reader.comes(*reader.papers(1))
    reader.opens()
    activity.record(
        reader.book.db,
        organisation_id=reader.book.org.id,
        action="email.looked_at",
        subject_type="inbound_email",
        subject_id=email,
        submission_id=reader.file.id,
        summary="Looked at the email",
        user=reader.others()[0],
    )
    assert reader.says() == RESTS


def test_an_email_counts_from_when_it_was_sorted_and_read(reader: Reader) -> None:
    """One that lay in Intake while the file was opened is news once somebody places it, and
    again none before its documents can be seen."""
    office = reader.office
    (paper,) = reader.papers(1)
    office.read[paper[0]] = ("other", office.read[paper[0]][1])
    lay = reader.uploads({}, papers=[paper])
    reader.opens()
    assert reader.says() == RESTS
    office.headers = reader.book.sign_in("dexter")
    email = office.sort(lay, kind="follow_up", submission_id=str(reader.file.id))
    assert reader.news() == ("Email arrived", "With 1 document")
    reader.opens()
    assert reader.says() == RESTS
    done = reader.book.client.post(
        f"/api/documents/{email['documents'][0]['id']}/type",
        headers=office.headers,
        json={"type": "application"},
    )
    assert done.status_code == 200, done.text
    assert reader.news() == ("Email arrived", "With 1 document")


# -- the AI check ----------------------------------------------------------------------------


def test_an_email_hides_no_other_news_and_comes_before_the_work(reader: Reader) -> None:
    reader.checks("error.json", PLAYBOOK_TASK, SUMMARY_TASK)
    reader.comes(*reader.papers(1))
    assert reader.news()[0] == "AI check failed" and reader.also() == ["an email arrived"]
    assert reader.book.row(reader.file)["failed"]
    reader.opens()
    reader.comes(*reader.papers(1))
    assert reader.news() == ("Email arrived", "With 1 document")
    assert reader.also() == ["the AI check failed"]
    assert not reader.book.row(reader.file)["failed"]


CASUALTY, STAYS = "The casualty agent failed", "the score of {} stays preliminary"


@pytest.mark.parametrize(
    ("checks", "title", "text"),
    [
        ([("main.json", ())], "AI check done", "Score 50, now 35"),
        (
            [("main.json", (SUMMARY_TASK,))],
            "AI check done",
            "Score 50, now 35 · the summary could not be written",
        ),
        (
            [("error.json", (PLAYBOOK_TASK, SUMMARY_TASK))],
            "AI check failed",
            f"T{STAYS.format(50)[1:]}",
        ),
        ([("error.json", ())], "AI check not complete", f"{CASUALTY} · {STAYS.format(35)}"),
        (
            [("cap.json", (PLAYBOOK_TASK,))],
            "AI check not complete",
            "The casualty agent reached its limit of $3.00 and the check against the playbook "
            f"failed · {STAYS.format(50)}",
        ),
        (
            [("error.json", (PLAYBOOK_TASK, SUMMARY_TASK))] * 2,
            "AI check failed",
            f"T{STAYS.format(50)[1:]}",
        ),
        (
            [("error.json", (PLAYBOOK_TASK, SUMMARY_TASK)), ("main.json", ())],
            "AI check done",
            "Score 50, now 35",
        ),
        # Only the agent once more: the documents still were not checked.
        (
            [("main.json", (PLAYBOOK_TASK,)), ("main.json", (), ["casualty"])],
            "AI check not complete",
            f"The check against the playbook failed · {STAYS.format(50)}",
        ),
        # The agent's earlier findings stand, so nothing is missing.
        (
            [("main.json", ()), ("error.json", (), ["casualty"])],
            "AI check done",
            "Score still 35",
        ),
    ],
)
def test_how_the_last_ai_check_ended(
    reader: Reader, checks: list[tuple[Any, ...]], title: str, text: str
) -> None:
    for recording, fails, *parts in checks:
        reader.checks(recording, *fails, parts=parts[0] if parts else None)
    assert reader.news() == (title, text)
    reader.opens()
    # What nobody has yet stays as work, without being new.
    row = reader.book.row(reader.file)
    if title == "AI check done":
        assert title not in str(row) and not row["new"] and not row["failed"]
    else:
        assert (row["title"], row["text"], row["new"], row["failed"]) == (title, text, False, True)


def test_a_paper_that_comes_later_completes_no_check(reader: Reader) -> None:
    reader.checks("main.json", PLAYBOOK_TASK)
    reader.opens()
    reader.comes(*reader.papers(1))
    assert Page(reader.book.client, reader.book.reader, reader.file).view()["gap"] == "documents"
    assert reader.news()[0] == "Email arrived"
    assert reader.also() == ["the AI check is not complete"]


def test_a_check_at_work_waits_and_quiets_the_failure_before_it(reader: Reader) -> None:
    page = reader.checks("error.json", PLAYBOOK_TASK, SUMMARY_TASK)
    assert reader.news()[0] == "AI check failed"
    reader.checks(ends=False)
    row = reader.book.row(reader.file)
    assert reader.says() == ("waiting", "AI check running", [])
    assert (row["text"], row["running"], row["new"]) == ("Started by you", True, False)
    assert datetime.fromisoformat(row["at"]) == datetime.fromisoformat(page.view()["started_at"])
    # What is due is said before it, and the review can end without it.
    reader.file.effective_date = reader.day + timedelta(days=3)
    assert reader.says()[:2] == ("needs_you", "Effective soon")
    assert reader.book.row(reader.file)["running"]
    reader.hands_off()
    assert reader.says() == ("moving", "Ready for rating", [])


def test_a_check_somebody_else_started_names_them(reader: Reader) -> None:
    reader.checks("main.json", by="constance")
    assert reader.news() == (
        "AI check done",
        "Score 50, now 35 · started by Constance Achterberg",
    )


@pytest.mark.parametrize("first", ["the brief", "the list"])
def test_a_check_the_workbench_left_is_ended(reader: Reader, first: str) -> None:
    reader.checks(ends=False)
    assert reader.says()[1] == "AI check running"
    # Its last sign of life has the database's own date.
    at = reader.book.db.scalars(select(AiCheck.started_at)).one()
    reader.book.db.execute(update(AiCheck).values(updated_at=at))
    reader.book.db.expire_all()
    with time_machine.travel(datetime.now(UTC) + check.LEFT_AFTER - timedelta(minutes=1)):
        assert reader.says()[1] == "AI check running"
    with time_machine.travel(datetime.now(UTC) + check.LEFT_AFTER + timedelta(minutes=30)):
        # Whichever is asked first ends it.
        if first == "the brief":
            run = tick.run(reader.book.db, reader.book.org, reader.book.today)
            assert run.jobs["reap_job"] == {"ended": 1}
            entry = reader.written()
            assert [mark["kind"] for mark in entry["marks"]] == ["check_failed"]
            assert (entry["group"], entry["running"]) == ("needs_you", None)
        assert reader.news()[0] == "AI check failed"


def test_switching_on_ends_a_check_left_behind_before_it_waits_for_the_follow_ups(
    reader: Reader,
) -> None:
    """A deletion locks the file first and the follow-ups after it, and so does this: else each
    could wait for the other."""
    book, db = reader.book, reader.book.db
    reader.checks(ends=False)
    at = db.scalars(select(AiCheck.started_at)).one()
    db.execute(update(AiCheck).values(updated_at=at))
    book.write()
    statements: list[str] = []

    def note(conn: Any, cursor: Any, statement: str, *_: Any) -> None:
        statements.append(statement)

    def anew(_: Any) -> None:
        """The closer look sends a request several times, the test's own last (SEND_AGAIN=1).
        One send is judged, not the lock of one against that of the next."""
        statements.clear()

    hooks = book.client.event_hooks["request"]
    with time_machine.travel(datetime.now(UTC) + check.LEFT_AFTER + timedelta(minutes=30)):
        owner = book.sign_in("margarethe")
        for on in (False, True):
            if on:
                run = tick.run(db, book.org, book.today)
                assert run.jobs["reap_job"] == {"ended": 0, "switched_off": 1}
            event.listen(db.connection(), "before_cursor_execute", note)
            hooks.append(anew)
            try:
                done = book.client.put("/api/tick/switch", headers=owner, json={"on": on})
            finally:
                hooks.remove(anew)
                event.remove(db.connection(), "before_cursor_execute", note)
            assert done.is_success, done.text
        # Without another word of the tick, today's brief says how the check ended.
        book.reader = book.sign_in("priya")
        assert [mark["kind"] for mark in reader.written()["marks"]] == ["check_failed"]
    files = [
        n for n, said in enumerate(statements) if "FROM submission" in said and "FOR UPDATE" in said
    ]
    follow_ups = [n for n, said in enumerate(statements) if "pg_advisory_xact_lock" in said]
    assert files and max(files) < min(follow_ups)


@pytest.mark.parametrize(
    ("before", "score", "state", "text"),
    [
        ("50.00", "35.4", ScoreState.SCORED, "score 50, now 35"),
        ("50.00", "49.5", ScoreState.SCORED, "score still 50"),
        ("0.00", "10", ScoreState.SCORED, "score 0, now 10"),
        (None, "50", ScoreState.SCORED, "score now 50"),
        (None, None, ScoreState.NEEDS_INFORMATION, "no score yet: information is missing"),
        ("50.00", "20", ScoreState.DECLINE_SUGGESTED, "the guide still suggests declining"),
    ],
)
def test_the_score_after_a_check(
    before: str | None, score: str | None, state: ScoreState, text: str
) -> None:
    item: Any = SimpleNamespace(score=score and Decimal(score), score_state=state)
    assert needs_you._score(item, before) == text


def test_a_score_of_nothing_is_a_score() -> None:
    item: Any = SimpleNamespace(score=Decimal("0"))
    said = needs_you._news(item, {"kind": "check_failed"})
    assert said == ("AI check failed", ["the score of 0 stays preliminary"])


# -- a file given to them, and their own file triaged ----------------------------------------


def test_a_file_somebody_gave_them_until_they_open_it(reader: Reader) -> None:
    book, file = reader.book, reader.file
    before = next(u for u in reader.others() if u.name.startswith("Halima "))
    reader.given(before)
    reader.opens()  # before it was theirs
    halima = book.sign_in("halima")
    asked = {"party": "broker", "thing": "loss runs"}
    url = f"/api/submissions/{file.id}/waiting-on"
    assert book.client.post(url, headers=halima, json=asked).is_success
    reader.comes(*reader.papers(1))
    reader.given(book.uw)
    # The answer came to the one who had it before.
    assert reader.news() == ("Assigned to you", "By Constance Achterberg")
    assert reader.also() == []
    reader.opens()
    assert reader.says() == RESTS
    # Handed off, it says so to whoever gets it then.
    reader.given(before)
    assert book.client.post(
        f"/api/submissions/{file.id}/hand-off", headers=halima, json={"note": "Ready"}
    ).is_success
    reader.given(book.uw)
    assert reader.news() == ("Assigned to you", "By Constance Achterberg")
    reader.opens()
    assert reader.says() == ("moving", "Ready for rating", [])


@pytest.mark.parametrize("turn", [1, -1])
def test_of_two_events_of_one_moment_the_same_one_always_counts(reader: Reader, turn: int) -> None:
    at, two = datetime.now(UTC), sorted(reader.others(), key=lambda user: user.name)[:2]
    rows = [
        Event(
            id=uuid.UUID(int=number),
            organisation_id=reader.book.org.id,
            kind=EventKind.ASSIGNED,
            occurred_at=at,
            submission_id=reader.file.id,
            actor_type=EventActor.PERSON,
            actor_user_id=user.id,
        )
        for number, user in enumerate(two, 1)
    ]
    for row in rows[::turn]:
        reader.book.db.add(row)
        reader.book.db.flush()
    assert reader.news() == ("Assigned to you", f"By {two[1].name}")


def test_a_file_never_opened_says_so_once_nothing_has_moved(reader: Reader) -> None:
    book = reader.book
    reader.takes(book.file(44))
    reader.given(book.uw)
    assert reader.news()[0] == "Assigned to you"
    with reader.later(7):
        assert reader.says() == ("needs_you", "Nothing has moved", [])
        row = book.row(reader.file)
        assert (row["text"], row["new"]) == (
            "For 5 working days · you have not opened it yet",
            False,
        )
        # Where nothing says so in its place, it stays: here the file waits on the broker.
        reader.waits()
        assert reader.news()[0] == "Assigned to you"


def test_a_file_opened_before_it_was_given_was_not_never_opened(reader: Reader) -> None:
    reader.opens()
    reader.given(None)
    reader.given(reader.book.uw)
    assert reader.news()[0] == "Assigned to you"
    with reader.later(7):
        assert reader.says() == ("needs_you", "Nothing has moved", [])
        assert reader.book.row(reader.file)["text"] == "For 5 working days"


def arrives(reader: Reader, by: str = "dexter", **said: str) -> None:
    """A file that has just come in, with what its application says."""
    office = reader.office
    office.headers = reader.book.sign_in(by)
    paper = office.application(
        insured__legal_name=BIRCH,
        insured__street="12 Birch Way",
        insured__city="Dover",
        insured__state="DE",
        insured__postal_code="19901",
        **said,
    )
    reader.takes(office.opens(paper, name=BIRCH, lines=("general_liability",)))


def is_scored(reader: Reader) -> None:
    """Cleared, looked at by its underwriter, and brought to triage by the next scoring."""
    engine.run(reader.book.db, reader.file)
    reader.opens()
    stages = [reader.file.stage]
    scores_the_book(reader.book)
    assert [*stages, reader.file.stage] == [Stage.CLEARED, Stage.TRIAGED]


def test_their_own_file_triaged(reader: Reader) -> None:
    arrives(reader, insured__sic_code="1711")  # no industry of the appetite guide
    reader.given(reader.book.uw)
    is_scored(reader)
    score = reader.book.db.scalars(
        select(Score).where(Score.submission_id == reader.file.id, Score.is_current)
    ).one()
    # The sample rules leave no value open that no decision needs.
    other = {"label": "Sprinklers", "blocks_decline": False}
    score.factors = {**score.factors, "missing": [other, *score.factors["missing"]]}
    reader.book.db.flush()
    assert reader.news() == ("Information is missing", "Not known yet: industry type")
    assert reader.also() == []
    # The score that counts now, not the one before it.
    reader.changes("sic_code", "1044")
    scores_the_book(reader.book)
    assert reader.news() == ("Ready for your decision", "Cleared and scored")
    assert reader.also() == ["1 item needs attention"]
    reader.opens()
    assert reader.says() == ("needs_you", "1 item needs attention", [])


@pytest.mark.parametrize(
    ("names", "text"),
    [
        (["SIC code"], "not known yet: SIC code"),
        (["Construction (each building)", "Payroll"], "not known yet: construction, payroll"),
        (["A", "Bond", "Claims", "Drivers"], "not known yet: a, bond and 2 more"),
    ],
)
def test_the_values_a_decision_lacks(names: list[str], text: str) -> None:
    item: Any = SimpleNamespace(score=None)
    assert needs_you._news(item, {"kind": "missing", "names": names})[1] == [text]


def test_what_a_rule_gives_was_not_theirs_before(reader: Reader) -> None:
    rules = {"rules": [{"assign_to_user_id": str(reader.book.uw.id)}]}
    done = reader.book.client.put(
        "/api/triage/assignment-rules", headers=reader.book.sign_in("constance"), json=rules
    )
    assert done.is_success, done.text
    arrives(reader)
    is_scored(reader)
    assert reader.news() == ("Assigned to you", "By the assignment rule")
    assert reader.also() == []


def test_a_file_they_took_themselves_is_not_new(reader: Reader) -> None:
    arrives(reader, by="priya", insured__sic_code="1044")
    is_scored(reader)
    reader.book.post(reader.file, "claim")
    assert reader.says() == ("moving", "Not started yet", [])


# -- the order, and the brief ----------------------------------------------------------------


def test_the_newest_comes_first_and_a_file_given_to_them_stands_with_the_work(
    reader: Reader,
) -> None:
    book, names = reader.book, {}

    def another(name: str, number: int, effective: int | None = 30) -> None:
        reader.takes(book.file(number))
        reader.given(book.uw)
        names[str(reader.file.id)] = name
        day = None if effective is None else reader.day + timedelta(days=effective)
        reader.file.effective_date = day
        book.db.flush()

    names[str(reader.file.id)] = "Checked"
    checked = reader.file
    another("Due", 44, 3)
    reader.opens()
    another("Overdue", 8, -2)
    reader.opens()
    another("Failed, seen", 49)
    reader.checks("error.json", PLAYBOOK_TASK)
    reader.opens()
    another("Works", 52)
    reader.checks(ends=False)
    reader.opens()
    another("Waits", 60)
    due = (reader.day + timedelta(days=2)).isoformat()
    book.post(reader.file, "waiting-on", party="broker", thing="loss runs", due_on=due)
    reader.opens()
    another("Replied", 61)
    reader.opens()
    reader.waits()
    reader.comes()
    reader.file = checked
    reader.checks()
    another("Emailed", 6)
    reader.opens()
    reader.comes()
    another("Given", 7, 1)
    another("Given, later", 9, 10)
    another("Given, no date", 10, None)
    order = ["Emailed", "Checked", "Replied", "Overdue", "Given", "Due", "Given, later"]
    order += ["Failed, seen", "Given, no date", "Works", "Waits"]
    assert [names[f["id"]] for f in book.queue()["files"] if f["id"] in names] == order
    book.write()
    files = book.picture()["files"]
    assert [names[f["submission_id"]] for f in files if f["submission_id"] in names] == order


def test_a_stored_brief_names_no_value_and_an_older_one_still_opens(
    reader: Reader, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A brief stays as it was written: the paper that gave a value can be deleted later. In
    an installed copy its files are put in order again when it is read."""
    book = reader.book
    reader.hands_off()
    changed = reader.file
    reader.takes(book.file(44))
    reader.given(book.uw)
    reader.opens()
    reader.waits()
    assert reader.says()[0] == "waiting"
    reader.file = changed
    reader.changes("sic_code", "1731")
    assert reader.says()[1] == "Changed since the hand-off"
    stored = book.db.scalars(
        select(Brief).where(Brief.user_id == book.uw.id, Brief.for_date == reader.day)
    ).one()
    assert "1731" not in str(stored.standing)
    before = [f["submission_id"] for f in stored.standing["files"]]
    monkeypatch.setattr(get_settings(), "installed_org", str(book.org.id))

    def shown() -> list[Row]:
        files: list[Row] = brief_out(book.db, book.uw, reader.day, stored).standing["files"]
        return files

    assert [f["submission_id"] for f in shown()] == before

    # As an earlier version wrote it: whether a file was started, or is checked, is not there.
    old = ("fresh", "running", "assigned_at")
    files = [{k: f[k] for k in f if k not in old} for f in stored.standing["files"]]
    for entry in files:
        entry["marks"] = [{"kind": m["kind"], "text": m["text"]} for m in entry["marks"]]
    stored.standing = {**stored.standing, "files": files}
    book.db.flush()
    groups = [f["group"] for f in shown()]
    assert groups == sorted(groups, key=standing.GROUPS.index)
    assert {f["submission_id"] for f in shown()} == set(before)


@pytest.mark.parametrize(
    ("party", "due", "asked", "waits"),
    [
        ("broker", 3, 0, True),
        ("broker", 1, 1, True),
        ("broker", 1, 2, False),
        ("manager", None, 0, True),
        ("underwriter", None, 0, False),
        (None, None, 0, False),
    ],
)
def test_the_list_says_which_files_can_only_wait(
    reader: Reader, party: str | None, due: int | None, asked: int, waits: bool
) -> None:
    """As the file's own page does: one whose day has passed is the reader's again."""
    if party:
        day = (reader.day + timedelta(days=due)).isoformat() if due else None
        reader.book.post(reader.file, "waiting-on", party=party, thing="it", due_on=day)
    with reader.later(asked):
        assert reader.book.row(reader.file)["waits"] == waits
        page = reader.book.client.get(
            f"/api/submissions/{reader.file.id}/waiting-on", headers=reader.book.reader
        ).json()["current"]
        assert waits == bool(page and not page["overdue"] and page["party"] != "underwriter")


# -- the sample book -------------------------------------------------------------------------


def test_in_the_sample_book_one_file_of_everybody_is_new_to_them(book: Book) -> None:
    held = select(Submission).where(
        Submission.stage.in_(OPEN_STAGES), Submission.assigned_underwriter_id.is_not(None)
    )
    theirs: dict[uuid.UUID, list[str]] = {}
    for file in book.db.scalars(held.order_by(Submission.received_at.desc(), Submission.id)):
        assert file.assigned_underwriter_id
        theirs.setdefault(file.assigned_underwriter_id, []).append(str(file.id))
    assert len(theirs) > 1 and all(len(files) > 1 for files in theirs.values())
    for holder, (newest, *_) in theirs.items():
        book.reader = book.sign_in(book.db.get_one(User, holder).name.split()[0].lower())
        new = [f for f in book.queue()["files"] if f["new"]]
        assert [(f["id"], f["title"]) for f in new] == [(newest, "Assigned to you")]
