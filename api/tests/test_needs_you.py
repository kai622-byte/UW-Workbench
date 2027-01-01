"""The live queue and the standing picture of the same files (depth contract 15)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
import time_machine
from app.ai_check import check
from app.enums import (
    ClearanceKind,
    ClearanceResolution,
    Evidence,
    FindingStatus,
    FlagColour,
    Stage,
)
from app.followups.job import follow_up_job
from app.main import app
from app.models import (
    ActivityEvent,
    AiCheck,
    ClearanceFinding,
    Event,
    Insured,
    Organisation,
    SpottedFlag,
    Submission,
    User,
    WaitingOn,
)
from app.tick import brief, standing
from app.workflow.clearance import resolve_clearance
from fastapi.testclient import TestClient
from sqlalchemy import event, func, select, update
from sqlalchemy.orm import Session
from test_after_a_deletion import Office
from test_after_a_deletion import office as office
from test_ai_check import Later, Model, Page
from test_ai_check import ai as ai
from test_ingestion import _post, _small, _submission
from test_ingestion import key as key
from test_limited_reader import seeded, through_gateway
from uw_evals.agent_replay import skill_files
from uw_evals.playbook import PlaybookAnswerKey
from uw_synth import Dataset

SignIn = Callable[[str], dict[str, str]]
Row = dict[str, Any]
PATH = "/api/submissions/needs-you"


def words(day: date) -> str:
    return f"{day:%b} {day.day}"


class Book:
    def __init__(self, db: Session, client: TestClient, sign_in: SignIn, today: date) -> None:
        self.db, self.client, self.sign_in, self.today = db, client, sign_in, today
        self.org = db.scalars(select(Organisation)).one()
        self.uw = db.scalars(select(User).where(User.name.startswith("Priya "))).one()
        self.reader = sign_in("priya")
        self.manager = sign_in("constance")

    def file(self, number: int) -> Submission:
        return self.db.scalars(
            select(Submission).where(Submission.reference.like(f"SUB-%-{number:05}"))
        ).one()

    def post(self, file: Submission, path: str, **data: Any) -> Row:
        response = self.client.post(
            f"/api/submissions/{file.id}/{path}",
            headers=self.manager if path == "assign" else self.reader,
            json=data,
        )
        assert response.is_success, response.text
        result: Row = response.json()
        if path == "assign" and data["underwriter_id"]:
            self.sees(file)  # else "Assigned to you" stands before all the rest
        return result

    def sees(self, *files: Submission) -> None:
        """The reader opens the files, after all that has happened on them: the seed ran later
        than the day these tests stand on."""
        for file in files:
            last = self.db.scalar(
                select(func.max(Event.occurred_at)).where(Event.submission_id == file.id)
            )
            assert last
            with time_machine.travel(max(last, datetime.now(UTC)) + timedelta(seconds=1)):
                opened = self.client.post(
                    f"/api/submissions/{file.id}/opened", headers=self.sign_in("priya")
                )
                assert opened.is_success, opened.text

    def assign(self, number: int) -> Submission:
        file = self.file(number)
        self.post(file, "assign", underwriter_id=str(self.uw.id))
        return file

    @contextmanager
    def on(self, day: date) -> Iterator[None]:
        reader, manager = self.reader, self.manager
        with time_machine.travel(datetime.combine(day, time(17), UTC)):
            self.reader, self.manager = self.sign_in("priya"), self.sign_in("constance")
            yield
        self.reader, self.manager = reader, manager

    def queue(self) -> Row:
        response = self.client.get(PATH, headers=self.reader)
        assert response.status_code == 200, response.text
        result: Row = response.json()
        return result

    def row(self, file: Submission) -> Row:
        return next(f for f in self.queue()["files"] if f["id"] == str(file.id))

    def write(self) -> None:
        brief.write_briefs(self.db, self.org, self.today)
        standing.standing_job(self.db, self.org, self.today)
        self.db.expire_all()

    def picture(self, manager: bool = False) -> Row:
        response = self.client.get("/api/brief", headers=self.manager if manager else self.reader)
        assert response.status_code == 200, response.text
        picture: Row = response.json()["standing"]
        return picture

    def entry(self, file: Submission) -> Row:
        self.write()
        return next(f for f in self.picture()["files"] if f["submission_id"] == str(file.id))


@pytest.fixture
def book(db: Session, client: TestClient, sign_in: SignIn, dataset: Dataset) -> Iterator[Book]:
    # A working day of the sample book, before the planted file is effective soon.
    day = dataset.as_of + timedelta(weeks=4)
    with time_machine.travel(datetime.combine(day, time(17), UTC)):
        yield Book(db, client, sign_in, day)


@pytest.fixture
def flagged(book: Book, ai: Model, agent_replay: Callable[..., Any]) -> Submission:
    file = book.assign(41)
    assert file.stage == Stage.IN_REVIEW and file.effective_date
    assert (file.effective_date - book.today).days > 14
    skill_files(book.db)
    agent_replay("main.json")
    page = Page(book.client, book.reader, file)
    result = page.press()
    assert result.status_code == 202, result.text
    assert page.view()["undecided"] == 1
    book.sees(file)
    return file


def test_red_flags_wait_until_a_person_decides(
    book: Book, ai: Model, agent_replay: Callable[..., Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    file = book.assign(41)
    skill_files(book.db)
    agent_replay("main.json")

    def extra(_: str, data: Row) -> Row:
        if data["found"]:
            (spot,) = data["found"]
            data["found"].extend(
                {**spot, "quote": quote}
                for quote in (
                    "Visitor assaulted",
                    "parking lot; gate broken",
                    "in parking lot",
                    "No such loss",
                )
            )
        return data

    monkeypatch.setattr(ai, "_spots", PlaybookAnswerKey(extra))
    page = Page(book.client, book.reader, file)
    assert page.press().status_code == 202
    book.sees(file)
    flags = {
        f.quote: f
        for f in book.db.scalars(select(SpottedFlag).where(SpottedFlag.submission_id == file.id))
    }
    assert len(flags) == 5
    assert {quote for quote, flag in flags.items() if flag.evidence != Evidence.VERIFIED} == {
        "No such loss"
    }
    # The sample playbook has only red passages and one version.
    flags.pop("parking lot; gate broken").colour = FlagColour.GREEN
    flags.pop("in parking lot").is_current = False
    flags.pop("No such loss")
    first, second = sorted(flags.values(), key=lambda flag: flag.quote)
    first.created_at = datetime.combine(book.today, time(1), UTC)
    second.created_at = first.created_at - timedelta(days=1)
    book.db.flush()
    assert [m["text"] for m in book.entry(file)["marks"]] == ["2 red flags to confirm"]
    found = book.row(file)
    assert (found["title"], found["text"]) == (
        "2 red flags to confirm",
        f"Found by the AI check on {words(book.today - timedelta(days=1))}",
    )
    book.post(file, f"flags/{first.id}/confirm")
    assert book.row(file)["title"] == "1 red flag to confirm"
    assert [m["text"] for m in book.entry(file)["marks"]] == ["1 red flag to confirm"]
    book.post(file, f"flags/{second.id}/dismiss", reason="The same incident")
    assert book.entry(file)["group"] == book.row(file)["group"] == "moving"


def test_a_red_flag_nobody_can_decide_any_more_asks_for_nothing(
    book: Book, flagged: Submission
) -> None:
    assert book.entry(flagged)["group"] == "needs_you"
    book.post(flagged, "hand-off", note="Ready")
    assert book.entry(flagged)["group"] == book.row(flagged)["group"] == "moving"


def test_the_brief_written_at_that_moment_says_the_same(book: Book, flagged: Submission) -> None:
    arriving = book.assign(4)
    assert arriving.stage == Stage.RECEIVED
    next_day = datetime.fromisoformat(book.entry(flagged)["last_moved"]).date() + timedelta(days=1)
    with book.on(next_day):
        book.post(flagged, "notes", text="Checked the file")
    book.write()
    files = book.picture()["files"]
    own = {f["submission_id"]: f for f in files}
    assert datetime.fromisoformat(own[str(flagged.id)]["last_moved"]).date() == next_day
    assert own[str(flagged.id)]["group"] == "needs_you"
    assert [m["text"] for m in own[str(flagged.id)]["marks"]] == ["1 red flag to confirm"]
    assert own[str(arriving.id)]["group"] == "moving"
    team = book.picture(manager=True)["team"]["underwriters"]
    counts = next(r for r in team if r["user_id"] == str(book.uw.id))
    assert counts["needs_them"] == sum(f["group"] == "needs_you" for f in files)

    assert [(f["id"], f["group"]) for f in book.queue()["files"]] == [
        (f["submission_id"], f["group"]) for f in files
    ]


@pytest.fixture
def undated(book: Book, key: str, dataset: Dataset) -> Submission:
    body = _small(
        "unknown-date",
        dataset.brokers[0].producers[0].email,
        [
            {"path": "insured.legal_name", "value": "Lowhill Works LLC"},
            {"path": "submission.lines", "value": ["general_liability"]},
        ],
    )
    file = _submission(book.db, _post(book.client, key, body).json())
    book.post(file, "assign", underwriter_id=str(book.uw.id))
    assert file.effective_date is None
    return file


def test_where_the_others_stand(book: Book, undated: Submission) -> None:
    earlier = book.assign(7)
    later = book.assign(44)
    new = book.assign(4)
    with book.on(book.today - timedelta(days=5)):
        start = book.assign(30)
        book.post(start, "assign", underwriter_id=None)
    given = book.today - timedelta(days=1)
    with book.on(given):
        book.assign(30)
    assert start.stage == Stage.TRIAGED
    assert earlier.effective_date and later.effective_date
    assert earlier.effective_date < later.effective_date
    due = book.today + timedelta(days=9)
    for file, by in [(earlier, None), (later, due.isoformat())]:
        book.post(file, "waiting-on", party="broker", thing="loss runs", due_on=by)
    book.write()
    ours = [str(f.id) for f in (later, earlier, start, new)]
    assert [
        row["submission_id"] for row in book.picture()["files"] if row["submission_id"] in ours
    ] == ours
    handed, review = book.file(19), book.assign(49)
    last = datetime.fromisoformat(book.entry(review)["last_moved"]).date() + timedelta(days=1)
    with book.on(last):
        book.post(review, "notes", text="Checked the address")
    selected = [later, earlier, start, new, review, undated, handed]
    rows = [f for f in book.queue()["files"] if f["id"] in {str(s.id) for s in selected}]
    assert [f["id"] for f in rows] == [str(s.id) for s in selected]
    day = words(book.today)

    def since(file: Submission) -> str:
        return "Since " + words(
            file.stage_entered_at.astimezone(ZoneInfo(book.org.timezone)).date()
        )

    assert [(f["group"], f["title"], f["text"]) for f in rows] == [
        ("waiting", "Waiting on the broker", f"For loss runs · since {day} · due {words(due)}"),
        ("waiting", "Waiting on the broker", f"For loss runs · since {day} · no date given"),
        ("moving", "Not started yet", f"Assigned to you on {words(given)}"),
        ("moving", "Arriving", since(new)),
        ("moving", "In review", f"Last change on {words(last)}"),
        ("moving", "Arriving", since(undated)),
        ("moving", "Ready for rating", since(handed)),
    ]


@pytest.mark.parametrize(
    ("days", "title", "text"),
    [
        (14, "Effective soon", "Effective in 14 days"),
        (1, "Effective soon", "Effective in 1 day"),
        (0, "Effective soon", "Effective today"),
        (-1, "Effective date passed", "1 day ago"),
        (-3, "Effective date passed", "3 days ago"),
    ],
)
def test_an_effective_date_close_by_or_passed(book: Book, days: int, title: str, text: str) -> None:
    file = book.file(4)
    assert file.effective_date
    with book.on(file.effective_date - timedelta(days=days)):
        book.assign(4)
        found = book.row(file)
    assert (found["group"], found["title"], found["text"], found["also"]) == (
        "needs_you",
        title,
        text,
        [],
    )


def test_a_wait_on_the_reader_and_one_past_its_date(book: Book) -> None:
    on_me, late = book.assign(44), book.assign(30)
    due = book.today + timedelta(days=4)
    book.post(on_me, "waiting-on", party="underwriter", thing="a decision", due_on=due.isoformat())
    past = book.today - timedelta(days=2)
    with book.on(past):
        book.post(late, "waiting-on", party="broker", thing="loss runs", due_on=past.isoformat())
    first, second = book.row(on_me), book.row(late)
    assert (first["title"], first["text"]) == (
        "Waiting on you",
        f"For a decision · since {words(book.today)} · due {words(due)}",
    )
    assert (second["title"], second["text"]) == (
        "Past its date",
        "Waiting on the broker for loss runs · due 2 days ago",
    )
    assert first["also"] == [] and second["also"] == []


def test_the_most_pressing_reason_comes_first_and_the_others_follow(book: Book) -> None:
    file = book.assign(58)
    due = book.today + timedelta(days=9)
    book.post(file, "waiting-on", party="broker", thing="loss runs", due_on=due.isoformat())
    found = book.row(file)
    assert found["title"] == "1 item needs attention"
    assert found["text"] == file.attention[0]["message"]
    assert found["also"] == [
        "effective in 6 days",
        f"waiting on the broker for loss runs, due {words(due)}",
    ]


@pytest.mark.parametrize("days", [None, 9])
def test_a_waiting_file_comes_up_when_its_effective_date_is_close_until_the_hand_off(
    book: Book, days: int | None
) -> None:
    file = book.assign(7)
    assert file.effective_date
    day = file.effective_date - timedelta(days=5)
    due = (day + timedelta(days=days)).isoformat() if days else None
    with book.on(day):
        book.post(file, "waiting-on", party="broker", thing="loss runs", due_on=due)
        before = book.row(file)
        assert (before["group"], before["title"]) == ("needs_you", "Effective soon")
        book.post(file, "hand-off", note="Ready")
        after = book.row(file)
        assert (after["group"], after["title"]) == ("waiting", "Waiting on the broker")


def test_nothing_has_moved(book: Book, undated: Submission) -> None:
    with book.on(book.today + timedelta(days=8)):
        row = book.row(undated)
        assert (row["title"], row["text"]) == ("Nothing has moved", "For 6 working days")


@pytest.mark.parametrize("copies", [0, 2])
def test_a_follow_up_ready_and_two_without_a_reply(
    book: Book, undated: Submission, copies: int
) -> None:
    draft = book.post(undated, "drafts", template="missing_information")["drafts"][0]
    book.post(undated, f"drafts/{draft['id']}/copy")
    count = len(draft["items"])
    assert count > 1
    for step in range(copies + 1):
        day = book.today + timedelta(weeks=step + 1)
        with book.on(day):
            follow_up_job(book.db, book.org, day)
            if step < copies:
                ready = book.client.get(
                    f"/api/submissions/{undated.id}/follow-up", headers=book.reader
                ).json()["follow_up"]
                copied = book.client.post(
                    f"/api/follow-ups/{ready['id']}/copied", headers=book.reader
                )
                assert copied.status_code == 200, copied.text
            else:
                found = book.row(undated)
    expected = (
        ("Two follow-ups, no reply", "Call the broker or close the file")
        if copies
        else (
            "Follow-up ready to copy",
            f"The first follow-up to the broker · {count} things asked",
        )
    )
    assert (found["title"], found["text"]) == expected


def test_every_open_file_of_the_reader_and_no_other(book: Book, undated: Submission) -> None:
    book.post(undated, "waiting-on", party="underwriter", thing="a date")
    mine = book.db.scalars(
        select(Submission).where(
            Submission.organisation_id == book.org.id,
            Submission.assigned_underwriter_id == book.uw.id,
            Submission.stage.in_(
                ["received", "extracted", "cleared", "triaged", "in_review", "ready_for_rating"]
            ),
        )
    ).all()
    book.sees(*mine)
    body = book.queue()
    files = body["files"]
    assert len(files) == len(mine) and {f["id"] for f in files} == {str(s.id) for s in mine}
    open_tabs = [t["count"] for t in body["tabs"] if t["key"] not in ("bound", "closed")]
    assert sum(open_tabs) == len(files)
    due = [f["effective_date"] for f in files if f["group"] == "needs_you"]
    assert due[-1] is None and len(set(due)) >= 3
    assert due == sorted(due, key=lambda d: d or "9999-12-31")


def test_the_files_nobody_has_taken_are_the_ones_the_link_opens(book: Book) -> None:
    file = book.file(11)
    assert file.assigned_underwriter_id is None
    book.post(file, "waiting-on", party="broker", thing="loss runs")
    listed = book.client.get(
        "/api/submissions/queue", headers=book.reader, params={"tab": "to_work", "unassigned": True}
    ).json()["results"]
    assert listed["total"] and book.queue()["unassigned"] == listed["total"]


def test_it_shows_the_score_as_the_list_does(book: Book) -> None:
    files = book.queue()["files"]
    params: Row = {"page_size": 200, "underwriter_id": str(book.uw.id), "open": True}
    listed = book.client.get("/api/submissions", headers=book.reader, params=params)
    items = {i["id"]: i for i in listed.json()["items"]}
    fields = ("score", "score_state", "score_label", "structure", "tier", "effective_date")
    assert any(f["score"] for f in files)
    for f in files:
        assert {k: f[k] for k in fields} == {k: items[f["id"]][k] for k in fields}


def test_switched_off_it_says_so_and_names_no_file(book: Book) -> None:
    changed = book.client.put(
        "/api/tick/switch", headers=book.sign_in("margarethe"), json={"on": False}
    )
    assert changed.status_code == 200
    nothing = {"files": [], "unassigned": 0, "quiet_days": 0, "tabs": [], "today": None}
    assert book.queue() == {"on": False, **nothing}


def test_who_cannot_claim_a_file_is_refused(book: Book) -> None:
    assert book.client.get(PATH, headers=book.manager).status_code == 403


@pytest.mark.parametrize("document", [False, True])
def test_asking_marks_nothing_as_seen_and_changes_no_file(
    book: Book, flagged: Submission, office: Office, document: bool
) -> None:
    assert book.row(flagged)["score_label"] == "recalculated"
    db = book.db
    if document:
        office.adds(flagged, office.values({"building_value": 500_000}))
    else:
        book.post(flagged, "notes", text="Another change")

    def state() -> tuple[Any, ...]:
        db.flush()
        db.expire_all()
        files = db.execute(
            select(
                Submission.id,
                Submission.version,
                Submission.updated_at,
                Submission.stage,
                Submission.attention,
            ).order_by(Submission.id)
        )
        return (
            db.scalar(select(func.count()).select_from(Event)),
            db.scalar(select(func.count()).select_from(ActivityEvent)),
            list(files),
            db.execute(
                select(WaitingOn.id, WaitingOn.updated_at, WaitingOn.ended_at).order_by(
                    WaitingOn.id
                )
            ).all(),
        )

    before = state()
    label = book.row(flagged)["score_label"]
    assert label == ("preliminary" if document else "recalculated")
    db.flush()
    assert (
        db.scalar(select(AiCheck.seen_version).where(AiCheck.submission_id == flagged.id))
        == flagged.version
    )
    assert state() == before
    statements: list[str] = []

    def note(conn: Any, cursor: Any, statement: str, *_: Any) -> None:
        statements.append(statement.split()[0].upper())

    connection = db.connection()
    event.listen(connection, "before_cursor_execute", note)
    try:
        assert book.row(flagged)["score_label"] == label
        db.flush()
    finally:
        event.remove(connection, "before_cursor_execute", note)
    assert 0 < len(statements) <= 35
    assert not {"INSERT", "UPDATE", "DELETE"}.intersection(statements)
    assert state() == before
    listed = book.client.get(
        "/api/submissions/queue",
        headers=book.reader,
        params={"tab": "in_review", "underwriter_id": str(book.uw.id)},
    ).json()["results"]
    assert next(f for f in listed["items"] if f["id"] == str(flagged.id))["score_label"] == label


def test_more_files_ask_the_database_no_more_often(book: Book) -> None:
    statements: list[str] = []

    def note(conn: Any, cursor: Any, statement: str, *_: Any) -> None:
        statements.append(statement)

    db = book.db
    connection = db.connection()
    event.listen(connection, "before_cursor_execute", note)
    try:
        counts = []
        brokers = set()
        for number in (11, 13, 15, 18, 22, 23):
            brokers.add(book.assign(number).broker_id)
            db.expire_all()
            statements.clear()
            book.queue()
            counts.append(len(statements))
    finally:
        event.remove(connection, "before_cursor_execute", note)
    assert len(brokers) == 6
    assert max(counts) <= 35
    assert len(set(counts)) == 1


@pytest.mark.parametrize(("own_files_only", "most"), [(False, 36), (True, 40)])
def test_more_flags_ask_the_database_no_more_often(
    book: Book, monkeypatch: pytest.MonkeyPatch, own_files_only: bool, most: int
) -> None:
    """The list reads the other files of all its flags at once, also where it may not name them."""
    db, asked, counts = book.db, list[str](), []
    mine, theirs, *files = [book.assign(number) for number in (2, 1, 11, 13, 15, 18, 22, 23)]
    theirs.assigned_underwriter_id = seeded(db, "Dexter").id
    for number, file in enumerate(files):
        file.stage = Stage.IN_REVIEW
        other = theirs if number % 2 else mine
        alike = number in (2, 3)
        known = {"other": {"insured_id": str(other.insured_id)}} if alike else {}
        policy = {"incumbent": "other", "incumbent_policy": mine.reference} if number > 3 else {}
        db.add(
            ClearanceFinding(
                organisation_id=file.organisation_id,
                submission_id=file.id,
                kind=(
                    ClearanceKind.DUPLICATE,
                    ClearanceKind.SAME_INSURED,
                    ClearanceKind.COMPETING_BROKER,
                )[number // 2],
                other_submission_id=other.id,
                other_insured_id=other.insured_id if alike else None,
                basis={"other_reference": other.reference, **known, **policy},
                status=FindingStatus.OPEN,
            )
        )
        file.assigned_underwriter_id = None
    db.flush()
    if own_files_only:
        book.reader = through_gateway(book.client, monkeypatch, db, book.uw)

    def note(conn: Any, cursor: Any, statement: str, *_: Any) -> None:
        asked.append(statement)

    connection = db.connection()
    event.listen(connection, "before_cursor_execute", note)
    try:
        for file in files:
            file.assigned_underwriter_id = book.uw.id
            db.flush()
            db.expire_all()
            asked.clear()
            listed = {f["id"]: f["title"] for f in book.queue()["files"]}
            counts.append(len(asked))
    finally:
        event.remove(connection, "before_cursor_execute", note)
    titles = [listed[str(file.id)] for file in files]
    waits = "Waiting on a clearance decision" if own_files_only else "1 clearance flag to decide"
    assert titles == ["1 clearance flag to decide", waits] * 3
    assert max(counts) <= most
    # The first flag about a file they may not open reads who decides it.
    assert len(set(counts[1:])) == 1


@pytest.mark.parametrize("own_files_only", [False, True])
@pytest.mark.parametrize("what", ["decided", "names no file"])
def test_twenty_files_ask_the_database_as_often_as_one(
    book: Book, monkeypatch: pytest.MonkeyPatch, own_files_only: bool, what: str
) -> None:
    """The news of a flag that a manager decided, every second one about a file that the
    underwriter may not open, and a flag about an insured that has no file."""
    db, asked, counts = book.db, list[str](), []
    mine, theirs, *files = db.scalars(select(Submission).order_by(Submission.reference).limit(22))
    mine.assigned_underwriter_id = book.uw.id
    theirs.assigned_underwriter_id = seeded(db, "Dexter").id
    for number, file in enumerate(files):
        file.stage, file.assigned_underwriter_id = Stage.IN_REVIEW, book.uw.id
        file.effective_date = None
        alone = Insured(organisation_id=book.org.id, legal_name=f"Without A File {number}")
        other = theirs if number % 2 else mine
        db.add(alone)
        db.flush()
        flag = ClearanceFinding(
            organisation_id=book.org.id,
            submission_id=file.id,
            kind=ClearanceKind.DUPLICATE if what == "decided" else ClearanceKind.SAME_INSURED,
            other_submission_id=other.id if what == "decided" else None,
            other_insured_id=None if what == "decided" else alone.id,
            basis={"other_reference": other.reference} if what == "decided" else {},
            status=FindingStatus.OPEN,
        )
        db.add(flag)
        db.flush()
        if what == "decided":
            book.sees(file)
            answer = (ClearanceResolution.CARRY_ON, "Known", seeded(db, "Constance"))
            last = db.scalar(select(func.max(Event.occurred_at)))
            assert last
            with time_machine.travel(last + timedelta(seconds=1)):
                resolve_clearance(db, file, flag, *answer)
        file.assigned_underwriter_id = None
    db.flush()
    if own_files_only:
        book.reader = through_gateway(book.client, monkeypatch, db, book.uw)

    def note(conn: Any, cursor: Any, statement: str, *_: Any) -> None:
        asked.append(statement)

    connection = db.connection()
    event.listen(connection, "before_cursor_execute", note)
    try:
        for some in (files[:1], files[:5], files):
            for file in some:
                file.assigned_underwriter_id = book.uw.id
            db.flush()
            db.expire_all()
            asked.clear()
            listed = {f["id"]: f for f in book.queue()["files"]}
            counts.append(len(asked))
    finally:
        event.remove(connection, "before_cursor_execute", note)
    for number, file in enumerate(files):
        row = listed[str(file.id)]
        title, text = row["title"], row["text"]
        if what == "decided":
            hidden = own_files_only and number % 2
            said = "" if hidden else "Carry on · by Constance Achterberg"
            assert (title, text) == ("Clearance flag decided", said)
        elif own_files_only:
            assert "waiting on a clearance decision" in [title.lower(), *row["also"]]
        else:
            assert text.startswith(f"Possibly the same insured as Without A File {number} ")
    assert len(set(counts)) == 1, counts


@pytest.mark.parametrize(("alive", "more"), [("a part", 1), ("an agent", 7)])
def test_a_check_that_works_for_long_is_not_worked_out_twice(
    book: Book, ai: Model, agent_replay: Callable[..., Any], alive: str, more: int
) -> None:
    """However long ago it began, one with a sign of life is not over. The list asks whether it
    is, and is worked out once."""
    file, db = book.assign(41), book.db
    skill_files(db)
    agent_replay("main.json")
    app.dependency_overrides[check.get_scheduler] = Later
    assert Page(book.client, book.reader, file).press().status_code == 202
    began = db.scalars(select(AiCheck.started_at)).one()
    statements: list[str] = []

    def note(conn: Any, cursor: Any, statement: str, *_: Any) -> None:
        statements.append(statement)

    connection = db.connection()
    event.listen(connection, "before_cursor_execute", note)
    try:
        asked = []
        for minutes in (1, 14):
            at = began + timedelta(minutes=minutes)
            sign = at - timedelta(seconds=5) if alive == "a part" else began
            db.execute(update(AiCheck).values(updated_at=sign))
            db.expire_all()
            with time_machine.travel(at):
                book.reader = book.sign_in("priya")
                statements.clear()
                assert book.row(file)["title"] == "AI check running"
                asked.append(len(statements))
    finally:
        event.remove(connection, "before_cursor_execute", note)
    assert asked[0] <= 34 and asked[1] <= asked[0] + more


def request_items(book: Book, file: Submission, template: str = "missing_information") -> list[Row]:
    existing = book.client.get(f"/api/submissions/{file.id}/drafts", headers=book.reader)
    seen = {d["id"] for d in existing.json()["drafts"]}
    drafts = book.post(file, "drafts", template=template)["drafts"]
    (draft,) = [d for d in drafts if d["id"] not in seen]
    book.post(file, f"drafts/{draft['id']}/copy")
    return requests_on(book, file)


def requests_on(book: Book, file: Submission) -> list[Row]:
    answer = book.client.get(f"/api/submissions/{file.id}/ask", headers=book.reader)
    assert answer.is_success, answer.text
    return list(answer.json()["items"])


def other_file(book: Book, key: str, dataset: Dataset) -> Submission:
    body = _small(
        "second",
        dataset.brokers[0].producers[0].email,
        [
            {"path": "insured.legal_name", "value": "Mallow Lift LLC"},
            {"path": "submission.lines", "value": ["general_liability"]},
        ],
    )
    file = _submission(book.db, _post(book.client, key, body).json())
    book.post(file, "assign", underwriter_id=str(book.uw.id))
    return file


def ready_messages(book: Book) -> list[Row]:
    items = book.client.get("/api/brief", headers=book.reader).json()["items"]
    return [item for item in items if item["kind"] == "follow_up_ready"]


@pytest.mark.parametrize(
    "change,state",
    [
        ("received", "none"),
        ("copied", "copied"),
        ("dated", "not_due"),
        ("contact", "held"),
        ("one", "ready"),
    ],
)
def test_a_prepared_follow_up_has_to_be_due_now(
    book: Book,
    undated: Submission,
    key: str,
    dataset: Dataset,
    change: str,
    state: str,
) -> None:
    other = other_file(book, key, dataset)
    with book.on(book.today - timedelta(days=7)):
        request_items(book, undated, "missing_named_insureds")
        requests = request_items(book, undated, "missing_loss_runs")
        assert len(requests) == 2
        if change == "contact":
            request_items(book, other)
    follow_up_job(book.db, book.org, book.today)
    assert book.row(undated)["text"] == "The first follow-up to the broker · 2 things asked"
    if change in ("received", "one"):
        for item in requests[: 1 if change == "one" else 2]:
            book.post(undated, f"ask/{item['id']}/received")
        if change == "one":
            # Newly requested items are open too but have no step due yet.
            assert len(request_items(book, undated)) > len(requests)
    elif change == "dated":
        book.post(
            undated,
            "waiting-on",
            party="broker",
            thing="the application",
            due_on=book.today.isoformat(),
        )
    else:
        request_items(book, other if change == "contact" else undated, "follow_up")
    row = book.row(undated)
    entry = book.entry(undated)
    assert entry["follow_up"]["state"] == state
    assert (row["title"] == "Follow-up ready to copy") == (state == "ready")
    assert ("follow_up_ready" in [m["kind"] for m in entry["marks"]]) == (state == "ready")
    assert entry["group"] == row["group"]
    messages = ready_messages(book)
    team = book.picture(manager=True)["team"]["underwriters"]
    counts = next(r for r in team if r["user_id"] == str(book.uw.id))
    assert counts["to_copy"] == len(messages) == int(state == "ready")
    if state == "ready":
        assert row["text"] == "The first follow-up to the broker · 1 thing asked"
        assert "1 thing asked" in messages[0]["text"]


def test_both_files_of_a_prepared_follow_up_must_be_readable(
    book: Book, undated: Submission, key: str, dataset: Dataset
) -> None:
    from app.auth import cases

    other = other_file(book, key, dataset)
    with book.on(book.today - timedelta(days=7)):
        request_items(book, undated)
        request_items(book, other)
    follow_up_job(book.db, book.org, book.today)
    path = f"/api/submissions/{undated.id}/follow-up"

    def draft() -> Row | None:
        response = book.client.get(path, headers=book.reader)
        assert response.is_success, response.text
        result: Row | None = response.json()["follow_up"]
        return result

    made = draft()
    assert made and len(made["files"]) == 2
    assert book.row(undated)["title"] == "Follow-up ready to copy"
    book.post(other, "assign", underwriter_id=None)
    cases.restrict(book.db, book.uw)
    assert draft() is None
    assert book.row(undated)["title"] != "Follow-up ready to copy"


def test_dropping_a_line_ends_its_unanswered_request(book: Book) -> None:
    file = book.assign(47)
    assert len(file.lines) == 2
    items = request_items(book, file, "missing_loss_runs")
    wanted = min((i for i in items if i["line"]), key=lambda i: i["label"])
    for i in items:
        if i != wanted:
            book.post(file, f"ask/{i['id']}/received")
    for weeks in [1, 2]:
        with book.on(book.today + timedelta(weeks=weeks)):
            request_items(book, file, "follow_up")
    with book.on(book.today + timedelta(weeks=3)):
        assert book.row(file)["title"] == "Two follow-ups, no reply"
        book.post(
            file, "triage/drop-line", line=wanted["line"], reason="Insured no longer requests it"
        )
        closed = next(i for i in requests_on(book, file) if i["id"] == wanted["id"])
        assert closed["received_on"] and closed["received_by"] is None
        after = book.row(file)
        assert "no reply" not in str([after["title"], after["also"]])
        history = book.client.get(f"/api/submissions/{file.id}/activity", headers=book.reader)
        assert "No longer missing, but not received: " + wanted["label"] in history.text


@pytest.mark.parametrize(
    "work",
    [
        "opened",
        "note",
        "draft",
        "outside",
        "hide",
        "show",
        "recommend",
        "remove endorsement",
        "add endorsement",
        "exclude",
        "include",
        "remove row",
        "restore row",
        "renewal",
        "clear renewal",
    ],
)
def test_only_work_by_a_person_ends_a_quiet_spell(book: Book, work: str) -> None:
    file = book.assign(41)
    base = f"/api/submissions/{file.id}"
    reason = "Updated instructions"
    if work in ("remove endorsement", "add endorsement"):
        handoff = book.client.get(base + "/handoff", headers=book.reader).json()
        selection = next(
            s["selection"] for s in handoff["lines"][0]["selections"] if s["selection"]["selected"]
        )
        change = {
            "line": "general_liability",
            "endorsement_code": selection["endorsement"]["code"],
            "reason": reason,
        }
        if work == "add endorsement":
            book.post(file, "endorsements", selected=False, **change)
    if work in ("exclude", "include"):
        claims = book.post(file, "claims", line="general_liability", claim_number="CR-001")[
            "claims"
        ]
        claim = next(c for c in claims if c["claim_number"] == "CR-001")
        exclusion = f"claims/{claim['id']}/exclude"
        if work == "include":
            book.post(file, exclusion, excluded=True, reason=reason)
    if work in ("remove row", "restore row"):
        row = book.post(
            file,
            "rows/exposures",
            values={"line": "general_liability", "measure": "sales", "amount": "10"},
        )
        path = f"rows/exposures/{row['id']}"
        if work == "restore row":
            book.post(file, path + "/remove", reason=reason)
    if work in ("hide", "show"):
        finding = book.post(file, "outside/workplace-safety")["findings"][0]
        hide = f"outside/findings/{finding['id']}/hide"
        if work == "show":
            book.post(file, hide, hidden=True, reason=reason)
    if work in ("renewal", "clear renewal"):

        def mark(value: bool) -> None:
            response = book.client.put(
                base + "/renewal",
                headers=book.manager,
                json={"is_renewal": value, "reason": reason},
            )
            assert response.is_success, response.text

        if file.is_renewal != (work == "clear renewal"):
            mark(work == "clear renewal")
    last = datetime.fromisoformat(book.entry(file)["last_moved"]).date()
    day = max(book.today, last) + timedelta(days=14)
    day -= timedelta(days=day.weekday())
    with book.on(day):
        book.today = day
        assert "nothing_moved" in {m["kind"] for m in book.entry(file)["marks"]}
        if work == "opened":
            assert book.client.post(base + "/opened", headers=book.reader).status_code == 200
        elif work == "note":
            book.post(file, "notes", text="Called the broker")
        elif work == "draft":
            book.post(file, "drafts", template="missing_information")
        elif work == "outside":
            book.post(file, "outside/workplace-safety")
        elif work in ("hide", "show"):
            book.post(file, hide, hidden=work == "hide", reason=reason)
        elif work == "recommend":
            book.post(file, "endorsements/run-again")
        elif work in ("add endorsement", "remove endorsement"):
            book.post(file, "endorsements", selected=work == "add endorsement", **change)
        elif work in ("exclude", "include"):
            book.post(file, exclusion, excluded=work == "exclude", reason=reason)
        elif work in ("renewal", "clear renewal"):
            mark(work == "renewal")
        elif work == "remove row":
            book.post(file, path + "/remove", reason=reason)
        else:
            book.post(file, path + "/restore")
        found = book.entry(file)
        assert ("nothing_moved" in {m["kind"] for m in found["marks"]}) == (work == "opened")
        if work != "opened":
            assert datetime.fromisoformat(found["last_moved"]).date() == day


@pytest.mark.parametrize("other", [False, True])
def test_only_an_individual_rescore_settles_the_triage_decision(
    book: Book, office: Office, other: bool
) -> None:
    file = book.assign(30)
    assert file.stage == Stage.TRIAGED and not file.attention

    def scores() -> int:
        return sum(e["action"] == "triage.scored" for e in office.log(file))

    before = scores()
    if other:
        office.corrects(file, "effective_date", (book.today + timedelta(days=60)).isoformat())
    else:
        office.corrects(file, "requested_coverage.general_liability.governing_state", "VT")

    def decisions() -> set[str]:
        book.db.expire_all()
        return {
            note["decision"]
            for note in file.attention
            if note.get("code") == "decision_may_not_hold"
        }

    remaining = {"clearance"} if other else set()
    assert scores() == before + 1
    assert decisions() == remaining | {"triage"}
    assert book.row(file)["group"] == "needs_you"
    many = book.client.post("/api/triage/rescore", headers=book.manager)
    assert many.is_success, many.text
    assert decisions() == remaining | {"triage"}
    single = book.client.post(f"/api/submissions/{file.id}/triage/rescore", headers=book.manager)
    assert single.is_success, single.text
    assert decisions() == remaining
    assert book.row(file)["group"] == ("needs_you" if other else "moving")


def test_every_action_without_an_event_says_whether_it_moves_a_file() -> None:
    import ast

    from app import events
    from test_depth_machinery import APP, _action_literals

    not_work = {
        "ai_check.finished",
        "agent.accepted",
        "agent.cancelled",
        "agent.defined",
        "agent.finding_recorded",
        "agent.run_failed",
        "agent.run_finished",
        "agent.run_started",
        "agent.run_stopped_at_cap",
        "agent.settings_changed",
        "review.reserved",
        "export.authorized",
        "clearance.cleared_without_minimum",
        "clearance.extended",
        "clearance.letter_effective",
        "clearance.reply_after_lapse",
        "clearance.settings_changed",
        "sanctions.not_screened",
        "clearance.flag_withdrawn",
        "clearance.same_insured_matched",
        "config.discarded",
        "config.drafted",
        "config.edited",
        "config.returned",
        "broker.added",
        "broker.removed",
        "delivery.failed",
        "delivery.processed",
        "delivery.rejected",
        "delivery.taken_in_again",
        "delivery.waiting",
        "document.extraction_failed",
        "email.attachment_opened",
        "email.deleted",
        "email.read",
        "installation.initialised",
        "installation.enrolled",
        "installation.revoked",
        "installation.sealed",
        "installation.retention",
        "installation.reconciled",
        "field.added",
        "field.changed",
        "field.rejected",
        "field.retired",
        "guide.ask_again",
        "guide.asked",
        "guide.asking_failed",
        "guide.drafted",
        "guide.drafting",
        "guide.drafting_failed",
        "guide.message",
        "guide.replied",
        "guide.reply_failed",
        "guide.uploaded",
        "handoff.handed_off",
        "handoff.waiting",
        "outcome.line_premium_reported",
        "outcome.line_premium_replaced",
        "outcome_import.loaded",
        "outcome_import.row_settled",
        "outcome_import.row_dismissed",
        "ingestion.key_issued",
        "ingestion.key_revoked",
        "ingestion.sender_created",
        "passage.decided",
        "flag.retired",
        "playbook.read",
        "playbook.read_failed",
        "portfolio.target_removed",
        "portfolio.target_set",
        "follow_up.prepared",
        "feedback.given",
        "ask.item_not_needed",
        "premises.position_cleared",
        "rule.added",
        "rule.decided",
        "rule.edited",
        "rule.kept",
        "rule.removed",
        "rules.decided",
        "rules.evaluated",
        "submission.follow_up_failed",
        "assignment.rules_changed",
        "replay.ran",
        "assistant.started",
        "summary.not_written",
        "summary.stale",
        "triage.waiting",
        "view.deleted",
        "view.saved",
        "clock.set",
        "suggestion.written",
        "suggestion.kept",
        "suggestion.withdrawn",
        "suggestion.emailed",
        "suggestion.email_failed",
        "suggestion.email_not_set_up",
        "tick.settings_changed",
        "tick.switch_changed",
    }
    # Also catch the first action with a new prefix.
    named = {
        value.value
        for path in APP.rglob("*.py")
        for node in ast.walk(ast.parse(path.read_text()))
        if isinstance(node, ast.keyword) and node.arg == "action"
        for value in ast.walk(node.value)
        if isinstance(value, ast.Constant) and isinstance(value.value, str) and "." in value.value
    }
    assert named | _action_literals() <= set(events.MAPPED) | events.NOT_EVENTS
    assert events.NOT_EVENTS - not_work == events.FILE_WORK
    assert not_work <= events.NOT_EVENTS


def test_starting_the_check_counts_as_work(
    book: Book, ai: Model, agent_replay: Callable[..., Any]
) -> None:
    file = book.assign(41)
    skill_files(book.db)
    agent_replay("main.json")
    day = datetime.fromisoformat(book.entry(file)["last_moved"]).date() + timedelta(weeks=2)
    day += timedelta(days=(-day.weekday()) % 7)
    with book.on(day):
        book.today = day
        assert "nothing_moved" in {m["kind"] for m in book.entry(file)["marks"]}
        assert Page(book.client, book.reader, file).press().status_code == 202
        assert datetime.fromisoformat(book.entry(file)["last_moved"]).date() == day


def test_automatic_recommendations_are_not_work_by_a_person(book: Book) -> None:
    from app.handoff.endorsements import recommend_on_review

    file = book.assign(30)
    day = datetime.fromisoformat(book.entry(file)["last_moved"]).date() + timedelta(days=1)
    day += timedelta(days=(-day.weekday()) % 7)
    with book.on(day):
        book.post(file, "triage/move-to-review", note=None)
    with book.on(day + timedelta(days=1)):
        book.today = day + timedelta(days=1)
        book.db.refresh(file)
        assert recommend_on_review(book.db, file) is not None
        assert datetime.fromisoformat(book.entry(file)["last_moved"]).date() == day


def test_the_three_reasons_a_wait_can_outrank(
    book: Book, flagged: Submission, office: Office
) -> None:
    office.corrects(flagged, "effective_date", (book.today + timedelta(days=50)).isoformat())
    yesterday = book.today - timedelta(days=1)
    with book.on(yesterday):
        book.post(
            flagged,
            "waiting-on",
            party="underwriter",
            thing="a decision",
            due_on=yesterday.isoformat(),
        )
    row = book.row(flagged)
    assert row["title"] == "Waiting on you"
    assert row["also"] == ["due 1 day ago", "1 red flag to confirm", "2 items need attention"]


def test_a_follow_up_between_attention_and_older_unanswered_requests(
    book: Book, office: Office
) -> None:
    file = book.assign(47)
    office.corrects(file, "effective_date", (book.today + timedelta(days=7)).isoformat())
    with book.on(book.today - timedelta(weeks=3)):
        older = request_items(book, file, "missing_named_insureds")
    for weeks in [2, 1]:
        with book.on(book.today - timedelta(weeks=weeks)):
            request_items(book, file, "follow_up")
    with book.on(book.today - timedelta(days=7)):
        assert len(request_items(book, file)) > len(older)
    follow_up_job(book.db, book.org, book.today)
    row = book.row(file)
    assert row["title"] == "2 items need attention"
    assert row["also"] == [
        "a follow-up is ready to copy",
        "two follow-ups copied, no reply: call the broker or close the file",
        "effective in 7 days",
    ]


def test_an_effective_date_comes_before_a_quiet_spell(book: Book) -> None:
    file = book.assign(41)
    assert file.effective_date
    day = max(
        file.effective_date,
        datetime.fromisoformat(book.entry(file)["last_moved"]).date() + timedelta(weeks=2),
    )
    with book.on(day):
        row = book.row(file)
    assert row["title"] in ("Effective soon", "Effective date passed")
    assert len(row["also"]) == 1 and row["also"][0].startswith("nothing has moved")


def test_an_outside_flag_without_a_document_does_not_need_confirmation(
    book: Book, ai: Model, agent_replay: Callable[..., Any]
) -> None:
    from app.guide import spotting

    file = book.assign(41)
    skill_files(book.db)
    agent_replay("limited.json")
    book.post(file, "outside/workplace-safety")
    findings = spotting.findings(book.db, file)
    assert findings
    ai.spots = {
        "found": [
            {
                "look_for": "L1",
                "source": f"F{n}",
                "page": 0,
                "quote": finding.summary,
                "statement": finding.summary,
            }
            for n, finding in enumerate(findings, start=1)
        ]
    }
    assert Page(book.client, book.reader, file).press().status_code == 202
    book.sees(file)
    flags = book.db.scalars(select(SpottedFlag).where(SpottedFlag.submission_id == file.id)).all()
    assert any(
        f.evidence == Evidence.VERIFIED
        and f.colour == FlagColour.RED
        and f.outside_finding_id
        and f.document_id is None
        and f.is_current
        for f in flags
    )
    assert book.row(file)["group"] == book.entry(file)["group"] == "moving"


def test_an_assignment_with_no_recorded_day(book: Book) -> None:
    from app.enums import EventKind
    from sqlalchemy.orm import ORMExecuteState, with_loader_criteria

    file = book.assign(30)

    # The file and its owner are known even when the event history starts later.
    @event.listens_for(book.db, "do_orm_execute")
    def without_assignment(state: ORMExecuteState) -> None:
        if state.is_select:
            state.statement = state.statement.options(
                with_loader_criteria(Event, Event.kind != EventKind.ASSIGNED)
            )

    assert book.row(file)["text"] == "Assigned to you"
