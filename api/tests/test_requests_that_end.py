"""A request to the broker ends when what it names came, or when a person says so; a file with
a follow-up shows where it is (depth contract 4.2 and 15)."""

from __future__ import annotations

import uuid
from base64 import b64encode
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from typing import Any

import pytest
from app import listeners
from app.clearance import engine
from app.clearance.wording import date_words
from app.enums import RoleKey, Stage
from app.followups.job import follow_up_job
from app.models import AskItem, Document, FollowUp, FollowUpFile, Role, Submission, UserRole
from app.triage import run as triage
from app.workflow import moves
from sqlalchemy import event, select, update
from test_after_a_deletion import ALDER, BIRCH, GL, File, Office
from test_after_a_deletion import every_cell as every_cell
from test_after_a_deletion import office as office
from test_drafts import _periods
from test_ingestion import _post, _small, _submission
from test_ingestion import key as key
from test_needs_you import Book
from test_needs_you import book as book
from uw_synth import Dataset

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

    def adds(self, *files: File) -> uuid.UUID:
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
        email = self.office.adds(self.file, *files)
        self.hears()
        return email

    def hears(self) -> None:
        """The requests are told what has been read, as after the commit."""
        self.office.db.commit()
        for job in self.arrived:
            if job.submission_id == self.file.id and job.target.startswith("app.risk.ask:"):
                listeners.resolve(job.target)(self.office.db, self.file, job.payload)

    def asks(self) -> str:
        """The next draft's text."""
        before = {draft["id"] for draft in self.page("/drafts")["drafts"]}
        drafts = self.post("drafts", template="missing_information")["drafts"]
        (body,) = [draft["body"] for draft in drafts if draft["id"] not in before]
        return str(body)

    def request(self, about: str) -> Row:
        (found,) = [i for i in self.page("/ask")["items"] if about in i["label"]]
        return found  # type: ignore[no-any-return]

    def requests(self, about: str) -> list[Row]:
        """Every request about it, the oldest first."""
        items = [i for i in self.page("/ask")["items"] if about in i["label"]]
        return sorted(items, key=lambda i: (i["asked_on"], i["received_on"] is None))

    def to_request(self) -> list[str]:
        return [m["label"] for m in self.page("/ask")["missing"] if not m["asked_on"]]

    def page(self, suffix: str = "") -> Row:
        self.office.db.expire_all()
        return self.office.page(self.file, suffix)

    def notes(self) -> list[str]:
        return [note["message"] for note in self.page()["attention"]]

    def settled(self) -> list[bool]:
        """Which of the notes a person's mark has settled: they call nobody."""
        return [note["settled"] for note in self.page()["attention"]]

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
    assert (ended["received_by"], ended["by_hand"]) == ("email", None)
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


def test_a_delivered_paper_that_is_read_later_ends_its_request(
    desk: Desk, key: str, dataset: Dataset
) -> None:
    """It came with no email, and repeats what the delivery said itself."""
    office = desk.office
    name, kind, data = office.application(submission__lines="General Liability")
    values: list[Row] = [
        {"path": "insured.legal_name", "value": ALDER},
        {"path": "submission.lines", "value": [GL]},
    ]
    body = _small("read-later", dataset.brokers[0].producers[0].email, values)
    paper = {"name": name, "content_type": kind, "content_base64": b64encode(data).decode()}
    sent = _post(office.client, key, body | {"documents": [paper]})
    desk.file = _submission(office.db, sent.json())
    desk.asks()
    asked = desk.request("Application")
    (document,) = desk.file.documents
    desk.arrived.clear()
    read = office.client.post(
        f"/api/documents/{document.id}/type", headers=office.headers, json={"type": "application"}
    )
    assert read.is_success, read.text
    desk.hears()
    ended = desk.request("Application")
    assert (ended["id"], ended["received_by"]) == (asked["id"], "delivery")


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


