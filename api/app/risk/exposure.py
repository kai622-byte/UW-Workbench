"""The Exposure topic (exposure research 6.4 and 6.8): one row per line, each measure with
its total and its parts, and every worked-out figure, from `exposure`, `exposure_period`,
`vehicle_group`, `vehicle`, `underlying_policy`, `location` and `building`.

One module, so the topic, the Renewal topic and the portfolio say the same thing. Every
figure is worked out here and never stored.

- **Unlike measures are never added** (the owner, 18 November 2026). A total is of one
  measure on one line; `each` is totalled only inside one class.
- **A total is known only when every row has its amount**, else it is "at least" the
  known part with the count of unknowns (contract decision P31).
- **A removed row counts for nothing** (DP12): it is listed, struck through, and leaves
  every total, part and figure.
- **A premium is shown with its source and used in no figure** (design decision 6).
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock, measures
from app.enums import (
    MEASURE_KINDS,
    ExposureMeasure,
    FactSource,
    GradeKind,
    GradeSubject,
    Line,
    VehicleType,
    VehicleUnit,
)
from app.facts import provider_words
from app.intake.apply import class_row_for
from app.models import (
    Building,
    Document,
    Exposure,
    ExposurePeriod,
    Fact,
    Location,
    LocationGrade,
    Submission,
    VehicleGroup,
)
from app.people import names as people_names
from app.risk.schemas import (
    AmountOut,
    ClassInfoOut,
    ExposureRowOut,
    ExposureViewOut,
    FigureOut,
    GradeCountOut,
    GradeRowOut,
    LineExposureOut,
    MeasureChangeOut,
    MeasureTotalOut,
    PartOut,
    PropertyExposureOut,
    RowSourceOut,
    TowerOut,
    UnderlyingRowOut,
    VehicleGroupRowOut,
    VehicleRowOut,
    VehiclesOut,
    YearRowOut,
)

# A fleet is five or more power units (exposure research 6.4).
FLEET = 5
LINE_ORDER = [line.value for line in Line]
_GRADE_ORDER = ["very_low", "low", "moderate", "high", "very_high"]


def kind_of(measure: ExposureMeasure | str) -> str:
    """What a measure counts: money, area, count or distance. Growth is read apart for
    money and counts (exposure research 6.4)."""
    return MEASURE_KINDS[ExposureMeasure(measure)]


# -- sums that may be "at least" -----------------------------------------------------------


def amount_of(values: Iterable[Decimal | None]) -> AmountOut:
    """The sum when every value is given; otherwise unknown, with the known part and the
    count of unknowns, for the screen to say "at least"."""
    given: list[Decimal] = []
    unknown = 0
    rows = 0
    for value in values:
        rows += 1
        if value is None:
            unknown += 1
        else:
            given.append(Decimal(value))
    known = sum(given, Decimal(0)) if given else None
    return AmountOut(
        value=known if unknown == 0 and rows else None, known=known, unknown=unknown, rows=rows
    )


def _parts(
    rows: list[Exposure], key: Callable[[Exposure], tuple[str, str] | None]
) -> list[PartOut]:
    """The measure split by `key` (a key and its label), largest first, unknown last. A
    row the key does not place is "unknown"."""
    groups: dict[str, tuple[str, list[Decimal | None]]] = {}
    for row in rows:
        placed = key(row) or ("unknown", "unknown")
        groups.setdefault(placed[0], (placed[1], []))[1].append(row.amount)
    parts = [
        PartOut(key=k, label=label, amount=amount_of(values))
        for k, (label, values) in groups.items()
    ]
    parts.sort(key=lambda p: (p.key == "unknown", -(p.amount.known or 0), p.label))
    return parts if len(parts) > 1 or (parts and parts[0].key != "unknown") else []


def _share(part: Decimal | None, whole: Decimal | None) -> Decimal | None:
    if part is None or whole is None or whole == 0:
        return None
    return (part / whole).quantize(Decimal("0.0001"))


def _ratio(top: Decimal | int | None, bottom: Decimal | int | None,
           places: str = "0.01") -> Decimal | None:  # fmt: skip
    if top is None or bottom is None or Decimal(bottom) == 0:
        return None
    return (Decimal(top) / Decimal(bottom)).quantize(Decimal(places))


# -- where a row was read --------------------------------------------------------------


ClassCache = dict[tuple[uuid.UUID, str, str | None, str], "ClassInfoOut | None"]
"""What the current class tables say of a (organisation, line, state, code), kept for one
read: the portfolio views the whole book's rows with one, so a code is looked up once."""


