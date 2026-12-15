"""One process owns the service socket, short-lived login proofs and background pools."""

import asyncio
import secrets
import socket
from hashlib import sha256
from pathlib import Path
from time import monotonic

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.config import ROOT, get_settings
from app.installation.profile import Refused
from app.installation.wizard import TTL, bind_local, supervise, write_private


def web_app() -> FastAPI:
    from app.main import app

    mode = get_settings().auth_mode
    if mode == "rehearsal":
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])
    assets = ROOT / "web"
    html = (assets / "index.html").read_text()
    if '<html lang="en">' not in html:
        raise Refused("Wrong web assets. Check the release.")
    page = html.replace('<html lang="en">', f'<html lang="en" data-workbench="{mode}">')
    app.mount("/assets", StaticFiles(directory=assets / "assets"))

    @app.get("/{path:path}", include_in_schema=False)
    def index(path: str) -> HTMLResponse:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404)
        return HTMLResponse(
            page,
            headers={
                "Cache-Control": "no-store",
                "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": "frame-ancestors 'none'; base-uri 'none'; "
                "object-src 'none'",
            },
        )

    return app


def serve(root: Path, port: int, *, windows: bool = False) -> None:
    app = web_app()
    customer = get_settings().auth_mode == "gateway"
    cleanup = []
    with socket.socket(socket.AF_UNIX if customer else socket.AF_INET) as sock:
        try:
            if customer:
                if port:
                    raise Refused("Customer mode requires the private gateway socket.")
                path = root / "workbench.sock"
                sock.bind(str(path))
                cleanup.append(path)
                path.chmod(0o600)
                print(f"Connect the authenticating gateway to {path}.", flush=True)
            else:
                bind_local(sock, port)
                app.state.logins = {}
                app.state.login_deadline = monotonic() + TTL
                for role in ("administrator", "underwriter"):
                    code = secrets.token_urlsafe()
                    path = root / f"{role}.code"
                    write_private(path, code)
                    cleanup.append(path)
                    app.state.logins[sha256(code.encode()).digest()] = f"rehearsal:{role}"
                print(
                    f"Open http://127.0.0.1:{sock.getsockname()[1]} for synthetic data only. "
                    "Read underwriter.code or administrator.code within 15 minutes.",
                    flush=True,
                )
            config = uvicorn.Config(
                app,
                access_log=False,
                log_level="critical",
                proxy_headers=False,
                timeout_graceful_shutdown=90,
            )
            server = uvicorn.Server(config)
            if windows:
                asyncio.run(supervise(server, sock, root, windows=True))
            else:
                server.run(sockets=[sock])
            if not server.started:
                raise Refused("Server failed to start. Check database access and release.")
        finally:
            for path in cleanup:
                path.unlink(missing_ok=True)
