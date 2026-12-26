"""The exposure views of the portfolio (exposure research 6.10): each line's own measures,
cut by state, class, class group, hazard group, industry type and quarter of the
effective date; the fleet's make-up; insured value by place, building and grade.

This module works out no exposure figure of its own. A submission's totals and rows come
from the Exposure topic's function (`app.risk.exposure.view`), its premises
and buildings from property's (`app.property.values.placed`, `app.property.grades`), and
every sum is `amount_of`, so "at least" and "unknown" are counted the
way the topic counts them. What is added here is only the book: the same measure of the
same line, added across submissions.

- **Unlike measures are never added.** A chart is one measure of one line (for `each`,
  of one class and unit); sales, payroll and area, or two lines' payroll, are never in
  one figure. A money measure and a count are never in one chart.
- **Every cut carries its "unknown"**, even when nothing is in it, and a total with a
  row lacking its amount is "at least".
- **A removed row counts for nothing** (DP12), as in the topic.
- Every part opens exactly the submissions behind it (the `x` cut, `members`).
"""

from __future__ import annotations

import re
import unicodedata
import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from urllib.parse import quote, unquote

from sqlalchemy import ColumnElement, exists, or_, select
from sqlalchemy.orm import Session, selectinload

from app import clock, measures
from app.enums import GradeSubject, Line
from app.models import Building, Exposure, Insured, Location, Submission, Vehicle, VehicleGroup
from app.portfolio import filters
from app.portfolio.book import Entry, read
from app.portfolio.common import BadCut
from app.portfolio.over_time import label_of, period_of
from app.portfolio.schemas import (
    ChartBookOut,
    Count,
    ExposureBookOut,
    LineHeldOut,
    MeasureBookOut,
    MeasureOptionOut,
    PartBookOut,
    Queue,
    RenewalChangeOut,
)
from app.property import grades as property_grades
from app.property import values as property_values
from app.property.schemas import GradeValue
from app.risk import exposure as topic
from app.risk.schemas import AmountOut, ExposureViewOut
from app.rules.values import LINE_LABELS

UNKNOWN = "unknown"
# (line, measure, unit): `unit` is empty but for `each`, where it names the class and unit.
Key = tuple[str, str, str]

# Measures the topic shows that are not exposure rows: worked from vehicles and buildings.
VEHICLES = (Line.COMMERCIAL_AUTO.value, "vehicles", "")
POWER_UNITS = (Line.COMMERCIAL_AUTO.value, "power_units", "")
VEHICLES_LISTED = (Line.COMMERCIAL_AUTO.value, "vehicles_listed", "")
VEHICLE_VALUE = (Line.COMMERCIAL_AUTO.value, "vehicle_value", "")
INSURED_VALUE = (Line.PROPERTY.value, "insured_value", "")
_WORKED: dict[Key, tuple[str, str]] = {
    # key: (label, kind)
    VEHICLES: ("Vehicles (power units and trailers)", "count"),
    POWER_UNITS: ("Power units", "count"),
    VEHICLES_LISTED: ("Vehicles listed by number", "count"),
    VEHICLE_VALUE: ("Stated value of vehicles", "money"),
    INSURED_VALUE: ("Total insured value", "money"),
}

DIMENSIONS: dict[str, str] = {
    "state": "By state",
    "class": "By class",
    "class_group": "By class group",
    "hazard_group": "By hazard group",
    "industry_type": "By industry type",
    "quarter": "By quarter of the effective date",
    "type": "By type",
    "radius": "By radius",
    "use": "By business use",
    "age": "By age",
    "county": "By county",
    "postcode": "By postcode",
    "construction": "By construction",
    "occupancy": "By occupancy",
    "protection": "By protection class",
    "year_built": "By year built",
    "size": "By truck size",
}
# The parts of a by-postcode, by-county or by-class chart shown before the rest are left out
# of the chart (and counted under it).
_LONG = {"postcode": 15, "county": 15, "class": 20}


def measure_label(key: Key) -> str:
    _, measure, unit = key
    if key in _WORKED:
        return _WORKED[key][0]
    words = measure.replace("_", " ").capitalize()
    if unit:
        code, _, unit_label = unit.partition("|")
        words = f"{words}: {unit_label or 'units'} of class {code}"
    return words


