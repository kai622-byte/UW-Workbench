"""A single submission's fact rows for one read or scoring run."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import InstrumentedAttribute, Session, load_only

from app.models import Fact, Submission


@dataclass(frozen=True)
class SubmissionFacts:
    organisation_id: uuid.UUID
    submission_id: uuid.UUID
    rows: Sequence[Fact]

    @classmethod
    def load(
        cls, db: Session, submission: Submission, *extra: InstrumentedAttribute[Any]
    ) -> SubmissionFacts:
        # Rules use typed values and need only the identity and status of a fact.
        # Each other reader chooses the evidence or JSON columns it actually needs.
        rows = db.scalars(
            select(Fact)
            .where(
                Fact.organisation_id == submission.organisation_id,
                Fact.submission_id == submission.id,
            )
            .options(
                load_only(
                    Fact.id, Fact.subject_type, Fact.subject_id, Fact.field, Fact.status, *extra
                )
            )
        ).all()
        return cls(submission.organisation_id, submission.id, rows)

    def for_submission(self, submission: Submission) -> Sequence[Fact]:
        if (
            self.submission_id != submission.id
            or self.organisation_id != submission.organisation_id
        ):
            raise ValueError("These facts belong to a different submission")
        return self.rows
