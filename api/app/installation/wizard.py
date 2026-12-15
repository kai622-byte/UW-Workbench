"""A temporary loopback service. Never mounted on the Workbench application."""

import asyncio
import json
import os
import secrets
import socket
from pathlib import Path
from time import monotonic
from uuid import uuid4

import uvicorn
from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from starlette.middleware.base import RequestResponseEndpoint

from app.config import ROOT
from app.installation.profile import Customer, Foundry, Profile, Refused, WindowsProfile, validate

TTL = 900


def write_private(path: Path, data: str) -> None:
    """Publish once, without exposing a partial profile on interruption."""
    temp = path.with_name(secrets.token_hex(16))
    with os.fdopen(os.open(temp, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600), "w") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.link(temp, path)
    finally:
        temp.unlink()


def error(status: int, detail: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status)


def wizard(root: Path, origin: str, code: str, *, windows: bool = False) -> FastAPI:
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
    assets = ROOT / "setup"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets / "assets"))
    deadline = monotonic() + TTL
    token = ""
    reviewed: Profile | None = None
    receipt = ""
    organisation = uuid4()
    app.state.finished = False

    @app.middleware("http")
    async def protect(request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.headers.getlist("host") != [origin.removeprefix("http://")] or request.url.query:
            return error(403, "Use the exact setup address.")
        response = await call_next(request)
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; "
                "object-src 'none'; base-uri 'none'; form-action 'none'",
                "Referrer-Policy": "no-referrer",
                "X-Content-Type-Options": "nosniff",
            }
        )
        return response

    @app.get("/")
    async def page() -> FileResponse:
        return FileResponse(assets / "setup.html")

    @app.post("/{action}")
    async def step(action: str, request: Request) -> Response:
        nonlocal token, reviewed, receipt
        headers = request.headers
        if (
            headers.getlist("origin") != [origin]
            or headers.get("content-type") != "application/json"
            or headers.get("transfer-encoding")
            or not headers.get("content-length", "").isdigit()
            or int(headers["content-length"]) > 16384
        ):
            return error(403, "Use this setup window and a short form.")
        raw = await request.body()
        # No awaits between checking and consuming a code or review.
        supplied = headers.get("x-setup", "")
        expected = code if action == "unlock" and not token else token
        if (
            app.state.finished
            or monotonic() >= deadline
            or not expected
            or not supplied.isascii()
            or not secrets.compare_digest(supplied, expected)
            or (action == "unlock" and token)
        ):
            return error(403, "Check your code. For an expired or used code, restart setup.")
        if action == "unlock":
            token = secrets.token_urlsafe()
            return JSONResponse(
                {"token": token, "organisation": str(organisation), "windows": windows}
            )
        try:
            body = json.loads(raw)
            if not isinstance(body, dict):
                raise ValueError
            if action == "review":
                reviewed = None
                if "organisation" in body:
                    raise ValueError
                schema = WindowsProfile if windows else Profile
                draft = schema.model_validate({**body, "organisation": organisation})
                summary = draft.summary(root)
                summary["UW Intelligence"] = validate(draft, root)
                receipt = secrets.token_urlsafe()
                reviewed = draft
                return JSONResponse({"summary": summary, "review": receipt})
            if action != "save" or not reviewed or body != {"review": receipt}:
                return error(409, "Check the settings again before saving.")
            validate(reviewed, root)
            write_private(root / "profile.json", reviewed.model_dump_json(indent=2) + "\n")
            app.state.finished = True
            return JSONResponse({"saved": True})
        except ValidationError as exc:
            first = exc.errors(include_input=False, include_context=False)[0]
            fields = Profile.model_fields | Customer.model_fields | Foundry.model_fields
            label = " ".join(str(x) for x in first["loc"] if x in fields)
            msg = first["msg"].removeprefix("Value error, ")
            if first["type"] == "string_pattern_mismatch":
                msg = "Check the spelling and format shown on the form."
            if label == "ai":
                if "AGENT_INPUT" in msg:
                    msg = "Enter a positive input rate in USD per million tokens."
                elif "AGENT_OUTPUT" in msg:
                    msg = "Enter a positive output rate in USD per million tokens."
                elif "MODEL_NAME" in msg:
                    msg = "Check your deployment name."
                else:
                    msg = "Check your Azure OpenAI v1 resource endpoint and deployment."
                return error(422, f"AI and jobs — {msg}")
            return error(422, f"{label.replace('_', ' ').capitalize() or 'Settings'} — {msg}")
        except Refused as exc:
            return error(422, str(exc))
        except (ValueError, RecursionError):
            return error(422, "Check the form and try again.")
        except OSError:
            return error(
                409, "Cannot save. Check permissions and whether profile.json already exists."
            )

    return app


async def supervise(
    server: uvicorn.Server,
    sock: socket.socket,
    root: Path,
    *,
    setup_app: FastAPI | None = None,
    windows: bool = False,
) -> None:
    end = monotonic() + TTL
    task = asyncio.create_task(server.serve(sockets=[sock]))
    port = root / ("setup.port" if setup_app else "app.port")
    published = False
    try:
        while not task.done():
            if windows and (root / "stop").exists():
                break
            if setup_app and (setup_app.state.finished or monotonic() >= end):
                break
            if windows and server.started and not published:
                write_private(port, str(sock.getsockname()[1]))
                published = True
            await asyncio.sleep(0.2)
    finally:
        if published:
            port.unlink(missing_ok=True)
        server.should_exit = True
        await task


def bind_local(sock: socket.socket, port: int) -> None:
    if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    sock.bind(("127.0.0.1", port))


async def setup(root: Path, port: int, *, windows: bool = False) -> None:
    if (root / "profile.json").exists():
        raise Refused("Already configured. Use summary or choose an empty directory.")
    path = root / "setup.code"
    with socket.socket() as sock:
        bind_local(sock, port)
        origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
        code = secrets.token_urlsafe()
        app = wizard(root, origin, code, windows=windows)
        server = uvicorn.Server(
            uvicorn.Config(
                app,
                access_log=False,
                log_level="critical",
                proxy_headers=False,
                timeout_graceful_shutdown=2,
            )
        )
        write_private(path, code)
        try:
            print(
                f"Open {origin} within 15 minutes. Read the one-use code from {path}.", flush=True
            )
            await supervise(server, sock, root, setup_app=app, windows=windows)
        finally:
            path.unlink(missing_ok=True)
        if windows and (root / "stop").exists():
            return
        if not app.state.finished:
            raise Refused("Setup closed without a profile. Run setup again.")
        print("Saved profile.json. Setup is closed.")