def kind_of(key: Key) -> str:
    if key in _WORKED:
        return _WORKED[key][1]
    return topic.kind_of(key[1])


# -- one submission, cut every way -----------------------------------------------------------


Split = dict[str, dict[str, tuple[str, list[AmountOut]]]]  # dim -> part key -> (label, amounts)


@dataclass
class Held:
    """What one submission holds, by measure: its total and each cut of it."""

    total: dict[Key, AmountOut] = field(default_factory=dict)
    parts: dict[Key, Split] = field(default_factory=lambda: defaultdict(dict))
    # Rows of each cut placed by the insured's address, naming no state of their own.
    by_insured: dict[Key, dict[str, int]] = field(default_factory=lambda: defaultdict(dict))

    def add(self, key: Key, dim: str, part: str, label: str, amount: AmountOut) -> None:
        self.parts[key].setdefault(dim, {}).setdefault(part, (label, []))[1].append(amount)


def _one(value: Decimal | int | None) -> AmountOut:
    return topic.amount_of([None if value is None else Decimal(value)])


def combined(amounts: Iterable[AmountOut]) -> AmountOut:
    """Amounts of one measure added together, still "at least" when any part is."""
    rows = unknown = 0
    known: Decimal | None = None
    for a in amounts:
        rows += a.rows
        unknown += a.unknown
        if a.known is not None:
            known = (known or Decimal(0)) + a.known
    return AmountOut(
        value=known if unknown == 0 and rows else None, known=known, unknown=unknown, rows=rows
    )


def _building(building: Building) -> AmountOut:
    """A building's insured value as property sums it: unknown, with what was given as its
    known part ("at least"), as the Property topic says (decision P31)."""
    value = property_values.measure_of(building, "total")
    if value is not None:
        return AmountOut(value=value, known=value, unknown=0, rows=1)
    gave = property_values.gave_any(building, "total")
    known = property_values.given_of(building, "total") if gave else None
    return AmountOut(value=None, known=known, unknown=1, rows=1)


def _quarter(effective: date | None) -> tuple[str, str]:
    if effective is None:
        return UNKNOWN, "unknown"
    key = period_of(effective, "quarter")[0]
    return key, label_of(key)


def _unit(class_code: str | None, unit_label: str | None) -> str:
    return f"{class_code or ''}|{unit_label or ''}"


# A county's trailing kind, taken off to match names (`county_name_key`); the same list as
# the web app's `countyKey` (`web/src/lib/maps.ts`), whose tests share these cases.
_COUNTY_KIND = re.compile(
    r"\s(county|parish|borough|census area|municipality|city and borough|city)$"
)


def county_name_key(name: str) -> str:
    """A county's name reduced for matching, as the web app's `countyKey` reduces it: lower
    case, no accents or punctuation, "Saint" as "st", and its trailing kind ("County",
    "Parish", "city" …) taken off. An independent city keeps "|city": it shares its name
    with a county in Virginia, Maryland and Missouri and is not that county."""
    text = unicodedata.normalize("NFKD", name)
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    text = re.sub(r"[.'\u2019]", "", text)
    text = re.sub(r"[^a-z0-9]+", " ", text).strip()
    text = re.sub(r"^saint\s", "st ", text)
    text = re.sub(r"^sainte\s", "ste ", text)
    city: bool | None = None
    while kind := _COUNTY_KIND.search(text):
        if city is None:
            city = kind.group(1) == "city"
        text = text[: kind.start()].strip()
    return f"{text}|city" if city else text


def county_part(state: str, county: str | None) -> tuple[str, str] | None:
    """The county cut's part for a county as written: its key and label, the form saved
    addresses and views carry. Two spellings of one county are two parts here; the chart
    adds them together and a cut opens both (`same_county`)."""
    if not county:
        return None
    return f"{state}:{county}", f"{county}, {state}"


def same_county(part: str) -> str:
    """A county part's key reduced to its state and matching name: the parts that reduce
    alike are one county, whatever spelling a saved cut names it by."""
    if part == UNKNOWN:
        return part
    state, _, county = part.partition(":")
    return f"{state.strip().upper()}:{county_name_key(county)}"


