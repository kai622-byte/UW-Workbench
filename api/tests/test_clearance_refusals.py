"""What stops an answer to a clearance flag, in the words the person reads, and what a
refused answer leaves behind: nothing, on either submission. It is stopped by a page older
than the file, by another submission the person may not open, by where that other submission
stands by then, and by a letter that is missing."""

from __future__ import annotations

import sys
from collections import Counter
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from app.clearance import engine, letters, sanctions
from app.enums import ClearanceKind, RoleKey, Stage
from app.models import ActivityEvent, ClearanceFinding, DecisionBasis, Event, Insured, Submission
from app.workflow.version import VERSION_HEADER
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).parent))
from test_clearance import (
    DAY,
    NOW,
    Book,
    SignIn,
    _expiring,
    _letter_document,
    _near_match,
    _open,
    _pair,
    _record,
    _unique,
    _wholesale,
)
from test_clearance import book as book
from test_clearance import on_day as on_day
from test_limited_reader import person, through_gateway

# What the person reads after the other submission's reference.
ENDED = "has ended ({}): carry on, or let this one proceed"
READY = "is already ready for rating: carry on, or let the other proceed"
# The tables an accepted answer may write to.
WRITTEN = (Submission, ClearanceFinding, ActivityEvent, Event, DecisionBasis)


def _flagged(
    book: Book, incumbent: str | None = None
) -> tuple[Submission, ClearanceFinding, Submission]:
    """A submission, its flag, and the other broker's submission, which came first. The
    `incumbent`, this one or the other, is from the broker of the insured's expiring policy,
    and no letter appoints another broker."""
    if incumbent is None:
        other, this = _pair(book, "competing_broker")
    else:
        insured, _ = _expiring(book, broker=0 if incumbent == "other" else 1)
        other = book.submission(
            insured, broker=0, received=NOW - timedelta(days=1), stage=Stage.CLEARED
        )
        this = book.submission(insured, broker=1)
        engine.run(book.db, this)
    [flag] = [f for f in _open(book.db, this) if f.other_submission_id == other.id]
    assert flag.basis.get("incumbent") == incumbent
    assert not letters.letters_for(book.db, this)
    return this, flag, other


def _answer(
    client: TestClient, headers: dict[str, str], flag: ClearanceFinding, resolution: str
) -> Any:
    return client.post(
        f"/api/submissions/{flag.submission_id}/clearance/{flag.id}/resolve",
        headers=headers,
        json={"resolution": resolution, "reason": "Checked with the broker"},
    )


def _stored(db: Session) -> dict[tuple[str, Any], Any]:
    """Every row of those tables, by table and number."""
    return {
        (model.__tablename__, row.id): row
        for model in WRITTEN
        for row in db.execute(select(model.__table__))
    }


