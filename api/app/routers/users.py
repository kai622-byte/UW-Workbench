from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.models import User
from app.schemas import UserOut

router = APIRouter(tags=["users"])


@router.get("/users")
def list_users(
    db: DbSession, user: Annotated[User, Depends(require(Permission.USER_READ))]
) -> list[UserOut]:
    """Everyone in the organisation, with roles and authority limits."""
    users = db.scalars(
        select(User).where(User.organisation_id == user.organisation_id).order_by(User.name)
    ).all()
    return [UserOut.model_validate(u) for u in users]
