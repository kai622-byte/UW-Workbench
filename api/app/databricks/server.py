"""Databricks Apps is the only ingress for this process."""

from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.databricks.workspace import Workspace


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
        if path.startswith("/api/"):
            status = 401
            tokens = headers.getlist("x-forwarded-access-token")
            if headers.getlist("x-forwarded-host") != [origin[8:]] or (
                scope["method"] not in ("GET", "HEAD") and headers.getlist("origin") != [origin]
            ):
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
                    status = 0
            if status:
                await JSONResponse(
                    {"detail": "Access refused"}, status, headers={"Cache-Control": "no-store"}
                )(scope, receive, send)
                return
        scope["headers"] = [
            (k, v)
            for k, v in scope["headers"]
            if k.lower()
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
                response = MutableHeaders(scope=message)
                response["Cache-Control"] = "no-store"
                response["X-Content-Type-Options"] = "nosniff"
                response["Referrer-Policy"] = "no-referrer"
                response["Content-Security-Policy"] = (
                    "default-src 'self'; object-src 'none'; frame-ancestors 'none'; "
                    "base-uri 'none'; "
                    "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
                    "worker-src 'self' blob:"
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
