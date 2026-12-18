"""Session tokens issued by this API after sign-in."""

from __future__ import annotations

import hashlib
import threading
import time
import uuid
from datetime import UTC, datetime, timedelta

import jwt

from app.config import get_settings

_lock = threading.Lock()
_active: dict[bytes, float] = {}


def key(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def revoke(token: str) -> None:
    with _lock:
        _active.pop(key(token), None)


def current(token: str, *, touch: bool = False) -> bool:
    now = time.monotonic()
    with _lock:
        if _active.get(key(token), 0) <= now:
            return False
        if touch:
            _active[key(token)] = now + 900
        return True


_ALGORITHM = "HS256"
_AUDIENCE = "uw-workbench"


class InvalidToken(Exception):
    pass


def issue_token(user_id: uuid.UUID, organisation_id: uuid.UUID) -> tuple[str, datetime]:
    settings = get_settings()
    expires_at = datetime.now(UTC) + timedelta(minutes=settings.session_ttl_minutes)
    token = jwt.encode(
        {
            "jti": str(uuid.uuid4()),
            "sub": str(user_id),
            "org": str(organisation_id),
            "aud": _AUDIENCE,
            "exp": expires_at,
        },
        settings.session_secret,
        algorithm=_ALGORITHM,
    )
    if settings.installed_org:
        now = time.monotonic()
        with _lock:
            for old in [k for k, v in _active.items() if v <= now]:
                del _active[old]
            _active[key(token)] = now + 900
    return token, expires_at


def read_token(token: str, *, touch: bool = True) -> tuple[uuid.UUID, uuid.UUID]:
    """Return (user id, organisation id), or raise InvalidToken."""
    try:
        claims = jwt.decode(
            token, get_settings().session_secret, algorithms=[_ALGORITHM], audience=_AUDIENCE
        )
        if get_settings().installed_org and not current(token, touch=touch):
            raise InvalidToken("Session expired")
        return uuid.UUID(claims["sub"]), uuid.UUID(claims["org"])
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise InvalidToken(str(exc)) from exc
