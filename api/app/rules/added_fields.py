"""Fields the CUO adds, so rules can test what the catalogue does not hold (contract P11).

One value per submission or per line, given by a person or an outside delivery; the
built-in reader does not read them. Adding, changing and retiring are logged without
approval (P16). A field a rule of a current version tests cannot be retired.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import activity
from app.enums import (
    CustomFieldOrigin,
    CustomFieldScope,
    CustomFieldStatus,
    CustomFieldType,
    Decision,
    VersionStatus,
)
from app.models import ConfigVersion, CustomField, Rule, User
from app.rules.vocabulary import added_key


class FieldRefused(ValueError):
    """Why an added field cannot be added, changed or retired."""


def _choices(type_: CustomFieldType, choices: list[str]) -> list[str]:
    cleaned = list(dict.fromkeys(c.strip() for c in choices if c and c.strip()))
    if type_ == CustomFieldType.CHOICE and len(cleaned) < 2:
        raise FieldRefused("A field of choices needs at least two choices")
    if type_ != CustomFieldType.CHOICE and cleaned:
        raise FieldRefused("Only a field of choices has choices")
    return cleaned


def _log(
    db: Session, user: User, field: CustomField, action: str, summary: str, details: dict[str, Any]
) -> None:
    db.flush()
    activity.record(
        db,
        organisation_id=user.organisation_id,
        action=action,
        subject_type="custom_field",
        subject_id=field.id,
        summary=summary,
        user=user,
        details=details,
    )


def add(
    db: Session,
    user: User,
    *,
    key: str,
    label: str,
    type_: CustomFieldType,
    choices: list[str],
    scope: CustomFieldScope,
    line: Any,
) -> CustomField:
    """A new field, active at once, made by a person."""
    if scope == CustomFieldScope.SUBMISSION and line is not None:
        raise FieldRefused("A field on the submission does not belong to a line")
    taken = db.scalar(
        select(CustomField.id).where(
            CustomField.organisation_id == user.organisation_id, CustomField.key == key
        )
    )
    if taken:
        raise FieldRefused(f"There is already a field called {key}")
    field = CustomField(
        organisation_id=user.organisation_id,
        key=key,
        label=label.strip(),
        type=type_,
        choices=_choices(type_, choices),
        scope=scope,
        line=line,
        status=CustomFieldStatus.ACTIVE,
        origin=CustomFieldOrigin.MANUAL,
        created_by_user_id=user.id,
    )
    db.add(field)
    _log(
        db,
        user,
        field,
        "field.added",
        f"Added the field {field.label!r}",
        {"key": key, "type": str(type_), "scope": str(scope)},
    )
    return field


def change(
    db: Session,
    user: User,
    field: CustomField,
    *,
    label: str,
    choices: list[str],
    activate: bool = False,
) -> CustomField:
    """Change a field's label or choices; a proposed field can be made active."""
    if field.status == CustomFieldStatus.RETIRED:
        raise FieldRefused("A retired field cannot be changed")
    before = {"label": field.label, "choices": field.choices, "status": str(field.status)}
    field.label = label.strip()
    field.choices = _choices(CustomFieldType(field.type), choices)
    if activate:
        field.status = CustomFieldStatus.ACTIVE
    _log(
        db,
        user,
        field,
        "field.changed",
        f"Changed the field {field.label!r}",
        {
            "before": before,
            "after": {"label": field.label, "choices": field.choices, "status": str(field.status)},
        },
    )
    return field


def in_current_use(db: Session, field: CustomField) -> list[str]:
    """The names of current versions' rules that test `field`."""
    rules = db.scalars(
        select(Rule)
        .join(ConfigVersion, ConfigVersion.id == Rule.version_id)
        .where(
            ConfigVersion.organisation_id == field.organisation_id,
            ConfigVersion.status == VersionStatus.APPROVED,
            Rule.decision != Decision.REJECTED,
        )
    )
    key = added_key(field.key)
    return [r.name for r in rules if any(c.get("field") == key for c in r.conditions)]


def retire(db: Session, user: User, field: CustomField) -> CustomField:
    users = in_current_use(db, field)
    if users:
        raise FieldRefused(
            f"A rule of the current version tests it: {', '.join(users[:3])}"
            + (f" and {len(users) - 3} more" if len(users) > 3 else "")
        )
    field.status = CustomFieldStatus.RETIRED
    _log(db, user, field, "field.retired", f"Retired the field {field.label!r}", {})
    return field
