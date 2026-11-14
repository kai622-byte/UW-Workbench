from __future__ import annotations

from app.enums import Stage
from app.models import Broker, Building, Insured, Loss, Producer, Submission
from app.workflow import OPEN_STAGES
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from uw_synth import Dataset


def test_seed_loads_the_whole_dataset(db: Session, dataset: Dataset) -> None:
    def count(model: type) -> int:
        return db.scalar(select(func.count()).select_from(model)) or 0

    assert count(Submission) == 50
    assert count(Insured) == 50
    assert count(Broker) == len(dataset.brokers)
    assert count(Producer) == sum(len(b.producers) for b in dataset.brokers)
    assert count(Building) == sum(
        len(x.buildings) for s in dataset.submissions for x in s.locations
    )
    assert count(Loss) == sum(len(s.losses) for s in dataset.submissions)


def test_seeded_stages_and_assignment_are_consistent(db: Session, dataset: Dataset) -> None:
    submissions = db.scalars(select(Submission)).unique().all()
    assert {s.stage for s in submissions} <= set(OPEN_STAGES)
    assert len({s.stage for s in submissions}) == 5
    for s in submissions:
        assigned = s.stage in (Stage.TRIAGED, Stage.IN_REVIEW)
        assert (s.assigned_underwriter_id is not None) == assigned
        assert s.received_at <= s.stage_entered_at
        assert s.stage_entered_at.date() <= dataset.as_of
