"""Run from a separate trusted checkout and interpreter, before executing a kit."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "api"))
from app.assurance import digest, inventory, measurement, verify


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--action")
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--account", type=Path)
    parser.add_argument("--trust", type=Path)
    parser.add_argument("--approval", type=Path)
    parser.add_argument("--measure", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    if args.archive:
        value = {"archive": digest(args.archive), "expanded": inventory(root)}
    elif args.action and args.profile:
        value = measurement(
            root,
            args.action,
            args.profile.read_text(),
            args.account.read_text() if args.account else "",
        )
    else:
        parser.error("Provide an archive or launch action and profile")
    if args.measure:
        print(json.dumps(value, sort_keys=True))
        return
    if not args.trust or not args.approval:
        parser.error("Detached trust and approvals required")
    receipt = verify(value, trust=args.trust.read_text(), approval=args.approval.read_text())
    print("Verified", hashlib.sha256(args.approval.read_bytes()).hexdigest(), receipt["expires"])


if __name__ == "__main__":
    main()
