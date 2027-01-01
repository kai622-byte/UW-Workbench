"""After a person's answer clearance compares with every file of the office, also where people
see only their own, and tells them nothing of the others (depth contract 15, F5)."""

from __future__ import annotations

import time
import uuid
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from app import listeners, workflow
from app.auth import cases
from app.auth.deps import SESSION_HEADER
from app.clearance import engine
from app.config import get_settings
from app.db import get_sessionmaker
from app.enums import ClearanceKind, FindingStatus, Line, RoleKey, Stage
from app.models import (
    ActivityEvent,
    Broker,
    ClearanceFinding,
    Insured,
    Submission,
    SubmissionLink,
    User,
)
from app.workflow.version import VERSION_HEADER
from fastapi.testclient import TestClient
from sqlalchemy import event, func, select, text
from sqlalchemy.orm import Session
from test_after_a_deletion import office as office
from test_after_a_hand_off import Desk, restricted
from test_after_a_hand_off import asked_behind_a_gateway_too as asked_behind_a_gateway_too
from test_after_a_hand_off import desk as desk
from test_an_open_flag_holds import HIDDEN, PARTS, alike, refused, told
from test_ingestion import key as key
from test_limited_reader import Headers, every_address, give_role, seeded, through_gateway
from test_needs_you import book as book
from test_settled_by_a_hand_off import Row

SignIn = Callable[[User], Headers]
CLASHES = [
    ClearanceKind.DUPLICATE,
    ClearanceKind.SECOND_WHOLESALER,
    ClearanceKind.COMPETING_BROKER,
]


@pytest.fixture
def signs_in(desk: Desk, monkeypatch: pytest.MonkeyPatch) -> SignIn:
    def signs(user: User) -> Headers:
        return through_gateway(desk.book.client, monkeypatch, desk.book.db, user)

    return signs


def of_their_own(desk: Desk) -> Submission:
    """An earlier file that they may open: its insured looks like theirs, and nothing clashes."""
    known = alike(desk)
    known.lines = [next(line for line in Line if line not in desk.file.lines)]
    desk.book.db.flush()
    return known


def of_a_colleague(
    desk: Desk, known: Insured, number: int = 42, kind: ClearanceKind | None = None, **also: Any
) -> Submission:
    """An earlier file that clashes with theirs once their insured is `known`, under a name
    and a broker found nowhere else. They may not open it."""
    db, mine, other = desk.book.db, desk.file, desk.book.file(number)
    token = uuid.uuid4().hex[:8]
    here = {"street": "1 Test Row", "city": "Testville", "state": "GA", "postal_code": "30001"}
    new = Broker(
        organisation_id=mine.organisation_id, name=f"Zyxwell {token}", appointed=True, **here
    )
    insured = Insured(
        organisation_id=mine.organisation_id,
        legal_name=f"Quillon {token} Holdings",
        same_as_insured_id=engine.root_id(known),
    )
    db.add_all([new, insured])
    db.flush()
    other.insured_id, other.broker_id = insured.id, mine.broker_id
    other.producer_id = other.office_id = other.retail_broker_id = None
    if kind is not None and kind != ClearanceKind.DUPLICATE:
        other.broker_id = new.id
    if kind == ClearanceKind.SECOND_WHOLESALER:
        other.retail_broker_id = mine.retail_broker_id = desk.book.file(22).broker_id
    other.lines, other.stage = [*mine.lines], Stage.IN_REVIEW
    other.effective_date, other.cleared_until = mine.effective_date, mine.cleared_until
    other.received_at = mine.received_at - timedelta(days=5)
    other.assigned_underwriter_id = seeded(db, "Dexter").id
    for name, value in also.items():
        setattr(other, name, value)
    db.flush()
    db.expire_all()
    return other


def answers(desk: Desk, headers: Headers, about: Submission, answer: str = "same_insured") -> Row:
    path = f"/api/submissions/{desk.file.id}/clearance"
    found = desk.book.client.get(path, headers=headers).json()["findings"]
    [flag] = [
        f["finding"]["id"]
        for f in found
        if f["finding"]["status"] == "open" and f["finding"]["other_submission_id"] == str(about.id)
    ]
    done = desk.book.client.post(
        f"{path}/{flag}/resolve",
        headers=headers,
        json={"resolution": answer, "reason": "One owner"},
    )
    desk.book.db.expire_all()
    assert done.status_code == 200, done.text
    result: Row = done.json()
    return result


def waiting(desk: Desk) -> list[tuple[ClearanceKind, uuid.UUID | None]]:
    found = engine.open_findings(desk.book.db, desk.file)
    return [(ClearanceKind(f.kind), f.other_submission_id) for f in found]


