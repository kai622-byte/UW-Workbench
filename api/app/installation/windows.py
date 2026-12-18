"""One private Windows rehearsal. The native launcher owns the ACL, lock and process job."""

import asyncio
import logging
import os
import re
import secrets
import socket
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path

import psycopg
from psycopg import sql
from pydantic import PrivateAttr, ValidationError
from sqlalchemy import URL, create_engine, text
from sqlalchemy.pool import NullPool

from app.config import activate
from app.installation import stores
from app.installation.profile import Refused, WindowsProfile
from app.installation.service import serve
from app.installation.wizard import setup, write_private

RESTORE = "Installation incomplete or changed. Restore the entire state folder from one backup."


class Local(WindowsProfile):
    _port: int = PrivateAttr(default=0)

    def database(self, root: Path, *, migrate: bool = False) -> URL:
        role = "installer" if migrate else "workbench"
        password = (root / "database" / f"{role}.password").read_text(encoding="ascii")
        if not self._port or not re.fullmatch(r"[a-zA-Z0-9_-]{43,100}", password):
            raise Refused(RESTORE)
        return URL.create(
            "postgresql+psycopg",
            username=role,
            password=password,
            database="postgres",
            host="127.0.0.1",
            port=self._port,
            query={
                "connect_timeout": "5",
                "require_auth": "scram-sha-256",
                "sslmode": "disable",
                "gssencmode": "disable",
            },
        )

    def digest(self) -> str:
        return sha256(self.model_dump_json().encode()).hexdigest()


def check_state(root: Path, profile: Local) -> stores.Status:
    status = stores.Documents(root, profile, None).status()
    receipt = root / "applied.sha256"
    database = root / "database"
    if receipt.exists() and (receipt.read_text() != profile.digest() or status != "complete"):
        raise Refused(RESTORE)
    if not database.exists():
        if status != "empty" or receipt.exists():
            raise Refused(RESTORE)
    elif (database / "cluster.id").read_text() != str(profile.organisation):
        raise Refused(RESTORE)
    return status


def run(bin_dir: Path, program: str, *args: str) -> None:
    exe = bin_dir / (program + ".exe" if os.name == "nt" else program)
    try:
        subprocess.run(
            [exe, *args],
            cwd=bin_dir,
            timeout=120,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError):
        raise Refused(
            f"{program} failed. Check free disk space, the x64 Visual C++ runtime and folder "
            "access. Close other Workbench windows and retry. Keep the state folder."
        ) from None


def create(root: Path, profile: Local, bin_dir: Path) -> None:
    # initdb is not transactional. Never publish its directory or credentials separately.
    staging = root / ("initialising-" + secrets.token_hex(8))
    staging.mkdir(mode=0o700)
    for role in ("installer", "workbench"):
        write_private(staging / f"{role}.password", secrets.token_urlsafe(48))
    data = staging / "data"
    run(
        bin_dir,
        "initdb",
        "-D",
        str(data),
        "-U",
        "installer",
        "--pwfile",
        str(staging / "installer.password"),
        "--auth=scram-sha-256",
        "--encoding=UTF8",
        "--no-locale",
    )
    with (data / "postgresql.conf").open("a", encoding="ascii") as f:
        f.write("""
listen_addresses = '127.0.0.1'
unix_socket_directories = ''
log_statement = 'none'
log_min_error_statement = 'panic'
log_connections = off
""")
    (data / "pg_hba.conf").write_text(
        "host postgres installer,workbench 127.0.0.1/32 scram-sha-256\n", encoding="ascii"
    )
    write_private(staging / "cluster.id", str(profile.organisation))
    staging.rename(root / "database")


def bootstrap_database(root: Path, profile: Local) -> None:
    url = profile.database(root, migrate=True)
    with create_engine(url, poolclass=NullPool).begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
        if not conn.scalar(text("SELECT 1 FROM pg_roles WHERE rolname='workbench'")):
            driver = conn.connection.driver_connection
            if not isinstance(driver, psycopg.Connection):
                raise Refused("Use the packaged PostgreSQL driver.")
            verifier = driver.pgconn.encrypt_password(
                (root / "database" / "workbench.password").read_bytes(),
                b"workbench",
                b"scram-sha-256",
            )
            driver.execute(
                sql.SQL("CREATE ROLE workbench LOGIN PASSWORD {}").format(
                    sql.Literal(verifier.decode("ascii"))
                )
            )


@contextmanager
def running(root: Path, pg_root: Path, bin_dir: Path, profile: Local) -> Iterator[None]:
    status = check_state(root, profile)
    if not (root / "database").exists():
        create(pg_root, profile, bin_dir)
    data = pg_root / "database" / "data"
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        profile._port = probe.getsockname()[1]
    # A port collision must fail at start. Never reuse a process found via pg_ctl status.
    run(
        bin_dir,
        "pg_ctl",
        "-D",
        str(data),
        "-l",
        os.devnull,
        "-o",
        f"-p {profile._port}",
        "-w",
        "start",
    )
    try:
        if status == "empty":
            bootstrap_database(root, profile)
        activate(profile.resolve(root))
        docs = stores.Documents(root, profile, None)
        stores.initialise(root, profile, docs, apply=False)
        stores.initialise(root, profile, docs, apply=True)
        with stores.verified(root, profile, serving=True) as connection:
            stores.check_originals(connection, docs, profile, cleanup=True)
            connection.commit()
            receipt = root / "applied.sha256"
            if not receipt.exists():
                write_private(receipt, profile.digest())
            yield
    finally:
        run(bin_dir, "pg_ctl", "-D", str(data), "-m", "fast", "-w", "stop")


def launch(root: Path, pg_root: Path, bin_dir: Path) -> None:
    # These proofs expire with the process that issued them. The launcher holds the lock.
    for name in ("setup.code", "underwriter.code", "administrator.code", "setup.port", "app.port"):
        (root / name).unlink(missing_ok=True)
    path = root / "profile.json"
    if not path.exists():
        if any((root / item).exists() for item in ("database", "originals", "applied.sha256")):
            raise Refused(RESTORE)
        asyncio.run(setup(root, 0, windows=True))
    if (root / "stop").exists():
        return
    profile = Local.model_validate_json(path.read_bytes())
    if profile.model_fields_set != set(Local.model_fields):
        raise Refused(RESTORE)
    print("Checking the private database and original files...", flush=True)
    with running(root, pg_root, bin_dir, profile):
        serve(root, 0, windows=True)


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    try:
        # Do not create child processes until the supervisor has attached its job object.
        if sys.stdin.readline().strip() != "start":
            sys.exit(1)
        launch(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
    except Refused as exc:
        sys.exit(f"Workbench: {exc}")
    except (ValidationError, FileNotFoundError):
        sys.exit(f"Workbench: {RESTORE}")
    except Exception:
        sys.exit(
            "Workbench: Startup failed. Check the packaged runtime, permissions and paired backup. "
            "Keep the state folder. No driver diagnostics were printed."
        )
