"""The portfolio's routes (`m2g-portfolio`, `m5g-portfolio`): its views behind one filter
bar, and the CUO's targets. Reading needs `portfolio:read`; setting a target needs `config:edit`."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app import clock
from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.enums import Line
from app.models import User
from app.portfolio import bands as size_bands
from app.portfolio import exposure as exposure_views
from app.portfolio import over_time, premium, shapes, views
from app.portfolio import targets as target_rules
from app.portfolio.filters import PortfolioFilters
from app.portfolio.schemas import (
    ExposureBookOut,
    ExposuresOut,
    Measure,
    MonthRow,
    OverTimeOut,
    OverviewOut,
    PortfolioFilterOptions,
    PremiumBookOut,
    ProducerPage,
    TargetsViewOut,
    TeamOut,
)
from app.routers.submissions import queue_filters
from app.schemas import (
    PortfolioTargetIn,
    PortfolioTargetOut,
)

router = APIRouter(prefix="/portfolio", tags=["portfolio"])

Reader = Annotated[User, Depends(require(Permission.PORTFOLIO_READ))]
Editor = Annotated[User, Depends(require(Permission.CONFIG_EDIT))]
Filters = Annotated[PortfolioFilters, Depends()]
Page = Annotated[int, Query(ge=1)]
PageSize = Annotated[int, Query(ge=1, le=200)]


@router.get("/filters")
def filter_options(db: DbSession, user: Reader) -> PortfolioFilterOptions:
    """What the filter bar offers, with the values present in the data."""
    return shapes.filter_options(db, user.organisation_id, queue_filters(db, user).underwriters)


@router.get("/overview")
def overview(db: DbSession, user: Reader, f: Filters) -> OverviewOut:
    """The flow from submissions to quoted and bound, where they stand now, and the counts
    by tier and by state of the score."""
    return views.overview(db, user.organisation_id, f)


@router.get("/exposures")
def exposures(
    db: DbSession, user: Reader, f: Filters, measure: Measure = "submissions"
) -> ExposuresOut:
    """A measure by governing state and by industry type, with how many lack it."""
    return views.exposures(db, user.organisation_id, f, measure)


@router.get("/exposure")
def exposure_book(
    db: DbSession,
    user: Reader,
    f: Filters,
    # Not `line`: that is the bar's filter, which a chosen measure must not narrow.
    measure_line: Line | None = None,
    measure: Annotated[str | None, Query(max_length=40)] = None,
    unit: Annotated[str, Query(max_length=120)] = "",
    bands: Annotated[str | None, Query(max_length=400, description="Cut points: 1e6,5e6")] = None,
) -> ExposureBookOut:
    """Each line's own measures across the book, cut by state, class, class group, hazard
    group, industry type and quarter, with the risks by size band; never a sum of unlike
    measures. Every part opens its submissions."""
    chosen = (measure_line.value, measure, unit) if measure_line and measure else None
    try:
        cuts = size_bands.parse(bands)
    except size_bands.BadBands as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error
    out, helds, _ = exposure_views.book(db, user.organisation_id, f, chosen)
    if out.measure is not None:
        key = (out.measure.line.value, out.measure.measure, out.measure.unit)
        # Bands the person moved belong to the measure they were moved on.
        out.measure.bands = size_bands.bands(key, helds, cuts if chosen == key else None)
    return out


@router.get("/premium")
def premium_book(
    db: DbSession,
    user: Reader,
    f: Filters,
    of: premium.Of = "bound",
    by: premium.By = "line",
    premium_line: Line | None = None,
    measure: Annotated[str | None, Query(max_length=40)] = None,
    unit: Annotated[str, Query(max_length=120)] = "",
) -> PremiumBookOut:
    """Premium as reported on bound or quoted outcomes, by line, state or industry type,
    with how many lack the line's premium; the share of exposure on the same cut and the
    premium for a unit of one measure when a measure is chosen. Indicated figures are
    never in it."""
    key = (premium_line.value, measure, unit) if premium_line and measure else None
    return premium.premium_book(
        db, user.organisation_id, f, of=of, by=by, line=premium_line, measure=key
    )


@router.get("/mix")
def mix(
    db: DbSession,
    user: Reader,
    f: Filters,
    year: Annotated[int | None, Query(ge=2000, le=2100)] = None,
) -> TargetsViewOut:
    """Counts by line, industry type and state for the year, beside the targets."""
    today = clock.today(db, user.organisation_id)
    return views.targets_view(db, user.organisation_id, f, year or today.year, today)


@router.get("/over-time")
def series_over_time(
    db: DbSession, user: Reader, f: Filters, by: over_time.By = "month"
) -> OverTimeOut:
    """The quote rate, the bind rate, the share Attractive and the submissions by month or
    quarter of the effective date, with the indications; narrowed to one underwriter by
    the bar."""
    return over_time.over_time(db, user.organisation_id, f, by)


@router.get("/team")
def team(db: DbSession, user: Reader, f: Filters) -> TeamOut:
    """Each underwriter's submissions, quoted and bound, with rates beside the average."""
    return views.team(db, user.organisation_id, f)


