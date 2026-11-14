"""Command line: write the ground-truth dataset as JSON."""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

from uw_synth.generator import generate


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic submissions as JSON.")
    parser.add_argument("--seed", type=int, default=20261114)
    parser.add_argument("--count", type=int, default=50)
    parser.add_argument("--as-of", type=date.fromisoformat, default=None, help="YYYY-MM-DD")
    parser.add_argument("--out", type=Path, default=Path("synth/out/ground_truth.json"))
    args = parser.parse_args()

    dataset = generate(seed=args.seed, as_of=args.as_of, count=args.count)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(dataset.model_dump_json(indent=2) + "\n")
    print(f"Wrote {len(dataset.submissions)} submissions to {args.out}")


if __name__ == "__main__":
    main()
