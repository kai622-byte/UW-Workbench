"""Insured values and how the buildings spread (`m2i-property`).

Every sum follows contract decision P31. A building's total is known only when its
building, contents and business income values are all given (a zero counts as given).
A sum over buildings is known only when every building's value is; otherwise it is
unknown, and the sum of what was given is kept as "at least". Averages are over the
buildings whose value is known, and say how many were left out. Every distribution
counts its "unknown" group, so it adds up to the number of buildings.

A premises or building a person removed (depth contract DP12) counts for nothing here: a
removed premises takes its buildings with it. The figures say how many were removed.
A roof's age is worked out against the effective date (`app.measures.roof_age`), never
stored.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from app import measures
from app.enums import Line
from app.models import Building, Location, Submission
from app.property.schemas import (
    Bucket,
    ConstructionOut,
    InsuredValuesOut,
    Measure,
    MeasureOut,
    PremisesValue,
    Range,
    RoofBand,
    UnknownValue,
    ValueSum,
)

UNKNOWN = "unknown"
MEASURES: tuple[Measure, ...] = ("total", "building", "contents", "business_income")
# The parts of the total, as the building's fields.
PARTS: dict[str, str] = {
    "building": "building_value",
    "contents": "contents_value",
    "business_income": "business_income_value",
}
CENT = Decimal("0.01")


@dataclass(frozen=True)
class Placed:
    """A building with the premises it stands on."""

    location: Location
    building: Building


def has_property(submission: Submission) -> bool:
    return Line.PROPERTY in submission.lines


def gradable(submission: Submission) -> bool:
    """Whether its premises' hazard and crime grades are asked for: a rule on a premises
    may be about property or general liability (depth contract 4.4)."""
    return Line.PROPERTY in submission.lines or Line.GENERAL_LIABILITY in submission.lines


def address(location: Location) -> str:
    return f"{location.street}, {location.city} {location.state}"


def present_locations(submission: Submission) -> list[Location]:
    """The premises not removed, by number."""
    return sorted(measures.present(submission.locations), key=lambda loc: loc.number)


def present_buildings(location: Location) -> list[Building]:
    """A premises' buildings not removed; none when the premises itself is removed."""
    if location.removed_at is not None:
        return []
    return list(measures.present(location.buildings))


def placed(submission: Submission) -> list[Placed]:
    """Every building that counts, with its premises: none removed, none on a removed
    premises."""
    return [
        Placed(location, building)
        for location in present_locations(submission)
        for building in present_buildings(location)
    ]


def removed_counts(submission: Submission) -> tuple[int, int]:
    """Premises removed, and buildings removed (by themselves or with their premises)."""
    premises = sum(1 for loc in submission.locations if loc.removed_at is not None)
    buildings = sum(
        1
        for loc in submission.locations
        for b in loc.buildings
        if loc.removed_at is not None or b.removed_at is not None
    )
    return premises, buildings


def measure_of(building: Building, measure: Measure) -> Decimal | None:
    """The building's value for one measure, or None when it was not given."""
    if measure == "total":
        return building.total_insured_value
    value: Decimal | None = getattr(building, PARTS[measure])
    return value


def given_of(building: Building, measure: Measure) -> Decimal:
    """What was given towards the measure: for the total, the sum of the parts given."""
    if measure == "total":
        return building.known_insured_value
    return measure_of(building, measure) or Decimal(0)


def value_sum(values: Iterable[tuple[Decimal | None, Decimal, bool]]) -> ValueSum:
    """Sum (value, what was given, whether anything was given) per building: known only
    when there is at least one building and every value is known."""
    known = True
    count = 0
    given = 0
    unknown = 0
    at_least = Decimal(0)
    total = Decimal(0)
    for value, part, gave in values:
        count += 1
        at_least += part
        given += gave
        if value is None:
            known = False
            unknown += 1
        else:
            total += value
    return ValueSum(
        value=total if known and count else None, at_least=at_least, unknown=unknown, given=given
    )


def gave_any(building: Building, measure: Measure) -> bool:
    if measure == "total":
        return any(getattr(building, name) is not None for name in PARTS.values())
    return measure_of(building, measure) is not None


def sum_of(buildings: Iterable[Building], measure: Measure) -> ValueSum:
    return value_sum(
        (measure_of(b, measure), given_of(b, measure), gave_any(b, measure)) for b in buildings
    )


def _average(values: list[Decimal | None]) -> tuple[Decimal | None, int, int]:
    known = [v for v in values if v is not None]
    if not known:
        return None, 0, len(values)
    average = (sum(known, Decimal(0)) / len(known)).quantize(CENT, ROUND_HALF_UP)
    return average, len(known), len(values) - len(known)


def insured_values(submission: Submission) -> InsuredValuesOut:
    found = placed(submission)
    locations = present_locations(submission)
    by_measure: dict[Measure, MeasureOut] = {}
    for measure in MEASURES:
        average, averaged, left_out = _average([measure_of(p.building, measure) for p in found])
        by_measure[measure] = MeasureOut(
            sum=sum_of((p.building for p in found), measure),
            average=average,
            averaged=averaged,
            left_out=left_out,
            by_premises=[
                PremisesValue(
                    location_id=loc.id,
                    number=loc.number,
                    address=address(loc),
                    buildings=len(present_buildings(loc)),
                    value=sum_of(present_buildings(loc), measure),
                )
                for loc in locations
            ],
        )
    unknown = [
        UnknownValue(
            location_id=p.location.id,
            location_number=p.location.number,
            building_number=p.building.number,
            address=address(p.location),
            missing=[part for part, name in PARTS.items() if getattr(p.building, name) is None],
        )
        for p in found
        if p.building.total_insured_value is None
    ]
    removed_premises, removed_buildings = removed_counts(submission)
    return InsuredValuesOut(
        has_property=has_property(submission),
        premises=len(locations),
        buildings=len(found),
        measures=by_measure,
        unknown=unknown,
        removed_premises=removed_premises,
        removed_buildings=removed_buildings,
    )


