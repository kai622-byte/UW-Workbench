"""The values of a claim and of a loss run period as `get_losses` serves them, built by one
function each, so the check of a side can build them again from the record and compare
like with like (depth contract 17, A16)."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.agent.tools.base import known
from app.models import Loss, LossPeriod
from app.schemas import LossOut


def claim_values(claim: LossOut) -> dict[str, Any]:
    return {
        "claim_number": known(claim.claim_number),
        "line": known(claim.line),
        "policy_year": known(claim.policy_year),
        "date_of_loss": known(claim.date_of_loss),
        "status": known(claim.status),
        "paid": known(claim.paid),
        "reserved": known(claim.reserved),
        "incurred": known(claim.incurred),
        "description": known(claim.description),
        "carrier": known(claim.carrier),
        "policy_period_start": known(claim.policy_period_start),
        "policy_period_end": known(claim.policy_period_end),
        "valuation_date": known(claim.valuation_date),
        "date_reported": known(claim.date_reported),
        # A person excludes or includes it again: a change the check must see.
        "excluded": claim.excluded,
    }


def period_values(period: LossPeriod) -> dict[str, Any]:
    return {
        "line": known(period.line),
        "period_start": known(period.period_start),
        "period_end": known(period.period_end),
        "carrier": known(period.carrier),
        "valuation_date": known(period.valuation_date),
    }


def held_now(
    db: Session, organisation_id: uuid.UUID, subject_type: str | None, record_id: uuid.UUID
) -> dict[str, Any] | None:
    """The values of the claim or period as held now; None when it is no longer held.
    A claim's values are those of its `LossOut`, the part of `ClaimOut` they are read
    from, so one row is read, not every claim of the submission."""
    if subject_type == "loss":
        claim = db.get(Loss, record_id)
        if claim is None or claim.organisation_id != organisation_id:
            return None
        return claim_values(LossOut.model_validate(claim))
    if subject_type == "loss_period":
        period = db.get(LossPeriod, record_id)
        if period is None or period.organisation_id != organisation_id:
            return None
        return period_values(period)
    return None