def test_marked_as_received_it_ends_and_can_be_asked_again(mine: Desk, book: Book) -> None:
    (note,) = mine.notes()
    with book.on(book.today - timedelta(days=3)):
        mine.office.headers = book.reader
        mine.asks()
        asked = mine.request(BY_LINE)
    mine.office.headers = book.reader

    mine.post(f"ask/{asked['id']}/received")
    still = f"received {date_words(book.today)} by a person. The file still does not have"
    assert mine.request(BY_LINE)["by_hand"] == f"marked as {still} it."
    assert f"Marked as received: {ALL_LINES}" in mine.log()
    assert ALL_LINES not in mine.to_request()
    assert ALL_LINES not in mine.asks()
    assert mine.notes() == [f"{note}. Marked as {still} them."]
    assert mine.settled() == [True]
    assert waits(mine, book) == 0

    mine.post(f"ask/{asked['id']}/again")
    again = mine.request(BY_LINE)
    assert (again["id"], again["asked_on"]) == (asked["id"], asked["asked_on"])
    assert asked["asked_on"] == (book.today - timedelta(days=3)).isoformat()
    assert (again["received_on"], again["by_hand"]) == (None, None)
    assert f"Asked for again: {ALL_LINES}" in mine.log()
    assert mine.notes() == [note]
    assert mine.settled() == [False]
    assert waits(mine, book) == 1


def test_a_combined_loss_run_after_the_mark_counts_again(mine: Desk, book: Book) -> None:
    # PostgreSQL gives this transaction one timestamp. Put the mark between the papers.
    db = mine.office.db
    db.execute(
        update(Document)
        .where(Document.submission_id == mine.file.id)
        .values(
            created_at=Document.created_at - timedelta(hours=2),
            updated_at=Document.updated_at - timedelta(hours=2),
        )
    )
    mine.asks()
    mine.post(f"ask/{mine.request(BY_LINE)['id']}/received")
    db.execute(
        update(AskItem)
        .where(AskItem.submission_id == mine.file.id)
        .values(updated_at=AskItem.updated_at - timedelta(hours=1))
    )
    assert waits(mine, book) == 0
    mine.adds(combined(mine))
    # The note that counts stands first, the one the mark settled below it.
    second, first = mine.notes()
    assert first.endswith("The file still does not have them.")
    assert second.endswith(NOTE)
    assert mine.settled() == [False, True]
    assert waits(mine, book) == 1
    assert book.row(mine.file)["text"] == second

    # So the mark no longer ends the request: it stands again, and is asked once more.
    (old,) = mine.requests(BY_LINE)
    assert (old["received_by"], old["by_hand"]) == ("person", None)
    assert ALL_LINES in mine.to_request()
    again = f"/api/submissions/{mine.file.id}/ask/{{}}/again"
    refused = book.client.post(again.format(old["id"]), headers=book.reader)
    assert refused.status_code == 404
    assert f"- {ALL_LINES}\n" in mine.asks()
    kept, new = mine.requests(BY_LINE)
    assert (kept, new["received_on"]) == (old, None)
    assert ALL_LINES not in mine.to_request()

    # Marked again, both papers are settled. Only the newer request can be opened again.
    mine.post(f"ask/{new['id']}/received")
    assert mine.settled() == [True, True] and waits(mine, book) == 0
    assert ALL_LINES not in mine.to_request() and ALL_LINES not in mine.asks()
    assert [bool(i["by_hand"]) for i in mine.requests(BY_LINE)] == [False, True]
    assert book.client.post(again.format(old["id"]), headers=book.reader).status_code == 404
    mine.post(f"ask/{new['id']}/again")
    assert [i["received_on"] is None for i in mine.requests(BY_LINE)] == [False, True]
    assert mine.settled() == [False, False]
    mine.adds(by_line(mine, GL), by_line(mine, AUTO))
    assert mine.notes() == [] and waits(mine, book) == 0


def test_a_request_that_stands_again_goes_into_the_next_follow_up(mine: Desk, book: Book) -> None:
    mine.asks()
    earlier = timedelta(hours=2)
    for row in (Document, AskItem):
        book.db.execute(
            update(row)
            .where(row.submission_id == mine.file.id)
            .values(updated_at=row.updated_at - earlier)
        )
    mine.post(f"ask/{mine.request(BY_LINE)['id']}/received")
    book.db.execute(
        update(AskItem)
        .where(AskItem.submission_id == mine.file.id)
        .values(updated_at=AskItem.updated_at - timedelta(hours=1))
    )
    mine.adds(combined(mine))
    mine.asks()
    with a_week_later(book, mine):
        assert f"- {ALL_LINES} (asked" in mine.page("/follow-up")["follow_up"]["body"]


