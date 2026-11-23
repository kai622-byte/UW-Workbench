"""The tick's numbers (`tick_settings`; depth contract 4.2 and 15): one record per
organisation, changed by the configuration owner (`config:edit`) and logged, without
approval. The tick reads them each time it runs, so the next brief follows a change."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app import activity
from app.models import TickSettings, User

# The numbers until the configuration owner changes one (the columns' defaults).
DEFAULTS: dict[str, int] = {
    "follow_up_days": 7,
    "broker_contact_days": 7,
    "follow_up_limit": 2,
    "quiet_days": 5,
    "effective_soon_days": 14,
    "quote_no_outcome_days": 90,
    "brief_hour": 6,
}
# The bounds a value must keep, so a mistyped number cannot switch the tick off.
BOUNDS: dict[str, tuple[int, int]] = {
    "follow_up_days": (1, 90),
    "broker_contact_days": (1, 90),
    "follow_up_limit": (1, 10),
    "quiet_days": (1, 60),
    "effective_soon_days": (1, 365),
    "quote_no_outcome_days": (1, 730),
    "brief_hour": (0, 23),
}
# The setting's name, and what it does in one line of plain words.
LABELS: dict[str, str] = {
    "follow_up_days": "Days after asking before a follow-up is prepared",
    "broker_contact_days": "Days between two follow-ups to one broker contact",
    "follow_up_limit": "Follow-ups for one thing asked, before the brief says to call",
    "quiet_days": "Working days with nothing moving before a file says so",
    "effective_soon_days": "Days to the effective date within which a file is effective soon",
    "quote_no_outcome_days": "Days after a quote with no outcome before the brief lists it",
    "brief_hour": "Hour of the day the brief is written",
}
HELP: dict[str, str] = {
    "follow_up_days": "A thing asked of the broker falls due for a follow-up this many days "
    "after it was asked, and for the next this many days after a follow-up naming it was copied.",
    "broker_contact_days": "After you copy a follow-up to a broker's contact, none to that "
    "contact is prepared for this many days; what falls due meanwhile joins the next.",
    "follow_up_limit": "After this many copied follow-ups name a thing, no more is prepared "
    "for it, and the brief says to call the broker or close the file.",
    "quiet_days": "A file of yours that waits on nobody says nothing has moved after this "
    "many working days (Monday to Friday) with nothing done and nothing arrived.",
    "effective_soon_days": "A file not yet ready for rating says it is effective soon when "
    "its effective date is this close.",
    "quote_no_outcome_days": "A quote with no outcome recorded this long is listed in its "
    "underwriter's brief, to record how it ended.",
    "brief_hour": "The scheduled work writes each person's brief at this hour of the "
    "organisation's day (0 to 23).",
}
UNITS: dict[str, str] = {
    "follow_up_days": "days",
    "broker_contact_days": "days",
    "follow_up_limit": "follow-ups",
    "quiet_days": "working days",
    "effective_soon_days": "days",
    "quote_no_outcome_days": "days",
    "brief_hour": "hour",
}


class Refused(ValueError):
    """Why the change cannot be made, in words for the person."""


def current(db: Session, organisation_id: uuid.UUID) -> TickSettings:
    """The organisation's numbers; the defaults, unsaved, when none were ever changed."""
    found = db.scalar(select(TickSettings).where(TickSettings.organisation_id == organisation_id))
    if found is not None:
        return found
    return TickSettings(organisation_id=organisation_id, **DEFAULTS)


def values(settings: TickSettings) -> dict[str, int]:
    return {key: int(getattr(settings, key)) for key in DEFAULTS}


def change(db: Session, user: User, new: dict[str, Any]) -> TickSettings:
    """Change the numbers named in `new`, as `user`, logged. Raises `Refused`."""
    for key, value in new.items():
        if key not in DEFAULTS:
            raise Refused(f"Not one of the tick's numbers: {key}")
        low, high = BOUNDS[key]
        if not isinstance(value, int) or not low <= value <= high:
            raise Refused(f"{LABELS[key]}: a whole number from {low} to {high}")
    # The row is made once, whoever comes first; then it is locked for the change.
    db.execute(
        insert(TickSettings)
        .values(id=uuid.uuid4(), organisation_id=user.organisation_id, **DEFAULTS)
        .on_conflict_do_nothing(index_elements=["organisation_id"])
    )
    settings = db.scalars(
        select(TickSettings)
        .where(TickSettings.organisation_id == user.organisation_id)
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
        action="tick.settings_changed",
        subject_type="tick_settings",
        subject_id=settings.id,
        submission_id=None,
        summary=f"The tick's numbers changed: {words}",
        user=user,
        details={"before": {k: before[k] for k in changed}, "after": changed},
    )
    return settings
