"""What brings a file back to its underwriter until they open it (depth contract 15, F3)."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from app import llm
from app.ai_check import check
from app.config import get_settings
from app.main import app
from app.models import (
    Brief,
    Event,
    InboundEmail,
    Submission,
    User,
)
from app.tick import standing
from app.tick.shapes import brief_out
from sqlalchemy import func, select, update
from test_after_a_deletion import File, Office
from test_after_a_deletion import office as office
from test_after_a_hand_off import Desk
from test_ai_check import PLAYBOOK_TASK, SUMMARY_TASK, Later, Model, Page
from test_ai_check import ai as ai
from test_needs_you import Book
from test_needs_you import book as book
from test_sorted_emails import _written
from uw_evals.agent_replay import skill_files

Row = dict[str, Any]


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


# -- the order, and the brief ----------------------------------------------------------------


def test_the_newest_comes_first_a_file_given_to_them_after_and_then_the_work(
    reader: Reader,
) -> None:
    book, names = reader.book, {}

    def another(name: str, number: int) -> None:
        reader.takes(book.file(number))
        reader.given(book.uw)
        names[str(reader.file.id)] = name

    names[str(reader.file.id)] = "Checked"
    checked = reader.file
    another("Due", 44)
    reader.file.effective_date = reader.day + timedelta(days=3)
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
    another("Given", 7)
    order = ["Emailed", "Checked", "Replied", "Given", "Due", "Failed, seen", "Works", "Waits"]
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
