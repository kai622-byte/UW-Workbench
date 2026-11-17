"""Seed step: clearance, run on the seeded book by clearance's own code.

Every extracted submission is cleared, in the order they were received, exactly as the
stage listener would have done it: an exact match is recorded, a near match, a duplicate
or a competing broker waits on a person, the same insured's earlier submissions are
linked and renewals are marked. The generator plants repeat insureds, a duplicate, a
competing broker and renewals of bound history submissions for it to find.
"""

from __future__ import annotations

from sqlalchemy import select

from app.clearance import engine
from app.enums import Stage
from app.models import Submission
from app.seed.context import SeedContext


def run(context: SeedContext) -> None:
    db = context.db
    for submission in db.scalars(
        select(Submission)
        .where(
            Submission.organisation_id == context.organisation.id,
            Submission.stage == Stage.EXTRACTED,
        )
        .order_by(Submission.received_at, Submission.id)
    ).all():
        engine.run(db, submission)
    db.flush()
