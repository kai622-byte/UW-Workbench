"""A request to the broker ends when what it names came, or when a person says so; a file with
a follow-up shows where it is (depth contract 4.2 and 15)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from app import listeners
from app.clearance import engine
from app.models import AskItem, Submission
from app.triage import run as triage
from sqlalchemy import event, update
from test_after_a_deletion import GL, File, Office
from test_after_a_deletion import every_cell as every_cell
from test_after_a_deletion import office as office
from test_drafts import _periods
from test_ingestion import key as key
from test_needs_you import Book
from test_needs_you import book as book

AUTO = "commercial_auto"
BY_LINE = "Loss runs by line of business"
ALL_LINES = f"{BY_LINE}, with the policy periods for each line"
YEARS = (2022, 2023, 2024, 2025, 2026)
NOTE = "Loss run needs to be by line of business: it gives no policy periods by line"
Row = dict[str, Any]


class Desk:
    """One underwriter's file, its papers and what the pages say."""

    file: Submission

    def __init__(self, office: Office, arrived: list[listeners.Pending]) -> None:
        self.office, self.arrived = office, arrived

    def opens(self, *files: File, lines: tuple[str, ...]) -> None:
        self.file = self.office.opens(*files, lines=lines)

    def post(self, path: str, **data: Any) -> Row:
        response = self.office.client.post(
            f"/api/submissions/{self.file.id}/{path}", headers=self.office.headers, json=data
        )
        assert response.is_success, response.text
        self.office.db.expire_all()
        result: Row = response.json()
        return result

    def adds(self, *files: File) -> None:
        """A later paper: the tests' rows all have one time, so the earlier ones go back."""
        db = self.office.db
        db.execute(
            update(AskItem)
            .where(AskItem.submission_id == self.file.id)
            .values(
                created_at=AskItem.created_at - timedelta(hours=1), updated_at=AskItem.updated_at
            )
        )
        db.commit()
        self.arrived.clear()
        self.office.adds(self.file, *files)
        db.commit()
        for job in self.arrived:
            if job.submission_id == self.file.id and job.target.startswith("app.risk.ask:"):
                listeners.resolve(job.target)(db, self.file, job.payload)

    def asks(self) -> str:
        """The next draft's text."""
        before = {draft["id"] for draft in self.page("/drafts")["drafts"]}
        drafts = self.post("drafts", template="missing_information")["drafts"]
        (body,) = [draft["body"] for draft in drafts if draft["id"] not in before]
        return str(body)

    def request(self, about: str) -> Row:
        (found,) = [i for i in self.page("/ask")["items"] if about in i["label"]]
        return found  # type: ignore[no-any-return]

    def to_request(self) -> list[str]:
        return [m["label"] for m in self.page("/ask")["missing"] if not m["asked_on"]]

    def page(self, suffix: str = "") -> Row:
        self.office.db.expire_all()
        return self.office.page(self.file, suffix)

    def notes(self) -> list[str]:
        return [note["message"] for note in self.page()["attention"]]

    def log(self) -> list[str]:
        return [entry["summary"] for entry in self.office.log(self.file)]


@pytest.fixture
def desk(
    office: Office,
    every_cell: None,
    monkeypatch: pytest.MonkeyPatch,
) -> Desk:
    arrived: list[listeners.Pending] = []
    monkeypatch.setattr(listeners, "mode", "inline")
    monkeypatch.setattr(listeners, "run", arrived.append)
    return Desk(office, arrived)


def combined(desk: Desk) -> File:
    """A loss run with a policy period and no line."""
    return _periods(desk.office, 2023, line="")


def by_line(desk: Desk, line: str) -> File:
    return _periods(desk.office, *YEARS, line=line)


def test_a_request_by_line_names_the_lines_left_and_ends_with_the_last(desk: Desk) -> None:
    desk.opens(combined(desk), lines=(GL, AUTO, "property"))
    assert f"- {ALL_LINES}\n" in desk.asks()
    assert desk.request(BY_LINE)["label"] == ALL_LINES
    desk.adds(by_line(desk, GL))
    assert (
        desk.request(BY_LINE)["label"]
        == f"{BY_LINE}: still missing for commercial auto and property"
    )
    assert len(desk.notes()) == 1
    desk.adds(by_line(desk, AUTO))
    left = f"{BY_LINE}: still missing for property"
    assert desk.request(BY_LINE)["label"] == left
    assert f"- {left}\n" in desk.asks()
    assert left not in desk.to_request()
    first = desk.request(BY_LINE)
    desk.adds(by_line(desk, "property"))
    ended = desk.request(BY_LINE)
    assert (ended["id"], ended["label"]) == (first["id"], ALL_LINES)
    assert ended["received_by"] == "email"
    assert f"Received what was asked for: {ALL_LINES}" in desk.log()
    assert desk.notes() == [] and not [w for w in desk.to_request() if BY_LINE in w]


