"""A person supplies a value the workbench does not have (contract section 3).

`enter_value` fills a field that has no value yet: a SIC code the application did not
give, a line's governing state, an added field's value. `add_record` adds a record by
hand: a claim, a vehicle group, a policy period a loss run covers, and every row of
depth contract DP12 (`app.rows`, which also removes and restores them). Both write the typed
value and its fact together, the fact naming the person; a value that already exists
is corrected on the review screen instead (`app.intake.review`).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import activity
from app.enums import CustomFieldStatus, CustomFieldType, FactSource, FactStatus, Line
from app.extraction import fields
from app.models import CustomField, Fact, Loss, LossPeriod, Submission, User, VehicleGroup


class ValueRefused(ValueError):
    """Why a value cannot be entered, in words for the person who tried."""


class PremiumRefused(ValueRefused):
    """This person may not give a line's expiring premium on this file now (T10)."""


# Records a person may add by hand: the schema group and the model behind it.
RECORDS: dict[str, tuple[fields.Group, type[Any], str]] = {
    "claims": (fields.CLAIMS, Loss, "loss"),
    "vehicles": (fields.VEHICLES, VehicleGroup, "vehicle_group"),
    "loss_periods": (fields.LOSS_PERIODS, LossPeriod, "loss_period"),
}

_CUSTOM_TYPES: dict[CustomFieldType, fields.FieldType] = {
    CustomFieldType.TEXT: "text",
    CustomFieldType.NUMBER: "integer",
    CustomFieldType.MONEY: "money",
    CustomFieldType.YES_NO: "boolean",
    CustomFieldType.DATE: "date",
    CustomFieldType.CHOICE: "choice",
}


def custom_spec(db: Session, organisation_id: uuid.UUID, path: str) -> fields.Path | None:
    """The schema path of an active added field, or None if `path` names none."""
    parsed = fields.parse_custom(path)
    if parsed is None:
        return None
    line, key = parsed
    field_def = db.scalar(
        select(CustomField).where(
            CustomField.organisation_id == organisation_id,
            CustomField.key == key,
            CustomField.status == CustomFieldStatus.ACTIVE,
        )
    )
    if field_def is None:
        return None
    if (field_def.scope == "line") != (line is not None):
        return None
    if field_def.line is not None and field_def.line != line:
        return None
    spec = fields.FieldSpec(
        key,
        _CUSTOM_TYPES[CustomFieldType(field_def.type)],
        field_def.label,
        choices=tuple(field_def.choices or ()),
    )
    return fields.custom_path(line, spec)


def set_custom_value(submission: Submission, path: str, value: Any) -> None:
    """Write an added field's typed value into `submission.custom_values`."""
    parsed = fields.parse_custom(path)
    if parsed is None:
        return
    line, key = parsed
    values = {
        k: (dict(v) if isinstance(v, dict) else v) for k, v in submission.custom_values.items()
    }
    if line:
        values.setdefault(line.value, {})[key] = fields.to_json(value)
    else:
        values[key] = fields.to_json(value)
    submission.custom_values = values


def _existing(db: Session, submission: Submission, subject: str, subject_id: uuid.UUID,
              field: str) -> Fact | None:  # fmt: skip
    return db.scalar(
        select(Fact).where(
            Fact.submission_id == submission.id,
            Fact.subject_type == subject,
            Fact.subject_id == subject_id,
            Fact.field == field,
        )
    )


def person_fact(
    db: Session, submission: Submission, subject: str, subject_id: uuid.UUID, field: str,
    value: Any, user: User, estimated: bool = False,
) -> Fact:  # fmt: skip
    """The fact for a value a person gave: confirmed, naming them, and marked when it is
    their own estimate. A value that is allowed but worth a look (a negative loss amount)
    is flagged, as a reader's would be."""
    now = datetime.now(UTC)
    found = fields.spec_for_fact(subject, field)
    flags = fields.doubts(found[1], value) if found else []
    fact = Fact(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        subject_type=subject,
        subject_id=subject_id,
        field=field,
        value=fields.to_json(value),
        source_type=FactSource.USER,
        source_user_id=user.id,
        confidence=Decimal(1),
        status=FactStatus.CONFIRMED,
        reviewed_by_user_id=user.id,
        reviewed_at=now,
        flags=flags,
        estimated=estimated,
    )
    db.add(fact)
    return fact