@router.get("/team/months")
def team_months(db: DbSession, user: Reader, f: Filters) -> list[MonthRow]:
    """Monthly counts by tier for what the filters select (one underwriter, from a row)."""
    return views.months(db, user.organisation_id, f)


SortOrder = Literal["asc", "desc"]


@router.get("/brokers")
def brokers(
    db: DbSession,
    user: Reader,
    f: Filters,
    q: str | None = None,
    sort: views.ProducerSort = "submissions",
    order: SortOrder = "desc",
    page: Page = 1,
    page_size: PageSize = 50,
    as_of: date | None = None,
) -> ProducerPage:
    """Brokers with their counts and rates, and their hit ratio as triage works it out."""
    return views.brokers(
        db,
        user.organisation_id,
        f,
        as_of=as_of or clock.today(db, user.organisation_id),
        q=q,
        sort=sort,
        order=order,
        page=page,
        page_size=page_size,
    )


@router.get("/offices")
def offices(
    db: DbSession,
    user: Reader,
    f: Filters,
    q: str | None = None,
    sort: views.ProducerSort = "submissions",
    order: SortOrder = "desc",
    page: Page = 1,
    page_size: PageSize = 50,
) -> ProducerPage:
    """Broker offices with their counts, rates and indications."""
    return views.offices(
        db, user.organisation_id, f, q=q, sort=sort, order=order, page=page, page_size=page_size
    )


@router.get("/producers")
def producers(
    db: DbSession,
    user: Reader,
    f: Filters,
    q: str | None = None,
    sort: views.ProducerSort = "submissions",
    order: SortOrder = "desc",
    page: Page = 1,
    page_size: PageSize = 50,
) -> ProducerPage:
    """Producers with their counts and rates."""
    return views.producers(
        db, user.organisation_id, f, q=q, sort=sort, order=order, page=page, page_size=page_size
    )


@router.get("/targets")
def list_targets(
    db: DbSession,
    user: Reader,
    year: Annotated[int | None, Query(ge=2000, le=2100)] = None,
) -> list[PortfolioTargetOut]:
    return [
        PortfolioTargetOut.model_validate(t)
        for t in target_rules.listed(db, user.organisation_id, year)
    ]


@router.put("/targets")
def set_target(db: DbSession, user: Editor, body: PortfolioTargetIn) -> PortfolioTargetOut:
    """Set or change one target. Logged; no approval (contract P16)."""
    try:
        target = target_rules.set_target(db, user, body)
    except target_rules.TargetError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error
    db.commit()
    return PortfolioTargetOut.model_validate(target)


@router.delete("/targets/{target_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_target(db: DbSession, user: Editor, target_id: uuid.UUID) -> None:
    target = target_rules.get(db, user.organisation_id, target_id)
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such target")
    target_rules.remove_target(db, user, target)
    db.commit()
