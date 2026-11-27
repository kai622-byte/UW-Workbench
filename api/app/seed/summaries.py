"""Seed step: the summary of every submission that went to review, by the risk stage's own
code, written last so it rests on the book as it stands once every other step has run
(the playbook step re-scores the book, and the hand-off step takes some files on from
review). Only from recorded responses
(`app.risk.summary.write_for_seed`): where none is recorded, none is written, and the seed
never calls a model.
"""

from __future__ import annotations

from sqlalchemy import select

from app.enums import Stage
from app.models import ActivityEvent, Submission
from app.risk import summary
from app.seed.context import SeedContext


def run(context: SeedContext) -> None:
    db, org = context.db, context.organisation
    reviewed = select(ActivityEvent.submission_id).where(
        ActivityEvent.organisation_id == org.id,
        ActivityEvent.action == "submission.stage_changed",
        ActivityEvent.details["to_stage"].astext == Stage.IN_REVIEW.value,
    )
    for submission in db.scalars(
        select(Submission)
        .where(Submission.organisation_id == org.id, Submission.id.in_(reviewed))
        .order_by(Submission.reference)
    ):
        summary.write_for_seed(db, submission)
    db.flush()
