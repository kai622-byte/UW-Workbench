"""The labelled test set: synthetic documents with the right answer for every value.

Built from the generator with a fixed seed and date, with document layouts in
rotation so every layout is covered evenly. The bytes are the same on every
run, which is what lets recorded model responses be replayed in CI.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date
from functools import cached_property

from app.extraction.interface import PageText, StoredDocument
from app.intake import text
from uw_synth import Dataset, generate
from uw_synth.cli import sample_inbox
from uw_synth.documents import (
    RenderedDocument,
    RenderedEmail,
    cycled_variant,
    forward,
    render_documents,
    render_late_loss_run,
)
from uw_synth.models import Insured, Submission

SEED = 20261114
AS_OF = date(2026, 11, 16)
_NAMESPACE = uuid.UUID("2f1f4b0e-6c0a-4f58-9d0b-7a3d2a4c9b10")


@dataclass
class TestSet:
    dataset: Dataset
    documents: list[RenderedDocument]
    emails: list[RenderedEmail]


def build(count: int = 24, seed: int = SEED, as_of: date = AS_OF) -> TestSet:
    """`count` submissions, their documents (a statement of values only with property),
    plus a sample inbox of emails."""
    dataset = generate(seed=seed, as_of=as_of, count=count)
    documents = [
        document
        for index, submission in enumerate(dataset.submissions)
        for document in render_documents(dataset, submission, cycled_variant(index))
    ]
    emails = sample_inbox(dataset, max(0, count - 8))
    return TestSet(dataset, documents, emails)


def stored(document: RenderedDocument) -> StoredDocument:
    """A rendered document as a provider receives it from the workbench."""
    pages = text.extract_pages(document.filename, document.content_type, document.data)
    return StoredDocument(
        id=uuid.uuid5(_NAMESPACE, document.filename),
        filename=document.filename,
        content_type=document.content_type,
        sha256="",
        data=document.data,
        pages=[PageText(number=n, text=t) for n, t in enumerate(pages, start=1)],
    )


class SampleInbox:
    """Broker emails for submissions that are not in the seeded book (51 onwards), with
    the ground truth behind each. Tests upload these."""

    def __init__(self, as_of: date = AS_OF, seeded: int = 50, window: int = 40) -> None:
        # The same choice the sample inbox makes at start-up (`app.intake.startup`), and
        # one submission past the window, for the new-thread follow-up.
        self.dataset = generate(as_of=as_of, count=seeded + window + 1)
        self.emails = sample_inbox(self.dataset, seeded, seeded + window)
        self._extra_submission = self.dataset.submissions[seeded + window]

    def one(self, expected: str, submissions: int = 1) -> RenderedEmail:
        return next(
            e
            for e in self.emails
            if e.expected == expected and len(e.submission_references) == submissions
        )

    @property
    def standard(self) -> RenderedEmail:
        """A new submission with application, statement of values and loss run attached."""
        return next(
            e
            for e in self.emails
            if e.expected == "new_submission"
            and len(e.submission_references) == 1
            and len(e.documents) == 3
        )

    @property
    def late_pair(self) -> tuple[RenderedEmail, RenderedEmail]:
        follow_up = self.one("follow_up")
        first = next(
            e
            for e in self.emails
            if e.expected == "new_submission"
            and e.submission_references == follow_up.submission_references
        )
        return first, follow_up

    @cached_property
    def forwarded(self) -> dict[str, RenderedEmail]:
        """The standard email as someone forwarded it to the inbox, by style."""
        return {
            style: forward(self.standard, style) for style in ("outlook", "gmail", "attachment")
        }

    @cached_property
    def new_thread_pair(self) -> tuple[RenderedEmail, RenderedEmail]:
        """A submission without loss runs, then the loss runs in a new email, not a reply."""
        return render_late_loss_run(self.dataset, self._extra_submission, threaded=False)

    @property
    def extra(self) -> list[RenderedEmail]:
        """Emails tests use beyond the sample inbox; the stand-in model knows them too."""
        return [*self.forwarded.values(), *self.new_thread_pair]

    def truth(self, reference: str) -> tuple[Submission, Insured]:
        submission = next(s for s in self.dataset.submissions if s.reference == reference)
        insured = next(i for i in self.dataset.insureds if i.id == submission.insured_id)
        return submission, insured
