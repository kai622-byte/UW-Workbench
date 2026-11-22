"""A person as named in an answer, looked up within the organisation."""

from __future__ import annotations

import uuid
from collections.abc import Iterable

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


def _people(db: Session, ids: Iterable[uuid.UUID | None], org: uuid.UUID) -> list[User]:
    wanted = {i for i in ids if i is not None}
    if not wanted:
        return []
    return list(db.scalars(select(User).where(User.organisation_id == org, User.id.in_(wanted))))


def names(db: Session, ids: Iterable[uuid.UUID | None], org: uuid.UUID) -> dict[uuid.UUID, str]:
    """The names of the organisation's people among these ids. A None, or an id outside the
    organisation, is left out; nothing left to ask for gives `{}` without a query."""
    return {u.id: u.name for u in _people(db, ids, org)}


def summaries(
    db: Session, ids: Iterable[uuid.UUID | None], org: uuid.UUID
) -> dict[uuid.UUID, UserSummary]:
    """The organisation's people among these ids, as named in an answer. A None, or an id
    outside the organisation, is left out; nothing left to ask for gives `{}` without a
    query."""
    return {u.id: UserSummary.model_validate(u) for u in _people(db, ids, org)}
