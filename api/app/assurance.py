"""Detached approvals. Trust roots are supplied by an independent launch policy."""

import hashlib
import json
import os
import sys
import sysconfig
import time
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from app.installation.base import Refused


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(root: Path, *, app: bool = False) -> str:
    files = {}
    for base, directories, names in os.walk(root, onerror=_fail):
        folder = Path(base)
        if app and folder == root and ".venv" in directories:
            directories.remove(".venv")
        for name in directories + names:
            if (folder / name).is_symlink():
                raise Refused("Unexpected link in release.")
        for name in names:
            path = folder / name
            if not path.is_file():
                raise Refused("Unexpected release entry.")
            files[path.relative_to(root).as_posix()] = digest(path)
    if not files:
        raise Refused("Empty release.")
    return hashlib.sha256(canonical(files)).hexdigest()


def _fail(error: OSError) -> None:
    raise error


def measurement(root: Path, action: str, profile: str, person: str = "") -> dict[str, str]:
    values = {
        "source": inventory(root, app=True),
        "python": digest(Path(sys.executable)),
        "version": sys.version,
        "packages": inventory(Path(sysconfig.get_path("purelib"))),
        "platform": inventory(Path(sysconfig.get_path("platlib")))
        if sysconfig.get_path("platlib") != sysconfig.get_path("purelib")
        else "shared",
        "profile": hashlib.sha256(canonical(json.loads(profile))).hexdigest(),
        "operation": action,
        "account": hashlib.sha256(canonical(json.loads(person) if person else None)).hexdigest(),
    }
    for name in (
        ("brief.py", "lakeflow.py", "job.json")
        if action == "brief"
        else ("maintenance.py", "maintenance_actions.py")
        if action.startswith("operator-")
        else ()
    ):
        values[name] = digest(root.parent / name)
    return values


def verify(value: object, *, trust: str, approval: str) -> dict[str, Any]:
    """Require two named, different keys over the exact operation and an expiring receipt."""
    try:
        keys = json.loads(trust)
        record = json.loads(approval)
        signatures = record.pop("signatures")
        owners = record["owners"]
        if (
            type(owners) is not list
            or len(owners) != 2
            or len(set(owners)) != 2
            or not all(isinstance(name, str) and name.strip() for name in owners)
            or type(record["expires"]) is not int
            or record["expires"] <= time.time()
            or canonical(record["scope"]) != canonical(value)
            or record["purpose"] != "uw-workbench-v1"
        ):
            raise ValueError
        public = [bytes.fromhex(keys[name]) for name in owners]
        if public[0] == public[1]:
            raise ValueError
        for name, key in zip(owners, public, strict=True):
            Ed25519PublicKey.from_public_bytes(key).verify(
                bytes.fromhex(signatures[name]), canonical(record)
            )
        return dict(record)
    except Exception:
        raise Refused("Missing, expired or mismatched independent approvals.") from None


def log_approval(proof: dict[str, Any]) -> None:
    # A protected collector can correlate the digest to the detached record.
    receipt = hashlib.sha256(canonical(proof)).hexdigest()
    print(
        json.dumps({"event": "approval_verified", "receipt": receipt}), file=sys.stderr, flush=True
    )


def authorize(action: str, person: str = "") -> dict[str, Any]:
    root = Path(__file__).resolve().parents[2]
    value = measurement(root, action, os.environ["UW_PROFILE"], person)
    proof = verify(
        value,
        trust=os.environ.get("WORKBENCH_TRUST", ""),
        approval=os.environ.get("WORKBENCH_APPROVAL", ""),
    )
    log_approval(proof)
    return proof