@pytest.mark.parametrize(
    ("incumbent", "stands", "resolution", "outcome"),
    [
        (None, Stage.BOUND, "the_other_proceeds", ENDED.format("bound")),
        (None, Stage.BLOCKED, "the_other_proceeds", ENDED.format("blocked")),
        (None, Stage.DECLINED, "the_other_proceeds", ENDED.format("declined")),
        (None, Stage.LOST, "the_other_proceeds", ENDED.format("lost")),
        (None, Stage.WITHDRAWN, "the_other_proceeds", ENDED.format("withdrawn")),
        # The two answers those words leave: the other stays as it ended.
        (None, Stage.DECLINED, "carry_on", ("cleared", "declined")),
        (None, Stage.DECLINED, "this_one_proceeds", ("cleared", "declined")),
        (None, Stage.IN_REVIEW, "this_one_proceeds", ("cleared", "blocked")),
        (None, Stage.READY_FOR_RATING, "this_one_proceeds", READY),
        # The two answers those words leave: the other stays ready for rating.
        (None, Stage.READY_FOR_RATING, "carry_on", ("cleared", "ready_for_rating")),
        (None, Stage.READY_FOR_RATING, "the_other_proceeds", ("blocked", "ready_for_rating")),
        # A letter is missing too: the person is told what no letter would change.
        ("other", Stage.READY_FOR_RATING, "this_one_proceeds", READY),
        # The incumbent is this one, so nothing excuses that the other has ended.
        ("this", Stage.WITHDRAWN, "the_other_proceeds", ENDED.format("withdrawn")),
        # Nor does it let this one past a submission that is ready for rating.
        ("this", Stage.READY_FOR_RATING, "this_one_proceeds", READY),
        # Not read yet is not ended, although clearance does not run on it.
        (None, Stage.RECEIVED, "the_other_proceeds", ("blocked", "received")),
    ],
)
def test_where_the_other_submission_stands_decides_what_can_be_answered(
    client: TestClient, sign_in: SignIn, db: Session, book: Book,
    incumbent: str | None, stands: Stage, resolution: str, outcome: str | tuple[str, str],
) -> None:  # fmt: skip
    """The outcome is the words of the refusal, or the stages an accepted answer leaves this
    submission and the other at."""
    this, flag, other = _flagged(book, incumbent)
    other.stage = stands
    db.flush()
    headers = sign_in("priya")
    before = _stored(db)

    # A page older than the file is refused first, whatever the answer.
    old = {**headers, VERSION_HEADER: str(this.version - 1)}
    outdated = _answer(client, old, flag, resolution)
    assert (outdated.status_code, outdated.json().get("code")) == (409, "file_changed")
    assert _stored(db) == before

    response = _answer(client, headers, flag, resolution)
    if isinstance(outcome, str):
        words = f"{other.reference} {outcome}"
        assert (response.status_code, response.json()) == (422, {"detail": words})
        assert _stored(db) == before
        return
    assert response.status_code == 200, response.text
    after = _stored(db)
    assert after["clearance_finding", flag.id].resolution == resolution
    assert tuple(after["submission", file.id].stage for file in (this, other)) == outcome
    # The answer is logged once, and so is each move it led to.
    moved = [this.id] if outcome[1] == stands else [this.id, other.id]
    logged = [row for key, row in after.items() if key[0] == "activity_event" and key not in before]
    assert Counter((entry.submission_id, entry.action) for entry in logged) == Counter(
        [(this.id, "clearance.flag_resolved"), *((i, "submission.stage_changed") for i in moved)]
    )
    # So the comparison above, that nothing is stored, looks where an answer would show. Only
    # a cleared submission keeps what its clearance rested on.
    changed = {key[0] for key, row in after.items() if row != before.get(key)}
    untouched = {model.__tablename__ for model in WRITTEN} - changed
    assert untouched == (set() if outcome[0] == "cleared" else {"decision_basis"})


@pytest.mark.parametrize(
    ("stands", "resolution", "words"),
    [
        (Stage.WITHDRAWN, "the_other_proceeds", ENDED.format("withdrawn")),
        (Stage.READY_FOR_RATING, "this_one_proceeds", READY),
    ],
)
def test_where_the_other_stands_decides_for_a_cleared_submission_too(
    client: TestClient, sign_in: SignIn, db: Session, book: Book, on_day: Any,
    stands: Stage, resolution: str, words: str,
) -> None:  # fmt: skip
    """The other broker's submission came first but was read later. By then this one was
    cleared, and clearance found the flag when it looked again."""
    insured = book.insured(_unique("Corriemoor Foods"))
    this = book.submission(insured, broker=1)
    engine.run(db, this)
    assert this.stage == Stage.CLEARED
    other = book.submission(insured, broker=0, received=NOW - timedelta(days=1))
    engine.run(db, this)
    [flag] = _open(db, this)
    assert (flag.other_submission_id, this.stage) == (other.id, Stage.CLEARED)
    other.stage = stands
    db.flush()

    before = _stored(db)
    response = _answer(client, sign_in("priya"), flag, resolution)
    detail = f"{other.reference} {words}"
    assert (response.status_code, response.json()) == (422, {"detail": detail})
    assert _stored(db) == before


def test_a_duplicate_of_a_withdrawn_submission_can_still_be_blocked(
    client: TestClient, sign_in: SignIn, db: Session, book: Book
) -> None:
    """The same broker sends the insured again soon after its first submission was withdrawn.
    Blocking the second lets nothing else proceed, so it does not matter that the first ended."""
    insured = book.insured(_unique("Corriemoor Foods"))
    first = book.submission(
        insured, broker=0, received=NOW - timedelta(days=2), stage=Stage.WITHDRAWN
    )
    again = book.submission(insured, broker=0)
    engine.run(db, again)
    [flag] = _open(db, again)
    assert (flag.kind, flag.other_submission_id) == (ClearanceKind.DUPLICATE, first.id)

    response = _answer(client, sign_in("priya"), flag, "blocked_as_duplicate")
    assert response.status_code == 200, response.text
    after = _stored(db)
    assert after["clearance_finding", flag.id].resolution == "blocked_as_duplicate"
    stages = [after["submission", file.id].stage for file in (again, first)]
    assert stages == [Stage.BLOCKED, Stage.WITHDRAWN]


