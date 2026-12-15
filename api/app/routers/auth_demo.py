"""Development-only routes for seeded accounts."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import Select, select

from app.auth.deps import DbSession
from app.config import get_settings
from app.enums import RoleKey
from app.models import Organisation, User
from app.schemas import DevLoginRequest, DevUser, TokenResponse

router: APIRouter = APIRouter(tags=["auth"])


def _require_dev_mode() -> None:
    if get_settings().auth_mode != "dev":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Development login is switched off")


def _demo_accounts() -> Select[User]:
    """Email identifies a person only within the organisation shown in the picker."""
    _require_dev_mode()
    from app.seed.organisation import ORGANISATION

    return (
        select(User)
        .join(Organisation, User.organisation_id == Organisation.id)
        .where(User.is_active, Organisation.slug == ORGANISATION[1])
    )


@router.get("/auth/dev-users")
def dev_users(db: DbSession) -> list[DevUser]:
    """One active demo account per distinct set of roles, in seed order."""
    users = db.scalars(_demo_accounts().order_by(User.email))
    from app.seed.organisation import DEMO_LOGIN_ORDER

    # A person with additional roles must never stand in for a single role.
    choices: dict[frozenset[RoleKey], User] = {}
    for user in sorted(users, key=lambda u: DEMO_LOGIN_ORDER.get(u.email, len(DEMO_LOGIN_ORDER))):
        if user.roles:
            choices.setdefault(frozenset(user.role_keys), user)
    return [DevUser.model_validate(user) for user in choices.values()]


@router.post("/auth/dev-login")
def dev_login(body: DevLoginRequest, db: DbSession) -> TokenResponse:
    """Sign in as a seeded user by email, with no password. Development only."""
    user = db.scalar(_demo_accounts().where(User.email == body.email.strip().lower()))
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "No active user with that email")
    from app.routers.auth import _session

    return _session(db, user)