def _place(
    state: str | None,
    location_id: uuid.UUID | None,
    locations: dict[uuid.UUID, Location],
    insured: Insured | None,
) -> tuple[str | None, str | None, bool]:
    """Where an exposure row is in the portfolio's cuts: its own state; else the state of
    the premises it names; else, last, the insured's address (the owner's ruling). The
    county is the premises' (when in the row's state), else the insured's when the state
    came from it. The third value says the insured's address placed it. For the book's
    cuts only: nothing is written back to the row."""
    loc = locations.get(location_id) if location_id else None
    if loc is not None and loc.removed_at is not None:
        loc = None
    if state:
        return state, loc.county if loc and loc.state == state else None, False
    if loc and loc.state:
        return loc.state, loc.county, False
    if insured and insured.state:
        return insured.state, insured.county, True
    return None, None, False


def _whole(out: Held, entry: Entry, key: Key, total: AmountOut) -> None:
    """A measure's total, and the two cuts the book gives every measure: industry type and
    quarter. Call it once for each measure: a second call, from another job too, would
    replace the total and add to the two cuts."""
    industry = (entry.industry.key, entry.industry.name) if entry.industry else (UNKNOWN, "unknown")
    quarter = _quarter(entry.effective_date)
    out.total[key] = total
    out.add(key, "industry_type", industry[0], industry[1], total)
    out.add(key, "quarter", quarter[0], quarter[1], total)


def _add_exposure_rows(
    out: Held, submission: Submission, entry: Entry, view: ExposureViewOut
) -> None:
    """The measures given as exposure rows, by place and by class."""
    locations = {loc.id: loc for loc in submission.locations}
    for line in view.lines:
        present = [r for r in line.rows if r.removed_at is None]
        for t in line.totals:
            key: Key = (
                line.line,
                t.measure,
                _unit(t.class_code, t.unit_label) if t.class_code else "",
            )
            _whole(out, entry, key, t.total)
            rows = [
                r
                for r in present
                if r.measure == t.measure
                and (
                    not t.class_code or (r.class_code, r.unit_label) == (t.class_code, t.unit_label)
                )
            ]
            for r in rows:
                amount = _one(r.amount)
                info = r.class_info
                state, county, by_insured = _place(
                    r.state, r.location_id, locations, submission.insured
                )
                out.add(key, "state", state or UNKNOWN, state or "unknown", amount)
                county_key, county_label = (state and county_part(state, county)) or (
                    UNKNOWN,
                    "unknown",
                )
                out.add(key, "county", county_key, county_label, amount)
                if by_insured:
                    for dim in ("state", "county") if county_key != UNKNOWN else ("state",):
                        counts = out.by_insured[key]
                        counts[dim] = counts.get(dim, 0) + 1
                code = r.class_code
                out.add(
                    key,
                    "class",
                    code or UNKNOWN,
                    f"{code} {r.class_description}"
                    if code and r.class_description
                    else code or "unknown",
                    amount,
                )
                group = info.group if info and info.group else None
                hazard = info.hazard_group if info and info.hazard_group else None
                out.add(key, "class_group", group or UNKNOWN, group or "unknown", amount)
                out.add(key, "hazard_group", hazard or UNKNOWN, hazard or "unknown", amount)