def may_mark_estimated(spec: fields.FieldSpec, estimated: bool) -> None:
    """Refuse the estimated mark on a field that does not allow it (depth contract T8)."""
    if estimated and not spec.may_be_estimated:
        raise ValueRefused(f"{spec.label} cannot be given as an estimate")


def enter_value(
    db: Session, submission: Submission, path: str, value: Any, user: User, estimated: bool = False
) -> Fact:
    """Give a field that has no value one, as `user`, marked as their estimate when the
    field allows one. Raises `ValueRefused` if the path is not a single field this
    submission can hold, the value cannot be read as its type, the field takes no
    estimate, or the field already has a value."""
    custom = fields.parse_custom(path)
    if custom is not None:
        if estimated:
            raise ValueRefused("An added field cannot be given as an estimate")
        return _enter_custom(db, submission, custom, value, user)
    parsed = fields.parse_path(path)
    if parsed is None:
        raise ValueRefused(f"No such field: {path}")
    if parsed.group.repeated:
        raise ValueRefused(f"{parsed.group.label} is a list: add a record instead")
    may_mark_estimated(parsed.spec, estimated)
    try:
        typed = fields.entered(parsed.spec, value)
    except ValueError as exc:
        raise ValueRefused(f"Not a valid {parsed.spec.label.lower()}: {exc}") from exc
    from app.workflow import ownership

    if ownership.gives_expiring_premium(parsed.text):
        # Who may give it is checked on the field as written, whatever the path's spelling.
        refused = ownership.may_give_expiring_premium(submission, user)
        if refused:
            raise PremiumRefused(refused)
    group, name = parsed.group, parsed.spec.name
    record: Any
    if group is fields.INSURED:
        subject, record, field = "insured", submission.insured, name
    elif group is fields.SUBMISSION:
        subject, record, field = "submission", submission, name
    elif group in fields.COVERAGE_GROUPS:
        line = group.prefix.split(".", 1)[1]
        subject, record, field = "submission", submission, f"requested_coverage.{line}.{name}"
    else:
        raise ValueRefused(f"{group.label} values come from documents, not by hand")
    existing = _existing(db, submission, subject, record.id, field)
    if existing is not None:
        raise ValueRefused("This field already has a value: correct it on the review screen")

    if field.startswith("requested_coverage."):
        line = field.split(".")[1]
        if ownership.gives_expiring_premium(field) and line not in submission.lines:
            raise ValueRefused(f"This submission does not request {line.replace('_', ' ')}")
        coverage = {k: dict(v) for k, v in (submission.requested_coverage or {}).items()}
        coverage.setdefault(line, {})[name] = fields.to_json(typed)
        submission.requested_coverage = coverage
        if line == Line.EXCESS.value and name == "limit" and line not in submission.lines:
            order = [x.value for x in Line]
            submission.lines = sorted([*submission.lines, line], key=order.index)
    else:
        setattr(record, name, typed)
    fact = person_fact(db, submission, subject, record.id, field, typed, user, estimated)
    from app import decisions

    if field == "lines":
        decisions.settle_assumed_lines(submission)
    if ownership.gives_expiring_premium(field):
        decisions.settle_premium_attention(submission)
    said = f"Entered {parsed.spec.label.lower()}" + (", as an estimate" if estimated else "")
    _log(db, submission, user, "fact.entered", said, fact)
    return fact


