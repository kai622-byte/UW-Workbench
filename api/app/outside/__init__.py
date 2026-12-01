"""Outside data sources behind one connector (contract section 4.2).

Each source is a module under this package with a `SOURCE` object; it is registered
here with one line, as "app.outside.<module>:SOURCE". At home every source is a
deterministic stand-in and every result it stores is marked synthetic.
"""

from __future__ import annotations

from importlib import import_module
from typing import Protocol

from sqlalchemy.orm import Session

from app.enums import OutsideSource
from app.models import OutsideDataResult, Submission, User

SOURCES: tuple[str, ...] = (
    "app.outside.workplace_safety:SOURCE",  # workplace safety inspections
    "app.outside.location_grades:SOURCE",  # hazard and crime grades
    "app.outside.sanctions:SOURCE",  # sanctions screening (OFAC's lists, or a synthetic stand-in)
)


class Source(Protocol):
    key: OutsideSource
    name: str  # the connector, as recorded on each result
    version: str
    synthetic: bool  # a stand-in for a real source: its results are labelled synthetic

    def fetch(self, db: Session, submission: Submission, user: User | None) -> OutsideDataResult:
        """Ask the source about the submission's insured and store what it answers,
        with its findings or grades."""
        ...


def sources() -> dict[OutsideSource, Source]:
    found: dict[OutsideSource, Source] = {}
    for target in SOURCES:
        module, _, name = target.partition(":")
        source: Source = getattr(import_module(module), name)
        found[source.key] = source
    return found