@dataclass
class _Lookup:
    """The facts, documents and people a submission's rows were read from, and the class
    tables' answers so far."""

    facts: dict[tuple[str, uuid.UUID], dict[str, Fact]]
    documents: dict[uuid.UUID, Document]
    people: dict[uuid.UUID, str]
    classes: ClassCache

    @classmethod
    def load(
        cls, db: Session, submission: Submission, classes: ClassCache | None = None
    ) -> _Lookup:
        by_row: dict[tuple[str, uuid.UUID], dict[str, Fact]] = defaultdict(dict)
        for fact in db.scalars(
            select(Fact).where(
                Fact.organisation_id == submission.organisation_id,
                Fact.submission_id == submission.id,
            )
        ):
            by_row[(fact.subject_type, fact.subject_id)][fact.field] = fact
        documents = {
            d.id: d
            for d in db.scalars(select(Document).where(Document.submission_id == submission.id))
        }
        people = people_names(
            db,
            (f.source_user_id for row in by_row.values() for f in row.values()),
            submission.organisation_id,
        )
        return cls(by_row, documents, people, {} if classes is None else classes)

    def row(self, subject: str, row_id: uuid.UUID) -> dict[str, Fact]:
        return self.facts.get((subject, row_id), {})

    def source(self, subject: str, row_id: uuid.UUID, lead: Iterable[str]) -> RowSourceOut:
        row = self.row(subject, row_id)
        fact = next((row[n] for n in lead if n in row), None) or next(iter(row.values()), None)
        return source_of(fact, self.documents, self.people)

    def flags(self, subject: str, row_id: uuid.UUID, names: Iterable[str]) -> list[str]:
        row = self.row(subject, row_id)
        found: list[str] = []
        for name in names:
            for flag in row[name].flags if name in row else []:
                if flag not in found:
                    found.append(flag)
        return found


def source_of(fact: Fact | None, documents: dict[uuid.UUID, Document],
              people: dict[uuid.UUID, str]) -> RowSourceOut:  # fmt: skip
    """Where a value was read, in words: a page of a document, a delivery, a person."""
    if fact is None:
        return RowSourceOut(kind="unknown", label="unknown")
    if fact.source_type == FactSource.DOCUMENT and fact.document_id in documents:
        document = documents[fact.document_id]
        where = f" {fact.cell}" if fact.cell else f" p{fact.page}" if fact.page else ""
        return RowSourceOut(
            kind="document",
            label=f"{document.filename}{where}",
            document_id=document.id,
            page=fact.page,
            quote=fact.quote,
        )
    if fact.source_type == FactSource.DELIVERY:
        return RowSourceOut(
            kind="delivery", label=f"Delivered by {fact.provider or 'an outside product'}"
        )
    if fact.source_type == FactSource.USER:
        who = people.get(fact.source_user_id) if fact.source_user_id else None
        return RowSourceOut(kind="person", label=f"Given by {who or 'a person'}")
    if fact.provider:
        words = provider_words(fact.provider)
        return RowSourceOut(kind="provider", label=words[0].upper() + words[1:])
    return RowSourceOut(kind="unknown", label="unknown")


# -- class tables --------------------------------------------------------------------------


def class_info(
    db: Session, submission: Submission, row: Exposure, cache: ClassCache | None = None
) -> ClassInfoOut | None:
    """What the current class table for the row's line and state says of its code, from
    `cache` when this read has asked already."""
    if row.class_code is None:
        return None
    key = (submission.organisation_id, str(row.line), row.state, row.class_code)
    if cache is not None and key in cache:
        return cache[key]
    info = _class_info(db, *key)
    if cache is not None:
        cache[key] = info
    return info


def _class_info(
    db: Session, organisation_id: uuid.UUID, line: str, state: str | None, code: str
) -> ClassInfoOut:
    table, found = class_row_for(db, organisation_id, line, state, code)
    if table is None:
        return ClassInfoOut(table=None, in_table=False)
    if found is None:
        return ClassInfoOut(table=table.name, in_table=False)
    return ClassInfoOut(
        table=table.name,
        in_table=True,
        description=found.description,
        measure=found.measure,
        unit_label=found.unit_label,
        group=found.group,
        hazard_group=found.hazard_group,
    )