def test_of_two_requests_for_one_thing_the_newer_carries_the_mark(desk: Desk) -> None:
    desk.opens(combined(desk), lines=(GL,))
    desk.asks()
    email = desk.adds(by_line(desk, GL))
    assert desk.request(BY_LINE)["received_by"] == "email"
    desk.office.deletes(email)
    assert ALL_LINES in desk.to_request()
    assert f"- {ALL_LINES}\n" in desk.asks()
    # `adds` has set the first request an hour back.
    (newer,) = [
        i for i in desk.page("/ask")["items"] if i["label"] == ALL_LINES and not i["received_on"]
    ]
    desk.post(f"ask/{newer['id']}/received")
    assert ALL_LINES not in desk.to_request()
    assert ALL_LINES not in desk.asks()
    assert [i["id"] for i in desk.page("/ask")["items"] if i["by_hand"]] == [newer["id"]]


def test_whatever_is_marked_by_hand_stays_out_of_the_next_draft(desk: Desk) -> None:
    desk.opens(combined(desk), lines=(GL, "property"))
    desk.asks()
    items = desk.page("/ask")["items"]
    assert {i["kind"] for i in items} >= {
        "field", "loss_run_year", "document", "named_insureds", "loss_run_by_line",
    }  # fmt: skip
    for item in items:
        desk.post(f"ask/{item['id']}/received")
    page = desk.page("/ask")
    assert page["missing"] == []
    assert all(i["by_hand"].endswith("The file still does not have it.") for i in page["items"])
    nothing = desk.office.client.post(
        f"/api/submissions/{desk.file.id}/drafts",
        headers=desk.office.headers,
        json={"template": "missing_information"},
    )
    assert nothing.status_code == 422
    # What came after all says so, and only an unsettled mark can be opened again.
    desk.adds(desk.office.values({"building_value": 450000}))
    came = desk.request("statement of values")
    assert (came["received_by"], came["by_hand"]) == ("person", None)
    refused = desk.office.client.post(
        f"/api/submissions/{desk.file.id}/ask/{came['id']}/again", headers=desk.office.headers
    )
    assert refused.status_code == 404


@pytest.mark.parametrize(
    ("stage", "where"),
    [(None, ": enter it in Triage."), (Stage.READY_FOR_RATING, ".")],
)
def test_a_single_value_says_where_a_person_enters_it(
    desk: Desk, book: Book, stage: Stage | None, where: str
) -> None:
    """After the hand-off Triage takes no value."""
    desk.file = book.assign(8)
    desk.asks()
    (item,) = [i for i in desk.page("/ask")["items"] if i["field"] == "industry_type"]
    desk.post(f"ask/{item['id']}/received")
    if stage is not None:
        moves.move_stage(book.db, desk.file, stage, actor_label="test")
        book.db.flush()
    page = desk.page()
    takes = any(a["name"] == "enter_value" for a in page["allowed_actions"])
    assert takes is (stage is None)
    said = desk.request(item["label"])["by_hand"]
    assert said.endswith(f"The file still does not have it{where}")


@contextmanager
def a_week_later(book: Book, *desks: Desk) -> Iterator[None]:
    """The day the follow-up is prepared."""
    day = book.today + timedelta(weeks=1)
    with book.on(day):
        for desk in desks:
            desk.office.headers = book.reader
        follow_up_job(book.db, book.org, day)
        yield


def test_whoever_opens_a_follow_up_reads_what_is_still_missing(mine: Desk, book: Book) -> None:
    mine.asks()
    with a_week_later(book, mine):
        first = mine.page("/follow-up")["follow_up"]
        assert f"- {ALL_LINES} (asked" in first["body"]
        path = f"/api/follow-ups/{first['id']}"
        written = book.db.get_one(FollowUp, uuid.UUID(first["id"]))
        other = mine.request("Application")

        mine.adds(by_line(mine, GL))
        mine.post(f"ask/{other['id']}/received")
        left = f"- {BY_LINE}: still missing for commercial auto (asked"
        read = mine.page("/follow-up")["follow_up"]
        assert left in read["body"] and other["label"] not in read["body"]
        assert other["id"] not in [i["id"] for i in read["files"][0]["items"]]
        # The brief and the person's list open the same text, and none of the three wrote it.
        assert book.client.get(path, headers=book.reader).json() == read
        assert book.client.get("/api/follow-ups", headers=book.reader).json()["ready"] == [read]
        book.db.refresh(written)
        assert written.body == first["body"]

        old = book.client.post(f"{path}/copied", headers=book.reader, json={"body": first["body"]})
        assert old.status_code == 409 and old.json()["follow_up"]["body"] == read["body"]
        book.db.refresh(written)
        assert written.body == read["body"] and written.copied_at is None
        done = book.client.post(f"{path}/copied", headers=book.reader, json={"body": read["body"]})
        assert done.status_code == 200 and done.json()["body"] == read["body"]


