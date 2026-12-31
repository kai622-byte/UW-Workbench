"""The live queue and the standing picture of the same files (depth contract 15)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import pytest
import time_machine
from app.enums import FlagColour, Stage
from app.models import Organisation, SpottedFlag, Submission, User
from app.tick import brief, standing
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_ai_check import Model, Page
from test_ai_check import ai as ai
from uw_evals.agent_replay import skill_files
from uw_evals.playbook import PlaybookAnswerKey
from uw_synth import Dataset

SignIn = Callable[[str], dict[str, str]]
Row = dict[str, Any]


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
        return result

    def assign(self, number: int) -> Submission:
        file = self.file(number)
        self.post(file, "assign", underwriter_id=str(self.uw.id))
        return file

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
                for quote in ("Visitor assaulted", "gate broken", "in parking lot", "No such loss")
            )
        return data

    monkeypatch.setattr(ai, "_spots", PlaybookAnswerKey(extra))
    page = Page(book.client, book.reader, file)
    assert page.press().status_code == 202
    flags = {
        f.quote: f
        for f in book.db.scalars(select(SpottedFlag).where(SpottedFlag.submission_id == file.id))
    }
    assert len(flags) == 5
    # The sample playbook has only red passages and one version.
    flags.pop("gate broken").colour = FlagColour.GREEN
    flags.pop("in parking lot").is_current = False
    flags.pop("No such loss")
    book.db.flush()
    first, second = sorted(flags.values(), key=lambda flag: flag.quote)
    assert [m["text"] for m in book.entry(file)["marks"]] == ["2 red flags to confirm"]
    book.post(file, f"flags/{first.id}/confirm")
    assert [m["text"] for m in book.entry(file)["marks"]] == ["1 red flag to confirm"]
    book.post(file, f"flags/{second.id}/dismiss", reason="The same incident")
    assert book.entry(file)["group"] == "moving"


def test_a_red_flag_nobody_can_decide_any_more_asks_for_nothing(
    book: Book, flagged: Submission
) -> None:
    assert book.entry(flagged)["group"] == "needs_you"
    book.post(flagged, "hand-off", note="Ready")
    assert book.entry(flagged)["group"] == "moving"


def test_the_brief_written_at_that_moment_says_the_same(book: Book, flagged: Submission) -> None:
    arriving = book.assign(4)
    assert arriving.stage == Stage.RECEIVED
    book.post(flagged, "notes", text="Checked the file")
    book.write()
    files = book.picture()["files"]
    own = {f["submission_id"]: f for f in files}
    assert own[str(flagged.id)]["group"] == "needs_you"
    assert [m["text"] for m in own[str(flagged.id)]["marks"]] == ["1 red flag to confirm"]
    assert own[str(arriving.id)]["group"] == "moving"
    team = book.picture(manager=True)["team"]["underwriters"]
    counts = next(r for r in team if r["user_id"] == str(book.uw.id))
    assert counts["needs_them"] == sum(f["group"] == "needs_you" for f in files)


def test_where_the_others_stand(book: Book) -> None:
    earlier = book.assign(7)
    later = book.assign(44)
    new = book.assign(4)
    start = book.assign(30)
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
