"""Sign-in and session issuance."""

from __future__ import annotations

from hashlib import sha256
from time import monotonic
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import Select, select

from app.auth.deps import CurrentUser, DbSession, gateway_subject
from app.auth.permissions import permissions_for
from app.auth.tokens import issue_token
from app.config import get_settings
from app.enums import RoleKey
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
    )


def _session(db: DbSession, user: User) -> TokenResponse:
    token, expires_at = issue_token(user.id, user.organisation_id)
    return TokenResponse(access_token=token, expires_at=expires_at, user=_me(db, user))


def _require_dev_mode() -> None:
    if get_settings().auth_mode != "dev":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Development login is switched off")


@router.get("/auth/config")
def auth_config() -> AuthConfig:
    return AuthConfig(mode=get_settings().auth_mode)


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
    return _session(db, user)


@router.post("/auth/session")
def installed_login(request: Request, db: DbSession) -> TokenResponse:
    settings = get_settings()
    subject = None
    if settings.auth_mode == "gateway":
        subject = gateway_subject(request)
    elif settings.auth_mode == "rehearsal":
        codes = request.headers.getlist("X-Workbench-Login")
        if len(codes) == 1 and monotonic() < request.app.state.login_deadline:
            subject = request.app.state.logins.pop(sha256(codes[0].encode()).digest(), None)
    refused = HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign-in could not be verified")
    if not subject or not settings.installed_org:
        raise refused
    user = db.scalars(
        select(User).where(
            User.organisation_id == UUID(settings.installed_org),
            User.external_subject == subject,
            User.is_active,
        )
    ).one_or_none()
    if not user:
        raise refused
    return _session(db, user)


@router.get("/me")
def me(db: DbSession, user: CurrentUser) -> Me:
    return _me(db, user)


@router.patch("/me")
def update_me(body: MeUpdate, db: DbSession, user: CurrentUser) -> Me:
    """Change your own display setting: light, dark or match the device. A preference about
    how screens look, not a change to any record, so it is not in the activity log."""
    if body.theme is not None:
        user.theme = body.theme
    db.commit()
    return _me(db, user)
