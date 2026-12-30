"""The portfolio's exposure and premium views (part 2): no unlike measures
added, "unknown" on every cut, size bands suggested and kept, premium as reported without
indicated figures; every count opens exactly its submissions."""

from __future__ import annotations

import sys
import uuid
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, NamedTuple

import pytest
from app import clock
from app.enums import (
    ConstructionType,
    GradeSubject,
    Line,
    OutcomeKind,
    OutcomeSource,
    Stage,
    VehicleType,
    VehicleUnit,
)
from app.models import (
    Building,
    Exposure,
    Insured,
    Location,
    LocationGrade,
    Outcome,
    OutcomeLinePremium,
    Submission,
    User,
    Vehicle,
    VehicleGroup,
)
from app.outside import location_grades
from app.portfolio import bands, exposure, premium
from app.portfolio.book import read
from app.portfolio.cuts import condition
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

# The constructed book is test_portfolio's; under --import-mode=importlib the tests folder
# is not on the path, so it is put there to import it by the name mypy knows it by.
sys.path.insert(0, str(Path(__file__).parent))
from test_portfolio import TODAY, Book, _queue_total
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


def test_the_county_cut_gives_the_map_every_county_and_the_bars_fifteen(
    client: TestClient, manager: dict[str, str]
) -> None:
    first = _get(client, manager, "exposure")
    checked = 0
    for option in first["options"]:
        m = _get(
            client, manager, "exposure",
            measure_line=option["line"], measure=option["measure"], unit=option["unit"],
        )["measure"]  # fmt: skip
        for chart in m["charts"]:
            if chart["dim"] != "county":
                assert chart["every_part"] is None, chart["dim"]
                continue
            every, parts = chart["every_part"], chart["parts"]
            assert len(every) == len(parts) + chart["folded"]
            assert [p["key"] for p in every[: len(parts) - 1]] == [p["key"] for p in parts[:-1]]
            assert every[-1]["key"] == "unknown"
            if chart["folded"]:
                assert len(parts) == 16
                checked += 1
            known = Decimal(m["total"]["known"] or 0)
            assert sum(Decimal(p["amount"]["known"] or 0) for p in every) == known, option
    assert checked > 0, "no measure of the book holds more than fifteen counties"


# -- where an exposure row is placed: its state, its premises', else the insured's -----------


def _location(state: str, county: str | None, removed: bool = False) -> Location:
    return Location(
        id=uuid.uuid4(),
        state=state,
        county=county,
        removed_at=datetime(2026, 1, 1, tzinfo=UTC) if removed else None,
    )


def test_a_row_is_placed_by_its_own_state_then_its_premises_then_the_insured() -> None:
    houston = _location("TX", "Harris")
    gone = _location("OK", "Tulsa", removed=True)
    places = {houston.id: houston, gone.id: gone}
    insured = Insured(state="IA", county="Polk")
    # Its own state wins; the premises' county only when the premises is in that state.
    assert exposure._place("CA", houston.id, places, insured) == ("CA", None, False)
    assert exposure._place("TX", houston.id, places, insured) == ("TX", "Harris", False)
    assert exposure._place("CA", None, places, insured) == ("CA", None, False)
    # No state of its own: the premises it names.
    assert exposure._place(None, houston.id, places, insured) == ("TX", "Harris", False)
    # A removed premises is not used: the insured's address, last, and said so.
    assert exposure._place(None, gone.id, places, insured) == ("IA", "Polk", True)
    assert exposure._place(None, None, places, insured) == ("IA", "Polk", True)
    assert exposure._place(None, None, places, Insured(state="IA", county=None)) == (
        "IA",
        None,
        True,
    )
    # Nothing at all: unknown.
    assert exposure._place(None, gone.id, places, Insured(state="", county=None)) == (
        None,
        None,
        False,
    )
    assert exposure._place(None, None, places, None) == (None, None, False)