def _class_checks(row: Exposure, info: ClassInfoOut | None, lookup: _Lookup) -> list[str]:
    """The check's findings on a row, against the class table current now (`info`: a table
    loaded since the row was read changes them), with any other flag its facts carry."""
    found: list[str] = []
    if info is not None and info.table is not None:
        if not info.in_table:
            found.append(f"Class {row.class_code} is not in the class table {info.table}")
        elif (
            info.measure is not None
            and info.measure != str(row.measure)
            # A class's headcount beside its payroll is the second measure workers
            # compensation keeps, not a measure that differs (exposure research 6.9).
            and not (info.measure == "payroll" and str(row.measure) == "employees")
        ):
            found.append(
                f"Class {row.class_code} is measured by {info.measure.replace('_', ' ')} in "
                f"{info.table}, not by {str(row.measure).replace('_', ' ')}"
            )
    for flag in lookup.flags("exposure", row.id, ("class_code", "measure")):
        # The read-time class checks are worked out again above, against today's table.
        if not flag.startswith("Class ") and flag not in found:
            found.append(flag)
    return found


# -- one line ---------------------------------------------------------------------------


def _measure_key(row: Exposure) -> tuple[str, str | None, str | None]:
    """Rows that may be added together: one measure, and for `each` one class and unit."""
    if ExposureMeasure(row.measure) == ExposureMeasure.EACH:
        return (row.measure, row.class_code, row.unit_label)
    return (row.measure, None, None)


def _class_key(row: Exposure) -> tuple[str, str] | None:
    if not row.class_code:
        return None
    return row.class_code, row.class_code + (
        f" {row.class_description}" if row.class_description else ""
    )


def _measure_totals(rows: list[Exposure], premises: dict[uuid.UUID, str]) -> list[MeasureTotalOut]:
    grouped: dict[tuple[str, str | None, str | None], list[Exposure]] = defaultdict(list)
    for row in rows:
        grouped[_measure_key(row)].append(row)
    order = [m.value for m in ExposureMeasure]
    totals: list[MeasureTotalOut] = []
    for (measure, code, unit), members in sorted(
        grouped.items(), key=lambda kv: (order.index(kv[0][0]), kv[0][1] or "")
    ):
        total = amount_of(r.amount for r in members)
        by_class = _parts(members, _class_key)
        largest = None
        if total.value and by_class and by_class[0].amount.value is not None:
            top = by_class[0]
            largest = FigureOut(
                key="largest_class",
                label=f"Largest class: {top.key}",
                value=_share(top.amount.value, total.value),
                unit="share",
            )
        totals.append(
            MeasureTotalOut(
                measure=ExposureMeasure(measure),
                kind=kind_of(measure),
                unit_label=unit,
                class_code=code,
                total=total,
                by_class=by_class,
                by_state=_parts(members, lambda r: (r.state, r.state) if r.state else None),
                by_premises=_parts(
                    members,
                    lambda r: (
                        (str(r.location_id), premises[r.location_id])
                        if r.location_id in premises
                        else None
                    ),
                ),
                largest_class=largest,
            )
        )
    return totals


def _total(totals: list[MeasureTotalOut], measure: ExposureMeasure) -> AmountOut | None:
    return next((t.total for t in totals if t.measure == measure and t.class_code is None), None)


def _years(submission: Submission, line: Line, lookup: _Lookup) -> list[YearRowOut]:
    periods = sorted(
        (p for p in submission.exposure_periods if Line(p.line) == line),
        key=lambda p: (p.measure, p.period_start),
    )
    out: list[YearRowOut] = []
    previous: dict[str, ExposurePeriod] = {}
    for period in periods:
        before = previous.get(period.measure) if period.removed_at is None else None
        # Only against the year just before: a year missing between leaves no change.
        follows = before is not None and abs((period.period_start - before.period_end).days) <= 31
        change = (
            _ratio(period.amount - before.amount, before.amount, "0.0001")
            if before is not None and follows and before.amount
            else None
        )
        out.append(
            YearRowOut(
                id=period.id,
                measure=ExposureMeasure(period.measure),
                kind=kind_of(period.measure),
                period_start=period.period_start,
                period_end=period.period_end,
                amount=period.amount,
                stated_as=period.kind,
                change=change,
                source=lookup.source("exposure_period", period.id, ("amount",)),
                removed_at=period.removed_at,
                removed_reason=period.removed_reason,
            )
        )
        if period.removed_at is None:
            previous[period.measure] = period
    return out


