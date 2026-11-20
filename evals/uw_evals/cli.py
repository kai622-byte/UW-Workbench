"""Command line: score extraction providers on the labelled test set.

    uv run uw-eval                              # the configured mode, both providers
    MODEL_MODE=replay uv run uw-eval            # recorded responses only (what CI runs)
    MODEL_MODE=record uv run uw-eval            # call the model, save every response

In replay mode a document with no recorded response is reported as not
measured, never guessed. The command exits 0 either way: it reports accuracy,
it does not gate on it. Targets are set after the first baseline.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from uw_evals import dataset, drafting, playbook, report


def main() -> None:
    parser = argparse.ArgumentParser(description="Per-field accuracy of extraction providers.")
    parser.add_argument("--count", type=int, default=24, help="submissions in the test set")
    parser.add_argument("--providers", default="builtin,in-house", help="comma-separated names")
    parser.add_argument("--out", type=Path, default=Path("evals/out"))
    parser.add_argument("--no-steps", action="store_true", help="skip the intake steps")
    args = parser.parse_args()

    test_set = dataset.build(count=args.count)
    result = report.build(
        test_set,
        [p.strip() for p in args.providers.split(",") if p.strip()],
        steps=not args.no_steps,
    )
    args.out.mkdir(parents=True, exist_ok=True)
    markdown = report.to_markdown(result)
    markdown += "\n" + drafting.to_markdown(drafting.build())
    markdown += "\n" + playbook.to_markdown(playbook.drafting_report(), playbook.spotting_report())
    (args.out / "report.md").write_text(markdown)
    (args.out / "report.json").write_text(report.to_json(result))
    print(markdown)
    print(f"Written to {args.out / 'report.md'} and {args.out / 'report.json'}")


if __name__ == "__main__":
    main()
