"""Facts: what was extracted, where from, and a person's confirmation or correction."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import facts as facts_module
from app import vin
from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.enums import FactStatus
from app.extraction import fields
from app.intake import notes, review
from app.models import Fact, Submission, User, Vehicle
from app.routers.common import check_allowed, get_submission_or_404
from app.schemas import ConfirmFactsRequest, FactList, OverrideRequest
from app.triage.run import follow_review
from app.workflow import intake as intake_actions
from app.workflow import ownership

router = APIRouter(tags=["facts"])

Reader = Annotated[User, Depends(require(Permission.SUBMISSION_READ))]
Reviewer = Annotated[User, Depends(require(Permission.FACT_REVIEW))]


def _get_fact(db: Session, user: User, fact_id: uuid.UUID) -> tuple[Fact, Submission]:
    fact = db.scalar(
        select(Fact).where(Fact.id == fact_id, Fact.organisation_id == user.organisation_id)
    )
    if fact is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fact not found")
    return fact, db.get_one(Submission, fact.submission_id)


@router.get("/submissions/{submission_id}/facts")
def list_facts(db: DbSession, user: Reader, submission_id: uuid.UUID) -> FactList:
    """Every fact on the submission with its provenance: document, page or cell, quote,
    the provider and version that read it, what the checks flagged, and its review status."""
    return review.fact_list(db, get_submission_or_404(db, user, submission_id))


@router.post("/facts/{fact_id}/confirm")
def confirm_fact(db: DbSession, user: Reviewer, fact_id: uuid.UUID) -> FactList:
    """Accept a proposed value as it stands, or keep one that a later paper contradicts."""
    fact, submission = _get_fact(db, user, fact_id)
    check_allowed(submission, user, intake_actions.REVIEW_FACTS)
    settled = fact.status != FactStatus.PROPOSED
    if settled and notes.key_of_fact(fact) not in notes.contradicted(db, submission):
        raise HTTPException(status.HTTP_409_CONFLICT, f"This value is already {fact.status.value}")
    return _confirm(db, submission, user, [fact])


def _confirm(db: Session, submission: Submission, user: User, facts: list[Fact]) -> FactList:
    if not facts:
        return review.fact_list(db, submission)
    scored = follow_review(
        db, submission, facts, lambda: review.confirm(db, submission, user, facts)
    )
    return review.fact_list(db, submission).model_copy(update={"score_failed": not scored})


@router.post("/submissions/{submission_id}/facts/confirm")
def confirm_facts(
    db: DbSession, user: Reviewer, submission_id: uuid.UUID, body: ConfirmFactsRequest
) -> FactList:
    """Accept several proposed values at once. Values already reviewed are left alone."""
    submission = get_submission_or_404(db, user, submission_id)
    check_allowed(submission, user, intake_actions.REVIEW_FACTS)
    facts = db.scalars(
        select(Fact).where(
            Fact.submission_id == submission.id,
            Fact.id.in_(body.fact_ids),
            Fact.status == FactStatus.PROPOSED,
        )
    ).all()
    return _confirm(db, submission, user, list(facts))


def _vehicle_number(db: Session, fact: Fact, given: str) -> str:
    """A corrected identification number, held as its column and the list hold one:
    normalised, 17 characters, and not another vehicle's on the same list. The model year
    is left as it stands (correcting it is its own fact)."""
    number = vin.normalise(given)
    if len(number) != 17:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"An identification number has 17 characters; this has {len(number)}",
        )
    other = db.scalar(
        select(Vehicle.id).where(
            Vehicle.organisation_id == fact.organisation_id,
            Vehicle.submission_id == fact.submission_id,
            Vehicle.vin == number,
            Vehicle.id != fact.subject_id,
        )
    )
    if other is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Vehicle {number} is already on the list")
    return number


@router.post("/facts/{fact_id}/override")
def override_fact(
    db: DbSession, user: Reviewer, fact_id: uuid.UUID, body: OverrideRequest
) -> FactList:
    """Replace a value with the reviewer's own, with a reason. The value that was proposed
    is kept beside it."""
    fact, submission = _get_fact(db, user, fact_id)
    check_allowed(submission, user, intake_actions.REVIEW_FACTS)
    if ownership.gives_expiring_premium(fact.field):
        refused = ownership.may_give_expiring_premium(submission, user)
        if refused:
            raise HTTPException(status.HTTP_409_CONFLICT, refused)
    found = fields.spec_for_fact(fact.subject_type, fact.field)
    if body.estimated and (found is None or not found[1].may_be_estimated):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "This value cannot be given as an estimate"
        )
    if found is None and fact.field.startswith("custom."):
        custom = facts_module.custom_spec(db, submission.organisation_id, fact.field)
        found = (custom.group, custom.spec) if custom else None
    typed: Any = body.value
    if found is not None:
        try:
            typed = fields.entered(found[1], body.value)
        except ValueError as exc:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"Not a valid {found[1].label.lower()}: {exc}",
            ) from exc
        if fact.subject_type == "vehicle" and fact.field == "vin":
            typed = _vehicle_number(db, fact, typed)
    elif body.value is None or body.value == "":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Give a value")
    new_value = fields.to_json(typed)
    if new_value == fact.value and body.estimated == fact.estimated:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "That is the current value; confirm it instead"
        )

    def save() -> None:
        review.override(db, submission, user, fact, typed, new_value, body.reason, body.estimated)

    scored = follow_review(db, submission, [fact], save)
    return review.fact_list(db, submission).model_copy(update={"score_failed": not scored})