def _figures(
    line: Line, totals: list[MeasureTotalOut], vehicles: VehiclesOut | None
) -> list[FigureOut]:
    """The worked-out figures of exposure research 6.4 for a line, each unknown when a
    figure it rests on is."""
    found: list[FigureOut] = []
    if line == Line.WORKERS_COMPENSATION:
        payroll, employees = (
            _total(totals, ExposureMeasure.PAYROLL),
            _total(totals, ExposureMeasure.EMPLOYEES),
        )
        if payroll is not None and employees is not None:
            found.append(
                FigureOut(
                    key="payroll_per_employee",
                    label="Payroll a head",
                    value=_ratio(payroll.value, employees.value, "1"),
                    unit="money",
                    why=None
                    if payroll.value and employees.value
                    else "payroll or employees unknown",
                )
            )
    if line == Line.COMMERCIAL_AUTO and vehicles is not None:
        units = vehicles.power_units.value
        for measure, key, label in (
            (ExposureMeasure.DRIVERS, "drivers_per_power_unit", "Drivers a power unit"),
            (ExposureMeasure.MILES, "miles_per_power_unit", "Miles a power unit"),
        ):
            total = _total(totals, measure)
            if total is not None:
                found.append(
                    FigureOut(
                        key=key,
                        label=label,
                        value=_ratio(
                            total.value, units, "0.1" if measure == ExposureMeasure.DRIVERS else "1"
                        ),
                        unit="ratio",
                        why=None if total.value is not None and units else "a count unknown",
                    )
                )
    return found


def _line_out(
    db: Session,
    submission: Submission,
    line: Line,
    lookup: _Lookup,
    premises: dict[uuid.UUID, str],
    vehicles: VehiclesOut | None,
) -> LineExposureOut:
    rows = [e for e in submission.exposures if Line(e.line) == line]
    present = measures.present(rows)
    totals = _measure_totals(present, premises)
    listed = [
        ExposureRowOut(
            id=e.id,
            line=Line(e.line),
            class_code=e.class_code,
            class_description=e.class_description,
            state=e.state,
            location_id=e.location_id,
            premises=premises.get(e.location_id) if e.location_id else None,
            measure=ExposureMeasure(e.measure),
            kind=kind_of(e.measure),
            unit_label=e.unit_label,
            amount=e.amount,
            class_info=info,
            checks=_class_checks(e, info, lookup),
            source=lookup.source("exposure", e.id, ("amount", "measure", "class_code")),
            removed_at=e.removed_at,
            removed_reason=e.removed_reason,
        )
        for e in sorted(
            rows,
            key=lambda e: (e.removed_at is not None, e.measure, e.class_code or "", e.state or ""),
        )
        for info in [class_info(db, submission, e, lookup.classes)]
    ]
    unknown_classes = len({e.class_code for e in present if e.class_code and e.amount is None})
    classes = len({e.class_code for e in present if e.class_code})
    return LineExposureOut(
        line=line,
        requested=line.value in submission.lines,
        totals=totals,
        figures=_figures(line, totals, vehicles),
        rows=listed,
        years=_years(submission, line, lookup),
        classes=classes,
        classes_unknown=unknown_classes,
    )


# -- commercial auto -----------------------------------------------------------------------


