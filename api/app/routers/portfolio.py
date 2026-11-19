"""The portfolio's routes (`m2g-portfolio`): five views behind one filter bar, and the
CUO's targets. Reading needs `portfolio:read`; setting a target needs `config:edit`."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select

from app import clock
from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.enums import Line, Stage
from app.models import Broker, Producer, Submission, User
from app.portfolio import targets as target_rules
from app.portfolio import views
from app.portfolio.filters import PortfolioFilters
from app.portfolio.schemas import (
    ExposuresOut,
    Measure,
    MonthRow,
    OverviewOut,
    PortfolioFilterOptions,
    ProducerOption,
    ProducerPage,
    TargetsViewOut,
    TeamOut,
)
from app.routers.submissions import queue_filters
from app.schemas import (
    BrokerSummary,
    IndustryOut,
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
    from app.models import IndustryType
    from app.rules.industry import current_appetite_version

    base = queue_filters(db, user)
    org = user.organisation_id
    brokers = db.scalars(
        select(Broker).where(Broker.organisation_id == org).order_by(Broker.name)
    ).all()
    producers = db.scalars(
        select(Producer).where(Producer.organisation_id == org).order_by(Producer.name)
    ).all()
    version = current_appetite_version(db, org)
    industries = (
        db.scalars(
            select(IndustryType)
            .where(IndustryType.version_id == version.id)
            .order_by(IndustryType.segment, IndustryType.name)
        ).all()
        if version
        else []
    )
    states: set[str] = set()
    for coverage in db.scalars(
        select(Submission.requested_coverage).where(Submission.organisation_id == org)
    ):
        for block in (coverage or {}).values():
            if isinstance(block, dict) and isinstance(block.get("governing_state"), str):
                states.add(block["governing_state"])
    return PortfolioFilterOptions(
        underwriters=base.underwriters,
        brokers=[BrokerSummary.model_validate(b) for b in brokers],
        producers=[ProducerOption(id=p.id, name=p.name, broker_id=p.broker_id) for p in producers],
        lines=list(Line),
        industry_types=[IndustryOut(key=i.key, name=i.name, segment=i.segment) for i in industries],
        segments=sorted({i.segment for i in industries}),
        states=sorted(s for s in states if s),
        stages=list(Stage),
    )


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


@router.get("/mix")
def mix(
    db: DbSession,
    user: Reader,
    f: Filters,
    year: Annotated[int | None, Query(ge=2000, le=2100)] = None,
) -> TargetsViewOut:
    """Counts by line, industry type and state for the year, beside the targets."""
    return views.targets_view(
        db, user.organisation_id, f, year or clock.today(db, user.organisation_id).year
    )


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
    from app.models import PortfolioTarget

    target = db.scalar(
        select(PortfolioTarget).where(
            PortfolioTarget.id == target_id,
            PortfolioTarget.organisation_id == user.organisation_id,
        )
    )
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such target")
    target_rules.remove_target(db, user, target)
    db.commit()