def test_copying_records_what_is_due_and_never_what_the_page_sent(mine: Desk, book: Book) -> None:
    mine.asks()
    with a_week_later(book, mine):
        first = mine.page("/follow-up")["follow_up"]
        path = f"/api/follow-ups/{first['id']}/copied"
        other = mine.request("Application")
        mine.post(f"ask/{other['id']}/received")
        read = mine.page("/follow-up")["follow_up"]
        sent = book.client.post(path, headers=book.reader, json={"body": read["body"] + " Thanks"})
        assert sent.status_code == 409
        assert sent.json()["follow_up"]["body"] == read["body"]
        kept = book.db.get_one(FollowUp, uuid.UUID(first["id"]))
        assert kept.body == read["body"] and kept.copied_at is None
        tampered = book.client.post(
            path, headers=book.reader, json={"body": read["body"] + " Thanks"}
        )
        assert tampered.status_code == 409
        book.db.refresh(kept)
        assert kept.body == read["body"] and kept.copied_at is None
        mine.post(f"ask/{other['id']}/again")
        read = mine.page("/follow-up")["follow_up"]
        done = book.client.post(path, headers=book.reader, json={"body": read["body"]})
        assert done.status_code == 200, done.text
        kept = book.db.get_one(FollowUp, uuid.UUID(first["id"]))
        assert kept.body == read["body"]
        asked = {i["id"] for f in read["files"] for i in f["items"]}
        rows = book.db.scalars(select(FollowUpFile).where(FollowUpFile.follow_up_id == kept.id))
        assert {i for row in rows for i in row.items} == asked and other["id"] in asked


def test_copying_ticks_off_what_came_for_a_file_that_joined_later(mine: Desk, book: Book) -> None:
    """The second file falls due a day after the follow-up was written."""
    second = Desk(mine.office, mine.arrived)
    second.opens(combined(second), lines=(GL, AUTO))
    book.post(second.file, "assign", underwriter_id=str(book.uw.id))
    mine.asks()
    with book.on(book.today + timedelta(days=1)):
        second.office.headers = book.reader
        second.asks()
    with a_week_later(book, mine, second):
        first = mine.page("/follow-up")["follow_up"]
        assert [f["submission_id"] for f in first["files"]] == [str(mine.file.id)]
        # Its papers come after that night, and nothing has ticked the request off yet.
        second.office.adds(second.file, by_line(second, GL), by_line(second, AUTO))
        assert second.request(BY_LINE)["received_on"] is None
    with book.on(book.today + timedelta(days=8)):
        mine.office.headers = book.reader
        read = mine.page("/follow-up")["follow_up"]
        assert len(read["files"]) == 2 and read["body"].count(ALL_LINES) == 2
        path = f"/api/follow-ups/{read['id']}/copied"
        sent = book.client.post(path, headers=book.reader, json={"body": read["body"]})
        assert sent.status_code == 409
        now = sent.json()["follow_up"]
        assert len(now["files"]) == 2 and now["body"].count(ALL_LINES) == 1
        assert second.request(BY_LINE)["received_by"] == "email"
        done = book.client.post(path, headers=book.reader, json={"body": now["body"]})
        assert done.status_code == 200 and done.json()["body"] == now["body"]


def test_a_follow_up_copied_in_another_window_is_copied_only_as_it_was_read(
    mine: Desk, book: Book
) -> None:
    mine.asks()
    with a_week_later(book, mine):
        old = mine.page("/follow-up")["follow_up"]
        mine.post(f"ask/{mine.request('Application')['id']}/received")
        new = mine.page("/follow-up")["follow_up"]
        assert old["body"] != new["body"]
        path = f"/api/follow-ups/{old['id']}/copied"
        done = book.client.post(path, headers=book.reader, json={"body": new["body"]})
        assert done.status_code == 200
        late = book.client.post(path, headers=book.reader, json={"body": old["body"]})
        assert late.status_code == 409
        assert late.json()["code"] == "follow_up_changed"
        now = late.json()["follow_up"]
        assert now["body"] == new["body"] and now["copied_at"]
        for same in ({"body": new["body"]}, None):
            again = book.client.post(path, headers=book.reader, json=same)
            assert (again.status_code, again.json()["body"]) == (200, new["body"])


