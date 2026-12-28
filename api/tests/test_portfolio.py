"""The portfolio: the flow, the mix, exposures, team and producer rates,
targets, premiums, and every count opening exactly its submissions in the work queue."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from app.enums import (
    Line,
    OutcomeKind,
    OutcomeSource,
    RoleKey,
    Stage,
    TargetDimension,
    TargetMeasure,
)
from app.models import (
    ActivityEvent,
    Broker,
    Building,
    Insured,
    Location,
    Outcome,
    PortfolioTarget,
    Producer,
    Submission,
    User,
    VehicleGroup,
)
from app.portfolio import views
from app.portfolio.filters import PortfolioFilters
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

SignIn = Callable[[str], dict[str, str]]
TODAY = date.today()


class Book:
    """A small constructed book under a broker of its own, so its counts are exact."""

    def __init__(self, db: Session, person: Callable[[RoleKey], User]) -> None:
        self.db = db
        self.org = person(RoleKey.UNDERWRITER).organisation_id
        self.broker = Broker(
            organisation_id=self.org,
            name=f"Constructed Brokers {uuid.uuid4().hex[:6]}",
            appointed=True,
            street="1 Test Way",
            city="Testville",
            state="TX",
            postal_code="75001",
        )
        db.add(self.broker)
        db.flush()
        self.producers = [
            Producer(
                organisation_id=self.org,
                broker_id=self.broker.id,
                name=name,
                email=f"{name.lower()}@constructed.example",
            )
            for name in ("Ada", "Bram")
        ]
        db.add_all(self.producers)
        db.flush()
        # A SIC code the seeded appetite guide maps, read from the seeded book.
        self.sic = db.scalar(
            select(Insured.sic_code)
            .join(Submission, Submission.insured_id == Insured.id)
            .where(Submission.reference.like("SUB-%"), Insured.sic_code.is_not(None))
            .order_by(Submission.reference)
            .limit(1)
        )
        self.count = 0

    @property
    def filters(self) -> PortfolioFilters:
        return PortfolioFilters(broker_id=self.broker.id)

    def add(
        self,
        *,
        lines: tuple[Line, ...] = (Line.GENERAL_LIABILITY,),
        states: dict[Line, str] | None = None,
        stage: Stage = Stage.TRIAGED,
        outcomes: tuple[OutcomeKind, ...] = (),
        premium: Decimal | None = None,
        producer: int = 0,
        underwriter: User | None = None,
        sic: str | bool | None = True,
        revenue: Decimal | None = Decimal("1000000"),
        effective: date | None = TODAY,
        logged: tuple[Stage, ...] = (),
    ) -> Submission:
        self.count += 1
        insured = Insured(
            organisation_id=self.org,
            legal_name=f"Constructed Insured {uuid.uuid4().hex[:8]}",
            sic_code=self.sic if sic is True else (sic or None),
            annual_revenue=revenue,
        )
        self.db.add(insured)
        self.db.flush()
        states = states if states is not None else dict.fromkeys(lines, "TX")
        submission = Submission(
            organisation_id=self.org,
            reference=f"PF-{uuid.uuid4().hex[:10]}",
            insured_id=insured.id,
            broker_id=self.broker.id,
            producer_id=self.producers[producer].id,
            lines=[line.value for line in lines],
            effective_date=effective,
            stage=stage,
            requested_coverage={
                line.value: ({"governing_state": states[line]} if line in states else {})
                for line in lines
            },
            assigned_underwriter_id=underwriter.id if underwriter else None,
        )
        self.db.add(submission)
        self.db.flush()
        for kind in outcomes:
            self.db.add(
                Outcome(
                    organisation_id=self.org,
                    submission_id=submission.id,
                    kind=kind,
                    occurred_on=TODAY,
                    source=OutcomeSource.IMPORT,
                    premium=premium if kind == OutcomeKind.BOUND else None,
                )
            )
        for to in logged:
            self.db.add(
                ActivityEvent(
                    organisation_id=self.org,
                    action="submission.stage_changed",
                    subject_type="submission",
                    subject_id=submission.id,
                    submission_id=submission.id,
                    summary="moved",
                    actor_type="system",
                    actor_label="test",
                    details={"to_stage": to.value},
                )
            )
        self.db.flush()
        return submission


@pytest.fixture
def book(db: Session, person: Callable[[RoleKey], User]) -> Iterator[Book]:
    yield Book(db, person)


def test_the_flow_counts_quotes_and_binds_from_outcomes(db: Session, book: Book) -> None:
    book.add(stage=Stage.READY_FOR_RATING, outcomes=(OutcomeKind.QUOTED,))
    book.add(stage=Stage.BOUND, outcomes=(OutcomeKind.QUOTED, OutcomeKind.BOUND))
    # Bound recorded without its quote still counts as quoted: recording it creates one.
    book.add(stage=Stage.BOUND, outcomes=(OutcomeKind.BOUND,))
    book.add(stage=Stage.LOST, outcomes=(OutcomeKind.QUOTED, OutcomeKind.LOST))
    # A withdrawal with no quote is not a quote.
    book.add(stage=Stage.WITHDRAWN, outcomes=(OutcomeKind.WITHDRAWN,), logged=(Stage.CLEARED,))
    book.add(stage=Stage.DECLINED, logged=(Stage.CLEARED, Stage.TRIAGED))
    book.add(stage=Stage.EXTRACTED)

    o = views.overview(db, book.org, book.filters)
    flow = {s.key: s.count for s in o.flow}
    assert o.total == 7
    assert flow["received"] == 7
    assert flow["quoted"] == 4 and flow["bound"] == 2
    assert flow["ready_for_rating"] == 5  # every outcome means it was ready for rating
    assert flow["triaged"] == 6 and flow["cleared"] == 7 - 1
    assert o.funnel.quoted == 4 and o.funnel.bound == 2
    assert o.funnel.stages[0].stage == Stage.RECEIVED
    assert o.quote_rate == Decimal("0.5714") and o.bind_rate == Decimal("0.5000")
    now = {c.key: c.count for c in o.now}
    assert now == {
        "open": 2, "bound": 2, "lost": 1, "withdrawn": 1, "declined": 1, "blocked": 0,
    }  # fmt: skip
    tiers = {c.key: c.count for c in o.by_tier}
    assert tiers["not_triaged"] == 7 and sum(tiers.values()) == 7
    assert next(c.label for c in o.by_tier if c.key == "not_triaged") == "No tier recorded"
    assert (
        next(c.label for c in o.by_score_state if c.key == "not_triaged")
        == "No score status recorded"
    )


def test_the_mix_counts_unknown_and_matches_the_totals(db: Session, book: Book) -> None:
    book.add(lines=(Line.GENERAL_LIABILITY, Line.EXCESS))
    book.add(sic=None)  # no SIC code: industry type unknown
    book.add(sic="0000")  # a code the appetite guide does not map
    book.add(states={})  # no line has a governing state
    book.add(lines=(Line.GENERAL_LIABILITY, Line.COMMERCIAL_AUTO),
             states={Line.GENERAL_LIABILITY: "TX", Line.COMMERCIAL_AUTO: "OK"})  # fmt: skip

    e = views.exposures(db, book.org, book.filters, "submissions")
    industries = {r.key: r.submissions for r in e.by_industry_type}
    assert industries["unknown"] == 2
    # Charts colour industry types by segment, in a fixed order whatever the filters leave.
    assert e.segments == sorted(e.segments) and len(e.segments) >= 2
    assert all((r.segment in e.segments) == (r.key != "unknown") for r in e.by_industry_type)
    assert all(r.segment is None for r in e.by_state)
    assert sum(industries.values()) == e.submissions == 5
    states = {r.key: r.submissions for r in e.by_state}
    assert states == {"TX": 4, "OK": 1, "unknown": 1}
    # Every submission is under at least one state; one written in two is under each.
    assert sum(states.values()) == e.submissions + 1

    m = views.targets_view(db, book.org, book.filters, TODAY.year)
    by_line = {r.key: r.submissions for r in m.rows if r.dimension == TargetDimension.LINE}
    assert by_line["general_liability"] == 5 and by_line["excess"] == 1
    assert {r.key for r in m.rows if r.dimension == TargetDimension.STATE} >= {"unknown", "TX"}
    unknown = next(
        r for r in m.rows if r.dimension == TargetDimension.INDUSTRY_TYPE and r.key == "unknown"
    )
    assert unknown.submissions == 2


def test_each_measure_says_how_many_lack_it(db: Session, book: Book) -> None:
    gl = book.add(revenue=None)
    prop = book.add(lines=(Line.PROPERTY,))
    auto = book.add(lines=(Line.COMMERCIAL_AUTO,))
    location = Location(
        organisation_id=book.org, submission_id=prop.id, number=1,
        street="1 A St", city="Austin", state="TX", postal_code="73301",
    )  # fmt: skip
    book.db.add(location)
    book.db.flush()
    # One building with all three values, one without its contents value: TIV unknown.
    book.db.add_all(
        [
            Building(organisation_id=book.org, location_id=location.id, number=1,
                     building_value=Decimal(100), contents_value=Decimal(10),
                     business_income_value=Decimal(1)),
            Building(organisation_id=book.org, location_id=location.id, number=2,
                     building_value=Decimal(100), business_income_value=Decimal(1)),
            VehicleGroup(organisation_id=book.org, submission_id=auto.id,
                         vehicle_type="private_passenger", count=4),
        ]
    )  # fmt: skip
    book.db.flush()

    revenue = views.exposures(db, book.org, book.filters, "annual_revenue")
    assert (revenue.lacking, revenue.not_applicable) == (1, 0)
    assert revenue.value == Decimal("2000000")
    tiv = views.exposures(db, book.org, book.filters, "total_insured_value")
    assert (tiv.lacking, tiv.not_applicable, tiv.value) == (1, 2, None)
    vehicles = views.exposures(db, book.org, book.filters, "vehicles")
    assert (vehicles.lacking, vehicles.not_applicable, vehicles.value) == (0, 2, Decimal(4))
    premises = views.exposures(db, book.org, book.filters, "premises")
    assert (premises.lacking, premises.value) == (2, Decimal(1))
    assert gl.id  # the submission without revenue is counted, never as zero revenue
    assert sum(r.lacking for r in revenue.by_state) == 1


def test_a_group_whose_every_amount_is_missing_is_unknown(db: Session, book: Book) -> None:
    def ask(
        reference: str,
        state: str | None,
        *,
        value: int | None = None,
        lines: tuple[Line, ...] = (Line.PROPERTY,),
        revenue: Decimal | None = Decimal("1000000"),
    ) -> None:
        """A submission in a state (None: no state named), read in the order of its
        reference. With a value it has one building of that insured value; without one it
        has no building, so its insured value is missing."""
        states = dict.fromkeys(lines, state) if state else {}
        submission = book.add(lines=lines, states=states, revenue=revenue)
        submission.reference = reference
        if value is not None:
            location = Location(
                organisation_id=book.org, submission_id=submission.id, number=1,
                street="1 A St", city="Austin", state="TX", postal_code="73301",
            )  # fmt: skip
            db.add(location)
            db.flush()
            db.add(
                Building(organisation_id=book.org, location_id=location.id, number=1,
                         building_value=Decimal(value), contents_value=Decimal(0),
                         business_income_value=Decimal(0))
            )  # fmt: skip
        db.flush()

    ask("PF-1", "TX", lines=(Line.GENERAL_LIABILITY,))  # nobody there asked for property
    # Vermont is read before Alaska, so only the order by name puts Alaska first.
    ask("PF-2", "VT", revenue=None)
    ask("PF-3", "AK", revenue=Decimal(0))
    ask("PF-4", "OH", value=111)
    ask("PF-5", "OH")  # one of Ohio's two amounts is missing
    ask("PF-6", "NY", value=500)
    ask("PF-7", None, value=900)  # no state: the largest, and still last

    e = views.exposures(db, book.org, book.filters, "total_insured_value")
    assert [(r.key, r.value, r.lacking, r.submissions) for r in e.by_state] == [
        ("NY", Decimal(500), 0, 1),
        ("OH", Decimal(111), 1, 2),
        ("TX", Decimal(0), 0, 1),
        ("AK", None, 1, 1),
        ("VT", None, 1, 1),
        ("unknown", Decimal(900), 0, 1),
    ]
    assert (e.value, e.lacking, e.not_applicable) == (Decimal(1511), 3, 1)
    [industry] = e.by_industry_type
    assert (industry.value, industry.lacking) == (Decimal(1511), 3)

    # The same for the headline and for industry types, when the filters leave one group.
    for state, value, lacking in (("VT", None, 1), ("TX", Decimal(0), 0), ("OH", Decimal(111), 1)):
        only = PortfolioFilters(broker_id=book.broker.id, state=state)
        e = views.exposures(db, book.org, only, "total_insured_value")
        assert (e.value, e.lacking) == (value, lacking), state
        [industry] = e.by_industry_type
        assert (industry.value, industry.lacking) == (value, lacking), state

    # A measure of no particular line, which every submission should have.
    only = PortfolioFilters(broker_id=book.broker.id, state="VT")
    revenue = views.exposures(db, book.org, only, "annual_revenue")
    assert (revenue.value, revenue.by_state[0].value, revenue.lacking) == (None, None, 1)
    # A revenue of 0 is an amount: it is not missing, and its group is not unknown.
    only = PortfolioFilters(broker_id=book.broker.id, state="AK")
    revenue = views.exposures(db, book.org, only, "annual_revenue")
    assert (revenue.value, revenue.by_state[0].value, revenue.lacking) == (
        Decimal(0),
        Decimal(0),
        0,
    )


def test_team_and_producer_rates(db: Session, book: Book) -> None:
    priya = next(u for u in db.scalars(select(User)) if u.name.startswith("Priya"))
    book.add(underwriter=priya, outcomes=(OutcomeKind.QUOTED, OutcomeKind.BOUND), producer=0)
    book.add(underwriter=priya, outcomes=(OutcomeKind.QUOTED,), producer=0)
    book.add(underwriter=priya, producer=1)
    book.add(underwriter=priya, producer=1)
    book.add(producer=1)

    team = views.team(db, book.org, book.filters)
    rows = {r.underwriter.name if r.underwriter else None: r for r in team.rows}
    mine = rows[priya.name]
    assert (mine.submissions, mine.quoted, mine.bound) == (4, 2, 1)
    assert (mine.quote_rate, mine.bind_rate) == (Decimal("0.5000"), Decimal("0.5000"))
    assert rows[None].submissions == 1 and rows[None].bind_rate is None  # no quotes, not 0%
    assert team.average_quote_rate == Decimal("0.4000")

    producers = views.producers(db, book.org, book.filters)
    by_name = {r.name: r for r in producers.items}
    assert (by_name["Ada"].quote_rate, by_name["Ada"].bind_rate) == (Decimal(1), Decimal("0.5"))
    assert by_name["Ada"].bound_of_submissions == Decimal("0.5")
    assert (by_name["Bram"].submissions, by_name["Bram"].bind_rate) == (3, None)
    brokers = views.brokers(db, book.org, book.filters, as_of=TODAY)
    assert brokers.total == 1 and brokers.items[0].submissions == 5


def test_a_premium_appears_only_where_an_outcome_recorded_one(db: Session, book: Book) -> None:
    with_premium = book.add(
        outcomes=(OutcomeKind.QUOTED, OutcomeKind.BOUND), premium=Decimal("12345.67")
    )
    book.add(outcomes=(OutcomeKind.QUOTED, OutcomeKind.BOUND))
    o = views.overview(db, book.org, book.filters)
    assert [(p.submission_id, p.premium) for p in o.premiums] == [
        (with_premium.id, Decimal("12345.67"))
    ]
    # Nowhere else: no total, no estimate.
    dumped = o.model_dump_json()
    assert dumped.count("12345.67") == 1


def test_the_hit_ratio_is_triages_own(client: TestClient, sign_in: SignIn) -> None:
    headers = sign_in("constance")
    page = client.get("/api/portfolio/brokers", headers=headers, params={"page_size": 200})
    assert page.status_code == 200, page.text
    items = page.json()["items"]
    assert items
    for row in items:
        own = client.get(f"/api/brokers/{row['id']}/hit-ratio", headers=headers).json()
        assert row["hit_ratio"] == own
        assert row["hit_ratio_words"]
    assert any(not r["hit_ratio"]["enough_history"] for r in items)
    assert page.json()["synthetic"] > 0


def _queue_total(
    client: TestClient, headers: dict[str, str], bar: dict[str, Any], extra: dict[str, str]
) -> int:
    response = client.get(
        "/api/submissions", headers=headers, params={**bar, **extra, "page_size": 1}
    )
    assert response.status_code == 200, (extra, response.text)
    total: int = response.json()["total"]
    return total


BARS: list[dict[str, str]] = [
    {"effective_from": (TODAY - timedelta(days=365)).isoformat()},
    # Bar filters that rows of the same kind would otherwise replace.
    {"line": "general_liability", "state": "TX"},
    {"tier": "considered", "stage": "triaged"},
    {"open": "true", "industry_type": "unknown"},
]


@pytest.mark.parametrize("bar", BARS, ids=["period", "line-state", "tier-stage", "open-unknown"])
def test_every_count_opens_exactly_its_submissions_in_the_queue(
    client: TestClient, sign_in: SignIn, bar: dict[str, str]
) -> None:
    headers = sign_in("constance")

    def get(path: str, **more: Any) -> Any:
        response = client.get(f"/api/portfolio/{path}", headers=headers, params={**bar, **more})
        assert response.status_code == 200, response.text
        return response.json()

    checked = 0

    def check(count: int, extra: dict[str, str]) -> None:
        nonlocal checked
        if count == 0:  # a zero is not a link: there is nothing to open
            return
        assert _queue_total(client, headers, bar, extra) == count, extra
        checked += 1

    overview = get("overview")
    check(overview["total"], {})
    for group in ("flow", "now", "by_tier", "by_score_state"):
        for c in overview[group]:
            check(c["count"], c["queue"])
    for measure in ("submissions", "annual_payroll", "total_insured_value", "vehicles"):
        exposures = get("exposures", measure=measure)
        if measure != "submissions":
            check(exposures["lacking"], exposures["lacking_queue"])
        for r in exposures["by_state"] + exposures["by_industry_type"]:
            check(r["submissions"], r["queue"])
            if measure != "submissions":
                check(r["lacking"], r["lacking_queue"])
    bound = get("exposures", measure="bound")
    for r in bound["by_state"]:
        check(int(Decimal(r["value"])), {**r["queue"], "outcome": "bound"})
    team = get("team")
    for r in team["rows"]:
        check(r["submissions"], r["queue"])
        check(r["quoted"], r["quoted_queue"])
        check(r["bound"], r["bound_queue"])
    for path in ("brokers", "producers"):
        for r in get(path, page_size=200)["items"]:
            check(r["submissions"], r["queue"])
            check(r["quoted"], r["quoted_queue"])
            check(r["bound"], r["bound_queue"])
    for r in get("mix", year=TODAY.year)["rows"]:
        check(r["submissions"], r["submissions_queue"])
        check(r["bound"], r["bound_queue"])
    for row in team["rows"][:2]:
        own = (
            {"underwriter_id": row["underwriter"]["id"]}
            if row["underwriter"]
            else {"unassigned": "true"}
        )
        for month in get("team/months", **own):
            check(month["total"], {**row["queue"], **month["queue"]})
            for c in month["by_tier"]:
                check(c["count"], {**row["queue"], **c["queue"]})
    assert checked > 10


def test_lacking_matches_the_constructed_book(
    client: TestClient, sign_in: SignIn, book: Book
) -> None:
    book.add(revenue=None)
    book.add(lines=(Line.PROPERTY,))  # no buildings: no insured value
    book.add(lines=(Line.COMMERCIAL_AUTO,))  # no vehicles
    book.add()
    headers = sign_in("constance")
    bar = {"broker_id": str(book.broker.id)}
    for measure, lacking in (
        ("annual_revenue", 1), ("total_insured_value", 1), ("vehicles", 1), ("premises", 4),
    ):  # fmt: skip
        e = client.get(
            "/api/portfolio/exposures", headers=headers, params={**bar, "measure": measure}
        ).json()
        assert e["lacking"] == lacking, measure
        assert _queue_total(client, headers, bar, e["lacking_queue"]) == lacking, measure


def test_the_cuo_sets_a_target_and_sees_the_mix_against_it(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    headers = sign_in("margarethe")
    body = {
        "year": TODAY.year, "dimension": "state", "key": "nv", "measure": "bound", "target": 7,
    }  # fmt: skip
    response = client.put("/api/portfolio/targets", headers=headers, json=body)
    assert response.status_code == 200, response.text
    assert response.json()["key"] == "NV"
    again = client.put("/api/portfolio/targets", headers=headers, json={**body, "target": 9})
    assert again.json()["id"] == response.json()["id"]
    events = db.scalars(
        select(ActivityEvent)
        .where(
            ActivityEvent.action == "portfolio.target_set",
            ActivityEvent.subject_id == uuid.UUID(response.json()["id"]),
        )
        .order_by(ActivityEvent.occurred_at)
    ).all()
    assert [e.details["target"] for e in events] == [7, 9]
    assert "changed from 7 to 9" in events[-1].summary

    mix = client.get(
        "/api/portfolio/mix", headers=sign_in("constance"), params={"year": TODAY.year}
    ).json()
    nv = next(r for r in mix["rows"] if r["dimension"] == "state" and r["key"] == "NV")
    assert nv["target_bound"] == 9 and nv["target_submissions"] is None

    bad = client.put(
        "/api/portfolio/targets", headers=headers, json={**body, "dimension": "line", "key": "x"}
    )
    assert bad.status_code == 422
    removed = client.delete(f"/api/portfolio/targets/{response.json()['id']}", headers=headers)
    assert removed.status_code == 204
    assert db.scalar(
        select(ActivityEvent).where(ActivityEvent.action == "portfolio.target_removed")
    )


def test_the_seeded_cuo_set_targets_for_the_year(
    db: Session, person: Callable[[RoleKey], User]
) -> None:
    targets = db.scalars(select(PortfolioTarget)).all()
    assert {t.dimension for t in targets} == set(TargetDimension)
    assert {t.measure for t in targets} == set(TargetMeasure)
    owner = person(RoleKey.CONFIGURATION_OWNER)
    logged = db.scalars(
        select(ActivityEvent).where(ActivityEvent.action == "portfolio.target_set")
    ).all()
    assert logged and all(e.actor_user_id == owner.id for e in logged)


def test_the_closed_history_carries_states_underwriters_and_exposures(db: Session) -> None:
    history = db.scalars(select(Submission).where(Submission.reference.like("HIS-%"))).all()
    assert len(history) > 500
    assert all(s.assigned_underwriter_id for s in history)
    assert all(
        s.requested_coverage.get(line, {}).get("governing_state")
        for s in history
        for line in s.lines
    )
    with_property = [s for s in history if Line.PROPERTY.value in s.lines]
    assert with_property
    o = views.exposures(db, history[0].organisation_id, PortfolioFilters(), "total_insured_value")
    assert o.value is not None and o.value > 0
