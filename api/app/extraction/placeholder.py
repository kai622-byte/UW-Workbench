"""Holds the place of the organisation's own, separately built extraction capability.

That capability does not exist yet. When it does, each function below either
imports it or wraps a call to it, mapping its output to `ExtractionResult`.
Until then they return no values: selecting "in-house" for a slot runs the
whole path (run record, checks, review) and shows that nothing was read.
"""

from __future__ import annotations

from app.enums import DocumentType
from app.extraction.interface import ExtractionResult, StoredDocument

NAME = "in-house"
VERSION = "placeholder"


def extract_submission_document(document: StoredDocument, kind: DocumentType) -> ExtractionResult:
    return ExtractionResult(provider=NAME, version=VERSION, values=[])


def extract_loss_run(document: StoredDocument, kind: DocumentType) -> ExtractionResult:
    return ExtractionResult(provider=NAME, version=VERSION, values=[])
