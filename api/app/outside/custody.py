"""Live proof of the current restore obligations, independent of the database and volume."""

import hashlib
import json
import os
import secrets
import time
from typing import Any

import httpx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from app.assurance import canonical
from app.databricks.workspace import Workspace
from app.installation.base import Refused

DENIED = "No current independent recovery proof. Keep the installation stopped."


def digest(value: object) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def ask(
    ws: Workspace, *, action: str = "read", entry: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Each challenge is answered only for a currently authorized, measured command."""
    t = ws.target
    authority = t.custody
    if not authority or not authority.deployment.int:
        raise Refused(DENIED)
    try:
        token = os.environ["WORKBENCH_CUSTODY_TOKEN"]
        key = bytes.fromhex(authority.key)
        owners = json.loads(os.environ["WORKBENCH_TRUST"])
        if not token.strip() or key in [bytes.fromhex(v) for v in owners.values()]:
            raise ValueError
        request = {
            "purpose": "uw-recovery-v1",
            "deployment": str(authority.deployment),
            "pair": digest(
                [
                    str(t.organisation),
                    t.workspace,
                    t.host,
                    t.app,
                    str(t.runtime),
                    str(t.migrator),
                    t.endpoint,
                    t.pg_host,
                    t.database,
                    t.volume,
                    str(t.volume_id),
                ]
            ),
            "principal": str(ws.principal),
            "approval": digest(ws.approval),
            "operation": ws.approval["scope"]["operation"],
            "nonce": secrets.token_hex(32),
            "action": action,
            "entry": entry,
        }
        start = time.monotonic()
        with httpx.Client(trust_env=False, follow_redirects=False, timeout=5) as client:
            response = client.post(
                f"https://{authority.host}/v1/current",
                headers={"Authorization": "Bearer " + token, "Cache-Control": "no-store"},
                json=request,
            )
            response.raise_for_status()
            reply: dict[str, Any] = response.json()
        signature = bytes.fromhex(reply.pop("signature"))
        Ed25519PublicKey.from_public_bytes(key).verify(signature, canonical(reply))
        if (
            reply["request"] != digest(request)
            or type(reply["issued"]) is not int
            or abs(time.time() - reply["issued"]) > 15
            or time.monotonic() - start > 10
            or ws.approval["expires"] <= time.time()
            or any(len(bytes.fromhex(reply[k])) != 32 for k in ("head", "state"))
        ):
            raise ValueError
        return reply
    except Exception:
        raise Refused(DENIED) from None
