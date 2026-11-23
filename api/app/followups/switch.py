"""File status and follow-ups (depth contract 18, S1 to S8): one switch for the
organisation that turns off what section 15 added, the follow-ups the tick prepares and
the standing picture in each brief, and leaves the rest of the brief.

It is read by the jobs themselves (S8): the follow-up job (`app.followups.job`), the
standing job (`app.tick.standing`) and the brief's said-once items (`app.tick.brief`).
A change is made by a person who holds `config:edit`, logged as `tick.switch_changed`,
without approval, and acts at once for today, under the organisation's follow-up lock
(S5, S6): off withdraws every follow-up not yet copied and takes the standing picture
and the five said-once items out of today's briefs; on runs the follow-up job and the
standing job for today. No other job runs and no model is asked. A copied follow-up is
never changed, and an earlier day's brief keeps what it said.

Counting is not paused (S7): steps and weeks are read from the copies, whatever the
switch said when they were made.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app import activity, clock
from app.enums import ActorType
from app.followups import contact as contacts
from app.followups import numbers, records
from app.models import Brief, FollowUp, Organisation, TickSettings, User

log = logging.getLogger(__name__)

LABEL = "File status and follow-ups"
# The tick's numbers that pace follow-ups and mark files: no effect while it is off.
NUMBERS_IT_SWITCHES = (
    "follow_up_days",
    "broker_contact_days",
    "follow_up_limit",
    "quiet_days",
    "effective_soon_days",
)
# The standing picture written while it is off: no files and no team, and why.
OFF_PICTURE: dict[str, Any] = {"switched_off": True}


def is_on(db: Session, organisation_id: uuid.UUID) -> bool:
    """Whether file status and follow-ups are on; on where no row was ever written. Read
    as a column, never from a record the session may hold from before a change."""
    found = db.scalar(
        select(TickSettings.standing_and_follow_ups).where(
            TickSettings.organisation_id == organisation_id
        )
    )
    return True if found is None else bool(found)


def withdraw_all(db: Session, organisation_id: uuid.UUID, by: User | None = None) -> int:
    """Withdraw every follow-up of the organisation not yet copied, each logged as the
    person who switched it off (`by`), else as the tick. A copied or removed one is left
    as it is. The caller holds the follow-up lock."""
    ready = db.scalars(
        select(FollowUp)
        .where(
            FollowUp.organisation_id == organisation_id,
            FollowUp.copied_at.is_(None),
            FollowUp.removed_at.is_(None),
        )
        .order_by(FollowUp.written_at)
        .with_for_update()
    ).all()
    for follow_up in ready:
        words = contacts.words(db, contacts.of_follow_up(follow_up))
        activity.record(
            db,
            organisation_id=follow_up.organisation_id,
            action="follow_up.prepared",
            subject_type="follow_up",
            subject_id=follow_up.id,
            summary=f"Follow-up to {words} withdrawn: {LABEL.lower()} are switched off",
            user=by,
            actor_type=None if by else ActorType.SYSTEM,
            actor_label=None if by else "follow-ups",
            details={"change": "withdrawn", "files": 0, "user_id": str(follow_up.user_id)},
        )
        records.withdraw(db, follow_up)
    return len(ready)


def todays_briefs(db: Session, organisation_id: uuid.UUID, day: Any) -> list[Brief]:
    """The organisation's briefs for `day`, locked and read afresh, so rewriting their
    items never loses one another job wrote meanwhile."""
    return list(
        db.scalars(
            select(Brief)
            .where(Brief.organisation_id == organisation_id, Brief.for_date == day)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    )


def leave_out(brief: Brief) -> None:
    """Today's brief while it is off: no standing picture and none of the said-once
    items; every other item stays, the other jobs' included."""
    from app.tick.brief import without_said_once  # the brief reads the switch

    brief.items = without_said_once(brief.items)
    brief.standing = dict(OFF_PICTURE)


def _switched_off(db: Session, organisation: Organisation, by: User) -> dict[str, Any]:
    """S5: what was prepared and not copied is withdrawn; today's briefs lose their
    standing picture and their said-once items."""
    withdrawn = withdraw_all(db, organisation.id, by)
    briefs = todays_briefs(db, organisation.id, clock.today(db, organisation))
    for brief in briefs:
        leave_out(brief)
    db.flush()
    return {"withdrawn": withdrawn, "briefs": len(briefs)}


def _switched_on(db: Session, organisation: Organisation) -> dict[str, Any]:
    """S6: the follow-up job and the standing job run for today, and nothing else."""
    from app.followups.job import follow_up_job
    from app.tick.standing import standing_job

    today = clock.today(db, organisation)
    # In a savepoint: a job that fails here, as one may fail in the tick, does not undo
    # the switch. It is logged, and the next tick brings today in line.
    try:
        with db.begin_nested():
            return {
                "follow_ups": follow_up_job(db, organisation, today),
                "standing": standing_job(db, organisation, today),
            }
    except Exception as exc:  # recorded, as the tick records a failed job
        log.exception("switching on: today's jobs failed for %s", organisation.slug)
        return {"error": f"{type(exc).__name__}: {exc}"[:500]}


def change(db: Session, user: User, on: bool) -> bool:
    """Switch file status and follow-ups on or off for the person's organisation, as
    `user`, logged, and bring today in line in the same transaction. Changing it to what
    it already is changes nothing and logs nothing; returns whether it changed."""
    records.lock(db, user.organisation_id)
    # The row is made once, whoever comes first; then it is locked for the change.
    db.execute(
        insert(TickSettings)
        .values(id=uuid.uuid4(), organisation_id=user.organisation_id, **numbers.DEFAULTS)
        .on_conflict_do_nothing(index_elements=["organisation_id"])
    )
    settings = db.scalars(
        select(TickSettings)
        .where(TickSettings.organisation_id == user.organisation_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one()
    before = bool(settings.standing_and_follow_ups)
    if before == on:
        return False
    settings.standing_and_follow_ups = on
    db.flush()
    organisation = db.get(Organisation, user.organisation_id)
    assert organisation is not None
    done = _switched_on(db, organisation) if on else _switched_off(db, organisation, user)
    word = "on" if on else "off"
    activity.record(
        db,
        organisation_id=user.organisation_id,
        action="tick.switch_changed",
        subject_type="tick_settings",
        subject_id=settings.id,
        submission_id=None,
        summary=f"{LABEL} switched {word} for {organisation.name}",
        user=user,
        details={"before": before, "after": on, "today": done},
    )
    return True