def _vehicles(submission: Submission, lookup: _Lookup, effective: date | None) -> VehiclesOut:
    groups = submission.vehicle_groups
    present = measures.present(groups)
    power = measures.power_units(submission)
    trailers = measures.trailers(submission)

    def count(worked: measures.Worked) -> AmountOut:
        if not present:
            return AmountOut(value=None, known=None, unknown=0, rows=0)
        return AmountOut(
            value=Decimal(worked.value) if worked.value is not None else None,
            known=worked.known,
            unknown=worked.unknown,
            rows=len(present),
        )

    def group_parts(key: Callable[[VehicleGroup], tuple[str, str] | None]) -> list[PartOut]:
        split: dict[str, tuple[str, list[Decimal | None]]] = {}
        for group in present:
            placed = key(group) or ("unknown", "unknown")
            split.setdefault(placed[0], (placed[1], []))[1].append(Decimal(group.count))
        parts = [PartOut(key=k, label=lbl, amount=amount_of(v)) for k, (lbl, v) in split.items()]
        parts.sort(key=lambda p: (p.key == "unknown", -(p.amount.known or 0)))
        return parts

    def type_label(group: VehicleGroup) -> tuple[str, str]:
        words = str(group.vehicle_type).replace("_", " ")
        if group.truck_size:
            words += f", {str(group.truck_size).replace('_', ' ')}"
        if group.unit:
            words += f", {group.unit}"
        return f"{group.vehicle_type}:{group.truck_size}:{group.unit}", words

    listed = submission.vehicles
    rows: list[VehicleRowOut] = []
    ages: list[int | None] = []
    for vehicle in sorted(listed, key=lambda v: (v.removed_at is not None, v.vin)):
        age = measures.vehicle_age(vehicle, effective).value
        if vehicle.removed_at is None:
            ages.append(age)
        rows.append(
            VehicleRowOut(
                id=vehicle.id,
                vin=vehicle.vin,
                model_year=vehicle.model_year,
                model_year_from=vehicle.model_year_from,
                make=vehicle.make,
                model=vehicle.model,
                age=age,
                group_id=vehicle.vehicle_group_id,
                checks=lookup.flags("vehicle", vehicle.id, ("vin", "model_year", "make", "model")),
                source=lookup.source("vehicle", vehicle.id, ("vin",)),
                # Values a reader or a delivery gave that no person has confirmed: AI marks.
                proposed=[
                    name
                    for name, fact in lookup.row("vehicle", vehicle.id).items()
                    if str(fact.status) == "proposed"
                ],
                removed_at=vehicle.removed_at,
                removed_reason=vehicle.removed_reason,
            )
        )
    by_age: dict[str, int] = defaultdict(int)
    for age in ages:
        by_age["unknown" if age is None else str(age)] += 1

    def age_order(item: tuple[str, int]) -> tuple[bool, int]:
        return item[0] == "unknown", 0 if item[0] == "unknown" else int(item[0])

    age_parts = [
        PartOut(
            key=k,
            label="unknown" if k == "unknown" else f"{k} year{'' if k == '1' else 's'}",
            amount=amount_of([Decimal(n)]),
        )
        for k, n in sorted(by_age.items(), key=age_order)
    ]
    known_ages = [a for a in ages if a is not None]
    stated = sum(g.count for g in present) if present else None
    units = power.value
    return VehiclesOut(
        power_units=count(power),
        trailers=count(trailers),
        stated=stated,
        listed=len(ages),
        without_age=sum(1 for a in ages if a is None) + max((stated or 0) - len(ages), 0),
        # Missing is counted, never blank (depth contract 14): of the vehicles listed.
        without_make=sum(1 for x in listed if x.removed_at is None and not x.make),
        without_model=sum(1 for x in listed if x.removed_at is None and not x.model),
        fleet=None if units is None else units >= FLEET,
        oldest=max(known_ages) if known_ages else None,
        newest=min(known_ages) if known_ages else None,
        by_type=group_parts(type_label),
        by_radius=group_parts(
            lambda g: (str(g.radius), str(g.radius).replace("_", " ")) if g.radius else None
        ),
        by_use=group_parts(
            lambda g: (str(g.business_use), str(g.business_use)) if g.business_use else None
        ),
        garaged=group_parts(
            lambda g: (g.garaging_state, g.garaging_state) if g.garaging_state else None
        ),
        by_age=age_parts,
        groups=[
            VehicleGroupRowOut(
                id=g.id,
                label=type_label(g)[1],
                vehicle_type=VehicleType(g.vehicle_type),
                unit=VehicleUnit(g.unit) if g.unit else None,
                radius=g.radius,
                business_use=g.business_use,
                garaging_state=g.garaging_state,
                count=g.count,
                total_value=g.total_value,
                source=lookup.source("vehicle_group", g.id, ("count",)),
                removed_at=g.removed_at,
                removed_reason=g.removed_reason,
            )
            for g in sorted(groups, key=lambda g: g.removed_at is not None)
        ],
        vehicles=rows,
    )


