"""The portfolio's depth (`m5g-portfolio`, part 1): targets against the share of the year
gone, "Over time", offices, and indications counted on their own; every count opens
exactly its submissions in the work queue."""

from __future__ import annotations

import sys
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest
from app.enums import OutcomeKind, Stage
from app.portfolio import over_time, views
from app.portfolio.book import read
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

# The constructed book is test_portfolio's; under --import-mode=importlib the tests folder
# is not on the path, so it is put there to import it by the name mypy knows it by.
sys.path.insert(0, str(Path(__file__).parent))
from test_portfolio import TODAY, Book, _queue_total
from test_portfolio import book as book

SignIn = Callable[[str], dict[str, str]]
IND, QUO, BND, LST = OutcomeKind.INDICATED, OutcomeKind.QUOTED, OutcomeKind.BOUND, OutcomeKind.LOST


# -- targets against the year gone ------------------------------------------------------


def test_expected_by_today_is_the_target_times_the_share_of_the_year_gone() -> None:
    # 18 November 2026 is day 322 of 365: 88% of the year gone (docs/screens.md 12).
    assert views.year_gone(2026, date(2026, 11, 18)) == (322, 365)
    assert views.expected(220, 322, 365) == 194
    assert views.expected(None, 322, 365) is None
    # A leap year counts its 366 days; a past year is all gone, one to come none of it.
    assert views.year_gone(2028, date(2028, 12, 31)) == (366, 366)
    assert views.year_gone(2025, date(2026, 11, 18)) == (365, 365)
    assert views.year_gone(2027, date(2026, 11, 18)) == (0, 365)
    assert views.year_gone(2026, date(2026, 1, 1)) == (1, 365)


def test_the_mix_carries_expected_by_today(db: Session, book: Book) -> None:
    m = views.targets_view(db, book.org, book.filters, 2026, date(2026, 11, 18))
    assert (m.days_gone, m.days_in_year) == (322, 365)
    assert str(m.year_gone) == "0.8822"
    for r in m.rows:
        if r.target_submissions is not None:
            assert r.expected_submissions == views.expected(r.target_submissions, 322, 365)
        else:
            assert r.expected_submissions is None


# -- periods ------------------------------------------------------------------------------


def test_a_quarter_across_a_years_end() -> None:
    assert over_time.period_of(date(2026, 12, 31), "quarter") == (
        "2026-Q4",
        date(2026, 10, 1),
        date(2026, 12, 31),
    )
    keys = [k for k, _, _ in over_time.periods(date(2026, 11, 5), date(2027, 2, 1), "quarter")]
    assert keys == ["2026-Q4", "2027-Q1"]
    months = list(over_time.periods(date(2026, 11, 30), date(2027, 1, 1), "month"))
    assert [(k, a.isoformat(), b.isoformat()) for k, a, b in months] == [
        ("2026-11", "2026-11-01", "2026-11-30"),
        ("2026-12", "2026-12-01", "2026-12-31"),
        ("2027-01", "2027-01-01", "2027-01-31"),
    ]
    assert over_time.label_of("2027-Q1") == "Q1 2027"
    assert over_time.label_of("2026-02") == "Feb 2026"


def test_a_bounded_range_keeps_its_empty_months_at_either_end(db: Session, book: Book) -> None:
    from dataclasses import replace

    book.add(effective=date(2026, 2, 10))  # the middle month only
    first_quarter = replace(
        book.filters, effective_from=date(2026, 1, 1), effective_to=date(2026, 3, 31)
    )
    points = over_time.over_time(db, book.org, first_quarter, "month").points
    assert [(p.key, p.submissions.count) for p in points] == [
        ("2026-01", 0),
        ("2026-02", 1),
        ("2026-03", 0),
    ]
    # A bounded range with nothing in it is still its months, each empty.
    empty = replace(book.filters, effective_from=date(2030, 1, 1), effective_to=date(2030, 2, 28))
    assert [p.key for p in over_time.over_time(db, book.org, empty, "month").points] == [
        "2030-01",
        "2030-02",
    ]