@pytest.mark.parametrize(
    ("incumbent", "holds_until", "resolution", "displaced"),
    [
        # This one is the incumbent's, although the other broker's submission came first.
        ("this", None, "the_other_proceeds", "the incumbent"),
        # Nobody is the incumbent, but the other broker's clearance holds through today.
        (None, DAY, "this_one_proceeds", "the cleared broker"),
        # The flag was found after this one was cleared, so this broker's clearance holds.
        (None, DAY, "the_other_proceeds", "the cleared broker"),
        # It holds against the incumbent too, whose own submission is still open.
        ("other", DAY, "the_other_proceeds", "the cleared broker"),
    ],
)
def test_the_incumbent_and_the_cleared_broker_give_way_only_to_a_letter(
    client: TestClient, sign_in: SignIn, db: Session, book: Book, on_day: Any,
    incumbent: str | None, holds_until: date | None, resolution: str, displaced: str,
) -> None:  # fmt: skip
    this, flag, other = _flagged(book, incumbent)
    proceeds, gives_way = (other, this) if resolution == "the_other_proceeds" else (this, other)
    if holds_until:
        gives_way.stage, gives_way.cleared_until = Stage.CLEARED, holds_until
        db.flush()
    before = _stored(db)
    response = _answer(client, sign_in("priya"), flag, resolution)
    words = (
        f"Displacing {displaced} needs an effective broker of record letter appointing"
        f" {proceeds.broker.name} for general liability"
    )
    assert (response.status_code, response.json()) == (422, {"detail": words})
    assert _stored(db) == before


def test_two_retailers_of_one_wholesaler_are_two_brokers(
    client: TestClient, sign_in: SignIn, db: Session, book: Book, on_day: Any
) -> None:
    """Both submissions come from the same wholesaler. The clearance is the first retailer's,
    so the second one proceeds only with a letter that appoints it."""
    wholesaler, _, first_retailer, retailer = _wholesale(book)
    insured = book.insured(_unique("Ashcombe Looms"))
    first = book.submission(insured, broker=5, received=NOW - timedelta(days=1))
    this = book.submission(insured, broker=5)
    first.retail_broker_id, this.retail_broker_id = first_retailer.id, retailer.id
    db.flush()
    engine.run(db, first)
    engine.run(db, this)
    assert (first.stage, first.broker_id, this.broker_id) == (
        Stage.CLEARED,
        wholesaler.id,
        wholesaler.id,
    )
    [flag] = _open(db, this)
    assert (flag.kind, flag.other_submission_id) == (ClearanceKind.COMPETING_BROKER, first.id)

    before = _stored(db)
    response = _answer(client, sign_in("priya"), flag, "this_one_proceeds")
    words = (
        "Displacing the cleared broker needs an effective broker of record letter appointing"
        f" {retailer.name} for general liability"
    )
    assert (response.status_code, response.json()) == (422, {"detail": words})
    assert _stored(db) == before


# How a broker comes to ask for an account that another one holds. Each gives this submission, on
# which clearance raised the flag, and the other one. `act` is a step that a person takes, and
# `on_day` moves the calendar.
Act = Callable[..., None]
Pair = tuple[Submission, Submission]
Story = Callable[[Book, Act, Any], Pair]
EARLIER = NOW - timedelta(days=1)


def _sent(
    book: Book, insured: Insured, broker: int, received: datetime = NOW, **given: Any
) -> Submission:
    """A submission as clearance leaves it."""
    submission = book.submission(insured, broker=broker, received=received, **given)
    engine.run(book.db, submission)
    return submission


def _this_one_names_no_start_date(book: Book, act: Act, on_day: Any) -> Pair:
    insured = book.insured(_unique("Ashcombe Looms"))
    other = _sent(book, insured, 0, EARLIER)
    this = _sent(book, insured, 1, effective=None)
    assert not engine.qualifies(this)
    return this, other


