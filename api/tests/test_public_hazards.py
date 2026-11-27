"""Hazard grades from public sources (depth contract section 16).

Every test replays answers recorded from public landmarks (`fixtures/public_hazards/`,
the White House and the Colorado State Capitol, 23 November 2026); a test fails if
anything opens a connection to one of the services' hosts.
"""

from __future__ import annotations

import json
import threading
import uuid
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import pytest
from app.config import get_settings
from app.enums import (
    Decision,
    DecisionKind,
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
from app.main import app
from app.models import (
    Building,
    Fact,
    Location,
    LocationGrade,
    OutsideDataResult,
    OutsideFinding,
    Rule,
    RuleResult,
    Submission,
    User,
)
from app.outside import location_grades, public_hazards
from app.property import grades
from app.rules.evaluate import current_evaluation
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

Person = Callable[[RoleKey], User]
SignIn = Callable[[str], dict[str, str]]

FIXTURES = Path(__file__).parent / "fixtures" / "public_hazards"
WHITE_HOUSE = ("1600 Pennsylvania Ave NW", "Washington", "DC", "20500")
CAPITOL = ("200 E Colfax Ave", "Denver", "CO", "80203")
LANDMARKS = {
    "1600 Pennsylvania Ave NW, Washington, DC 20500": "white_house",
    "200 E Colfax Ave, Denver, CO 80203": "colorado_capitol",
}


@dataclass
class Book:
    db: Session
    submission: Submission


@pytest.fixture
def book(db: Session) -> Book:
    """An in-review submission with property and three premises at invented addresses,
    one building each (as in `test_property`, smaller)."""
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
    for number, street, city, state, postal in [
        (1, "12 Harbor St", "Tampa", "FL", "33602"),
        (2, "40 Ridge Rd", "Denver", "CO", "80202"),
        (3, "7 Palm Ave", "Miami", "FL", "33101"),
    ]:
        location = Location(
            organisation_id=submission.organisation_id, submission_id=submission.id,
            number=number, street=street, city=city, state=state, postal_code=postal,
        )  # fmt: skip
        db.add(location)
        db.flush()
        db.add(
            Building(
                organisation_id=submission.organisation_id,
                location_id=location.id,
                number=1,
                building_value=Decimal(1_000_000),
            )
        )
    db.flush()
    db.expire(submission, ["locations"])
    return Book(db, submission)


def _location(book: Book, number: int) -> Location:
    return next(loc for loc in book.submission.locations if loc.number == number)


def _scored_rule(book: Book, conditions: list[dict[str, Any]]) -> Rule:
    """A rule on a location added to the appetite version the submission was scored
    under, so re-scoring under the same versions runs it (as in `test_property`)."""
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
        name=f"Grade rule {ordinal}",
        rule_set="Tests",
        applies_to=RuleSubject.LOCATION,
        conditions=conditions,
        outcome=RuleOutcome.FLAG,
        message="A premises at a grade",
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


def _recorded(landmark: str, service: str) -> dict[str, Any]:
    body: dict[str, Any] = json.loads((FIXTURES / landmark / f"{service}.json").read_text())
    return body


def _coordinates(landmark: str) -> tuple[float, float]:
    match = _recorded(landmark, "geocoder")["result"]["addressMatches"][0]
    return float(match["coordinates"]["y"]), float(match["coordinates"]["x"])


class Replay(httpx.BaseTransport):
    """Answers as the services answered the landmarks. An address that is not a landmark
    is not found. A service in `fail` answers 503; one in `empty_once` answers empty the
    first time; `ratings` overrides the Index's attributes; `unmapped` gives no flood zone."""

    def __init__(
        self,
        *,
        fail: tuple[str, ...] = (),
        empty_once: tuple[str, ...] = (),
        two_places: tuple[str, ...] = (),
        ratings: dict[str, str] | None = None,
        unmapped: bool = False,
    ) -> None:
        self.fail = fail
        self.empty_once = empty_once
        self.two_places = two_places
        self.ratings = ratings or {}
        self.unmapped = unmapped
        self.asked: Counter[str] = Counter()
        self._lock = threading.Lock()

    def _landmark_at(self, request: httpx.Request) -> str:
        params = request.url.params
        if "geometry" in params:
            lon, lat = (float(x) for x in params["geometry"].split(","))
        elif "x" in params:
            lon, lat = float(params["x"]), float(params["y"])
        else:
            lat, lon = float(params["latitude"]), float(params["longitude"])
        for landmark in LANDMARKS.values():
            at = _coordinates(landmark)
            if abs(at[0] - lat) < 1e-9 and abs(at[1] - lon) < 1e-9:
                return landmark
        raise AssertionError(f"no recorded answer at {lat}, {lon}")

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        service = public_hazards._service_of(request.url)
        assert service is not None, f"not one of the public services: {request.url}"
        with self._lock:
            self.asked[service] += 1
        # What leaves the workbench (H13): a fixed client, no contact detail.
        assert request.headers["user-agent"] == public_hazards.USER_AGENT
        if service in self.fail:
            return httpx.Response(503)
        if service in self.empty_once and self.asked[service] == 1:
            return httpx.Response(200, content=b"")
        if service == "geocoder":
            address = request.url.params["address"]
            if address in self.two_places:
                one = _recorded("white_house", "geocoder")["result"]["addressMatches"][0]
                return httpx.Response(200, json={"result": {"addressMatches": [one, one]}})
            if address not in LANDMARKS:
                return httpx.Response(200, json={"result": {"addressMatches": []}})
            return httpx.Response(200, json=_recorded(LANDMARKS[address], "geocoder"))
        body = _recorded(self._landmark_at(request), service)
        if service == "index" and self.ratings:
            body["features"][0]["attributes"].update(self.ratings)
        if service == "flood_zone" and self.unmapped:
            body["features"] = []
        return httpx.Response(200, json=body)


@pytest.fixture(autouse=True)
def no_service_is_called(monkeypatch: pytest.MonkeyPatch) -> None:
    """A test fails if it opens a connection to any of the services' hosts."""
    real = httpx.HTTPTransport.handle_request

    def guarded(self: httpx.HTTPTransport, request: httpx.Request) -> httpx.Response:
        if request.url.host in public_hazards.HOSTS:
            raise AssertionError(f"a test called a public service: {request.url.host}")
        return real(self, request)

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", guarded)


def _setting(monkeypatch: pytest.MonkeyPatch, on: bool) -> Iterator[None]:
    monkeypatch.setenv("LIVE_HAZARD_GRADES", "true" if on else "false")
    get_settings.cache_clear()
    yield
    monkeypatch.setenv("LIVE_HAZARD_GRADES", "false")  # as the suite has it (conftest)
    get_settings.cache_clear()


@pytest.fixture
def live(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    yield from _setting(monkeypatch, True)


@pytest.fixture
def off(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    yield from _setting(monkeypatch, False)


def _place(book: Book, number: int, address: tuple[str, str, str, str]) -> None:
    loc = _location(book, number)
    loc.street, loc.city, loc.state, loc.postal_code = address
    book.db.flush()


@pytest.fixture
def landmarks(book: Book) -> Book:
    """The book's premises 1 at the White House, 2 at the Colorado State Capitol; 3 keeps
    its invented address, which the geocoder does not find."""
    _place(book, 1, WHITE_HOUSE)
    _place(book, 2, CAPITOL)
    return book


def _fetch(book: Book, user: User, replay: Replay) -> OutsideDataResult:
    """What the endpoint and the background work do, on the test's session."""
    asked = grades.ask(book.db, book.submission, user)
    assert asked is not None
    answer = public_hazards.ask(location_grades.premises_to_ask(book.submission), replay)
    return grades.store(book.db, book.submission, user, answer, asked.id, datetime.now(UTC))


def _grades_of(book: Book, result: OutsideDataResult) -> dict[tuple[int, str], Grade]:
    numbers = {loc.id: loc.number for loc in book.submission.locations}
    return {
        (numbers[g.location_id], str(g.subject)): g.grade
        for g in book.db.scalars(select(LocationGrade).where(LocationGrade.result_id == result.id))
    }


# -- the mapping (H6, H7, H8) -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("rating", "grade"),
    [
        ("Very Low", Grade.VERY_LOW),
        ("Relatively Low", Grade.LOW),
        ("Relatively Moderate", Grade.MODERATE),
        ("Relatively High", Grade.HIGH),
        ("Very High", Grade.VERY_HIGH),
        ("Not Applicable", Grade.VERY_LOW),
        ("Insufficient Data", None),
        ("No Rating", None),
        # What the expected annual loss rating says where the risk rating says "No Rating".
        ("No Expected Annual Losses", None),
        ("Something a later release says", None),
        (None, None),
    ],
)
def test_each_rating_of_the_index_to_its_grade_or_unknown(
    rating: str | None, grade: Grade | None
) -> None:
    assert public_hazards.grade_of(rating) == grade


def test_each_hazard_feeds_its_grade_and_the_others_stay_in_the_answer() -> None:
    premises = public_hazards.Premises(1, *WHITE_HOUSE)
    answer = public_hazards.ask([premises], Replay())
    entry = answer["locations"][0]
    tract = _recorded("white_house", "index")["features"][0]["attributes"]
    assert answer["failed"] == []
    assert entry["matched"]["address"] == "1600 PENNSYLVANIA AVE NW, WASHINGTON, DC, 20500"
    for subject, code in public_hazards.HAZARD_CODES.items():
        # The expected annual loss rating, not the risk rating (H7).
        assert entry["grades"][str(subject)] == str(public_hazards.RATINGS[tract[f"{code}_EALR"]])
    assert public_hazards.HAZARD_CODES[GradeSubject.FLOOD] == "IFLD"
    assert set(entry["grades"]) == {str(s) for s in public_hazards.HAZARD_CODES}
    # Hurricane, strong wind and the rest feed no grade but are kept, both ratings.
    assert entry["ratings"]["HRCN"] == {"EALR": tract["HRCN_EALR"], "RISKR": tract["HRCN_RISKR"]}
    assert {"SWND", "WNTW", "DRGT", "TSUN"} <= set(entry["ratings"])
    assert entry["tract"]["tract"] == tract["TRACTFIPS"]


def test_not_applicable_is_very_low_and_does_not_apply_here() -> None:
    premises = public_hazards.Premises(2, *CAPITOL)
    entry = public_hazards.ask([premises], Replay())["locations"][0]
    assert entry["ratings"]["CFLD"]["EALR"] == "Not Applicable"
    assert entry["grades"]["storm_surge"] == "very_low"
    assert entry["does_not_apply"] == ["storm_surge"]


def test_a_hazard_the_index_does_not_rate_is_unknown_with_its_words() -> None:
    premises = public_hazards.Premises(1, *WHITE_HOUSE)
    replay = Replay(
        ratings={"WFIR_EALR": "Insufficient Data", "ERQK_EALR": "No Expected Annual Losses"}
    )
    entry = public_hazards.ask([premises], replay)["locations"][0]
    assert "wildfire" not in entry["grades"] and "earthquake" not in entry["grades"]
    assert entry["unknown"] == {
        "wildfire": "Insufficient Data",
        "earthquake": "No Expected Annual Losses",
    }


# -- finding a premises (H3, H4) ---------------------------------------------------------------


def test_a_premises_found_one_not_found_and_one_matching_two_places() -> None:
    two = public_hazards.Premises(3, "1 Main St", "Springfield", "IL", "62701")
    answer = public_hazards.ask(
        [
            public_hazards.Premises(1, *WHITE_HOUSE),
            public_hazards.Premises(2, "12 Harbor St", "Tampa", "FL", "33602"),
            two,
            public_hazards.Premises(4, "", "Tampa", "FL", "33602"),
        ],
        Replay(two_places=(two.one_line(),)),
    )
    found, missing, both, incomplete = answer["locations"]
    assert public_hazards.found(found) and found["grades"]
    assert missing["not_graded"] == "address not found" and not missing["grades"]
    assert both["not_graded"] == "address matched more than one place" and not both["grades"]
    assert incomplete["not_graded"] == "address incomplete"
    # Neither is a failure, and nothing more was asked about those not found.
    assert answer["failed"] == []
    assert "matched" not in missing and "findings" not in missing


def test_with_premises_found_the_answer_is_the_public_sources_not_synthetic(
    landmarks: Book, person: Person, live: None
) -> None:
    result = _fetch(landmarks, person(RoleKey.UNDERWRITER), Replay())
    assert result.connector == "public-hazards" and result.synthetic is False
    assert result.status == OutsideStatus.RETURNED
    graded = _grades_of(landmarks, result)
    assert {n for n, _ in graded} == {1, 2}  # 3 was not found: no grade
    # No crime grade: no public source gives one (H9).
    assert not any(subject in {str(c) for c in location_grades.CRIMES} for _, subject in graded)
    topic = grades.grades(landmarks.db, landmarks.submission)
    assert topic.public and not topic.synthetic and topic.source_name == "public-hazards"
    one, two, three = topic.by_premises
    assert one.matched_address == "1600 PENNSYLVANIA AVE NW, WASHINGTON, DC, 20500"
    assert two.does_not_apply == [GradeSubject.STORM_SURGE]
    assert three.not_graded_reason == "address not found" and three.matched_address is None
    surge = next(c for c in topic.cards if c.subject == GradeSubject.STORM_SURGE)
    assert surge.does_not_apply_premises == [2]
    burglary = next(c for c in topic.cards if c.subject == GradeSubject.BURGLARY)
    assert burglary.highest is None and burglary.not_graded == 3


def test_with_no_premises_found_the_stand_in_answers_labelled_synthetic(
    book: Book, person: Person, live: None
) -> None:
    replay = Replay()
    result = _fetch(book, person(RoleKey.UNDERWRITER), replay)
    assert replay.asked == Counter({"geocoder": 3})  # nothing else was asked
    assert result.connector == "location-grades-stand-in" and result.synthetic
    assert result.payload is not None and result.payload["note"] == location_grades.NO_ADDRESS_FOUND
    assert len(_grades_of(book, result)) == 3 * len(
        location_grades.HAZARDS + location_grades.CRIMES
    )
    topic = grades.grades(book.db, book.submission)
    assert topic.synthetic and not topic.public and topic.note == location_grades.NO_ADDRESS_FOUND
    # The request is settled: it names the answer, and the topic waits no more.
    assert result.payload["asked"] and not topic.working


def test_with_the_setting_off_no_request_is_built(
    landmarks: Book, client: TestClient, sign_in: SignIn, monkeypatch: pytest.MonkeyPatch, off: None
) -> None:
    built: list[httpx.Request] = []

    class Refuse(httpx.BaseTransport):
        def handle_request(self, request: httpx.Request) -> httpx.Response:
            built.append(request)
            raise AssertionError("the setting is off")

    monkeypatch.setattr(public_hazards, "TRANSPORT", Refuse())
    assert not location_grades.live()
    response = client.post(
        f"/api/submissions/{landmarks.submission.id}/property/grades", headers=sign_in("priya")
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["synthetic"] and not body["public"] and not body["working"]
    assert body["source_name"] == "location-grades-stand-in"
    assert built == []


# -- failure (H11) ----------------------------------------------------------------------------


def test_an_empty_answer_is_asked_again_once() -> None:
    replay = Replay(empty_once=("elevation", "geocoder"))
    entry = public_hazards.ask([public_hazards.Premises(1, *WHITE_HOUSE)], replay)["locations"][0]
    assert replay.asked["elevation"] == 2 and replay.asked["geocoder"] == 2
    assert entry["findings"]["elevation"]["value"] > 0
    assert "findings_failed" not in entry


@pytest.mark.parametrize("service", ["geocoder", "index"])
def test_the_geocoder_or_the_index_failing_stores_failed_and_the_topic_reads_the_last_answer(
    landmarks: Book, person: Person, live: None, service: str
) -> None:
    underwriter = person(RoleKey.UNDERWRITER)
    first = grades.request(landmarks.db, landmarks.submission, underwriter)  # the stand-in
    replay = Replay(fail=(service,))
    failed = _fetch(landmarks, underwriter, replay)
    # Each asked twice: the geocoder for all three premises, the Index for the two found.
    assert replay.asked[service] == 2 * (3 if service == "geocoder" else 2)
    assert failed.status == OutsideStatus.FAILED and not failed.synthetic
    assert _grades_of(landmarks, failed) == {}
    assert not landmarks.db.scalars(
        select(OutsideFinding).where(OutsideFinding.result_id == failed.id)
    ).all()
    # The topic, the rules and every figure read the last answer that returned.
    assert grades.latest(landmarks.db, landmarks.submission) == first
    topic = grades.grades(landmarks.db, landmarks.submission)
    assert topic.synthetic and topic.source_name == "location-grades-stand-in"
    assert topic.last_failed is not None
    assert topic.last_failed.services == [public_hazards.SERVICES[service]]
    assert topic.last_failed.at == failed.requested_at
    assert not topic.working


def test_a_findings_service_failing_leaves_the_grades_and_names_the_service(
    landmarks: Book, person: Person, live: None
) -> None:
    result = _fetch(landmarks, person(RoleKey.UNDERWRITER), Replay(fail=("seismic_design",)))
    assert result.status == OutsideStatus.RETURNED
    assert _grades_of(landmarks, result)
    one = grades.grades(landmarks.db, landmarks.submission).by_premises[0]
    assert [f.kind for f in one.findings] == ["flood_zone", "elevation"]
    assert one.findings_failed == [public_hazards.SERVICES["seismic_design"]]


# -- the findings (H10) ------------------------------------------------------------------------


def test_the_three_findings_are_worded_by_code_under_their_premises(
    landmarks: Book, person: Person, live: None
) -> None:
    result = _fetch(landmarks, person(RoleKey.UNDERWRITER), Replay())
    found = landmarks.db.scalars(
        select(OutsideFinding).where(OutsideFinding.result_id == result.id)
    ).all()
    assert Counter(f.kind for f in found) == Counter(
        {"flood_zone": 2, "elevation": 2, "seismic_design": 2}
    )
    white_house = {f.kind: f for f in found if f.details["premises"] == 1}
    assert white_house["flood_zone"].summary == (
        "Flood zone X (area of minimal flood hazard), not a special flood hazard area"
    )
    assert white_house["elevation"].summary == "Ground elevation 51.6 ft"
    assert white_house["seismic_design"].summary == (
        "Seismic design values SDS 0.13, SD1 0.059, seismic design category A"
        " (risk category II, default site class)"
    )
    # The values as received, and the matched address.
    assert white_house["flood_zone"].details["FLD_ZONE"] == "X"
    assert white_house["seismic_design"].details["sds"] == 0.13
    assert all(
        f.matched_name == "1600 PENNSYLVANIA AVE NW, WASHINGTON, DC, 20500"
        for f in white_house.values()
    )


def test_a_point_with_no_flood_zone_says_no_flood_zone_mapped_here() -> None:
    entry = public_hazards.ask([public_hazards.Premises(1, *WHITE_HOUSE)], Replay(unmapped=True))[
        "locations"
    ][0]
    values = entry["findings"]["flood_zone"]
    assert values == {"mapped": False}
    assert public_hazards.finding_words("flood_zone", values) == "No flood zone mapped here"


# -- rules and decisions -----------------------------------------------------------------------


def test_a_rule_on_a_grade_fires_on_real_grades_and_names_the_premises(
    landmarks: Book, person: Person, live: None
) -> None:
    flood = _scored_rule(
        landmarks, [{"field": "grade_flood", "is": "equals", "value": "very_high"}]
    )
    burglary = _scored_rule(
        landmarks, [{"field": "grade_burglary", "is": "equals", "value": "high"}]
    )
    _fetch(landmarks, person(RoleKey.UNDERWRITER), Replay())
    fired = _result(landmarks, flood)
    # The White House's tract: inland flooding "Very High".
    assert fired.result == RuleResultKind.FIRED
    assert {s["label"] for s in fired.subjects} == {"Location 1"}
    # No public source grades crime: could not be evaluated, never read as low.
    assert _result(landmarks, burglary).result == RuleResultKind.COULD_NOT_EVALUATE
    listed = {r.rule_id: r for r in grades.grades(landmarks.db, landmarks.submission).rules}
    assert [p.number for p in listed[flood.id].premises] == [1]
    assert listed[burglary.id].result == "could_not_evaluate"
    assert [p.number for p in listed[burglary.id].premises] == [1, 2, 3]


def test_a_grade_changed_by_the_public_sources_flags_a_completed_decision(
    landmarks: Book, person: Person, live: None
) -> None:
    from app import decisions

    underwriter = person(RoleKey.UNDERWRITER)
    stand_in = grades.request(landmarks.db, landmarks.submission, underwriter)
    cited = landmarks.db.scalars(
        select(LocationGrade).where(
            LocationGrade.result_id == stand_in.id,
            LocationGrade.location_id == _location(landmarks, 1).id,
            LocationGrade.subject == GradeSubject.BURGLARY,
        )
    ).one()
    decisions.record_basis(
        landmarks.db,
        landmarks.submission,
        DecisionKind.HAND_OFF,
        [("location_grade", cited.id, "grade_burglary")],
        underwriter,
    )
    _fetch(landmarks, underwriter, Replay())
    assert any(
        "burglary grade of premises 1 has changed since the hand-off" in i["message"]
        for i in landmarks.submission.attention or []
    )


def test_nothing_is_written_to_facts_or_to_the_coordinates(
    landmarks: Book, person: Person, live: None
) -> None:
    db = landmarks.db
    facts_before = db.scalar(select(func.count()).select_from(Fact))
    _fetch(landmarks, person(RoleKey.UNDERWRITER), Replay())
    assert db.scalar(select(func.count()).select_from(Fact)) == facts_before
    for loc in landmarks.submission.locations:
        assert loc.latitude is None and loc.longitude is None


# -- in the background (H12) -------------------------------------------------------------------


class Scheduled:
    """Keeps what the endpoint scheduled, to run it on the test's session when asked."""

    def __init__(self) -> None:
        self.calls: list[tuple[uuid.UUID, uuid.UUID, uuid.UUID]] = []

    def fetch(self, submission_id: uuid.UUID, user_id: uuid.UUID, asked_id: uuid.UUID) -> None:
        self.calls.append((submission_id, user_id, asked_id))


@pytest.fixture
def scheduled(client: TestClient) -> Iterator[Scheduled]:
    kept = Scheduled()
    app.dependency_overrides[grades.get_scheduler] = lambda: kept
    yield kept


def test_the_endpoint_commits_schedules_and_shows_working_until_the_answer_is_stored(
    landmarks: Book, client: TestClient, sign_in: SignIn, scheduled: Scheduled, live: None
) -> None:
    url = f"/api/submissions/{landmarks.submission.id}/property/grades"
    headers = sign_in("priya")
    body = client.post(url, headers=headers).json()
    assert body["working"] and body["source_name"] == "public-hazards" and not body["synthetic"]
    assert len(scheduled.calls) == 1
    # Asking again while it runs starts nothing more (safe to ask again).
    assert client.post(url, headers=headers).json()["working"]
    assert len(scheduled.calls) == 1
    _, user_id, asked_id = scheduled.calls[0]
    db = landmarks.db
    answer = public_hazards.ask(location_grades.premises_to_ask(landmarks.submission), Replay())
    grades.store(
        db, landmarks.submission, db.get(User, user_id), answer, asked_id, datetime.now(UTC)
    )
    body = client.get(url, headers=headers).json()
    assert not body["working"] and body["public"]
    assert body["by_premises"][0]["matched_address"].startswith("1600 PENNSYLVANIA")
    assert [f["kind"] for f in body["by_premises"][0]["findings"]] == [
        "flood_zone",
        "elevation",
        "seismic_design",
    ]
    # Asked again once answered: a second request is scheduled.
    assert client.post(url, headers=headers).json()["working"]
    assert len(scheduled.calls) == 2


def test_an_address_corrected_with_the_setting_on_waits_for_a_person_to_refresh(
    landmarks: Book, person: Person, live: None
) -> None:
    from app.decisions import FactChange

    underwriter = person(RoleKey.UNDERWRITER)
    _fetch(landmarks, underwriter, Replay())
    fetches = landmarks.db.scalar(
        select(func.count())
        .select_from(OutsideDataResult)
        .where(
            OutsideDataResult.submission_id == landmarks.submission.id,
            OutsideDataResult.source == OutsideSource.LOCATION_GRADES,
        )
    )
    loc = _location(landmarks, 1)
    loc.street = "1650 Pennsylvania Ave NW"
    grades.on_facts(
        landmarks.db,
        landmarks.submission,
        [FactChange("location", loc.id, "street", WHITE_HOUSE[0], loc.street, "confirmed", True)],
    )
    after = landmarks.db.scalar(
        select(func.count())
        .select_from(OutsideDataResult)
        .where(
            OutsideDataResult.submission_id == landmarks.submission.id,
            OutsideDataResult.source == OutsideSource.LOCATION_GRADES,
        )
    )
    assert after == fetches  # no service asked inside a change of value
    one = grades.grades(landmarks.db, landmarks.submission).by_premises[0]
    assert one.address_changed


# -- what goes wrong, and is named (H11, H12, H13) ---------------------------------------------


class _Bad(httpx.BaseTransport):
    """The geocoder answers as for the White House; the Index answers `bad` every time."""

    def __init__(self, bad: Callable[[httpx.Request], httpx.Response]) -> None:
        self.bad = bad
        self.index = 0

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        if public_hazards._service_of(request.url) == "geocoder":
            return httpx.Response(200, json=_recorded("white_house", "geocoder"))
        self.index += 1
        return self.bad(request)


def _raise(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("slow", request=request)


@pytest.mark.parametrize(
    ("bad", "reason"),
    [
        (lambda r: httpx.Response(200, json={"error": {"message": "Invalid query"}}), "error"),
        (lambda r: httpx.Response(200, content=b"<html>busy</html>"), "other than JSON"),
        (lambda r: httpx.Response(200, json=[1, 2]), "other than an object"),
        (lambda r: httpx.Response(502), "status 502"),
        (_raise, "did not answer"),
    ],
)
def test_a_bad_answer_from_the_index_is_asked_again_then_fails_the_answer(
    bad: Callable[[httpx.Request], httpx.Response], reason: str
) -> None:
    transport = _Bad(bad)
    answer = public_hazards.ask([public_hazards.Premises(1, *WHITE_HOUSE)], transport)
    assert transport.index == 2  # once more, then failed
    assert len(answer["failed"]) == 1
    assert answer["failed"][0]["service"] == "index" and reason in answer["failed"][0]["reason"]
    assert answer["locations"][0]["grades"] == {}


def test_a_redirect_to_another_host_is_refused() -> None:
    """Only the five services are asked (H13), a redirect included."""

    class Away(Replay):
        def handle_request(self, request: httpx.Request) -> httpx.Response:
            if request.url.host == httpx.URL(public_hazards.ELEVATION).host:
                return httpx.Response(301, headers={"Location": "https://elsewhere.example/x"})
            if request.url.host == "elsewhere.example":
                raise AssertionError("the redirect was followed")
            return super().handle_request(request)

    entry = public_hazards.ask([public_hazards.Premises(1, *WHITE_HOUSE)], Away())["locations"][0]
    assert entry["grades"]
    assert [f["service"] for f in entry["findings_failed"]] == ["elevation"]
    assert "elevation" not in entry["findings"]


def test_nothing_is_asked_past_the_time_limit() -> None:
    replay = Replay()
    answer = public_hazards.ask(
        [public_hazards.Premises(1, *WHITE_HOUSE)], replay, deadline_seconds=-1
    )
    assert replay.asked == Counter()
    assert answer["failed"] == [
        {"premises": 1, "service": "geocoder", "reason": public_hazards.TIME_LIMIT}
    ]


@pytest.mark.parametrize(
    ("kind", "values", "words"),
    [
        ("flood_zone", {"mapped": False}, "No flood zone mapped here"),
        (
            "flood_zone",
            {"mapped": True, "FLD_ZONE": "AE", "SFHA_TF": "T", "STATIC_BFE": 12.0},
            "Flood zone AE, a special flood hazard area, base flood elevation 12 ft",
        ),
        (
            "flood_zone",
            {"mapped": True, "FLD_ZONE": "X", "SFHA_TF": "F", "STATIC_BFE": -9999.0},
            "Flood zone X, not a special flood hazard area",
        ),
        (
            "flood_zone",
            {"mapped": True, "FLD_ZONE": "AREA NOT INCLUDED"},
            "Flood map: area not included",
        ),
        ("elevation", {"value": -1000000}, "No ground elevation at this point"),
        ("elevation", {"value": -3.04}, "Ground elevation -3.0 ft"),
        ("elevation", {"value": None}, "No ground elevation at this point"),
        (
            "seismic_design",
            {"sds": None, "sd1": 0.1},
            "Seismic design values SDS unknown, SD1 0.1 (risk category II, default site class)",
        ),
    ],
)
def test_each_finding_is_worded_from_its_values(
    kind: str, values: dict[str, Any], words: str
) -> None:
    assert public_hazards.finding_words(kind, values) == words


class _Shared:
    """`get_sessionmaker()()` as the background work opens it, on the test's session; a
    failure inside the block is rolled back, as closing a real session would."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def __call__(self) -> _Shared:
        return self

    def __enter__(self) -> Session:
        return self.db

    def __exit__(self, kind: object, *_: object) -> None:
        if kind is not None:
            self.db.rollback()


def _asked_and_committed(book: Book, user: User) -> uuid.UUID:
    asked = grades.ask(book.db, book.submission, user)
    assert asked is not None
    book.db.commit()  # as the endpoint does before it schedules
    return asked.id


def test_the_background_fetch_stores_the_answer_and_settles_the_request(
    landmarks: Book, person: Person, live: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = person(RoleKey.UNDERWRITER)
    monkeypatch.setattr(grades, "get_sessionmaker", lambda: _Shared(landmarks.db))
    asked = _asked_and_committed(landmarks, user)
    assert grades.working(landmarks.db, landmarks.submission) is not None
    grades.fetch_in_new_session(landmarks.submission.id, user.id, asked, Replay())
    topic = grades.grades(landmarks.db, landmarks.submission)
    assert topic.public and not topic.working and topic.last_failed is None


def test_a_fetch_that_stops_unexpectedly_is_stored_as_failed_and_named(
    landmarks: Book, person: Person, live: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = person(RoleKey.UNDERWRITER)
    stand_in = grades.request(landmarks.db, landmarks.submission, user)
    monkeypatch.setattr(grades, "get_sessionmaker", lambda: _Shared(landmarks.db))
    asked = _asked_and_committed(landmarks, user)

    def broken(*_: object, **__: object) -> dict[str, Any]:
        raise RuntimeError("a bug")

    monkeypatch.setattr(public_hazards, "ask", broken)
    grades.fetch_in_new_session(landmarks.submission.id, user.id, asked)
    topic = grades.grades(landmarks.db, landmarks.submission)
    assert not topic.working
    assert topic.last_failed is not None and topic.last_failed.services == ["the public sources"]
    assert grades.latest(landmarks.db, landmarks.submission) == stand_in


def test_an_answer_that_cannot_be_stored_is_stored_as_failed_and_named(
    landmarks: Book, person: Person, live: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = person(RoleKey.UNDERWRITER)
    monkeypatch.setattr(grades, "get_sessionmaker", lambda: _Shared(landmarks.db))
    asked = _asked_and_committed(landmarks, user)
    real = grades.store
    calls: list[str] = []

    def store_once_broken(*args: Any, **kwargs: Any) -> OutsideDataResult:
        calls.append("store")
        if len(calls) == 1:
            real(*args, **kwargs)  # written, then the work fails before the commit
            raise RuntimeError("the rules could not run")
        return real(*args, **kwargs)

    monkeypatch.setattr(grades, "store", store_once_broken)
    grades.fetch_in_new_session(landmarks.submission.id, user.id, asked, Replay())
    topic = grades.grades(landmarks.db, landmarks.submission)
    assert not topic.working and topic.last_failed is not None
    # Nothing of the answer that could not be stored was kept: no grade, no finding.
    assert topic.fetched_at is None and topic.cards == []
    assert not landmarks.db.scalars(
        select(OutsideFinding)
        .join(OutsideDataResult, OutsideDataResult.id == OutsideFinding.result_id)
        .where(
            OutsideDataResult.submission_id == landmarks.submission.id,
            OutsideDataResult.source == OutsideSource.LOCATION_GRADES,
        )
    ).all()


def test_a_request_no_answer_settled_stops_working_after_the_window(
    landmarks: Book, person: Person, live: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = person(RoleKey.UNDERWRITER)
    first = grades.ask(landmarks.db, landmarks.submission, user)
    assert first is not None and grades.ask(landmarks.db, landmarks.submission, user) is None
    # A restart lost the work: past the window the topic stops waiting and asks again.
    monkeypatch.setattr(grades, "WORKING_FOR", timedelta(0))
    assert grades.working(landmarks.db, landmarks.submission) is None
    again = grades.ask(landmarks.db, landmarks.submission, user)
    assert again is not None and again.id != first.id


def test_an_address_corrected_under_the_stand_in_is_graded_again_with_the_setting_on(
    landmarks: Book, person: Person, live: None
) -> None:
    from app.decisions import FactChange

    first = grades.request(landmarks.db, landmarks.submission, person(RoleKey.UNDERWRITER))
    loc = _location(landmarks, 3)
    old, loc.street = loc.street, "9 Palm Ave"
    grades.on_facts(
        landmarks.db,
        landmarks.submission,
        [FactChange("location", loc.id, "street", old, loc.street, "confirmed", True)],
    )
    again = grades.latest(landmarks.db, landmarks.submission)
    assert again is not None and again.id != first.id and again.synthetic


def test_an_answer_without_what_was_asked_for_is_asked_again() -> None:
    class HalfEmpty(Replay):
        def handle_request(self, request: httpx.Request) -> httpx.Response:
            service = public_hazards._service_of(request.url)
            if service == "seismic_design" and self.asked[service] == 0:
                self.asked[service] += 1
                return httpx.Response(200, json={"request": {}})
            return super().handle_request(request)

    replay = HalfEmpty()
    entry = public_hazards.ask([public_hazards.Premises(1, *WHITE_HOUSE)], replay)["locations"][0]
    assert replay.asked["seismic_design"] == 2
    assert entry["findings"]["seismic_design"]["sds"] == 0.13


def test_premises_changed_while_they_were_asked_store_a_failed_try(
    landmarks: Book, person: Person, live: None
) -> None:
    user = person(RoleKey.UNDERWRITER)
    asked = grades.ask(landmarks.db, landmarks.submission, user)
    assert asked is not None
    answer = public_hazards.ask(location_grades.premises_to_ask(landmarks.submission), Replay())
    # A person corrects premises 3 while the services are being asked.
    _place(landmarks, 3, ("1 Other St", "Tampa", "FL", "33602"))
    result = grades.store(
        landmarks.db, landmarks.submission, user, answer, asked.id, datetime.now(UTC)
    )
    assert result.status == OutsideStatus.FAILED and _grades_of(landmarks, result) == {}
    topic = grades.grades(landmarks.db, landmarks.submission)
    assert not topic.working and topic.last_failed is not None


# -- the findings in the playbook reading, and hiding one -----


def test_the_playbook_reading_takes_only_the_last_answers_hazard_findings(
    landmarks: Book, person: Person, live: None
) -> None:
    from app.guide import spotting

    user = person(RoleKey.UNDERWRITER)
    first = _fetch(landmarks, user, Replay())
    second = _fetch(landmarks, user, Replay())
    hazard = [
        f
        for f in spotting.findings(landmarks.db, landmarks.submission)
        if f.kind in public_hazards.FINDING_KINDS
    ]
    # Two premises found, three findings each: the second fetch's only, never both.
    assert len(hazard) == 6 and {f.result_id for f in hazard} == {second.id}
    assert first.id != second.id
    # A failed try changes nothing: the last answer that returned is still read.
    _fetch(landmarks, user, Replay(fail=("index",)))
    assert {
        f.result_id
        for f in spotting.findings(landmarks.db, landmarks.submission)
        if f.kind in public_hazards.FINDING_KINDS
    } == {second.id}


def test_a_hazard_finding_hidden_with_a_reason_is_shown_hidden_and_left_out_of_the_reading(
    landmarks: Book, client: TestClient, sign_in: SignIn, person: Person, live: None
) -> None:
    from app.guide import spotting

    _fetch(landmarks, person(RoleKey.UNDERWRITER), Replay())
    one = grades.grades(landmarks.db, landmarks.submission).by_premises[0]
    flood = next(f for f in one.findings if f.kind == "flood_zone")
    sid = landmarks.submission.id
    hidden = client.post(
        f"/api/submissions/{sid}/outside/findings/{flood.id}/hide",
        headers=sign_in("priya"),
        json={"hidden": True, "reason": "The point fell on the street, not the building"},
    )
    assert hidden.status_code == 200, hidden.text
    shown = grades.grades(landmarks.db, landmarks.submission).by_premises[0]
    again = next(f for f in shown.findings if f.id == flood.id)
    assert again.hidden and again.hidden_reason == "The point fell on the street, not the building"
    assert again.hidden_by == "Priya Venkataraman"
    assert flood.id not in {f.id for f in spotting.findings(landmarks.db, landmarks.submission)}


# -- on a boundary, the more severe is read ----------------------


class Boundary(Replay):
    """The White House's answers, with a second tract (its ratings overridden) and the
    flood zones given."""

    def __init__(
        self, second: dict[str, str] | None = None, zones: list[dict[str, Any]] | None = None
    ):
        super().__init__()
        self.second = second
        self.zones = zones

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        response = super().handle_request(request)
        service = public_hazards._service_of(request.url)
        body = response.json() if response.status_code == 200 else None
        if service == "index" and self.second is not None and body:
            first = body["features"][0]["attributes"]
            other = {**first, "TRACTFIPS": "11001000100", **self.second}
            body["features"] = [{"attributes": first}, {"attributes": other}]
            return httpx.Response(200, json=body)
        if service == "flood_zone" and self.zones is not None and body:
            body["features"] = [{"attributes": z} for z in self.zones]
            return httpx.Response(200, json=body)
        return response


def test_on_a_tract_boundary_each_hazards_higher_grade_is_read() -> None:
    tract = _recorded("white_house", "index")["features"][0]["attributes"]
    assert tract["WFIR_EALR"] == "Very Low" and tract["TRND_EALR"] == "Relatively Moderate"
    second = {
        "WFIR_EALR": "Relatively High",  # higher than the first tract's: read
        "TRND_EALR": "Very Low",  # lower: the first tract's is read
        "HAIL_EALR": "Insufficient Data",  # unknown in one tract: unknown
        "CFLD_EALR": "Not Applicable",  # applies in the first: no "does not apply"
    }
    entry = public_hazards.ask([public_hazards.Premises(1, *WHITE_HOUSE)], Boundary(second=second))[
        "locations"
    ][0]
    assert entry["grades"]["wildfire"] == "high"
    assert entry["grades"]["tornado"] == "moderate"
    assert "hail" not in entry["grades"]
    assert entry["unknown"]["hail"] == "Insufficient Data, in one of the tracts here"
    assert entry["grades"]["storm_surge"] == "high" and entry["does_not_apply"] == []
    assert [t["tract"] for t in entry["tracts_here"]] == [tract["TRACTFIPS"], "11001000100"]


def test_where_flood_zones_meet_the_more_severe_is_read_and_both_are_named() -> None:
    zones: list[dict[str, Any]] = [
        {"FLD_ZONE": "X", "ZONE_SUBTY": "AREA OF MINIMAL FLOOD HAZARD", "SFHA_TF": "F"},
        {"FLD_ZONE": "AE", "ZONE_SUBTY": None, "SFHA_TF": "T", "STATIC_BFE": 14.0},
    ]
    entry = public_hazards.ask([public_hazards.Premises(1, *WHITE_HOUSE)], Boundary(zones=zones))[
        "locations"
    ][0]
    flood = entry["findings"]["flood_zone"]
    assert flood["FLD_ZONE"] == "AE" and flood["zones_here"] == ["AE", "X"]
    assert public_hazards.finding_words("flood_zone", flood) == (
        "Flood zone AE, a special flood hazard area, base flood elevation 14 ft;"
        " zones AE and X meet here, the more severe is read"
    )


def test_the_topic_says_a_premises_is_on_a_tract_boundary(
    landmarks: Book, person: Person, live: None
) -> None:
    asked = grades.ask(landmarks.db, landmarks.submission, person(RoleKey.UNDERWRITER))
    assert asked is not None
    answer = public_hazards.ask(
        location_grades.premises_to_ask(landmarks.submission),
        Boundary(second={"WFIR_EALR": "Very High"}),
    )
    grades.store(
        landmarks.db,
        landmarks.submission,
        person(RoleKey.UNDERWRITER),
        answer,
        asked.id,
        datetime.now(UTC),
    )
    one = grades.grades(landmarks.db, landmarks.submission).by_premises[0]
    assert len(one.tracts_here) == 2 and one.grades[GradeSubject.WILDFIRE] == Grade.VERY_HIGH
