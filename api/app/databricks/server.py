"""Databricks Apps is the only ingress for this process."""

from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.databricks.workspace import Workspace


def authorized(ws: Workspace) -> bool:
    from app.databricks import custody
    from app.db import get_engine

    try:
        with get_engine().connect() as sql:
            custody.check(sql, ws, opening=False)
            return True
    except Exception:
        return False


def ready(ws: Workspace) -> bool:
    from sqlalchemy import select

    from app import storage
    from app.databricks import custody
    from app.databricks.database import installed
    from app.db import get_engine
    from app.models import Erasure

    try:
        with get_engine().connect() as sql:
            installed(sql, ws)
            custody.check(sql, ws, opening=False)
            if sql.scalar(
                select(Erasure.id)
                .where(
                    Erasure.organisation_id == ws.target.organisation,
                    Erasure.completed_at.is_(None),
                )
                .limit(1)
            ):
                return False
        return storage.status() == "ok"
    except Exception:
        return False


class Ingress:
    def __init__(self, app: ASGIApp, workspace: Workspace):
        self.app = app
        self.workspace = workspace

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        origin = self.workspace.target.origin
        path = scope["path"]
        if path == "/ready" and scope["method"] == "GET":
            healthy = await run_in_threadpool(ready, self.workspace)
            if not healthy:
                print('{"event":"readiness_failed"}', flush=True)
            await JSONResponse(
                {"ready": healthy}, 200 if healthy else 503, headers={"Cache-Control": "no-store"}
            )(scope, receive, send)
            return
        if path.startswith("/api/"):
            if self.workspace.backend is not None and not await run_in_threadpool(
                authorized, self.workspace
            ):
                print('{"event":"recovery_proof_failed"}', flush=True)
                await JSONResponse(
                    {"detail": "Service unavailable"}, 503, headers={"Cache-Control": "no-store"}
                )(scope, receive, send)
                return
            status = 401
            tokens = headers.getlist("x-forwarded-access-token")
            if (
                headers.getlist("origin") not in ([], [origin])
                or headers.getlist("sec-fetch-site") not in ([], ["same-origin"], ["none"])
                or headers.getlist("x-forwarded-host") != [origin[8:]]
            ) or (scope["method"] not in ("GET", "HEAD") and headers.getlist("origin") != [origin]):
                status = 403
            elif (
                path.startswith(("/api/ingestion/deliveries", "/api/ingestion/senders"))
                and scope["method"] != "GET"
            ):
                status = 404
            elif len(tokens) == 1 and len(headers.getlist("x-workbench-session")) <= 1:
                subject = await run_in_threadpool(self.workspace.person, tokens[0])
                if subject:
                    scope["workbench.subject"] = subject
                    scope["workbench.recheck"] = lambda: self.workspace.person(tokens[0]) == subject
                    status = 0
            if status:
                print('{"event":"access_denied"}', flush=True)
                await JSONResponse(
                    {"detail": "Access refused"}, status, headers={"Cache-Control": "no-store"}
                )(scope, receive, send)
                return
        scope["headers"] = [
            (k, v)
            for k, v in scope["headers"]
            if not k.lower().startswith(b"x-forwarded-")
            and k.lower()
            not in {
                b"x-forwarded-access-token",
                b"authorization",
                b"cookie",
                b"x-workbench-object",
                b"x-workbench-tenant",
            }
        ]

        async def secure(message: Message) -> None:
            if message["type"] == "http.response.start":
                if message["status"] in (401, 403):
                    print('{"event":"policy_denied"}', flush=True)
                elif message["status"] >= 500:
                    print('{"event":"request_failed"}', flush=True)
                response = MutableHeaders(scope=message)
                response["Cache-Control"] = "no-store"
                response["X-Content-Type-Options"] = "nosniff"
                response["Referrer-Policy"] = "no-referrer"
                response.setdefault(
                    "Content-Security-Policy",
                    (
                        "default-src 'self'; object-src 'none'; frame-ancestors 'none'; "
                        "base-uri 'none'; "
                        "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
                        "worker-src 'self' blob:"
                    ),
                )
            await send(message)

        await self.app(scope, receive, secure)


def serve(ws: Workspace, port: int) -> None:
    import os

    import uvicorn

    from app.installation.release import web_app

    server = uvicorn.Server(
        uvicorn.Config(
            Ingress(web_app(), ws),
            host="0.0.0.0",
            port=port,
            access_log=False,
            log_config=None,
            proxy_headers=False,
            timeout_graceful_shutdown=90,
        )
    )
    server.run()
    # Work left on non-daemon threads cannot outlive the session lease.
    os._exit(0 if server.started else 1)
