"""Command line: write the ground-truth dataset as JSON, or render broker emails."""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from uw_synth.documents import (
    RenderedEmail,
    render_combined,
    render_email,
    render_late_loss_run,
    render_unrelated,
)
from uw_synth.generator import generate
from uw_synth.models import Dataset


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


SAMPLE_SIZE = 8


def sample_inbox(
    dataset: Dataset, start: int, end: int | None = None, size: int = SAMPLE_SIZE
) -> list[RenderedEmail]:
    """Broker emails for `size` submissions from `start` on: mostly complete packages, plus
    one with late loss runs, one carrying two submissions and one that is not a submission.

    By email come only lines the built-in reader reads: general liability, excess and
    property; commercial auto and workers compensation arrive as outside deliveries. Of
    those, the sample takes the first three with property (full packages) and fills up
    with the first of the rest, in the book's order."""
    readable = {"general_liability", "excess", "property"}
    eligible = [s for s in dataset.submissions[start:end] if set(s.lines) <= readable]
    with_property = [s for s in eligible if "property" in s.lines][:3]
    others = [s for s in eligible if s not in with_property][: max(0, size - len(with_property))]
    chosen = {s.id for s in [*with_property, *others]}
    fresh = [s for s in eligible if s.id in chosen]
    emails: list[RenderedEmail] = []
    # Two from the same broker travel in one email, if there are two.
    pair = next(
        (
            (a, b)
            for i, a in enumerate(fresh)
            for b in fresh[i + 1 :]
            if a.producer_id == b.producer_id or a.broker_id == b.broker_id
        ),
        None,
    )
    if pair and len(fresh) >= 4:
        emails.append(render_combined(dataset, *pair))
        fresh = [s for s in fresh if s not in pair]
    if len(fresh) >= 2:
        # The loss runs that come later belong to a full package: property, with claims.
        full = [s for s in fresh if "property" in s.lines and s.losses]
        late = full[-1] if full else fresh[-1]
        fresh.remove(late)
        emails.extend(render_late_loss_run(dataset, late))
    emails.extend(render_email(dataset, submission) for submission in fresh)
    emails.append(render_unrelated(dataset))
    return emails


def docs_main() -> None:
    parser = argparse.ArgumentParser(
        description="Render broker emails with attached documents for submissions that are "
        "not in the seeded book, ready to upload to intake."
    )
    parser.add_argument("--seed", type=int, default=20261114)
    parser.add_argument("--as-of", type=date.fromisoformat, default=None, help="YYYY-MM-DD")
    parser.add_argument("--skip", type=int, default=50, help="submissions already seeded")
    parser.add_argument("--count", type=int, default=8, help="submissions to render")
    parser.add_argument("--out", type=Path, default=Path("synth/out/inbox"))
    args = parser.parse_args()

    dataset = generate(seed=args.seed, as_of=args.as_of, count=args.skip + args.count)
    emails = sample_inbox(dataset, args.skip)
    args.out.mkdir(parents=True, exist_ok=True)
    answer_key = []
    for email in emails:
        (args.out / email.filename).write_bytes(email.data)
        answer_key.append(
            {
                "email": email.filename,
                "expected": email.expected,
                "submissions": email.submission_references,
                "documents": [
                    {
                        "filename": d.filename,
                        "kind": d.kind,
                        "layout": d.layout,
                        "submission": d.submission_reference,
                        "labels": [label.model_dump() for label in d.labels],
                    }
                    for d in email.documents
                ],
            }
        )
    (args.out / "answer_key.json").write_text(json.dumps(answer_key, indent=2) + "\n")
    print(f"Wrote {len(emails)} emails and answer_key.json to {args.out}")
