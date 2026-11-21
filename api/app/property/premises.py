"""The premises schedule (`m2i-property`): one row per premises with its insured value
and parts, filtered by state, city, sprinklered and a value range, sorted, and paged.

Filtering and sorting are done here, not in the web app. A premises whose total is
unknown is left out by a value range, never treated as zero, and the count of those
left out is returned. Unknown values sort last, whichever way the column is sorted.

A premises a person removed (depth contract DP12) stays in the list, after the others,
with its removal mark, and counts in no total; a removed building stays under its
premises, marked, and counts in none of the premises' figures.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import measures
from app.models import Building, Location, Submission, User
from app.property.schemas import (
    PremisesBuilding,
    PremisesOut,
    PremisesRow,
    Range,
    Removal,
    Sprinklered,
    ValueSum,
)
from app.property.values import UNKNOWN, address, roof_age, sum_of, value_sum
from app.schemas import BuildingOut

PremisesSort = Literal[
    "number", "address", "city", "state", "total", "building_value", "contents_value",
    "business_income_value", "square_feet", "year_built", "stories",
]  # fmt: skip
PAGE_SIZE = 25


@dataclass(frozen=True)
class Filters:
    state: str | None = None
    city: str | None = None
    sprinklered: Sprinklered | None = None
    value_min: Decimal | None = None
    value_max: Decimal | None = None

    @property
    def has_range(self) -> bool:
        return self.value_min is not None or self.value_max is not None


def _sprinklered(buildings: list[Building]) -> Sprinklered:
    """Every building sprinklered is yes, none is no, a mix of known values is partly.
    A building not known, beside others that agree, makes the premises unknown."""
    values = [b.sprinklered for b in buildings]
    known = {v for v in values if v is not None}
    if len(known) > 1:
        return "partly"
    if not values or None in values:
        return "unknown"
    return "yes" if True in known else "no"


def _removal(record: Location | Building, names: dict[uuid.UUID, str]) -> Removal | None:
    if record.removed_at is None:
        return None
    return Removal(
        removed_at=record.removed_at,
        removed_by=names.get(record.removed_by_user_id) if record.removed_by_user_id else None,
        reason=record.removed_reason,
    )


def _building_out(
    building: Building, submission: Submission, names: dict[uuid.UUID, str]
) -> PremisesBuilding:
    return PremisesBuilding(
        **BuildingOut.model_validate(building).model_dump(),
        roof_age=roof_age(building, submission),
        removal=_removal(building, names),
    )


def remover_names(db: Session, submission: Submission) -> dict[uuid.UUID, str]:
    """The names of the people who removed a premises or building on the submission."""
    marked: list[Location | Building] = [*submission.locations]
    marked += [b for loc in submission.locations for b in loc.buildings]
    ids = {r.removed_by_user_id for r in marked if r.removed_by_user_id is not None}
    if not ids:
        return {}
    return {
        u.id: u.name
        for u in db.scalars(
            select(User).where(User.organisation_id == submission.organisation_id, User.id.in_(ids))
        )
    }


def row(
    location: Location, submission: Submission, names: dict[uuid.UUID, str] | None = None
) -> PremisesRow:
    """One premises. Its figures are over its buildings not removed; for a removed
    premises they are its own, shown struck through, and count in no total."""
    names = names or {}
    buildings: list[Building] = list(measures.present(location.buildings))
    years = [b.year_built for b in buildings]
    known_years = [y for y in years if y is not None]
    stories = [b.stories for b in buildings]
    known_stories = [n for n in stories if n is not None]
    kinds = sorted({str(b.construction_type) for b in buildings if b.construction_type})
    if any(b.construction_type is None for b in buildings):
        kinds.append(UNKNOWN)
    return PremisesRow(
        location_id=location.id,
        number=location.number,
        street=location.street,
        city=location.city,
        state=location.state,
        postal_code=location.postal_code,
        address=address(location),
        total=sum_of(buildings, "total"),
        building_value=sum_of(buildings, "building"),
        contents_value=sum_of(buildings, "contents"),
        business_income_value=sum_of(buildings, "business_income"),
        square_feet=value_sum(
            (
                Decimal(b.square_feet) if b.square_feet is not None else None,
                Decimal(b.square_feet or 0),
                b.square_feet is not None,
            )
            for b in buildings
        ),
        year_built=Range(
            low=min(known_years) if known_years else None,
            high=max(known_years) if known_years else None,
            unknown=len(years) - len(known_years),
        ),
        stories=Range(
            low=min(known_stories) if known_stories else None,
            high=max(known_stories) if known_stories else None,
            unknown=len(stories) - len(known_stories),
        ),
        construction=kinds,
        sprinklered=_sprinklered(buildings),
        buildings=[_building_out(b, submission, names) for b in location.buildings],
        latitude=location.latitude,
        longitude=location.longitude,
        removal=_removal(location, names),
    )


def _matches(r: PremisesRow, f: Filters) -> bool:
    if f.state and r.state.upper() != f.state.upper():
        return False
    if f.city and r.city.strip().lower() != f.city.strip().lower():
        return False
    if f.sprinklered and r.sprinklered != f.sprinklered:
        return False
    if f.has_range:
        value = r.total.value
        if value is None:
            return False
        if f.value_min is not None and value < f.value_min:
            return False
        if f.value_max is not None and value > f.value_max:
            return False
    return True


def _sort_value(r: PremisesRow, sort: PremisesSort) -> Any:
    match sort:
        case "number":
            return r.number
        case "address":
            return r.address.lower()
        case "city":
            return (r.city.lower(), r.number)
        case "state":
            return (r.state, r.city.lower(), r.number)
        case "year_built":
            return r.year_built.low
        case "stories":
            return r.stories.high
        case (
            "total"
            | "building_value"
            | "contents_value"
            | "business_income_value"
            | ("square_feet")
        ):
            value: ValueSum = getattr(r, sort)
            return value.value


def premises(
    db: Session,
    submission: Submission,
    filters: Filters,
    sort: PremisesSort = "number",
    descending: bool = False,
    page: int = 1,
    page_size: int = PAGE_SIZE,
) -> PremisesOut:
    locations = sorted(submission.locations, key=lambda loc: loc.number)
    names = remover_names(db, submission)
    every = [row(loc, submission, names) for loc in locations]
    rows = [r for r in every if r.removal is None]
    removed = [r for r in every if r.removal is not None]
    matched = [r for r in rows if _matches(r, filters)]
    unranged = replace(filters, value_min=None, value_max=None)
    left_out = (
        sum(1 for r in rows if r.total.value is None and _matches(r, unranged))
        if filters.has_range
        else 0
    )
    known = [r for r in matched if _sort_value(r, sort) is not None]
    unknown = [r for r in matched if _sort_value(r, sort) is None]
    known.sort(key=lambda r: (_sort_value(r, sort), r.number), reverse=descending)
    unknown.sort(key=lambda r: r.number)
    gone = sorted((r for r in removed if _matches(r, filters)), key=lambda r: r.number)
    ordered = known + unknown + gone
    start = (max(page, 1) - 1) * page_size
    return PremisesOut(
        rows=ordered[start : start + page_size],
        total=len(rows),
        removed=len(removed),
        matched=len(ordered),
        unknown_value_left_out=left_out,
        states=sorted({r.state for r in every}),
        cities=sorted({r.city for r in every}, key=str.lower),
    )
