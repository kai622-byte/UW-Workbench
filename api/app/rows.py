"""Rows a person adds, removes and restores by hand (depth contract DP12 and section 3).

A premises, a building, an exposure row, an earlier year, an underlying policy, a vehicle
group, a vehicle and a named insured can each be added by a person, removed with a reason
and restored. A removal is a mark, not a deletion: the row stays, shown struck through, and
leaves every total, every rule and every check (`app.measures.present`), as an excluded
claim does. A correction of a value already held is the value review (`app.intake.review`),
not this module.

Functions only, called by the shared routes (`app.routers.rows`); the lanes draw them
(`m5d-risk` for exposure, earlier years, underlying policies, vehicles and named insureds;
`m5i-property` for premises and buildings). Each value added is a fact naming the person,
written through `app.facts`; a removal and a restore are logged and tell the decisions and
the lanes' listeners, as a changed value does (`app.decisions`).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import activity, clock, decisions, facts, vin
from app.enums import ModelYearFrom, NamedInsuredRelation, VehicleType
from app.extraction import fields
from app.models import (
    Building,
    Exposure,
    ExposurePeriod,
    Fact,
    Location,
    NamedInsured,
    Submission,
    UnderlyingPolicy,
    User,
    Vehicle,
    VehicleGroup,
)

# Why the row cannot be added, removed or restored, in words for the person: the same
# refusal `app.facts` gives, so a caller catches one kind.
Refused = facts.ValueRefused


@dataclass(frozen=True)
class Kind:
    """One kind of row: its name in the field schema and on the routes, the schema group
    whose fields it takes, the record, the fact's subject type, and the fields it needs."""

    name: str
    group: fields.Group
    model: type[Any]
    subject: str
    required: tuple[str, ...]
    # Fields that place the row and are not stored on it as themselves (a premises'
    # number becomes the premises; a vehicle's type places it in its group).
    placing: tuple[str, ...] = ()


KINDS: dict[str, Kind] = {
    k.name: k
    for k in (
        Kind("locations", fields.LOCATIONS, Location, "location",
             ("street", "city", "state", "postal_code")),
        Kind("buildings", fields.BUILDINGS, Building, "building", ("location_number",),
             ("location_number", "building_number", "street", "city", "state", "postal_code")),
        Kind("exposures", fields.EXPOSURES, Exposure, "exposure", ("line", "measure"),
             ("location_number",)),
        Kind("exposure_periods", fields.EXPOSURE_PERIODS, ExposurePeriod, "exposure_period",
             ("line", "measure", "period_start", "period_end", "amount")),
        Kind("underlying", fields.UNDERLYING, UnderlyingPolicy, "underlying_policy", ("line",)),
        Kind("vehicles", fields.VEHICLES, VehicleGroup, "vehicle_group",
             ("vehicle_type", "count")),
        Kind("vehicle_list", fields.VEHICLE_LIST, Vehicle, "vehicle", ("vin",),
             ("vehicle_type", "truck_size", "unit")),
        Kind("named_insureds", fields.NAMED_INSUREDS, NamedInsured, "named_insured",
             ("name", "relation")),
    )
}  # fmt: skip

# Building fields that belong to its premises: a building added by hand takes its
# premises' address.
_PREMISES_ADDRESS = ("street", "city", "state", "postal_code")


def kind_of(name: str) -> Kind:
    kind = KINDS.get(name)
    if kind is None:
        raise Refused(f"Rows of that kind are not added or removed by hand: {name}")
    return kind


def _typed(kind: Kind, values: dict[str, Any]) -> dict[str, Any]:
    typed: dict[str, Any] = {}
    for name, raw in values.items():
        spec = kind.group.field(name)
        if spec is None:
            raise Refused(f"{kind.group.label} has no field {name}")
        if raw is None or raw == "":
            continue  # left out: missing, not zero
        try:
            typed[name] = fields.coerce(spec, raw)
        except ValueError as exc:
            raise Refused(f"Not a valid {spec.label.lower()}: {exc}") from exc
    missing = [
        kind.group.field(n).label.lower()  # type: ignore[union-attr]
        for n in kind.required
        if n not in typed
    ]
    if missing:
        raise Refused(f"{kind.group.label} needs {' and '.join(missing)}")
    return typed


