"""A private, socket-only cluster for a synthetic rehearsal."""

import os
import re
import shutil
import subprocess
from pathlib import Path

from sqlalchemy import create_engine, text

from app.installation.profile import Profile, Refused, private
from app.installation.wizard import write_private


def check_identity(root: Path, profile: Profile) -> None:
    path = root / "cluster.id"
    if path.is_symlink() or not path.is_file() or path.read_text() != str(profile.organisation):
        raise Refused("This cluster belongs to another installation or is incomplete.")
    private(root / "database")


def run(*args: str, allow_stopped: bool = False) -> str:
    result = subprocess.run(args, capture_output=True, text=True, timeout=120)
    if allow_stopped and result.returncode == 3:
        return ""
    if result.returncode:
        raise Refused(
            f"{args[0]} failed. Check version, disk space and permissions. Keep the data."
        )
    return result.stdout.strip()


def prerequisites(root: Path) -> None:
    if os.getuid() == 0:
        raise Refused("Use a dedicated non-root account.")
    if not re.fullmatch(r"[/a-zA-Z0-9._-]+", str(root)) or len(str(root)) > 80:
        raise Refused("Use a short, absolute state path with no spaces (80 characters at most).")
    for program in ("initdb", "pg_ctl", "postgres", "pg_config"):
        if not shutil.which(program):
            raise Refused(f"Add PostgreSQL's bin directory to PATH. Missing {program}.")
    share = Path(run("pg_config", "--sharedir"))
    if not (share / "extension" / "postgis.control").is_file():
        raise Refused("Install PostGIS in this PostgreSQL installation.")
    version = re.search(r"\b(\d+)\.", run("postgres", "--version"))
    if not version or int(version[1]) < 16:
        raise Refused("Use PostgreSQL 16 or newer.")


def running(root: Path) -> bool:
    return bool(run("pg_ctl", "-D", str(root / "database"), "status", allow_stopped=True))


def start(root: Path, profile: Profile, *, create: bool) -> None:
    data = root / "database"
    if not data.exists() and create:
        if (root / "cluster.id").exists() or data.is_symlink():
            raise Refused("Missing or redirected database. Restore the complete installation.")
        run(
            "initdb",
            "-D",
            str(data),
            "-U",
            "installer",
            "--auth-local=trust",
            "--auth-host=reject",
            "--encoding=UTF8",
            "--no-locale",
        )
        with (data / "postgresql.conf").open("a") as f:
            f.write(f"""
listen_addresses = ''
unix_socket_directories = '{root}'
unix_socket_permissions = 0700
log_statement = 'none'
log_min_error_statement = 'panic'
""")
        write_private(root / "cluster.id", str(profile.organisation))
    check_identity(root, profile)
    if not running(root):
        run("pg_ctl", "-D", str(data), "-l", os.devnull, "-w", "start")
    if create:
        with create_engine(profile.database(root, migrate=True)).begin() as sql:
            sql.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
            if not sql.scalar(text("SELECT 1 FROM pg_roles WHERE rolname='workbench'")):
                sql.execute(text("CREATE ROLE workbench LOGIN"))


def stop(root: Path, profile: Profile) -> None:
    check_identity(root, profile)
    if running(root):
        run("pg_ctl", "-D", str(root / "database"), "-m", "fast", "-w", "stop")