@pytest.mark.parametrize("kind", CLASHES)
def test_same_insured_brings_up_a_colleagues_file(
    desk: Desk, signs_in: SignIn, kind: ClearanceKind
) -> None:
    book = desk.book
    with desk.later(0):
        known = of_their_own(desk)
        other = of_a_colleague(desk, known.insured, kind=kind)
        book.reader = signs_in(book.uw)
        # With the answer itself, and not a while after it: the page shows what it is given.
        said = answers(desk, book.reader, known)
        assert said["hold"] == {"what": "flag", "reason": HIDDEN, "count": 0}
        assert waiting(desk) == [(kind, other.id)]
        assert refused(desk) == HIDDEN
        answers(desk, signs_in(seeded(book.db, "Constance")), other, "carry_on")
        book.reader = signs_in(book.uw)
        assert told(desk)["hold"] is None
        desk.hands_off()


@pytest.mark.parametrize("who", ["Priya", "Constance"])
@pytest.mark.parametrize("clashes", [True, False])
def test_it_is_cleared_only_once_every_file_was_looked_at(
    desk: Desk, signs_in: SignIn, monkeypatch: pytest.MonkeyPatch, clashes: bool, who: str
) -> None:
    """An answer does the same whoever gives it: each entry once and in their name, and what
    follows is asked for once, after all of it is kept."""
    db, asked = desk.book.db, list[tuple[str, Stage | None]]()

    def follows(item: listeners.Pending) -> None:
        stage = db.scalar(select(Submission.stage).where(Submission.id == item.submission_id))
        asked.append((item.target, stage))

    with desk.later(0):
        known = of_their_own(desk)
        other = of_a_colleague(desk, known.insured)
        other.lines = other.lines if clashes else known.lines
        desk.file.stage = Stage.EXTRACTED
        person = seeded(db, who)
        headers = signs_in(person)
        before = datetime.now(UTC)
        monkeypatch.setattr(listeners, "mode", "inline")
        monkeypatch.setattr(listeners, "run", follows)
        answers(desk, headers, known)
        entries = db.execute(
            select(ActivityEvent.action, ActivityEvent.actor_user_id).where(
                ActivityEvent.submission_id == desk.file.id, ActivityEvent.occurred_at >= before
            )
        ).all()
        decided = {
            ("clearance.flag_resolved", person.id),
            ("clearance.same_insured_confirmed", person.id),
        }
        if clashes:
            assert (desk.file.stage, waiting(desk)) == (
                Stage.EXTRACTED, [(ClearanceKind.DUPLICATE, other.id)],
            )  # fmt: skip
            assert asked == []
            expected = {*decided, ("clearance.flag_raised", None)}
        else:
            assert (desk.file.stage, waiting(desk)) == (Stage.CLEARED, [])
            assert asked == [(target, Stage.CLEARED) for target in workflow.STAGE_LISTENERS]
            expected = {*decided, ("submission.stage_changed", person.id)}
        assert Counter(tuple(e) for e in entries) == Counter(expected)


@pytest.mark.parametrize("answer", ["same_insured", "not_the_same"])
def test_the_links_and_the_renewal_mark_stay(desk: Desk, signs_in: SignIn, answer: str) -> None:
    db = desk.book.db
    with desk.later(0):
        bound = of_a_colleague(
            desk, desk.file.insured, stage=Stage.BOUND, expiration_date=desk.file.effective_date
        )
        desk.file.stage = Stage.EXTRACTED
        known = alike(desk)
        engine.run(db, desk.file)

        def kept() -> tuple[bool, uuid.UUID | None, bool]:
            links = select(SubmissionLink.earlier_submission_id).where(
                SubmissionLink.submission_id == desk.file.id
            )
            file = desk.file
            return file.is_renewal, file.renewal_of_submission_id, bound.id in db.scalars(links)

        assert kept() == (True, bound.id, True)
        answers(desk, signs_in(desk.book.uw), known, answer)
        assert kept() == (True, bound.id, True)