def _the_incumbent_names_no_start_date(book: Book, act: Act, on_day: Any) -> Pair:
    insured, _ = _expiring(book, broker=0)
    other = _sent(book, insured, 0, EARLIER, effective=None)
    assert other.stage == Stage.EXTRACTED
    return _sent(book, insured, 1), other


def _the_incumbents_is_not_read_yet(book: Book, act: Act, on_day: Any) -> Pair:
    insured, _ = _expiring(book, broker=0)
    other = book.submission(insured, broker=0, received=EARLIER, stage=Stage.RECEIVED)
    return _sent(book, insured, 1), other


def _the_incumbents_was_a_duplicate(book: Book, act: Act, on_day: Any) -> Pair:
    insured, _ = _expiring(book, broker=0)
    _sent(book, insured, 0, EARLIER - timedelta(days=1))
    other = _sent(book, insured, 0, EARLIER)
    this = _sent(book, insured, 1)
    [duplicate] = _open(book.db, other)
    act("priya", other, f"{duplicate.id}/resolve", resolution="blocked_as_duplicate")
    assert other.stage == Stage.BLOCKED
    return this, other


def _the_incumbents_clearance_ran_out(book: Book, act: Act, on_day: Any) -> Pair:
    insured, _ = _expiring(book, broker=0)
    other = _sent(book, insured, 0, EARLIER)
    this = _sent(book, insured, 1)
    assert other.cleared_until is not None
    on_day(other.cleared_until + timedelta(days=1))
    return this, other


def _the_incumbent_comes_last(book: Book, act: Act, on_day: Any) -> Pair:
    insured, _ = _expiring(book, broker=1)
    other = _sent(book, insured, 0, EARLIER)
    [competing] = _open(book.db, other)
    act("priya", other, f"{competing.id}/resolve", resolution="carry_on")
    assert other.stage == Stage.CLEARED
    other.stage = Stage.READY_FOR_RATING
    return _sent(book, insured, 1), other


def _the_first_ones_clearance_was_escalated(book: Book, act: Act, on_day: Any) -> Pair:
    insured = book.insured(_unique("Ashcombe Looms"))
    other = _sent(book, insured, 0, EARLIER)
    act("priya", other, "escalate")
    return _sent(book, insured, 1), other


def _this_ones_clearance_was_revoked(book: Book, act: Act, on_day: Any) -> Pair:
    insured = book.insured(_unique("Ashcombe Looms"))
    this = _sent(book, insured, 1)
    other = _sent(book, insured, 0, EARLIER)
    engine.run(book.db, this)
    act("priya", this, "escalate")
    act("silas", this, "revoke")
    return this, other


def _the_name_is_close_to_a_listed_one(book: Book, act: Act, on_day: Any) -> Pair:
    other = _near_match(book)
    engine.run(book.db, other)
    this = _sent(book, other.insured, 1, NOW + timedelta(hours=1))
    assert sanctions.undecided(book.db, this)
    return this, other