def test_a_date_typed_far_ahead_does_not_flood_or_break_over_time(db: Session, book: Book) -> None:
    book.add(effective=date(2026, 3, 1))
    book.add(effective=date(9999, 12, 15))  # a slip of the keyboard
    out = over_time.over_time(db, book.org, book.filters, "month")
    assert [p.key for p in out.points] == ["2026-03", "9999-12"]
    assert sum(p.submissions.count for p in out.points) == 2


def test_over_time_keeps_empty_months_and_counts_by_effective_date(db: Session, book: Book) -> None:
    first = date(2026, 1, 15)
    book.add(effective=first, outcomes=(OutcomeKind.QUOTED,))
    book.add(effective=first + timedelta(days=60), outcomes=(OutcomeKind.QUOTED, OutcomeKind.BOUND))
    out = over_time.over_time(db, book.org, book.filters, "month")
    assert [p.key for p in out.points] == ["2026-01", "2026-02", "2026-03"]
    january, february, march = out.points
    assert (january.submissions.count, january.quoted.count, january.bound.count) == (1, 1, 0)
    assert february.submissions.count == 0 and february.quote_rate.value is None
    assert str(march.bind_rate.value) == "1.0000" and march.bind_rate.whole == 1


# -- indications ---------------------------------------------------------------------------


def test_indications_are_counted_on_their_own_and_never_as_quotes(db: Session, book: Book) -> None:
    book.add(stage=Stage.BOUND, outcomes=(IND, QUO, BND))  # indicated, then quoted, then bound
    book.add(stage=Stage.LOST, outcomes=(IND, LST))  # lost after an indication, never quoted
    book.add(stage=Stage.READY_FOR_RATING, outcomes=(QUO,))  # quoted with no indication
    entries = read(db, book.org, book.filters)
    assert sum(e.indicated for e in entries) == 2
    assert sum(e.quoted for e in entries) == 2  # the lost one is not a quote
    o = views.overview(db, book.org, book.filters)
    i = o.indications
    assert (i.indicated.count, i.indicated_quoted.count, i.indicated_bound.count) == (2, 1, 1)
    assert (i.to_quoted.part, i.to_quoted.whole, str(i.to_quoted.value)) == (1, 2, "0.5000")
    assert (i.to_bound.part, i.to_bound.whole) == (1, 2)
    # Every quote, of the indications: here two quotes for two indications.
    assert (i.quoted_per_indication.part, i.quoted_per_indication.whole) == (2, 2)
    # The quote and bind rates stay on quoted outcomes.
    assert o.flow[-2].count == 2 and o.flow[-1].count == 1


def test_indications_by_producer_office_and_over_time(db: Session, book: Book) -> None:
    book.add(outcomes=(IND, QUO), producer=0)
    book.add(outcomes=(IND,), producer=1)
    producers = views.producers(db, book.org, book.filters).items
    by_name = {r.name: r.indications for r in producers}
    assert by_name["Ada"] and by_name["Ada"].indicated_quoted.count == 1
    assert by_name["Bram"] and by_name["Bram"].to_quoted.value == 0
    offices = views.offices(db, book.org, book.filters).items
    # The constructed producers name no office: their submissions are "No office known".
    assert [r.name for r in offices] == ["No office known"]
    assert offices[0].queue == {"broker_id": str(book.broker.id), "cut": "office:none"}
    points = over_time.over_time(db, book.org, book.filters, "quarter").points
    assert sum(p.indications.indicated.count for p in points) == 2


# -- every count opens its submissions -----------------------------------------------------

BARS: list[dict[str, str]] = [
    {"effective_from": (TODAY - timedelta(days=365)).isoformat()},
    {"line": "general_liability", "state": "TX"},
]