def _enter_custom(
    db: Session, submission: Submission, custom: tuple[Line | None, str], value: Any, user: User
) -> Fact:
    line, key = custom
    field_def = db.scalar(
        select(CustomField).where(
            CustomField.organisation_id == submission.organisation_id,
            CustomField.key == key,
            CustomField.status == CustomFieldStatus.ACTIVE,
        )
    )
    if field_def is None:
        raise ValueRefused(f"No active added field called {key}")
    on_a_line = field_def.scope == "line"
    if on_a_line != (line is not None) or (field_def.line and field_def.line != line):
        raise ValueRefused(f"{field_def.label} does not belong there")
    if line is not None and line.value not in submission.lines:
        raise ValueRefused(f"This submission does not request {line.value.replace('_', ' ')}")
    spec = fields.FieldSpec(
        key, _CUSTOM_TYPES[CustomFieldType(field_def.type)], field_def.label,
        choices=tuple(field_def.choices or ()),
    )  # fmt: skip
    try:
        typed = fields.entered(spec, value)
    except ValueError as exc:
        raise ValueRefused(f"Not a valid {field_def.label.lower()}: {exc}") from exc
    field = f"custom.{line.value}.{key}" if line else f"custom.{key}"
    if _existing(db, submission, "submission", submission.id, field) is not None:
        raise ValueRefused("This field already has a value: correct it on the review screen")
    values = {
        k: (dict(v) if isinstance(v, dict) else v) for k, v in submission.custom_values.items()
    }
    if line:
        values.setdefault(line.value, {})[key] = fields.to_json(typed)
    else:
        values[key] = fields.to_json(typed)
    submission.custom_values = values
    fact = person_fact(db, submission, "submission", submission.id, field, typed, user)
    _log(db, submission, user, "fact.entered", f"Entered {field_def.label.lower()}", fact)
    return fact


def add_record(
    db: Session, submission: Submission, group: str, values: dict[str, Any], user: User
) -> Any:
    """Add a claim, a vehicle group, a covered policy period or a row of DP12 by hand, as
    `user`, with a fact for each value given. Raises `ValueRefused` for anything it cannot
    take."""
    if group not in RECORDS:
        from app import rows  # rows calls back here for the kinds above

        if group in rows.KINDS:
            return rows.add(db, submission, group, values, user)
        raise ValueRefused(f"Records of that kind are not added by hand: {group}")
    schema, model, subject = RECORDS[group]
    typed: dict[str, Any] = {}
    for name, raw in values.items():
        spec = schema.field(name)
        if spec is None:
            raise ValueRefused(f"{schema.label} has no field {name}")
        if raw is None or raw == "":
            continue  # left out: missing, not zero
        try:
            typed[name] = fields.entered(spec, raw)
        except ValueError as exc:
            raise ValueRefused(f"Not a valid {spec.label.lower()}: {exc}") from exc
    required = {
        "claims": ("claim_number",),
        "vehicles": ("vehicle_type", "count"),
        "loss_periods": ("line", "period_start", "period_end"),
    }[group]
    missing = [schema.field(n).label.lower() for n in required if n not in typed]  # type: ignore[union-attr]
    if missing:
        raise ValueRefused(f"{schema.label} needs {' and '.join(missing)}")
    if (
        group == "vehicles"
        and typed.get("truck_size")
        and typed["vehicle_type"] != "trucks_tractors_trailers"
    ):
        raise ValueRefused("Only trucks, tractors and trailers have a truck size")

    record = model(
        id=uuid.uuid4(),
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        **typed,
    )
    if isinstance(record, Loss) and record.policy_period_start is not None:
        record.policy_year = record.policy_period_start.year
    db.add(record)
    db.flush()
    for name, value in typed.items():
        person_fact(db, submission, subject, record.id, name, value, user)
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="record.added",
        subject_type=subject,
        subject_id=record.id,
        submission_id=submission.id,
        summary=f"Added {schema.label.lower()} by hand",
        user=user,
        details={"group": group, "values": {k: fields.to_json(v) for k, v in typed.items()}},
    )
    return record


def _log(db: Session, submission: Submission, user: User, action: str, summary: str,
         fact: Fact) -> None:  # fmt: skip
    db.flush()
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action=action,
        subject_type="fact",
        subject_id=fact.id,
        submission_id=submission.id,
        summary=summary,
        user=user,
        details={"field": fact.field, "value": fact.value},
    )


# -- a fact's provider in words ---------------------------------------------------------

# The synthetic stand-ins write these provider names (app/seed); a person reads words.
_PROVIDER_WORDS = {
    "synthetic-seed": "synthetic seed data",
    "synthetic-history": "the synthetic closed history",
    "builtin": "the workbench's reader",
}


def provider_words(provider: str | None) -> str:
    """Who supplied a value, as a person reads it: never a raw key such as "synthetic-seed"."""
    if not provider:
        return "an unnamed source"
    return _PROVIDER_WORDS.get(provider, provider)
