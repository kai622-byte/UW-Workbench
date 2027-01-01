"""A hand-off settles what called its underwriter before it, and nothing that begins later
(depth contract 15, F3)."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from app import clock
from app.auth import cases
from app.clearance.sanctions import ATTENTION as SANCTIONS
from app.config import get_settings
from app.decisions import record_basis
from app.enums import DecisionKind, Stage
from app.extraction import fields
from app.followups.job import follow_up_job
from app.intake import notes
from app.models import Event, Fact, Organisation, Submission, User
from app.queue import needs_you
from app.tick.returned import Returned, returned
from app.workflow.moves import move_stage
from sqlalchemy import event, func, select
from sqlalchemy.orm import Session
from test_after_a_deletion import Office
from test_after_a_deletion import office as office
from test_ingestion import key as key
from test_needs_you import Book, other_file, ready_messages, request_items
from test_needs_you import book as book
from test_needs_you import words as in_the_list
from uw_synth import Dataset

Row = dict[str, Any]
RESTS: tuple[str, str, list[str]] = ("moving", "Ready for rating", [])
# What an opening answers when nothing is new.
NOTHING: Row = {
    "replied": False, "documents": None, "emails": 0, "email_documents": 0, "changed": [],
}  # fmt: skip


def restricted[T](db: Session, person: User, ask: Callable[[], T]) -> T:
    """What `ask` answers in the session an installed copy gives this person."""
    db.flush()
    db.expire_all()
    before = list(db.dispatch.do_orm_execute)
    cases.restrict(db, person)
    try:
        return ask()
    finally:
        for listener in list(db.dispatch.do_orm_execute):
            if listener not in before:
                event.remove(db, "do_orm_execute", listener)
        db.info.pop("case_restricted", None)


@pytest.fixture(autouse=True)
def asked_behind_a_gateway_too(monkeypatch: pytest.MonkeyPatch) -> None:
    """Behind the sign-in of an installed copy a person's session gives them their own files
    and no email somebody else uploaded. The list and the opening say the same there: in these
    tests each is asked both ways."""
    everything = needs_you.needs_you

    def the_list(db: Session, user: User) -> needs_you.NeedsYou:
        found = everything(db, user)
        assert restricted(db, user, lambda: everything(db, user)).files == found.files
        return found

    def the_opening(db: Session, org: Any, files: list[Submission]) -> dict[Any, Returned]:
        found, theirs = returned(db, org, files), files[0].assigned_underwriter_id
        person = db.get_one(User, theirs)
        assert restricted(db, person, lambda: returned(db, org, files)) == found
        return found

    monkeypatch.setattr(needs_you, "needs_you", the_list)
    monkeypatch.setattr("app.routers.unattended.returned", the_opening)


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

    def opens(self, who: str = "priya") -> Row:
        """Somebody opens the file: what the page is told is new to them."""
        opened = f"/api/submissions/{self.file.id}/opened"
        done = self.book.client.post(opened, headers=self.book.sign_in(who))
        assert done.status_code == 200, done.text
        new: Row = done.json()
        return new

    def hands_off(self) -> None:
        self.book.post(self.file, "hand-off", note="Ready")

    def says(self) -> tuple[str, str, list[str]]:
        """The group, the reason and what else, of which the brief and the manager agree."""
        row, entry = self.book.row(self.file), self.book.entry(self.file)
        assert row["group"] == entry["group"]
        assert bool(entry["marks"]) == (row["group"] == "needs_you")
        team = self.book.picture(manager=True)["team"]["underwriters"]
        counts = next(r for r in team if r["user_id"] == str(self.book.uw.id))
        files = self.book.queue()["files"]
        assert counts["needs_them"] == sum(f["group"] == "needs_you" for f in files)
        # A follow-up is offered nowhere that the list does not call for.
        ready = {
            f["follow_up"]["follow_up_id"]
            for f in self.book.picture()["files"]
            if "follow_up_ready" in {mark["kind"] for mark in f["marks"]}
        }
        assert {offer["follow_up_id"] for offer in ready_messages(self.book)} <= ready
        assert counts["to_copy"] == len(ready)
        said = {"follow_up_ready": "is ready, not copied", "follow_ups_unanswered": "no reply"}
        for kind, words in said.items():
            assert (words in entry["detail"]) == (kind in {mark["kind"] for mark in entry["marks"]})
        return row["group"], row["title"], row["also"]

    def text(self) -> str:
        row = self.book.row(self.file)
        assert (row["title"], row["new"]) == ("Changed since the hand-off", True)
        assert datetime.fromisoformat(row["at"]) <= datetime.now(UTC)
        return str(row["text"])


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
        assert "follow-up" not in book.entry(file)["detail"]
    # Nor on a later day, when the effective date has passed too; and the file still shows it.
    with desk.later(6):
        assert desk.says() == RESTS
        follow_up = book.client.get(f"/api/submissions/{file.id}/follow-up", headers=book.reader)
        assert follow_up.json()["follow_up"]
        assert notes.of(book.db, file) == []  # they stand beside the hand-off and in the log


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


@pytest.mark.parametrize(
    ("before", "work"),
    [(_a_date, "past_due"), (_a_wait, "waits_on_you"), (_a_follow_up, "follow_up_ready")],
)
def test_for_work_after_the_hand_off_its_underwriter_has_looked_once_a_day(
    desk: Desk, before: Callable[[Desk], Callable[[], object]], work: str
) -> None:
    def stands() -> tuple[list[str], bool]:
        row = desk.book.row(desk.file)
        assert desk.book.queue()["today"] == desk.day.isoformat()
        return row["work"], row["looked"]

    with desk.later(0):
        then = before(desk)
        desk.hands_off()
        handed = f"handed off on {in_the_list(desk.day)}"
        # The hand-off itself is a look, also of a file nobody has opened that day.
        assert stands() == ([], True)
    with desk.later(7):
        then()
        assert stands() == ([work], False)
        assert desk.says()[2][-1] == handed
        desk.opens("constance")
        assert stands() == ([work], False)
        desk.opens()
        # Looked at, not settled: the row stays, and so does what it says.
        assert stands() == ([work], True)
        assert desk.says()[2][-1] == handed
    with desk.later():
        assert stands() == ([work], False)


def test_news_on_a_file_handed_off_does_not_say_that_it_was(desk: Desk) -> None:
    with desk.later(0):
        desk.hands_off()
        handed = f"handed off on {in_the_list(desk.day)}"
    with desk.later():
        _a_wait(desk)()
        desk.changes("sic_code", "1711")
        assert desk.says() == ("needs_you", "Changed since the hand-off", ["waiting on you"])
        assert desk.book.row(desk.file)["work"] == ["waits_on_you"]
        desk.opens()
        assert desk.says() == ("needs_you", "Waiting on you", [handed])


def test_a_look_counts_by_the_real_day_where_today_was_moved(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An opening is written with the real time. By a day set ahead none would ever count, and
    "Next" would come back to the file for as long as it stands there."""
    monkeypatch.setattr(get_settings(), "allow_set_date", True)
    book = desk.book
    with desk.later(0):
        desk.hands_off()
    with desk.later(7):
        _a_wait(desk)()
        organisation = book.db.get_one(Organisation, book.org.id)
        organisation.today_override = desk.day + timedelta(days=5)
        book.db.flush()
        assert clock.today(book.db, organisation) > desk.day
        assert not book.row(desk.file)["looked"]
        desk.opens()
        assert book.row(desk.file)["looked"]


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
        handed = f"handed off on {in_the_list(desk.day - timedelta(days=5))}"
        also = ["a follow-up is ready to copy", handed]
        assert desk.says() == ("needs_you", "Past its date", also)


