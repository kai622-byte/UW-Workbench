"""Run alongside app_source, outside the workspace app."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "app_source" / "api"))
from app.assurance import authorize
from app.databricks.launch import configure, main
from app.installation.base import Refused
from maintenance_actions import Account, Hold, maintain


def run(args: list[str]) -> str:
    if len(args) != 1 or args[0] not in {
        "check",
        "install",
        "enrol",
        "revoke",
        "hold",
        "inventory",
        "reconcile",
    }:
        raise Refused("Choose a documented maintenance operation.")
    ws = configure(maintenance=True)
    raw = sys.stdin.read() if args[0] in ("enrol", "revoke", "hold") else ""
    ws.approval = authorize("operator-" + args[0], raw)
    person = Account.model_validate_json(raw) if args[0] in ("enrol", "revoke") else None
    hold = Hold.model_validate_json(raw) if args[0] == "hold" else None
    return maintain(ws, args[0], person, hold)


if __name__ == "__main__":
    main(run)
