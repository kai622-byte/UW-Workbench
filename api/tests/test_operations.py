"""The operations views (`m5g-portfolio`, part 3; depth contract section 5): times between
milestones from a table of events, waiting on the broker taken out, an unknown milestone
counted as unknown and never as zero; every figure opens its submissions."""

from __future__ import annotations

import sys
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.enums import EventActor, EventKind, OutcomeKind, Stage
from app.models import Event, Submission
from app.operations import times
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

# The constructed book is test_portfolio's; under --import-mode=importlib the tests folder
# is not on the path, so it is put there to import it by the name mypy knows it by.
sys.path.insert(0, str(Path(__file__).parent))
from test_portfolio import Book, _queue_total
from test_portfolio import book as book

SignIn = Callable[[str], dict[str, str]]
T0 = datetime(2026, 11, 2, 9, 0, tzinfo=UTC)  # a Monday


Table = list[tuple[EventKind, float, dict[str, Any]]]


def _events(db: Session, s: Submission, table: Table) -> None:
    for kind, days, measures in table:
        db.add(
            Event(
                organisation_id=s.organisation_id,
                kind=kind,
                occurred_at=T0 + timedelta(days=days),
                submission_id=s.id,
                actor_type=EventActor.SYSTEM,
                measures=measures,
            )
        )
    db.flush()


def test_times_between_milestones_from_a_table_of_events(db: Session, book: Book) -> None:
    s = book.add(stage=Stage.BOUND, outcomes=(OutcomeKind.QUOTED, OutcomeKind.BOUND))
    s.received_at = T0
    broker = {"party": "broker"}
    _events(
        db,
        s,
        [
            (EventKind.EXTRACTED, 1, {}),
            (EventKind.WAITING_STARTED, 1, broker),  # two days waiting on the broker
            (EventKind.WAITING_ENDED, 3, {**broker, "ended_by": "email"}),
            (EventKind.CLEARED, 4, {}),
            (EventKind.WAITING_STARTED, 4.5, {"party": "insured"}),  # not the broker
            (EventKind.WAITING_ENDED, 5, {"party": "insured"}),
            (EventKind.TRIAGED, 5, {}),
            (EventKind.MOVED_TO_REVIEW, 6, {}),
            (EventKind.COMPLETED, 8, {}),
            (EventKind.QUOTED, 10, {}),
            (EventKind.BOUND, 12, {}),
            (EventKind.QUOTED, 11, {}),  # a later one: the first time counts
        ],
    )
    out = times.operations(db, book.org, book.filters, "line")
    w = out.whole.times
    assert w["extracted"].median == Decimal("1.0")
    # Four days to cleared, two of them waiting on the broker: two working days. Weekends
    # are left as they fall (7 and 8 November are a Saturday and Sunday).
    assert w["cleared"].median == Decimal("2.0")
    assert w["triaged"].median == Decimal("3.0")
    assert w["completed"].median == Decimal("6.0")
    assert w["quoted"].median == Decimal("8.0")
    assert w["closed"].median == Decimal("10.0")
    assert out.whole.waiting.waited.count == 1 and out.whole.waiting.median == Decimal("2.0")
    steps = {(x.start, x.end): x.spread for x in out.steps}
    assert steps[("extracted", "cleared")].median == Decimal("1.0")  # three days, two waited
    assert steps[("completed", "quoted")].median == Decimal("2.0")


def test_an_unknown_milestone_is_counted_as_unknown_never_as_zero(db: Session, book: Book) -> None:
    # Like the seeded history: received, quoted and the ending, nothing between.
    s = book.add(stage=Stage.BOUND, outcomes=(OutcomeKind.QUOTED, OutcomeKind.BOUND))
    s.received_at = T0
    _events(db, s, [(EventKind.QUOTED, 9, {}), (EventKind.BOUND, 20, {})])
    open_one = book.add(stage=Stage.TRIAGED)  # still open: not closed, not unknown
    open_one.received_at = T0
    out = times.operations(db, book.org, book.filters, "line").whole.times
    for m in ("extracted", "cleared", "triaged", "in_review", "completed"):
        assert out[m].known.count == 0, m
        assert out[m].median is None, m
    # The bound one reached every step with no time; the open one reached triaged (its
    # stage) with no time either.
    assert out["extracted"].unknown.count == 2
    assert out["in_review"].unknown.count == 1
    assert out["quoted"].known.count == 1 and out["quoted"].median == Decimal("9.0")
    assert out["closed"].known.count == 1 and out["closed"].unknown.count == 0