@pytest.mark.parametrize(
    ("story", "resolution", "displaced"),
    [
        # The second broker does not say when the cover should start.
        (_this_one_names_no_start_date, "this_one_proceeds", "the cleared broker"),
        # The incumbent does not say it, so its own submission is not cleared yet.
        (_the_incumbent_names_no_start_date, "this_one_proceeds", "the incumbent"),
        # The incumbent's submission is not read yet. By hand: its stage, as intake gives it.
        (_the_incumbents_is_not_read_yet, "this_one_proceeds", "the incumbent"),
        # The incumbent sent it twice. A person blocked the second one after this flag was raised.
        (_the_incumbents_was_a_duplicate, "this_one_proceeds", "the incumbent"),
        # The incumbent's clearance ran out last night. The day's scheduled work has not run yet.
        (_the_incumbents_clearance_ran_out, "this_one_proceeds", "the incumbent"),
        # The incumbent sends its own when the other broker's is ready for rating already.
        # By hand: that stage, as the hand-off gives it.
        (_the_incumbent_comes_last, "the_other_proceeds", "the incumbent"),
        # A person escalated the first broker's clearance. Nobody has revoked it.
        (_the_first_ones_clearance_was_escalated, "this_one_proceeds", "the cleared broker"),
        # This one was cleared before the flag was found. Then one person escalated its
        # clearance and another revoked it.
        (_this_ones_clearance_was_revoked, "this_one_proceeds", "the cleared broker"),
        # Nobody has decided yet whether the insured is the one on the sanctions list.
        (_the_name_is_close_to_a_listed_one, "this_one_proceeds", "the cleared broker"),
    ],
)
def test_nobody_takes_the_account_over_without_a_letter(
    client: TestClient, sign_in: SignIn, db: Session, book: Book, on_day: Any,
    story: Story, resolution: str, displaced: str,
) -> None:  # fmt: skip
    def act(who: str, submission: Submission, step: str, **more: str) -> None:
        path = f"/api/submissions/{submission.id}/clearance/{step}"
        done = client.post(path, headers=sign_in(who), json={"reason": "Checked", **more})
        assert done.status_code == 200, done.text

    this, other = story(book, act, on_day)
    [flag] = [f for f in _open(db, this) if f.other_submission_id == other.id]
    proceeds = other if resolution == "the_other_proceeds" else this
    before = _stored(db)
    response = _answer(client, sign_in("priya"), flag, resolution)
    words = (
        f"Displacing {displaced} needs an effective broker of record letter appointing"
        f" {proceeds.broker.name} for general liability"
    )
    assert (response.status_code, response.json()) == (422, {"detail": words})
    assert _stored(db) == before


def test_a_letter_that_is_not_in_force_yet_lets_nobody_proceed(
    client: TestClient, sign_in: SignIn, db: Session, book: Book, on_day: Any
) -> None:
    this, flag, _ = _flagged(book, "other")
    headers, broker = sign_in("priya"), this.broker.name

    def refused(words: str) -> None:
        before = _stored(db)
        response = _answer(client, headers, flag, "this_one_proceeds")
        assert (response.status_code, response.json()) == (422, {"detail": words})
        assert _stored(db) == before

    # Its document has arrived, but nobody has recorded the letter.
    document = _letter_document(book, this, datetime(2026, 11, 19, 15, tzinfo=UTC))
    refused(
        "Displacing the incumbent needs an effective broker of record letter appointing"
        f" {broker} for general liability"
    )
    # Recorded: the incumbent has five business days to answer it.
    assert _record(client, headers, this, document).status_code == 200
    refused(
        f"A broker of record letter for {broker} is pending: it takes effect on Nov 26, 2026"
        " unless rescinded"
    )


def test_a_letter_in_force_for_another_line_lets_nobody_proceed(
    client: TestClient, sign_in: SignIn, db: Session, book: Book, on_day: Any
) -> None:
    this, flag, _ = _flagged(book, "other")
    # This broker asks for property too, and that is the line its letter names.
    this.lines = ["general_liability", "property"]
    headers = sign_in("priya")
    document = _letter_document(book, this, datetime(2026, 11, 2, 15, tzinfo=UTC))
    assert _record(client, headers, this, document, lines=["property"]).status_code == 200
    letters.make_effective(db, book.org, DAY)

    before = _stored(db)
    response = _answer(client, headers, flag, "this_one_proceeds")
    words = (
        f"The letter for {this.broker.name} covers property only; the flag is about general"
        " liability"
    )
    assert (response.status_code, response.json()) == (422, {"detail": words})
    assert _stored(db) == before


@pytest.mark.parametrize("stands", [Stage.CLEARED, Stage.READY_FOR_RATING, Stage.DECLINED])
def test_an_answer_about_a_hidden_submission_never_says_where_it_stands(
    client: TestClient, db: Session, book: Book, monkeypatch: pytest.MonkeyPatch, stands: Stage
) -> None:
    reader = person(db, book, RoleKey.UNDERWRITER)
    this, flag, hidden = _flagged(book)
    this.assigned_underwriter_id = reader.id
    hidden.stage = stands
    db.flush()
    headers = through_gateway(client, monkeypatch, db, reader)
    before = _stored(db)
    for resolution in ("carry_on", "this_one_proceeds", "the_other_proceeds"):
        refused = _answer(client, headers, flag, resolution)
        assert (refused.status_code, refused.json()) == (
            422,
            {"detail": "The other file is unavailable"},
        )
    assert _stored(db) == before