@pytest.mark.parametrize("hidden", [0, 1, 2])
def test_an_answer_tells_nothing_of_the_files_it_was_compared_with(
    desk: Desk, signs_in: SignIn, hidden: int
) -> None:
    """Neither in words nor by a number: only that somebody else decides a flag first."""
    book = desk.book
    with desk.later(0):
        known = of_their_own(desk)
        others = [of_a_colleague(desk, known.insured, n) for n in (42, 43)[:hidden]]
        secrets = [
            str(secret)
            for other in others
            for secret in (
                other.id, other.reference, other.insured_id, other.insured.legal_name,
                other.assigned_underwriter_id,
            )
        ]  # fmt: skip
        secrets += ["uplicate"] if hidden else []
        book.reader = signs_in(book.uw)
        before, log = told(desk)["version"], f"/api/submissions/{desk.file.id}/activity"
        had = {entry["id"] for entry in book.client.get(log, headers=book.reader).json()}
        said = answers(desk, book.reader, known)
        assert said["version"] == told(desk)["version"] == before + 2
        entries = book.client.get(log, headers=book.reader).json()
        assert {e["action"] for e in entries if e["id"] not in had} == {
            "clearance.flag_resolved", "clearance.same_insured_confirmed",
        }  # fmt: skip
        assert said["hold"] == ({"what": "flag", "reason": HIDDEN, "count": 0} if hidden else None)
        assert len(waiting(desk)) == hidden
        book.write()
        heard = {"the answer": str(said)}
        for address in [*every_address(desk.file.id), "/submissions/needs-you"]:
            got = book.client.get(f"/api{address}", headers=book.reader)
            assert got.status_code < 500, f"{address}: {got.text}"
            if got.status_code == 200:
                heard[address] = got.text
        assert {*heard} >= {f"/submissions/{desk.file.id}{part}" for part in PARTS}
        assert [(a, s) for a, text in heard.items() for s in secrets if s in text] == []


