"""What stops an answer to a clearance flag, in the words the person reads, and what a
refused answer leaves behind: nothing, on either submission. It is stopped by a page older
than the file, by another submission the person may not open, and by where that other
submission stands by then."""

from __future__ import annotations

import sys
from collections import Counter
from datetime import timedelta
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
from test_clearance import NOW, Book, SignIn, _expiring, _open, _pair
from test_clearance import book as book
from test_limited_reader import person, through_gateway

# What the person reads after the other submission's reference.
ENDED = "has ended ({}): carry on, or let this one proceed"
READY = "is already ready for rating: carry on, or let the other proceed"
# The tables an accepted answer writes to.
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
        (None, Stage.DECLINED, "carry_on", Stage.DECLINED),
        (None, Stage.DECLINED, "this_one_proceeds", Stage.DECLINED),
        (None, Stage.IN_REVIEW, "this_one_proceeds", Stage.BLOCKED),
        (None, Stage.READY_FOR_RATING, "this_one_proceeds", READY),
        # A letter is missing too: the person is told what no letter would change.
        ("other", Stage.READY_FOR_RATING, "this_one_proceeds", READY),
        # The incumbent is this one, so nothing excuses that the other has ended.
        ("this", Stage.WITHDRAWN, "the_other_proceeds", ENDED.format("withdrawn")),
    ],
)
def test_where_the_other_submission_stands_decides_what_can_be_answered(
    client: TestClient, sign_in: SignIn, db: Session, book: Book,
    incumbent: str | None, stands: Stage, resolution: str, outcome: str,
) -> None:  # fmt: skip
    """The outcome is the words of the refusal, or the stage an accepted answer leaves the
    other submission at."""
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
    if not isinstance(outcome, Stage):
        words = f"{other.reference} {outcome}"
        assert (response.status_code, response.json()) == (422, {"detail": words})
        assert _stored(db) == before
        return
    assert response.status_code == 200, response.text
    after = _stored(db)
    stages = [after["submission", file.id].stage for file in (this, other)]
    assert stages == [Stage.CLEARED, outcome]
    # The answer is logged once, and so is each move it led to.
    moved = [this.id] if outcome == stands else [this.id, other.id]
    logged = [row for key, row in after.items() if key[0] == "activity_event" and key not in before]
    assert Counter((entry.submission_id, entry.action) for entry in logged) == Counter(
        [(this.id, "clearance.flag_resolved"), *((i, "submission.stage_changed") for i in moved)]
    )
    # So the comparison above, that nothing is stored, looks where an answer would show.
    changed = {key[0] for key, row in after.items() if row != before.get(key)}
    assert changed == {model.__tablename__ for model in WRITTEN}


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
