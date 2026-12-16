from __future__ import annotations

from collections import Counter
from typing import Any

import pytest
from app.enums import DocumentType, OutcomeKind, OutcomeSource, Stage
from app.models import (
    ActivityEvent,
    Broker,
    Building,
    Document,
    DocumentPage,
    Fact,
    IngestionDelivery,
    Insured,
    Location,
    Loss,
    LossPeriod,
    Organisation,
    Outcome,
    Producer,
    Submission,
    VehicleGroup,
)
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from uw_synth import Dataset


def test_seed_refuses_a_different_installation(db: Session) -> None:
    from app.seed.__main__ import check_destination

    check_destination(db.connection())
    existing = db.scalars(select(Organisation)).one()
    existing.slug = "installed"
    db.flush()
    with pytest.raises(ValueError, match="synthetic"):
        check_destination(db.connection())


def _count(db: Session, model: type) -> int:
    return db.scalar(select(func.count()).select_from(model)) or 0


def _delivered() -> Any:
    """The submissions the seed's ingestion step delivered (one in each line)."""
    return select(IngestionDelivery.submission_id)


def _not_delivered(db: Session, model: Any, column: Any) -> int:
    """Rows of `model` that do not belong to a delivered submission."""
    return (
        db.scalar(select(func.count()).select_from(model).where(column.not_in(_delivered()))) or 0
    )


def test_seed_loads_the_whole_dataset(db: Session, dataset: Dataset) -> None:
    delivered = _count(db, IngestionDelivery)
    assert delivered == 5
    assert _count(db, Submission) == len(dataset.submissions) + delivered + len(dataset.history)
    assert _count(db, Insured) == len(dataset.insureds) + delivered
    assert _count(db, Broker) == len(dataset.brokers)
    assert _count(db, Producer) == sum(len(b.producers) for b in dataset.brokers)
    # The closed history brings premises and vehicles too (generator 0.4.0).
    both: list[Any] = [*dataset.submissions, *dataset.history]
    buildings = select(Building.location_id).where(
        Building.location_id.not_in(
            select(Location.id).where(Location.submission_id.in_(_delivered()))
        )
    )
    assert len(db.scalars(buildings).all()) == sum(
        len(x.buildings) for s in both for x in s.locations
    )
    assert _not_delivered(db, Loss, Loss.submission_id) == sum(
        len(s.losses) for s in dataset.submissions
    )
    assert _not_delivered(db, VehicleGroup, VehicleGroup.submission_id) == sum(
        len(s.vehicle_groups) for s in both
    )
    assert _not_delivered(db, LossPeriod, LossPeriod.submission_id) == sum(
        len(s.loss_periods) for s in dataset.submissions
    )


def test_the_open_book_stops_at_extracted(db: Session, dataset: Dataset) -> None:
    """Each later stage seeds itself with its own code (AGENTS.md, "Synthetic data")."""
    open_book = db.scalars(
        select(Submission).where(
            Submission.reference.startswith("SUB-"), Submission.id.not_in(_delivered())
        )
    )
    rows = list(open_book.unique())
    assert len(rows) == len(dataset.submissions)
    # Clearance's and triage's seed steps ran their own code: extracted with a flag open,
    # triaged, moved on to review or declined by a person (`app/seed/triage.py`).
    assert {s.stage for s in rows} <= {
        Stage.RECEIVED,
        Stage.EXTRACTED,
        Stage.CLEARED,
        Stage.TRIAGED,
        Stage.IN_REVIEW,
        Stage.DECLINED,
        Stage.READY_FOR_RATING,  # handed off by `app/seed/handoff.py`, some with outcomes
        Stage.BOUND,
        Stage.LOST,
        Stage.WITHDRAWN,
    }
    # Unassigned, unless triage's assignment rules assigned it (DP7), or the
    # manager assigned it to the underwriter who hands it off.
    by_person = set(
        db.scalars(
            select(ActivityEvent.submission_id).where(
                ActivityEvent.action == "submission.assigned",
                ActivityEvent.actor_user_id.is_not(None),
            )
        )
    )
    by_rule = set(
        db.scalars(
            select(ActivityEvent.submission_id).where(
                ActivityEvent.action == "submission.assigned",
                ActivityEvent.details["rule_id"].astext.is_not(None),
            )
        )
    )
    assert by_rule, "the assignment rules assigned some of the triaged book"
    assert all(s.assigned_underwriter_id is None or s.id in by_rule | by_person for s in rows)
    handed_off = [s for s in rows if s.stage in (Stage.READY_FOR_RATING, Stage.BOUND, Stage.LOST)]
    assert handed_off and all(s.assigned_underwriter_id is not None for s in handed_off)
    for s in rows:
        assert s.received_at <= s.stage_entered_at
        if s.stage in (Stage.RECEIVED, Stage.EXTRACTED):  # later stages: when the seed ran
            assert s.stage_entered_at.date() <= dataset.as_of
    # Nothing has been reviewed yet.
    statuses = set(db.scalars(select(Fact.status).distinct()))
    assert statuses == {"proposed"}


