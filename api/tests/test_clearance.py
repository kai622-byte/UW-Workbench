"""Clearance: matching the insured, duplicates, competing brokers, resolving flags,
clearing a submission with nothing to flag, the same insured's earlier submissions,
the renewal mark and the earlier values beside the new ones."""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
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
from sqlalchemy import func, select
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
    # Wholesale chains (whole-path B4): the same retailer through a second
    # wholesaler is flagged as such; a different retailer is a competing broker.
    expected = {
        "duplicate": "duplicate",
        "competing_broker": "competing_broker",
        "second_wholesaler": "second_wholesaler",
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
    # The submission received too early is held (generator 0.6.1).
    too_early = [s for s in dataset.submissions if s.planted == "too_early"]
    assert len(too_early) == 1
    assert found[frozenset((too_early[0].id, None))] == "too_early"
    # Nothing else in the seeded book is flagged.
    assert len(flags) == len(planted) + 2 * len(lettered) + len(too_early)


def test_the_clearance_queue_shows_each_flag_beside_its_other_submission(
    client: TestClient, sign_in: SignIn
) -> None:
    body = client.get("/api/clearance", headers=sign_in("ignatius")).json()
    tabs = {t["key"]: t["count"] for t in body["tabs"]}
    # The duplicate, the competing broker and the two wholesale cases (generator 0.6.0),
    # and two flags on each of the two submissions against a planted renewal (0.6.1); the
    # one held as too early waits on its day, in a tab of its own.
    assert tabs["waiting"] == body["total"] == len(body["items"]) == 8
    assert tabs["too_early"] == 1
    assert tabs["cleared_today"] > 0
    kinds = set()
    for row in body["items"]:
        item = row["item"]
        assert item["other"]["reference"] != row["submission"]["reference"]
        assert item["choices"] and item["why"]
        kinds.add(item["finding"]["kind"])
    assert kinds == {"duplicate", "competing_broker", "second_wholesaler"}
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
    engine.run(db, later, today=DAY)
    # More than 90 days away it is also held as too early (whole-path B2); no clash.
    assert [f.kind for f in _findings(db, later)] == [ClearanceKind.TOO_EARLY]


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


# == the depth lane: whole-path 10.3, Part B, and sanctions screening =====

DAY = date(2026, 11, 19)  # a Thursday


@pytest.fixture
def on_day(monkeypatch: pytest.MonkeyPatch) -> Callable[[date], None]:
    """Fix the organisation's today, as `app.clock` gives it, for the code under test."""
    from app import clock

    def set_day(day: date) -> None:
        monkeypatch.setattr(clock, "today", lambda db, organisation: day)

    set_day(DAY)
    return set_day


def _letter_document(book: Book, submission: Submission, received: datetime) -> Any:
    from app.enums import DocumentType
    from app.models import Document

    document = Document(
        organisation_id=book.org.id,
        submission_id=submission.id,
        type=DocumentType.BROKER_OF_RECORD_LETTER,
        filename=f"letter-{uuid.uuid4().hex[:6]}.pdf",
        content_type="application/pdf",
        storage_key=f"test/{uuid.uuid4()}",
        size_bytes=1,
        sha256="0" * 64,
    )
    book.db.add(document)
    book.db.flush()
    document.created_at = received
    book.db.flush()
    return document


def _record(client: TestClient, headers: dict[str, str], submission: Submission,
            document: Any, **more: Any) -> Any:  # fmt: skip
    body = {
        "document_id": str(document.id),
        "on_letterhead": True,
        "signed": True,
        "signed_by": "Ada Quillfeather",
        "signer_title": "President",
        "lines": list(submission.lines),
        **more,
    }
    return client.post(
        f"/api/submissions/{submission.id}/clearance/letters", headers=headers, json=body
    )


def _choices(client: TestClient, headers: dict[str, str], submission: Submission) -> list[Any]:
    found = client.get(f"/api/submissions/{submission.id}/clearance", headers=headers).json()
    open_ = [f for f in found["findings"] if f["finding"]["status"] == "open"]
    choices: list[Any] = open_[-1]["choices"]
    return choices


def test_business_days_skip_the_weekend() -> None:
    from app.clearance import business_days

    assert business_days.add(date(2026, 11, 19), 5) == date(2026, 11, 26)  # Thursday
    assert business_days.add(date(2026, 11, 21), 5) == date(2026, 11, 27)  # Saturday
    assert business_days.add(date(2026, 11, 20), 1) == date(2026, 11, 23)  # Friday
    assert business_days.add(date(2026, 11, 20), 0) == date(2026, 11, 20)


def test_the_settings_are_changed_by_the_configuration_owner_and_read_by_clearance(
    client: TestClient, sign_in: SignIn, db: Session, book: Book, on_day: Any
) -> None:
    owner = sign_in("margarethe")
    body = client.get("/api/clearance/settings", headers=owner).json()
    assert {s["key"]: s["value"] for s in body["settings"]}["window_days"] == 90
    assert body["can_edit"] is True
    refused = client.put("/api/clearance/settings", headers=owner, json={"window_days": 0})
    assert refused.status_code == 422
    changed = client.put("/api/clearance/settings", headers=owner, json={"window_days": 30})
    assert changed.status_code == 200, changed.text
    assert {s["key"]: s["value"] for s in changed.json()["settings"]}["window_days"] == 30
    assert (
        db.scalars(
            select(ActivityEvent.summary).where(
                ActivityEvent.action == "clearance.settings_changed"
            )
        )
        .one()
        .startswith("Clearance settings changed: days before the effective date")
    )
    # 45 days away is now more than the window.
    submission = book.submission(
        book.insured(_unique("Quarrystone Bakeries")), effective=DAY + timedelta(days=45)
    )
    engine.run(db, submission)
    assert [f.kind for f in _open(db, submission)] == [ClearanceKind.TOO_EARLY]


def test_too_early_is_held_until_its_window_opens_and_cleared_then(db: Session, book: Book) -> None:
    from app.clearance import window

    submission = book.submission(
        book.insured(_unique("Fennick Ropeworks")), effective=DAY + timedelta(days=120)
    )
    engine.run(db, submission, today=DAY)
    [held] = _open(db, submission)
    opens = DAY + timedelta(days=30)
    assert held.kind == ClearanceKind.TOO_EARLY
    assert held.basis["opens_on"] == opens.isoformat()
    assert submission.stage == Stage.EXTRACTED
    assert "The window opens on Dec 19, 2026" in shapes_why(held)
    window.open_windows(db, book.org, opens - timedelta(days=1))
    assert [f.kind for f in _open(db, submission)] == [ClearanceKind.TOO_EARLY]
    window.open_windows(db, book.org, opens)
    assert submission.stage == Stage.CLEARED  # type: ignore[comparison-overlap]
    assert submission.cleared_until == opens + timedelta(days=60)
    assert _open(db, submission) == []
    # Safe to run again: nothing is left to open.
    assert window.open_windows(db, book.org, opens) == {"opened": 0, "cleared": 0}


def shapes_why(finding: ClearanceFinding) -> str:
    from app.clearance import wording

    return wording.why(ClearanceKind(finding.kind), finding.basis)


def test_a_clearance_lasts_sixty_days_and_any_reply_moves_it(db: Session, book: Book) -> None:
    from app.clearance import window

    submission = book.submission(book.insured(_unique("Ollerton Glassworks")))
    engine.run(db, submission, today=DAY)
    assert submission.stage == Stage.CLEARED
    assert submission.cleared_until == DAY + timedelta(days=60)
    window.on_reply(db, submission, DAY + timedelta(days=10))
    assert submission.cleared_until == DAY + timedelta(days=70)
    window.on_reply(db, submission, DAY + timedelta(days=5))  # an older reply moves nothing
    assert submission.cleared_until == DAY + timedelta(days=70)
    assert (
        "cleared until Jan 28, 2027"
        in db.scalars(
            select(ActivityEvent.summary).where(
                ActivityEvent.submission_id == submission.id,
                ActivityEvent.action == "clearance.extended",
            )
        ).one()
    )


def test_a_follow_up_email_is_a_reply_that_keeps_the_clearance(
    db: Session, book: Book, on_day: Any
) -> None:
    from app.enums import EmailLinkRole, EmailSource
    from app.intake import pipeline
    from app.models import InboundEmail

    submission = book.submission(book.insured(_unique("Brackwater Tanneries")))
    engine.run(db, submission, today=DAY - timedelta(days=30))
    assert submission.cleared_until == DAY + timedelta(days=30)
    email = InboundEmail(
        organisation_id=book.org.id,
        message_id=f"<{uuid.uuid4()}@broker.example>",
        sender="producer@broker.example",
        recipient="submissions@workbench.example",
        subject="Re: the account",
        body="Here is the answer.",
        received_at=NOW,
        storage_key=f"test/{uuid.uuid4()}",
        size_bytes=1,
        sha256="0" * 64,
        source=EmailSource.UPLOAD,
    )
    db.add(email)
    db.flush()
    pipeline._link(db, email, submission, EmailLinkRole.FOLLOW_UP)
    assert submission.cleared_until == DAY + timedelta(days=60)


def test_a_lapsed_clearance_stops_the_clash_and_ends_nothing(
    db: Session, book: Book, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app import clock
    from app.clearance import window
    from app.enums import EventKind
    from app.models import Event
    from app.workflow import clearance as clearance_actions

    insured = book.insured(_unique("Harrowgate Kilns"), "00-7712345")
    first = book.submission(insured, broker=0, received=NOW - timedelta(days=40))
    engine.run(db, first, today=DAY - timedelta(days=40))
    assert first.cleared_until == DAY + timedelta(days=20)
    later = book.submission(insured, broker=1)
    engine.run(db, later, today=DAY)
    [flag] = _open(db, later)
    assert flag.kind == ClearanceKind.COMPETING_BROKER
    lapse_day = DAY + timedelta(days=21)
    result = window.lapse_clearances(db, book.org, lapse_day)
    assert result["lapsed"] == 1 and result["cleared_by_it"] == 1
    assert window.lapse_clearances(db, book.org, lapse_day)["lapsed"] == 0  # safe again
    assert first.stage == Stage.CLEARED  # stays open, says so
    assert window.status(first, lapse_day) == "clearance lapsed"
    assert _open(db, later) == [] and later.stage == Stage.CLEARED
    # A lapsed clearance is not escalated: there is nothing left to revoke.
    monkeypatch.setattr(clock, "today", lambda db, organisation: lapse_day)
    assert "escalate_clearance" not in {a.name for a in clearance_actions.actions(first)}
    assert db.scalars(
        select(Event.kind).where(
            Event.submission_id == first.id, Event.kind == EventKind.CLEARANCE_LAPSED
        )
    ).all() == [EventKind.CLEARANCE_LAPSED]
    # The other broker's clearance holds the insured now: a reply does not take it back.
    window.on_reply(db, first, lapse_day)
    assert window.status(first, lapse_day) == "clearance lapsed"


def test_a_reply_clears_a_lapsed_clearance_again_when_nobody_else_holds_the_insured(
    db: Session, book: Book
) -> None:
    from app.clearance import window

    submission = book.submission(
        book.insured(_unique("Fernleigh Joinery")), effective=DAY + timedelta(days=10)
    )
    engine.run(db, submission, today=DAY - timedelta(days=70))
    assert submission.cleared_until == DAY - timedelta(days=10)
    window.lapse_clearances(db, book.org, DAY)
    assert window.status(submission, DAY) == "clearance lapsed"
    window.on_reply(db, submission, DAY)
    assert submission.cleared_until == DAY + timedelta(days=60)
    assert window.status(submission, DAY) == "cleared"


def test_an_escalated_clearance_is_revoked_only_by_the_configuration_roles(
    client: TestClient, sign_in: SignIn, db: Session, book: Book, on_day: Any
) -> None:
    insured = book.insured(_unique("Calloway Saddlery"), "00-7712399")
    first = book.submission(insured, broker=0)
    engine.run(db, first, today=DAY)
    later = book.submission(insured, broker=1, received=NOW + timedelta(hours=1))
    engine.run(db, later, today=DAY)
    assert [f.kind for f in _open(db, later)] == [ClearanceKind.COMPETING_BROKER]
    path = f"/api/submissions/{first.id}/clearance"
    underwriter = sign_in("priya")
    assert (
        client.post(f"{path}/revoke", headers=underwriter, json={"reason": "x"}).status_code == 403
    )
    assert (
        client.post(f"{path}/escalate", headers=underwriter, json={"reason": ""}).status_code == 422
    )
    escalated = client.post(
        f"{path}/escalate", headers=underwriter, json={"reason": "Two replies, nothing in them"}
    )
    assert escalated.status_code == 200, escalated.text
    assert "escalate_clearance" not in {
        a["name"] for a in escalated.json()["allowed_actions"] if a["allowed"]
    }
    queue = client.get("/api/clearance", headers=sign_in("silas"), params={"tab": "escalated"})
    rows = [r for r in queue.json()["items"] if r["submission"]["id"] == str(first.id)]
    assert rows and rows[0]["can_revoke"] is True
    assert rows[0]["how"] == "Two replies, nothing in them"
    revoked = client.post(
        f"{path}/revoke", headers=sign_in("margarethe"), json={"reason": "No substance in 60 days"}
    )
    assert revoked.status_code == 200, revoked.text
    db.refresh(first)
    db.refresh(later)
    assert first.stage == Stage.CLEARED  # stays open; a person may end it
    assert first.clearance_revocation_reason == "No substance in 60 days"
    # It no longer holds the insured: the other broker's flag is withdrawn and it clears.
    assert _open(db, later) == [] and later.stage == Stage.CLEARED
    status = client.get(path, headers=underwriter).json()["status"]
    assert status["status"] == "clearance revoked" and status["revoked_by"]
    restore = f"{path}/restore"
    reason = {"reason": "Received the complete documents"}
    assert client.post(restore, headers=underwriter, json=reason).status_code == 403
    decision = sign_in("silas")
    assert client.post(restore, headers=decision, json=reason).status_code == 409
    db.refresh(first)
    assert first.clearance_revoked_at is not None
    later.stage = Stage.WITHDRAWN
    db.flush()
    assert client.post(restore, headers=decision, json={"reason": " "}).status_code == 409
    restored = client.post(restore, headers=decision, json=reason)
    assert restored.status_code == 200, restored.text
    db.refresh(first)
    assert first.stage == Stage.CLEARED
    assert first.clearance_revoked_at is None and first.clearance_escalated_at is None
    assert first.cleared_until == DAY + timedelta(days=60)
    assert client.post(restore, headers=decision, json=reason).status_code == 409


def _incumbent_case(book: Book) -> tuple[Submission, Submission]:
    """A new broker's submission against the incumbent's policy expiring on 1 Jan 2027."""
    insured, policy = _expiring(book, broker=0)
    later = book.submission(insured, broker=1, lines=("general_liability",))
    book.db.flush()
    return policy, later


def test_a_letter_missing_letterhead_or_signature_is_rejected(
    client: TestClient, sign_in: SignIn, db: Session, book: Book, on_day: Any
) -> None:
    _, later = _incumbent_case(book)
    engine.run(db, later, today=DAY)
    document = _letter_document(book, later, datetime(2026, 11, 19, 15, 0, tzinfo=UTC))
    answer = _record(client, sign_in("priya"), later, document, on_letterhead=False)
    assert answer.status_code == 200, answer.text
    [letter] = client.get(
        f"/api/submissions/{later.id}/clearance", headers=sign_in("priya")
    ).json()["letters"]
    assert letter["status"] == "rejected"
    assert letter["status_reason"] == "Rejected: not on letterhead"
    headers = sign_in("priya")
    unsigned = _letter_document(book, later, datetime(2026, 11, 19, 15, 0, tzinfo=UTC))
    assert _record(client, headers, later, unsigned, signed=False).status_code == 200
    reasons = {
        x["status_reason"]
        for x in client.get(f"/api/submissions/{later.id}/clearance", headers=headers).json()[
            "letters"
        ]
    }
    assert "Rejected: not signed" in reasons
    nameless = _letter_document(book, later, datetime(2026, 11, 19, 16, 0, tzinfo=UTC))
    assert _record(client, headers, later, nameless, signed_by="").status_code == 422
    # Received before its document arrived: no skipping the rescission window.
    backdated = _letter_document(book, later, datetime(2026, 11, 19, 17, 0, tzinfo=UTC))
    early = _record(client, headers, later, backdated, received_on="2026-11-02")
    assert early.status_code == 422


def test_the_new_broker_proceeds_only_with_an_effective_letter(
    client: TestClient, sign_in: SignIn, db: Session, book: Book, on_day: Callable[[date], None]
) -> None:
    from app.clearance import letters

    policy, later = _incumbent_case(book)
    engine.run(db, later, today=DAY)
    headers = sign_in("priya")
    new_broker = next(
        c for c in _choices(client, headers, later) if c["label"] == "The new broker proceeds"
    )
    assert new_broker["allowed"] is False
    assert "needs an effective broker of record letter" in new_broker["waits_for"]
    refused = _resolve(client, headers, later, "this_one_proceeds")
    assert refused.status_code == 422
    assert "needs an effective broker of record letter" in refused.json()["detail"]

    # Received on a Thursday: effective the next Thursday.
    document = _letter_document(book, later, datetime(2026, 11, 19, 15, 0, tzinfo=UTC))
    recorded = _record(client, headers, later, document, from_broker_id=str(book.brokers[0].id))
    assert recorded.status_code == 200, recorded.text
    letter = letters.letters_for(db, later)[0]
    assert letter.status == "pending" and letter.effective_on == date(2026, 11, 26)
    pending = next(
        c for c in _choices(client, headers, later) if c["label"] == "The new broker proceeds"
    )
    assert pending["allowed"] is False and "takes effect on Nov 26, 2026" in pending["waits_for"]

    letters.make_effective(db, book.org, date(2026, 11, 25))
    assert letter.status == "pending"
    letters.make_effective(db, book.org, date(2026, 11, 26))
    assert letter.status == "effective"
    assert letters.make_effective(db, book.org, date(2026, 11, 26)) == {"effective": 0}
    on_day(date(2026, 11, 26))
    allowed = next(
        c for c in _choices(client, headers, later) if c["label"] == "The new broker proceeds"
    )
    assert allowed["allowed"] is True and allowed["waits_for"] is None
    done = _resolve(client, headers, later, "this_one_proceeds", "The insured's letter took effect")
    assert done.status_code == 200, done.text
    db.refresh(later)
    db.refresh(policy)
    assert later.stage == Stage.CLEARED
    assert policy.stage == Stage.BOUND  # the bound policy itself is never changed


def test_a_rescinding_letter_inside_the_window_rescinds_and_after_it_is_too_late(
    client: TestClient, sign_in: SignIn, db: Session, book: Book, on_day: Callable[[date], None]
) -> None:
    _, later = _incumbent_case(book)
    engine.run(db, later, today=DAY)
    headers = sign_in("priya")
    document = _letter_document(book, later, datetime(2026, 11, 16, 15, 0, tzinfo=UTC))
    assert _record(client, headers, later, document).status_code == 200
    [letter] = client.get(f"/api/submissions/{later.id}/clearance", headers=headers).json()[
        "letters"
    ]
    assert letter["effective_on"] == "2026-11-23"
    rescinding = _letter_document(book, later, datetime(2026, 11, 18, 9, 0, tzinfo=UTC))
    path = f"/api/submissions/{later.id}/clearance/letters/{letter['id']}/rescind"
    body = {"document_id": str(rescinding.id)}
    early = client.post(path, headers=headers, json={**body, "received_on": "2026-11-15"})
    assert early.status_code == 422  # before the letter itself arrived
    on_day(date(2026, 11, 23))
    late = client.post(path, headers=headers, json={**body, "received_on": "2026-11-23"})
    assert late.status_code == 422
    assert late.json()["detail"].startswith("Too late: the letter took effect on Nov 23, 2026")
    done = client.post(path, headers=headers, json={**body, "received_on": "2026-11-18"})
    assert done.status_code == 200, done.text
    [letter] = client.get(f"/api/submissions/{later.id}/clearance", headers=headers).json()[
        "letters"
    ]
    assert letter["status"] == "rescinded"


def test_a_rescinding_letter_may_come_on_the_incumbents_own_file(
    client: TestClient, sign_in: SignIn, db: Session, book: Book, on_day: Any
) -> None:
    insured = book.insured(_unique("Thornbury Glass"), "00-7715001")
    first = book.submission(insured, broker=0)
    engine.run(db, first, today=DAY)
    later = book.submission(insured, broker=1, received=NOW + timedelta(hours=1))
    engine.run(db, later, today=DAY)
    headers = sign_in("priya")
    document = _letter_document(book, later, datetime(2026, 11, 16, 15, 0, tzinfo=UTC))
    assert _record(client, headers, later, document).status_code == 200
    [letter] = client.get(f"/api/submissions/{later.id}/clearance", headers=headers).json()[
        "letters"
    ]
    on_first = _letter_document(book, first, datetime(2026, 11, 18, 9, 0, tzinfo=UTC))
    done = client.post(
        f"/api/submissions/{later.id}/clearance/letters/{letter['id']}/rescind",
        headers=headers,
        json={"document_id": str(on_first.id), "received_on": "2026-11-18"},
    )
    assert done.status_code == 200, done.text


def test_a_letter_displaces_only_the_lines_it_names(
    client: TestClient, sign_in: SignIn, db: Session, book: Book, on_day: Any
) -> None:
    from app.clearance import letters

    insured, _ = _expiring(book, broker=0)
    policy = db.scalars(select(Submission).where(Submission.insured_id == insured.id)).one()
    policy.lines = ["general_liability", "property"]
    later = book.submission(insured, broker=1, lines=("general_liability", "property"))
    engine.run(db, later, today=DAY)
    headers = sign_in("priya")
    document = _letter_document(book, later, datetime(2026, 11, 2, 15, 0, tzinfo=UTC))
    assert _record(client, headers, later, document, lines=["general_liability"]).status_code == 200
    letters.make_effective(db, book.org, DAY)
    choice = next(
        c for c in _choices(client, headers, later) if c["label"] == "The new broker proceeds"
    )
    assert choice["allowed"] is False
    assert choice["waits_for"] == (
        f"The letter for {book.brokers[1].name} covers general liability only; the flag is"
        " about general liability and property"
    )


def test_the_cleared_broker_is_displaced_only_with_a_letter(
    client: TestClient, sign_in: SignIn, db: Session, book: Book, on_day: Any
) -> None:
    insured = book.insured(_unique("Penhallow Mills"), "00-7713001")
    first = book.submission(insured, broker=0)
    engine.run(db, first, today=DAY)
    assert first.stage == Stage.CLEARED
    later = book.submission(insured, broker=1, received=NOW + timedelta(hours=1))
    engine.run(db, later, today=DAY)
    choices = {c["resolution"]: c for c in _choices(client, sign_in("priya"), later)}
    assert choices["this_one_proceeds"]["allowed"] is False
    assert "the cleared broker" in choices["this_one_proceeds"]["waits_for"]
    assert choices["the_other_proceeds"]["allowed"] is True
    assert choices["carry_on"]["allowed"] is True
    first.stage = Stage.READY_FOR_RATING
    first.cleared_until = DAY - timedelta(days=1)
    db.flush()
    headers = sign_in("priya")
    choice = next(
        c for c in _choices(client, headers, later) if c["resolution"] == "this_one_proceeds"
    )
    assert choice["allowed"] is False and "ready for rating" in choice["waits_for"]
    refused = _resolve(client, headers, later, "this_one_proceeds")
    assert refused.status_code == 422
    assert refused.json()["detail"] == choice["waits_for"]
    db.refresh(first)
    assert first.stage == Stage.READY_FOR_RATING


def _wholesale(book: Book) -> tuple[Broker, Broker, Broker, Broker]:
    from app.enums import BrokerKind

    first, second, retail, other_retail = (book.brokers[i] for i in (5, 6, 0, 1))
    first.kind = second.kind = BrokerKind.WHOLESALER
    book.db.flush()
    return first, second, retail, other_retail


def test_the_same_retailer_through_a_second_wholesaler_is_flagged(
    client: TestClient, sign_in: SignIn, db: Session, book: Book, on_day: Any
) -> None:
    _, _, retail, _ = _wholesale(book)
    insured = book.insured(_unique("Tolland Ironworks"), "00-7714001")
    first = book.submission(insured, broker=5)
    first.retail_broker_id = retail.id
    later = book.submission(insured, broker=6, received=NOW + timedelta(hours=1))
    later.retail_broker_id = retail.id
    db.flush()
    engine.run(db, first, today=DAY)
    engine.run(db, later, today=DAY)
    [flag] = _open(db, later)
    assert flag.kind == ClearanceKind.SECOND_WHOLESALER
    item = client.get(f"/api/submissions/{later.id}/clearance", headers=sign_in("priya")).json()[
        "findings"
    ][0]
    assert item["why"].startswith(f"Same retailer through a second wholesaler: {retail.name}")
    assert item["choices"][0]["label"] == "Block this one (suggested)"
    assert _resolve(client, sign_in("priya"), later, "blocked_as_duplicate").status_code == 200
    db.refresh(later)
    assert later.stage == Stage.BLOCKED


def test_a_different_retailer_is_a_competing_broker_and_the_same_one_a_duplicate(
    db: Session, book: Book
) -> None:
    _, _, retail, other_retail = _wholesale(book)
    insured = book.insured(_unique("Ashcombe Looms"), "00-7714002")
    first = book.submission(insured, broker=5)
    first.retail_broker_id = retail.id
    competing = book.submission(insured, broker=5, received=NOW + timedelta(hours=1))
    competing.retail_broker_id = other_retail.id
    db.flush()
    engine.run(db, first, today=DAY)
    engine.run(db, competing, today=DAY)
    assert [f.kind for f in _open(db, competing)] == [ClearanceKind.COMPETING_BROKER]
    repeat = book.submission(insured, broker=5, received=NOW + timedelta(hours=2))
    repeat.retail_broker_id = retail.id
    db.flush()
    engine.run(db, repeat, today=DAY)
    kinds = {(f.kind, f.other_submission_id) for f in _open(db, repeat)}
    assert (ClearanceKind.DUPLICATE, first.id) in kinds


def test_a_competing_broker_is_per_term(db: Session, book: Book) -> None:
    insured = book.insured(_unique("Wexcombe Forges"), "00-7714003")
    first = book.submission(insured, broker=0, effective=date(2026, 12, 1))
    engine.run(db, first, today=DAY)
    other_term = book.submission(
        insured, broker=1, effective=date(2027, 2, 5), received=NOW + timedelta(hours=1)
    )
    engine.run(db, other_term, today=DAY)
    assert _open(db, other_term) == []  # 66 days apart: another term (A-P8)
    same_term = book.submission(
        insured, broker=2, effective=date(2027, 1, 20), received=NOW + timedelta(hours=2)
    )
    engine.run(db, same_term, today=DAY)
    assert {(f.kind, f.other_submission_id) for f in _open(db, same_term)} >= {
        (ClearanceKind.COMPETING_BROKER, first.id)
    }


def _near_match(book: Book) -> Submission:
    """A submission whose insured reads close to a name on the synthetic sanctions list."""
    insured = book.insured(f"Karvella Shipping Holding {uuid.uuid4().hex[:2].upper()} LLC")
    insured.legal_name = "Karvella Shipping Holding LLC"
    book.db.flush()
    return book.submission(insured)


def test_a_possible_sanctions_match_holds_the_hand_off_until_a_person_decides(
    client: TestClient, sign_in: SignIn, db: Session, book: Book, on_day: Any
) -> None:
    from app.enums import EventKind
    from app.models import Event

    submission = _near_match(book)
    engine.run(db, submission, today=DAY)
    assert submission.stage == Stage.CLEARED  # a match holds the hand-off, not clearance
    assert any(a["code"] == "sanctions_match" for a in submission.attention)
    assert db.scalars(
        select(Event.kind).where(
            Event.submission_id == submission.id, Event.kind == EventKind.SANCTIONS_SCREENED
        )
    ).all()
    submission.stage = Stage.IN_REVIEW
    db.flush()
    headers = sign_in("priya")

    def actions() -> dict[str, Any]:
        detail = client.get(f"/api/submissions/{submission.id}", headers=headers).json()
        return {a["name"]: a for a in detail["allowed_actions"]}

    from app.clearance import holds

    # The hand-off is refused, saying why (not left out, which would read as the role's).
    assert actions()["hand_off"]["reason"] == holds.SANCTIONS
    assert "resolve_sanctions_match" in actions()
    body = client.get(f"/api/submissions/{submission.id}/clearance", headers=headers).json()
    [match] = body["sanctions"]
    assert match["matched_name"] == "Karvella Shipping Holdings Ltd."
    assert match["synthetic"] is True and match["closeness"] > 0.9
    assert body["screening"]["synthetic"] is True
    queue = client.get("/api/clearance", headers=headers, params={"tab": "sanctions"}).json()
    assert str(submission.id) in {r["submission"]["id"] for r in queue["items"]}
    path = f"/api/submissions/{submission.id}/clearance/sanctions/{match['id']}/resolve"
    assert (
        client.post(
            path, headers=headers, json={"resolution": "not_a_match", "reason": ""}
        ).status_code
        == 422
    )
    done = client.post(
        path,
        headers=headers,
        json={"resolution": "not_a_match", "reason": "Other country, other trade"},
    )
    assert done.status_code == 200, done.text
    assert actions()["hand_off"]["reason"] != holds.SANCTIONS
    db.refresh(submission)
    assert submission.stage == Stage.IN_REVIEW  # nothing is ended by the system
    assert not any(a["code"] == "sanctions_match" for a in submission.attention)


def test_a_confirmed_match_stays_on_the_file_and_ends_nothing(
    client: TestClient, sign_in: SignIn, db: Session, book: Book, on_day: Any
) -> None:
    from app.clearance import sanctions

    submission = _near_match(book)
    engine.run(db, submission, today=DAY)
    [match] = sanctions.matches(db, submission)
    answer = client.post(
        f"/api/submissions/{submission.id}/clearance/sanctions/{match.id}/resolve",
        headers=sign_in("priya"),
        json={"resolution": "confirmed_match", "reason": "Same address as the listed entity"},
    )
    assert answer.status_code == 200, answer.text
    db.refresh(submission)
    assert submission.stage == Stage.CLEARED
    [note] = [a for a in submission.attention if a["code"] == "sanctions_match"]
    assert note["message"].startswith("Confirmed sanctions match: Karvella Shipping Holding LLC")


def test_a_changed_or_added_name_is_screened_again_and_only_then(db: Session, book: Book) -> None:
    from app.clearance import sanctions
    from app.enums import NamedInsuredRelation
    from app.models import NamedInsured, OutsideDataResult

    submission = book.submission(book.insured(_unique("Lindqvist Freight")))
    engine.run(db, submission, today=DAY)

    def screenings() -> int:
        return len(
            db.scalars(
                select(OutsideDataResult.id).where(
                    OutsideDataResult.submission_id == submission.id,
                    OutsideDataResult.source == "sanctions",
                )
            ).all()
        )

    assert screenings() == 1 and sanctions.matches(db, submission) == []
    assert sanctions.screen(db, submission) is False  # the same names: not again
    db.add(
        NamedInsured(
            organisation_id=book.org.id,
            submission_id=submission.id,
            name="Karvella Shipping Holding LLC",
            relation=NamedInsuredRelation.AFFILIATE,
        )
    )
    db.flush()
    assert sanctions.screen(db, submission) is True
    assert screenings() == 2
    [match] = sanctions.matches(db, submission)
    assert match.named_insured_id is not None and match.resolution is None


def test_the_seed_shows_the_planted_clearance_cases(db: Session, dataset: Dataset) -> None:
    from app.clearance import letters, sanctions, window
    from app.enums import LetterStatus

    by_kind: dict[str, list[Any]] = {}
    for s in dataset.submissions:
        if s.planted:
            by_kind.setdefault(s.planted, []).append(db.get_one(Submission, s.id))
    [too_early] = by_kind["too_early"]
    assert [f.kind for f in _open(db, too_early)] == [ClearanceKind.TOO_EARLY]
    [lapsed] = by_kind["clearance_lapse"]
    assert lapsed.cleared_until is not None and lapsed.cleared_until < dataset.as_of
    assert window.status(lapsed, dataset.as_of) == "clearance lapsed"
    assert db.scalars(
        select(ActivityEvent.id).where(
            ActivityEvent.submission_id == lapsed.id, ActivityEvent.action == "clearance.lapsed"
        )
    ).one()
    statuses = sorted(
        str(letter.status)
        for s in by_kind["broker_of_record_letter"]
        for letter in letters.letters_for(db, s)
        if letter.submission_id == s.id
    )
    assert statuses == [LetterStatus.EFFECTIVE, LetterStatus.PENDING]
    # The third letter waits on the competing broker's file for a person to record.
    [competing] = by_kind["competing_broker"]
    assert len(letters.documents(db, competing)) == 1
    [near] = by_kind["sanctions_near_match"]
    assert sanctions.match_open(near) and near.stage != Stage.READY_FOR_RATING


def test_clearance_writes_its_items_in_the_brief(
    db: Session, book: Book, person: Callable[[Any], Any]
) -> None:
    from app.clearance import brief, window
    from app.enums import RoleKey
    from app.tick import brief as briefs

    underwriter, owner = person(RoleKey.UNDERWRITER), person(RoleKey.CONFIGURATION_OWNER)
    lapsing = book.submission(
        book.insured(_unique("Marchbank Cooperage")), effective=DAY + timedelta(days=5)
    )
    engine.run(db, lapsing, today=DAY - timedelta(days=70))
    assert lapsing.stage == Stage.CLEARED
    lapsing.assigned_underwriter_id = underwriter.id
    escalated = book.submission(book.insured(_unique("Pellow Saddlery")))
    engine.run(db, escalated, today=DAY)
    for s in (lapsing, escalated):  # an escalation that lapses is no longer listed
        s.clearance_escalated_at = NOW
        s.clearance_escalated_by_user_id = underwriter.id
        s.clearance_escalation_reason = "Nothing in the replies"
    db.flush()
    as_of = date(2026, 11, 23)  # a Monday
    window.lapse_clearances(db, book.org, as_of)
    for _ in range(2):  # safe to run again
        briefs.write_briefs(db, book.org, as_of)
        brief.add_to_briefs(db, book.org, as_of)
    mine = briefs.latest_for(db, underwriter.id, as_of)
    assert mine is not None
    kinds = [i["kind"] for i in mine.items if i.get("source") == "clearance"]
    assert kinds.count("clearance_lapsed") == 1
    theirs = briefs.latest_for(db, owner.id, as_of)
    assert theirs is not None
    listed = [i["reference"] for i in theirs.items if i["kind"] == "clearance_escalated"]
    assert listed.count(escalated.reference) == 1
    assert lapsing.reference not in listed


# -- review fixes -------------------------------------------------------


def test_hiding_a_sanctions_match_elsewhere_does_not_lift_the_hold(
    client: TestClient, sign_in: SignIn, db: Session, book: Book, on_day: Any
) -> None:
    from app.clearance import holds, sanctions

    submission = _near_match(book)
    engine.run(db, submission, today=DAY)
    submission.stage = Stage.IN_REVIEW
    db.flush()
    [match] = sanctions.matches(db, submission)
    hidden = client.post(
        f"/api/submissions/{submission.id}/outside/findings/{match.id}/hide",
        headers=sign_in("priya"),
        json={"hidden": True, "reason": "Not ours"},
    )
    assert hidden.status_code in (200, 409), hidden.text
    db.expire_all()
    assert holds.hand_off_held(db.get_one(Submission, submission.id))


def test_the_first_named_insureds_own_name_is_screened(db: Session, book: Book) -> None:
    from app.clearance import sanctions
    from app.enums import NamedInsuredRelation
    from app.models import NamedInsured

    submission = book.submission(book.insured(_unique("Lindale Shipping")))
    db.add(
        NamedInsured(
            organisation_id=book.org.id,
            submission_id=submission.id,
            name="Karvella Shipping Holding LLC",
            relation=NamedInsuredRelation.FIRST_NAMED,
        )
    )
    db.flush()
    assert "Karvella Shipping Holding LLC" in [n for n, _ in sanctions.names(db, submission)]


def test_an_unscreened_file_holds_the_hand_off_until_the_daily_run_screens_it(
    db: Session, book: Book, on_day: Any
) -> None:
    from app.clearance import holds, sanctions

    submission = book.submission(book.insured(_unique("Quenby Tiles")), stage=Stage.IN_REVIEW)
    submission.cleared_until = DAY + timedelta(days=30)
    db.flush()
    assert holds.hand_off_held(submission)  # not screened is not "no match"
    sanctions.screen_due(db, book.org, DAY)
    assert not holds.hand_off_held(submission)


def test_a_lapsed_or_revoked_clearance_holds_the_hand_off(
    db: Session, book: Book, on_day: Callable[[date], None]
) -> None:
    from app.clearance import holds, sanctions

    submission = book.submission(book.insured(_unique("Ravelston Mills")), stage=Stage.IN_REVIEW)
    submission.cleared_until = DAY + timedelta(days=10)
    db.flush()
    sanctions.screen(db, submission)
    assert not holds.hand_off_held(submission)
    on_day(DAY + timedelta(days=11))
    assert holds.hand_off_held(submission)


def test_a_dropped_line_does_not_make_the_broker_incumbent(db: Session, book: Book) -> None:
    insured = book.insured(_unique("Pine Yard"))
    old = book.submission(insured, stage=Stage.BOUND)
    old.expiration_date = DAY
    old.lines = ["general_liability", "commercial_auto"]
    old.dropped_lines = [{"line": "commercial_auto"}]
    new = book.submission(insured, broker=1, effective=DAY)
    new.lines = ["commercial_auto"]
    assert engine.incumbent_policy(new, [old], 30) is None
    new.lines = ["general_liability"]
    assert engine.incumbent_policy(new, [old], 30) is old


def test_restoring_a_dropped_line_cannot_take_it_from_another_broker(
    db: Session, book: Book, client: TestClient, sign_in: SignIn, on_day: Any
) -> None:
    insured = book.insured(_unique("Pine Workshop"))
    first = book.submission(
        insured, stage=Stage.TRIAGED, lines=("general_liability", "commercial_auto")
    )
    first.cleared_until = DAY + timedelta(days=30)
    later = book.submission(
        insured, broker=1, lines=("commercial_auto",), received=NOW + timedelta(hours=1)
    )
    db.flush()
    engine.run(db, later, today=DAY)
    assert [f.kind for f in _open(db, later)] == [ClearanceKind.COMPETING_BROKER]
    manager = sign_in("constance")
    dropped = client.post(
        f"/api/submissions/{first.id}/triage/drop-line",
        headers=manager,
        json={"line": "commercial_auto", "reason": "Placed elsewhere"},
    )
    assert dropped.status_code == 200, dropped.text
    db.refresh(later)
    assert later.stage == Stage.CLEARED
    response = client.post(
        f"/api/submissions/{first.id}/triage/restore-line",
        headers=manager,
        json={"line": "commercial_auto"},
    )
    assert response.status_code == 409 and later.reference in response.json()["detail"]
    db.refresh(first)
    assert first.lines == ["general_liability", "commercial_auto"]
    assert first.active_lines == ["general_liability"]


def test_a_reply_does_not_take_the_insured_back_from_another_brokers_clearance(
    db: Session, book: Book
) -> None:
    from app.clearance import window

    insured = book.insured(_unique("Ashworth Pottery"), "00-7716001")
    first = book.submission(
        insured, broker=0, received=NOW - timedelta(days=70), effective=DAY + timedelta(days=10)
    )
    engine.run(db, first, today=DAY - timedelta(days=70))
    lapse_day = DAY - timedelta(days=5)
    window.lapse_clearances(db, book.org, lapse_day)
    later = book.submission(insured, broker=1, effective=DAY + timedelta(days=10))
    engine.run(db, later, today=DAY)
    assert later.stage == Stage.CLEARED  # the lapsed one no longer holds the insured
    before = first.cleared_until
    window.on_reply(db, first, DAY)
    assert first.cleared_until == before
    assert window.status(first, DAY) == "clearance lapsed"
    later.stage = Stage.READY_FOR_RATING
    db.flush()
    window.on_reply(db, first, DAY)
    assert first.cleared_until == before


def test_an_unknown_retailer_is_never_the_same_retailer(db: Session, book: Book) -> None:
    _, _, retail, _ = _wholesale(book)
    insured = book.insured(_unique("Gorsedale Kilns"), "00-7716002")
    first = book.submission(insured, broker=5)
    first.retail_broker_id = retail.id
    unknown = book.submission(insured, broker=5, received=NOW + timedelta(hours=1))
    db.flush()
    engine.run(db, first, today=DAY)
    engine.run(db, unknown, today=DAY)
    [flag] = _open(db, unknown)
    assert flag.kind == ClearanceKind.COMPETING_BROKER  # not a duplicate: a person looks
    assert flag.basis["this_retailer"] == "an unknown retailer"


def test_sanctions_findings_are_not_read_for_the_playbook(db: Session, book: Book) -> None:
    from app.guide import spotting

    submission = _near_match(book)
    engine.run(db, submission, today=DAY)
    assert spotting.findings(db, submission) == []


# -- Codex round 1 ------------------------------------------------------


def test_deciding_a_match_is_offered_only_when_there_is_one(db: Session, book: Book) -> None:
    from app.clearance import holds, sanctions
    from app.workflow import clearance as clearance_actions

    submission = book.submission(book.insured(_unique("Hollins Weaving")), stage=Stage.IN_REVIEW)
    submission.cleared_until = DAY + timedelta(days=30)
    db.flush()
    assert holds.hand_off_held(submission)  # not screened yet
    names = {a.name for a in clearance_actions.actions(submission)}
    assert "resolve_sanctions_match" not in names
    sanctions.screen(db, submission)
    assert "resolve_sanctions_match" not in {a.name for a in clearance_actions.actions(submission)}


def test_a_rescinding_letter_cannot_be_backdated_before_its_document(
    client: TestClient, sign_in: SignIn, db: Session, book: Book, on_day: Callable[[date], None]
) -> None:
    _, later = _incumbent_case(book)
    engine.run(db, later, today=DAY)
    headers = sign_in("priya")
    document = _letter_document(book, later, datetime(2026, 11, 16, 15, 0, tzinfo=UTC))
    assert _record(client, headers, later, document).status_code == 200
    [letter] = client.get(f"/api/submissions/{later.id}/clearance", headers=headers).json()[
        "letters"
    ]
    on_day(date(2026, 11, 24))
    arrived_late = _letter_document(book, later, datetime(2026, 11, 24, 9, 0, tzinfo=UTC))
    answer = client.post(
        f"/api/submissions/{later.id}/clearance/letters/{letter['id']}/rescind",
        headers=headers,
        json={"document_id": str(arrived_late.id), "received_on": "2026-11-18"},
    )
    assert answer.status_code == 422
    assert "before its document arrived" in answer.json()["detail"]


def test_a_match_hidden_elsewhere_is_retired_when_the_name_is_corrected(
    db: Session, book: Book, on_day: Any
) -> None:
    from app.clearance import holds, sanctions

    submission = _near_match(book)
    engine.run(db, submission, today=DAY)
    [match] = sanctions.matches(db, submission)
    match.hidden, match.hidden_reason = True, "Not ours"
    from app.models import User

    match.hidden_by_user_id = db.scalars(select(User.id)).first()
    db.flush()
    assert sanctions.matches(db, submission)  # still counts: hidden elsewhere
    submission.insured.legal_name = "Lindqvist Freight Partners LLC"
    db.flush()
    assert sanctions.screen(db, submission)
    assert sanctions.matches(db, submission) == []
    assert not holds.hand_off_held(submission)


# -- OFAC's lists (depth contract section 21) ------------------------------------------------

OFAC_FIXTURES = Path(__file__).parent / "fixtures" / "ofac"


class OfacLists:
    """OFAC's lists answering, from invented rows laid out as OFAC's are, in a store of
    the test's own. `hold` keeps a publication under the dates given."""

    def __init__(self, store: Any) -> None:
        self.store = store

    def hold(
        self,
        sdn: date = date(2026, 11, 2),
        consolidated: date = date(2026, 10, 28),
        *,
        add: tuple[str, ...] = (),
        drop: tuple[int, ...] = (),
    ) -> Any:
        """`add` invented rows to the SDN list, or `drop` its entries by number."""
        from app.outside import ofac
        from app.outside import sanctions as source

        files = {name: (OFAC_FIXTURES / name).read_bytes() for name in ofac.FILES}
        rows = [
            r
            for r in files["SDN.CSV"].decode().replace("\x1a", "").splitlines()
            if r and int(r.split(",")[0]) not in drop
        ]
        rows += list(add)
        files["SDN.CSV"] = ("\r\n".join(rows) + "\r\n\x1a").encode()
        files["ALT.CSV"] = (
            "".join(
                line + "\r\n"
                for line in files["ALT.CSV"].decode().replace("\x1a", "").splitlines()
                if line and int(line.split(",")[0]) not in drop
            )
            + "\x1a"
        ).encode()
        consolidated_count = ofac.dated(
            (OFAC_FIXTURES / "CONSOLIDATED.XML").read_bytes(), "CONSOLIDATED.XML"
        ).entries
        # Each publication's content of its own, as OFAC's would be, through an invented remark.
        files["SDN.CSV"] = files["SDN.CSV"].replace(
            b"Invented entry for tests.", f"Invented entry for tests, {sdn}.".encode()
        )
        dated = {
            "sdn": ofac.Dated(sdn, len(rows)),
            "consolidated": ofac.Dated(consolidated, consolidated_count),
        }
        return source.register(files, dated, self.store)[1]


@pytest.fixture
def ofac_lists(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[OfacLists]:
    """The setting on, outside the seed (which runs with listeners off), and no copy held
    until the test holds one."""
    from app import listeners
    from app.config import get_settings
    from app.outside import sanctions as source
    from app.storage import LocalStore

    store = LocalStore(tmp_path)
    monkeypatch.setattr(source, "get_store", lambda: store)
    monkeypatch.setattr(source, "_hint", 0)
    monkeypatch.setattr(listeners, "mode", "inline")
    monkeypatch.setenv("LIVE_SANCTIONS_LISTS", "true")
    get_settings.cache_clear()
    source.forget()
    yield OfacLists(store)
    monkeypatch.setenv("LIVE_SANCTIONS_LISTS", "false")  # as the suite has it (conftest)
    get_settings.cache_clear()
    source.forget()


def _screenings(db: Session, submission: Submission) -> list[Any]:
    from app.models import OutsideDataResult

    return list(
        db.scalars(
            select(OutsideDataResult)
            .where(
                OutsideDataResult.submission_id == submission.id,
                OutsideDataResult.source == "sanctions",
            )
            .order_by(OutsideDataResult.requested_at)
        )
    )


def _log(db: Session, submission: Submission) -> list[str]:
    return list(
        db.scalars(
            select(ActivityEvent.summary)
            .where(
                ActivityEvent.submission_id == submission.id,
                ActivityEvent.action.in_(["sanctions.screened", "sanctions.not_screened"]),
            )
            .order_by(ActivityEvent.occurred_at)
        )
    )


def test_ofacs_lists_answer_a_possible_match_with_its_entry(
    client: TestClient, sign_in: SignIn, db: Session, book: Book, on_day: Any, ofac_lists: OfacLists
) -> None:
    from app.clearance import holds, sanctions

    ofac_lists.hold()
    submission = book.submission(book.insured("Ashgrove Penhallow Traders LLC"))
    engine.run(db, submission, today=DAY)
    assert submission.stage == Stage.CLEARED  # a match holds the hand-off, not clearance
    [result] = _screenings(db, submission)
    assert result.connector == "ofac-lists" and result.synthetic is False
    [match] = sanctions.matches(db, submission)
    assert match.matched_name == "PENHALLOW ASHGROVE TRADING HOUSE"
    assert match.details["matched"] == "ASHGROVE PENHALLOW TRADERS"
    assert match.source_reference == "OFAC's SDN list, published Nov 2, 2026, entry 990005"
    [note] = [a for a in submission.attention if a["code"] == "sanctions_match"]
    assert "on OFAC's SDN list, published Nov 2, 2026" in note["message"]
    [logged] = _log(db, submission)
    assert logged == (
        "Screened 1 name against OFAC's SDN list, published Nov 2, 2026, and its consolidated"
        " list, published Oct 28, 2026: 1 possible match open"
    )
    submission.stage = Stage.IN_REVIEW
    submission.cleared_until = DAY + timedelta(days=30)
    db.flush()
    assert holds.reason(submission) == holds.SANCTIONS
    headers = sign_in("priya")
    body = client.get(f"/api/submissions/{submission.id}/clearance", headers=headers).json()
    assert body["screening"]["synthetic"] is False
    assert body["screening"]["answered_by"].startswith("OFAC's SDN list, published Nov 2, 2026")
    [shown] = body["sanctions"]
    assert (shown["kind"], shown["list_name"], shown["number"], shown["published"]) == (
        "entity",
        "OFAC's SDN list, published Nov 2, 2026",
        990005,
        "2026-11-02",
    )
    assert shown["programmes"] == ["TESTPROG-A", "TESTPROG-C"]
    assert (shown["alternate_type"], shown["alternate_name"]) == (
        "n.k.a.",
        "ASHGROVE PENHALLOW TRADERS",
    )
    assert shown["country"] is None and shown["listed_on"] is None
    queue = client.get("/api/clearance", headers=headers, params={"tab": "sanctions"}).json()
    assert {t["key"]: t["label"] for t in queue["tabs"]}["sanctions"] == "OFAC"
    assert str(submission.id) in {r["submission"]["id"] for r in queue["items"]}


def test_with_no_copy_held_the_screening_fails_and_counts_as_not_screened(
    client: TestClient, sign_in: SignIn, db: Session, book: Book, on_day: Any, ofac_lists: OfacLists
) -> None:
    from app.clearance import holds, sanctions
    from app.enums import OutsideStatus

    submission = book.submission(book.insured(_unique("Thornbury Glassworks")))
    engine.run(db, submission, today=DAY)
    [result] = _screenings(db, submission)
    assert result.status == OutsideStatus.FAILED and result.connector == "ofac-lists"
    assert result.synthetic is False  # the stand-in never fills in
    assert not sanctions.screened(db, submission) and not sanctions.match_open(submission)
    submission.stage = Stage.IN_REVIEW
    submission.cleared_until = DAY + timedelta(days=30)
    db.flush()
    assert (holds.reason(submission) or "").startswith(holds.NOT_SCREENED)
    [note] = [a for a in submission.attention if a["code"] == "sanctions_match"]
    assert note["message"] == (
        "Not screened: OFAC's lists have not been downloaded yet. The hand-off waits until"
        " the names are screened"
    )
    assert _log(db, submission) == [
        "OFAC screening of 1 name not done: OFAC's lists have not been downloaded yet"
    ]
    body = client.get(f"/api/submissions/{submission.id}/clearance", headers=sign_in("priya"))
    screening = body.json()["screening"]
    assert screening["not_screened"] == (
        "OFAC's lists have not been downloaded yet. The daily run screens the names once"
        " OFAC's lists are held."
    )
    assert sanctions.screen(db, submission) is False  # not stored again while none is held
    ofac_lists.hold()
    sanctions.screen_due(db, book.org, DAY)
    assert sanctions.screened(db, submission) and not holds.hand_off_held(submission)
    assert not any(a["code"] == "sanctions_match" for a in submission.attention)


def test_switched_on_the_tick_screens_the_stand_ins_files_against_ofacs_lists(
    db: Session, book: Book, on_day: Any, ofac_lists: OfacLists, person: Callable[[Any], Any]
) -> None:
    from app import listeners
    from app.clearance import sanctions
    from app.enums import RoleKey, SanctionsResolution
    from app.models import OutsideFinding

    with listeners.off():  # as the seed screens: the stand-in answers
        open_match = _near_match(book)
        engine.run(db, open_match, today=DAY)
        decided = _near_match(book)
        engine.run(db, decided, today=DAY)
    [stand_in_match] = sanctions.matches(db, decided)
    sanctions.resolve(
        db,
        decided,
        stand_in_match,
        SanctionsResolution.NOT_A_MATCH,
        "Another trade",
        person(RoleKey.UNDERWRITER),
    )
    ofac_lists.hold()
    sanctions.screen_due(db, book.org, DAY)
    for submission in (open_match, decided):
        assert [r.connector for r in _screenings(db, submission)][-1] == "ofac-lists"
    assert sanctions.undecided(db, open_match) == []
    db.refresh(stand_in_match)
    assert stand_in_match.resolution == SanctionsResolution.NOT_A_MATCH
    assert not stand_in_match.hidden  # a decided match stays on the file
    set_aside = db.scalars(
        select(OutsideFinding).where(OutsideFinding.result_id == _screenings(db, open_match)[0].id)
    ).one()
    assert set_aside.hidden and set_aside.hidden_reason == "Screened against OFAC's lists"
    assert _log(db, open_match)[-1].startswith("Screened 1 name against OFAC's SDN list,")


def test_a_newer_publication_screens_open_files_again_and_not_after_the_hand_off(
    db: Session, book: Book, on_day: Any, ofac_lists: OfacLists, person: Callable[[Any], Any]
) -> None:
    from app.clearance import sanctions
    from app.enums import RoleKey, SanctionsResolution
    from app.models import OutsideFinding

    ofac_lists.hold()
    open_file = book.submission(book.insured("Velmora Tidewater Shippers"))
    engine.run(db, open_file, today=DAY)
    handed_off = book.submission(book.insured(_unique("Wrexley Cordage")))
    engine.run(db, handed_off, today=DAY)
    handed_off.stage = Stage.READY_FOR_RATING
    db.flush()
    [match] = sanctions.matches(db, open_file)
    sanctions.resolve(
        db, open_file, match, SanctionsResolution.NOT_A_MATCH, "Other owners",
        person(RoleKey.UNDERWRITER),
    )  # fmt: skip
    newer = ofac_lists.hold(sdn=date(2026, 11, 9))
    assert sanctions.screen_due(db, book.org, DAY)["publication"] == newer.publication
    [_, second] = _screenings(db, open_file)
    assert second.payload["publication"] == newer.publication
    assert len(_screenings(db, handed_off)) == 1  # nothing after the hand-off
    # The decided match is not asked again: no second finding, and the first stays.
    assert (
        db.scalars(select(OutsideFinding).where(OutsideFinding.result_id == second.id)).all() == []
    )
    db.refresh(match)
    assert match.resolution == SanctionsResolution.NOT_A_MATCH and not match.hidden
    assert sanctions.undecided(db, open_file) == []
    assert sanctions.screen_due(db, book.org, DAY)["screened"] == 0  # safe again


def test_the_stand_in_is_called_ofac_screening_and_says_it_is_not_ofacs(
    client: TestClient, sign_in: SignIn, db: Session, book: Book, on_day: Any
) -> None:
    submission = _near_match(book)
    engine.run(db, submission, today=DAY)
    [logged] = _log(db, submission)
    assert logged.startswith(
        "Screened 1 name against a stand-in list of invented names, not OFAC's (synthetic):"
    )
    [note] = [a for a in submission.attention if a["code"] == "sanctions_match"]
    assert "on a stand-in list of invented names, not OFAC's" in note["message"]
    headers = sign_in("priya")
    body = client.get(f"/api/submissions/{submission.id}/clearance", headers=headers).json()
    assert body["screening"]["answered_by"] == "a stand-in list of invented names, not OFAC's"
    assert body["screening"]["synthetic"] is True
    queue = client.get("/api/clearance", headers=headers, params={"tab": "sanctions"}).json()
    assert {t["key"]: t["label"] for t in queue["tabs"]}["sanctions"] == "OFAC"


# -- OFAC screening: review round --------------------------------------------------------------

TWIN = '990006,"PENHALLOW ASHGROVE TRADING HOUSE",-0- ,"TESTPROG-B"' + ",-0- " * 8


def _ofac_file(book: Book, name: str, *others: str) -> Submission:
    """A file in review, cleared until well after DAY, with named insureds `others`."""
    from app.enums import NamedInsuredRelation
    from app.models import NamedInsured

    submission = book.submission(book.insured(name), stage=Stage.IN_REVIEW)
    submission.cleared_until = DAY + timedelta(days=30)
    for other in others:
        book.db.add(
            NamedInsured(
                organisation_id=book.org.id,
                submission_id=submission.id,
                name=other,
                relation=NamedInsuredRelation.AFFILIATE,
            )
        )
    book.db.flush()
    return submission


def test_a_decision_carries_only_to_the_entry_and_the_list_it_was_made_on(
    db: Session, book: Book, on_day: Any, ofac_lists: OfacLists, person: Callable[[Any], Any]
) -> None:
    from app import listeners
    from app.clearance import sanctions
    from app.enums import RoleKey, SanctionsResolution

    underwriter = person(RoleKey.UNDERWRITER)
    with listeners.off():  # the stand-in decides one of its own
        submission = _ofac_file(
            book, "Penhallow Ashgrove Trading House LLC", "Karvella Shipping Holding LLC"
        )
        sanctions.screen(db, submission)
    [stand_in] = sanctions.undecided(db, submission)
    sanctions.resolve(
        db, submission, stand_in, SanctionsResolution.NOT_A_MATCH, "Invented", underwriter
    )
    karvella = '990007,"KARVELLA SHIPPING HOLDINGS LTD.",-0- ,"TESTPROG-C"' + ",-0- " * 8
    ofac_lists.hold(add=(karvella,))
    sanctions.screen_due(db, book.org, DAY)
    numbers = sorted(f.details["number"] for f in sanctions.undecided(db, submission))
    assert numbers == [990005, 990007]  # the stand-in's decision is not OFAC's
    for finding in sanctions.undecided(db, submission):
        sanctions.resolve(
            db, submission, finding, SanctionsResolution.NOT_A_MATCH, "Other owners", underwriter
        )
    ofac_lists.hold(sdn=date(2026, 11, 9), add=(karvella, TWIN))
    sanctions.screen_due(db, book.org, DAY)
    [twin] = sanctions.undecided(db, submission)  # same name, another entry: asked
    assert twin.details["number"] == 990006


def test_the_stand_in_never_sets_aside_an_open_match_from_ofacs_lists(
    db: Session, book: Book, on_day: Any, ofac_lists: OfacLists, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.clearance import holds, sanctions
    from app.config import get_settings

    ofac_lists.hold()
    submission = _ofac_file(book, "Velmora Tidewater Shippers")
    sanctions.screen(db, submission)
    [match] = sanctions.undecided(db, submission)
    monkeypatch.setenv("LIVE_SANCTIONS_LISTS", "false")
    get_settings.cache_clear()
    sanctions.screen_due(db, book.org, DAY)
    assert _screenings(db, submission)[-1].connector == "sanctions-stand-in"
    db.refresh(match)
    assert not match.hidden and match.resolution is None
    assert holds.reason(submission) == holds.SANCTIONS


def test_with_ofacs_lists_answering_a_stand_in_screening_is_not_one(
    client: TestClient, sign_in: SignIn, db: Session, book: Book, on_day: Any, ofac_lists: OfacLists
) -> None:
    from app import listeners
    from app.clearance import holds, sanctions

    ofac_lists.hold()
    with listeners.off():
        submission = _ofac_file(book, _unique("Quillon Bridgeworks"))
        sanctions.screen(db, submission)
    assert not sanctions.screened(db, submission) and not sanctions.match_open(submission)
    assert (holds.reason(submission) or "").startswith(holds.NOT_SCREENED)
    sanctions.note(db, submission)
    [note] = [a for a in submission.attention if a["code"] == "sanctions_match"]
    assert note["message"].startswith(
        "Not screened: its last screening read a stand-in list of invented names, not OFAC's."
    )
    body = client.get(f"/api/submissions/{submission.id}/clearance", headers=sign_in("priya"))
    assert body.json()["screening"]["not_screened"] == (
        "its last screening read a stand-in list of invented names, not OFAC's. The daily run"
        " screens the names against OFAC's lists."
    )
    sanctions.screen_due(db, book.org, DAY)
    assert sanctions.screened(db, submission) and not holds.hand_off_held(submission)


def test_an_open_match_still_returned_keeps_its_finding_and_its_age(
    db: Session, book: Book, on_day: Any, ofac_lists: OfacLists
) -> None:
    from app.clearance import sanctions
    from app.models import OutsideFinding

    ofac_lists.hold()
    submission = _ofac_file(book, "Velmora Tidewater Shippers")
    sanctions.screen(db, submission)
    [match] = sanctions.undecided(db, submission)
    first_result = match.result_id
    ofac_lists.hold(sdn=date(2026, 11, 9))
    sanctions.screen_due(db, book.org, DAY)
    [still] = sanctions.undecided(db, submission)
    assert still.id == match.id and still.result_id == first_result
    assert still.details["published"] == "2026-11-09"
    assert still.source_reference == "OFAC's SDN list, published Nov 9, 2026, entry 990001"
    newest = _screenings(db, submission)[-1]
    assert (
        db.scalars(select(OutsideFinding).where(OutsideFinding.result_id == newest.id)).all() == []
    )


def test_a_match_set_aside_says_truly_why(
    db: Session, book: Book, on_day: Any, ofac_lists: OfacLists
) -> None:
    from app.clearance import sanctions
    from app.models import NamedInsured, OutsideFinding

    ofac_lists.hold()
    submission = _ofac_file(
        book, _unique("Lorrimer Kilns"), "Velmora Tidewater Shippers", "Ashgrove Penhallow Traders"
    )
    sanctions.screen(db, submission)
    assert len(sanctions.undecided(db, submission)) == 2
    first_result = _screenings(db, submission)[0].id
    gone = db.scalars(
        select(NamedInsured).where(
            NamedInsured.submission_id == submission.id,
            NamedInsured.name == "Ashgrove Penhallow Traders",
        )
    ).one()
    gone.removed_at, gone.removed_reason = NOW, "Sold"
    ofac_lists.hold(sdn=date(2026, 11, 9), drop=(990001,))
    sanctions.screen_due(db, book.org, DAY)
    reasons = {
        f.details["screened_name"]: f.hidden_reason
        for f in db.scalars(select(OutsideFinding).where(OutsideFinding.result_id == first_result))
    }
    assert reasons == {
        "Velmora Tidewater Shippers": (
            "No longer a possible match on OFAC's SDN list, published Nov 9, 2026"
        ),
        "Ashgrove Penhallow Traders": "The name is no longer on the file",
    }


def test_the_tick_locks_each_file_before_screening_it(
    engine: Any, db: Session, book: Book, on_day: Any
) -> None:
    from app.clearance import sanctions
    from sqlalchemy import text
    from sqlalchemy.exc import OperationalError

    seeded = db.scalars(
        select(Submission)
        .where(Submission.organisation_id == book.org.id, Submission.stage == Stage.IN_REVIEW)
        .order_by(Submission.reference)
    ).first()
    assert seeded is not None
    sanctions.screen_due(db, book.org, DAY)
    with engine.connect() as other, pytest.raises(OperationalError, match="could not obtain lock"):
        other.execute(
            text("SELECT id FROM submission WHERE id = :id FOR UPDATE NOWAIT"), {"id": seeded.id}
        )


def test_a_decision_made_meanwhile_is_read_before_screening(
    db: Session, book: Book, on_day: Any, ofac_lists: OfacLists, person: Callable[[Any], Any]
) -> None:
    from app.clearance import sanctions
    from app.enums import RoleKey, SanctionsResolution
    from app.models import OutsideFinding
    from sqlalchemy import update

    ofac_lists.hold()
    submission = _ofac_file(book, "Velmora Tidewater Shippers")
    sanctions.screen(db, submission)
    [match] = sanctions.undecided(db, submission)  # loaded, and open as far as it knows
    db.execute(
        update(OutsideFinding)
        .where(OutsideFinding.id == match.id)
        .values(
            resolution=SanctionsResolution.NOT_A_MATCH,
            resolved_by_user_id=person(RoleKey.UNDERWRITER).id,
            resolved_at=NOW,
            resolution_reason="Other owners",
        )
        .execution_options(synchronize_session=False)
    )
    ofac_lists.hold(sdn=date(2026, 11, 9), drop=(990001,))
    sanctions.screen_due(db, book.org, DAY)
    db.refresh(match)
    assert match.resolution == SanctionsResolution.NOT_A_MATCH and not match.hidden


def test_a_file_that_fails_is_counted_and_the_others_stand(
    db: Session, book: Book, on_day: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.clearance import sanctions

    failing = _ofac_file(book, _unique("Aldous Mills"))
    other = _ofac_file(book, _unique("Brabant Ropeworks"))
    real = sanctions.screen

    def screen(db: Session, submission: Submission, *args: Any, **kwargs: Any) -> bool:
        if submission.id == failing.id:
            raise RuntimeError("one file fails")
        return real(db, submission, *args, **kwargs)

    monkeypatch.setattr(sanctions, "screen", screen)
    done = sanctions.screen_due(db, book.org, DAY)
    assert done["failed"] == 1 and done["screened"] >= 1
    assert sanctions.screened(db, other) and not sanctions.screened(db, failing)


def test_screening_again_that_changes_nothing_leaves_the_version(
    db: Session, book: Book, on_day: Any, ofac_lists: OfacLists
) -> None:
    from app.clearance import sanctions

    ofac_lists.hold()
    submission = _ofac_file(book, "Ormond Tackle Works LLC")
    sanctions.screen(db, submission)
    db.refresh(submission)
    version = submission.version
    ofac_lists.hold(sdn=date(2026, 11, 9))
    sanctions.screen_due(db, book.org, DAY)
    db.refresh(submission)
    assert submission.version == version and len(_log(db, submission)) == 2
    ormond = '990008,"ORMOND TACKLE WORKS LTD.",-0- ,"TESTPROG-C"' + ",-0- " * 8
    ofac_lists.hold(sdn=date(2026, 11, 16), add=(ormond,))
    sanctions.screen_due(db, book.org, DAY)
    db.refresh(submission)
    assert submission.version > version  # a new possible match is news


def test_a_name_that_cannot_be_compared_is_named_and_holds_nothing(
    client: TestClient, sign_in: SignIn, db: Session, book: Book, on_day: Any, ofac_lists: OfacLists
) -> None:
    from app.clearance import holds, sanctions

    ofac_lists.hold()
    submission = _ofac_file(book, _unique("Tarrant Glassworks"), "Общество Тест")
    sanctions.screen(db, submission)
    [result] = _screenings(db, submission)
    assert result.payload["not_compared"] == ["Общество Тест"]
    words = "Общество Тест could not be compared: it has no Latin letters or digits"
    [logged] = _log(db, submission)
    assert logged.endswith(f": no possible match; {words}")
    body = client.get(f"/api/submissions/{submission.id}/clearance", headers=sign_in("priya"))
    assert body.json()["screening"]["not_compared"] == [words]
    assert not holds.hand_off_held(submission)


# -- OFAC screening: second review round -------------------------------------------------------


def test_a_name_added_and_not_yet_screened_holds_the_hand_off(
    client: TestClient, sign_in: SignIn, db: Session, book: Book, on_day: Any
) -> None:
    from app.clearance import holds, sanctions
    from app.enums import NamedInsuredRelation
    from app.models import NamedInsured

    submission = _ofac_file(book, _unique("Corwen Tileworks"))
    sanctions.screen(db, submission)
    assert not holds.hand_off_held(submission)
    db.add(
        NamedInsured(
            organisation_id=book.org.id,
            submission_id=submission.id,
            name=_unique("Corwen Haulage"),
            relation=NamedInsuredRelation.AFFILIATE,
        )
    )
    db.flush()  # the listener that screens again has not run
    assert holds.reason(submission) == (
        "Not through OFAC screening: a name changed since the last screening"
    )
    body = client.get(f"/api/submissions/{submission.id}/clearance", headers=sign_in("priya"))
    assert body.json()["screening"]["not_screened"] == (
        "a name changed since the last screening. The daily run screens the names again, if"
        " nothing has sooner."
    )
    sanctions.screen(db, submission)
    assert not holds.hand_off_held(submission)


def test_a_newer_publication_held_holds_the_hand_off_until_the_file_reads_it(
    db: Session, book: Book, on_day: Any, ofac_lists: OfacLists
) -> None:
    from app.clearance import holds, sanctions

    ofac_lists.hold()
    submission = _ofac_file(book, _unique("Dunmore Joinery"))
    sanctions.screen(db, submission)
    assert not holds.hand_off_held(submission)
    ofac_lists.hold(sdn=date(2026, 11, 9))
    assert holds.reason(submission) == (
        "Not through OFAC screening: OFAC's lists are newer than the last screening read"
    )
    sanctions.screen_due(db, book.org, DAY)
    assert not holds.hand_off_held(submission)


def test_with_the_stand_in_answering_an_ofac_screening_is_not_one(
    db: Session, book: Book, on_day: Any, ofac_lists: OfacLists, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.clearance import holds, sanctions
    from app.config import get_settings

    ofac_lists.hold()
    submission = _ofac_file(book, _unique("Ellery Forge"))
    sanctions.screen(db, submission)
    monkeypatch.setenv("LIVE_SANCTIONS_LISTS", "false")
    get_settings.cache_clear()
    assert holds.reason(submission) == (
        "Not through OFAC screening: the last screening read OFAC's lists, and the stand-in"
        " answers now"
    )


def test_the_hold_reads_the_newest_publication_at_most_once_a_minute(
    db: Session, book: Book, on_day: Any, ofac_lists: OfacLists, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.clearance import sanctions
    from app.outside import sanctions as source

    ofac_lists.hold()
    submission = _ofac_file(book, _unique("Fennick Saddlery"))
    sanctions.screen(db, submission)
    reads: list[str] = []
    real = source._read

    def counted(store: Any, key: str) -> Any:
        reads.append(key)
        return real(store, key)

    monkeypatch.setattr(source, "_read", counted)
    sanctions.screened(db, submission)
    sanctions.screened(db, submission)
    assert reads == []
    later = time.monotonic() + source.NEWEST_LIFE_SECONDS + 1
    monkeypatch.setattr(source, "monotonic", lambda: later)
    sanctions.screened(db, submission)
    assert reads


def test_an_older_publication_never_supersedes_a_newer_one(
    db: Session, book: Book, on_day: Any, ofac_lists: OfacLists
) -> None:
    from app.clearance import sanctions
    from app.outside import sanctions as source

    ofac_lists.hold()
    older = source.answering()
    newer = ofac_lists.hold(sdn=date(2026, 11, 9))
    submission = _ofac_file(book, "Velmora Tidewater Shippers")
    sanctions.screen(db, submission)
    assert sanctions.screen(db, submission, answer=older) is False
    assert _screenings(db, submission)[-1].payload["publication"] == newer.publication
    assert len(sanctions.undecided(db, submission)) == 1


def test_the_tick_reads_who_answers_for_each_file(
    db: Session, book: Book, on_day: Any, ofac_lists: OfacLists, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.clearance import sanctions
    from app.outside import sanctions as source

    ofac_lists.hold()
    older = source.answering()
    newer = ofac_lists.hold(sdn=date(2026, 11, 9))
    current = source.answering()
    calls = iter([older])
    monkeypatch.setattr(sanctions, "answering", lambda **kw: next(calls, current))
    submission = _ofac_file(book, _unique("Gorran Pottery"))
    sanctions.screen_due(db, book.org, DAY)
    assert _screenings(db, submission)[-1].payload["publication"] == newer.publication


def test_the_tick_commits_each_file(
    db: Session, book: Book, on_day: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.clearance import sanctions

    files = db.scalar(
        select(func.count()).where(
            Submission.organisation_id == book.org.id,
            Submission.stage.in_(sanctions.SCREENED_IN),
        )
    )
    commits: list[int] = []
    real = db.commit

    def commit() -> None:
        commits.append(1)
        real()

    monkeypatch.setattr(db, "commit", commit)
    sanctions.screen_due(db, book.org, DAY)
    assert len(commits) == files


def test_the_tick_skips_a_file_handed_off_while_it_waited_for_the_lock(
    db: Session, book: Book, on_day: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.clearance import sanctions
    from sqlalchemy import update

    submission = _ofac_file(book, _unique("Harrowby Looms"))
    real = sanctions._locked

    def locked(db: Session, submission_id: Any) -> Submission:
        if submission_id == submission.id:  # handed off by another transaction meanwhile
            db.execute(
                update(Submission)
                .where(Submission.id == submission.id)
                .values(stage=Stage.READY_FOR_RATING)
                .execution_options(synchronize_session=False)
            )
        return real(db, submission_id)

    monkeypatch.setattr(sanctions, "_locked", locked)
    sanctions.screen_due(db, book.org, DAY)
    assert _screenings(db, submission) == []


def test_a_copy_that_cannot_be_read_fails_the_screening_not_clearance(
    db: Session, book: Book, on_day: Any, ofac_lists: OfacLists
) -> None:
    from app.clearance import holds
    from app.enums import OutsideStatus
    from app.outside import sanctions as source

    held = ofac_lists.hold()
    stored = ofac_lists.store._path(source._file_key(held.sha256, "SDN.CSV"))
    stored.write_bytes(stored.read_bytes()[:40])  # a crash mid-write
    source.forget()
    submission = book.submission(book.insured(_unique("Inchbrook Mills")))
    engine.run(db, submission, today=DAY)
    assert submission.stage == Stage.CLEARED  # clearance goes on
    [result] = _screenings(db, submission)
    assert result.status == OutsideStatus.FAILED
    assert result.payload["reason"].startswith("OFAC's copy of the lists could not be read")
    submission.stage = Stage.IN_REVIEW
    submission.cleared_until = DAY + timedelta(days=30)
    db.flush()
    assert (holds.reason(submission) or "").startswith(
        "Not through OFAC screening: OFAC's copy of the lists could not be read"
    )


def test_a_match_whose_name_left_the_file_is_set_aside_whatever_answers(
    db: Session, book: Book, on_day: Any, ofac_lists: OfacLists, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.clearance import sanctions
    from app.config import get_settings
    from app.models import NamedInsured

    ofac_lists.hold()
    submission = _ofac_file(book, _unique("Jedburgh Kilns"), "Velmora Tidewater Shippers")
    sanctions.screen(db, submission)
    [match] = sanctions.undecided(db, submission)
    gone = db.scalars(select(NamedInsured).where(NamedInsured.submission_id == submission.id)).one()
    gone.removed_at, gone.removed_reason = NOW, "Sold"
    monkeypatch.setenv("LIVE_SANCTIONS_LISTS", "false")
    get_settings.cache_clear()
    sanctions.screen(db, submission)
    db.refresh(match)
    assert match.hidden and match.hidden_reason == "The name is no longer on the file"


def test_the_version_rises_for_what_a_person_must_see(
    db: Session, book: Book, on_day: Any, ofac_lists: OfacLists
) -> None:
    from app import listeners
    from app.clearance import sanctions

    def version(submission: Submission) -> int:
        db.refresh(submission)
        return submission.version

    # A first real screening after the stand-in's raises it.
    with listeners.off():
        stand_in = _ofac_file(book, _unique("Kelso Ropeworks"))
        sanctions.screen(db, stand_in)
    ofac_lists.hold()
    before = version(stand_in)
    sanctions.screen(db, stand_in)
    assert version(stand_in) > before
    # An entry a person reads (its programmes) changed: raised.
    submission = _ofac_file(book, "Penhallow Ashgrove Trading House LLC")
    sanctions.screen(db, submission)
    before = version(submission)
    changed = '990005,"PENHALLOW ASHGROVE TRADING HOUSE",-0- ,"TESTPROG-D"' + ",-0- " * 8
    ofac_lists.hold(sdn=date(2026, 11, 9), drop=(990005,), add=(changed,))
    sanctions.screen(db, submission)
    assert version(submission) > before
    [kept] = sanctions.undecided(db, submission)
    assert kept.details["programmes"] == ["TESTPROG-D"]
    # A set-aside alone: raised.
    before = version(submission)
    ofac_lists.hold(sdn=date(2026, 11, 16), drop=(990005,))
    sanctions.screen(db, submission)
    assert version(submission) > before and sanctions.undecided(db, submission) == []


def test_a_first_real_screening_after_a_failed_one_raises_the_version(
    db: Session, book: Book, on_day: Any, ofac_lists: OfacLists
) -> None:
    from app.clearance import sanctions

    submission = _ofac_file(book, _unique("Lauder Weaving"))
    sanctions.screen(db, submission)  # no copy held: failed
    db.refresh(submission)
    before = submission.version
    ofac_lists.hold()
    sanctions.screen(db, submission)
    db.refresh(submission)
    assert submission.version > before


def test_a_decision_carries_by_the_name_as_compared(
    db: Session, book: Book, on_day: Any, ofac_lists: OfacLists, person: Callable[[Any], Any]
) -> None:
    from app.clearance import sanctions
    from app.enums import RoleKey, SanctionsResolution

    ofac_lists.hold()
    submission = _ofac_file(book, "Velmora Tidewater Shippers Ltd")
    sanctions.screen(db, submission)
    [match] = sanctions.undecided(db, submission)
    sanctions.resolve(
        db, submission, match, SanctionsResolution.NOT_A_MATCH, "Other owners",
        person(RoleKey.UNDERWRITER),
    )  # fmt: skip
    submission.insured.legal_name = "Velmora Tidewater Shippers Ltd."
    db.flush()
    assert sanctions.screen(db, submission) is True
    assert sanctions.undecided(db, submission) == []


def test_the_log_counts_every_match_open_on_the_file(
    db: Session, book: Book, on_day: Any, ofac_lists: OfacLists, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.clearance import sanctions
    from app.config import get_settings

    ofac_lists.hold()
    submission = _ofac_file(book, "Velmora Tidewater Shippers")
    sanctions.screen(db, submission)
    monkeypatch.setenv("LIVE_SANCTIONS_LISTS", "false")
    get_settings.cache_clear()
    sanctions.screen(db, submission)  # the stand-in, which keeps OFAC's match open
    assert _log(db, submission)[-1].endswith(": 1 possible match open")


def test_a_match_says_when_it_was_found_and_when_the_file_was_last_screened(
    client: TestClient, sign_in: SignIn, db: Session, book: Book, on_day: Any, ofac_lists: OfacLists
) -> None:
    from app.clearance import sanctions

    ofac_lists.hold()
    submission = _ofac_file(book, "Velmora Tidewater Shippers")
    sanctions.screen(db, submission)
    ofac_lists.hold(sdn=date(2026, 11, 9))
    sanctions.screen(db, submission)
    first, latest = _screenings(db, submission)
    body = client.get(f"/api/submissions/{submission.id}/clearance", headers=sign_in("priya"))
    [shown] = body.json()["sanctions"]
    assert datetime.fromisoformat(shown["screened_at"]) == first.requested_at
    assert datetime.fromisoformat(shown["last_screened_at"]) == latest.requested_at


def test_no_name_compared_is_said_so_in_the_log(
    db: Session, book: Book, on_day: Any, ofac_lists: OfacLists
) -> None:
    from app.clearance import sanctions

    ofac_lists.hold()
    submission = _ofac_file(book, "Общество Тест")
    sanctions.screen(db, submission)
    [logged] = _log(db, submission)
    assert ": no name compared; Общество Тест could not be compared" in logged


def test_the_stand_in_sets_aside_its_own_match_no_longer_returned(
    db: Session, book: Book, on_day: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.clearance import sanctions
    from app.enums import NamedInsuredRelation
    from app.models import NamedInsured
    from app.outside import sanctions as source

    submission = _near_match(book)
    sanctions.screen(db, submission)
    [match] = sanctions.undecided(db, submission)
    monkeypatch.setattr(source, "_stand_in_names", lambda: source.Names([]))
    db.add(
        NamedInsured(
            organisation_id=book.org.id,
            submission_id=submission.id,
            name=_unique("Karvella Haulage"),
            relation=NamedInsuredRelation.AFFILIATE,
        )
    )
    db.flush()
    sanctions.screen(db, submission)
    db.refresh(match)
    assert match.hidden_reason == (
        "No longer a possible match on a stand-in list of invented names, not OFAC's"
    )


def test_the_generic_fetch_screens_through_clearance(db: Session, book: Book, on_day: Any) -> None:
    from app.clearance import sanctions
    from app.outside import sanctions as source

    submission = _ofac_file(book, _unique("Morvah Coachworks"))
    result = source.SOURCE.fetch(db, submission, None)
    assert result == sanctions.last(db, submission)
    assert _log(db, submission)  # logged as clearance logs a screening


# -- OFAC screening: third review round --------------------------------------------------------


class FailingStore:
    """A store that fails for a moment, counting what it was asked."""

    def __init__(self) -> None:
        self.asked = 0

    def get(self, key: str) -> bytes:
        self.asked += 1
        raise ConnectionError("the store did not answer")

    def put(self, key: str, data: bytes, content_type: str) -> None:
        raise ConnectionError("the store did not answer")


def test_stale_files_under_a_fresh_head_set_nothing_aside(
    db: Session, book: Book, on_day: Any, ofac_lists: OfacLists
) -> None:
    from app.clearance import sanctions
    from app.outside import ofac
    from app.outside import sanctions as source

    ofac_lists.hold()
    ofac_lists.hold(sdn=date(2026, 11, 9), add=(TWIN,))
    submission = _ofac_file(book, "Penhallow Ashgrove Trading House LLC")
    sanctions.screen(db, submission)
    twin = next(f for f in sanctions.undecided(db, submission) if f.details["number"] == 990006)
    files = {name: (OFAC_FIXTURES / name).read_bytes() for name in ofac.FILES}
    files["SDN.CSV"] = files["SDN.CSV"].replace(
        b"Invented entry for tests.", b"Invented entry for tests, 2026-11-02."
    )
    dated = {
        "sdn": ofac.Dated(date(2026, 11, 16), 5),
        "consolidated": ofac.Dated(date(2026, 10, 28), 2),
    }
    assert source.register(files, dated, ofac_lists.store)[0] == "older"
    sanctions.screen_due(db, book.org, DAY)
    db.refresh(twin)
    assert not twin.hidden and twin.resolution is None


def test_the_hand_off_reads_the_hold_again_under_its_lock(
    db: Session, book: Book, on_day: Any, person: Callable[[Any], Any]
) -> None:
    from app.clearance import holds, sanctions
    from app.enums import NamedInsuredRelation, RoleKey
    from app.handoff import endorsements, handoff
    from app.models import NamedInsured

    submission = _ofac_file(book, _unique("Nantwich Chandlers"))
    sanctions.screen(db, submission)
    assert holds.reason(submission) is None  # the hand-off is offered
    db.add(  # and a match is stored before it takes its lock
        NamedInsured(
            organisation_id=book.org.id,
            submission_id=submission.id,
            name="Karvella Shipping Holding LLC",
            relation=NamedInsuredRelation.AFFILIATE,
        )
    )
    db.flush()
    sanctions.screen(db, submission)
    with pytest.raises(endorsements.Refused, match="A possible sanctions match waits"):
        handoff.hand_off(db, submission, person(RoleKey.UNDERWRITER))


def test_the_hand_off_reads_who_answers_afresh(
    db: Session, book: Book, on_day: Any, ofac_lists: OfacLists, person: Callable[[Any], Any]
) -> None:
    from app.clearance import holds, sanctions
    from app.enums import RoleKey
    from app.handoff import endorsements, handoff
    from app.outside import sanctions as source

    first = ofac_lists.hold()
    submission = _ofac_file(book, _unique("Oakhurst Turnery"))
    sanctions.screen(db, submission)
    ofac_lists.hold(sdn=date(2026, 11, 9))
    source._newest_found = (time.monotonic(), first)  # this process's memory, a minute old
    assert holds.reason(submission) is None
    with pytest.raises(endorsements.Refused, match="OFAC's lists are newer"):
        handoff.hand_off(db, submission, person(RoleKey.UNDERWRITER))


def test_a_changed_name_is_due_whatever_the_numbers_say(
    db: Session, book: Book, on_day: Any, ofac_lists: OfacLists
) -> None:
    from app.clearance import sanctions
    from app.outside import sanctions as source

    ofac_lists.hold()
    older = source.answering()
    ofac_lists.hold(sdn=date(2026, 11, 9))
    submission = _ofac_file(book, _unique("Pentland Glassworks"))
    sanctions.screen(db, submission)
    submission.insured.legal_name = _unique("Pentland Glass")
    db.flush()
    assert sanctions.screen(db, submission, answer=older) is True


def test_a_store_failing_for_a_moment_keeps_the_good_screening(
    client: TestClient,
    sign_in: SignIn,
    db: Session,
    book: Book,
    on_day: Any,
    ofac_lists: OfacLists,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.clearance import holds, sanctions
    from app.enums import OutsideStatus
    from app.outside import sanctions as source

    ofac_lists.hold()
    submission = _ofac_file(book, _unique("Quarrington Mills"))
    sanctions.screen(db, submission)
    good = sanctions.last(db, submission)
    failing = FailingStore()
    monkeypatch.setattr(source, "get_store", lambda: failing)
    source.forget()
    assert sanctions.screen(db, submission) is False
    assert sanctions.last(db, submission) == good  # nothing stored over it
    assert (holds.reason(submission) or "").startswith(
        "Not through OFAC screening: OFAC's copy of the lists could not be read"
    )
    body = client.get(f"/api/submissions/{submission.id}/clearance", headers=sign_in("priya"))
    assert body.json()["screening"]["not_screened"].startswith(
        "OFAC's copy of the lists could not be read"
    )
    other = _ofac_file(book, _unique("Ravensworth Kilns"))
    sanctions.screen(db, other)  # no good screening: it gets its failed one
    assert _screenings(db, other)[-1].status == OutsideStatus.FAILED
    monkeypatch.setattr(source, "get_store", lambda: ofac_lists.store)
    source.forget()
    assert holds.reason(submission) is None  # the store is back


def test_a_failure_of_the_copy_is_remembered_for_a_minute(
    db: Session, book: Book, on_day: Any, ofac_lists: OfacLists, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.clearance import sanctions
    from app.outside import ofac
    from app.outside import sanctions as source

    ofac_lists.hold()
    submission = _ofac_file(book, _unique("Stanway Forge"))
    failing = FailingStore()
    monkeypatch.setattr(source, "get_store", lambda: failing)
    source.forget()
    source.answering()
    asked = failing.asked
    source.answering()
    sanctions.why_not_screened(db, submission)
    assert failing.asked == asked  # neither the next screening nor the hold asked again
    # A damaged copy: its names are not built again within the minute.
    monkeypatch.setattr(source, "get_store", lambda: ofac_lists.store)
    source.forget()
    held = source.newest()
    assert held is not None
    reads: list[str] = []
    real = source._stored

    def stored(store: Any, sha256: str) -> Any:
        reads.append(sha256)
        raise ofac.Unreadable("damaged")

    monkeypatch.setattr(source, "_stored", stored)
    source.answering()
    source.answering()
    assert len(reads) == 1 and real is not None


def test_a_handed_off_file_does_not_say_it_waits_to_be_screened(
    client: TestClient, sign_in: SignIn, db: Session, book: Book, on_day: Any, ofac_lists: OfacLists
) -> None:
    from app.clearance import sanctions

    submission = _ofac_file(book, _unique("Tadcaster Weaving"))
    sanctions.screen(db, submission)  # no copy held: failed
    submission.stage = Stage.READY_FOR_RATING
    db.flush()
    body = client.get(f"/api/submissions/{submission.id}/clearance", headers=sign_in("priya"))
    assert body.json()["screening"]["not_screened"] is None


def test_last_screened_is_the_last_screening_that_succeeded(
    client: TestClient,
    sign_in: SignIn,
    db: Session,
    book: Book,
    on_day: Any,
    ofac_lists: OfacLists,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.clearance import sanctions
    from app.outside import sanctions as source

    ofac_lists.hold()
    submission = _ofac_file(book, "Velmora Tidewater Shippers")
    sanctions.screen(db, submission)
    good = sanctions.last(db, submission)
    assert good is not None
    submission.insured.legal_name = "Velmora Tidewater Shippers Group"
    db.flush()
    monkeypatch.setattr(source, "get_store", lambda: FailingStore())
    source.forget()
    sanctions.screen(db, submission)  # a name changed: the failed try is stored
    assert sanctions.last(db, submission) != good
    body = client.get(f"/api/submissions/{submission.id}/clearance", headers=sign_in("priya"))
    [shown] = body.json()["sanctions"]
    assert datetime.fromisoformat(shown["last_screened_at"]) == good.requested_at


def test_match_open_means_only_that_a_match_is_open(db: Session, book: Book) -> None:
    from app.clearance import holds, sanctions

    submission = _ofac_file(book, _unique("Ulverston Tannery"))
    assert not sanctions.match_open(submission)  # not screened is the hold's, not a match
    assert (holds.reason(submission) or "").startswith(holds.NOT_SCREENED)
