"""The portfolio's exposure and premium views (`m5g-portfolio`, part 2): no unlike measures
added, "unknown" on every cut, size bands suggested and kept, premium as reported without
indicated figures; every count opens exactly its submissions."""

from __future__ import annotations

import sys
from collections import defaultdict
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from app.enums import Line, OutcomeKind, OutcomeSource, Stage
from app.models import Exposure, Outcome, OutcomeLinePremium, Submission, User
from app.portfolio import bands, premium
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

# The constructed book is test_portfolio's; under --import-mode=importlib the tests folder
# is not on the path, so it is put there to import it by the name mypy knows it by.
sys.path.insert(0, str(Path(__file__).parent))
from test_portfolio import Book, _queue_total
from test_portfolio import book as book

SignIn = Callable[[str], dict[str, str]]


def _get(client: TestClient, headers: dict[str, str], path: str, **params: Any) -> Any:
    response = client.get(f"/api/portfolio/{path}", headers=headers, params=params)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def manager(sign_in: SignIn) -> dict[str, str]:
    return sign_in("constance")


# -- no unlike measures; unknown on every cut ------------------------------------------------


def test_no_view_adds_unlike_measures_and_every_cut_has_its_unknown(
    client: TestClient, db: Session, manager: dict[str, str]
) -> None:
    first = _get(client, manager, "exposure")
    assert first["options"], "the seeded book holds exposure"
    held: dict[tuple[str, str, str], Decimal] = defaultdict(Decimal)
    org = db.scalar(select(User.organisation_id).where(User.email.like("constance%")))
    rows = select(Exposure).where(Exposure.organisation_id == org, Exposure.removed_at.is_(None))
    for e in db.scalars(rows):
        if e.amount is None:
            continue
        unit = f"{e.class_code or ''}|{e.unit_label or ''}" if e.measure == "each" else ""
        held[(str(e.line), str(e.measure), unit)] += e.amount
    compared = 0
    for option in first["options"]:
        answer = _get(
            client, manager, "exposure",
            measure_line=option["line"], measure=option["measure"], unit=option["unit"],
        )  # fmt: skip
        m = answer["measure"]
        key = (m["line"], m["measure"], m["unit"])
        assert key == (option["line"], option["measure"], option["unit"])
        known = Decimal(m["total"]["known"] or 0)
        if key in held:
            # The total is this measure of this line and nothing else: the rows' own sum.
            assert known == held[key], key
            compared += 1
        for chart in m["charts"]:
            parts = chart["parts"]
            assert parts[-1]["key"] == "unknown", (key, chart["dim"])
            if chart["folded"] or chart["dim"].startswith("grade:"):
                continue
            # Each row is in exactly one part, so the parts add up to the total: no other
            # measure's amount is in any of them.
            assert sum(Decimal(p["amount"]["known"] or 0) for p in parts) == known, (
                key,
                chart["dim"],
            )
        assert m["kind"] in ("money", "count", "area", "distance")
    assert compared > 0, "no measure was checked against its rows"


def test_every_exposure_count_opens_exactly_its_submissions(
    client: TestClient, manager: dict[str, str]
) -> None:
    bar: dict[str, str] = {}
    first = _get(client, manager, "exposure")
    checked = 0

    def check(count: int, queue: dict[str, str]) -> None:
        nonlocal checked
        if count:
            assert _queue_total(client, manager, bar, queue) == count, queue
            checked += 1

    for line in first["lines"]:
        check(line["nothing_held"]["count"], line["nothing_held"]["queue"])
    for option in first["options"][:3]:
        m = _get(
            client, manager, "exposure",
            measure_line=option["line"], measure=option["measure"], unit=option["unit"],
        )["measure"]  # fmt: skip
        check(m["risks"]["count"], m["risks"]["queue"])
        for chart in m["charts"][:3]:
            for p in chart["parts"][:2] + chart["parts"][-1:]:
                check(p["risks"], {"cut": p["cut"]})
        for b in [*m["bands"]["bands"], m["bands"]["unknown"]]:
            check(b["risks"]["count"], b["risks"]["queue"])
    assert checked > 8