def _location(db: Session, submission: Submission, number: int) -> Location:
    location = db.scalar(
        select(Location).where(Location.submission_id == submission.id, Location.number == number)
    )
    if location is None or location.removed_at is not None:
        raise Refused(f"There is no premises numbered {number} on this submission")
    return location


def _next_number(numbers: list[int]) -> int:
    return max(numbers, default=0) + 1


def _same(record: Any, attributes: dict[str, Any]) -> bool:
    return all(getattr(record, k) == v for k, v in attributes.items())


def _prepare(
    db: Session, submission: Submission, kind: Kind, typed: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, list[str]]]:
    """The record's attributes, and the flags each fact carries, for a row of `kind`.
    Raises `Refused` for a row the submission already holds or cannot take."""
    attrs = {k: v for k, v in typed.items() if k not in kind.placing}
    flags: dict[str, list[str]] = {}
    held: list[Any] = []
    if hasattr(kind.model, "submission_id"):  # a building is held under its premises
        held = list(db.scalars(select(kind.model).where(kind.model.submission_id == submission.id)))

    if kind.name == "locations":
        number = typed.get("number") or _next_number([r.number for r in held])
        if any(r.number == number for r in held):
            raise Refused(f"There is already a premises numbered {number}")
        attrs["number"] = number
    elif kind.name == "buildings":
        given = [n for n in _PREMISES_ADDRESS if n in typed]
        if given:
            raise Refused("A building takes its premises' address: give the premises' number")
        if not set(typed) - set(kind.placing):
            # Every value given is a fact; a building of numbers alone would have none.
            raise Refused("Give at least one of the building's values")
        if "protection_class" in typed and not 1 <= typed["protection_class"] <= 10:
            raise Refused("The protection class is 1 to 10")
        location = _location(db, submission, typed["location_number"])
        numbers = [b.number for b in location.buildings]
        number = typed.get("building_number") or _next_number(numbers)
        if number in numbers:
            raise Refused(f"Premises {location.number} already has a building {number}")
        attrs.update(location_id=location.id, number=number)
    elif kind.name == "exposures":
        location_id = None
        if "location_number" in typed:
            location_id = _location(db, submission, typed["location_number"]).id
        key = {
            "line": typed["line"],
            "class_code": typed.get("class_code"),
            "state": typed.get("state"),
            "location_id": location_id,
            "measure": typed["measure"],
        }
        _refuse_held(held, key, "This line already has that measure for that class, state "
                     "and premises: correct its amount instead")  # fmt: skip
        attrs["location_id"] = location_id
    elif kind.name == "exposure_periods":
        if typed["period_end"] <= typed["period_start"]:
            raise Refused("The policy period must end after it starts")
        key = {k: typed[k] for k in ("line", "measure", "period_start")}
        _refuse_held(held, key, "This line already has that measure for a year starting then")
    elif kind.name == "vehicle_list":
        number = vin.normalise(typed["vin"])
        if len(number) != 17:
            raise Refused(f"An identification number has 17 characters; {number} has {len(number)}")
        _refuse_held(held, {"vin": number}, f"Vehicle {number} is already on the list")
        attrs["vin"] = number
        effective = submission.effective_date or clock.today(db, submission.organisation_id)
        from_vin = vin.model_year(number, effective.year + 1)
        if from_vin is None:
            # Kept, with the check as a flag on its fact (exposure research 6.2).
            flags["vin"] = [
                "Not a well-formed identification number (its check digit or characters do "
                "not hold): kept, and its model year is as given"
            ]
            attrs["model_year_from"] = ModelYearFrom.DOCUMENT if "model_year" in typed else None
        else:
            if "model_year" in typed and typed["model_year"] != from_vin:
                flags["model_year"] = [f"The person gave the model year as {typed['model_year']}"]
            attrs.update(model_year=from_vin, model_year_from=ModelYearFrom.VIN)
            typed["model_year"] = from_vin
        if "vehicle_type" in typed:
            attrs["vehicle_group_id"] = _group_for(db, submission, typed)
    elif kind.name == "vehicles":
        identity = {
            name: typed.get(name)
            for name in ("vehicle_type", "truck_size", "radius", "unit", "business_use",
                         "garaging_state")
        }  # fmt: skip
        _refuse_held(held, identity, "The submission already holds that group of vehicles")
    elif kind.name == "underlying":
        key = {k: typed.get(k) for k in ("line", "description", "carrier")}
        _refuse_held(held, key, "That underlying policy is already held")
    elif kind.name == "named_insureds":
        present = [n for n in held if n.removed_at is None]
        if any(fields._key(n.name) == fields._key(typed["name"]) for n in present):
            raise Refused(f"{typed['name']} is already a named insured")
        if any(fields._key(n.name) == fields._key(typed["name"]) for n in held):
            raise Refused(f"{typed['name']} was removed: restore it instead")
        if typed["relation"] == NamedInsuredRelation.FIRST_NAMED and any(
            n.relation == NamedInsuredRelation.FIRST_NAMED for n in present
        ):
            raise Refused("There is already a first named insured: it is the insured")
    return attrs, flags


