"""Seed step: risk analysis on the seeded book, by this lane's own code (contract
section 3).

1. Workplace safety history is requested for every submission in review, as an
   underwriter would on opening it. The source is the synthetic stand-in.
2. One submission in review is marked as waiting on the broker, so the queue's tab and
   the mark have something to show.
3. The summary is written for every submission in review from recorded responses only
   (`app.risk.summary.write_for_seed`); where none is recorded, none is written. The
   seed never calls a model.

Nothing is written by hand: each record comes from the code a person's action runs.
"""

from __future__ import annotations

from sqlalchemy import select

from app.enums import OutsideSource, RoleKey, Stage
from app.models import Submission, User
from app.risk import outside, summary, waiting
from app.seed.context import SeedContext

WAITING_REASON = "Asked for the loss runs for the last five years"


def _holder(context: SeedContext, key: RoleKey) -> User:
    return next(u for u in context.users.values() if key in u.role_keys)


def run(context: SeedContext) -> None:
    db, org = context.db, context.organisation
    underwriter = _holder(context, RoleKey.UNDERWRITER)
    in_review = db.scalars(
        select(Submission)
        .where(Submission.organisation_id == org.id, Submission.stage == Stage.IN_REVIEW)
        .order_by(Submission.reference)
    ).all()
    for submission in in_review:
        outside.request(db, submission, underwriter, OutsideSource.WORKPLACE_SAFETY)
    db.flush()
    for submission in in_review:
        summary.write_for_seed(db, submission)
    if in_review:
        waiting.mark_waiting(db, in_review[-1], underwriter, WAITING_REASON)
    db.flush()
