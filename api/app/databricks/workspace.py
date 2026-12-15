"""Workspace REST transport. Only SCIM Me ever receives delegated credentials."""

import re
import threading
import time
from typing import Any
from uuid import UUID

import httpx

from app.databricks.config import Target
from app.installation.base import Refused


class Workspace:
    def __init__(
        self,
        target: Target,
        principal: UUID,
        secret: str,
        transport: httpx.BaseTransport | None = None,
    ):
        if not secret or not secret.strip():
            raise Refused("Missing service principal credential.")
        self.approval: dict[str, Any] = {}
        self.backend: int | None = None
        self.target = target
        self.principal = principal
        self._secret = secret
        self._client = httpx.Client(
            base_url=target.host,
            timeout=15,
            trust_env=False,
            follow_redirects=False,
            headers={"X-Databricks-Workspace-Id": target.workspace},
            transport=transport,
        )
        self._lock = threading.Lock()
        self._token = ""
        self._refresh = 0.0

    def token(self) -> str:
        with self._lock:
            now = time.monotonic()
            if now >= self._refresh:
                try:
                    data = (
                        self._client.post(
                            "/oidc/v1/token",
                            auth=(str(self.principal), self._secret),
                            data={"grant_type": "client_credentials", "scope": "all-apis"},
                        )
                        .raise_for_status()
                        .json()
                    )
                    ttl, token = data["expires_in"], data["access_token"]
                    if type(ttl) is not int or ttl <= 0 or not re.fullmatch(r"[!-~]+", token):
                        raise ValueError
                except (httpx.HTTPError, TypeError, KeyError, ValueError):
                    raise Refused("Workspace OAuth failed.") from None
                self._token = token
                self._refresh = now + min(ttl, 3600) * 0.8
            return self._token

    def request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        if not path.startswith("/api/") and (method, path) != (
            "POST",
            "/ai-gateway/openai/v1/responses",
        ):
            raise Refused("Unexpected workspace path.")
        try:
            if self.backend is not None and (
                method in ("PUT", "DELETE") or path.startswith("/ai-gateway/")
            ):
                from app.databricks.database import fence
                from app.db import get_engine

                with get_engine().begin() as sql:
                    fence(sql, self)
                    return self._send(method, path, **kwargs)
            return self._send(method, path, **kwargs)
        except httpx.HTTPError:
            raise Refused("Workspace unavailable.") from None

    def _send(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        try:
            return self._client.request(
                method,
                path,
                headers={
                    "Authorization": "Bearer " + self.token(),
                    **({"Content-Type": "application/octet-stream"} if "content" in kwargs else {}),
                },
                **kwargs,
            )
        except httpx.HTTPError:
            raise Refused("Workspace unavailable.") from None

    def person(self, token: str) -> str | None:
        if not re.fullmatch(r"[A-Za-z0-9._~+/=-]{1,16384}", token):
            return None
        try:
            user = (
                self._client.get(
                    "/api/2.0/preview/scim/v2/Me",
                    headers={"Authorization": "Bearer " + token},
                    timeout=5,
                )
                .raise_for_status()
                .json()
            )
            if (
                user["active"] is True
                and isinstance(user["schemas"], list)
                and "urn:ietf:params:scim:schemas:core:2.0:User" in user["schemas"]
                and not user.get("applicationId")
                and re.fullmatch("[1-9][0-9]{0,19}", user["id"])
            ):
                return f"databricks:{self.target.workspace}:{user['id']}"
        except (httpx.HTTPError, ValueError, TypeError, KeyError):
            return None
        return None


_workspace: Workspace | None = None


def bind(ws: Workspace) -> None:
    global _workspace
    if _workspace is not None:
        raise Refused("A workspace is already active.")
    _workspace = ws


def current() -> Workspace:
    if _workspace is None:
        raise Refused("No active workspace.")
    return _workspace