def test_a_dropped_line_is_not_waited_for(desk: Desk, book: Book) -> None:
    desk.opens(combined(desk), lines=(GL, AUTO))
    desk.asks()
    desk.adds(by_line(desk, GL))
    assert desk.request(BY_LINE)["label"].endswith("still missing for commercial auto")
    engine.run(desk.office.db, desk.file)
    book.post(desk.file, "clearance/clear-without-minimum", reason="Broker confirmed by phone")
    triage.triage(desk.office.db, desk.file)
    book.post(desk.file, "assign", underwriter_id=str(book.uw.id))
    before = desk.notes()
    (request,) = [n for n in before if n.endswith(NOTE)]
    book.post(desk.file, "triage/drop-line", line=AUTO, reason="No longer wanted")
    assert desk.notes() == [n for n in before if n != request]
    assert BY_LINE not in " ".join(desk.to_request())


def test_a_paper_that_repeats_what_the_file_holds_ends_its_request(desk: Desk) -> None:
    """No value changes, so only the reading of the paper can say that it came."""
    desk.opens(by_line(desk, GL), lines=(GL,))
    desk.asks()
    asked = desk.request("Application")
    desk.adds(desk.office.application(submission__lines="General Liability"))
    ended = desk.request("Application")
    assert (ended["id"], ended["received_by"]) == (asked["id"], "email")


@pytest.fixture
def mine(desk: Desk, book: Book) -> Desk:
    """A file of Priya's with a combined loss run."""
    desk.opens(combined(desk), lines=(GL, AUTO))
    book.post(desk.file, "assign", underwriter_id=str(book.uw.id))
    desk.office.headers = book.reader
    return desk


def waits(mine: Desk, book: Book) -> int:
    """How many things the list, the brief and the manager's column say to look at."""
    row, entry = book.row(mine.file), book.entry(mine.file)
    marks = [mark["text"] for mark in entry["marks"] if mark["kind"] == "attention"]
    said = [words for words in (row["title"], *row["also"]) if "attention" in words]
    assert marks == said and bool(marks) == bool(entry["attention"])
    team = book.picture(manager=True)["team"]["underwriters"]
    needs = next(r["needs_them"] for r in team if r["user_id"] == str(book.uw.id))
    assert needs == sum(f["group"] == "needs_you" for f in book.queue()["files"])
    return int(entry["attention"])


def test_the_file_leaves_needs_you_with_the_last_line(mine: Desk, book: Book) -> None:
    mine.asks()
    assert waits(mine, book) == 1
    assert book.row(mine.file)["text"] == mine.notes()[0]
    mine.adds(by_line(mine, GL))
    assert waits(mine, book) == 1
    mine.adds(by_line(mine, AUTO))
    assert waits(mine, book) == 0
    assert book.row(mine.file)["group"] == "moving"
    # A line asked for later has no loss run yet. The papers ended the request, not a person.
    mine.office.corrects(mine.file, "lines", [GL, AUTO, "property"])
    assert waits(mine, book) == 1
    assert mine.notes()[0].endswith(NOTE)


def test_more_files_with_a_combined_loss_run_ask_the_database_no_more_often(
    desk: Desk,
    book: Book,
) -> None:
    statements: list[str] = []

    def note(conn: Any, cursor: Any, statement: str, *_: Any) -> None:
        statements.append(statement)

    counts = []
    connection = book.db.connection()
    event.listen(connection, "before_cursor_execute", note)
    try:
        for _ in range(3):
            desk.opens(combined(desk), lines=(GL, AUTO))
            book.post(desk.file, "assign", underwriter_id=str(book.uw.id))
            book.db.expire_all()
            statements.clear()
            book.queue()
            counts.append(len(statements))
    finally:
        event.remove(connection, "before_cursor_execute", note)
    assert len(set(counts)) == 1
