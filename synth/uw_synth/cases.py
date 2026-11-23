"""The demonstration cases: those that name real businesses (plan section 14, point 27), and
the four casualty cases the underwriter agent is shown on (point 25).

`inputs/real-business-cases.json` holds a few simulated submissions for real businesses,
so a web search has something true to find. Their facts are finished and are not changed
here: this module only reads them and renders them, for a person to upload on the Intake
page. They never join `generate()`'s book, the seeded book, the sample inbox or the
central mailbox.

Every document rendered from them carries `NOTICE` on every page, and every one is a PDF:
a workbook has no place a reader is sure to see a notice.

`inputs/agent-cases.json` holds the owner's casualty pack's four test cases, recoded to the
synthetic world (depth contract section 17, "The synthetic world"): invented businesses, each
with the findings a run should lead to (`expected`), every answer-key item not kept (`struck`)
and the invented public record a replayed run is given as what a search returned. They are
rendered the same way, with `AGENT_NOTICE`, and are never reported as accuracy.
"""

from __future__ import annotations

import argparse
import json
from datetime import date
from functools import cache
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from uw_synth.documents import RenderedEmail, Variant, render_email
from uw_synth.generator import GENERATOR_VERSION
from uw_synth.models import Broker, Dataset, Insured, Line, Submission

CASES_FILE = Path(__file__).parent / "inputs" / "real-business-cases.json"
AGENT_CASES_FILE = Path(__file__).parent / "inputs" / "agent-cases.json"

NOTICE = (
    "Simulated for demonstration. The business named is real; every figure, policy, "
    "vehicle identification number and loss is invented."
)
AGENT_NOTICE = "Simulated for demonstration. The business and every figure are invented."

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


# The four casualty cases take both application styles and the detailed loss run, whose
# line for a claim's description is wide enough for the cases' descriptions (the table's is
# not): each claim says where it happened and, on workers compensation, its type.
AGENT_CASE_VARIANTS: tuple[Variant, ...] = tuple(
    variant.model_copy(update={"loss_run": "pdf_detail"}) for variant in CASE_VARIANTS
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


class _Book(BaseModel):
    """Brokers, insureds and submissions: what the renderers need."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    note: str
    as_of: date
    brokers: list[Broker]
    insureds: list[Insured]
    submissions: list[Submission]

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


class RealBusinessCases(_Book):
    sources: list[Source]
    invented: list[Invented]
    planted: list[Planted]


# -- the four casualty cases ------------------------------------------------------------------

DocumentKind = Literal[
    "email", "application", "named_insured_schedule", "vehicle_schedule", "loss_run"
]
FindingKind = Literal["disagreement", "term_change", "left_out", "outside_discrepancy", "other"]


class Side(BaseModel):
    """One side of an expected finding: the exact words on a rendered page of one of the
    submission's documents (the broker's email among them), or in an entry of
    `public_record`, named by its address."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    label: str
    document: DocumentKind | None = None
    public_record: str | None = Field(default=None, min_length=1)
    words: str = Field(min_length=1)

    @model_validator(mode="after")
    def _one_source(self) -> Side:
        if (self.document is None) == (self.public_record is None):
            raise ValueError("a side names a document or a public record, not both or neither")
        if not self.words.strip():
            raise ValueError("a side's words are blank: they would be found on any page")
        return self


class Expected(_Entry):
    """A finding a run on the case should lead to. "documents": both sides are on the
    submission's own pages, and a live run is expected to find it. "public_record": a side is
    in `public_record`, played only by the stand-in in tests; on a live run the expected
    result is "nothing found for this insured"."""

    items: list[int] = Field(min_length=1)  # the answer key's items it keeps
    group: Literal["documents", "public_record"]
    kind: FindingKind
    line: Line | None
    field: str | None
    sides: list[Side] = Field(min_length=2)
    statement: str

    @model_validator(mode="after")
    def _group_matches_sides(self) -> Expected:
        public = any(side.public_record is not None for side in self.sides)
        if public != (self.group == "public_record"):
            raise ValueError(f"{self.case}: group {self.group} does not match its sides")
        # An outside finding is set against the submission only as an outside
        # discrepancy (depth contract A14).
        if public and self.kind != "outside_discrepancy":
            raise ValueError(
                f"{self.case}: a finding from the public record is an outside_discrepancy"
            )
        return self


class Struck(_Entry):
    """An item of the answer key, or the part of one, that is not kept, and why."""

    item: int
    what: str
    reason: str


class PublicRecord(_Entry):
    """Invented text standing for what a search would return about the case's insured."""

    address: str
    title: str
    text: str


class AgentCases(_Book):
    expected: list[Expected]
    struck: list[Struck]
    public_record: list[PublicRecord]
    invented: list[Invented]


@cache
def load_cases(path: Path = CASES_FILE) -> RealBusinessCases:
    return RealBusinessCases.model_validate_json(path.read_bytes())


@cache
def load_agent_cases(path: Path = AGENT_CASES_FILE) -> AgentCases:
    return AgentCases.model_validate_json(path.read_bytes())


def _render(
    book: _Book, notice: str, variants: tuple[Variant, ...] = CASE_VARIANTS
) -> list[RenderedEmail]:
    dataset = book.dataset()
    return [
        render_email(
            dataset,
            submission,
            variants[index % len(variants)],
            notice=notice,
            simulated=True,
        )
        for index, submission in enumerate(book.submissions)
    ]


def render_cases(cases: RealBusinessCases | None = None) -> list[RenderedEmail]:
    """Each case's email, its documents inside, every page carrying `NOTICE`, and the
    header that marks the submission it opens as simulated (depth contract A20)."""
    return _render(cases or load_cases(), NOTICE)


def render_agent_cases(cases: AgentCases | None = None) -> list[RenderedEmail]:
    """The four casualty cases as broker emails, every page of every document carrying
    `AGENT_NOTICE`, each email the header of A20."""
    return _render(cases or load_agent_cases(), AGENT_NOTICE, AGENT_CASE_VARIANTS)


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
        description="Render the demonstration cases as broker emails, every document marked "
        "simulated, ready to upload to intake: those that name real businesses, or with "
        "--agent-cases the four casualty cases for the underwriter agent."
    )
    parser.add_argument("--agent-cases", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    if args.agent_cases:
        out = args.out or Path("synth/out/agent-cases")
        out.mkdir(parents=True, exist_ok=True)
        # A case edited since the last render would otherwise leave its old email beside the
        # new one, for a person to upload by mistake.
        for stale in out.glob("*.eml"):
            stale.unlink()
        rendered = render_agent_cases()
        for email in rendered:
            (out / email.filename).write_bytes(email.data)
        print(f"Wrote {len(rendered)} emails to {out}")
        return

    args.out = args.out or Path("synth/out/real-businesses")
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