# -- size bands -----------------------------------------------------------------------------


def test_suggested_bands_are_round_equal_shares_and_the_same_every_time() -> None:
    values = [Decimal(v) for v in range(100_000, 3_100_000, 100_000)]  # 30 risks
    cuts = bands.suggest(values)
    assert len(cuts) == 4  # five bands
    assert cuts == bands.suggest(list(reversed(values)))
    assert all(c == bands.round_figure(c) for c in cuts)
    counts = [sum(1 for v in values if bands.band_of(v, cuts) == i) for i in range(5)]
    assert counts == [6, 6, 6, 6, 6]
    # A small view has fewer bands; a very small one has none.
    assert len(bands.suggest(values[:12])) == 1
    assert bands.suggest(values[:4]) == []
    assert bands.round_figure(Decimal("1234567")) == Decimal("1200000")
    assert bands.round_figure(Decimal("0.0347")) == Decimal("0.035")


def test_moved_bands_are_kept_and_a_saved_view_keeps_them(
    client: TestClient, manager: dict[str, str]
) -> None:
    first = _get(client, manager, "exposure")
    option = first["options"][0]
    where = {
        "measure_line": option["line"],
        "measure": option["measure"],
        "unit": option["unit"],
    }
    suggested = _get(client, manager, "exposure", **where)["measure"]["bands"]
    assert suggested["suggested"] is True
    again = _get(client, manager, "exposure", **where)["measure"]["bands"]
    assert again["cuts"] == suggested["cuts"]
    moved = _get(client, manager, "exposure", **where, bands="1000,50000")["measure"]["bands"]
    assert moved["suggested"] is False
    assert [Decimal(c) for c in moved["cuts"]] == [Decimal(1000), Decimal(50000)]
    saved = client.post(
        "/api/views",
        headers=manager,
        json={
            "screen": "portfolio",
            "name": "Bands kept",
            "state": {**where, "bands": "1000,50000", "x": "measures"},
        },
    )
    assert saved.status_code == 201, saved.text
    state = saved.json()["state"]
    reopened = _get(client, manager, "exposure", **state)["measure"]["bands"]
    assert reopened["cuts"] == moved["cuts"]
    bad = client.get("/api/portfolio/exposure", headers=manager, params={**where, "bands": "a,b"})
    for cuts in ("1e999999999", "NaN", "-5", "1e-999999999"):
        huge = client.get(
            "/api/portfolio/exposure", headers=manager, params={**where, "bands": cuts}
        )
        assert huge.status_code == 422, cuts
    assert bad.status_code == 422


# -- premium as reported --------------------------------------------------------------------


def _outcome(db: Session, s: Submission, kind: OutcomeKind, figure: Decimal | None) -> Outcome:
    o = Outcome(
        organisation_id=s.organisation_id,
        submission_id=s.id,
        kind=kind,
        occurred_on=date(2026, 11, 1),
        source=OutcomeSource.IMPORT,
        premium=figure,
    )
    db.add(o)
    db.flush()
    return o