def _add_vehicles(out: Held, submission: Submission, entry: Entry, effective: date) -> None:
    """The fleet's make-up from its vehicle groups, and the vehicles listed by number, each
    by its age on `effective`."""
    groups = measures.present(submission.vehicle_groups)
    if groups:
        _whole(out, entry, VEHICLES, topic.amount_of(Decimal(g.count) for g in groups))
        power = measures.power_units(submission)
        _whole(
            out,
            entry,
            POWER_UNITS,
            AmountOut(
                value=Decimal(power.value) if power.value is not None else None,
                known=power.known,
                unknown=power.unknown,
                rows=len(groups),
            ),
        )
        _whole(out, entry, VEHICLE_VALUE, topic.amount_of(g.total_value for g in groups))
        for g in groups:
            count, value = _one(g.count), _one(g.total_value)
            # The group's power units by the measures' own rule (`power_units`): none for
            # trailers, unknown for a truck group that does not say which.
            trailer = measures._is_trailer(g)
            power_count = None if trailer else (_one(g.count) if trailer is False else _one(None))
            kind = str(g.vehicle_type)
            words = kind.replace("_", " ") + (f", {g.unit}" if g.unit else "")
            for dim, part, label in (
                ("type", f"{kind}:{g.unit or ''}", words),
                ("radius", str(g.radius) if g.radius else None,
                 str(g.radius).replace("_", " ") if g.radius else None),
                ("use", str(g.business_use) if g.business_use else None,
                 str(g.business_use) if g.business_use else None),
                ("state", g.garaging_state, g.garaging_state),
            ):  # fmt: skip
                out.add(VEHICLES, dim, part or UNKNOWN, label or "unknown", count)
                if power_count is not None:
                    out.add(POWER_UNITS, dim, part or UNKNOWN, label or "unknown", power_count)
            out.add(VEHICLE_VALUE, "type", kind, kind.replace("_", " "), value)
            # Trucks by size; any other vehicle is not a truck, not one of unknown size.
            truck = kind == "trucks_tractors_trailers"
            size = str(g.truck_size) if g.truck_size else None
            size_part = (size or UNKNOWN) if truck else "not_a_truck"
            size_label = (size.replace("_", " ") if size else "unknown") if truck else "not a truck"
            out.add(VEHICLE_VALUE, "size", size_part, size_label, value)
            out.add(VEHICLES, "size", size_part, size_label, count)
            if power_count is not None:
                out.add(POWER_UNITS, "size", size_part, size_label, power_count)
            state = g.garaging_state
            out.add(VEHICLE_VALUE, "state", state or UNKNOWN, state or "unknown", value)
    # Vehicles listed by number, with or without a group (a schedule may come alone).
    listed = measures.present(submission.vehicles)
    if listed:
        _whole(out, entry, VEHICLES_LISTED, _one(len(listed)))
        for v in listed:
            age = measures.vehicle_age(v, effective).value
            part = UNKNOWN if age is None else str(age)
            label = "unknown" if age is None else f"{age} year{'' if age == 1 else 's'}"
            out.add(VEHICLES_LISTED, "age", part, label, _one(1))


def _add_insured_value(
    out: Held,
    submission: Submission,
    entry: Entry,
    by_grade: dict[GradeSubject, list[GradeValue]] | None,
) -> None:
    """Insured value by place, building and grade, where property is asked for."""
    if Line.PROPERTY.value in submission.lines:
        placed = property_values.placed(submission)
        if placed:
            _whole(out, entry, INSURED_VALUE, combined(_building(p.building) for p in placed))
            for p in placed:
                loc, b = p.location, p.building
                value = _building(b)
                decade = f"{b.year_built // 10 * 10}s" if b.year_built else None
                construction = str(b.construction_type) if b.construction_type else None
                protection = str(b.protection_class) if b.protection_class is not None else None
                county_cut = county_part(loc.state, loc.county)
                for dim, part, label in (
                    ("state", loc.state, loc.state),
                    ("county", county_cut[0] if county_cut else None,
                     county_cut[1] if county_cut else None),
                    ("postcode", loc.postal_code, loc.postal_code),
                    ("construction", construction,
                     construction.replace("_", " ") if construction else None),
                    ("occupancy", b.occupancy, b.occupancy),
                    ("protection", protection, f"Class {protection}" if protection else None),
                    ("year_built", decade, decade),
                ):  # fmt: skip
                    out.add(INSURED_VALUE, dim, part or UNKNOWN, label or "unknown", value)
            for subject, graded in (by_grade or {}).items():
                for g in graded:
                    grade = str(g.grade) if g.grade else UNKNOWN
                    amount = AmountOut(
                        value=g.value.value,
                        known=g.value.at_least if g.value.given else None,
                        unknown=g.value.unknown,
                        rows=g.buildings,
                    )
                    out.add(
                        INSURED_VALUE,
                        f"grade:{subject}",
                        grade,
                        "not graded" if grade == UNKNOWN else grade.replace("_", " "),
                        amount,
                    )


