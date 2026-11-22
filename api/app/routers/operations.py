"""The Operations page's route (`m5g-portfolio`; depth contract section 5): the times
between milestones and the ratios beside them, read with `operations:read`. The view by
named underwriter is a filter on it, open to the same roles."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.models import User
from app.operations import times
from app.operations.schemas import By, OperationsOut
from app.portfolio.filters import PortfolioFilters

router = APIRouter(prefix="/operations", tags=["operations"])

Reader = Annotated[User, Depends(require(Permission.OPERATIONS_READ))]
Filters = Annotated[PortfolioFilters, Depends()]


@router.get("")
def operations(db: DbSession, user: Reader, f: Filters, by: By = "line") -> OperationsOut:
    """For the submissions the filters select: the working days from received to each
    milestone (median and the middle half), waiting on the broker apart, how many each
    figure rests on and how many are unknown; by `by`. Changes nothing."""
    return times.operations(db, user.organisation_id, f, by)