def test_the_triage_fields_are_seeded_with_their_facts(db: Session, dataset: Dataset) -> None:
    by_reference = {s.reference: s for s in dataset.submissions}
    for row in db.scalars(
        select(Submission).where(
            Submission.reference.startswith("SUB-"), Submission.id.not_in(_delivered())
        )
    ):
        source = by_reference[row.reference]
        assert set(row.requested_coverage) == set(source.lines)
        for line, block in row.requested_coverage.items():
            assert len(block["governing_state"]) == 2, (row.reference, line)
    sic_facts = db.scalar(
        select(func.count())
        .select_from(Fact)
        .join(Submission, Submission.id == Fact.submission_id)
        .where(
            Fact.field == "sic_code",
            Submission.reference.startswith("SUB-"),
            Submission.id.not_in(_delivered()),
        )
    )
    assert sic_facts == sum(1 for s in dataset.submissions for i in dataset.insureds
                            if i.id == s.insured_id and i.sic_code)  # fmt: skip


def test_the_closed_history_carries_its_outcomes(db: Session, dataset: Dataset) -> None:
    endings = Counter(h.ending for h in dataset.history)
    stages = Counter(
        db.scalars(select(Submission.stage).where(Submission.reference.startswith("HIS-")))
    )
    assert stages == {Stage(k): v for k, v in endings.items()}
    outcomes = db.scalars(
        select(Outcome)
        .join(Submission, Submission.id == Outcome.submission_id)
        .where(Submission.reference.startswith("HIS-"))
    ).all()
    assert {o.source for o in outcomes} == {OutcomeSource.SYNTHETIC_HISTORY}
    quoted = sum(1 for h in dataset.history if h.quoted_on)
    assert Counter(o.kind for o in outcomes)[OutcomeKind.QUOTED] == quoted
    # No premium is invented: an outcome holds one only as the import reported it
    # (the history's outcomes arrive through the outcome import).
    reported = {
        (row.reference, row.kind, row.occurred_on): row.premium for row in dataset.outcome_import
    }
    by_id = {s.id: s.reference for s in db.scalars(select(Submission))}
    for o in outcomes:
        assert o.premium == reported[(by_id[o.submission_id], o.kind.value, o.occurred_on)]


def test_the_broker_of_record_letters_are_on_their_files(db: Session, dataset: Dataset) -> None:
    """Generator 0.6.1: each letter is stored on its submission as it was received, with
    its words on the page, and none is recorded: that is a person's step."""
    lettered = [s for s in dataset.submissions if s.letter]
    assert len(lettered) == 3
    for source in lettered:
        assert source.letter is not None
        documents = db.scalars(
            select(Document).where(
                Document.submission_id == source.id,
                Document.type == DocumentType.BROKER_OF_RECORD_LETTER,
            )
        ).all()
        assert len(documents) == 1
        document = documents[0]
        assert document.created_at == source.letter.received_at
        assert document.classification == {
            "by": "seed",
            "reason": "a seeded broker of record letter",
        }
        page = db.scalars(
            select(DocumentPage.text).where(DocumentPage.document_id == document.id)
        ).one()
        assert source.letter.signed_by in page
        # Read, so clearance has run on it.
        assert db.get_one(Submission, source.id).stage != Stage.RECEIVED
    for source in dataset.submissions:
        if source.planted in (
            "second_wholesaler", "other_retailer", "sanctions_near_match",
            "too_early", "clearance_lapse",
        ):  # fmt: skip
            assert db.get_one(Submission, source.id).stage != Stage.RECEIVED
