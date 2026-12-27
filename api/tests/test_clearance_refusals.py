"""What stops an answer to a clearance flag, in the words the person reads, and what a
refused answer leaves behind: nothing, on either submission. It is stopped by a page older
than the file, by another submission the person may not open, by where that other submission
stands by then, and by a letter that is missing."""

from __future__ import annotations

import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest
from app.clearance import engine, letters
from app.enums import RoleKey, Stage
from app.models import ActivityEvent, ClearanceFinding, DecisionBasis, Event, Submission
from app.workflow.version import VERSION_HEADER
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).parent))
from test_clearance import DAY, NOW, Book, SignIn, _expiring, _open, _pair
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
    ("incumbent", "holds_until", "resolution", "displaced"),
    [
        # This one is the incumbent's, although the other broker's submission came first.
        ("this", None, "the_other_proceeds", "the incumbent"),
        # Nobody is the incumbent, but the other broker's clearance holds through today.
        (None, DAY, "this_one_proceeds", "the cleared broker"),
    ],
)
def test_the_incumbent_and_the_cleared_broker_give_way_only_to_a_letter(
    client: TestClient, sign_in: SignIn, db: Session, book: Book, on_day: Any,
    incumbent: str | None, holds_until: date | None, resolution: str, displaced: str,
) -> None:  # fmt: skip
    this, flag, other = _flagged(book, incumbent)
    other.cleared_until = holds_until
    db.flush()
    before = _stored(db)
    response = _answer(client, sign_in("priya"), flag, resolution)
    proceeds = other if resolution == "the_other_proceeds" else this
    words = (
        f"Displacing {displaced} needs an effective broker of record letter appointing"
        f" {proceeds.broker.name} for general liability"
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
