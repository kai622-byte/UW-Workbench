"""Sign-in and session issuance."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import select

from app.auth.deps import CurrentUser, DbSession, assigned, gateway_subject
from app.auth.permissions import permissions_for
from app.auth.tokens import issue_token, revoke
from app.config import get_settings
from app.models import Organisation, User
from app.schemas import AuthConfig, Me, MeUpdate, TokenResponse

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


@router.get("/auth/config")
def auth_config() -> AuthConfig:
    return AuthConfig(mode=get_settings().auth_mode)


@router.post("/auth/session")
def installed_login(request: Request, db: DbSession) -> TokenResponse:
    settings = get_settings()
    subject = None
    if settings.auth_mode in ("gateway", "databricks"):
        subject = gateway_subject(request)
    elif settings.auth_mode == "rehearsal":
        from app.installation.service import redeem

        subject = redeem(request)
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
    if not user or not assigned(db, user):
        raise refused
    return _session(db, user)


@router.post("/auth/logout", status_code=204)
def logout(request: Request, user: CurrentUser) -> None:
    revoke(request.headers["X-Workbench-Session"])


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


if get_settings().auth_mode == "dev":
    from app.routers import auth_demo

    router.include_router(auth_demo.router)
