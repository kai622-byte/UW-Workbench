"""What the routes of time and the brief answer, built from records."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock
from app.auth.permissions import Permission, has_permission
from app.clearance import queries as clearance_queries
from app.config import get_settings
from app.enums import EventActor, EventKind
from app.followups import records
from app.models import ActivityEvent, Brief, Event, FollowUp, Organisation, Submission, User
from app.tick.schemas import BriefItemOut, BriefOut, ClockOut, EventOut
from app.tick.standing import picture


def clock_out(db: Session, user: User) -> ClockOut:
    """The organisation's today, and whether this person may move it."""
    organisation = db.get_one(Organisation, user.organisation_id)
    return ClockOut(
        today=clock.today(db, organisation),
        real_today=clock.real_today(db, organisation),
        timezone=organisation.timezone,
        can_set=get_settings().allow_set_date
        and has_permission(user.role_keys, Permission.CLOCK_SET),
    )


def brief_out(db: Session, user: User, for_date: date, brief: Brief | None) -> BriefOut:
    """A person's brief for a day (None if not written), with their earlier dates."""
    earlier = db.scalars(
        select(Brief.for_date)
        .where(
            Brief.organisation_id == user.organisation_id,
            Brief.user_id == user.id,
            Brief.for_date < for_date,
        )
        .order_by(Brief.for_date.desc())
        .limit(30)
    ).all()
    items = brief.items if brief else []
    standing = dict(brief.standing or {}) if brief else {}
    if (db.info.get("case_restricted") or get_settings().installed_org) and not has_permission(
        user.role_keys, Permission.SUBMISSION_ASSIGN
    ):
        visible = {
            str(key)
            for key in db.scalars(
                select(Submission.id).where(
                    Submission.organisation_id == user.organisation_id,
                    Submission.assigned_underwriter_id == user.id,
                )
            )
        }
        drafts = {
            str(key)
            for key in db.scalars(
                select(FollowUp.id).where(
                    FollowUp.organisation_id == user.organisation_id,
                    FollowUp.user_id == user.id,
                    records.readable(user.organisation_id),
                )
            )
        }
        items = [
            item
            for item in items
            if (not item.get("submission_id") or item["submission_id"] in visible)
            and set(item.get("submission_ids", [])) <= visible
            and (not item.get("follow_up_id") or item["follow_up_id"] in drafts)
        ]
        standing.pop("team", None)
        if "files" in standing:
            files = []
            for row in standing["files"]:
                if row["submission_id"] not in visible:
                    continue
                follow_up = row.get("follow_up") or {}
                if follow_up.get("follow_up_id") and follow_up["follow_up_id"] not in drafts:
                    # Preserve the historical state of this file without the shared draft link.
                    row = {**row, "follow_up": {**follow_up, "follow_up_id": None}}
                files.append(row)
            if standing.get("written_at"):
                standing.update(picture(files, datetime.fromisoformat(standing["written_at"])))
            else:
                standing["files"] = files
    return BriefOut(
        for_date=for_date,
        written=brief is not None,
        working_day=for_date.weekday() < 5,
        items=[BriefItemOut.model_validate(i) for i in items],
        written_at=brief.written_at if brief else None,
        opened_at=brief.opened_at if brief else None,
        earlier=list(earlier),
        standing=standing,
    )


def own_brief(db: Session, user: User, for_date: date) -> Brief | None:
    """The person's own brief for the day, or None."""
    return db.scalar(
        select(Brief).where(
            Brief.organisation_id == user.organisation_id,
            Brief.user_id == user.id,
            Brief.for_date == for_date,
        )
    )


_FLAG_KINDS = (EventKind.CLEARANCE_FLAG_OPENED, EventKind.CLEARANCE_FLAG_RESOLVED)


def _without_hidden_flags(db: Session, user: User, rows: Sequence[Event]) -> list[Event]:
    """A limited person is sent a flag's record only where they are sent its Activity entry;
    one that points to no entry is not sent."""
    entries = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.organisation_id == user.organisation_id,
            ActivityEvent.id.in_(
                [r.activity_event_id for r in rows if r.kind in _FLAG_KINDS and r.activity_event_id]
            ),
        )
    )
    shown = {e.id for e in entries if clearance_queries.visible_activity(db, user, e)}
    return [r for r in rows if r.kind not in _FLAG_KINDS or r.activity_event_id in shown]


def submission_events(db: Session, user: User, submission: Submission) -> list[EventOut]:
    """The submission's event record, oldest first."""
    rows = db.scalars(
        select(Event)
        .where(Event.organisation_id == user.organisation_id, Event.submission_id == submission.id)
        .order_by(Event.occurred_at, Event.id)
    ).all()
    limited = bool(db.info.get("case_restricted"))
    if limited:
        rows = _without_hidden_flags(db, user, rows)
    hidden = records.hidden_references(
        db, user, {r.subject_id for r in rows if r.subject_type == "follow_up" and r.subject_id}
    )
    events = [EventOut.model_validate(r, from_attributes=True) for r in rows]
    for event in events:
        if event.subject_type == "follow_up" and event.subject_id in hidden:
            event.subject_id = None
            event.measures = {k: v for k, v in event.measures.items() if k != "follow_up_id"}
        # A block reads the same however it was made, so it does not say who chose it.
        if limited and event.kind == EventKind.BLOCKED:
            event.actor_type, event.actor_user_id = EventActor.SYSTEM, None
    return events