def held(
    db: Session,
    submission: Submission,
    entry: Entry,
    by_grade: dict[GradeSubject, list[GradeValue]] | None,
    classes: topic.ClassCache,
) -> Held:
    """`submission`'s exposure by measure, every part of it from the Exposure topic's
    figures and property's, the book's cuts (industry type, quarter) from `entry`.
    `by_grade` is `property_grades.insured_value_by_grade`'s answer for it, read for the
    whole book at once; `classes` is the class tables' answers kept across the book."""
    out = Held()
    # The topic's view only where there are exposure rows: vehicles and buildings are read
    # through the same shared functions the topic reads them with (`app.measures`,
    # `app.property`), so the history's thousands of rows are not each viewed whole.
    if submission.exposures:
        _add_exposure_rows(out, submission, entry, topic.view(db, submission, classes))
    effective = submission.effective_date or clock.today(db, submission.organisation_id)
    _add_vehicles(out, submission, entry, effective)
    _add_insured_value(out, submission, entry, by_grade)
    return out


def _holding() -> ColumnElement[bool]:
    """Submissions with anything that measures exposure and that no person removed:
    exposure rows, vehicle groups or premises (so the rest are not read one by one)."""
    sub, org = Submission.id, Submission.organisation_id
    return or_(
        *(
            exists(
                select(t.id).where(
                    t.organisation_id == org, t.submission_id == sub, t.removed_at.is_(None)
                )
            )
            for t in (Exposure, VehicleGroup, Vehicle, Location)
        )
    )


def held_all(
    db: Session, organisation_id: uuid.UUID, entries: Sequence[Entry]
) -> dict[uuid.UUID, Held]:
    """`held` for every entry that holds anything."""
    by_id = {e.id: e for e in entries}
    if not by_id:
        return {}
    found = db.scalars(
        select(Submission)
        .where(
            Submission.organisation_id == organisation_id,
            Submission.id.in_(list(by_id)),
            _holding(),
        )
        .options(
            selectinload(Submission.exposures),
            selectinload(Submission.exposure_periods),
            selectinload(Submission.underlying_policies),
            selectinload(Submission.vehicle_groups),
            selectinload(Submission.vehicles),
            selectinload(Submission.locations).selectinload(Location.buildings),
        )
    ).all()
    # Per-file lookups are made once for the book: a round trip each would grow with it.
    grades = property_grades.insured_value_by_grade_all(
        db, organisation_id, [s for s in found if Line.PROPERTY.value in s.lines]
    )
    classes: topic.ClassCache = {}
    return {s.id: held(db, s, by_id[s.id], grades.get(s.id), classes) for s in found}


# -- the book --------------------------------------------------------------------------------


def encode(*parts: str) -> str:
    return ":".join(quote(p, safe="") for p in parts)


def part_cut(key: Key, dim: str, part: str) -> str:
    return "x:" + encode(*key, dim, part)


def whole_cut(key: Key) -> str:
    return "x:" + encode(*key, "all", "all")


def _in(h: Held, key: Key, dim: str, part: str) -> bool:
    if dim == "all":
        return key in h.total
    held = h.parts.get(key, {}).get(dim, {})
    if dim == "county":
        return any(same_county(p) == same_county(part) for p in held)
    return part in held


def members(db: Session, organisation_id: uuid.UUID, args: list[str]) -> set[uuid.UUID]:
    """The `x` cut: the submissions holding a part of a measure (or the measure at all)."""
    if len(args) != 5:
        raise BadCut("x needs line, measure, unit, cut and part")
    line, measure, unit, dim, part = (unquote(a) for a in args)
    if line not in LINE_LABELS or not (
        dim in DIMENSIONS or dim == "all" or dim.startswith("grade:")
    ):
        raise BadCut("x: an unknown line or cut")
    entries = read(db, organisation_id, filters.PortfolioFilters())
    return {
        sid
        for sid, h in held_all(db, organisation_id, entries).items()
        if _in(h, (line, measure, unit), dim, part)
    }


def held_members(db: Session, organisation_id: uuid.UUID, args: list[str]) -> set[uuid.UUID]:
    """The `held` cut: submissions requesting the line that hold nothing measuring it."""
    if len(args) != 2 or args[1] != "none" or args[0] not in LINE_LABELS:
        raise BadCut("held needs a line and none")
    entries = read(db, organisation_id, filters.PortfolioFilters(line=Line(args[0])))
    holding = held_all(db, organisation_id, entries)
    return {e.id for e in entries if not _holds_line(holding.get(e.id), args[0])}


