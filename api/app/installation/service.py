"""One process owns the service socket, short-lived login proofs and background pools."""

import asyncio
import os
import secrets
import socket
import stat
import threading
import time
from hashlib import sha256
from pathlib import Path
from time import monotonic

import uvicorn
from fastapi import Request

from app.config import get_settings
from app.installation.profile import Refused
from app.installation.release import web_app
from app.installation.wizard import TTL, bind_local, supervise, write_private


def redeem(request: Request) -> str | None:
    codes = request.headers.getlist("X-Workbench-Login")
    if len(codes) == 1 and monotonic() < request.app.state.login_deadline:
        subject = request.app.state.logins.pop(sha256(codes[0].encode()).digest(), None)
        return subject if isinstance(subject, str) else None
    return None


def serve(root: Path, port: int, *, windows: bool = False, expires: int | None = None) -> None:
    app = web_app()
    customer = get_settings().auth_mode == "gateway"
    cleanup = []
    owned: os.stat_result | None = None
    deadline: threading.Timer | None = None
    gateway = root / "workbench.sock"

    def release_socket() -> None:
        # The installation lease is held until serve returns. A pre-existing or
        # replaced path belongs to someone else even if it has the same name.
        if owned is None:
            return
        try:
            current = gateway.lstat()
            if stat.S_ISSOCK(current.st_mode) and os.path.samestat(current, owned):
                gateway.unlink()
        except FileNotFoundError:
            pass

    with socket.socket(socket.AF_UNIX if customer else socket.AF_INET) as sock:
        try:
            if customer:
                if port:
                    raise Refused("Customer mode requires the private gateway socket.")
                sock.bind(str(gateway))
                owned = gateway.lstat()
                gateway.chmod(0o600)
                print(f"Connect the authenticating gateway to {gateway}.", flush=True)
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
            if customer:
                if not expires or expires <= time.time():
                    raise Refused("Gateway service approval expired.")

                def expired() -> None:
                    try:
                        release_socket()
                        print('{"event":"approval_expired"}', flush=True)
                    finally:
                        os._exit(70)

                deadline = threading.Timer(expires - time.time(), expired)
                deadline.daemon = True
                deadline.start()
            server = uvicorn.Server(config)
            if windows:
                asyncio.run(supervise(server, sock, root, windows=True))
            else:
                server.run(sockets=[sock])
            if not server.started:
                raise Refused("Server failed to start. Check database access and release.")
        finally:
            if deadline is not None:
                deadline.cancel()
            release_socket()
            for path in cleanup:
                path.unlink(missing_ok=True)
