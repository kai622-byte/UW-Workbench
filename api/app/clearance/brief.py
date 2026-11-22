"""Clearance's items in each person's brief for the day (whole-path 10.3, B1 and B2).

Run by the tick after the briefs are written (one line in `app.tick.JOBS`), it adds to
today's brief of each person, worded by code:

- for the underwriter a submission is assigned to: its clearance lapsed today, or a
  broker of record letter on it took effect today (a window that opened today clears
  the submission, which the brief already says);
- for each person who may revoke a clearance: every escalation waiting on them.

Writing the brief again replaces its items, and this job runs after it, so its items are
taken out and put back each time: safe to run again. The brief stays the only channel.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.permissions import Permission, has_permission
from app.clearance import letters, window
from app.models import ActivityEvent, Brief, Organisation, Submission, User

SOURCE = "clearance"


def _item(kind: str, text: str, submission: Submission) -> dict[str, Any]:
    return {
        "kind": kind,
        "text": text,
        "source": SOURCE,
        "submission_id": str(submission.id),
        "reference": submission.reference,
        "insured": submission.insured.legal_name,
    }


def _since(db: Session, user: User, as_of: date) -> datetime:
    """When the person's previous brief was written, as the brief itself counts (so a
    weekend's lapse comes in Monday's brief, and something after the day's run in the
    next one); the day before, for a first brief."""
    previous = db.scalar(
        select(Brief)
        .where(Brief.user_id == user.id, Brief.for_date < as_of)
        .order_by(Brief.for_date.desc())
        .limit(1)
    )
    return previous.written_at if previous else datetime.now(UTC) - timedelta(days=1)


def _happened(
    db: Session, organisation: Organisation, action: str, since: datetime
) -> list[Submission]:
    """The submissions that had `action` logged since `since`."""
    ids = db.scalars(
        select(ActivityEvent.submission_id).where(
            ActivityEvent.organisation_id == organisation.id,
            ActivityEvent.action == action,
            ActivityEvent.occurred_at >= since,
        )
    ).all()
    return [db.get_one(Submission, i) for i in dict.fromkeys(ids) if i is not None]


def escalations(db: Session, organisation_id: Any, as_of: date) -> list[Submission]:
    """Escalated clearances still holding on `as_of` (not lapsed, not revoked), waiting on
    a person who may revoke them."""
    return list(
        db.scalars(
            select(Submission)
            .where(
                Submission.organisation_id == organisation_id,
                Submission.stage.in_(window.HOLDING),
                Submission.clearance_escalated_at.is_not(None),
                Submission.clearance_revoked_at.is_(None),
                Submission.cleared_until >= as_of,
            )
            .order_by(Submission.clearance_escalated_at, Submission.reference)
        )
    )


def items_for(
    db: Session, organisation: Organisation, user: User, as_of: date
) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    since = _since(db, user, as_of)
    for submission in _happened(db, organisation, window.LAPSED, since):
        if submission.assigned_underwriter_id == user.id:
            found.append(
                _item(
                    "clearance_lapsed",
                    "Clearance lapsed: no reply from the broker. It no longer holds the insured",
                    submission,
                )
            )
    for submission in _happened(db, organisation, letters.EFFECTIVE, since):
        if submission.assigned_underwriter_id == user.id:
            found.append(
                _item(
                    "letter_effective",
                    "A broker of record letter took effect: the new broker may proceed",
                    submission,
                )
            )
    if has_permission(user.role_keys, Permission.CLEARANCE_REVOKE):
        for submission in escalations(db, organisation.id, as_of):
            who = db.get(User, submission.clearance_escalated_by_user_id)
            by = f" by {who.name}" if who else ""
            found.append(
                _item(
                    "clearance_escalated",
                    f"Clearance escalated{by}, kept alive without substance: revoke it or leave it",
                    submission,
                )
            )
    return found


def add_to_briefs(db: Session, organisation: Organisation, as_of: date) -> dict[str, int]:
    """The tick's job, after the briefs are written: clearance's items in each one."""
    added = 0
    for brief in db.scalars(
        select(Brief).where(Brief.organisation_id == organisation.id, Brief.for_date == as_of)
    ).all():
        user = db.get(User, brief.user_id)
        if user is None:
            continue
        kept = [i for i in brief.items if i.get("source") != SOURCE]
        mine = items_for(db, organisation, user, as_of)
        if kept + mine != brief.items:
            brief.items = kept + mine
        added += len(mine)
    db.flush()
    return {"items": added}
