"""A person as named in an answer, looked up within the organisation."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User
from app.schemas import UserSummary


def user_summary(db: Session, user_id: uuid.UUID | None, org: uuid.UUID) -> UserSummary | None:
    """A person of the organisation, as named in an answer; None when there is none."""
    if user_id is None:
        return None
    found = db.scalar(select(User).where(User.id == user_id, User.organisation_id == org))
    return UserSummary.model_validate(found) if found else None
