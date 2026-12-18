"""The agent's settings (depth contract section 17, A11 and A14): the cap on a run and the
web switch, one row an organisation.

Read with the defaults where no row was written. Changed by a person who holds
`config:edit` (the router checks it), logged as `agent.settings_changed` with who made it
and from what to what, without approval, as the tick's numbers are. Changing a setting to
what it already is changes and logs nothing. A cap below $0.10 or above $25.00 is refused
in words (point 7 of section 17's amendments). The cap is the model's cost at list prices,
never a premium.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app import activity
from app.config import get_settings
from app.models import ActivityEvent, AgentSettings, User

DEFAULT_RUN_CAP = Decimal("3.00")
DEFAULT_WEB_ENABLED = True
# Point 7 of section 17's amendments: the limits are in code.
RUN_CAP_MIN = Decimal("0.10")
RUN_CAP_MAX = Decimal("25.00")
CENT = Decimal("0.01")
ACTION = "agent.settings_changed"

LABELS = {"run_cap": "The cap on a run", "web_enabled": "The web search"}


class Refused(ValueError):
    """A change that cannot be made, in words."""


@dataclass(frozen=True)
class Settings:
    """The organisation's settings as they stand; the defaults where no row was written."""

    run_cap: Decimal
    web_enabled: bool
    # Who last changed them and when, from the log; None for the defaults.
    changed_by_user_id: uuid.UUID | None = None
    changed_at: datetime | None = None


def read(db: Session, organisation_id: uuid.UUID) -> Settings:
    """The cap on a run and the web switch for `organisation_id`. Read as columns, never
    from a record the session may hold from before a change."""
    row = db.execute(
        select(AgentSettings.run_cap, AgentSettings.web_enabled).where(
            AgentSettings.organisation_id == organisation_id
        )
    ).one_or_none()
    if row is None:
        return Settings(run_cap=DEFAULT_RUN_CAP, web_enabled=DEFAULT_WEB_ENABLED)
    last = db.execute(
        select(ActivityEvent.actor_user_id, ActivityEvent.occurred_at)
        .where(
            ActivityEvent.organisation_id == organisation_id,
            ActivityEvent.action == ACTION,
        )
        .order_by(ActivityEvent.occurred_at.desc())
        .limit(1)
    ).one_or_none()
    return Settings(
        run_cap=Decimal(row.run_cap),
        web_enabled=bool(row.web_enabled),
        changed_by_user_id=last.actor_user_id if last else None,
        changed_at=last.occurred_at if last else None,
    )


def checked_cap(value: Decimal | str | int | float) -> Decimal:
    """A cap in dollars and cents, from $0.10 to $25.00, or `Refused` in words."""
    try:
        cap = Decimal(str(value))
    except InvalidOperation:
        raise Refused("The cap on a run is an amount in dollars, such as 3.00") from None
    try:
        cents = cap.quantize(CENT)
    except InvalidOperation:  # not finite, or too large to hold in cents
        cents = None
    if cents is None or cap != cents:
        raise Refused("The cap on a run is an amount in dollars and cents, such as 3.00")
    if not RUN_CAP_MIN <= cents <= RUN_CAP_MAX:
        raise Refused(f"The cap on a run is from ${RUN_CAP_MIN} to ${RUN_CAP_MAX}; ${cents} is not")
    return cents


def _said(key: str, value: Decimal | bool) -> str:
    if key == "run_cap":
        return f"${value}"
    return "on" if value else "off"


def change(
    db: Session,
    user: User,
    *,
    run_cap: Decimal | str | None = None,
    web_enabled: bool | None = None,
) -> bool:
    """Change the settings named, as `user`, logged with what each was and became.
    Raises `Refused`. To what they already are, nothing is written, not even the row of
    defaults an organisation that never changed anything lacks; returns whether anything
    changed."""
    if web_enabled and get_settings().installed_org:
        raise Refused("Web search is disabled for this installation.")
    wanted: dict[str, Decimal | bool] = {}
    if run_cap is not None:
        wanted["run_cap"] = checked_cap(run_cap)
    if web_enabled is not None:
        wanted["web_enabled"] = bool(web_enabled)
    org = user.organisation_id
    standing = read(db, org)
    if all(getattr(standing, key) == value for key, value in wanted.items()):
        return False
    # The row is made once, whoever comes first; then it is locked for the change.
    db.execute(
        insert(AgentSettings)
        .values(
            id=uuid.uuid4(),
            organisation_id=org,
            run_cap=DEFAULT_RUN_CAP,
            web_enabled=DEFAULT_WEB_ENABLED,
        )
        .on_conflict_do_nothing(index_elements=["organisation_id"])
    )
    settings = db.scalars(
        select(AgentSettings)
        .where(AgentSettings.organisation_id == org)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one()
    before: dict[str, Decimal | bool] = {
        "run_cap": Decimal(settings.run_cap),
        "web_enabled": bool(settings.web_enabled),
    }
    changed = {key: value for key, value in wanted.items() if before[key] != value}
    if not changed:
        return False
    for key, value in changed.items():
        setattr(settings, key, value)
    db.flush()
    words = "; ".join(
        f"{LABELS[key].lower()}: {_said(key, before[key])} to {_said(key, value)}"
        for key, value in changed.items()
    )
    activity.record(
        db,
        organisation_id=org,
        action=ACTION,
        subject_type="agent_settings",
        subject_id=settings.id,
        summary=f"The underwriter agent's settings changed: {words}",
        user=user,
        details={
            "before": {
                key: str(before[key]) if key == "run_cap" else before[key] for key in changed
            },
            "after": {key: str(v) if key == "run_cap" else v for key, v in changed.items()},
        },
    )
    return True
