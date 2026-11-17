"""Seed step: hazard and crime grades for the seeded property submissions in review, by
this lane's own code (contract section 3), as an underwriter would fetch them on
opening one. The source is the synthetic stand-in. Nothing is written by hand.
"""

from __future__ import annotations

from sqlalchemy import select

from app.enums import RoleKey, Stage
from app.models import Submission, User
from app.property import grades
from app.property.values import has_property
from app.seed.context import SeedContext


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
        if has_property(submission) and submission.locations:
            grades.request(db, submission, underwriter)
    db.flush()