def test_general_liability_rows_with_no_state_are_placed_by_the_insured_and_counted(
    client: TestClient, db: Session, manager: dict[str, str]
) -> None:
    org = db.scalar(select(User.organisation_id).where(User.email.like("constance%")))
    gl_rows = db.scalars(
        select(Exposure).where(
            Exposure.organisation_id == org,
            Exposure.line == Line.GENERAL_LIABILITY,
            Exposure.removed_at.is_(None),
            Exposure.state.is_(None),
        )
    ).all()
    assert gl_rows, "the seeded book holds general liability rows naming no state"
    first = _get(client, manager, "exposure")
    option = next(
        o for o in first["options"] if o["line"] == "general_liability" and o["measure"] == "sales"
    )
    m = _get(
        client, manager, "exposure",
        measure_line=option["line"], measure=option["measure"], unit=option["unit"],
    )["measure"]  # fmt: skip
    charts = {c["dim"]: c for c in m["charts"]}
    states, counties = charts["state"], charts["county"]
    rows = sum(p["amount"]["rows"] for p in states["parts"])
    assert states["placed_by_insured"] > 0
    assert states["placed_by_insured"] <= rows
    assert 0 < counties["placed_by_insured"] <= states["placed_by_insured"]
    assert any(p["key"] != "unknown" and p["risks"] for p in states["parts"])
    known = [p for p in counties["every_part"] if p["key"] != "unknown" and p["risks"]]
    assert known
    for p in known:
        state, _, county = p["key"].partition(":")
        assert p["label"].casefold() == f"{county}, {state}".casefold()
    others = [c for c in m["charts"] if c["dim"] not in ("state", "county")]
    assert others and all(c["placed_by_insured"] == 0 for c in others)
    # Every state bar opens exactly the submissions it counts.
    for p in states["parts"]:
        if p["risks"]:
            assert _queue_total(client, manager, {}, {"cut": p["cut"]}) == p["risks"]


# The same table as COUNTY_NAMES in web/src/lib/maps.test.ts: the book merges county parts
# by the rule the map matches outlines by, so the two must not drift.
COUNTY_NAMES = [
    ("Polk", "polk"),
    ("Polk County", "polk"),
    ("POLK  county", "polk"),
    ("East Baton Rouge Parish", "east baton rouge"),
    ("St. Louis", "st louis"),
    ("Saint Louis County", "st louis"),
    ("St. Louis city", "st louis|city"),
    ("Sainte Genevieve County", "ste genevieve"),
    ("Doña Ana County", "dona ana"),
    ("O\u2019Brien County", "obrien"),
    ("Anchorage Municipality", "anchorage"),
    ("Juneau City and Borough", "juneau"),
    ("Carson City", "carson|city"),
    ("James City County", "james"),
    ("Matanuska-Susitna Borough", "matanuska susitna"),
    ("Valdez-Cordova Census Area", "valdez cordova"),
]


@pytest.mark.parametrize(("name", "expected"), COUNTY_NAMES)
def test_a_county_name_is_read_as_the_map_reads_it(name: str, expected: str) -> None:
    assert exposure.county_name_key(name) == expected


def test_a_county_part_keeps_the_key_and_label_saved_cuts_carry() -> None:
    # The form before spellings were merged, byte for byte.
    assert exposure.county_part("TX", "Harris County") == ("TX:Harris County", "Harris County, TX")
    assert exposure.county_part("TX", "Travis") == ("TX:Travis", "Travis, TX")
    assert exposure.county_part("TX", None) is None
    assert exposure.same_county("TX:Harris") == exposure.same_county("tx:harris  County")
    assert exposure.same_county("MO:St. Louis city") != exposure.same_county("MO:St. Louis")


def _premises(db: Session, s: Submission, number: int, state: str, county: str) -> Location:
    location = Location(
        organisation_id=s.organisation_id,
        submission_id=s.id,
        number=number,
        street=f"{number} Main St",
        city="Testville",
        state=state,
        postal_code="00000",
        county=county,
    )
    db.add(location)
    db.flush()
    return location


def _sales_at(db: Session, s: Submission, location: Location, amount: str = "1000000") -> None:
    db.add(
        Exposure(
            organisation_id=s.organisation_id,
            submission_id=s.id,
            line=Line.GENERAL_LIABILITY,
            measure="sales",
            location_id=location.id,
            amount=Decimal(amount),
        )
    )


GL_SALES: exposure.Key = ("general_liability", "sales", "")


