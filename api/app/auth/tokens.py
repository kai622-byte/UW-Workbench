"""Session tokens issued by this API after sign-in."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import jwt

from app.config import get_settings

_ALGORITHM = "HS256"
_AUDIENCE = "uw-workbench"


class InvalidToken(Exception):
    pass


def issue_token(user_id: uuid.UUID, organisation_id: uuid.UUID) -> tuple[str, datetime]:
    settings = get_settings()
    expires_at = datetime.now(UTC) + timedelta(minutes=settings.session_ttl_minutes)
    token = jwt.encode(
        {"sub": str(user_id), "org": str(organisation_id), "aud": _AUDIENCE, "exp": expires_at},
        settings.session_secret,
        algorithm=_ALGORITHM,
    )
    return token, expires_at


def read_token(token: str) -> tuple[uuid.UUID, uuid.UUID]:
    """Return (user id, organisation id), or raise InvalidToken."""
    try:
        claims = jwt.decode(
            token, get_settings().session_secret, algorithms=[_ALGORITHM], audience=_AUDIENCE
        )
        return uuid.UUID(claims["sub"]), uuid.UUID(claims["org"])
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise InvalidToken(str(exc)) from exc
