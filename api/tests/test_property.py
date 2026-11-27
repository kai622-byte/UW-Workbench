"""Property: insured values under decision P31, the
distributions, the premises schedule and its filters, and the hazard and crime grades
with their stand-in; in the depth pass, premises and buildings added, removed and
restored by a person (DP12), the roof's year and age, the new grades (DP11, E13), grades
as rule fields (contract 4.4) and the insured value at each grade."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest
from app import facts, listeners, rows
from app.decisions import FactChange
from app.enums import (
    ConstructionType,
    Decision,
    EvaluationKind,
    Grade,
    GradeSubject,
    Line,
    OutsideSource,
    OutsideStatus,
    RoleKey,
    RuleOrigin,
    RuleOutcome,
    RuleResultKind,
    RuleSubject,
    Stage,
)
from app.models import (
    ActivityEvent,
    Building,
    Location,
    LocationGrade,
    OutsideDataResult,
    Rule,
    RuleResult,
    Submission,
    User,
)
from app.outside import sources
from app.outside.location_grades import CRIMES, HAZARDS, SOURCE, _grade_location
from app.property import grades
from app.property.premises import Filters, premises
from app.property.values import construction, insured_values
from app.rules.evaluate import current_evaluation
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

SignIn = Callable[[str], dict[str, str]]

GRADED = (*HAZARDS, *CRIMES)


@dataclass
class Book:
    db: Session
    submission: Submission


def _money(value: int | None) -> Decimal | None:
    return Decimal(value) if value is not None else None


def _building(location: Location, number: int, values: tuple[int | None, int | None, int | None],
              **more: object) -> Building:  # fmt: skip
    b, c, bi = values
    return Building(
        organisation_id=location.organisation_id,
        location_id=location.id,
        number=number,
        building_value=_money(b),
        contents_value=_money(c),
        business_income_value=_money(bi),
        **more,
    )


@pytest.fixture
def book(db: Session) -> Book:
    """An in-review submission with property and three premises: one in Florida with two
    buildings, one of them without its contents value; one in Colorado; one in Florida
    whose sprinklers are not known."""
    submission = db.scalars(
        select(Submission)
        .where(Submission.stage == Stage.IN_REVIEW, ~Submission.lines.contains([Line.PROPERTY]))
        .order_by(Submission.reference)
        .limit(1)
    ).one()
    submission.lines = sorted({*submission.lines, Line.PROPERTY})
    for location in list(submission.locations):
        for building in list(location.buildings):
            db.delete(building)
        db.delete(location)
    db.flush()
    org = submission.organisation_id
    places = [
        (1, "12 Harbor St", "Tampa", "FL", "33602"),
        (2, "40 Ridge Rd", "Denver", "CO", "80202"),
        (3, "7 Palm Ave", "Miami", "FL", "33101"),
    ]
    locations = []
    for number, street, city, state, postal in places:
        location = Location(
            organisation_id=org, submission_id=submission.id, number=number, street=street,
            city=city, state=state, postal_code=postal,
        )  # fmt: skip
        db.add(location)
        locations.append(location)
    db.flush()
    one, two, three = locations
    db.add_all(
        [
            _building(
                one,
                1,
                (1_000_000, 200_000, 100_000),
                sprinklered=True,
                year_built=1962,
                construction_type=ConstructionType.FRAME,
                protection_class=3,
                square_feet=10_000,
                stories=2,
                occupancy="Warehouse",
            ),
            # Contents not given: this building's total is unknown.
            _building(
                one,
                2,
                (500_000, None, 0),
                sprinklered=True,
                year_built=1975,
                construction_type=ConstructionType.JOISTED_MASONRY,
                protection_class=3,
                square_feet=None,
                stories=1,
                occupancy="Warehouse",
            ),
            _building(
                two,
                1,
                (2_000_000, 300_000, 200_000),
                sprinklered=False,
                year_built=2011,
                construction_type=ConstructionType.FIRE_RESISTIVE,
                protection_class=2,
                square_feet=30_000,
                stories=4,
                occupancy="Office",
            ),
            _building(
                three,
                1,
                (400_000, 50_000, 50_000),
                sprinklered=None,
                year_built=None,
                construction_type=None,
                protection_class=None,
                square_feet=5_000,
                occupancy=None,
            ),
        ]
    )
    db.flush()
    db.expire(submission, ["locations"])
    return Book(db, submission)


# -- insured values (decision P31) ------------------------------------------------------


def test_a_building_with_a_value_not_given_makes_the_total_unknown_never_zero(book: Book) -> None:
    out = insured_values(book.submission)
    total = out.measures["total"]
    assert total.sum.value is None
    # What was given: 1.3M + 500k + 0 + 2.5M + 500k.
    assert total.sum.at_least == Decimal(4_800_000)
    assert total.sum.unknown == 1
    # A zero business income counts as given; the contents measure alone is unknown.
    assert out.measures["business_income"].sum.value == Decimal(350_000)
    assert out.measures["building"].sum.value == Decimal(3_900_000)
    assert out.measures["contents"].sum.value is None
    assert out.measures["contents"].sum.unknown == 1
    # The average is over the buildings with a known total, and says one was left out.
    assert total.averaged == 3 and total.left_out == 1
    assert total.average == Decimal("1433333.33")
    # By premises: the first is unknown, at least what was given; the others known.
    first, second, third = total.by_premises
    assert first.value.value is None and first.value.at_least == Decimal(1_800_000)
    assert second.value.value == Decimal(2_500_000)
    assert third.value.value == Decimal(500_000)
    # The warning names the building and what is missing.
    assert [(u.location_number, u.building_number, u.missing) for u in out.unknown] == [
        (1, 2, ["contents"])
    ]
    assert out.premises == 3 and out.buildings == 4


def test_every_distribution_adds_up_to_the_buildings_unknown_included(book: Book) -> None:
    out = construction(book.submission)
    assert out.buildings == 4
    for groups in (out.construction, out.decade_built, out.occupancy, out.protection_class,
                   out.sprinklered):  # fmt: skip
        assert sum(g.count for g in groups) == 4
        assert groups[-1].key == "unknown" and groups[-1].count == 1
    assert [(g.key, g.count) for g in out.sprinklered] == [("yes", 2), ("no", 1), ("unknown", 1)]
    assert [g.key for g in out.decade_built] == ["1960s", "1970s", "2010s", "unknown"]
    # A group holding the building with unknown contents has an unknown value.
    joisted = next(g for g in out.construction if g.key == "joisted_masonry")
    assert joisted.value.value is None and joisted.value.at_least == Decimal(500_000)
    assert (out.year_built.low, out.year_built.high, out.year_built.unknown) == (1962, 2011, 1)
    assert (out.protection.low, out.protection.high) == (2, 3)
    # Area averaged over the three buildings that gave it.
    assert out.average_area == Decimal(15_000)
    assert (out.area_averaged, out.area_left_out) == (3, 1)


# -- the premises schedule ---------------------------------------------------------------


def test_the_premises_filters(book: Book) -> None:
    s = book.submission
    every = premises(book.db, s, Filters())
    assert [r.number for r in every.rows] == [1, 2, 3]
    assert every.states == ["CO", "FL"] and every.cities == ["Denver", "Miami", "Tampa"]
    assert [r.sprinklered for r in every.rows] == ["yes", "no", "unknown"]

    assert [r.number for r in premises(book.db, s, Filters(state="fl")).rows] == [1, 3]
    assert [r.number for r in premises(book.db, s, Filters(city="Denver")).rows] == [2]
    assert [r.number for r in premises(book.db, s, Filters(sprinklered="unknown")).rows] == [3]
    # A value range leaves out the premises whose total is unknown, and counts it.
    ranged = premises(book.db, s, Filters(value_min=Decimal(400_000)))
    assert [r.number for r in ranged.rows] == [2, 3]
    assert ranged.unknown_value_left_out == 1 and ranged.matched == 2 and ranged.total == 3
    assert [r.number for r in premises(book.db, s, Filters(value_max=Decimal(600_000))).rows] == [3]


def test_premises_sort_puts_unknown_last_and_pages(book: Book) -> None:
    s = book.submission
    down = premises(book.db, s, Filters(), sort="total", descending=True)
    assert [r.number for r in down.rows] == [2, 3, 1]
    up = premises(book.db, s, Filters(), sort="total")
    assert [r.number for r in up.rows] == [3, 2, 1]
    paged = premises(book.db, s, Filters(), page=2, page_size=2)
    assert [r.number for r in paged.rows] == [3] and paged.matched == 3
    first = premises(book.db, s, Filters()).rows[0]
    assert first.total.value is None and first.contents_value.unknown == 1
    assert first.construction == ["frame", "joisted_masonry"]
    assert len(first.buildings) == 2


def test_the_premises_route_filters_through_the_api(
    book: Book, client: TestClient, sign_in: SignIn
) -> None:
    headers = sign_in("priya")
    url = f"/api/submissions/{book.submission.id}/property/premises"
    found = client.get(url, params={"state": "FL", "sort": "total", "order": "desc"},
                       headers=headers).json()  # fmt: skip
    assert [r["number"] for r in found["rows"]] == [3, 1]
    # Money travels as strings; an unknown total as null, with what was given.
    assert found["rows"][1]["total"] == {
        "value": None, "at_least": "1800000.00", "unknown": 1, "given": 2,
    }  # fmt: skip


# -- a submission without property ---------------------------------------------------


def test_a_submission_without_property_shows_no_values_and_no_error(
    db: Session, client: TestClient, sign_in: SignIn
) -> None:
    submission = db.scalars(
        select(Submission)
        .where(~Submission.lines.contains([Line.PROPERTY]))
        .order_by(Submission.reference)
        .limit(1)
    ).one()
    for location in list(submission.locations):
        db.delete(location)
    db.flush()
    db.expire(submission, ["locations"])
    headers = sign_in("priya")
    base = f"/api/submissions/{submission.id}/property"
    values = client.get(f"{base}/values", headers=headers)
    assert values.status_code == 200
    assert values.json()["has_property"] is False
    assert values.json()["buildings"] == 0
    assert values.json()["measures"]["total"]["sum"] == {
        "value": None, "at_least": "0", "unknown": 0, "given": 0,
    }  # fmt: skip
    built = client.get(f"{base}/construction", headers=headers).json()
    assert built["buildings"] == 0 and built["construction"] == []
    assert client.get(f"{base}/premises", headers=headers).json()["rows"] == []
    found = client.get(f"{base}/grades", headers=headers).json()
    assert found["fetched_at"] is None and found["cards"] == []
    names = [a["name"] for a in client.get(f"/api/submissions/{submission.id}",
                                            headers=headers).json()["allowed_actions"]]  # fmt: skip
    assert "request_location_grades" not in names


# -- hazard and crime grades -------------------------------------------------------------


def test_the_stand_in_is_deterministic_and_leans_by_place() -> None:
    once = _grade_location("12 Harbor St", "Tampa", "FL", "33602")
    assert once == _grade_location(" 12 harbor st", "TAMPA", "fl", "33602 ")
    # The stand-in grades what it graded before the depth contract; the property lane
    # grades wildfire, robbery and assault.
    assert set(once) == {str(s) for s in GRADED}
    # No coast, no surge: an inland state is very low for storm surge at any address.
    for n in range(20):
        assert _grade_location(f"{n} Main St", "Denver", "CO", "80202")["storm_surge"] == "very_low"
    # The Gulf leans high for storm surge, California for earthquake.
    gulf = [
        _grade_location(f"{n} Bay Rd", "Tampa", "FL", "33602")["storm_surge"] for n in range(20)
    ]
    assert all(g in {"moderate", "high", "very_high"} for g in gulf)
    quake = [_grade_location(f"{n} Elm St", "Fresno", "CA", "93701")["earthquake"]
             for n in range(20)]  # fmt: skip
    assert all(g in {"high", "very_high"} for g in quake)


def test_requesting_grades_stores_them_all_synthetic(
    book: Book, person: Callable[[RoleKey], User]
) -> None:
    underwriter = person(RoleKey.UNDERWRITER)
    assert sources()[OutsideSource.LOCATION_GRADES] is SOURCE
    first = grades.request(book.db, book.submission, underwriter)
    second = grades.request(book.db, book.submission, underwriter)
    stored = book.db.scalars(
        select(LocationGrade).where(LocationGrade.result_id.in_([first.id, second.id]))
    ).all()
    assert len(stored) == 2 * 3 * len(GRADED)
    assert first.synthetic and second.synthetic
    # The same premises get the same grades each time.
    by = {(g.result_id, g.location_id, g.subject): g.grade for g in stored}
    for location in book.submission.locations:
        for subject in GRADED:
            assert by[(first.id, location.id, subject)] == by[(second.id, location.id, subject)]
    events = book.db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.subject_id == second.id, ActivityEvent.action == "outside_data.requested"
        )
    ).all()
    assert len(events) == 1 and "synthetic" in events[0].summary


def test_the_grades_topic_spreads_each_peril_across_the_premises(
    book: Book, person: Callable[[RoleKey], User]
) -> None:
    underwriter = person(RoleKey.UNDERWRITER)
    grades.request(book.db, book.submission, underwriter)
    out = grades.grades(book.db, book.submission)
    assert out.synthetic and out.fetched_at is not None and out.fetches == 1
    assert out.requested_by == underwriter.name
    assert len(out.cards) == 12
    order = list(Grade)
    for card in out.cards:
        assert sum(card.spread.values()) == 3 and card.not_graded == 0
        assert card.highest is not None
        assert card.at_highest == card.spread[card.highest]
        assert all(
            n == 0 for g, n in card.spread.items() if order.index(g) > order.index(card.highest)
        )
    # A premises added after the fetch is counted as not graded; a moved one is flagged.
    location = Location(
        organisation_id=book.submission.organisation_id, submission_id=book.submission.id,
        number=4, street="1 New Rd", city="Austin", state="TX", postal_code="73301",
    )  # fmt: skip
    book.db.add(location)
    moved = next(loc for loc in book.submission.locations if loc.number == 2)
    moved.street = "41 Ridge Rd"
    book.db.flush()
    book.db.expire(book.submission, ["locations"])
    again = grades.grades(book.db, book.submission)
    assert all(card.not_graded == 1 for card in again.cards)
    assert [(p.number, p.address_changed, bool(p.grades)) for p in again.by_premises] == [
        (1, False, True), (2, True, True), (3, False, True), (4, False, False),
    ]  # fmt: skip


def test_grades_are_fetched_only_in_review(book: Book, client: TestClient, sign_in: SignIn) -> None:
    headers = sign_in("priya")
    url = f"/api/submissions/{book.submission.id}/property/grades"
    fetched = client.post(url, headers=headers)
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["synthetic"] is True
    assert len(fetched.json()["cards"]) == 12
    book.submission.stage = Stage.TRIAGED
    book.db.flush()
    assert client.post(url, headers=headers).status_code == 409


def test_the_seed_fetched_grades_for_property_in_review(db: Session) -> None:
    in_review = db.scalars(
        select(Submission).where(
            Submission.stage == Stage.IN_REVIEW, Submission.lines.contains([Line.PROPERTY])
        )
    ).all()
    assert any(s.locations for s in in_review), "the seed has no property in review"
    for submission in in_review:
        if not submission.locations:
            continue
        results = db.scalars(
            select(OutsideDataResult).where(
                OutsideDataResult.submission_id == submission.id,
                OutsideDataResult.source == OutsideSource.LOCATION_GRADES,
            )
        ).all()
        assert len(results) == 1 and results[0].synthetic


# -- Edge cases found in review ----------------------------------------------------------


def test_a_property_submission_with_no_buildings_has_an_unknown_total(book: Book) -> None:
    for location in list(book.submission.locations):
        for building in list(location.buildings):
            book.db.delete(building)
        book.db.flush()
        book.db.delete(location)
    book.db.flush()
    book.db.expire(book.submission, ["locations"])
    out = insured_values(book.submission)
    assert out.measures["total"].sum.value is None
    assert out.measures["total"].average is None


def test_zero_given_shows_at_least_zero_and_nothing_given_shows_unknown(book: Book) -> None:
    building = next(
        b for loc in book.submission.locations if loc.number == 3 for b in loc.buildings
    )
    building.building_value, building.contents_value = Decimal(0), Decimal(0)
    building.business_income_value = None
    book.db.flush()
    third = premises(book.db, book.submission, Filters(state="FL")).rows[-1]
    assert third.number == 3
    assert (third.total.value, third.total.at_least, third.total.given) == (None, Decimal(0), 1)
    building.building_value = building.contents_value = None
    book.db.flush()
    third = premises(book.db, book.submission, Filters(state="FL")).rows[-1]
    assert (third.total.value, third.total.given) == (None, 0)


def test_stories_not_given_are_counted(book: Book) -> None:
    first = premises(book.db, book.submission, Filters()).rows[0]
    assert (first.stories.low, first.stories.high, first.stories.unknown) == (1, 2, 0)
    third = next(r for r in premises(book.db, book.submission, Filters()).rows if r.number == 3)
    assert (third.stories.high, third.stories.unknown) == (None, 1)


def test_an_incomplete_address_gets_no_grade(book: Book, person: Callable[[RoleKey], User]) -> None:
    location = next(loc for loc in book.submission.locations if loc.number == 2)
    location.street = ""
    book.db.flush()
    result = grades.request(book.db, book.submission, person(RoleKey.UNDERWRITER))
    stored = book.db.scalars(
        select(LocationGrade).where(LocationGrade.result_id == result.id)
    ).all()
    assert {g.location_id for g in stored} == {
        loc.id for loc in book.submission.locations if loc.number != 2
    }
    entry = next(e for e in (result.payload or {})["locations"] if e["number"] == 2)
    assert entry["grades"] == {} and entry["not_graded"] == "address incomplete"
    out = grades.grades(book.db, book.submission)
    assert all(card.not_graded == 1 for card in out.cards)
    assert [(p.number, p.not_graded_reason) for p in out.by_premises] == [
        (1, None), (2, "address incomplete"), (3, None),
    ]  # fmt: skip


def test_a_general_liability_submission_with_premises_fetches_grades(
    book: Book, person: Person
) -> None:
    # A rule on a premises may be about general liability (depth contract 4.4).
    book.submission.lines = [Line.GENERAL_LIABILITY]
    from app.workflow import property as property_actions

    offered = [a.name for a in property_actions.actions(book.submission)]
    assert "request_location_grades" in offered
    grades.request(book.db, book.submission, person(RoleKey.UNDERWRITER))
    out = grades.grades(book.db, book.submission)
    assert out.gradable and not out.has_property and out.fetched_at is not None


def test_a_submission_without_a_property_or_liability_line_cannot_fetch_grades(
    book: Book, client: TestClient, sign_in: SignIn
) -> None:
    # Neither line a rule on a premises may be about (depth contract 4.4).
    book.submission.lines = [Line.WORKERS_COMPENSATION]
    book.db.flush()
    headers = sign_in("priya")
    detail = client.get(f"/api/submissions/{book.submission.id}", headers=headers).json()
    assert "request_location_grades" not in [a["name"] for a in detail["allowed_actions"]]
    url = f"/api/submissions/{book.submission.id}/property/grades"
    assert client.post(url, headers=headers).status_code == 409
    # Its premises are still listed.
    assert len(client.get(f"/api/submissions/{book.submission.id}/property/premises",
                          headers=headers).json()["rows"]) == 3  # fmt: skip


def test_the_api_names_the_perils_graded_high(
    book: Book, person: Callable[[RoleKey], User]
) -> None:
    grades.request(book.db, book.submission, person(RoleKey.UNDERWRITER))
    out = grades.grades(book.db, book.submission)
    order = list(Grade)
    expected = {
        c.subject: sum(n for g, n in c.spread.items() if order.index(g) >= order.index(Grade.HIGH))
        for c in out.cards
        if c.kind == "hazard" and c.highest and order.index(c.highest) >= order.index(Grade.HIGH)
    }
    assert {p.subject: p.premises for p in out.high_perils} == expected
    assert expected, "the Florida premises should lean high on some peril"
    for card in out.cards:
        assert len(card.at_highest_premises) == card.at_highest


Person = Callable[[RoleKey], User]


# -- the stand-in's new grades ------------------------------------------------------------


def test_the_stand_in_adds_wildfire_robbery_and_assault_and_keeps_the_others() -> None:
    tampa = _grade_location("12 Harbor St", "Tampa", "FL", "33602")
    # What the stand-in gave before the depth contract, unchanged for the same address.
    assert {k: tampa[k] for k in tampa if k not in ("wildfire", "robbery", "assault")} == {
        "flood": "high", "hail": "moderate", "lightning": "very_high", "tornado": "very_low",
        "storm_surge": "high", "earthquake": "very_low", "burglary": "low",
        "theft": "moderate", "vandalism": "moderate",
    }  # fmt: skip
    assert set(tampa) == {str(s) for s in (*HAZARDS, *CRIMES)}
    assert GradeSubject.WILDFIRE in HAZARDS
    assert {GradeSubject.ROBBERY, GradeSubject.ASSAULT} <= set(CRIMES)
    # The same address, written differently, gets the same grades.
    assert tampa == _grade_location(" 12 HARBOR st", "tampa", "fl", "33602 ")
    # Wildfire leans high in the west.
    west = [_grade_location(f"{n} Oak Ln", "Fresno", "CA", "93701")["wildfire"] for n in range(20)]
    assert all(g in {"high", "very_high"} for g in west)


# -- premises and buildings removed and restored ------------------------------------------
# They are added, removed and restored through the shared rows (`app.rows`, depth contract
# DP12); these tests check what that means for property. The shared rows tell the fact
# listeners after the commit; `heard` collects what they are told, and `_settle` runs them
# in the test's own session, as they would run after it commits.


@pytest.fixture
def heard(monkeypatch: pytest.MonkeyPatch) -> list[listeners.Pending]:
    got: list[listeners.Pending] = []
    monkeypatch.setattr(listeners, "queue", lambda _db, items: got.extend(items))
    return got


def _settle(book: Book, heard: list[listeners.Pending]) -> None:
    while heard:
        pending = heard.pop(0)
        listeners.resolve(pending.target)(book.db, book.submission, pending.payload)
    book.db.flush()


def _location(book: Book, number: int) -> Location:
    return next(loc for loc in book.submission.locations if loc.number == number)


def _remove(book: Book, user: User, record: Location | Building, reason: str = "Sold") -> None:
    kind = "locations" if isinstance(record, Location) else "buildings"
    rows.remove(book.db, book.submission, kind, record, user, reason)
    book.db.flush()


def _restore(book: Book, user: User, record: Location | Building) -> None:
    kind = "locations" if isinstance(record, Location) else "buildings"
    rows.restore(book.db, book.submission, kind, record, user)
    book.db.flush()


def test_a_removed_premises_leaves_every_total_and_count_and_is_listed_as_removed(
    book: Book, person: Person
) -> None:
    underwriter = person(RoleKey.UNDERWRITER)
    before = insured_values(book.submission)
    assert (before.premises, before.buildings) == (3, 4)
    denver = _location(book, 2)
    _remove(book, underwriter, denver, "Sold in May")

    after = insured_values(book.submission)
    assert (after.premises, after.buildings) == (2, 3)
    # Its building is out with it, and the figures say so.
    assert (after.removed_premises, after.removed_buildings) == (1, 1)
    assert [p.number for p in after.measures["total"].by_premises] == [1, 3]
    assert after.measures["building"].sum.at_least == before.measures[
        "building"
    ].sum.at_least - Decimal(2_000_000)
    shape = construction(book.submission)
    assert shape.buildings == 3
    assert sum(b.count for b in shape.construction) == 3
    assert shape.removed_buildings == 1

    listed = premises(book.db, book.submission, Filters())
    assert (listed.total, listed.removed, listed.matched) == (2, 1, 3)
    last = listed.rows[-1]
    assert last.number == 2 and last.removal is not None
    assert last.removal.reason == "Sold in May"
    assert last.removal.removed_by == underwriter.name
    # Its own figures stay, to be shown struck through.
    assert last.total.value == Decimal(2_500_000)

    _restore(book, underwriter, denver)
    again = insured_values(book.submission)
    assert (again.premises, again.buildings, again.removed_premises) == (3, 4, 0)
    assert again.measures["building"].sum.at_least == before.measures["building"].sum.at_least


def test_the_total_follows_p31_with_rows_removed(book: Book, person: Person) -> None:
    underwriter = person(RoleKey.UNDERWRITER)
    # Premises 1's second building has no contents value: the total is unknown.
    assert insured_values(book.submission).measures["total"].sum.value is None
    tampa = _location(book, 1)
    unknown = next(b for b in tampa.buildings if b.number == 2)
    _remove(book, underwriter, unknown, "Demolished")
    total = insured_values(book.submission).measures["total"].sum
    # Every building left has all three values: the total is known.
    assert total.value == Decimal(1_300_000 + 2_500_000 + 500_000)
    listed = premises(book.db, book.submission, Filters())
    first = next(r for r in listed.rows if r.number == 1)
    assert first.total.value == Decimal(1_300_000)
    # The removed building stays under its premises, marked.
    marked = next(b for b in first.buildings if b.number == 2)
    assert marked.removal is not None and marked.removal.reason == "Demolished"
    # A removed premises takes its other building out of every total with it.
    _remove(book, underwriter, tampa)
    assert insured_values(book.submission).buildings == 2


def test_a_removed_premises_is_not_graded_and_is_graded_again_when_restored(
    book: Book, person: Person, heard: list[listeners.Pending]
) -> None:
    underwriter = person(RoleKey.UNDERWRITER)
    third = _location(book, 3)
    _with_facts(book, underwriter, third)
    _remove(book, underwriter, third)
    _settle(book, heard)
    grades.request(book.db, book.submission, underwriter)
    out = grades.grades(book.db, book.submission)
    assert out.premises == 2
    assert [p.number for p in out.by_premises] == [1, 2]
    assert all(card.not_graded == 0 for card in out.cards)
    left_out = grades.latest(book.db, book.submission)
    # Restored: its address comes back to the listeners, and it is graded.
    _restore(book, underwriter, third)
    _settle(book, heard)
    again = grades.latest(book.db, book.submission)
    assert again is not None and left_out is not None and again.id != left_out.id
    assert all(card.not_graded == 0 for card in grades.grades(book.db, book.submission).cards)
    # Removed again, its address changed meanwhile, restored: graded at the new address.
    _remove(book, underwriter, third)
    _settle(book, heard)
    third.street = "8 Palm Ave"
    graded = grades.latest(book.db, book.submission)
    _restore(book, underwriter, third)
    _settle(book, heard)
    regraded = grades.latest(book.db, book.submission)
    assert graded is not None and regraded is not None and regraded.id != graded.id
    # A removal is not a correction: the position a premises has is kept.
    assert third.removed_at is None


def test_a_premises_and_a_building_added_by_hand_count_with_their_roof(
    book: Book, person: Person
) -> None:
    underwriter = person(RoleKey.UNDERWRITER)
    added = rows.add(
        book.db,
        book.submission,
        "locations",
        {"street": "9 Dock St", "city": "Savannah", "state": "GA", "postal_code": "31401"},
        underwriter,
    )
    book.db.flush()
    book.db.refresh(book.submission, ["locations"])
    assert added.number == 4
    rows.add(
        book.db,
        book.submission,
        "buildings",
        {"location_number": 4, "building_value": "750000", "contents_value": "50000",
         "roof_year": 2004},
        underwriter,
    )  # fmt: skip
    book.db.flush()
    book.db.refresh(added, ["buildings"])
    out = insured_values(book.submission)
    assert (out.premises, out.buildings) == (4, 5)
    # Business income not given: the new building's total is unknown, never zero.
    assert any(u.location_number == 4 for u in out.unknown)
    row = next(r for r in premises(book.db, book.submission, Filters()).rows if r.number == 4)
    assert [b.roof_year for b in row.buildings] == [2004]


# -- the roof ---------------------------------------------------------------------------------


def test_roof_age_at_the_effective_date_and_unknown_counted(book: Book) -> None:
    book.submission.effective_date = date(2027, 1, 1)
    tampa = _location(book, 1)
    one, two = sorted(tampa.buildings, key=lambda b: b.number)
    one.roof_year = 2001  # 26 years
    two.roof_year = 2024  # 3 years
    _location(book, 2).buildings[0].roof_year = 2015  # 12 years
    # Premises 3's building has no roof year.
    out = construction(book.submission)
    assert (out.roof_year.low, out.roof_year.high, out.roof_year.unknown) == (2001, 2024, 1)
    assert (out.roof_age.low, out.roof_age.high, out.roof_age.unknown) == (3, 26, 1)
    bands = {b.key: b for b in out.roof_bands}
    assert [b.key for b in out.roof_bands] == ["under_5", "10_to_14", "20_or_more", "unknown"]
    assert sum(b.count for b in out.roof_bands) == 4
    assert bands["unknown"].count == 1
    assert bands["under_5"].share_of_buildings == Decimal("0.2500")
    # The total insured value is unknown (a contents value is missing): no share of value.
    assert all(b.share_of_value is None for b in out.roof_bands)
    two.contents_value = Decimal(0)
    shares = {b.key: b.share_of_value for b in construction(book.submission).roof_bands}
    assert shares["20_or_more"] == Decimal("0.2708")  # 1.3M of 4.8M
    row = next(r for r in premises(book.db, book.submission, Filters()).rows if r.number == 1)
    assert [b.roof_age for b in row.buildings] == [26, 3]
    # A roof year after the effective date has no age: the two disagree. The rules read
    # the same measure, so a rule on roof age cannot read it either.
    from app import measures

    two.roof_year = 2030
    assert measures.roof_age(two, date(2027, 1, 1)).value is None
    row = next(r for r in premises(book.db, book.submission, Filters()).rows if r.number == 1)
    assert [b.roof_age for b in row.buildings] == [26, None]
    assert construction(book.submission).roof_age.unknown == 2
    # Without an effective date, no roof has an age.
    book.submission.effective_date = None
    assert construction(book.submission).roof_age.unknown == 4


# -- the insured value at each grade -------------------------------------------------------


def test_the_insured_value_at_each_grade_counts_the_unknown(book: Book, person: Person) -> None:
    grades.request(book.db, book.submission, person(RoleKey.UNDERWRITER))
    by_grade = grades.insured_value_by_grade(book.db, book.submission)
    assert set(by_grade) == set(HAZARDS) | set(CRIMES)
    for subject, at in by_grade.items():
        assert sum(r.premises for r in at) == 3, subject
        assert sum(r.buildings for r in at) == 4, subject
    # Tampa (premises 1) is graded high for flood, and its value is unknown, at least 1.8M.
    flood = {r.grade: r for r in by_grade[GradeSubject.FLOOD]}
    high = flood[Grade(_grade_location("12 Harbor St", "Tampa", "FL", "33602")["flood"])]
    assert high.value.value is None and high.value.unknown >= 1
    # The grades topic carries the same figures.
    card = next(c for c in grades.grades(book.db, book.submission).cards if c.subject == "flood")
    assert card.by_grade == by_grade[GradeSubject.FLOOD]


def test_the_book_at_once_reads_each_submission_as_it_reads_alone(
    book: Book, person: Person
) -> None:
    """The portfolio reads the grades of the whole book in two queries: each file's answer
    is the one it gets alone, a later failed try included (the answer before it holds)."""
    underwriter = person(RoleKey.UNDERWRITER)
    first = grades.request(book.db, book.submission, underwriter)
    other = book.db.scalars(
        select(Submission)
        .where(Submission.stage == Stage.IN_REVIEW, Submission.id != book.submission.id)
        .order_by(Submission.reference)
        .limit(1)
    ).one()
    book.db.add(
        OutsideDataResult(
            organisation_id=book.submission.organisation_id,
            submission_id=book.submission.id,
            insured_id=book.submission.insured_id,
            source=OutsideSource.LOCATION_GRADES,
            connector=first.connector,
            requested_at=datetime.now(UTC),
            status=OutsideStatus.FAILED,
            synthetic=True,
        )
    )
    book.db.flush()
    assert grades.latest(book.db, book.submission) == first
    together = grades.insured_value_by_grade_all(
        book.db, book.submission.organisation_id, [book.submission, other]
    )
    for submission in (book.submission, other):
        assert together[submission.id] == grades.insured_value_by_grade(book.db, submission)
    graded = together[book.submission.id][GradeSubject.FLOOD]
    assert any(r.grade is not None for r in graded)


def test_with_no_grades_fetched_every_premises_is_not_graded(book: Book) -> None:
    rows = grades.insured_value_by_grade(book.db, book.submission)[GradeSubject.ASSAULT]
    assert [(r.grade, r.premises, r.buildings) for r in rows] == [(None, 3, 4)]


# -- grades in rules -------------------------------------------------------------------------


def _scored_rule(book: Book, conditions: list[dict[str, Any]]) -> Rule:
    """A rule on a location added to the appetite version the submission was scored
    under, so re-scoring under the same versions runs it."""
    evaluation = current_evaluation(book.db, book.submission, EvaluationKind.APPETITE_RULES)
    assert evaluation is not None, "the seeded submission in review has been scored"
    db = book.db
    ordinal = 1 + max(
        db.scalars(select(Rule.ordinal).where(Rule.version_id == evaluation.version_id)).all()
    )
    rule = Rule(
        organisation_id=book.submission.organisation_id,
        version_id=evaluation.version_id,
        ordinal=ordinal,
        name="High flood",
        rule_set="Tests",
        applies_to=RuleSubject.LOCATION,
        conditions=conditions,
        outcome=RuleOutcome.FLAG,
        message="A premises graded high for flood",
        origin=RuleOrigin.MANUAL,
        decision=Decision.CONFIRMED,
        decided_by_user_id=db.scalars(select(User.id).limit(1)).one(),
        decided_at=datetime.now(UTC),
    )
    db.add(rule)
    db.flush()
    return rule


def _result(book: Book, rule: Rule) -> RuleResult:
    evaluation = current_evaluation(book.db, book.submission, EvaluationKind.APPETITE_RULES)
    assert evaluation is not None
    return book.db.scalars(
        select(RuleResult).where(
            RuleResult.evaluation_id == evaluation.id, RuleResult.rule_id == rule.id
        )
    ).one()


def test_a_grade_rule_fires_on_the_premises_that_has_it_once_grades_are_fetched(
    book: Book, person: Person
) -> None:
    from app.triage import run

    expected = {
        loc.number
        for loc in book.submission.locations
        if _grade_location(loc.street, loc.city, loc.state, loc.postal_code)["flood"]
        in ("high", "very_high")
    }
    assert expected, "the fixture has a premises graded high for flood"
    rule = _scored_rule(
        book, [{"field": "grade_flood", "is": "is_one_of", "value": ["high", "very_high"]}]
    )
    run.rerun_kept(book.db, book.submission)
    # No grade fetched: could not be evaluated, never read as "low".
    before = _result(book, rule)
    assert before.result == RuleResultKind.COULD_NOT_EVALUATE
    assert before.missing_fields == ["grade_flood"]
    # The grades topic names the premises it could not read.
    listed = next(r for r in grades.grades(book.db, book.submission).rules if r.rule_id == rule.id)
    assert listed.result == "could_not_evaluate"
    assert [p.number for p in listed.premises] == [1, 2, 3]

    # Fetching the grades runs the rules again by itself.
    grades.request(book.db, book.submission, person(RoleKey.UNDERWRITER))
    after = _result(book, rule)
    assert after.result == RuleResultKind.FIRED
    assert {s["label"] for s in after.subjects} == {f"Location {n}" for n in expected}
    # Each grade read is cited by its own record.
    cited = [f for f in after.facts_read if f["subject_type"] == "location_grade"]
    assert len(cited) == 3
    assert all(f["field"] == "grade_flood" for f in cited)
    # The grades topic names the premises it fired on, with the grade, in words by code.
    listed = next(r for r in grades.grades(book.db, book.submission).rules if r.rule_id == rule.id)
    assert listed.result == "fired" and listed.subjects == ["flood"]
    assert {p.number for p in listed.premises} == expected
    assert all(p.grades["flood"] in (Grade.HIGH, Grade.VERY_HIGH) for p in listed.premises)
    assert "flood grade is one of high or very high" in listed.words
    assert listed.version_number is not None


def test_a_completed_decision_that_read_a_grade_is_flagged_when_it_changes(
    book: Book, person: Person
) -> None:
    underwriter = person(RoleKey.UNDERWRITER)
    _scored_rule(book, [{"field": "grade_wildfire", "is": "equals", "value": "high"}])
    grades.request(book.db, book.submission, underwriter)
    assert not [
        i for i in (book.submission.attention or []) if i["code"] == "decision_may_not_hold"
    ]
    # Premises 2 moves from Denver to Fresno: its wildfire grade changes.
    denver = _location(book, 2)
    old = _grade_location(denver.street, denver.city, denver.state, denver.postal_code)
    denver.city, denver.state, denver.postal_code = "Fresno", "CA", "93701"
    new = _grade_location(denver.street, denver.city, denver.state, denver.postal_code)
    assert old["wildfire"] != new["wildfire"]
    grades.request(book.db, book.submission, underwriter)
    flagged = [i for i in book.submission.attention or [] if i["code"] == "decision_may_not_hold"]
    assert any(
        "wildfire grade of premises 2 has changed since triage" in i["message"] for i in flagged
    )
    # Nothing is reversed: the submission is still in review.
    assert book.submission.stage == Stage.IN_REVIEW


def test_a_decision_on_an_older_fetch_is_flagged_after_a_fetch_that_changed_nothing(
    book: Book, person: Person
) -> None:
    from app import decisions
    from app.enums import DecisionKind

    underwriter = person(RoleKey.UNDERWRITER)
    fetch_a = grades.request(book.db, book.submission, underwriter)
    denver = _location(book, 2)
    cited = book.db.scalars(
        select(LocationGrade).where(
            LocationGrade.result_id == fetch_a.id,
            LocationGrade.location_id == denver.id,
            LocationGrade.subject == GradeSubject.WILDFIRE,
        )
    ).one()
    # A decision that is not recorded again on a re-score rests on fetch A's grade.
    decisions.record_basis(
        book.db,
        book.submission,
        DecisionKind.HAND_OFF,
        [("location_grade", cited.id, "grade_wildfire")],
        underwriter,
    )
    grades.request(book.db, book.submission, underwriter)  # fetch B: nothing changed
    assert not [i for i in book.submission.attention or [] if "since the hand-off" in i["message"]]
    denver.city, denver.state, denver.postal_code = "Fresno", "CA", "93701"
    grades.request(book.db, book.submission, underwriter)  # fetch C: wildfire changed
    assert any(
        "wildfire grade of premises 2 has changed since the hand-off" in i["message"]
        for i in book.submission.attention or []
    )


def _with_facts(book: Book, user: User, record: Location | Building) -> None:
    """Give a row of the fixture the facts an extracted row has, so a removal tells the
    listeners its values are gone."""
    if isinstance(record, Location):
        for name in ("street", "city", "state", "postal_code"):
            facts.person_fact(
                book.db, book.submission, "location", record.id, name, getattr(record, name), user
            )
    else:
        facts.person_fact(
            book.db, book.submission, "building", record.id, "stories", record.stories or 1, user
        )
    book.db.flush()


def test_removing_a_building_flags_a_decision_that_read_its_premises_grade(
    book: Book, person: Person, heard: list[listeners.Pending]
) -> None:
    from app import decisions
    from app.enums import DecisionKind

    underwriter = person(RoleKey.UNDERWRITER)
    fetch = grades.request(book.db, book.submission, underwriter)
    denver = _location(book, 2)
    cited = book.db.scalars(
        select(LocationGrade).where(
            LocationGrade.result_id == fetch.id,
            LocationGrade.location_id == denver.id,
            LocationGrade.subject == GradeSubject.HAIL,
        )
    ).one()
    decisions.record_basis(
        book.db,
        book.submission,
        DecisionKind.HAND_OFF,
        [("location_grade", cited.id, "grade_hail")],
        underwriter,
    )
    (building,) = denver.buildings
    _with_facts(book, underwriter, building)
    heard.clear()
    _remove(book, underwriter, building, "Gone")
    _settle(book, heard)
    assert any(
        "Building 1 of premises 2 was removed since the hand-off" in i["message"]
        for i in book.submission.attention or []
    )


def test_removing_a_premises_runs_the_rules_again_and_flags_what_read_it(
    book: Book, person: Person, heard: list[listeners.Pending]
) -> None:
    from app import decisions
    from app.enums import DecisionKind

    underwriter = person(RoleKey.UNDERWRITER)
    rule = _scored_rule(
        book, [{"field": "grade_flood", "is": "is_one_of", "value": ["high", "very_high"]}]
    )
    grades.request(book.db, book.submission, underwriter)
    fired = _result(book, rule)
    assert fired.result == RuleResultKind.FIRED
    numbers = sorted(int(s["label"].split()[-1]) for s in fired.subjects)
    # A hand-off that read those grades: a decision a re-score does not record again.
    cited = [f for f in fired.facts_read if f["subject_type"] == "location_grade"]
    decisions.record_basis(
        book.db,
        book.submission,
        DecisionKind.HAND_OFF,
        [("location_grade", uuid.UUID(f["subject_id"]), f["field"]) for f in cited],
        underwriter,
    )
    for number in numbers:
        _with_facts(book, underwriter, _location(book, number))
    heard.clear()
    for number in numbers:
        _remove(book, underwriter, _location(book, number))
    _settle(book, heard)
    # The listeners ran the rules again: no premises left has the grade.
    after = _result(book, rule)
    assert after.result == RuleResultKind.DID_NOT_FIRE
    assert any(
        f"Premises {numbers[0]} (" in i["message"]
        and "was removed since the hand-off" in i["message"]
        for i in book.submission.attention or []
    )


def test_an_address_corrected_after_grading_fetches_the_grades_again(
    book: Book, person: Person
) -> None:
    grades.request(book.db, book.submission, person(RoleKey.UNDERWRITER))
    first = grades.latest(book.db, book.submission)
    denver = _location(book, 2)
    denver.latitude, denver.longitude = 39.74, -104.99
    change = FactChange(
        "location", denver.id, "street", denver.street, "41 Ridge Rd", "overridden", True
    )
    # The same address as graded: nothing to fetch.
    grades.on_facts(book.db, book.submission, [change])
    assert grades.latest(book.db, book.submission) is first
    denver.street = "41 Ridge Rd"
    grades.on_facts(book.db, book.submission, [change])
    again = grades.latest(book.db, book.submission)
    assert first is not None and again is not None and again.id != first.id
    assert again.requested_by_user_id is None  # fetched by the workbench, not a person
    # The corrected premises' position was for its old address: it is cleared.
    assert denver.latitude is None and denver.longitude is None
    # A removed premises whose address is corrected loses its position too, so the old
    # one does not come back with it.
    first_premises = _location(book, 1)
    first_premises.removed_at = datetime.now(UTC)
    first_premises.latitude, first_premises.longitude = 27.95, -82.46
    grades.on_facts(
        book.db,
        book.submission,
        [FactChange("location", first_premises.id, "city", "Tampa", "Orlando", "overridden", True)],
    )
    assert first_premises.latitude is None and first_premises.longitude is None
    first_premises.removed_at = None
    # A change to something other than the address fetches nothing.
    other = FactChange("building", denver.buildings[0].id, "stories", 1, 2, "overridden", True)
    grades.on_facts(book.db, book.submission, [other])
    assert grades.latest(book.db, book.submission) is again


# -- the routes -----------------------------------------------------------------------------


def test_a_premises_removed_through_the_shared_rows_is_listed_as_removed(
    book: Book, client: TestClient, sign_in: SignIn
) -> None:
    book.db.commit()
    headers = sign_in("priya")
    rows_url = f"/api/submissions/{book.submission.id}/rows/locations"
    added = client.post(
        rows_url,
        headers=headers,
        json={
            "values": {"street": "9 Dock St", "city": "Savannah", "state": "GA",
                       "postal_code": "31401"}
        },
    )  # fmt: skip
    assert added.status_code == 201, added.text
    location_id = added.json()["id"]
    removed = client.post(
        f"{rows_url}/{location_id}/remove", headers=headers, json={"reason": "Duplicate"}
    )
    assert removed.status_code == 200, removed.text
    # The test's session is the routes' session: read the submission afresh, as a request does.
    book.db.expire(book.submission)
    listed = client.get(
        f"/api/submissions/{book.submission.id}/property/premises", headers=headers
    ).json()
    assert (listed["total"], listed["removed"]) == (3, 1)
    gone = next(r for r in listed["rows"] if r["location_id"] == location_id)
    assert gone["removal"]["reason"] == "Duplicate"
    assert gone["removal"]["removed_by"]


def test_the_seeded_grades_hold_the_new_subjects(db: Session) -> None:
    subjects = set(db.scalars(select(LocationGrade.subject).distinct()))
    assert {GradeSubject.WILDFIRE, GradeSubject.ROBBERY, GradeSubject.ASSAULT} <= subjects