def _county_chart(db: Session, book: Book) -> Any:
    out, _, _ = exposure.book(db, book.org, book.filters, GL_SALES)
    assert out.measure is not None
    return next(c for c in out.measure.charts if c.dim == "county")


def _opened(db: Session, book: Book, part: str) -> set[uuid.UUID]:
    cut = exposure.part_cut(GL_SALES, "county", part)
    return exposure.members(db, book.org, cut.removeprefix("x:").split(":"))


def test_one_submission_in_two_spellings_of_a_county_is_one_risk(db: Session, book: Book) -> None:
    s = book.add()
    _sales_at(db, s, _premises(db, s, 1, "MO", "St. Louis"))
    _sales_at(db, s, _premises(db, s, 2, "MO", "Saint Louis County"))
    db.flush()
    db.expire_all()
    chart = _county_chart(db, book)
    known = [p for p in chart.every_part if p.key != "unknown" and p.risks]
    assert len(known) == 1
    assert known[0].risks == 1 and known[0].amount.value == Decimal("2000000")
    assert known[0].key in ("MO:St. Louis", "MO:Saint Louis County")


def test_a_saved_county_cut_opens_the_merged_part_under_either_old_spelling(
    db: Session, book: Book
) -> None:
    plain, written_out, apart = book.add(), book.add(), book.add()
    _sales_at(db, plain, _premises(db, plain, 1, "TX", "Harris"))
    _sales_at(db, written_out, _premises(db, written_out, 1, "TX", "Harris County"))
    _sales_at(db, apart, _premises(db, apart, 1, "TX", "Travis"))
    db.flush()
    db.expire_all()
    chart = _county_chart(db, book)
    parts = {p.key: p for p in chart.every_part}
    # An unmerged county keeps the key and label it had before spellings were merged.
    assert parts["TX:Travis"].label == "Travis, TX" and parts["TX:Travis"].risks == 1
    merged = next(p for p in chart.every_part if p.key in ("TX:Harris", "TX:Harris County"))
    assert merged.risks == 2
    both = {plain.id, written_out.id}
    assert _opened(db, book, merged.key) == both
    assert _opened(db, book, "TX:Harris") == both
    assert _opened(db, book, "TX:Harris County") == both
    assert _opened(db, book, "TX:Travis") == {apart.id}


def test_the_premium_by_state_says_how_many_exposure_rows_the_insured_placed(
    client: TestClient, manager: dict[str, str], db: Session, book: Book
) -> None:
    submission = book.add(stage=Stage.BOUND, outcomes=(OutcomeKind.BOUND,))
    submission.insured.state = "TX"
    for state in (None, "CA"):
        db.add(
            Exposure(
                organisation_id=book.org,
                submission_id=submission.id,
                line=Line.GENERAL_LIABILITY,
                measure="sales",
                state=state,
                amount=Decimal("1000000"),
            )
        )
    db.flush()

    def answer(by: str) -> Any:
        return _get(
            client, manager, "premium", broker_id=book.broker.id,
            of="bound", by=by, premium_line="general_liability", measure="sales", unit="",
        )  # fmt: skip

    by_state = answer("state")
    assert by_state["exposure_rows"] == 2
    assert by_state["exposure_placed_by_insured"] == 1
    assert {r["key"]: Decimal(r["share_of_exposure"]) for r in by_state["rows"]} == {
        "TX": Decimal("0.5"),
        "CA": Decimal("0.5"),
    }
    assert answer("industry_type")["exposure_placed_by_insured"] == 0


# -- each job of `held` against the stored rows ----------------------------------------------


class _Row(NamedTuple):
    """A stored row behind a measure. None is an amount not given, or a part not known."""

    file: uuid.UUID
    amounts: list[Any]
    cuts: dict[str, Any]  # the part the row belongs in, by cut


