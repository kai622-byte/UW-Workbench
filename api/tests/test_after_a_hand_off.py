"""A hand-off settles what called its underwriter before it, and nothing that begins later
(depth contract 15, F3)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from app.clearance.sanctions import ATTENTION as SANCTIONS
from app.enums import Stage
from app.extraction import fields
from app.followups.job import follow_up_job
from app.intake import notes
from app.models import Event, Submission
from app.workflow.moves import move_stage
from sqlalchemy import func, select
from test_after_a_deletion import Office
from test_after_a_deletion import office as office
from test_needs_you import Book, request_items
from test_needs_you import book as book

Row = dict[str, Any]
RESTS: tuple[str, str, list[str]] = ("moving", "Ready for rating", [])


class Desk:
    """A file of Priya's in review, and what the list, the brief and the manager say of it."""

    def __init__(self, book: Book, office: Office, file: Submission) -> None:
        self.book, self.office, self.file = book, office, file
        assert file.stage == Stage.IN_REVIEW
        last = book.db.scalar(
            select(func.max(Event.occurred_at)).where(Event.submission_id == file.id)
        )
        assert last
        # A Tuesday after all that the seed did: it runs on another day than these tests.
        self.day = book.today + timedelta(days=8)
        while self.day <= last.date():
            self.day += timedelta(weeks=1)
        file.effective_date = self.day + timedelta(days=10)
        file.cleared_until = self.day + timedelta(days=60)

    def later(self, days: int = 1) -> Any:
        self.day += timedelta(days=days)
        self.book.today = self.day
        return self.book.on(self.day)

    def changes(self, field: str, value: Any, who: str = "constance") -> None:
        self.office.headers = self.book.sign_in(who)
        self.office.corrects(self.file, field, value)

    def opens(self) -> None:
        opened = f"/api/submissions/{self.file.id}/opened"
        assert self.book.client.post(opened, headers=self.book.reader).is_success

    def hands_off(self) -> None:
        self.book.post(self.file, "hand-off", note="Ready")

    def says(self) -> tuple[str, str, list[str]]:
        """The group, the reason and what else, of which the brief and the manager agree."""
        row, entry = self.book.row(self.file), self.book.entry(self.file)
        assert row["group"] == entry["group"]
        assert bool(entry["marks"]) == (row["group"] == "needs_you")
        team = self.book.picture(manager=True)["team"]["underwriters"]
        needs = next(r["needs_them"] for r in team if r["user_id"] == str(self.book.uw.id))
        assert needs == sum(f["group"] == "needs_you" for f in self.book.queue()["files"])
        return row["group"], row["title"], row["also"]


@pytest.fixture
def desk(book: Book, office: Office) -> Desk:
    return Desk(book, office, book.assign(41))


def test_what_called_before_the_hand_off_calls_no_more(desk: Desk) -> None:
    book, file = desk.book, desk.file
    with desk.later(0):
        request_items(book, file)
    with desk.later(3):
        due = (desk.day + timedelta(days=1)).isoformat()
        book.post(file, "waiting-on", party="underwriter", thing="a decision", due_on=due)
    # The day the follow-up falls due.
    with desk.later(4):
        desk.changes("sic_code", "1711")
        follow_up_job(book.db, book.org, desk.day)
        assert desk.says() == (
            "needs_you",
            "Waiting on you",
            [
                "due 3 days ago",
                "2 items need attention",
                "a follow-up is ready to copy",
                "effective in 3 days",
            ],
        )
        desk.hands_off()
        assert desk.says() == RESTS
    # Nor on a later day, when the effective date has passed too; and the file still shows it.
    with desk.later(6):
        assert desk.says() == RESTS
        follow_up = book.client.get(f"/api/submissions/{file.id}/follow-up", headers=book.reader)
        assert follow_up.json()["follow_up"]
        assert len(notes.of(book.db, file)) == 2


def _a_date(desk: Desk) -> Callable[[], object]:
    """The day of the hand-off itself has not passed yet."""
    due = desk.day.isoformat()
    desk.book.post(desk.file, "waiting-on", party="broker", thing="loss runs", due_on=due)
    return lambda: None


def _a_wait(desk: Desk) -> Callable[[], object]:
    return lambda: desk.book.post(desk.file, "waiting-on", party="underwriter", thing="a word")


def _a_follow_up(desk: Desk) -> Callable[[], object]:
    request_items(desk.book, desk.file)
    return lambda: follow_up_job(desk.book.db, desk.book.org, desk.day)


