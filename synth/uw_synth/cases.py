"""The demonstration cases that name real businesses (plan section 14, point 27).

`inputs/real-business-cases.json` holds a few simulated submissions for real businesses,
so a web search has something true to find. Their facts are finished and are not changed
here: this module only reads them and renders them, for a person to upload on the Intake
page. They never join `generate()`'s book, the seeded book, the sample inbox or the
central mailbox.

Every document rendered from them carries `NOTICE` on every page, and every one is a PDF:
a workbook has no place a reader is sure to see a notice.
"""

from __future__ import annotations

import argparse
import json
from datetime import date
from functools import cache
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from uw_synth.documents import RenderedEmail, Variant, render_email
from uw_synth.generator import GENERATOR_VERSION
from uw_synth.models import Broker, Dataset, Insured, Submission

CASES_FILE = Path(__file__).parent / "inputs" / "real-business-cases.json"

NOTICE = (
    "Simulated for demonstration. The business named is real; every figure, policy, "
    "vehicle identification number and loss is invented."
)

# PDFs only. The two cases take the two application styles and the two PDF loss runs
# between them, so each layout is seen with five lines of business.
CASE_VARIANTS: tuple[Variant, ...] = (
    Variant(
        application="plain",
        statement_of_values="pdf",
        loss_run="pdf_table",
        named_insured_schedule="pdf",
        vehicle_schedule="pdf",
    ),
    Variant(
        application="boxed",
        statement_of_values="pdf",
        loss_run="pdf_detail",
        named_insured_schedule="pdf",
        vehicle_schedule="pdf",
    ),
)


class _Entry(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    case: str  # the submission's reference


class Source(_Entry):
    """A real fact and the public page it was read from."""

    fact: str
    url: str
    read_on: date


class Invented(_Entry):
    """Something about the case that is invented, said in words."""

    what: str


class Planted(_Entry):
    """Where the simulated application leaves out or understates what the business
    publishes about itself: what the agent should find."""

    application_says: str
    public_source_says: str
    url: str
    why_it_matters: str


class RealBusinessCases(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    note: str
    as_of: date
    brokers: list[Broker]
    insureds: list[Insured]
    submissions: list[Submission]
    sources: list[Source]
    invented: list[Invented]
    planted: list[Planted]

    def dataset(self) -> Dataset:
        """Just these brokers, insureds and submissions, for the renderers."""
        return Dataset(
            generator_version=GENERATOR_VERSION,
            seed=0,
            as_of=self.as_of,
            brokers=self.brokers,
            insureds=self.insureds,
            submissions=self.submissions,
        )


@cache
def load_cases(path: Path = CASES_FILE) -> RealBusinessCases:
    return RealBusinessCases.model_validate_json(path.read_bytes())


def render_cases(cases: RealBusinessCases | None = None) -> list[RenderedEmail]:
    """Each case's email, its documents inside, every page carrying `NOTICE`, and the
    header that marks the submission it opens as simulated (depth contract A20)."""
    cases = cases or load_cases()
    dataset = cases.dataset()
    return [
        render_email(
            dataset,
            submission,
            CASE_VARIANTS[index % len(CASE_VARIANTS)],
            notice=NOTICE,
            simulated=True,
        )
        for index, submission in enumerate(cases.submissions)
    ]


def answer_key(cases: RealBusinessCases, emails: list[RenderedEmail]) -> list[dict[str, Any]]:
    """The shape `uw-synth-docs` writes, with each case's planted and sources entries."""
    key = []
    for email in emails:
        (reference,) = email.submission_references
        key.append(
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
                "planted": [
                    p.model_dump(mode="json", exclude={"case"})
                    for p in cases.planted
                    if p.case == reference
                ],
                "sources": [
                    s.model_dump(mode="json", exclude={"case"})
                    for s in cases.sources
                    if s.case == reference
                ],
            }
        )
    return key


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Render the demonstration cases that name real businesses as broker "
        "emails, every document marked simulated, ready to upload to intake."
    )
    parser.add_argument("--out", type=Path, default=Path("synth/out/real-businesses"))
    args = parser.parse_args()

    cases = load_cases()
    emails = render_cases(cases)
    args.out.mkdir(parents=True, exist_ok=True)
    for email in emails:
        (args.out / email.filename).write_bytes(email.data)
    (args.out / "answer_key.json").write_text(
        json.dumps(answer_key(cases, emails), indent=2) + "\n"
    )
    print(f"Wrote {len(emails)} emails and answer_key.json to {args.out}")


if __name__ == "__main__":
    main()