# Every cut of each measure, beside the two the book gives them all. One that is lost would
# leave the screen, and the saved links into it would open nothing, without an error.
_GROUP_CUTS = {"state", "type", "radius", "use", "size"}
_CUTS: dict[exposure.Key, set[str]] = {
    GL_SALES: {"state", "county", "class", "class_group", "hazard_group"},
    exposure.VEHICLES: _GROUP_CUTS,
    exposure.POWER_UNITS: _GROUP_CUTS,
    exposure.VEHICLE_VALUE: {"state", "type", "size"},
    exposure.VEHICLES_LISTED: {"age"},
    exposure.INSURED_VALUE: {
        *("state", "county", "postcode"),
        *("construction", "occupancy", "protection", "year_built"),
        *(f"grade:{subject}" for subject in GradeSubject),
    },
}


def _hold_every_kind_of_row(db: Session, book: Book) -> None:
    """A file for each kind of row `held` reads: exposure rows, a fleet with a trailer
    group, a vehicle schedule with no group, and buildings. Each lacks a figure and holds a
    record a person removed. The first also names a building, but asks for no property."""
    gone = datetime(2026, 11, 10, tzinfo=UTC)
    auto = (Line.COMMERCIAL_AUTO,)
    sales = book.add()
    fleet = book.add(lines=auto, effective=date(TODAY.year + 1, 1, 1))
    schedule = book.add(lines=auto, effective=None, sic=None)
    owner = book.add(lines=(Line.PROPERTY,))
    rows: list[Any] = [
        Exposure(submission_id=sales.id, line=Line.GENERAL_LIABILITY, measure="sales",
                 state=state, class_code=code, amount=amount, removed_at=removed)
        for state, code, amount, removed in (
            ("TX", "10010", Decimal(2000), None),
            ("LA", "10020", Decimal(30), None),
            ("LA", None, None, None),
            ("OK", "10040", Decimal(7), gone),
        )
    ]  # fmt: skip
    rows += [
        VehicleGroup(submission_id=fleet.id, vehicle_type=VehicleType.TRUCKS_TRACTORS_TRAILERS,
                     unit=unit, count=count, garaging_state=state, total_value=value,
                     removed_at=removed)
        for unit, count, state, value, removed in (
            (VehicleUnit.TRUCK, 4, "TX", Decimal(400), None),
            (VehicleUnit.TRAILER, 3, "TX", None, None),
            (VehicleUnit.TRACTOR, 2, "LA", Decimal(90), None),
            (None, 1, "LA", Decimal(5), None),  # a truck, a tractor or a trailer: not said
            (VehicleUnit.TRUCK, 9, "OK", Decimal(8), gone),
        )
    ]  # fmt: skip
    rows += [
        Vehicle(submission_id=file.id, vin=f"{n:017d}", model_year=year, removed_at=removed)
        for n, (file, year, removed) in enumerate(
            ((schedule, 2020, None), (schedule, None, None), (schedule, 1999, gone),
             (fleet, 2020, None))
        )
    ]  # fmt: skip
    for n, (file, state, street, contents, construction, removed) in enumerate(
        (
            (owner, "TX", "1 Test Way", Decimal(50), ConstructionType.FRAME, None),
            (owner, "LA", "", None, None, None),  # no full address: it is not graded
            (owner, "OK", "3 Test Way", Decimal(60), ConstructionType.FRAME, gone),
            (sales, "NM", "4 Test Way", Decimal(70), ConstructionType.FRAME, None),
        ),
        start=1,
    ):
        buildings = [
            Building(organisation_id=book.org, number=number, construction_type=construction,
                     building_value=Decimal(1000), contents_value=contents,
                     business_income_value=Decimal(0), removed_at=taken)
            for number, taken in ((1, None), (2, gone))
        ]  # fmt: skip
        rows.append(
            Location(submission_id=file.id, number=n, street=street, city="Testville",
                     state=state, postal_code="75001", buildings=buildings, removed_at=removed)
        )  # fmt: skip
    for row in rows:
        row.organisation_id = book.org
    db.add_all(rows)
    db.flush()
    db.expire_all()
    location_grades.SOURCE.fetch(db, owner, None)


