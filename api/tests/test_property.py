"""Property (`m2i-property`): insured values under decision P31, the distributions, the
premises schedule and its filters, and the hazard and crime grades with their stand-in."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal

import pytest
from app.enums import (
    ConstructionType,
    Grade,
    Line,
    OutsideSource,
    RoleKey,
    Stage,
)
from app.models import (
    ActivityEvent,
    Building,
    Location,
    LocationGrade,
    OutsideDataResult,
    Submission,
    User,
)
from app.outside import sources
from app.outside.location_grades import CRIMES, HAZARDS, SOURCE, _grade_location
from app.property import grades
from app.property.premises import Filters, premises
from app.property.values import construction, insured_values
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
        .where(Submission.stage == Stage.IN_REVIEW)
        .order_by(Submission.reference)
        .limit(1)
    ).one()
    submission.lines = sorted({*submission.lines, Line.PROPERTY})
    for location in list(submission.locations):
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
    every = premises(s, Filters())
    assert [r.number for r in every.rows] == [1, 2, 3]
    assert every.states == ["CO", "FL"] and every.cities == ["Denver", "Miami", "Tampa"]
    assert [r.sprinklered for r in every.rows] == ["yes", "no", "unknown"]

    assert [r.number for r in premises(s, Filters(state="fl")).rows] == [1, 3]
    assert [r.number for r in premises(s, Filters(city="Denver")).rows] == [2]
    assert [r.number for r in premises(s, Filters(sprinklered="unknown")).rows] == [3]
    # A value range leaves out the premises whose total is unknown, and counts it.
    ranged = premises(s, Filters(value_min=Decimal(400_000)))
    assert [r.number for r in ranged.rows] == [2, 3]
    assert ranged.unknown_value_left_out == 1 and ranged.matched == 2 and ranged.total == 3
    assert [r.number for r in premises(s, Filters(value_max=Decimal(600_000))).rows] == [3]


def test_premises_sort_puts_unknown_last_and_pages(book: Book) -> None:
    s = book.submission
    down = premises(s, Filters(), sort="total", descending=True)
    assert [r.number for r in down.rows] == [2, 3, 1]
    up = premises(s, Filters(), sort="total")
    assert [r.number for r in up.rows] == [3, 2, 1]
    paged = premises(s, Filters(), page=2, page_size=2)
    assert [r.number for r in paged.rows] == [3] and paged.matched == 3
    first = premises(s, Filters()).rows[0]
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
    assert len(stored) == 2 * 3 * 9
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
    assert len(out.cards) == 9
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
    assert len(fetched.json()["cards"]) == 9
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
    third = premises(book.submission, Filters(state="FL")).rows[-1]
    assert third.number == 3
    assert (third.total.value, third.total.at_least, third.total.given) == (None, Decimal(0), 1)
    building.building_value = building.contents_value = None
    book.db.flush()
    third = premises(book.submission, Filters(state="FL")).rows[-1]
    assert (third.total.value, third.total.given) == (None, 0)


def test_stories_not_given_are_counted(book: Book) -> None:
    first = premises(book.submission, Filters()).rows[0]
    assert (first.stories.low, first.stories.high, first.stories.unknown) == (1, 2, 0)
    third = next(r for r in premises(book.submission, Filters()).rows if r.number == 3)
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


def test_a_submission_without_a_property_line_cannot_fetch_grades(
    book: Book, client: TestClient, sign_in: SignIn
) -> None:
    book.submission.lines = [line for line in book.submission.lines if line != Line.PROPERTY]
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