def test_a_follow_up_for_two_files_is_offered_for_the_one_that_calls(
    desk: Desk, dataset: Dataset, key: str
) -> None:
    """One letter to the broker's contact asks for both; the file handed off asks no more."""
    book, first = desk.book, desk.file
    with desk.later(0):
        second = other_file(book, key, dataset)
        first.broker_id, first.producer_id = second.broker_id, second.producer_id
        book.db.flush()
        book.db.expire_all()
        for file in (first, second):
            request_items(book, file)
    with desk.later(7):
        desk.hands_off()
        follow_up_job(book.db, book.org, desk.day)
        assert desk.says() == RESTS
        desk.file = second
        assert desk.says()[1] == "Follow-up ready to copy"
        letter = book.client.get(f"/api/submissions/{first.id}/follow-up", headers=book.reader)
        made = letter.json()["follow_up"]
        assert len(made["files"]) == 2
        (offer,) = [o for o in ready_messages(book) if o["follow_up_id"] == made["id"]]
        assert "ready to copy: 1 file, " in offer["text"]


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
        # Their own estimate first, so that the value is theirs when somebody corrects it.
        url, mine = f"/api/facts/{before.id}/override", {"value": "51234", "estimated": True}
        estimate = desk.book.client.post(
            url, headers=desk.book.reader, json=mine | {"reason": "My estimate"}
        )
        assert estimate.is_success, estimate.text
        desk.changes(field, "61234")
        [note] = [n for n in desk.file.attention if n["fields"] == [field]]
        [change] = note["changed"]
        assert (change["was"], change["now"]) == ("one figure", "another")
        assert not [f for f in (figure, "51234", "61234") if f in str(note)]
        assert change["by"] == "Constance Achterberg"
        assert (change["field"], change["subject_id"]) == (field, subject)


