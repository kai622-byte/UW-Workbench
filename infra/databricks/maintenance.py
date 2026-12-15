"""Run alongside app_source, outside the workspace app."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "app_source" / "api"))
from app.databricks.launch import configure, main
from app.installation.base import Refused
from maintenance_actions import Account, maintain


def run(args: list[str]) -> str:
    if args not in (["check"], ["install"], ["enrol"], ["revoke"]):
        raise Refused("Choose check, install, enrol or revoke.")
    ws = configure(maintenance=True)
    person = (
        Account.model_validate_json(sys.stdin.read()) if args[0] in ("enrol", "revoke") else None
    )
    return maintain(ws, args[0], person)


if __name__ == "__main__":
    main(run)