def test_an_error_in_clearance_undoes_the_answer(
    desk: Desk, signs_in: SignIn, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = desk.book.db
    with desk.later(0):
        known = of_their_own(desk)
        of_a_colleague(desk, known.insured)
        headers = signs_in(desk.book.uw)

        def state() -> tuple[Any, ...]:
            db.expire_all()
            entries = select(func.count()).where(ActivityEvent.submission_id == desk.file.id)
            version = select(Submission.version).where(Submission.id == desk.file.id)
            return (
                waiting(desk),
                desk.file.insured.same_as_insured_id,
                *(db.scalar(s) for s in (entries, version)),
            )

        before = state()
        raised = engine._raise_flags

        def fails(*args: Any) -> None:
            raised(*args)
            raise RuntimeError("halfway")

        monkeypatch.setattr(engine, "_raise_flags", fails)
        with pytest.raises(RuntimeError, match="halfway"):
            answers(desk, headers, known)
        assert state() == before


def test_the_whole_office_is_seen_in_the_persons_own_transaction(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What they have not saved yet is seen and what it writes is read again; what it asks for
    waits for their commit; and they see no more than before, in it and after it."""
    db, ran = desk.book.db, list[listeners.Pending]()
    monkeypatch.setattr(listeners, "mode", "inline")
    monkeypatch.setattr(listeners, "run", ran.append)
    hidden = of_a_colleague(desk, desk.file.insured).id
    file, item = desk.file, listeners.Pending("a:b", desk.file.id, desk.file.organisation_id, None)
    db.commit()
    ran.clear()

    def work(ends: Callable[[], None]) -> None:
        file.clearance_revocation_reason = "Not saved yet"
        with cases.whole_office(db) as office:
            assert office is not db and office.connection() is db.connection()
            # First of all: a question asked of `db` would save it.
            mine = office.get_one(Submission, item.submission_id)
            assert mine is not file and mine.clearance_revocation_reason == "Not saved yet"
            assert office.get(Submission, hidden) is not None
            assert db.get(Submission, hidden) is None
            mine.clearance_revocation_reason = "Written for the office"
            listeners.queue(office, [item])
        assert file.clearance_revocation_reason == "Written for the office"
        assert db.get(Submission, hidden) is None
        assert ran == []
        ends()

    restricted(db, desk.book.uw, lambda: work(db.rollback))
    assert ran == [] and file.clearance_revocation_reason is None
    restricted(db, desk.book.uw, lambda: work(db.commit))
    assert ran == [item]


def test_who_sees_everything_works_in_their_own_session(db: Session) -> None:
    asked: list[str] = []

    def capture(_conn: Any, _cursor: Any, sql: str, *_args: Any) -> None:
        asked.append(sql)

    connection = db.connection()
    event.listen(connection, "before_cursor_execute", capture)
    try:
        with cases.whole_office(db) as office:
            assert office is db
    finally:
        event.remove(connection, "before_cursor_execute", capture)
    assert asked == []


def test_what_a_revoked_clearance_held_is_looked_at_whoever_has_the_file(
    desk: Desk, signs_in: SignIn
) -> None:
    """Who may revoke need not see every file: the flags about this one go all the same."""
    book, db = desk.book, desk.book.db
    approver = book.uw
    give_role(db, approver, RoleKey.CONFIGURATION_APPROVER)
    with desk.later(0):
        later = of_a_colleague(desk, desk.file.insured, kind=ClearanceKind.COMPETING_BROKER)
        later.received_at = desk.file.received_at + timedelta(days=1)
        later.stage = Stage.EXTRACTED
        db.flush()
        engine.run(db, later)
        db.expire_all()
        [flag] = engine.open_findings(db, later)
        assert (flag.kind, flag.other_submission_id) == (
            ClearanceKind.COMPETING_BROKER, desk.file.id,
        )  # fmt: skip
        desk.file.clearance_escalated_at = datetime.now(UTC)
        db.flush()
        drawn = later.version
        done = book.client.post(
            f"/api/submissions/{desk.file.id}/clearance/revoke",
            headers=signs_in(approver),
            json={"reason": "No agreement"},
        )
        assert done.status_code == 200, done.text
        assert later.reference not in done.text and str(later.id) not in done.text
        db.expire_all()
        assert engine.open_findings(db, later) == []
        # Whoever has that file open is told that it changed.
        assert later.version > drawn


@pytest.mark.parametrize("second", ["Constance", "Priya"])
def test_of_two_answers_in_the_same_moment_both_count(
    committed_client: TestClient, monkeypatch: pytest.MonkeyPatch, second: str
) -> None:
    """Two people, or one in two windows, each in a transaction of their own: neither waits on
    itself, both flags end decided, and what the answers bring up is raised once."""
    sessions, client, settings = get_sessionmaker(), committed_client, get_settings()
    monkeypatch.setattr(settings, "auth_mode", "gateway")
    monkeypatch.setattr(settings, "installed_tenant", "11111111-1111-4111-8111-111111111111")
    headers: list[Headers] = []
    with sessions.begin() as db:
        file, one, two, colleagues = (
            db.scalars(select(Submission).where(Submission.reference.like(f"SUB-%-{n:05}"))).one()
            for n in (41, 22, 42, 43)
        )
        priya, dexter = seeded(db, "Priya"), seeded(db, "Dexter")
        spare = next(line for line in Line if line not in file.lines)
        for other in (one, two, colleagues):
            other.insured.tax_id, other.lines = file.insured.tax_id, [spare]
            other.received_at = file.received_at - timedelta(days=5)
            other.assigned_underwriter_id = priya.id
        colleagues.insured.same_as_insured_id = one.insured_id
        colleagues.lines, colleagues.broker_id = [*file.lines], file.broker_id
        colleagues.effective_date, colleagues.stage = file.effective_date, Stage.IN_REVIEW
        colleagues.assigned_underwriter_id = dexter.id
        file.assigned_underwriter_id, file.stage = priya.id, Stage.IN_REVIEW
        db.flush()
        engine.run(db, file)
        flags = {f.other_submission_id: f.id for f in engine.open_findings(db, file)}
        file_id = file.id
        for name in ("Priya", second):
            user = seeded(db, name)
            user.external_subject = f"{settings.installed_tenant}:{user.id}"
            headers.append(
                {
                    "X-Workbench-Tenant": str(settings.installed_tenant),
                    "X-Workbench-Object": str(user.id),
                }
            )
        monkeypatch.setattr(settings, "installed_org", str(file.organisation_id))
        about = [(flags[one.id], "same_insured"), (flags[two.id], "not_the_same")]
        wanted = (ClearanceKind.DUPLICATE, colleagues.id)
    for who in headers:
        answer = client.post("/api/auth/session", headers=who)
        assert answer.status_code == 200, answer.text
        who[SESSION_HEADER] = answer.json()["access_token"]

    def decides(number: int) -> int:
        """Answer the flag from the file as it stands, as the page does when it has reloaded."""
        flag, resolution = about[number]
        with sessions() as db:
            version = db.scalar(select(Submission.version).where(Submission.id == file_id))
        return client.post(
            f"/api/submissions/{file_id}/clearance/{flag}/resolve",
            headers={**headers[number], VERSION_HEADER: str(version)},
            json={"resolution": resolution, "reason": "Asked the broker"},
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        with sessions.begin() as gate:
            gate.execute(select(Submission.id).where(Submission.id == file_id).with_for_update())
            asked = [pool.submit(decides, number) for number in (0, 1)]
            waits = text(
                "select count(*) from pg_stat_activity "
                "where datname = current_database() and wait_event_type = 'Lock'"
            )
            for _ in range(1000):
                gate.execute(text("select pg_stat_clear_snapshot()"))
                if gate.scalar(waits) == 2:
                    break
                time.sleep(0.01)
            else:
                pytest.fail("Both answers must reach the file that is held")
        codes = [answer.result(timeout=15) for answer in asked]
    # Whoever comes second is told that the file has changed, and answers again.
    assert sorted(codes) == [200, 409]
    assert decides(codes.index(409)) == 200
    with sessions() as db:
        file = db.get_one(Submission, file_id)
        found = [
            (ClearanceKind(f.kind), f.other_submission_id) for f in engine.open_findings(db, file)
        ]
        assert found == [wanted]
        resolved = db.scalars(
            select(ClearanceFinding.status).where(
                ClearanceFinding.id.in_([flag for flag, _ in about])
            )
        ).all()
        assert resolved == [FindingStatus.RESOLVED] * 2
