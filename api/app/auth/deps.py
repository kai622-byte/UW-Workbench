"""FastAPI dependencies: who is calling, and are they allowed to."""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import APIKeyHeader
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.permissions import Permission, has_permission
from app.auth.tokens import InvalidToken, read_token
from app.config import get_settings
from app.db import get_db
from app.models import User, UserRole

# The session token travels in the workbench's own header, not `Authorization`, which
# belongs to Azure's sign-in layer in front of the review links (plan, Step 1).
SESSION_HEADER = "X-Workbench-Session"
_session_header = APIKeyHeader(name=SESSION_HEADER, auto_error=False)

# A request's database session, and how many requests may hold one at once.
#
# A request takes its connection in its first dependency (who is signed in, below), then
# goes back to the thread pool for each later step (the permission check, the route, the
# check of its response), keeping the connection. With no limit, a burst of about 55
# requests left every thread waiting for a connection and every connection held by a
# request waiting for a thread, until the pool's 30-second timeout failed them (the load
# test of 22 November 2026). So at most MAX_CONCURRENT_REQUESTS requests hold a session;
# the rest wait for one without holding a thread (FastAPI's `max_concurrency`).
#
# `scope="function"` closes the session (commit, then close) once the route has returned
# and its response is checked: before the response is sent, and before any work the
# route left to run after it, so that work never keeps the request's connection.
#
# Every route takes its session through this one alias: a second `Depends(get_db)` would
# be a second limit and, with another scope, a second session in the same request. The
# limit is read once, when this module is imported.
DbSession = Annotated[
    Session,
    Depends(get_db, scope="function", max_concurrency=get_settings().max_concurrent_requests),
]


def gateway_subject(request: Request) -> str | None:
    """Only the customer's authenticating gateway may reach the service socket."""
    if get_settings().auth_mode == "databricks":
        subject = request.scope.get("workbench.subject")
        return subject if isinstance(subject, str) else None
    if request.headers.getlist("sec-fetch-site") not in ([], ["same-origin"], ["none"]):
        return None
    origins = request.headers.getlist("origin")
    hosts = request.headers.getlist("host")
    if len(hosts) != 1 or (origins and origins != ["https://" + hosts[0]]):
        return None
    tenant = get_settings().installed_tenant
    objects = request.headers.getlist("X-Workbench-Object")
    if not tenant or request.headers.getlist("X-Workbench-Tenant") != [tenant] or len(objects) != 1:
        return None
    try:
        return f"{tenant}:{UUID(objects[0])}"
    except ValueError:
        return None


def assigned(db: Session, user: User) -> bool:
    if get_settings().auth_mode not in ("databricks", "gateway"):
        return True
    if len(user.roles) != 1 or user.roles[0].organisation_id != user.organisation_id:
        return False
    return (
        db.scalar(
            select(UserRole.organisation_id).where(
                UserRole.user_id == user.id, UserRole.role_id == user.roles[0].id
            )
        )
        == user.organisation_id
    )


def get_current_user(
    request: Request,
    db: DbSession,
    token: Annotated[str | None, Depends(_session_header)],
) -> User:
    unauthorised = HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "Not signed in",
        headers={"WWW-Authenticate": SESSION_HEADER},
    )
    if not token or len(request.headers.getlist(SESSION_HEADER)) != 1:
        raise unauthorised
    try:
        user_id, organisation_id = read_token(
            token, touch=not (request.method == "GET" and request.url.path == "/api/me")
        )
    except InvalidToken:
        raise unauthorised from None
    user = db.get(User, user_id)
    if user is None or not user.is_active or user.organisation_id != organisation_id:
        raise unauthorised
    settings = get_settings()
    if settings.installed_org and str(organisation_id) != settings.installed_org:
        raise unauthorised
    if settings.auth_mode in ("gateway", "databricks"):
        subject = gateway_subject(request)
        if not subject or user.external_subject != subject or not assigned(db, user):
            raise unauthorised
        from app.auth.cases import restrict

        restrict(db, user)
        approvals = request.headers.getlist("x-workbench-review")
        db.info["review_approval"] = approvals[0] if len(approvals) == 1 else ""
        db.info["caller_session"] = token
        db.info["caller_check"] = request.scope.get("workbench.recheck")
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


def require_any(*permissions: Permission) -> Callable[[User], User]:
    """Like `require`, for a route any one of several permissions opens (reading feedback
    is `config:read` or `feedback:read`, depth contract section 2)."""

    def check(user: CurrentUser) -> User:
        if not any(has_permission(user.role_keys, p) for p in permissions):
            listed = " or ".join(p.value for p in permissions)
            raise HTTPException(
                status.HTTP_403_FORBIDDEN, f"Your role does not allow this ({listed})"
            )
        return user

    return check