# -- distributions -----------------------------------------------------------------------


def _buckets(
    buildings: list[Building], key: Callable[[Building], str | None], order: Callable[[str], Any]
) -> list[Bucket]:
    groups: dict[str, list[Building]] = {}
    for building in buildings:
        found = key(building)
        groups.setdefault(found if found is not None else UNKNOWN, []).append(building)
    keys = sorted((k for k in groups if k != UNKNOWN), key=order)
    if UNKNOWN in groups:
        keys.append(UNKNOWN)
    return [Bucket(key=k, count=len(groups[k]), value=sum_of(groups[k], "total")) for k in keys]


def _range(values: list[int | None]) -> Range:
    known = [v for v in values if v is not None]
    return Range(
        low=min(known) if known else None,
        high=max(known) if known else None,
        unknown=len(values) - len(known),
    )


def _decade(building: Building) -> str | None:
    return f"{building.year_built // 10 * 10}s" if building.year_built is not None else None


def _sprinklered(building: Building) -> str | None:
    if building.sprinklered is None:
        return None
    return "yes" if building.sprinklered else "no"


def _occupancy(building: Building) -> str | None:
    text = (building.occupancy or "").strip()
    return text or None


# Roof age bands, in whole years at the effective date: (key, lowest age, highest age).
ROOF_BANDS: tuple[tuple[str, int, int | None], ...] = (
    ("under_5", 0, 4),
    ("5_to_9", 5, 9),
    ("10_to_14", 10, 14),
    ("15_to_19", 15, 19),
    ("20_or_more", 20, None),
)


def roof_age(building: Building, submission: Submission) -> int | None:
    """Whole years from the roof year to the effective date; unknown without either, and
    unknown when the roof year is after the effective date (the two disagree, and a
    negative age is no age)."""
    age: int | None = measures.roof_age(building, submission.effective_date).value
    return age if age is None or age >= 0 else None


def _band(age: int | None) -> str | None:
    if age is None:
        return None
    for key, low, high in ROOF_BANDS:
        if age >= low and (high is None or age <= high):
            return key
    return None


def _share(part: Decimal | None, whole: Decimal | None) -> Decimal | None:
    if part is None or whole is None or whole == 0:
        return None
    return (part / whole).quantize(Decimal("0.0001"), ROUND_HALF_UP)


def roof_bands(submission: Submission, buildings: list[Building]) -> list[RoofBand]:
    """The share of buildings and of insured value in each roof age band, "unknown"
    counted. A share of value is known only when the band's value and the total are."""
    whole = sum_of(buildings, "total").value
    groups: dict[str, list[Building]] = {}
    for building in buildings:
        groups.setdefault(_band(roof_age(building, submission)) or UNKNOWN, []).append(building)
    keys = [key for key, _, _ in ROOF_BANDS if key in groups]
    if UNKNOWN in groups:
        keys.append(UNKNOWN)
    out = []
    for key in keys:
        value = sum_of(groups[key], "total")
        out.append(
            RoofBand(
                key=key,
                count=len(groups[key]),
                value=value,
                share_of_buildings=_share(Decimal(len(groups[key])), Decimal(len(buildings))),
                share_of_value=_share(value.value, whole),
            )
        )
    return out


def construction(submission: Submission) -> ConstructionOut:
    buildings = [p.building for p in placed(submission)]
    construction_order = {
        "frame": 0,
        "joisted_masonry": 1,
        "non_combustible": 2,
        "masonry_non_combustible": 3,
        "modified_fire_resistive": 4,
        "fire_resistive": 5,
    }
    average, averaged, left_out = _average(
        [Decimal(b.square_feet) if b.square_feet is not None else None for b in buildings]
    )
    return ConstructionOut(
        has_property=has_property(submission),
        buildings=len(buildings),
        construction=_buckets(
            buildings,
            lambda b: str(b.construction_type) if b.construction_type else None,
            lambda k: construction_order.get(k, 99),
        ),
        decade_built=_buckets(buildings, _decade, lambda k: k),
        occupancy=_buckets(buildings, _occupancy, lambda k: k.lower()),
        protection_class=_buckets(
            buildings,
            lambda b: str(b.protection_class) if b.protection_class is not None else None,
            int,
        ),
        sprinklered=_buckets(buildings, _sprinklered, lambda k: 0 if k == "yes" else 1),
        year_built=_range([b.year_built for b in buildings]),
        protection=_range([b.protection_class for b in buildings]),
        roof_year=_range([b.roof_year for b in buildings]),
        roof_age=_range([roof_age(b, submission) for b in buildings]),
        roof_bands=roof_bands(submission, buildings),
        effective_date=submission.effective_date,
        removed_buildings=removed_counts(submission)[1],
        average_area=average.quantize(Decimal(1), ROUND_HALF_UP) if average is not None else None,
        area_averaged=averaged,
        area_left_out=left_out,
    )