def test_premium_leaves_out_indicated_figures_and_counts_lines_lacking_one(
    db: Session, book: Book
) -> None:
    two = book.add(
        lines=(Line.GENERAL_LIABILITY, Line.PROPERTY),
        stage=Stage.BOUND,
        states={Line.GENERAL_LIABILITY: "TX", Line.PROPERTY: "OK"},
    )
    indicated = _outcome(db, two, OutcomeKind.INDICATED, Decimal("99999"))
    _outcome(db, two, OutcomeKind.QUOTED, None)
    bound = _outcome(db, two, OutcomeKind.BOUND, None)
    # Only general liability's premium is reported; property's is not.
    db.add(
        OutcomeLinePremium(
            organisation_id=two.organisation_id,
            outcome_id=bound.id,
            line=Line.GENERAL_LIABILITY,
            premium=Decimal("12000"),
            source=OutcomeSource.IMPORT,
        )
    )
    # A figure on the indication, should one ever be held there, is never read.
    db.add(
        OutcomeLinePremium(
            organisation_id=two.organisation_id,
            outcome_id=indicated.id,
            line=Line.PROPERTY,
            premium=Decimal("88888"),
            source=OutcomeSource.IMPORT,
        )
    )
    db.flush()
    out = premium.premium_book(
        db, book.org, book.filters, of="bound", by="line", line=None, measure=None
    )
    assert out.premium == Decimal("12000")
    rows = {r.key: r for r in out.rows}
    assert rows["general_liability"].premium == Decimal("12000")
    assert rows["property"].premium is None and rows["property"].lacking.count == 1
    assert (out.reported, out.lacking) == (1, 1)
    by_state = premium.premium_book(
        db, book.org, book.filters, of="bound", by="state", line=None, measure=None
    )
    assert {r.key: r.premium for r in by_state.rows} == {"TX": Decimal("12000"), "OK": None}
    quoted = premium.premium_book(
        db, book.org, book.filters, of="quoted", by="line", line=None, measure=None
    )
    assert quoted.premium is None and quoted.lacking == 2


def test_every_premium_count_opens_exactly_its_submissions(
    client: TestClient, manager: dict[str, str]
) -> None:
    checked = 0
    for by in ("line", "state", "industry_type"):
        for of in ("bound", "quoted"):
            out = _get(client, manager, "premium", by=by, of=of)
            for r in out["rows"][:4]:
                for count in (r["lines"], r["lacking"]):
                    if count["count"]:
                        assert _queue_total(client, manager, {}, count["queue"]) == count["count"]
                        checked += 1
    assert checked > 4


def test_premium_for_a_unit_rests_on_outcomes_with_both(db: Session, book: Book) -> None:
    both = book.add(stage=Stage.BOUND)
    db.add(
        Exposure(
            organisation_id=both.organisation_id,
            submission_id=both.id,
            line=Line.GENERAL_LIABILITY,
            measure="sales",
            state="TX",
            amount=Decimal("2000000"),
        )
    )
    _outcome(db, both, OutcomeKind.QUOTED, None)
    bound = _outcome(db, both, OutcomeKind.BOUND, None)
    db.add(
        OutcomeLinePremium(
            organisation_id=both.organisation_id,
            outcome_id=bound.id,
            line=Line.GENERAL_LIABILITY,
            premium=Decimal("10000"),
            source=OutcomeSource.IMPORT,
        )
    )
    no_measure = book.add(stage=Stage.BOUND)  # its premium is reported, its sales are not
    _outcome(db, no_measure, OutcomeKind.QUOTED, None)
    other = _outcome(db, no_measure, OutcomeKind.BOUND, None)
    db.add(
        OutcomeLinePremium(
            organisation_id=both.organisation_id,
            outcome_id=other.id,
            line=Line.GENERAL_LIABILITY,
            premium=Decimal("5000"),
            source=OutcomeSource.IMPORT,
        )
    )
    db.flush()
    db.expire_all()
    key = ("general_liability", "sales", "")
    out = premium.premium_book(
        db, book.org, book.filters, of="bound", by="state", line=None, measure=key
    )
    assert out.per_unit is not None
    assert out.per_unit.per_unit == Decimal("0.005000")
    assert (out.per_unit.rests_on.count, out.per_unit.left_out) == (1, 1)
    assert out.rows[0].share_of_exposure is not None
    members = premium.per_unit_members(db, book.org, ["bound", *key])
    assert both.id in members and no_measure.id not in members


