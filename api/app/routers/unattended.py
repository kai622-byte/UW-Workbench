"""The review clock, personal briefs, file openings and submission events.
Each person can read only their own brief."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from app import activity, clock, events, tick
from app.auth.deps import CurrentUser, DbSession, require
from app.auth.permissions import Permission
from app.config import get_settings
from app.followups import switch
from app.models import Organisation, User
from app.routers.common import get_submission_or_404
from app.tick import shapes
from app.tick.returned import returned
from app.tick.schemas import BriefOut, ChangedValue, ClockIn, ClockOut, EventOut, OpenedOut

router = APIRouter(tags=["unattended"])

# Moving "today" runs the tick for each day passed; a long jump is refused.
MOST_DAYS = 60


@router.get("/clock")
def read_clock(db: DbSession, user: CurrentUser) -> ClockOut:
    """The organisation's today, and whether this person may move it."""
    return shapes.clock_out(db, user)


@router.post("/clock")
def set_clock(
    db: DbSession,
    user: Annotated[User, Depends(require(Permission.CLOCK_SET))],
    body: ClockIn,
) -> ClockOut:
    """Move "today" forward on a review link (DP17), then run the scheduled work for each
    day passed. Refused where setting the date is off, which is everywhere but a link."""
    if not get_settings().allow_set_date:
        raise HTTPException(status.HTTP_409_CONFLICT, "Setting the date is not available here")
    organisation = db.get_one(Organisation, user.organisation_id)
    before = clock.today(db, organisation)
    if body.today <= before:
        raise HTTPException(status.HTTP_409_CONFLICT, "Today can only move forward")
    if (body.today - before).days > MOST_DAYS:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Move today forward at most {MOST_DAYS} days at a time"
        )
    organisation.today_override = body.today
    activity.record(
        db,
        organisation_id=organisation.id,
        action="clock.set",
        subject_type="organisation",
        subject_id=organisation.id,
        summary=f"Moved today from {before.isoformat()} to {body.today.isoformat()}",
        user=user,
        details={"from": before.isoformat(), "to": body.today.isoformat()},
    )
    db.commit()
    day = before
    while day < body.today:
        day += timedelta(days=1)
        tick.run(db, organisation, day)
    return shapes.clock_out(db, user)


@router.get("/brief")
def todays_brief(db: DbSession, user: CurrentUser) -> BriefOut:
    """Your brief for today, once the scheduled work has written it."""
    today = clock.today(db, user.organisation_id)
    return shapes.brief_out(db, user, today, shapes.own_brief(db, user, today))


@router.get("/brief/{for_date}")
def brief_on(db: DbSession, user: CurrentUser, for_date: date) -> BriefOut:
    """Your brief for another day."""
    brief = shapes.own_brief(db, user, for_date)
    if brief is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No brief for that day")
    return shapes.brief_out(db, user, for_date, brief)


@router.post("/brief/{for_date}/opened")
def brief_opened(db: DbSession, user: CurrentUser, for_date: date) -> BriefOut:
    """Mark your brief as read: the menu's dot goes. Not an activity entry."""
    brief = shapes.own_brief(db, user, for_date)
    if brief is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No brief for that day")
    if brief.opened_at is None:
        brief.opened_at = datetime.now(UTC)
    return shapes.brief_out(db, user, for_date, brief)


@router.post("/submissions/{submission_id}/opened")
def file_opened(
    db: DbSession,
    user: Annotated[User, Depends(require(Permission.SUBMISSION_READ))],
    submission_id: uuid.UUID,
) -> OpenedOut:
    """A person opened this submission file (DP4): an event, and nothing in the activity
    log. Called once per opening, not on each refetch, and again when something comes back
    while the file is in front of its underwriter. The file's version does not move. The
    answer says what of it they now see for the first time."""
    submission = get_submission_or_404(db, user, submission_id)
    out = OpenedOut()
    if submission.assigned_underwriter_id == user.id and switch.is_on(db, user.organisation_id):
        for mark in returned(db, user.organisation_id, [submission])[submission.id].marks:
            if mark["kind"] == "reply":
                out.replied, out.documents = True, mark["documents"]
            elif mark["kind"] == "email":
                out.emails, out.email_documents = mark["emails"], mark["documents"]
            elif mark["kind"] == "changed":
                out.changed = [ChangedValue(**value) for value in mark["values"]]
    events.file_opened(
        db,
        organisation_id=user.organisation_id,
        submission_id=submission.id,
        user_id=user.id,
    )
    return out


@router.get("/submissions/{submission_id}/events")
def submission_events(
    db: DbSession,
    user: Annotated[User, Depends(require(Permission.OPERATIONS_READ))],
    submission_id: uuid.UUID,
) -> list[EventOut]:
    """The submission's event record, oldest first."""
    submission = get_submission_or_404(db, user, submission_id)
    return shapes.submission_events(db, user, submission)