# -- excess ------------------------------------------------------------------------------------


def _tower(submission: Submission, lookup: _Lookup) -> TowerOut:
    excess = (submission.requested_coverage or {}).get("excess") or {}

    def money(value: Any) -> Decimal | None:
        return Decimal(str(value)) if value not in (None, "") else None

    return TowerOut(
        limit=money(excess.get("limit")),
        attachment_point=money(excess.get("attachment_point")),
        underlying=[
            UnderlyingRowOut(
                id=p.id,
                line=p.line,
                description=p.description,
                carrier=p.carrier,
                period_start=p.period_start,
                period_end=p.period_end,
                limit_each=p.limit_each,
                limit_aggregate=p.limit_aggregate,
                premium=p.premium,
                premium_source=lookup.source("underlying_policy", p.id, ("premium",))
                if p.premium is not None
                else None,
                source=lookup.source("underlying_policy", p.id, ("limit_each", "line")),
                removed_at=p.removed_at,
                removed_reason=p.removed_reason,
            )
            for p in sorted(
                submission.underlying_policies, key=lambda p: (p.removed_at is not None, p.line)
            )
        ],
    )


# -- property, catastrophe and crime -----------------------------------------------------------


def _present_buildings(submission: Submission) -> list[tuple[Location, Building]]:
    return [
        (location, building)
        for location in measures.present(submission.locations)
        for building in measures.present(location.buildings)
    ]


def _property(submission: Submission) -> PropertyExposureOut:
    placed = _present_buildings(submission)
    by_premises: dict[uuid.UUID, list[Decimal | None]] = defaultdict(list)
    labels: dict[uuid.UUID, str] = {}
    area: list[int | None] = []
    for location, building in placed:
        by_premises[location.id].append(building.total_insured_value)
        labels[location.id] = f"Premises {location.number}"
        area.append(building.square_feet)
    total = amount_of(b.total_insured_value for _, b in placed)
    parts = [
        PartOut(key=str(k), label=labels[k], amount=amount_of(v)) for k, v in by_premises.items()
    ]
    parts.sort(key=lambda p: -(p.amount.known or 0))
    largest = parts[0] if parts else None
    feet = None if not area or any(a is None for a in area) else sum(a for a in area if a)
    return PropertyExposureOut(
        premises=len(measures.present(submission.locations)),
        insured_value=total,
        by_premises=parts,
        largest_premises=FigureOut(
            key="largest_premises",
            label=f"Largest premises: {largest.label}",
            value=_share(largest.amount.value, total.value),
            unit="share",
        )
        if largest is not None and len(parts) > 1
        else None,
        value_per_square_foot=FigureOut(
            key="value_per_square_foot",
            label="Insured value a square foot",
            value=_ratio(total.value, feet, "1"),
            unit="money",
            why=None if total.value is not None and feet else "insured value or area unknown",
        ),
    )


def _grades(db: Session, submission: Submission) -> tuple[list[GradeRowOut], bool, Any]:
    """For each subject, the premises at each grade and the insured value there, from the
    latest fetch of the Hazard and crime grades topic."""
    from app.property import grades as property_grades

    result = property_grades.latest(db, submission)
    if result is None:
        return [], False, None
    present = {loc.id: loc for loc in measures.present(submission.locations)}
    building_values: dict[uuid.UUID, list[Decimal | None]] = {
        loc_id: [b.total_insured_value for b in measures.present(loc.buildings)] or [None]
        for loc_id, loc in present.items()
    }
    by_subject: dict[str, dict[str, list[uuid.UUID]]] = defaultdict(lambda: defaultdict(list))
    kinds: dict[str, GradeKind] = {}
    for grade in db.scalars(select(LocationGrade).where(LocationGrade.result_id == result.id)):
        if grade.location_id not in present:
            continue
        by_subject[grade.subject][grade.grade].append(grade.location_id)
        kinds[grade.subject] = GradeKind(grade.kind)
    order = [s.value for s in GradeSubject]
    rows = []
    for subject in sorted(by_subject, key=order.index):
        at = by_subject[subject]
        rows.append(
            GradeRowOut(
                kind=kinds[subject],
                subject=GradeSubject(subject),
                grades=[
                    GradeCountOut(
                        grade=g,
                        premises=len(at[g]),
                        # Every building's value, so a known part stays "at least"; a premises
                        # with no building has no value held: unknown, not zero.
                        insured_value=amount_of(v for loc in at[g] for v in building_values[loc]),
                    )
                    for g in sorted(at, key=_GRADE_ORDER.index, reverse=True)
                ],
            )
        )
    return rows, bool(result.synthetic), result.requested_at