def test_vehicles_listed_alone_and_power_units_by_state(db: Session, book: Book) -> None:
    from app.enums import VehicleType, VehicleUnit
    from app.models import Vehicle, VehicleGroup
    from app.portfolio import exposure

    auto = (Line.COMMERCIAL_AUTO,)
    alone = book.add(lines=auto)  # a schedule of vehicles and no group
    db.add(Vehicle(organisation_id=alone.organisation_id, submission_id=alone.id, vin="X" * 17))
    fleet = book.add(lines=auto)
    trucks = VehicleType.TRUCKS_TRACTORS_TRAILERS
    for unit, count in ((VehicleUnit.TRUCK, 4), (VehicleUnit.TRAILER, 3)):
        db.add(
            VehicleGroup(
                organisation_id=fleet.organisation_id,
                submission_id=fleet.id,
                vehicle_type=trucks,
                unit=unit,
                count=count,
                garaging_state="TX",
            )
        )
    db.flush()
    db.expire_all()
    out, helds, _ = exposure.book(db, book.org, book.filters, exposure.POWER_UNITS)
    assert exposure.VEHICLES_LISTED in helds[alone.id].total
    assert out.measure is not None and out.measure.measure == "power_units"
    states = next(c for c in out.measure.charts if c.dim == "state")
    # Four power units garaged in Texas: the three trailers are not power units.
    assert {p.key: p.amount.value for p in states.parts if p.risks} == {"TX": Decimal(4)}


def test_the_exposure_share_is_of_the_outcomes_risks_alone(db: Session, book: Book) -> None:
    bound = book.add(stage=Stage.BOUND)
    open_one = book.add()  # in view, no outcome: its exposure is not beside the premium
    for s, amount, state in ((bound, "1000000", "TX"), (open_one, "9000000", "OK")):
        db.add(
            Exposure(
                organisation_id=s.organisation_id,
                submission_id=s.id,
                line=Line.GENERAL_LIABILITY,
                measure="sales",
                state=state,
                amount=Decimal(amount),
            )
        )
    _outcome(db, bound, OutcomeKind.QUOTED, None)
    _outcome(db, bound, OutcomeKind.BOUND, None)
    db.flush()
    db.expire_all()
    out = premium.premium_book(
        db, book.org, book.filters, of="bound", by="state", line=None,
        measure=("general_liability", "sales", ""),
    )  # fmt: skip
    assert {r.key: r.share_of_exposure for r in out.rows} == {"TX": Decimal("1.0000")}
    assert out.synthetic == 0


def test_shares_stay_unknown_when_an_amount_is_and_every_cut_is_a_row(
    db: Session, book: Book
) -> None:
    from app.portfolio import exposure

    bound = book.add(stage=Stage.BOUND, lines=(Line.GENERAL_LIABILITY, Line.EXCESS))
    rows_given = (("1000000", "TX", "A1"), (None, "TX", "A2"), ("500000", "OK", "A1"))
    for amount, state, code in rows_given:
        db.add(
            Exposure(
                organisation_id=bound.organisation_id,
                submission_id=bound.id,
                line=Line.GENERAL_LIABILITY,
                measure="sales",
                class_code=code,
                state=state,
                amount=Decimal(amount) if amount else None,
            )
        )
    _outcome(db, bound, OutcomeKind.QUOTED, None)
    _outcome(db, bound, OutcomeKind.BOUND, None)
    db.flush()
    db.expire_all()
    out = premium.premium_book(
        db, book.org, book.filters, of="bound", by="state", line=None,
        measure=("general_liability", "sales", ""),
    )  # fmt: skip
    rows = {r.key: r for r in out.rows}
    # OK holds exposure but no reported line's state: it is still a row. TX lacks an
    # amount, so neither its share nor the whole is known.
    assert "OK" in rows and rows["OK"].lines.count == 0
    assert rows["TX"].share_of_exposure is None and rows["OK"].share_of_exposure is None
    # Excess has no measure of its own: it is never "holding nothing".
    book_out, _, _ = exposure.book(db, book.org, book.filters, None)
    assert all(line.line != Line.EXCESS for line in book_out.lines)