def test_a_follow_up_held_back_says_until_when(mine: Desk, book: Book) -> None:
    """One follow-up to a contact in so many days, for all its files."""
    second = Desk(mine.office, mine.arrived)
    second.opens(combined(second), lines=(GL, AUTO))
    book.post(second.file, "assign", underwriter_id=str(book.uw.id))
    assert second.file.producer_id == mine.file.producer_id
    mine.asks()
    second.asks()
    with a_week_later(book, mine, second):
        page = second.page("/follow-up")
        assert page["follow_up"] and page["held_until"] is page["days_between"] is None
        drafts = mine.post("drafts", template="follow_up")["drafts"]
        (own,) = [draft for draft in drafts if draft["template"] == "follow_up"]
        mine.post(f"drafts/{own['id']}/copy")

        def held() -> tuple[object, ...]:
            found = second.page("/follow-up")
            return found["follow_up"], found["held_until"], found["days_between"]

        today = book.today + timedelta(weeks=1)
        assert held() == (None, str(today + timedelta(days=7)), 7)
        assert second.page()["follow_up_ready"] is False
        opened = book.client.get(f"/api/follow-ups/{page['follow_up']['id']}", headers=book.reader)
        assert opened.status_code == 404
        # The day and the number are the setting's.
        owner = book.sign_in("margarethe")
        for path, change in [
            ("settings", {"broker_contact_days": 10}),
            ("switch", {"on": False}),
        ]:
            changed = book.client.put(f"/api/tick/{path}", headers=owner, json=change)
            assert changed.is_success, changed.text
            if path == "settings":
                assert held() == (None, str(today + timedelta(days=10)), 10)
        assert held() == (None, None, None)


def test_the_file_says_that_a_follow_up_is_ready_when_the_list_does(
    mine: Desk,
    book: Book,
) -> None:
    def ready() -> tuple[bool, bool]:
        row = book.row(mine.file)
        listed = any("follow-up is ready" in w.lower() for w in (row["title"], *row["also"]))
        shown: bool = mine.page()["follow_up_ready"]
        return shown, listed or row["title"] == "Follow-up ready to copy"

    mine.asks()
    assert ready() == (False, False)
    with a_week_later(book, mine):
        assert ready() == (True, True)
        others = book.client.get(f"/api/submissions/{mine.file.id}", headers=book.manager)
        assert others.json()["follow_up_ready"] is False
        entry = book.client.get(
            f"/api/submissions/{mine.file.id}/follow-up", headers=book.manager
        ).json()
        assert (entry["follow_up"], entry["held_until"]) == (None, None)
        # Nor to the person who holds the file, while their role lets them only read it.
        role = select(UserRole.role_id).where(UserRole.user_id == book.uw.id)
        writes = book.db.scalars(role).one()
        reads = book.db.scalars(select(Role.id).where(Role.key == RoleKey.PRICING_ACTUARY)).one()
        for given, seen in ((reads, False), (writes, True)):
            book.db.execute(
                update(UserRole).where(UserRole.user_id == book.uw.id).values(role_id=given)
            )
            assert mine.page()["follow_up_ready"] is seen
        path = f"/api/follow-ups/{mine.page('/follow-up')['follow_up']['id']}"
        # Nothing in it is due while all is marked, so nobody can open it.
        requests = [i["id"] for i in mine.page("/ask")["items"]]
        for request in requests:
            mine.post(f"ask/{request}/received")
        assert mine.page("/follow-up")["follow_up"] is None
        assert book.client.get(path, headers=book.reader).status_code == 404
        assert book.client.get("/api/follow-ups", headers=book.reader).json()["ready"] == []
        assert ready() == (False, False)
        for request in requests:
            mine.post(f"ask/{request}/again")
        assert ready() == (True, True)
        found = mine.page("/follow-up")["follow_up"]
        copied = book.client.post(f"/api/follow-ups/{found['id']}/copied", headers=book.reader)
        assert copied.status_code == 200
        assert ready() == (False, False)


@pytest.fixture
def cleared(desk: Desk, book: Book) -> Desk:
    """A file of Priya's that is cleared and waits to be scored."""
    return clears(desk, book, ALDER, "2027-02-15")