def test_a_paper_that_changes_a_value_names_nobody(desk: Desk) -> None:
    book, office = desk.book, desk.office
    with desk.later(0):
        desk.hands_off()
    with desk.later():
        office.headers = book.sign_in("dexter")
        paper = office.application(coverage__general_liability__expiring_premium="71234")
        office.adds(desk.file, paper)
        assert desk.says() == ("needs_you", "Changed since the hand-off", ["an email arrived"])
        assert desk.text() == "Expiring premium one figure, now another · by a document"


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
        also = [f"handed off on {in_the_list(desk.day)}"]
        assert desk.says() == ("needs_you", "1 item needs attention", also)
        assert book.row(file)["text"].startswith("Possible sanctions match: ")
        # The one warning that calls after a hand-off: its page speaks of a match for it.
        assert book.row(file)["work"] == ["attention"]


STATE = "requested_coverage.general_liability.governing_state"


def test_a_value_somebody_else_changes_after_it_comes_back_once(desk: Desk) -> None:
    book, file = desk.book, desk.file
    with desk.later(0):
        desk.changes("sic_code", "1711")
        desk.hands_off()
    with desk.later():
        # The same value once more: the warnings from before the hand-off read the same.
        warnings = {note["message"] for note in notes.of(book.db, file)}
        desk.changes("sic_code", "1731")
        assert warnings <= {note["message"] for note in notes.of(book.db, file)}
        assert desk.says() == ("needs_you", "Changed since the hand-off", [])
        assert desk.text() == "SIC code 1711, now 1731 · by Constance Achterberg"
        # Two decisions read the first value and only triage the second; the newest first.
        state = desk.office.fact(file, STATE).value
        desk.changes(STATE, "VT")
        assert desk.text() == "Governing state and 1 more value · by Constance Achterberg"
        # The file says it once, and to nobody else.
        by = {"by": "Constance Achterberg"}
        assert desk.opens("constance") == NOTHING
        insured = str(desk.office.fact(file, "sic_code").subject_id)
        assert desk.opens() == NOTHING | {
            "changed": [
                {"label": "Governing state", "was": state, "now": "VT", **by}
                | {"field": STATE, "subject_id": str(file.id)},
                {"label": "SIC code", "was": "1711", "now": "1731", **by}
                | {"field": "sic_code", "subject_id": insured},
            ]
        }
        assert desk.opens() == NOTHING
        assert desk.says() == RESTS
        desk.changes("sic_code", "1799")
        assert desk.text() == "SIC code 1731, now 1799 · by Constance Achterberg"


def test_their_own_change_after_it_brings_nothing_back(desk: Desk) -> None:
    with desk.later(0):
        desk.hands_off()
    with desk.later():
        desk.changes("sic_code", "1711", who="priya")
        assert desk.says() == RESTS
        desk.changes("sic_code", "1731")
        assert desk.says()[1] == "Changed since the hand-off"
        # They read it before they typed over it.
        desk.changes("sic_code", "1799", who="priya")
        assert desk.says() == RESTS


def test_a_value_set_back_leaves(desk: Desk) -> None:
    before = desk.office.fact(desk.file, "sic_code").value
    with desk.later(0):
        desk.hands_off()
    with desk.later():
        desk.changes("sic_code", "1711")
        assert desk.says()[0] == "needs_you"
        desk.changes("sic_code", before)
        assert desk.says() == RESTS


def test_two_values_with_the_same_name_are_two(book: Book, office: Office) -> None:
    desk = Desk(book, office, book.assign(7))
    with desk.later(0):
        desk.hands_off()
    with desk.later():
        for line in ("workers_compensation", "general_liability"):
            desk.changes(f"requested_coverage.{line}.governing_state", "VT")
        assert desk.text().startswith("Governing state and 1 more value")


