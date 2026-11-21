"""Clearance: matching the insured, duplicates, competing brokers, resolving flags,
clearing a submission with nothing to flag, the same insured's earlier submissions,
the renewal mark and the earlier values beside the new ones (lane `m2a-clearance`)."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from app import decisions, workflow
from app.clearance import engine, matching
from app.enums import (
    ClearanceKind,
    ClearanceResolution,
    DecisionKind,
    FactSource,
    FactStatus,
    FindingStatus,
    Stage,
)
from app.models import (
    ActivityEvent,
    Broker,
    ClearanceFinding,
    DecisionBasis,
    Fact,
    Insured,
    Organisation,
    Submission,
    SubmissionLink,
)
from app.workflow.moves import Move
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from uw_synth import Dataset

SignIn = Callable[[str], dict[str, str]]

NOW = datetime(2026, 11, 10, 12, 0, tzinfo=UTC)


class Book:
    """Constructs insureds and submissions in the seeded organisation."""

    def __init__(self, db: Session) -> None:
        self.db = db
        org = db.scalars(select(Organisation)).first()
        assert org is not None
        self.org: Organisation = org
        self.brokers = list(
            db.scalars(
                select(Broker).where(Broker.organisation_id == self.org.id).order_by(Broker.name)
            )
        )
        self.count = 0

    def insured(self, name: str, tax_id: str | None = None, street: str | None = None,
                postal_code: str | None = None, address: bool = True) -> Insured:  # fmt: skip
        """An insured with a mailing address of its own (so it qualifies), unless
        `address` is False."""
        self.count += 1
        if address and street is None:
            street, postal_code = f"{self.count * 7 + 100} Testing Way", f"3{self.count:04d}"
        insured = Insured(
            id=uuid.uuid4(),
            organisation_id=self.org.id,
            legal_name=name,
            tax_id=tax_id,
            street=street,
            city="Testville" if street else None,
            state="GA" if street else None,
            postal_code=postal_code,
        )
        self.db.add(insured)
        self.db.flush()
        return insured

    def submission(
        self,
        insured: Insured,
        *,
        broker: int = 0,
        lines: tuple[str, ...] = ("general_liability",),
        effective: date | None = date(2027, 1, 1),
        received: datetime = NOW,
        stage: Stage = Stage.EXTRACTED,
        expiration: date | None = None,
        stated_lines: bool = True,
        **facts: Any,
    ) -> Submission:
        self.count += 1
        submission = Submission(
            id=uuid.uuid4(),
            organisation_id=self.org.id,
            reference=f"TST-{uuid.uuid4().hex[:8]}",
            insured_id=insured.id,
            broker_id=self.brokers[broker].id,
            lines=list(lines),
            effective_date=effective,
            expiration_date=expiration,
            stage=stage,
            stage_entered_at=received,
            received_at=received,
            requested_coverage={},
        )
        self.db.add(submission)
        self.db.flush()
        values = {"legal_name": insured.legal_name, "tax_id": insured.tax_id, **facts}
        for field, value in values.items():
            if value is None:
                continue
            self.fact(submission, "insured", insured.id, field, value)
        if stated_lines:
            self.fact(submission, "submission", submission.id, "lines", list(lines))
        self.db.flush()
        self.db.refresh(submission)
        return submission

    def fact(self, submission: Submission, subject: str, subject_id: uuid.UUID, field: str,
             value: Any) -> Fact:  # fmt: skip
        fact = Fact(
            organisation_id=self.org.id,
            submission_id=submission.id,
            subject_type=subject,
            subject_id=subject_id,
            field=field,
            value=value,
            source_type=FactSource.PROVIDER,
            provider="test",
            confidence=Decimal(1),
            flags=[],
        )
        self.db.add(fact)
        return fact


@pytest.fixture
def book(db: Session) -> Book:
    return Book(db)


def _findings(db: Session, submission: Submission) -> list[ClearanceFinding]:
    return list(
        db.scalars(
            select(ClearanceFinding)
            .where(ClearanceFinding.submission_id == submission.id)
            .order_by(ClearanceFinding.created_at)
        )
    )


def _open(db: Session, submission: Submission) -> list[ClearanceFinding]:
    return [f for f in _findings(db, submission) if f.status == FindingStatus.OPEN]


def _unique(prefix: str) -> str:
    return f"{prefix} {uuid.uuid4().hex[:6]}"


# -- matching, in isolation ------------------------------------------------------------


def test_names_are_compared_without_case_punctuation_or_entity_words() -> None:
    assert matching.name_key("Ironvale HVAC, Inc.") == matching.name_key("IRONVALE HVAC INC")
    assert matching.name_key("The Larchmere Hotels LLC") == "larchmere hotels"
    assert matching.name_similarity("Ironvale HVAC Inc.", "Ironvail HVAC Inc.") > 0.85
    assert matching.name_similarity("Ironvale HVAC", "Dovetail Bakery") < 0.6


# -- the insured -----------------------------------------------------------------------


def test_an_unrelated_insured_raises_nothing_and_is_cleared_by_the_system(
    db: Session, book: Book
) -> None:
    insured = book.insured(_unique("Quorrel Ventures"), "00-9100001", "1 Nowhere Ln", "30001")
    submission = book.submission(insured)
    engine.run(db, submission)
    assert _findings(db, submission) == []
    assert submission.stage == Stage.CLEARED
    assert insured.same_as_insured_id is None
    event = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.submission_id == submission.id,
            ActivityEvent.action == "submission.stage_changed",
        )
    ).one()
    assert event.actor_user_id is None and event.actor_label == "clearance"
    assert event.details["reason"] == "nothing to flag"
    basis = db.scalars(
        select(DecisionBasis).where(DecisionBasis.submission_id == submission.id)
    ).one()
    assert basis.decision == DecisionKind.CLEARANCE and basis.current
    assert {r["field"] for r in basis.facts} >= {"legal_name", "tax_id", "lines"}


def test_an_exact_tax_id_and_name_is_the_same_insured_recorded_by_the_system(
    db: Session, book: Book
) -> None:
    name = _unique("Pellucid Bakeries")
    known = book.insured(f"{name} LLC", "00-9100002")
    earlier = book.submission(known, received=NOW - timedelta(days=400), stage=Stage.DECLINED,
                              effective=date(2025, 12, 1))  # fmt: skip
    again = book.insured(f"{name.upper()}, L.L.C.", "009100002")
    submission = book.submission(again, lines=("property",))
    engine.run(db, submission)

    assert again.same_as_insured_id == known.id
    [finding] = _findings(db, submission)
    assert finding.kind == ClearanceKind.SAME_INSURED
    assert finding.status == FindingStatus.RESOLVED
    assert finding.resolution == ClearanceResolution.SAME_INSURED
    assert finding.resolved_by_user_id is None
    assert finding.basis["match"] == "exact"
    assert finding.other_submission_id == earlier.id
    # Nothing is merged: the new record keeps its own values.
    assert again.legal_name != known.legal_name
    assert submission.stage == Stage.CLEARED


def test_a_near_miss_name_goes_to_a_person_and_is_not_matched(db: Session, book: Book) -> None:
    known = book.insured("Ironvale Heating and Air Inc.", "00-9100003")
    book.submission(known, received=NOW - timedelta(days=30))
    similar = book.insured("Ironvail Heating & Air Inc", "00-9100003")
    submission = book.submission(similar, lines=("property",))
    engine.run(db, submission)

    [finding] = _open(db, submission)
    assert finding.kind == ClearanceKind.SAME_INSURED
    assert finding.other_insured_id == known.id
    assert finding.basis["tax_id"] == "same" and not finding.basis["names_equal"]
    assert similar.same_as_insured_id is None
    assert submission.stage == Stage.EXTRACTED
    # A second run raises nothing more.
    engine.run(db, submission)
    assert len(_findings(db, submission)) == 1


def test_different_tax_ids_at_different_addresses_are_different_insureds(
    db: Session, book: Book
) -> None:
    tag = uuid.uuid4().hex[:6]
    known = book.insured(f"Harrowgate Apartments {tag} Ltd.", "00-9100004", "4403 Orchard Ave",
                         "30002")  # fmt: skip
    book.submission(known, received=NOW - timedelta(days=30))
    other = book.insured(f"Harrowgale Apartments {tag} Corp.", "00-9100005", "1556 Commerce Dr",
                         "30003")  # fmt: skip
    assert matching.name_similarity(known.legal_name, other.legal_name) > matching.NEAR_NAME
    submission = book.submission(other)
    engine.run(db, submission)
    assert _findings(db, submission) == []


# -- duplicates and competing brokers --------------------------------------------------


def test_a_duplicate_is_flagged_on_the_later_submission_only(db: Session, book: Book) -> None:
    insured = book.insured(_unique("Tamsin Ironworks"), "00-9100006")
    first = book.submission(insured, received=NOW - timedelta(days=3), stage=Stage.CLEARED,
                            lines=("general_liability", "excess"))  # fmt: skip
    later = book.submission(insured, effective=date(2027, 1, 20))
    engine.run(db, later)
    engine.run(db, first)

    [finding] = _open(db, later)
    assert finding.kind == ClearanceKind.DUPLICATE
    assert finding.other_submission_id == first.id
    assert finding.basis["lines"] == ["general_liability"]
    assert finding.basis["days_apart"] == 19
    assert later.stage == Stage.EXTRACTED
    assert _findings(db, first) == []


def test_effective_dates_far_apart_are_not_a_duplicate(db: Session, book: Book) -> None:
    insured = book.insured(_unique("Tamsin Ironworks"), "00-9100007")
    book.submission(insured, received=NOW - timedelta(days=3), stage=Stage.CLEARED,
                    effective=date(2027, 6, 1))  # fmt: skip
    later = book.submission(insured, effective=date(2027, 1, 1))
    engine.run(db, later)
    assert _findings(db, later) == []
    assert later.stage == Stage.CLEARED


def test_a_competing_broker_is_flagged(db: Session, book: Book) -> None:
    insured = book.insured(_unique("Brackenfold Hauling"), "00-9100008")
    first = book.submission(insured, broker=0, received=NOW - timedelta(days=2),
                            lines=("commercial_auto",), stage=Stage.TRIAGED)  # fmt: skip
    later = book.submission(insured, broker=1, lines=("general_liability", "commercial_auto"))
    engine.run(db, later)
    [finding] = _open(db, later)
    assert finding.kind == ClearanceKind.COMPETING_BROKER
    assert finding.other_submission_id == first.id
    assert finding.basis["this_broker"] != finding.basis["other_broker"]


def test_no_line_in_common_is_no_clash(db: Session, book: Book) -> None:
    insured = book.insured(_unique("Brackenfold Hauling"), "00-9100009")
    book.submission(insured, broker=0, received=NOW - timedelta(days=2), lines=("property",))
    later = book.submission(insured, broker=1, lines=("commercial_auto",))
    engine.run(db, later)
    assert _findings(db, later) == []


# -- resolving -------------------------------------------------------------------------


def _pair(book: Book, kind: str) -> tuple[Submission, Submission]:
    insured = book.insured(_unique("Corriemoor Foods"), f"00-{uuid.uuid4().int % 10**7:07d}")
    first = book.submission(insured, broker=0, received=NOW - timedelta(days=2),
                            stage=Stage.CLEARED)  # fmt: skip
    later = book.submission(insured, broker=0 if kind == "duplicate" else 1)
    engine.run(book.db, later)
    return first, later


def _resolve(client: TestClient, headers: dict[str, str], submission: Submission,
             resolution: str, reason: str = "Checked with the broker") -> Any:  # fmt: skip
    finding = client.get(f"/api/submissions/{submission.id}/clearance", headers=headers).json()[
        "findings"
    ][-1]["finding"]
    return client.post(
        f"/api/submissions/{submission.id}/clearance/{finding['id']}/resolve",
        headers=headers,
        json={"resolution": resolution, "reason": reason},
    )


@pytest.mark.parametrize(
    ("kind", "resolution", "this_stage", "other_stage"),
    [
        ("duplicate", "carry_on", Stage.CLEARED, Stage.CLEARED),
        ("duplicate", "blocked_as_duplicate", Stage.BLOCKED, Stage.CLEARED),
        ("competing_broker", "carry_on", Stage.CLEARED, Stage.CLEARED),
        ("competing_broker", "this_one_proceeds", Stage.CLEARED, Stage.BLOCKED),
        ("competing_broker", "the_other_proceeds", Stage.BLOCKED, Stage.CLEARED),
    ],
)
def test_each_resolution_and_the_stage_it_leads_to(
    client: TestClient, sign_in: SignIn, db: Session, book: Book,
    kind: str, resolution: str, this_stage: Stage, other_stage: Stage,
) -> None:  # fmt: skip
    first, later = _pair(book, kind)
    assert _open(db, later)[0].kind == kind
    headers = sign_in("priya")
    response = _resolve(client, headers, later, resolution)
    assert response.status_code == 200, response.text
    assert response.json()["stage"] == this_stage.value
    db.refresh(first)
    assert first.stage == other_stage
    [finding] = _findings(db, later)
    assert finding.status == FindingStatus.RESOLVED
    assert finding.reason == "Checked with the broker"
    assert finding.resolved_by_user_id is not None
    logged = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.submission_id == later.id,
            ActivityEvent.action == "clearance.flag_resolved",
        )
    ).one()
    assert logged.details["reason"] == "Checked with the broker"
    assert logged.actor_user_id is not None
    # Once resolved, the action is no longer offered.
    detail = client.get(f"/api/submissions/{later.id}", headers=headers).json()
    assert "resolve_clearance" not in {a["name"] for a in detail["allowed_actions"]}


def test_the_reason_is_required(client: TestClient, sign_in: SignIn, book: Book) -> None:
    _, later = _pair(book, "duplicate")
    headers = sign_in("dexter")
    assert _resolve(client, headers, later, "carry_on", reason="").status_code == 422
    assert _resolve(client, headers, later, "carry_on", reason="   ").status_code == 422
    assert later.stage == Stage.EXTRACTED


def test_a_resolution_must_fit_the_kind_of_flag(
    client: TestClient, sign_in: SignIn, book: Book
) -> None:
    _, later = _pair(book, "duplicate")
    response = _resolve(client, sign_in("priya"), later, "this_one_proceeds")
    assert response.status_code == 422
    assert "carry on" in response.json()["detail"]


def test_confirming_the_same_insured_joins_the_records_and_looks_again(
    client: TestClient, sign_in: SignIn, db: Session, book: Book
) -> None:
    known = book.insured("Mossbank Rental Holdings Inc.", "00-9100010")
    first = book.submission(known, received=NOW - timedelta(days=5), stage=Stage.CLEARED)
    similar = book.insured("Mossbank Rentals Holdings Inc", "00-9100010")
    later = book.submission(similar, broker=1)
    engine.run(db, later)
    assert [f.kind for f in _open(db, later)] == [ClearanceKind.SAME_INSURED]

    response = _resolve(client, sign_in("priya"), later, "same_insured", "Same tax ID")
    assert response.status_code == 200, response.text
    assert similar.same_as_insured_id == known.id
    # Now known to be the same insured, the other broker's open submission competes.
    [competing] = _open(db, later)
    assert competing.kind == ClearanceKind.COMPETING_BROKER
    assert competing.other_submission_id == first.id
    assert response.json()["stage"] == Stage.EXTRACTED.value


def test_not_the_same_insured_is_cleared_and_not_asked_again(
    client: TestClient, sign_in: SignIn, db: Session, book: Book
) -> None:
    known = book.insured("Ashcombe Dental Group", "00-9100011")
    book.submission(known, received=NOW - timedelta(days=5), stage=Stage.CLEARED)
    similar = book.insured("Ashcomb Dental Group", None)
    later = book.submission(similar)
    engine.run(db, later)
    response = _resolve(client, sign_in("priya"), later, "not_the_same", "Different owners")
    assert response.status_code == 200, response.text
    assert response.json()["stage"] == Stage.CLEARED.value
    assert similar.same_as_insured_id is None
    engine.run(db, later)
    assert _open(db, later) == []


def test_the_other_cannot_be_blocked_once_ready_for_rating(
    client: TestClient, sign_in: SignIn, db: Session, book: Book
) -> None:
    first, later = _pair(book, "competing_broker")
    first.stage = Stage.READY_FOR_RATING
    db.flush()
    response = _resolve(client, sign_in("priya"), later, "this_one_proceeds")
    assert response.status_code == 422
    assert "ready for rating" in response.json()["detail"]
    assert _open(db, later)


# -- running again ---------------------------------------------------------------------


def test_a_changed_tax_id_runs_matching_again(db: Session, book: Book) -> None:
    known = book.insured("Saltire Glassworks Inc.", "00-9100012")
    book.submission(known, received=NOW - timedelta(days=30))
    insured = book.insured("Saltire Glass Works Incorporated", "00-9100099")
    submission = book.submission(insured, lines=("property",))
    engine.run(db, submission)
    assert _findings(db, submission) == [] and submission.stage == Stage.CLEARED

    fact = db.scalars(
        select(Fact).where(
            Fact.submission_id == submission.id, Fact.subject_type == "insured",
            Fact.field == "tax_id",
        )
    ).one()  # fmt: skip
    fact.value = "00-9100012"
    insured.tax_id = "00-9100012"
    db.flush()
    # The decision clearance rested on may no longer hold (the contract's code)...
    assert any(
        a["code"] == "decision_may_not_hold" and a["decision"] == "clearance"
        for a in submission.attention
    )
    # ...and clearance's own listener looks again.
    assert "app.clearance.engine:on_facts" in decisions.FACT_LISTENERS
    change = decisions.FactChange("insured", insured.id, "tax_id", "00-9100099",
                                  "00-9100012", "proposed", True)  # fmt: skip
    engine.on_facts(db, submission, [change])
    [finding] = _open(db, submission)
    assert finding.kind == ClearanceKind.SAME_INSURED and finding.basis["tax_id"] == "same"
    # Resolved where the submission stands, beside the attention item (amendment 1, A-C6).
    assert "resolve_clearance" in {a.name for stage in workflow.STAGES for a in stage(submission)}


def test_the_other_cannot_proceed_once_it_has_ended(
    client: TestClient, sign_in: SignIn, db: Session, book: Book
) -> None:
    first, later = _pair(book, "competing_broker")
    first.stage = Stage.WITHDRAWN
    db.flush()
    response = _resolve(client, sign_in("priya"), later, "the_other_proceeds")
    assert response.status_code == 422
    assert "has ended" in response.json()["detail"]
    assert later.stage == Stage.EXTRACTED


def test_a_reader_sees_the_flag_but_may_not_resolve_it(
    client: TestClient, sign_in: SignIn, book: Book
) -> None:
    _, later = _pair(book, "duplicate")
    url = f"/api/submissions/{later.id}/clearance"
    assert (
        client.get(url, headers=sign_in("ignatius")).json()["findings"][0]["can_resolve"] is False
    )
    assert client.get(url, headers=sign_in("priya")).json()["findings"][0]["can_resolve"] is True


def test_joining_an_insured_moves_its_whole_group(db: Session, book: Book) -> None:
    first = book.insured(_unique("Thornbury Kilns"))
    second = book.insured(_unique("Thornbury Kilns"))
    follower = book.insured(_unique("Thornbury Kilns"))
    follower.same_as_insured_id = second.id
    db.flush()
    engine.join_insured(db, second, first)
    assert second.same_as_insured_id == first.id
    assert follower.same_as_insured_id == first.id
    assert first.same_as_insured_id is None


def test_a_system_renewal_mark_follows_matching_until_cleared(db: Session, book: Book) -> None:
    earlier, later = _renewal_pair(book)
    later.received_at = NOW
    engine.run(db, later)
    assert later.is_renewal
    # A flag keeps it at extracted; the earlier policy is then found not to fit.
    later.stage = Stage.EXTRACTED
    earlier.expiration_date = EFFECTIVE - timedelta(days=200)
    db.flush()
    engine.run(db, later)
    assert not later.is_renewal and later.renewal_of_submission_id is None


def test_other_fields_changing_do_not_run_matching(db: Session, book: Book) -> None:
    insured = book.insured(_unique("Wychwood Signs"), "00-9100013")
    submission = book.submission(insured)
    change = decisions.FactChange("insured", insured.id, "employees", 4, 5, "proposed", True)
    engine.on_facts(db, submission, [change])
    assert submission.stage == Stage.EXTRACTED


def test_clearance_runs_on_entering_extracted(db: Session, book: Book) -> None:
    assert "app.clearance.engine:on_stage" in workflow.STAGE_LISTENERS
    submission = book.submission(book.insured(_unique("Gorsedown Tiles"), "00-9100014"))
    engine.on_stage(db, submission, Move(Stage.RECEIVED, Stage.EXTRACTED))
    assert submission.stage == Stage.CLEARED


def test_a_received_submission_is_not_cleared(db: Session, book: Book) -> None:
    submission = book.submission(book.insured(_unique("Gorsedown Tiles")), stage=Stage.RECEIVED)
    engine.run(db, submission)
    assert submission.stage == Stage.RECEIVED


# -- the seeded book and the queue -----------------------------------------------------


def test_the_seed_finds_what_the_generator_planted(db: Session, dataset: Dataset) -> None:
    # Until the clearance lane reads wholesale chains (whole-path B4), the two wholesale
    # cases generator 0.6.0 plants are flagged as competing brokers.
    expected = {
        "duplicate": "duplicate",
        "competing_broker": "competing_broker",
        "second_wholesaler": "competing_broker",
        "other_retailer": "competing_broker",
    }
    planted = {s.id: s for s in dataset.submissions if s.planted in expected}
    assert planted
    flags = db.scalars(
        select(ClearanceFinding).where(ClearanceFinding.status == FindingStatus.OPEN)
    ).all()
    found = {frozenset((f.submission_id, f.other_submission_id)): f.kind for f in flags}
    for source in planted.values():
        assert found[frozenset((source.id, source.planted_with))] == expected[str(source.planted)]
    # Generator 0.6.1: another broker's submission against each planted renewal is flagged
    # against the renewal and against the incumbent's bound submission (amendment 1, Part A).
    by_id = {s.id: s for s in dataset.submissions}
    lettered = [s for s in dataset.submissions if s.planted == "broker_of_record_letter"]
    assert len(lettered) == 2
    for source in lettered:
        assert source.planted_with is not None
        renewal = by_id[source.planted_with]
        assert found[frozenset((source.id, renewal.id))] == "competing_broker"
        assert found[frozenset((source.id, renewal.planted_with))] == "competing_broker"
    # Nothing else in the seeded book is flagged.
    assert len(flags) == len(planted) + 2 * len(lettered)


def test_the_clearance_queue_shows_each_flag_beside_its_other_submission(
    client: TestClient, sign_in: SignIn
) -> None:
    body = client.get("/api/clearance", headers=sign_in("ignatius")).json()
    tabs = {t["key"]: t["count"] for t in body["tabs"]}
    # The duplicate, the competing broker and the two wholesale cases (generator 0.6.0),
    # and two flags on each of the two submissions against a planted renewal (0.6.1).
    assert tabs["waiting"] == body["total"] == len(body["items"]) == 8
    assert tabs["cleared_today"] > 0
    kinds = set()
    for row in body["items"]:
        item = row["item"]
        assert item["other"]["reference"] != row["submission"]["reference"]
        assert item["choices"] and item["why"]
        kinds.add(item["finding"]["kind"])
    assert kinds == {"duplicate", "competing_broker"}
    cleared = client.get(
        "/api/clearance", headers=sign_in("ignatius"), params={"tab": "cleared_today"}
    ).json()
    assert cleared["items"][0]["cleared_by"] == "The system"
    assert cleared["items"][0]["how"] == "nothing to flag"
    searched = client.get(
        "/api/clearance",
        headers=sign_in("ignatius"),
        params={"q": body["items"][0]["item"]["other"]["reference"]},
    ).json()
    assert searched["total"] == 1


def test_another_organisations_flag_answers_404(
    client: TestClient, sign_in: SignIn, db: Session, book: Book
) -> None:
    _, later = _pair(book, "duplicate")
    finding = _open(db, later)[0]
    other = Organisation(name="Elsewhere", slug=f"elsewhere-{uuid.uuid4().hex[:6]}")
    db.add(other)
    db.flush()
    later.organisation_id = other.id
    finding.organisation_id = other.id
    db.flush()
    response = client.post(
        f"/api/submissions/{later.id}/clearance/{finding.id}/resolve",
        headers=sign_in("priya"),
        json={"resolution": "carry_on", "reason": "x"},
    )
    assert response.status_code == 404


# -- earlier submissions and renewals --------------------------------------------------

EFFECTIVE = date(2027, 1, 1)


def _renewal_pair(book: Book, expires: date = EFFECTIVE) -> tuple[Submission, Submission]:
    insured = book.insured(_unique("Larchmere Hotels"), "00-9200001")
    earlier = book.submission(
        insured,
        received=NOW - timedelta(days=400),
        effective=date(2026, 1, 1),
        expiration=expires,
        stage=Stage.BOUND,
        annual_revenue="4100000.00",
        employees=40,
    )
    later = book.submission(
        insured,
        lines=("general_liability", "property"),
        annual_revenue="4600000.00",
        employees=40,
        sic_code="7011",
    )
    return earlier, later


def test_earlier_submissions_from_the_last_three_years_are_linked(db: Session, book: Book) -> None:
    insured = book.insured(_unique("Kestrel Mills"), "00-9200002")
    recent = book.submission(insured, received=NOW - timedelta(days=700), stage=Stage.DECLINED)
    book.submission(insured, received=NOW - timedelta(days=4 * 365), stage=Stage.DECLINED)
    later = book.submission(insured, lines=("property",))
    engine.run(db, later)
    links = db.scalars(select(SubmissionLink).where(SubmissionLink.submission_id == later.id)).all()
    assert [link.earlier_submission_id for link in links] == [recent.id]


def test_a_bound_policy_expiring_near_the_new_effective_date_is_a_renewal(
    db: Session, book: Book
) -> None:
    earlier, later = _renewal_pair(book, expires=EFFECTIVE - timedelta(days=20))
    engine.run(db, later)
    assert later.is_renewal and later.renewal_of_submission_id == earlier.id
    fact = db.scalars(
        select(Fact).where(Fact.submission_id == later.id, Fact.field == "is_renewal")
    ).one()
    assert fact.value is True and fact.source_type == FactSource.PROVIDER
    assert fact.provider == "clearance" and fact.status == FactStatus.PROPOSED
    event = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.submission_id == later.id,
            ActivityEvent.action == "submission.renewal_marked",
        )
    ).one()
    assert event.actor_user_id is None


def test_a_policy_expiring_long_before_is_not_a_renewal(db: Session, book: Book) -> None:
    _, later = _renewal_pair(book, expires=EFFECTIVE - timedelta(days=90))
    engine.run(db, later)
    assert not later.is_renewal


def test_the_renewal_topic_sets_earlier_values_beside_the_new_ones(
    client: TestClient, sign_in: SignIn, db: Session, book: Book
) -> None:
    earlier, later = _renewal_pair(book)
    engine.run(db, later)
    body = client.get(f"/api/submissions/{later.id}/renewal", headers=sign_in("ignatius")).json()
    assert body["is_renewal"] and body["renewal_of"]["id"] == str(earlier.id)
    values = {v["field"]: v for v in body["comparison"]["values"]}
    revenue = values["insured.annual_revenue"]
    assert (revenue["earlier"], revenue["now"], revenue["differs"]) == (
        "4100000.00", "4600000.00", True,
    )  # fmt: skip
    assert revenue["earlier_source"] == "from test" and revenue["now_source"] == "from test"
    assert values["insured.employees"]["differs"] is False
    # A value the earlier submission did not have is unknown there, not a change.
    sic = values["insured.sic_code"]
    assert sic["earlier"] is None and sic["now"] == "7011" and sic["differs"] is False
    # Revenue, and the lines (property added).
    assert values["submission.lines"]["differs"] is True
    assert body["comparison"]["changed"] == 2
    assert body["largest"] == ["insured.annual_revenue", "submission.lines"]


def test_a_person_clears_the_mark_and_the_system_leaves_it_cleared(
    client: TestClient, sign_in: SignIn, db: Session, book: Book
) -> None:
    _, later = _renewal_pair(book)
    engine.run(db, later)
    later.stage = Stage.CLEARED
    db.flush()
    headers = sign_in("dexter")
    response = client.put(
        f"/api/submissions/{later.id}/renewal",
        headers=headers,
        json={"is_renewal": False, "reason": "New owners: a new account"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["is_renewal"] is False
    assert later.renewal_of_submission_id is None
    engine.run(db, later)
    assert not later.is_renewal
    fact = db.scalars(
        select(Fact).where(Fact.submission_id == later.id, Fact.field == "is_renewal")
    ).one()
    assert fact.value is False and fact.status == FactStatus.CONFIRMED
    assert fact.source_user_id is not None
    event = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.submission_id == later.id,
            ActivityEvent.action == "submission.renewal_cleared",
        )
    ).one()
    assert event.details["reason"] == "New owners: a new account"


def test_a_person_marks_a_renewal_of_one_of_the_same_insureds_submissions(
    client: TestClient, sign_in: SignIn, db: Session, book: Book
) -> None:
    insured = book.insured(_unique("Pinfold Optics"), "00-9200003")
    earlier = book.submission(insured, received=NOW - timedelta(days=300), stage=Stage.LOST)
    later = book.submission(insured, lines=("property",))
    engine.run(db, later)
    assert not later.is_renewal
    stranger = book.submission(book.insured(_unique("Quillon Arms")), stage=Stage.BOUND)
    headers = sign_in("priya")
    url = f"/api/submissions/{later.id}/renewal"
    refused = client.put(
        url,
        headers=headers,
        json={"is_renewal": True, "renewal_of_submission_id": str(stranger.id)},
    )
    assert refused.status_code == 422
    response = client.put(
        url, headers=headers, json={"is_renewal": True, "renewal_of_submission_id": str(earlier.id)}
    )
    assert response.status_code == 200, response.text
    assert later.is_renewal and later.renewal_of_submission_id == earlier.id
    assert client.put(url, headers=headers, json={"is_renewal": True,
                      "renewal_of_submission_id": str(earlier.id)}).status_code == 422  # fmt: skip


def test_the_renewal_mark_cannot_be_changed_once_ready_for_rating(
    client: TestClient, sign_in: SignIn, db: Session, book: Book
) -> None:
    _, later = _renewal_pair(book)
    later.stage = Stage.READY_FOR_RATING
    db.flush()
    response = client.put(
        f"/api/submissions/{later.id}/renewal", headers=sign_in("priya"), json={"is_renewal": True}
    )
    assert response.status_code == 409


def test_the_seed_marks_the_planted_renewals(db: Session, dataset: Dataset) -> None:
    planted = [s for s in dataset.submissions if s.planted == "renewal"]
    assert planted
    for source in planted:
        submission = db.get_one(Submission, source.id)
        if submission.stage == Stage.RECEIVED:
            continue  # not read yet: clearance has not run
        assert submission.is_renewal
        assert submission.renewal_of_submission_id == source.planted_with
    marked = db.scalars(select(Submission).where(Submission.is_renewal)).all()
    # Another broker's submission for the expiring policy is a renewal of it too (amendment
    # 1, Part A): the two of generator 0.6.1 against the planted renewals.
    lettered = [s for s in dataset.submissions if s.planted == "broker_of_record_letter"]
    renewal_of = {s.id: s.planted_with for s in planted}
    for source in lettered:
        submission = db.get_one(Submission, source.id)
        assert submission.is_renewal
        assert submission.renewal_of_submission_id == renewal_of[source.planted_with]  # type: ignore[index]
    assert {s.id for s in marked} <= {s.id for s in planted + lettered}


# -- amendment 1: incumbent protection ---------------------------------------------------


def _expiring(book: Book, broker: int = 0) -> tuple[Insured, Submission]:
    """An insured whose policy, bound through `broker`, expires on 1 January 2027."""
    insured = book.insured(_unique("Sablecroft Hotels"), f"00-{uuid.uuid4().int % 10**7:07d}")
    policy = book.submission(
        insured,
        broker=broker,
        received=NOW - timedelta(days=400),
        effective=date(2026, 1, 1),
        expiration=EFFECTIVE,
        stage=Stage.BOUND,
    )
    return insured, policy


def test_a_new_broker_on_an_expiring_policy_meets_the_incumbent(
    client: TestClient, sign_in: SignIn, db: Session, book: Book
) -> None:
    insured, policy = _expiring(book, broker=0)
    later = book.submission(insured, broker=1)
    engine.run(db, later)
    [finding] = _open(db, later)
    assert finding.kind == ClearanceKind.COMPETING_BROKER
    assert finding.other_submission_id == policy.id
    assert finding.basis["incumbent"] == "other"
    item = client.get(f"/api/submissions/{later.id}/clearance", headers=sign_in("priya")).json()[
        "findings"
    ][0]
    assert item["why"].startswith(f"Incumbent protected: {book.brokers[0].name} holds")
    assert "broker of record letter" in item["why"]
    labels = [c["label"] for c in item["choices"]]
    assert labels[0] == "Incumbent keeps the account"
    # The bound policy is never ended again: the new broker proceeding blocks nothing.
    assert {c["label"]: c["ends"] for c in item["choices"]} == {
        "Incumbent keeps the account": "this",
        "The new broker proceeds": None,
        "Carry on": None,
    }
    response = _resolve(client, sign_in("priya"), later, "the_other_proceeds")
    assert response.status_code == 200, response.text
    assert response.json()["stage"] == Stage.BLOCKED.value
    db.refresh(policy)
    assert policy.stage == Stage.BOUND


def test_the_incumbent_is_protected_although_it_submitted_second(
    client: TestClient, sign_in: SignIn, db: Session, book: Book
) -> None:
    insured, _ = _expiring(book, broker=0)
    first = book.submission(insured, broker=1, received=NOW - timedelta(days=3),
                            stage=Stage.CLEARED)  # fmt: skip
    incumbents = book.submission(insured, broker=0)
    engine.run(db, incumbents)
    [finding] = _open(db, incumbents)
    assert finding.other_submission_id == first.id
    assert finding.basis["incumbent"] == "this"
    item = client.get(
        f"/api/submissions/{incumbents.id}/clearance", headers=sign_in("priya")
    ).json()["findings"][0]
    keeps = next(c for c in item["choices"] if c["label"] == "Incumbent keeps the account")
    assert (keeps["resolution"], keeps["ends"]) == ("this_one_proceeds", "other")
    response = _resolve(client, sign_in("priya"), incumbents, "this_one_proceeds")
    assert response.status_code == 200, response.text
    db.refresh(first)
    assert first.stage == Stage.BLOCKED
    assert incumbents.stage == Stage.CLEARED


def test_a_policy_expiring_far_from_the_new_term_has_no_incumbent(db: Session, book: Book) -> None:
    insured, _ = _expiring(book, broker=0)
    later = book.submission(insured, broker=1, effective=date(2027, 6, 1))
    engine.run(db, later)
    assert _findings(db, later) == []


# -- amendment 1: the qualifying submission -----------------------------------------------


@pytest.mark.parametrize(
    "lacks", ["named insured", "effective date", "mailing address", "lines stated by the broker"]
)
def test_a_submission_without_the_minimum_is_held_until_it_arrives(
    db: Session, book: Book, lacks: str
) -> None:
    # Intake names an insured "Unknown insured", and records it, when the email names none.
    name = "Unknown insured" if lacks == "named insured" else _unique("Wrenmoor Bakeries")
    insured = book.insured(name, address=lacks != "mailing address")
    submission = book.submission(
        insured,
        effective=None if lacks == "effective date" else date(2027, 1, 1),
        stated_lines=lacks != "lines stated by the broker",
    )
    engine.run(db, submission)
    assert submission.stage == Stage.EXTRACTED
    [note] = [a for a in submission.attention if a["code"] == "not_qualifying"]
    assert note["missing"] == [lacks]
    assert "clear_without_minimum" in {a.name for s in workflow.STAGES for a in s(submission)}

    # Running again changes nothing.
    engine.run(db, submission)
    assert [a["code"] for a in submission.attention].count("not_qualifying") == 1

    # The value arrives; clearance runs again on it and clears.
    if lacks == "named insured":
        insured.legal_name = _unique("Wrenmoor Bakeries")
        for fact in db.scalars(
            select(Fact).where(Fact.submission_id == submission.id, Fact.field == "legal_name")
        ):
            fact.value = insured.legal_name
        field = "legal_name"
    elif lacks == "effective date":
        submission.effective_date = date(2027, 1, 1)
        field = "effective_date"
    elif lacks == "mailing address":
        insured.street, insured.city, insured.state, insured.postal_code = (
            "9 Arrival Rd", "Testville", "GA", "30999",
        )  # fmt: skip
        field = "street"
    else:
        book.fact(submission, "submission", submission.id, "lines", ["general_liability"])
        field = "lines"
    db.flush()
    subject = "insured" if field in ("street", "legal_name") else "submission"
    engine.on_facts(db, submission, [decisions.FactChange(
        subject, submission.id, field, None, "x", "proposed", True)])  # fmt: skip
    assert submission.stage.value == "cleared"  # moved by the listener above
    assert not [a for a in submission.attention if a["code"] == "not_qualifying"]


def test_a_person_clears_without_the_minimum_with_a_reason(
    client: TestClient, sign_in: SignIn, db: Session, book: Book
) -> None:
    submission = book.submission(book.insured(_unique("Wrenmoor Bakeries")), effective=None)
    engine.run(db, submission)
    url = f"/api/submissions/{submission.id}/clearance/clear-without-minimum"
    assert client.post(url, headers=sign_in("priya"), json={"reason": ""}).status_code == 422
    assert client.post(url, headers=sign_in("ignatius"), json={"reason": "x"}).status_code == 403
    response = client.post(
        url, headers=sign_in("priya"), json={"reason": "Broker confirmed by phone"}
    )
    assert response.status_code == 200, response.text
    assert response.json()["stage"] == Stage.CLEARED.value
    event = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.submission_id == submission.id,
            ActivityEvent.action == "clearance.cleared_without_minimum",
        )
    ).one()
    assert event.details == {"missing": ["effective date"], "reason": "Broker confirmed by phone"}
    moved = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.submission_id == submission.id,
            ActivityEvent.action == "submission.stage_changed",
        )
    ).one()
    assert moved.details["reason"] == "without the minimum: Broker confirmed by phone"
    # The decision rests on the missing value: when it arrives, the decision is flagged.
    basis = db.scalars(
        select(DecisionBasis).where(DecisionBasis.submission_id == submission.id)
    ).one()
    [read] = [r for r in basis.facts if r["field"] == "effective_date"]
    assert read["value"] is None


def test_clearing_without_the_minimum_is_not_offered_with_a_flag_open(
    db: Session, book: Book
) -> None:
    _, later = _pair(book, "duplicate")
    later.effective_date = None
    db.flush()
    engine.run(db, later)
    names = {a.name for s in workflow.STAGES for a in s(later)}
    assert "resolve_clearance" in names and "clear_without_minimum" not in names


def test_the_not_qualifying_tab_lists_what_is_missing(
    client: TestClient, sign_in: SignIn, db: Session, book: Book
) -> None:
    submission = book.submission(book.insured(_unique("Wrenmoor Bakeries")), effective=None)
    engine.run(db, submission)
    body = client.get(
        "/api/clearance", headers=sign_in("priya"), params={"tab": "not_qualifying"}
    ).json()
    tabs = {t["key"]: t["count"] for t in body["tabs"]}
    assert tabs["not_qualifying"] == body["total"] == 1
    [row] = body["items"]
    assert row["missing"] == ["effective date"] and row["can_clear"] is True
    reader = client.get(
        "/api/clearance", headers=sign_in("ignatius"), params={"tab": "not_qualifying"}
    ).json()
    assert reader["items"][0]["can_clear"] is False


# -- amendment 1: a flag found after clearance ---------------------------------------------


@pytest.mark.parametrize(
    ("resolution", "stage_after"),
    [("carry_on", Stage.TRIAGED), ("blocked_as_duplicate", Stage.BLOCKED)],
)
def test_a_flag_found_after_clearance_is_resolved_where_the_submission_stands(
    client: TestClient, sign_in: SignIn, db: Session, book: Book,
    resolution: str, stage_after: Stage,
) -> None:  # fmt: skip
    insured = book.insured(_unique("Ollerton Freight"), "00-9300001")
    book.submission(insured, received=NOW - timedelta(days=2), stage=Stage.CLEARED)
    later = book.submission(insured, stage=Stage.TRIAGED)
    engine.run(db, later)
    assert [f.kind for f in _open(db, later)] == [ClearanceKind.DUPLICATE]
    response = _resolve(client, sign_in("priya"), later, resolution)
    assert response.status_code == 200, response.text
    assert response.json()["stage"] == stage_after.value
    assert _open(db, later) == []


def test_a_flag_cannot_be_resolved_once_ready_for_rating(
    client: TestClient, sign_in: SignIn, db: Session, book: Book
) -> None:
    insured = book.insured(_unique("Ollerton Freight"), "00-9300002")
    book.submission(insured, received=NOW - timedelta(days=2), stage=Stage.CLEARED)
    later = book.submission(insured, stage=Stage.IN_REVIEW)
    engine.run(db, later)
    later.stage = Stage.READY_FOR_RATING
    db.flush()
    assert "resolve_clearance" not in {a.name for s in workflow.STAGES for a in s(later)}
    assert _resolve(client, sign_in("priya"), later, "carry_on").status_code == 409
