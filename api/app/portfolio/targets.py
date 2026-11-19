"""The CUO's portfolio targets: a count per line, industry type or governing state, for a
year, of submissions or of bound policies. Set without approval and logged (contract
P16)."""

from __future__ import annotations

import re
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import activity
from app.enums import Line, TargetDimension
from app.models import PortfolioTarget, User
from app.portfolio.views import industry_names
from app.rules.values import LINE_LABELS
from app.schemas import PortfolioTargetIn

STATE = re.compile(r"^[A-Z]{2}$")
MEASURE_WORDS = {"submissions": "submissions", "bound": "bound policies"}


class TargetError(ValueError):
    """A target that names no line, industry type or state the workbench knows."""


def listed(db: Session, organisation_id: uuid.UUID, year: int | None) -> list[PortfolioTarget]:
    query = select(PortfolioTarget).where(PortfolioTarget.organisation_id == organisation_id)
    if year is not None:
        query = query.where(PortfolioTarget.year == year)
    return list(
        db.scalars(
            query.order_by(
                PortfolioTarget.year.desc(),
                PortfolioTarget.dimension,
                PortfolioTarget.key,
                PortfolioTarget.measure,
            )
        )
    )


def get(db: Session, organisation_id: uuid.UUID, target_id: uuid.UUID) -> PortfolioTarget | None:
    """The organisation's target with this id, or None."""
    return db.scalar(
        select(PortfolioTarget).where(
            PortfolioTarget.id == target_id,
            PortfolioTarget.organisation_id == organisation_id,
        )
    )


def label(db: Session, organisation_id: uuid.UUID, dimension: TargetDimension, key: str) -> str:
    """What the target is for, in words; raises TargetError for a key nothing has."""
    if dimension == TargetDimension.LINE:
        if key not in {line.value for line in Line}:
            raise TargetError(f"No line of business called {key!r}")
        return LINE_LABELS[key]
    if dimension == TargetDimension.INDUSTRY_TYPE:
        names = industry_names(db, organisation_id)
        if key not in names:
            raise TargetError(f"No industry type {key!r} in the current appetite guide")
        return names[key]
    if not STATE.match(key):
        raise TargetError("A state is its two-letter abbreviation, for example TX")
    return key


def set_target(db: Session, user: User, given: PortfolioTargetIn) -> PortfolioTarget:
    """Set (or change) the target for a year, dimension, key and measure, logged."""
    key = given.key.strip().upper() if given.dimension == TargetDimension.STATE else given.key
    what = label(db, user.organisation_id, given.dimension, key)
    target = db.scalar(
        select(PortfolioTarget).where(
            PortfolioTarget.organisation_id == user.organisation_id,
            PortfolioTarget.year == given.year,
            PortfolioTarget.dimension == given.dimension,
            PortfolioTarget.key == key,
            PortfolioTarget.measure == given.measure,
        )
    )
    before = target.target if target else None
    if target is None:
        target = PortfolioTarget(
            organisation_id=user.organisation_id,
            year=given.year,
            dimension=given.dimension,
            key=key,
            measure=given.measure,
            target=given.target,
        )
        db.add(target)
    else:
        target.target = given.target
    db.flush()
    words = f"{MEASURE_WORDS[given.measure.value]} for {what} in {given.year}"
    activity.record(
        db,
        organisation_id=user.organisation_id,
        action="portfolio.target_set",
        subject_type="portfolio_target",
        subject_id=target.id,
        summary=(
            f"Target set: {given.target} {words}"
            if before is None
            else f"Target changed from {before} to {given.target} {words}"
        ),
        user=user,
        details={
            "year": given.year,
            "dimension": given.dimension.value,
            "key": key,
            "measure": given.measure.value,
            "before": before,
            "target": given.target,
        },
    )
    return target


def remove_target(db: Session, user: User, target: PortfolioTarget) -> None:
    try:
        what = label(db, user.organisation_id, target.dimension, target.key)
    except TargetError:  # an industry type a later appetite guide dropped
        what = target.key
    activity.record(
        db,
        organisation_id=user.organisation_id,
        action="portfolio.target_removed",
        subject_type="portfolio_target",
        subject_id=target.id,
        summary=(
            f"Target removed: {target.target} {MEASURE_WORDS[target.measure.value]} "
            f"for {what} in {target.year}"
        ),
        user=user,
        details={
            "year": target.year,
            "dimension": target.dimension.value,
            "key": target.key,
            "measure": target.measure.value,
            "before": target.target,
        },
    )
    db.delete(target)
    db.flush()
