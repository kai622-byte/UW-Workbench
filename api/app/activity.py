"""Write to the activity log. Every state change goes through `record`."""

from __future__ import annotations

import uuid
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import text, update
from sqlalchemy.orm import Session

from app import events, listeners
from app.enums import ActorType
from app.models import ActivityEvent, Submission, User

reading: ContextVar[bool] = ContextVar("reading", default=False)


def record(
    db: Session,
    *,
    organisation_id: uuid.UUID,
    action: str,
    subject_type: str,
    subject_id: uuid.UUID,
    summary: str,
    submission_id: uuid.UUID | None = None,
    user: User | None = None,
    actor_type: ActorType | None = None,
    actor_label: str | None = None,
    details: dict[str, Any] | None = None,
    occurred_at: datetime | None = None,
) -> ActivityEvent:
    """Append one entry. Pass `user` for a person, or `actor_type` and `actor_label`
    for the system or a model.

    In the same transaction it writes the events the action makes (`app.events`) and,
    when the entry names a submission, raises that submission's version (DP18), so
    nothing else has to remember to. Work a listener does after a committed change
    (`app.listeners`: clearance after extraction, triage after clearance, the rules and
    endorsements on entering review) does not raise it again: it follows from a change
    the version already counts, and would otherwise refuse the very person whose action
    started it a moment after their screen was redrawn. A read may log a consequence
    too, such as a summary going stale after a cited fact changed.

    An entry cannot lose a word later: deleting an email blanks whole entries, and only those
    `app/intake/deletion.py` selects. One that is to stand after that, such as a decision's, says
    what it says of the file in the code's own words (a field's label, a kind of warning), never
    with a value, a warning's sentence or `fields`, or a paper's name (`app/handoff/settled.py`)."""
    if user is None and (actor_type in (None, ActorType.USER) or not actor_label):
        raise ValueError("an event needs a user, or a non-user actor type with a label")
    event = ActivityEvent(
        id=uuid.uuid4(),
        organisation_id=organisation_id,
        actor_type=ActorType.USER if user is not None else actor_type,
        actor_user_id=user.id if user is not None else None,
        actor_label=actor_label,
        action=action,
        subject_type=subject_type,
        subject_id=subject_id,
        submission_id=submission_id,
        summary=summary,
        details=details or {},
        # Wall-clock time, not the transaction's start, so events written in one
        # transaction keep their order.
        occurred_at=occurred_at or datetime.now(UTC),
    )
    db.add(event)
    events.write_for(db, event)
    if submission_id is not None and not reading.get() and not db.info.get(listeners.FOLLOW_UP):
        bump_version(db, submission_id)
    return event


def bump_version(db: Session, submission_id: uuid.UUID) -> None:
    """Raise a submission's version by one, in the database, so two writers cannot both
    raise it from the same number. The loaded object reads the new number when next used."""
    db.execute(
        update(Submission)
        .where(Submission.id == submission_id)
        .values(version=Submission.version + 1)
        .execution_options(synchronize_session=False)
    )
    loaded = db.identity_map.get(db.identity_key(Submission, submission_id))
    if loaded is not None:
        db.expire(loaded, ["version"])


REDACTED_SUMMARY = "Removed when the email it concerned was deleted"


def redact(
    db: Session,
    events: list[ActivityEvent],
    *,
    deletion_event_id: uuid.UUID,
    clear_submission: set[uuid.UUID] | None = None,
) -> None:
    """Blank what `events` say, keeping who did what, when and to which record.

    The one exception to the append-only log (migration 0003): only for deleting a
    received email, and only these columns. The database refuses anything else.
    """
    if not events:
        return
    clear_submission = clear_submission or set()
    db.flush()
    db.execute(text("SELECT set_config('workbench.redacting', 'on', true)"))
    try:
        for event in events:
            event.summary = REDACTED_SUMMARY
            event.details = {"redacted": True, "deletion_event_id": str(deletion_event_id)}
            if event.submission_id in clear_submission:
                event.submission_id = None
        db.flush()
    finally:
        db.execute(text("SELECT set_config('workbench.redacting', 'off', true)"))
