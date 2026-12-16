"""Operate a single installation using a private state directory."""

import argparse
import asyncio
import fcntl
import json
import logging
import os
import signal
import sys
from hashlib import sha256
from pathlib import Path

from pydantic import ValidationError

from app import storage
from app.config import ROOT, activate
from app.installation import cluster, stores
from app.installation.profile import Profile, Refused, private, validate
from app.installation.service import serve
from app.installation.wizard import setup, write_private


def load(root: Path) -> Profile:
    path = root / "profile.json"
    private(path)
    try:
        profile = Profile.model_validate_json(path.read_bytes())
        if profile.model_fields_set != set(Profile.model_fields):
            raise Refused("Incomplete profile. Restore the saved profile.json.")
    except ValidationError:
        raise Refused("Invalid profile. Check the release and restore profile.json.") from None
    return profile


def operate(root: Path, command: str, port: int) -> None:
    if command == "setup":
        asyncio.run(setup(root, port))
        return
    profile = load(root)
    if command == "summary":
        print(json.dumps(profile.summary(root), indent=2, ensure_ascii=False))
        return
    if command == "stop":
        if profile.customer:
            raise Refused(
                "Stop the foreground service through its supervisor. IT manages the stores."
            )
        cluster.stop(root, profile)
        print("Rehearsal database stopped.")
        return
    if command == "tick" and not profile.tick:
        raise Refused("Daily brief scheduling is off.")
    validate(profile, root)
    if command in ("preflight", "install"):
        profile.database(root, migrate=True)
    person = root / "person.json"
    account = ""
    if command in ("enrol", "revoke"):
        if not profile.customer:
            raise Refused("Account changes require a customer profile.")
        private(person)
        account = person.read_text()
    proof = {}
    if profile.customer:
        from app.assurance import log_approval, measurement, verify

        value = measurement(ROOT, command, profile.model_dump_json(), account)
        proof = verify(
            value,
            trust=os.environ.get("WORKBENCH_TRUST", ""),
            approval=os.environ.get("WORKBENCH_APPROVAL", ""),
        )
        log_approval(proof)
        if profile.ai and proof.get("processing") != "restricted-files-v1":
            raise Refused("A signed processing approval is required.")
    activate(profile.resolve(root))
    docs = stores.Documents(root, profile, storage.get_container())
    receipt = root / "applied.sha256"
    digest = sha256(profile.model_dump_json().encode()).hexdigest()
    if receipt.exists():
        private(receipt)
        if receipt.read_text() != digest:
            raise Refused("Profile changed since install. Restore the approved configuration.")
        if command in ("preflight", "install") and docs.status() != "complete":
            raise Refused("Missing source markers. Restore the installation from a paired backup.")
    elif command not in ("preflight", "install"):
        raise Refused("Run install before starting this release.")
    if not profile.customer:
        cluster.prerequisites(root)
        status = docs.status()
        new = not (root / "database").exists()
        if new:
            if status != "empty" or (root / "cluster.id").exists() or receipt.exists():
                raise Refused("Missing rehearsal cluster. Restore the paired backup.")
            if command == "preflight":
                print("Ready for local creation. Live checks run during install.")
                return
        cluster.start(root, profile, create=command == "install" and status == "empty")
    if command in ("preflight", "install"):
        message = stores.initialise(root, profile, docs, apply=command == "install")
        if command == "preflight":
            print(message)
            return
    exclusive = command in ("serve", "cleanup") or (command == "verify" and bool(profile.customer))
    with stores.verified(root, profile, serving=exclusive) as sql:
        if command in ("serve", "verify", "cleanup"):
            snapshot = stores.check_originals(sql, docs, profile, cleanup=command != "verify")
            sql.commit()
            if command == "cleanup":
                print("No pending removals.")
                return
            if command == "verify":
                print("Verified snapshot", snapshot)
            elif profile.customer and proof.get("snapshot") != snapshot:
                raise Refused("The approved snapshot does not match. Reconcile the stopped pair.")
        if command == "install":
            if not receipt.exists():
                write_private(receipt, digest)
            print("Installed. Records, schema, account and source store checks passed.")
        elif command == "verify":
            print("Verified records and source store. No provider or gateway calls made.")
        elif command in ("enrol", "revoke"):
            from sqlalchemy import create_engine, text
            from sqlalchemy.orm import Session

            try:
                mapping = stores.Mapping.model_validate_json(account)
            except ValidationError:
                raise Refused("Check object_id, email and role in person.json.") from None
            with create_engine(profile.database(root, migrate=True)).begin() as sql:
                if not sql.scalar(text("SELECT pg_try_advisory_xact_lock(582916345825::bigint)")):
                    raise Refused("Stop the service before changing accounts.")
                stores.check_database(sql, profile, migrate=True)
                with Session(sql) as db:
                    if command == "revoke":
                        stores.revoke(db, profile, mapping)
                    else:
                        stores.enrol(db, profile, mapping)
                    db.commit()
            print("Account change recorded. Remove person.json from the state directory.")
        elif command == "serve":
            serve(root, port, expires=proof.get("expires"))
        elif command == "tick":
            from app.tick.__main__ import main as tick

            sys.argv = ["tick", "--if-due"]
            tick()
            print("Checked the brief schedule.")


def main() -> None:
    os.umask(0o077)
    # Uvicorn re-raises the stop signal after draining. Unwind the socket and code cleanup.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    logging.disable(logging.CRITICAL)
    parser = argparse.ArgumentParser(prog="./workbench", description=__doc__)
    parser.add_argument("state", type=Path)
    parser.add_argument(
        "command",
        choices=[
            "setup",
            "summary",
            "preflight",
            "install",
            "verify",
            "serve",
            "tick",
            "stop",
            "enrol",
            "revoke",
            "cleanup",
        ],
    )
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args()
    if not 0 <= args.port <= 65535 or (args.port and args.command not in {"setup", "serve"}):
        raise Refused("Use --port with setup or local serve only.")
    if not args.state.is_absolute() or args.state.is_symlink() or os.getuid() == 0:
        raise Refused("Use a dedicated non-root account and absolute private directory.")
    root = args.state.resolve()
    if root.is_relative_to(ROOT) or ROOT.is_relative_to(root):
        raise Refused("Keep installation state separate from the extracted release.")
    if args.command == "setup":
        root.mkdir(mode=0o700, exist_ok=True)
    private(root)
    if args.command in ("summary", "verify", "tick"):
        operate(root, args.command, args.port)
        return
    with (root / ".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Refused(
                "Installation busy. Stop the active service before maintenance."
            ) from None
        operate(root, args.command, args.port)


if __name__ == "__main__":
    try:
        main()
    except Refused as exc:
        sys.exit(str(exc))
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception:
        sys.exit(
            "Operation failed. Check file permissions, port, PostgreSQL and Blob access. "
            "Keep both stores. No driver diagnostics were printed."
        )
