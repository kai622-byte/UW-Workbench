"""Command line.

python -m tools.depgraph                       print the report
python -m tools.depgraph --html .local/depgraph.html
python -m tools.depgraph --json graph.json
python -m tools.depgraph --check               exit 1 on cycles or rule violations
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from tools.depgraph.analyze import analyze, format_text
from tools.depgraph.render import render_html


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m tools.depgraph", description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="repository root")
    parser.add_argument("--html", type=Path, help="write an interactive page here")
    parser.add_argument("--json", type=Path, help="write the graph as JSON here")
    parser.add_argument("--check", action="store_true", help="exit 1 on cycles or violations")
    args = parser.parse_args()

    report = analyze(args.root.resolve())
    data = report.to_dict()
    if args.html:
        args.html.parent.mkdir(parents=True, exist_ok=True)
        args.html.write_text(render_html(data), encoding="utf-8")
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(format_text(report))
    if args.html:
        print(f"\nWrote {args.html}")
    if args.check and not report.ok:
        print("\nFAILED: fix the cycles and rule violations above.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