def _refuse_held(held: list[Any], key: dict[str, Any], message: str) -> None:
    for record in held:
        if _same(record, key):
            if record.removed_at is not None:
                raise Refused(f"{message}. It was removed: restore it instead")
            raise Refused(message)


def _group_for(db: Session, submission: Submission, typed: dict[str, Any]) -> uuid.UUID | None:
    """The vehicle group a vehicle belongs to, when exactly one group fits."""
    query = select(VehicleGroup).where(
        VehicleGroup.submission_id == submission.id,
        VehicleGroup.vehicle_type == typed["vehicle_type"],
    )
    if typed["vehicle_type"] == VehicleType.TRUCKS_TRACTORS_TRAILERS:
        for name in ("truck_size", "unit"):
            if name in typed:
                query = query.where(getattr(VehicleGroup, name) == typed[name])
    groups = [g for g in db.scalars(query) if g.removed_at is None]
    return groups[0].id if len(groups) == 1 else None


def add(db: Session, submission: Submission, kind_name: str, values: dict[str, Any],
        user: User) -> Any:  # fmt: skip
    """Add a row of `kind_name` by hand, as `user`, with a fact for each value given."""
    kind = kind_of(kind_name)
    typed = _typed(kind, values)
    if kind.name in facts.RECORDS:
        # A vehicle group was added by hand before the depth contract: one way to add it,
        # once the submission is known not to hold it already.
        _prepare(db, submission, kind, typed)
        return facts.add_record(db, submission, kind.name, values, user)
    attrs, flags = _prepare(db, submission, kind, typed)
    owner = {} if kind.model is Building else {"submission_id": submission.id}
    record = kind.model(
        id=uuid.uuid4(), organisation_id=submission.organisation_id, **owner, **attrs
    )
    db.add(record)
    db.flush()
    for name, value in typed.items():
        if kind.name == "buildings" and name in kind.placing:
            continue  # held as the premises and the building's number
        if kind.name == "vehicle_list" and name in kind.placing:
            continue  # places the vehicle in its group; not held on it
        fact = facts.person_fact(db, submission, kind.subject, record.id, name, value, user)
        fact.flags = flags.get(name, [])
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="record.added",
        subject_type=kind.subject,
        subject_id=record.id,
        submission_id=submission.id,
        summary=f"Added {kind.group.label.lower()} by hand",
        user=user,
        details={"group": kind.name, "values": {k: fields.to_json(v) for k, v in typed.items()}},
    )
    return record


