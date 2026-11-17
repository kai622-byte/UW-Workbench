"""The premises schedule (`m2i-property`): one row per premises with its insured value
and parts, filtered by state, city, sprinklered and a value range, sorted, and paged.

Filtering and sorting are done here, not in the web app. A premises whose total is
unknown is left out by a value range, never treated as zero, and the count of those
left out is returned. Unknown values sort last, whichever way the column is sorted.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Any, Literal

from app.models import Location, Submission
from app.property.schemas import PremisesOut, PremisesRow, Range, Sprinklered, ValueSum
from app.property.values import UNKNOWN, address, sum_of, value_sum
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


def _sprinklered(location: Location) -> Sprinklered:
    """Every building sprinklered is yes, none is no, a mix of known values is partly.
    A building not known, beside others that agree, makes the premises unknown."""
    values = [b.sprinklered for b in location.buildings]
    known = {v for v in values if v is not None}
    if len(known) > 1:
        return "partly"
    if not values or None in values:
        return "unknown"
    return "yes" if True in known else "no"


def row(location: Location) -> PremisesRow:
    buildings = list(location.buildings)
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
        sprinklered=_sprinklered(location),
        buildings=[BuildingOut.model_validate(b) for b in buildings],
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
    submission: Submission,
    filters: Filters,
    sort: PremisesSort = "number",
    descending: bool = False,
    page: int = 1,
    page_size: int = PAGE_SIZE,
) -> PremisesOut:
    locations = sorted(submission.locations, key=lambda loc: loc.number)
    rows = [row(loc) for loc in locations]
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
    ordered = known + unknown
    start = (max(page, 1) - 1) * page_size
    return PremisesOut(
        rows=ordered[start : start + page_size],
        total=len(rows),
        matched=len(matched),
        unknown_value_left_out=left_out,
        states=sorted({r.state for r in rows}),
        cities=sorted({r.city for r in rows}, key=str.lower),
    )
