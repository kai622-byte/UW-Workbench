"""Sign-in. The development login lives here and nowhere else.

M8 adds OpenID Connect (Microsoft Entra ID) beside it: an endpoint that validates the identity
provider's ID token, finds the user by `external_subject`, and issues the same
session token. Nothing downstream of `issue_token` changes.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.auth.deps import CurrentUser, DbSession
from app.auth.permissions import permissions_for
from app.auth.tokens import issue_token
from app.config import get_settings
from app.models import Organisation, User
from app.schemas import AuthConfig, DevLoginRequest, DevUser, Me, MeUpdate, TokenResponse

router = APIRouter(tags=["auth"])


def _me(db: DbSession, user: User) -> Me:
    organisation = db.get_one(Organisation, user.organisation_id)
    return Me(
        id=user.id,
        name=user.name,
        title=user.title,
        email=user.email,
        roles=user.roles,
        authority_limits=user.authority_limits,
        organisation=organisation,
        permissions=[p.value for p in permissions_for(user.role_keys)],
        theme=user.theme,
        palette=user.palette,
    )


def _require_dev_mode() -> None:
    if get_settings().auth_mode != "dev":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Development login is switched off")


@router.get("/auth/config")
def auth_config() -> AuthConfig:
    return AuthConfig(mode=get_settings().auth_mode)


@router.get("/auth/dev-users")
def dev_users(db: DbSession) -> list[DevUser]:
    """Seeded users to pick from on the sign-in screen. Development only."""
    _require_dev_mode()
    users = db.scalars(select(User).where(User.is_active).order_by(User.name)).all()
    return [DevUser.model_validate(u) for u in users]


@router.post("/auth/dev-login")
def dev_login(body: DevLoginRequest, db: DbSession) -> TokenResponse:
    """Sign in as a seeded user by email, with no password. Development only."""
    _require_dev_mode()
    user = db.scalar(select(User).where(User.email == body.email.strip().lower(), User.is_active))
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "No active user with that email")
    token, expires_at = issue_token(user.id, user.organisation_id)
    return TokenResponse(access_token=token, expires_at=expires_at, user=_me(db, user))


@router.get("/me")
def me(db: DbSession, user: CurrentUser) -> Me:
    return _me(db, user)


@router.patch("/me")
def update_me(body: MeUpdate, db: DbSession, user: CurrentUser) -> Me:
    """Change your own display settings: light, dark or match the device, and the palette.
    A preference about how screens look, not a change to any record, so it is not in the
    activity log."""
    if body.theme is not None:
        user.theme = body.theme
    if body.palette is not None:
        user.palette = body.palette
    db.commit()
    return _me(db, user)
