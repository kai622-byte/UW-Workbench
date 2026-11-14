"""Write to the activity log. Every state change goes through `record`."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.enums import ActorType
from app.models import ActivityEvent, User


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
    """Append one event. Pass `user` for a person, or `actor_type` and `actor_label`
    for the system or a model."""
    if user is None and (actor_type in (None, ActorType.USER) or not actor_label):
        raise ValueError("an event needs a user, or a non-user actor type with a label")
    event = ActivityEvent(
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
    return event