def test_a_file_taken_back_counts_as_before_and_the_next_hand_off_settles_again(
    desk: Desk,
) -> None:
    with desk.later(0):
        desk.changes("sic_code", "1711")
        desk.hands_off()
    with desk.later():
        # The program has no button for this way back.
        move_stage(desk.book.db, desk.file, Stage.IN_REVIEW)
        assert desk.says()[:2] == ("needs_you", "2 items need attention")
        desk.changes("sic_code", "1731")
        assert desk.says()[:2] == ("needs_you", "3 items need attention")
    with desk.later():
        desk.hands_off()
        assert desk.says() == RESTS
    with desk.later():
        desk.changes("sic_code", "1799")
        assert desk.text().startswith("SIC code 1731, now 1799")


def test_switched_off_neither_the_opening_nor_the_ai_check_speaks_of_the_list(desk: Desk) -> None:
    book, page = desk.book, f"/api/submissions/{desk.file.id}/ai-check"

    def comes_back_to() -> Any:
        return book.client.get(page, headers=book.reader).json()["comes_back_to"]

    assert comes_back_to()["name"] == book.uw.name
    with desk.later(0):
        desk.hands_off()
    with desk.later():
        desk.changes("sic_code", "1711")
        off = book.client.put(
            "/api/tick/switch", headers=book.sign_in("margarethe"), json={"on": False}
        )
        assert off.status_code == 200, off.text
        assert desk.opens() == NOTHING
        assert comes_back_to() is None


def test_an_email_a_colleague_saves_on_it_comes_back_and_its_own_does_not(desk: Desk) -> None:
    book, office = desk.book, desk.office
    paper = office.application(insured__legal_name=desk.file.insured.legal_name)
    with desk.later(0):
        desk.hands_off()
    with desk.later():
        office.headers = book.reader
        office.adds(desk.file, paper)
        assert desk.says() == RESTS
        office.headers = book.sign_in("dexter")
        office.adds(desk.file, paper)
        assert desk.says() == ("needs_you", "Email arrived", [])


def test_a_deleted_paper_leaves_nothing_it_said_in_the_row(desk: Desk) -> None:
    """Its values go with it, and somebody who takes them off the file says so."""
    book, office = desk.book, desk.office
    with desk.later(0):
        office.headers = book.sign_in("constance")
        email = office.adds(
            desk.file, office.application(coverage__general_liability__governing_state="VT")
        )
        assert office.fact(desk.file, STATE).value == "VT"
        desk.hands_off()
    with desk.later():
        office.headers = book.sign_in("constance")
        office.deletes(email)
        desk.file = book.db.get_one(Submission, desk.file.id)
        assert "VT" not in str(desk.file.attention)
        assert desk.says()[:2] == ("needs_you", "Changed since the hand-off")
        assert desk.text() == (
            "Governing state a deleted value, now unknown · by Constance Achterberg"
        )


class States(Desk):
    """A decision read two values of one name on the file: the insured's state and that of a
    premises only the papers here speak of."""

    def __init__(self, book: Book, office: Office, file: Submission) -> None:
        super().__init__(book, office, file)
        self.subjects = {"insured": file.insured_id}
        self.home = self.of("insured").value

    def decided(self, *first: dict[str, Any]) -> list[uuid.UUID]:
        emails = [self.gives(**said) for said in first or [{"building_value": 500}]]
        [place] = [p for p in self.file.locations if p.number == 9]
        self.subjects = {"insured": self.file.insured_id, "location": place.id}
        reads = [(kind, subject, "state") for kind, subject in self.subjects.items()]
        record_basis(self.book.db, self.file, DecisionKind.CLEARANCE, reads)
        self.hands_off()
        return emails

    def gives(self, **said: Any) -> uuid.UUID:
        """An email with a list of the premises, which nobody is told of."""
        self.office.headers = self.book.sign_in("dexter")
        return self.office.adds(self.file, self.office.values({"location_number": 9, **said}))

    def deletes(self, email: uuid.UUID) -> None:
        self.office.headers = self.book.sign_in("dexter")
        self.office.deletes(email)
        self.file = self.book.db.get_one(Submission, self.file.id)

    def of(self, subject: str) -> Fact:
        return self.book.db.scalars(
            select(Fact).where(
                Fact.submission_id == self.file.id,
                Fact.subject_id == self.subjects[subject],
                Fact.field == "state",
            )
        ).one()

    def sets(self, subject: str, value: str, who: str = "constance") -> None:
        done = self.book.client.post(
            f"/api/facts/{self.of(subject).id}/override",
            headers=self.book.sign_in(who),
            json={"value": value, "reason": "The broker said so"},
        )
        assert done.is_success, done.text
        self.book.db.expire_all()

    def told(self) -> list[tuple[str, str, str | None]]:
        """What the opening says of the values."""
        self.says()
        return [(c["was"], c["now"], c["by"]) for c in self.opens()["changed"]]


