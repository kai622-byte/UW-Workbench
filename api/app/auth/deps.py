"""FastAPI dependencies: who is calling, and are they allowed to."""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.auth.permissions import Permission, has_permission
from app.auth.tokens import InvalidToken, read_token
from app.db import get_db
from app.models import User

_bearer = HTTPBearer(auto_error=False)

DbSession = Annotated[Session, Depends(get_db)]


def get_current_user(
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    unauthorised = HTTPException(
        status.HTTP_401_UNAUTHORIZED, "Not signed in", headers={"WWW-Authenticate": "Bearer"}
    )
    if credentials is None:
        raise unauthorised
    try:
        user_id, organisation_id = read_token(credentials.credentials)
    except InvalidToken:
        raise unauthorised from None
    user = db.get(User, user_id)
    if user is None or not user.is_active or user.organisation_id != organisation_id:
        raise unauthorised
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require(permission: Permission) -> Callable[[User], User]:
    """Dependency that returns the signed-in user, or 403 if their roles lack `permission`."""

    def check(user: CurrentUser) -> User:
        if not has_permission(user.role_keys, permission):
            raise HTTPException(
                status.HTTP_403_FORBIDDEN, f"Your role does not allow this ({permission.value})"
            )
        return user

    return check