def row_of(db: Session, submission: Submission, kind_name: str, row_id: uuid.UUID) -> Any:
    """The row of `kind_name` with `row_id` on `submission`, or None (a row of another
    submission or organisation is not found)."""
    kind = kind_of(kind_name)
    query = select(kind.model).where(
        kind.model.id == row_id, kind.model.organisation_id == submission.organisation_id
    )
    if kind.model is Building:
        query = query.join(Location, Building.location_id == Location.id).where(
            Location.submission_id == submission.id
        )
    else:
        query = query.where(kind.model.submission_id == submission.id)
    return db.scalar(query)


def _facts_of(db: Session, submission: Submission, kind: Kind, record: Any) -> list[Fact]:
    return list(
        db.scalars(
            select(Fact).where(
                Fact.submission_id == submission.id,
                Fact.subject_type == kind.subject,
                Fact.subject_id == record.id,
            )
        )
    )


def _label(kind: Kind, record: Any) -> str:
    for name in ("name", "vin", "class_code", "street"):
        value = getattr(record, name, None)
        if value:
            return f"{kind.group.label.lower()} {value}"
    return kind.group.label.lower()


def remove(db: Session, submission: Submission, kind_name: str, record: Any, user: User,
           reason: str | None) -> None:  # fmt: skip
    """Mark the row removed, with the person's reason. It stays, and leaves every total,
    rule and check. The first named insured is the insured and is not removed."""
    kind = kind_of(kind_name)
    text = (reason or "").strip()
    if not text:
        raise Refused("Give a reason for removing it")
    if record.removed_at is not None:
        raise Refused("It is already removed")
    if kind.name == "named_insureds" and record.relation == NamedInsuredRelation.FIRST_NAMED:
        raise Refused("The first named insured is the insured and cannot be removed")
    record.removed_at = datetime.now(UTC)
    record.removed_by_user_id = user.id
    record.removed_reason = text
    # To the decisions and the lanes, the row's values are gone, as a deleted fact's are.
    decisions.facts_removed(db, _facts_of(db, submission, kind, record))
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="record.removed",
        subject_type=kind.subject,
        subject_id=record.id,
        submission_id=submission.id,
        summary=f"Removed {_label(kind, record)}: {text}",
        user=user,
        details={"group": kind.name, "reason": text},
    )


def restore(db: Session, submission: Submission, kind_name: str, record: Any,
            user: User) -> None:  # fmt: skip
    """Take the removal mark off: the row counts again, with the values it had."""
    kind = kind_of(kind_name)
    if record.removed_at is None:
        raise Refused("It is not removed")
    if kind.name == "named_insureds" and record.relation == NamedInsuredRelation.FIRST_NAMED:
        first = db.scalar(
            select(NamedInsured).where(
                NamedInsured.submission_id == submission.id,
                NamedInsured.relation == NamedInsuredRelation.FIRST_NAMED,
                NamedInsured.removed_at.is_(None),
            )
        )
        if first is not None:
            raise Refused(f"{first.name} is the first named insured now")
    if kind.name == "buildings" and record.location.removed_at is not None:
        raise Refused("Its premises is removed: restore the premises first")
    reason = record.removed_reason
    record.removed_at = None
    record.removed_by_user_id = None
    record.removed_reason = None
    # The row's values count again: to the decisions and the lanes, as if newly written.
    decisions.fact_changed(db, [(f, None, False) for f in _facts_of(db, submission, kind, record)])
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="record.restored",
        subject_type=kind.subject,
        subject_id=record.id,
        submission_id=submission.id,
        summary=f"Restored {_label(kind, record)}",
        user=user,
        details={"group": kind.name, "removed_reason": reason},
    )