@pytest.fixture
def states(book: Book, office: Office) -> Iterator[States]:
    made = States(book, office, book.assign(61))
    with made.later(0):
        yield made


CONSTANCE, DEXTER = "Constance Achterberg", "Dexter Lindgren"


def test_a_deleted_value_leaves_with_its_paper_while_another_of_its_name_differs(
    states: States,
) -> None:
    states.decided()
    with states.later():
        states.sets("insured", "DE")
        email = states.gives(state="IN")
        assert states.text() == "State unknown, now IN · by a document"
        states.deletes(email)
        assert "IN" not in str(notes.changes(states.file))
        assert states.told() == [(states.home, "DE", CONSTANCE)]


@pytest.mark.parametrize("noted", [True, False])
def test_a_value_that_another_paper_says_too_is_changed_by_nobody(
    states: States, noted: bool
) -> None:
    """Also where the warning is older than the note of the last change."""
    states.decided()
    with states.later():
        email = states.gives(state="IN")
        states.gives(state="IN")
        assert states.told() == [("unknown", "IN", None)]
        if not noted:
            states.file.attention = [
                {k: note[k] for k in note if k != "changed"} for note in states.file.attention
            ]
        states.deletes(email)
        assert states.of("location").value == "IN"
        assert states.told() == []
        assert states.says() == RESTS


def test_a_value_somebody_typed_over_a_deleted_one_stays_theirs(states: States) -> None:
    (email,) = states.decided({"state": "OH"})
    with states.later():
        states.sets("location", "IN")
        assert states.told() == [("OH", "IN", CONSTANCE)]
    with states.later():
        states.deletes(email)
        assert "OH" not in str(notes.changes(states.file))
        assert states.told() == []
        assert states.says() == RESTS


def test_what_a_deletion_did_change_is_said_of_whoever_deleted_it(states: States) -> None:
    (first,) = states.decided({"state": "OH"})
    with states.later():
        # The first paper's word stands until it goes, then this one's, then none.
        second = states.gives(state="IN")
        assert states.told() == []
        states.deletes(first)
        assert states.told() == [("a deleted value", "IN", DEXTER)]
        states.deletes(second)
        assert not {"OH", "IN"} & set(str(notes.changes(states.file)).split("'"))
        assert states.told() == [("a deleted value", "unknown", DEXTER)]


def test_of_two_values_of_one_name_each_keeps_its_own_change(states: States) -> None:
    states.decided({"state": "OH"})
    with states.later():
        states.sets("insured", "DE")
        # Their own change of the one does not say that they have seen the other.
        states.sets("location", "VT", who="priya")
        assert states.text() == f"State {states.home}, now DE · by {CONSTANCE}"
        states.sets("location", "IN")
        assert states.text() == f"State VT, now IN · by {CONSTANCE}"
        # Back to what the decision read: only the other is left.
        states.sets("location", "OH")
        assert states.told() == [(states.home, "DE", CONSTANCE)]
        states.sets("insured", states.home)
        assert not notes.changes(states.file)
        assert states.says() == RESTS


def test_a_premium_that_went_with_its_paper_is_unknown(desk: Desk) -> None:
    book, office = desk.book, desk.office
    field = "requested_coverage.excess.expiring_premium"
    with desk.later(0):
        office.headers = book.sign_in("dexter")
        said: dict[str, str] = {
            "coverage__excess__limit": "1000000",
            "coverage__excess__expiring_premium": "71234",
        }
        email = office.adds(desk.file, office.application(**said))
        premium = office.fact(desk.file, field)
        reads = [("submission", desk.file.id, field)]
        assert premium.value
        record_basis(book.db, desk.file, DecisionKind.CLEARANCE, reads)
        desk.hands_off()
    with desk.later():
        office.headers = book.sign_in("dexter")
        office.deletes(email)
        desk.file = book.db.get_one(Submission, desk.file.id)
        [change] = [c for c in notes.changes(desk.file) if c["field"] == field]
        assert (change["was"], change["now"]) == ("a deleted value", "unknown")
