"""A quote that never got an outcome (depth contract DP9).

Tick job (`JOBS`, after the briefs are written): a quoted submission with no ending after
`quote_no_outcome_days` (90 unless the CUO changes it) is listed in the brief of the
underwriter it is assigned to, as "quoted, no outcome", once. A person closes it. The tick
ends nothing (design decision 18): it writes a line in a brief and changes no record.
"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import OutcomeKind, Stage
from app.models import Brief, Organisation, Outcome, Submission, TickSettings

KIND = "quote_no_outcome"
DEFAULT_DAYS = 90


def _days(db: Session, organisation: Organisation) -> int:
    settings = db.scalar(
        select(TickSettings).where(TickSettings.organisation_id == organisation.id)
    )
    return settings.quote_no_outcome_days if settings else DEFAULT_DAYS


def overdue(
    db: Session, organisation: Organisation, as_of: date
) -> list[tuple[Submission, Outcome]]:
    """Quoted submissions still ready for rating whose quote is more than the days set
    old, oldest quote first."""
    since = as_of - timedelta(days=_days(db, organisation))
    return [
        (s, o)
        for s, o in db.execute(
            select(Submission, Outcome)
            .join(Outcome, Outcome.submission_id == Submission.id)
            .where(
                Submission.organisation_id == organisation.id,
                Outcome.organisation_id == organisation.id,
                Submission.stage == Stage.READY_FOR_RATING,
                Outcome.kind == OutcomeKind.QUOTED,
                Outcome.occurred_on < since,  # after the days set, not on the day
            )
            .order_by(Outcome.occurred_on, Submission.reference)
        ).all()
    ]


def no_outcome_job(db: Session, organisation: Organisation, as_of: date) -> dict[str, int]:
    """List each overdue quote in its underwriter's brief for `as_of`, once: a brief that
    already listed it, on any day, is enough. A day with no brief (a weekend) lists it in
    the next one. Ends nothing."""
    days = _days(db, organisation)
    found = overdue(db, organisation, as_of)
    listed = 0
    for submission, quote in found:
        user_id = submission.assigned_underwriter_id
        if user_id is None:
            continue
        told = db.scalar(
            select(Brief.id)
            .where(
                Brief.organisation_id == organisation.id,
                Brief.user_id == user_id,
                Brief.items.contains([{"kind": KIND, "outcome_id": str(quote.id)}]),
            )
            .limit(1)
        )
        if told is not None:
            continue
        brief = db.scalar(
            select(Brief).where(
                Brief.organisation_id == organisation.id,
                Brief.user_id == user_id,
                Brief.for_date == as_of,
            )
        )
        if brief is None:
            continue
        age = (as_of - quote.occurred_on).days
        brief.items = [
            *(brief.items or []),
            {
                "kind": KIND,
                "text": (
                    f"Quoted, no outcome: quoted on {quote.occurred_on.isoformat()}, "
                    f"{age} days ago (more than {days}). Record how it ended"
                ),
                "source": "hand-off",
                "outcome_id": str(quote.id),
                "submission_id": str(submission.id),
                "reference": submission.reference,
                "insured": submission.insured.legal_name,
            },
        ]
        listed += 1
    db.flush()
    return {"overdue": len(found), "listed": listed}