def _holds_line(h: Held | None, line: str) -> bool:
    return h is not None and any(k[0] == line for k in h.total)


def _chart(dim: str, key: Key, helds: dict[uuid.UUID, Held], whole: AmountOut) -> ChartBookOut:
    # By county, the spellings of one county are one part, its submissions counted once,
    # under the first of its spellings in order (an unmerged county keeps its own).
    one = same_county if dim == "county" else (lambda part: part)
    spellings: dict[str, dict[str, str]] = defaultdict(dict)
    merged: dict[str, tuple[list[AmountOut], set[uuid.UUID]]] = {}
    for sid, h in helds.items():
        for part, (label, amounts) in h.parts.get(key, {}).get(dim, {}).items():
            spellings[one(part)].setdefault(part, label)
            slot = merged.setdefault(one(part), ([], set()))
            slot[0].extend(amounts)
            slot[1].add(sid)
    grouped: dict[str, tuple[str, list[AmountOut], set[uuid.UUID]]] = {}
    for at, (amounts, sids) in merged.items():
        first = min(spellings[at])
        grouped[first] = (spellings[at][first], amounts, sids)
    parts = [
        PartBookOut(
            key=part,
            label=label,
            amount=(amount := combined(amounts)),
            risks=len(sids),
            share=share(amount.known, whole.known),
            cut=part_cut(key, dim, part),
        )
        for part, (label, amounts, sids) in grouped.items()
    ]
    if dim in ("quarter", "year_built"):
        # Time reads in its own order, oldest first.
        parts.sort(key=lambda p: (p.key == UNKNOWN, p.key))
    elif dim.startswith("grade:"):
        # Grades in their own order, lowest first, as the Hazard and crime grades topic.
        order = ["very_low", "low", "moderate", "high", "very_high"]
        parts.sort(key=lambda p: (p.key == UNKNOWN, order.index(p.key) if p.key in order else 9))
    else:
        parts.sort(key=lambda p: (p.key == UNKNOWN, -(p.amount.known or 0), p.label))
    if not any(p.key == UNKNOWN for p in parts):
        # Every cut carries its unknown, even when nothing is in it.
        parts.append(
            PartBookOut(
                key=UNKNOWN,
                label="unknown",
                amount=AmountOut(value=Decimal(0), known=None, unknown=0, rows=0),
                risks=0,
                share=None,
                cut=part_cut(key, dim, UNKNOWN),
            )
        )
    title = DIMENSIONS.get(dim) or f"By {dim.split(':', 1)[1].replace('_', ' ')} grade"
    every = list(parts) if dim == "county" else None
    limit = _LONG.get(dim)
    folded = 0
    if limit and len(parts) > limit + 1:
        folded = len(parts) - limit - 1
        parts = parts[:limit] + [p for p in parts if p.key == UNKNOWN]
    placed_by_insured = sum(h.by_insured.get(key, {}).get(dim, 0) for h in helds.values())
    return ChartBookOut(
        dim=dim,
        title=title,
        parts=parts,
        folded=folded,
        every_part=every,
        placed_by_insured=placed_by_insured,
    )


def share(part: Decimal | None, whole: Decimal | None) -> Decimal | None:
    """`part` of `whole`, or None when either is unknown or the whole is nought."""
    if part is None or not whole:
        return None
    return (part / whole).quantize(Decimal("0.0001"))


def options(helds: dict[uuid.UUID, Held]) -> list[MeasureOptionOut]:
    risks: dict[Key, int] = defaultdict(int)
    for h in helds.values():
        for key in h.total:
            risks[key] += 1
    order = [line.value for line in Line]
    return [
        MeasureOptionOut(
            line=Line(k[0]),
            measure=k[1],
            unit=k[2],
            label=measure_label(k),
            kind=kind_of(k),
            risks=n,
        )
        for k, n in sorted(risks.items(), key=lambda kv: (order.index(kv[0][0]), -kv[1], kv[0]))
    ]