def test_spread_is_the_middle_half() -> None:
    values = [Decimal(v) for v in (1, 2, 3, 4, 5, 6, 7, 8, 9)]
    s = times.spread(values, 2, {}, "ops:quoted", "ops:quoted:unknown")
    assert (s.median, s.low, s.high) == (Decimal("5.0"), Decimal("3.0"), Decimal("7.0"))
    assert (s.known.count, s.unknown.count) == (9, 2)
    one = times.spread([Decimal("2.25")], 0, {}, "a", "b")
    assert (one.median, one.low, one.high) == (Decimal("2.3"), Decimal("2.3"), Decimal("2.3"))


def test_every_operations_figure_opens_exactly_its_submissions(
    client: TestClient, sign_in: SignIn
) -> None:
    headers = sign_in("constance")
    checked = 0
    for by in ("line", "tier", "office", "month"):
        response = client.get("/api/operations", headers=headers, params={"by": by})
        assert response.status_code == 200, response.text
        out = response.json()
        rows = [out["whole"], *out["rows"][:3]]
        for row in rows:
            counts = [row["submissions"], row["quoted"], row["bound"], row["waiting"]["waited"]]
            for m in ("cleared", "quoted", "closed"):
                counts += [row["times"][m]["known"], row["times"][m]["unknown"]]
            for c in counts:
                if c["count"]:
                    assert _queue_total(client, headers, {}, c["queue"]) == c["count"], c
                    checked += 1
    for step in out["steps"][:3]:
        c = step["spread"]["known"]
        if c["count"]:
            assert _queue_total(client, headers, {}, c["queue"]) == c["count"]
            checked += 1
    assert checked > 10


def test_operations_by_named_underwriter_is_for_the_portfolio_roles_only(
    client: TestClient, sign_in: SignIn
) -> None:
    manager = sign_in("constance")
    someone = client.get("/api/portfolio/filters", headers=manager).json()["underwriters"][0]
    params = {"by": "underwriter", "underwriter_id": someone["id"]}
    assert client.get("/api/operations", headers=manager, params=params).status_code == 200
    assert client.get("/api/operations", headers=sign_in("priya"), params=params).status_code == 403


def test_a_wait_still_open_is_taken_out_up_to_now(db: Session, book: Book) -> None:
    s = book.add(stage=Stage.IN_REVIEW)
    s.received_at = T0
    _events(db, s, [(EventKind.WAITING_STARTED, 1, {})])  # no party: the broker
    out = times.operations(db, book.org, book.filters, "line").whole
    assert out.waiting.waited.count == 1
    assert out.waiting.median is not None and out.waiting.median > 0


def test_a_time_recorded_before_received_is_unknown_not_nought(db: Session, book: Book) -> None:
    s = book.add(stage=Stage.BOUND, outcomes=(OutcomeKind.QUOTED, OutcomeKind.BOUND))
    s.received_at = T0
    _events(db, s, [(EventKind.QUOTED, -3, {})])  # before it arrived: cannot be right
    out = times.operations(db, book.org, book.filters, "line").whole.times["quoted"]
    assert (out.known.count, out.unknown.count) == (0, 1)
    assert times.members(db, book.org, ["quoted", "unknown"]) >= {s.id}


def test_the_month_with_no_effective_date_opens_only_those(db: Session, book: Book) -> None:
    book.add(effective=None)
    book.add()
    rows = times.operations(db, book.org, book.filters, "month").rows
    undated = [r for r in rows if r.key == "unknown"]
    assert len(undated) == 1 and undated[0].submissions.count == 1
    assert undated[0].submissions.queue == {"cut": "dated:none"}