# -- the whole topic -----------------------------------------------------------------------


def _lines(submission: Submission) -> list[Line]:
    """The requested lines, then any other line a measure describes (the general liability
    under an excess)."""
    held = {str(e.line) for e in submission.exposures} | {
        str(p.line) for p in submission.exposure_periods
    }
    wanted = list(submission.lines) + sorted(held - set(submission.lines), key=LINE_ORDER.index)
    return [Line(x) for x in wanted if x != Line.PROPERTY.value or x in submission.lines]


def view(db: Session, submission: Submission, classes: ClassCache | None = None) -> ExposureViewOut:
    """The Exposure topic for `submission`. `classes` keeps the class tables' answers
    across views made in one read (the portfolio's whole book)."""
    lookup = _Lookup.load(db, submission, classes)
    effective = submission.effective_date or clock.today(db, submission.organisation_id)
    premises = {loc.id: f"Premises {loc.number}" for loc in submission.locations}
    auto = Line.COMMERCIAL_AUTO.value in submission.lines or bool(submission.vehicle_groups)
    vehicles = _vehicles(submission, lookup, effective) if auto else None
    lines = [
        _line_out(
            db,
            submission,
            line,
            lookup,
            premises,
            vehicles if line == Line.COMMERCIAL_AUTO else None,
        )
        for line in _lines(submission)
        if line not in (Line.EXCESS, Line.PROPERTY)
    ]
    grades, synthetic, fetched = _grades(db, submission)
    return ExposureViewOut(
        effective_date=submission.effective_date,
        lines=lines,
        vehicles=vehicles,
        tower=_tower(submission, lookup) if Line.EXCESS.value in submission.lines else None,
        property=_property(submission) if Line.PROPERTY.value in submission.lines else None,
        property_years=_years(submission, Line.PROPERTY, lookup)
        if Line.PROPERTY.value in submission.lines
        else [],
        grades=grades,
        grades_synthetic=synthetic,
        grades_fetched_at=fetched,
        insured_totals={
            "annual_revenue": submission.insured.annual_revenue,
            "annual_payroll": submission.insured.annual_payroll,
            "employees": submission.insured.employees,
        },
    )


# -- the Renewal topic's part --------------------------------------------------------------


def renewal_changes(db: Session, submission: Submission) -> list[MeasureChangeOut]:
    """Each measure compared with the earlier term, by line, class, state and measure
    (exposure research 6.8): for the Renewal topic (`m5a-clearance`). Empty when the
    submission renews no submission the workbench holds."""
    if submission.renewal_of_submission_id is None:
        return []
    earlier = db.get(Submission, submission.renewal_of_submission_id)
    if earlier is None or earlier.organisation_id != submission.organisation_id:
        return []

    def keyed(
        of: Submission,
    ) -> dict[tuple[str, str | None, str | None, str], list[Decimal | None]]:
        found: dict[tuple[str, str | None, str | None, str], list[Decimal | None]] = defaultdict(
            list
        )
        for e in measures.present(of.exposures):
            found[(str(e.line), e.class_code, e.state, str(e.measure))].append(e.amount)
        return found

    now, then = keyed(submission), keyed(earlier)
    changes = []
    for key in sorted(
        set(now) | set(then), key=lambda k: (LINE_ORDER.index(k[0]), k[3], k[1] or "", k[2] or "")
    ):
        line, code, state, measure = key
        current = amount_of(now[key]) if key in now else None
        before = amount_of(then[key]) if key in then else None
        change = None
        if current and before and current.value is not None and before.value:
            change = _ratio(current.value - before.value, before.value, "0.0001")
        changes.append(
            MeasureChangeOut(
                line=Line(line),
                class_code=code,
                state=state,
                measure=ExposureMeasure(measure),
                kind=kind_of(measure),
                now=current,
                earlier=before,
                change=change,
                earlier_reference=earlier.reference,
            )
        )
    return changes


__all__ = ["amount_of", "class_info", "kind_of", "renewal_changes", "source_of", "view"]
