"""The record of what was known at the quote (depth contract DP14): what a model fitted
later learns from.

Written once, by code, when a quoted outcome is recorded, and never written again: a
value that changes afterwards leaves it as it was. For an imported or historic outcome it
is written from the file as it then stands and marked `reconstructed`, so a model can
leave those out. It holds no premium (design decision 6): the expiring premium a score
weighs a line's tier by (depth contract T6) is left out of the score it keeps, with the
weights that are those premiums.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import ConfigKind
from app.models import Outcome, QuoteSnapshot, Submission
from app.rules.industry import industry_of
from app.rules.loader import current_version
from app.triage.score import current_score


def _without_premiums(factors: dict[str, Any]) -> dict[str, Any]:
    """A score's factors with each line's expiring premium and premium weight left out."""
    kept = dict(factors)
    kept["lines"] = [
        {k: v for k, v in row.items() if k not in ("premium", "weight")}
        for row in factors.get("lines", [])
    ]
    if isinstance(factors.get("tier"), dict):
        tier = dict(factors["tier"])
        tier["lines"] = [
            {k: v for k, v in x.items() if k != "weight"} for x in tier.get("lines", [])
        ]
        kept["tier"] = tier
    return kept


def known(db: Session, submission: Submission, outcome: Outcome) -> dict[str, Any]:
    """What the workbench holds about `submission` now, as the snapshot keeps it."""
    org = submission.organisation_id
    dropped = submission.dropped
    industry = industry_of(db, submission)
    score = current_score(db, submission)
    claims = Counter(
        (loss.line.value if loss.line else "unknown")
        for loss in submission.losses
        if not loss.excluded
    )
    versions: dict[str, Any] = {}
    for kind in ConfigKind:
        version = current_version(db, org, kind)
        versions[kind.value] = (
            {"id": str(version.id), "number": version.number} if version is not None else None
        )
    effective = submission.effective_date
    return {
        "broker": {"id": str(submission.broker_id), "name": submission.broker.name},
        "office": (
            {"id": str(submission.office_id), "name": submission.office.name}
            if submission.office is not None
            else None
        ),
        "lines": [line for line in (submission.lines or []) if line not in dropped],
        "dropped_lines": sorted(dropped),
        "industry_type": (
            {"key": industry.key, "name": industry.name}
            if not isinstance(industry, str)
            else {"missing": industry}
        ),
        "tier": score.tier.value if score is not None else None,
        "score": (
            {
                "state": score.state.value,
                "value": str(score.value) if score.value is not None else None,
                "factors": _without_premiums(score.factors or {}),
            }
            if score is not None
            else None
        ),
        # Missing is not zero: no effective date gives no count.
        "days_to_effective": (effective - outcome.occurred_on).days if effective else None,
        "claims": {"total": sum(claims.values()), "by_line": dict(sorted(claims.items()))},
        "versions": versions,
    }


def take(
    db: Session, submission: Submission, outcome: Outcome, *, reconstructed: bool
) -> QuoteSnapshot:
    """The snapshot for a quoted outcome; the one already taken if there is one."""
    held = db.scalar(select(QuoteSnapshot).where(QuoteSnapshot.outcome_id == outcome.id))
    if held is not None:
        return held
    snapshot = QuoteSnapshot(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        outcome_id=outcome.id,
        known=known(db, submission, outcome),
        reconstructed=reconstructed,
    )
    db.add(snapshot)
    db.flush()
    return snapshot


def of(db: Session, submission: Submission) -> QuoteSnapshot | None:
    found: QuoteSnapshot | None = db.scalar(
        select(QuoteSnapshot).where(
            QuoteSnapshot.organisation_id == submission.organisation_id,
            QuoteSnapshot.submission_id == submission.id,
        )
    )
    return found
