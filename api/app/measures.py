"""Values worked out from a submission's records and never stored (exposure research 6.4):
a line's total of one measure, power units and trailers, a vehicle's and a roof's age,
the count of named insureds, a premises' grade.

One definition each, so a rule, the Exposure topic and the portfolio say the same thing.
The rule catalogue names each as the `supplier` of its field. Every function answers a
`Worked`: the value, or None when it cannot be known (missing is not zero), and the
records it rests on. A removed record (depth contract DP12) counts for nothing.

**Unlike measures are never added** (the owner, 18 November 2026): a total is of one measure
on one line. A total is known only when every row behind it has its amount; otherwise
it says how many were unknown, for a screen to show "at least".
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

from app.enums import ExposureMeasure, Line, VehicleType, VehicleUnit
from app.models import Building, Exposure, NamedInsured, Submission, Vehicle, VehicleGroup


@dataclass(frozen=True)
class Worked:
    """A worked-out value. `value` is None when it cannot be known; `known` is the sum of
    what was given, and `unknown` how many records lacked their amount ("at least")."""

    value: Any
    records: tuple[Any, ...] = ()
    known: Decimal | None = None
    unknown: int = 0
    # Why it is unknown, in plain words, when it is.
    why: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


def present(records: Iterable[Any]) -> list[Any]:
    """The records a person has not removed."""
    return [r for r in records if getattr(r, "removed_at", None) is None]


# -- a line's totals ------------------------------------------------------------------------


def line_total(submission: Submission, line: Line, measure: ExposureMeasure | str) -> Worked:
    """The line's total of one measure over the term asked for: unknown when the line has
    no row of that measure, or any such row has no amount."""
    measure = ExposureMeasure(measure)
    rows = [
        e
        for e in present(submission.exposures)
        if Line(e.line) == line and ExposureMeasure(e.measure) == measure
    ]
    if not rows:
        return Worked(None, why=f"no {measure.value.replace('_', ' ')} is held for this line")
    given = [e.amount for e in rows if e.amount is not None]
    known = sum(given, Decimal(0))
    unknown = len(rows) - len(given)
    if unknown:
        return Worked(None, tuple(rows), known, unknown, why=f"{unknown} amount(s) unknown")
    return Worked(known, tuple(rows), known)


def _groups(submission: Submission) -> list[VehicleGroup]:
    return present(submission.vehicle_groups)


def _is_trailer(group: VehicleGroup) -> bool | None:
    """Whether the group is trailers: None when a truck group does not say which unit."""
    if VehicleType(group.vehicle_type) != VehicleType.TRUCKS_TRACTORS_TRAILERS:
        return False
    if group.unit is None:
        return None
    return VehicleUnit(group.unit) == VehicleUnit.TRAILER


def _count(submission: Submission, trailers: bool) -> Worked:
    groups = _groups(submission)
    if not groups:
        return Worked(None, why="no vehicles are held")
    total = 0
    unknown = 0
    for group in groups:
        kind = _is_trailer(group)
        if kind is None:
            unknown += group.count
        elif kind == trailers:
            total += group.count
    if unknown:
        return Worked(
            None,
            tuple(groups),
            Decimal(total),
            unknown,
            why="a group of trucks, tractors and trailers does not say which",
        )
    return Worked(total, tuple(groups), Decimal(total))


def power_units(submission: Submission, line: Line | None = None) -> Worked:
    """Vehicles that are not trailers, from the groups' counts (exposure research 6.1)."""
    return _count(submission, trailers=False)


def trailers(submission: Submission, line: Line | None = None) -> Worked:
    return _count(submission, trailers=True)


# -- ages and counts ------------------------------------------------------------------------


def _years(from_year: int | None, effective: date | None) -> int | None:
    if from_year is None or effective is None:
        return None
    return effective.year - int(from_year)


def vehicle_age(vehicle: Vehicle, effective: date | None) -> Worked:
    """Whole years from the model year to the effective date; unknown without either."""
    age = _years(vehicle.model_year, effective)
    return Worked(age, (vehicle,), why="" if age is not None else "model year or effective date")


def roof_age(building: Building, effective: date | None) -> Worked:
    """Whole years from the roof year to the effective date; unknown without either, and
    unknown when the roof year is after the effective date (the two disagree)."""
    age = _years(building.roof_year, effective)
    if age is not None and age < 0:
        return Worked(None, (building,), why="roof year after the effective date")
    return Worked(age, (building,), why="" if age is not None else "roof year or effective date")


def named_insured_count(submission: Submission) -> Worked:
    """Every named insured not removed, the first named insured included. Unknown when the
    submission holds none: the list has not been read or given."""
    named: Sequence[NamedInsured] = present(submission.named_insureds)
    if not named:
        return Worked(None, why="no named insureds are held")
    return Worked(len(named), tuple(named))


# -- a premises' grade ----------------------------------------------------------------------


def grade(grades: dict[str, str], subject: str) -> Worked:
    """A premises' grade for one subject, from the grades of the latest fetch (`grades`,
    by subject). Unknown when none was fetched or the source gave none for it."""
    found = grades.get(subject)
    return Worked(found, why="" if found else f"no {subject.replace('_', ' ')} grade")


# -- which exposure rows a rule on an exposure reads --------------------------------------


def exposures_of(submission: Submission, line: Line) -> list[Exposure]:
    return [e for e in present(submission.exposures) if Line(e.line) == line]