@pytest.mark.parametrize("bar", BARS, ids=["period", "line-state"])
def test_every_new_count_opens_exactly_its_submissions(
    client: TestClient, sign_in: SignIn, db: Session, book: Book, bar: dict[str, str]
) -> None:
    book.add(stage=Stage.BOUND, outcomes=(IND, QUO, BND))
    book.add(stage=Stage.LOST, outcomes=(IND, LST))
    db.commit()
    headers = sign_in("constance")

    def get(path: str, **more: Any) -> Any:
        response = client.get(f"/api/portfolio/{path}", headers=headers, params={**bar, **more})
        assert response.status_code == 200, response.text
        return response.json()

    checked = 0

    def check(count: dict[str, Any]) -> None:
        nonlocal checked
        if count["count"] == 0:
            return
        assert _queue_total(client, headers, bar, count["queue"]) == count["count"], count
        checked += 1

    def check_indications(i: dict[str, Any] | None) -> None:
        if i:
            for key in ("indicated", "indicated_quoted", "indicated_bound", "quoted"):
                check(i[key])

    check_indications(get("overview")["indications"])
    for by in ("month", "quarter"):
        for p in get("over-time", by=by)["points"]:
            for key in ("submissions", "triaged", "attractive", "quoted", "bound"):
                check(p[key])
            # The share Attractive is of those triaged; the rates rest on their counts.
            assert p["share_attractive"]["whole"] == p["triaged"]["count"]
            assert p["share_attractive"]["part"] == p["attractive"]["count"]
            assert p["quote_rate"]["whole"] == p["submissions"]["count"]
            check_indications(p["indications"])
    for path in ("brokers", "offices", "producers"):
        for r in get(path, page_size=200)["items"]:
            check({"count": r["submissions"], "queue": r["queue"]})
            check({"count": r["bound"], "queue": r["bound_queue"]})
            check_indications(r["indications"])
    assert checked > 10


def test_offices_filter_the_bar_and_the_queue_alike(client: TestClient, sign_in: SignIn) -> None:
    headers = sign_in("constance")
    options = client.get("/api/portfolio/filters", headers=headers).json()
    assert options["today"] and options["offices"]
    office = options["offices"][0]["id"]
    overview = client.get(
        "/api/portfolio/overview", headers=headers, params={"office_id": office}
    ).json()
    assert overview["total"] > 0
    assert _queue_total(client, headers, {"office_id": office}, {}) == overview["total"]


def test_a_view_by_named_underwriter_is_refused_without_the_portfolio(
    client: TestClient, sign_in: SignIn
) -> None:
    manager = sign_in("constance")
    someone = client.get("/api/portfolio/filters", headers=manager).json()["underwriters"][0]
    for name in ("priya",):  # an underwriter: no portfolio
        response = client.get(
            "/api/portfolio/over-time",
            headers=sign_in(name),
            params={"underwriter_id": someone["id"]},
        )
        assert response.status_code == 403


def test_a_bad_cut_is_refused_not_an_empty_queue(client: TestClient, sign_in: SignIn) -> None:
    headers = sign_in("constance")
    bad = (
        "nonsense", "outcomes:", "outcomes:priced", "office:somewhere", "dated:soon",
        "x:a:b", "x:nowhere:sales::state:TX", "x:general_liability:sales::colour:red",
        "held:nonsense:none", "band:a:b:c:d", "band:general_liability:sales::NaN:",
        "premium:priced:::k:all", "perunit:priced:a:b:c", "perunit:bound:nowhere:sales:",
        "ops:nowhere", "ops:quoted:cleared:extracted", "a;b;c;d;e",
        # An empty part would leave no condition, which opens the whole queue.
        ";", ";;", "office:none;",
        # Finite, but written out to a billion digits.
        "band:general_liability:sales::1e999999999:",
    )  # fmt: skip
    for cut in bad:
        response = client.get("/api/submissions", headers=headers, params={"cut": cut})
        assert response.status_code == 422, cut