def measure_book(
    db: Session,
    key: Key,
    helds: dict[uuid.UUID, Held],
    entries: Sequence[Entry],
) -> MeasureBookOut:
    """One measure of one line across the book, cut every way the measure has."""
    having = {sid: h for sid, h in helds.items() if key in h.total}
    total = combined(h.total[key] for h in having.values())
    dims: list[str] = []
    for h in having.values():
        for dim in h.parts.get(key, {}):
            if dim not in dims:
                dims.append(dim)
    order = list(DIMENSIONS)
    dims.sort(key=lambda d: (order.index(d) if d in order else len(order), d))
    return MeasureBookOut(
        line=Line(key[0]),
        measure=key[1],
        unit=key[2],
        label=measure_label(key),
        kind=kind_of(key),
        total=total,
        risks=Count(key="risks", label="Risks", count=len(having), queue={"cut": whole_cut(key)}),
        charts=[_chart(dim, key, having, total) for dim in dims],
        renewals=renewals(db, key, entries, having),
    )


def renewals(
    db: Session, key: Key, entries: Sequence[Entry], having: dict[uuid.UUID, Held]
) -> list[RenewalChangeOut]:
    """The measure on each renewal beside the earlier term, from the topic's comparison
    (`app.risk.exposure.renewal_changes`). Only for exposure rows."""
    if key in _WORKED:
        return []
    line, measure, unit = key
    code = unit.partition("|")[0] if unit else None
    out: list[RenewalChangeOut] = []
    for e in entries:
        if e.id not in having:
            continue
        submission = db.get(Submission, e.id)
        if submission is None or submission.renewal_of_submission_id is None:
            continue
        changes = [
            c
            for c in topic.renewal_changes(db, submission)
            if c.line == line and c.measure == measure and (code is None or c.class_code == code)
        ]
        if not changes:
            continue
        now = combined(c.now for c in changes if c.now)
        earlier = combined(c.earlier for c in changes if c.earlier)
        change = None
        if now.value is not None and earlier.value:
            change = ((now.value - earlier.value) / earlier.value).quantize(Decimal("0.0001"))
        out.append(
            RenewalChangeOut(
                submission_id=e.id,
                reference=e.reference,
                earlier_reference=changes[0].earlier_reference,
                now=now,
                earlier=earlier,
                change=change,
            )
        )
    return out


def book(
    db: Session,
    organisation_id: uuid.UUID,
    f: filters.PortfolioFilters,
    chosen: Key | None,
) -> tuple[ExposureBookOut, dict[uuid.UUID, Held], list[Entry]]:
    entries = read(db, organisation_id, f)
    helds = held_all(db, organisation_id, entries)
    offered = options(helds)
    if chosen is None or not any((o.line, o.measure, o.unit) == chosen for o in offered):
        # The measure most risks hold, so the view opens on the widest picture.
        widest = max(offered, key=lambda o: o.risks) if offered else None
        chosen = (widest.line.value, widest.measure, widest.unit) if widest else None
    lines: list[LineHeldOut] = []
    for line in Line:
        if line == Line.EXCESS:
            # Excess has no measure of its own: its exposure is the lines under it.
            continue
        requesting = [e for e in entries if line in e.lines]
        if not requesting:
            continue
        nothing = [e for e in requesting if not _holds_line(helds.get(e.id), line.value)]
        queue: Queue = {**_line_queue(f, line), "cut": f"held:{line.value}:none"}
        lines.append(
            LineHeldOut(
                line=line,
                requesting=len(requesting),
                nothing_held=Count(
                    key="nothing_held", label="Nothing held", count=len(nothing), queue=queue
                ),
            )
        )
    out = ExposureBookOut(
        risks=len(entries),
        holding=len(helds),
        synthetic=sum(1 for e in entries if e.synthetic),
        options=offered,
        lines=lines,
        measure=measure_book(db, chosen, helds, entries) if chosen else None,
    )
    return out, helds, entries


def _line_queue(f: filters.PortfolioFilters, line: Line) -> Queue:
    from app.portfolio.views import row_queue

    return row_queue(f, "line", line.value)


__all__ = ["book", "combined", "held", "held_all", "held_members", "members"]
