"""The rule for a submission's office, which the work queue and the portfolio share, and the
error for a cut that does not parse, which every module that reads a cut raises. It imports
the models and nothing else of the workbench, so all of them can import it without a loop."""

from __future__ import annotations

import uuid

from sqlalchemy import ColumnElement, func, select

from app.models import Producer, Submission


class BadCut(ValueError):
    """A cut that does not parse. `cuts.condition` answers it with 422."""


def office_of_submission() -> ColumnElement[uuid.UUID]:
    """The submission's office, or its producer's when it names none (the closed history
    names the producer only)."""
    return func.coalesce(
        Submission.office_id,
        select(Producer.office_id)
        .where(Producer.id == Submission.producer_id)
        .correlate(Submission)
        .scalar_subquery(),
    )