def test_each_measure_adds_up_its_stored_rows_and_opens_their_submissions(
    db: Session, book: Book
) -> None:
    """The expected figures are read from the tables, not from `held`: a chart and the cut
    it opens both come from `held`, so what it loses is missing from both alike."""
    _hold_every_kind_of_row(db, book)
    files = {e.id: e for e in read(db, book.org, book.filters)}

    def stored(table: Any) -> Any:
        rows = select(table).where(
            table.organisation_id == book.org,
            table.submission_id.in_(files),
            table.removed_at.is_(None),
        )
        return db.scalars(rows).all()

    def added(rows: list[_Row]) -> tuple[Any, Any, int]:
        """The exact sum, what is known of it, and how many rows lack something."""
        given = [amount for r in rows for amount in r.amounts if amount is not None]
        known = sum(given) if given else None
        unknown = sum(None in r.amounts for r in rows)
        return None if unknown else known, known, unknown

    def row(of: Any, amounts: list[Any], cuts: dict[str, Any]) -> _Row:
        file = files[of.submission_id]
        day = file.effective_date
        by_file = {
            "quarter": day and f"{day.year}-Q{(day.month + 2) // 3}",
            "industry_type": file.industry and file.industry.key,
        }
        return _Row(file.id, amounts, cuts | by_file)

    def age(v: Vehicle) -> str | None:
        day = files[v.submission_id].effective_date or clock.today(db, book.org)
        return None if v.model_year is None else str(day.year - v.model_year)

    groups = stored(VehicleGroup)
    buildings = [
        (p, b)
        for p in stored(Location)
        for b in p.buildings
        if b.removed_at is None and Line.PROPERTY in files[p.submission_id].lines
    ]
    on_flood = select(LocationGrade).where(
        LocationGrade.organisation_id == book.org,
        LocationGrade.location_id.in_([p.id for p, _ in buildings]),
        LocationGrade.subject == GradeSubject.FLOOD,
    )
    flood = {g.location_id: g.grade for g in db.scalars(on_flood)}
    assert [p.id in flood for p, _ in buildings].count(True) == 1, "one of the two is graded"
    expected = {
        GL_SALES: [
            row(r, [r.amount], {"state": r.state, "class": r.class_code}) for r in stored(Exposure)
        ],
        exposure.VEHICLES: [row(g, [g.count], {"state": g.garaging_state}) for g in groups],
        exposure.POWER_UNITS: [
            row(g, [g.count if g.unit else None], {"state": g.garaging_state})
            for g in groups
            if g.unit != VehicleUnit.TRAILER
        ],
        exposure.VEHICLE_VALUE: [
            row(g, [g.total_value], {"state": g.garaging_state}) for g in groups
        ],
        exposure.VEHICLES_LISTED: [row(v, [1], {"age": age(v)}) for v in stored(Vehicle)],
        exposure.INSURED_VALUE: [
            row(
                p,
                [b.building_value, b.contents_value, b.business_income_value],
                {
                    "state": p.state,
                    "construction": b.construction_type,
                    "grade:flood": flood.get(p.id),
                },
            )
            for p, b in buildings
        ],
    }
    for measure, rows in expected.items():
        out, _, _ = exposure.book(db, book.org, book.filters, measure)
        assert measure in {(o.line, o.measure, o.unit) for o in out.options}
        assert out.measure is not None
        total = out.measure.total
        assert (total.value, total.known, total.unknown) == added(rows), measure
        charts = {c.dim: c for c in out.measure.charts}
        assert set(charts) == _CUTS[measure] | {"quarter", "industry_type"}, measure
        for dim in rows[0].cuts:
            parts: dict[str, list[_Row]] = defaultdict(list)
            for r in rows:
                parts[r.cuts[dim] or "unknown"].append(r)
            shown = [p for p in charts[dim].parts if p.risks]
            assert {
                p.key: (p.amount.value, p.amount.known, p.amount.unknown, p.risks) for p in shown
            } == {
                part: (*added(here), len({r.file for r in here})) for part, here in parts.items()
            }, (measure, dim)
            for p in shown:
                # The link as the chart gives it, read as the queue reads it.
                opened = select(Submission.id).where(
                    Submission.organisation_id == book.org,
                    Submission.id.in_(files),
                    condition(db, book.org, p.cut),
                )
                assert set(db.scalars(opened)) == {r.file for r in parts[p.key]}, (
                    measure,
                    dim,
                    p.key,
                )
