"""Property (contract section 3, `m2i-property`, `m5i-property`): insured values,
construction and protection, the premises schedule, and the hazard and crime grades.
Premises and buildings are added, removed and restored through the shared rows
(`app.routers.rows`, depth contract DP12)."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.models import User
from app.outside import location_grades
from app.property import grades as property_grades
from app.property.premises import PAGE_SIZE, Filters, PremisesSort
from app.property.premises import premises as premises_list
from app.property.schemas import (
    ConstructionOut,
    GradesOut,
    InsuredValuesOut,
    PremisesOut,
    Sprinklered,
)
from app.property.values import construction as construction_of
from app.property.values import insured_values
from app.routers.common import check_allowed, get_submission_or_404
from app.workflow import property as actions

router = APIRouter(tags=["property"])

Reader = Annotated[User, Depends(require(Permission.SUBMISSION_READ))]
Requester = Annotated[User, Depends(require(Permission.OUTSIDE_DATA_REQUEST))]
Reviewer = Annotated[User, Depends(require(Permission.FACT_REVIEW))]

PROPERTY = "/submissions/{submission_id}/property"


@router.get(f"{PROPERTY}/values")
def values(db: DbSession, user: Reader, submission_id: uuid.UUID) -> InsuredValuesOut:
    """The total insured value and its parts, as sums, averages and by premises, with the
    buildings whose values were not all given."""
    return insured_values(get_submission_or_404(db, user, submission_id))


@router.get(f"{PROPERTY}/construction")
def construction(db: DbSession, user: Reader, submission_id: uuid.UUID) -> ConstructionOut:
    """How the buildings spread across construction, decade built, occupancy, protection
    class and sprinklers, each with its "unknown" group."""
    return construction_of(get_submission_or_404(db, user, submission_id))


@router.get(f"{PROPERTY}/premises")
def premises(
    db: DbSession,
    user: Reader,
    submission_id: uuid.UUID,
    state: str | None = None,
    city: str | None = None,
    sprinklered: Sprinklered | None = None,
    value_min: Decimal | None = None,
    value_max: Decimal | None = None,
    sort: PremisesSort = "number",
    order: Literal["asc", "desc"] = "asc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=500)] = PAGE_SIZE,
) -> PremisesOut:
    """The premises schedule, filtered, sorted and paged, each with its buildings."""
    submission = get_submission_or_404(db, user, submission_id)
    filters = Filters(
        state=state or None,
        city=city or None,
        sprinklered=sprinklered,
        value_min=value_min,
        value_max=value_max,
    )
    return premises_list(db, submission, filters, sort, order == "desc", page, page_size)


@router.get(f"{PROPERTY}/grades")
def grades(db: DbSession, user: Reader, submission_id: uuid.UUID) -> GradesOut:
    """The latest hazard and crime grades: per peril and kind of crime, the highest grade
    and the spread across premises, with when they were fetched."""
    return property_grades.grades(db, get_submission_or_404(db, user, submission_id))


@router.post(f"{PROPERTY}/grades")
def request_grades(
    db: DbSession,
    user: Requester,
    submission_id: uuid.UUID,
    scheduler: property_grades.GradesScheduler,
) -> GradesOut:
    """Fetch the hazard and crime grades for every premises, or fetch them again. The
    stand-in answers at once; the public sources (depth contract 16) answer in the
    background, and the topic shows `Working` until they have."""
    submission = get_submission_or_404(db, user, submission_id)
    check_allowed(submission, user, actions.REQUEST_LOCATION_GRADES)
    try:
        if location_grades.live():
            asked = property_grades.ask(db, submission, user)
            if asked is not None:
                # Committed before it is scheduled: the work runs in a session of its own.
                db.commit()
                scheduler.fetch(submission.id, user.id, asked.id)
        else:
            property_grades.request(db, submission, user)
    except property_grades.Refused as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    db.flush()
    return property_grades.grades(db, submission)