@pytest.mark.parametrize(
    ("before", "rests", "title"),
    [
        (_a_date, "waiting", "Past its date"),
        (_a_wait, "moving", "Waiting on you"),
        (_a_follow_up, "moving", "Follow-up ready to copy"),
    ],
)
def test_what_begins_after_the_hand_off_calls(
    desk: Desk, before: Callable[[Desk], Callable[[], object]], rests: str, title: str
) -> None:
    with desk.later(0):
        then = before(desk)
        desk.hands_off()
        assert desk.says()[0] == rests
    with desk.later(7):
        then()
        assert desk.says()[:2] == ("needs_you", title)


def test_a_follow_up_that_waited_for_the_brokers_day_is_due_after_it(desk: Desk) -> None:
    """Seven days after the request it was held back, so it is due the day after theirs."""
    book, file = desk.book, desk.file
    with desk.later(0):
        request_items(book, file)
        due = (desk.day + timedelta(days=12)).isoformat()
        book.post(file, "waiting-on", party="broker", thing="loss runs", due_on=due)
    with desk.later(8):
        desk.hands_off()
        assert desk.says()[0] == "waiting"
    with desk.later(5):
        follow_up_job(book.db, book.org, desk.day)
        assert desk.says() == ("needs_you", "Past its date", ["a follow-up is ready to copy"])


def test_two_follow_ups_without_a_reply_call_only_if_the_wait_for_one_ended_later(
    desk: Desk,
) -> None:
    book, file = desk.book, desk.file
    with desk.later(0):
        request_items(book, file)
    for _ in range(2):
        with desk.later(7):
            request_items(book, file, "follow_up")
    with desk.later(1):
        desk.hands_off()
        assert desk.says() == RESTS
    with desk.later(6):
        assert desk.says()[:2] == ("needs_you", "Two follow-ups, no reply")
        # The program has no button for this way back.
        move_stage(book.db, file, Stage.IN_REVIEW)
        desk.hands_off()
        assert desk.says() == RESTS


@pytest.mark.parametrize(
    ("kind", "value", "said"),
    [
        ("money", "1250000", "$1,250,000"),
        ("money", "10.5", "$10.50"),
        ("date", "2027-02-01", "Feb 1, 2027"),
        ("boolean", False, "no"),
        ("boolean", True, "yes"),
        ("choice", "joisted_masonry", "joisted masonry"),
        ("lines", ["general_liability", "excess"], "general liability, excess"),
        ("text", "VT", "VT"),
        ("integer", 0, "0"),
        ("money", None, "unknown"),
    ],
)
def test_a_value_reads_as_a_person_writes_it(kind: str, value: Any, said: str) -> None:
    spec = next(s for g in fields.GROUPS.values() for s in g.fields if s.type == kind)
    assert fields.words(spec, value) == said


def test_the_row_and_the_note_give_no_figure_of_an_expiring_premium(desk: Desk) -> None:
    """A premium stands only on its own line, with its source."""
    field = "requested_coverage.general_liability.expiring_premium"
    with desk.later(0):
        before = desk.office.fact(desk.file, field)
        figure, subject = str(before.value), str(before.subject_id)
        desk.changes(field, "61234")
        [note] = [n for n in desk.file.attention if n["fields"] == [field]]
        assert (note["changed"]["was"], note["changed"]["now"]) == ("one figure", "another")
        assert "61234" not in str(note) and figure not in str(note)
        assert (note["changed"]["field"], note["changed"]["subject_id"]) == (field, subject)


def test_a_possible_sanctions_match_calls_whatever_was_handed_off(
    book: Book, office: Office
) -> None:
    file = book.db.scalars(
        select(Submission).where(Submission.attention.contains([{"code": SANCTIONS}]))
    ).one()
    book.post(file, "assign", underwriter_id=str(book.uw.id))
    # An open match refuses the hand-off, so only the code that moves a file gets it there.
    if file.stage != Stage.IN_REVIEW:
        move_stage(book.db, file, Stage.IN_REVIEW)
    desk = Desk(book, office, file)
    with desk.later(0):
        desk.changes("sic_code", "1711")
        move_stage(book.db, file, Stage.READY_FOR_RATING)
        assert desk.says() == ("needs_you", "1 item needs attention", [])
        assert book.row(file)["text"].startswith("Possible sanctions match: ")
