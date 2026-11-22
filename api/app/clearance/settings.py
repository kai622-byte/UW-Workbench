"""The numbers of clearance (whole-path 10.3, B5; A-P7): one record per organisation,
changed by the configuration owner (`config:edit`) and logged, without approval. Every
window in the clearance code reads them here, in place of constants."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app import activity
from app.models import ClearanceSettings, User

# The numbers until the configuration owner changes one (whole-path 10.1).
DEFAULTS: dict[str, int] = {
    "window_days": 90,  # not cleared more than this before the effective date (A-C1)
    "rescission_business_days": 5,  # a letter's rescission window (A-P6)
    "renewal_days": 60,  # an expiring policy this close to the new effective date (A-P4)
    "duplicate_days": 60,  # a duplicate, a second wholesaler, a competing broker (A-P8)
    "expiry_days": 60,  # how long a clearance lasts without a reply (A-C4)
}
# The bounds a value must keep, so a mistyped number cannot switch a rule off.
BOUNDS: dict[str, tuple[int, int]] = {
    "window_days": (1, 365),
    "rescission_business_days": (1, 30),
    "renewal_days": (1, 365),
    "duplicate_days": (1, 365),
    "expiry_days": (1, 365),
}
LABELS: dict[str, str] = {
    "window_days": "Days before the effective date a submission may be cleared",
    "rescission_business_days": "Business days the existing broker has to rescind a letter",
    "renewal_days": "Days between an expiring policy and the new effective date",
    "duplicate_days": "Days between effective dates for a duplicate or a competing broker",
    "expiry_days": "Days a clearance lasts without a reply from the broker",
}


class Refused(ValueError):
    """Why the change cannot be made, in words for the person."""


def current(db: Session, organisation_id: Any) -> ClearanceSettings:
    """The organisation's settings; the defaults, unsaved, when none were ever changed."""
    found = db.scalar(
        select(ClearanceSettings).where(ClearanceSettings.organisation_id == organisation_id)
    )
    if found is not None:
        return found
    return ClearanceSettings(organisation_id=organisation_id, **DEFAULTS)


def values(settings: ClearanceSettings) -> dict[str, int]:
    return {key: int(getattr(settings, key)) for key in DEFAULTS}


def change(db: Session, user: User, new: dict[str, int]) -> ClearanceSettings:
    """Change the numbers named in `new`, as `user`, logged. Raises `Refused`."""
    for key, value in new.items():
        if key not in DEFAULTS:
            raise Refused(f"Not a clearance setting: {key}")
        low, high = BOUNDS[key]
        if not low <= value <= high:
            raise Refused(f"{LABELS[key]}: between {low} and {high}")
    # The row is made once, whoever comes first; then it is locked for the change.
    db.execute(
        insert(ClearanceSettings)
        .values(id=uuid.uuid4(), organisation_id=user.organisation_id, **DEFAULTS)
        .on_conflict_do_nothing(index_elements=["organisation_id"])
    )
    settings = db.scalars(
        select(ClearanceSettings)
        .where(ClearanceSettings.organisation_id == user.organisation_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one()
    before = values(settings)
    changed = {k: v for k, v in new.items() if before[k] != v}
    if not changed:
        raise Refused("Nothing changed")
    for key, value in changed.items():
        setattr(settings, key, value)
    settings.changed_by_user_id = user.id
    db.flush()
    words = "; ".join(f"{LABELS[k].lower()}: {before[k]} to {v}" for k, v in changed.items())
    activity.record(
        db,
        organisation_id=user.organisation_id,
        action="clearance.settings_changed",
        subject_type="clearance_settings",
        subject_id=settings.id,
        submission_id=None,
        summary=f"Clearance settings changed: {words}",
        user=user,
        details={"before": {k: before[k] for k in changed}, "after": changed},
    )
    return settings