def clears(desk: Desk, book: Book, name: str, effective: str) -> Desk:
    desk.office.headers = book.reader
    paper = desk.office.application(
        insured__legal_name=name,
        insured__street="12 Alder Way",
        insured__city="Dover",
        insured__state="DE",
        insured__postal_code="19901",
    )
    desk.file = desk.office.opens(paper, name=name, lines=(GL,), effective=effective)
    engine.run(desk.office.db, desk.file)
    book.post(desk.file, "assign", underwriter_id=str(book.uw.id))
    assert desk.file.stage == Stage.CLEARED
    return desk


def scores_the_book(book: Book) -> None:
    """The CUO's click. A file that waited comes to triage with it."""
    headers = book.sign_in("margarethe")
    assert book.client.post("/api/triage/rescore", headers=headers).is_success


def thumbs_up(desk: Desk, book: Book) -> None:
    score = desk.page("/triage")["score"]["id"]
    data = {"subject_type": "score", "subject_id": score, "verdict": "up"}
    assert book.client.put("/api/feedback", headers=book.reader, json=data).is_success
    assert any(entry["action"] == "feedback.given" for entry in desk.office.log(desk.file))


@pytest.mark.parametrize(
    ("work", "started"),
    [
        ("note", True),
        ("draft", True),
        ("value", True),
        ("given back", False),
        ("scored again", False),
        ("thumbs up", False),
        ("opened", False),
    ],
)
def test_a_file_somebody_worked_on_says_to_work(
    cleared: Desk, book: Book, work: str, started: bool
) -> None:
    file = cleared.file
    arriving = book.row(file)
    assert (arriving["title"], arriving["fresh"]) == ("Arriving", False)
    # Neither what was done while it arrived nor the click that brings it to triage is work
    # on it there.
    book.post(file, "notes", text="The broker calls it urgent")
    scores_the_book(book)
    book.sees(file)
    new = book.row(file)
    assert (new["title"], new["fresh"]) == ("Not started yet", True)
    day = book.today + timedelta(days=1)
    with book.on(day):
        cleared.office.headers = book.reader
        if work == "note":
            book.post(file, "notes", text="Called about the payroll")
        elif work == "draft":
            book.post(file, "drafts", template="missing_information")
        elif work == "value":
            cleared.office.confirms(file, "legal_name")
        elif work == "given back":
            book.post(file, "assign", underwriter_id=None)
            book.post(file, "assign", underwriter_id=str(book.uw.id))
        elif work == "scored again":
            scores_the_book(book)
        elif work == "thumbs up":
            thumbs_up(cleared, book)
        else:
            opened = book.client.post(f"/api/submissions/{file.id}/opened", headers=book.reader)
            assert opened.status_code == 204
        row = book.row(file)
    if started:
        assert (row["fresh"], row["title"], row["text"]) == (
            False,
            "To work",
            f"Last change on {day:%b} {day.day}",
        )
    else:
        given = day if work == "given back" else book.today
        assert (row["fresh"], row["title"], row["text"]) == (
            True,
            "Not started yet",
            f"Assigned to you on {given:%b} {given.day}",
        )


def test_a_file_in_hand_stands_behind_those_still_to_start(cleared: Desk, book: Book) -> None:
    sooner = clears(Desk(cleared.office, cleared.arrived), book, BIRCH, "2027-02-01")
    ids = [str(sooner.file.id), str(cleared.file.id)]
    scores_the_book(book)
    book.sees(sooner.file, cleared.file)

    def order() -> list[str]:
        book.write()
        listed = [f["id"] for f in book.queue()["files"] if f["id"] in ids]
        brief = [f["submission_id"] for f in book.picture()["files"] if f["submission_id"] in ids]
        assert listed == brief
        return listed

    assert order() == ids
    book.post(sooner.file, "notes", text="Called about the payroll")
    assert order() == ids[::-1]


def test_a_thumbs_up_is_no_work_and_asking_about_the_clearance_is(
    cleared: Desk, book: Book
) -> None:
    scores_the_book(book)
    book.sees(cleared.file)
    day = book.today + timedelta(days=8)
    with book.on(day):
        cleared.office.headers = book.reader
        quiet = ("Nothing has moved", "For 6 working days")
        row = book.row(cleared.file)
        assert (row["title"], row["text"]) == quiet
        thumbs_up(cleared, book)
        row = book.row(cleared.file)
        assert (row["title"], row["text"]) == quiet
        book.post(cleared.file, "clearance/escalate", reason="Two replies with nothing in them")
        row = book.row(cleared.file)
        assert (row["title"], row["text"]) == ("To work", f"Last change on {day:%b} {day.day}")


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
