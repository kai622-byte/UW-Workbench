"""Which function fills which slot.

Providers are plain Python functions registered under a name. Configuration
names one per slot:

    EXTRACTION_PROVIDER_SUBMISSION_DOCUMENTS=builtin | in-house
    EXTRACTION_PROVIDER_LOSS_RUNS=builtin | in-house

Switching a slot is a configuration change and nothing else.
"""

from __future__ import annotations

from app.config import get_settings
from app.enums import DocumentType, ExtractionSlot
from app.extraction import application_cells, placeholder
from app.extraction.builtin import loss_runs, submission_documents
from app.extraction.interface import Provider

BUILTIN = "builtin"
IN_HOUSE = "in-house"

PROVIDERS: dict[ExtractionSlot, dict[str, Provider]] = {
    ExtractionSlot.SUBMISSION_DOCUMENTS: {
        BUILTIN: submission_documents.extract,
        application_cells.NAME: application_cells.extract,
        IN_HOUSE: placeholder.extract_submission_document,
    },
    ExtractionSlot.LOSS_RUNS: {
        BUILTIN: loss_runs.extract,
        IN_HOUSE: placeholder.extract_loss_run,
    },
}

SLOT_FOR_TYPE: dict[DocumentType, ExtractionSlot] = {
    DocumentType.APPLICATION: ExtractionSlot.SUBMISSION_DOCUMENTS,
    DocumentType.STATEMENT_OF_VALUES: ExtractionSlot.SUBMISSION_DOCUMENTS,
    DocumentType.NAMED_INSURED_SCHEDULE: ExtractionSlot.SUBMISSION_DOCUMENTS,
    DocumentType.VEHICLE_SCHEDULE: ExtractionSlot.SUBMISSION_DOCUMENTS,
    DocumentType.LOSS_RUN: ExtractionSlot.LOSS_RUNS,
}


def configured_name(slot: ExtractionSlot) -> str:
    settings = get_settings()
    return {
        ExtractionSlot.SUBMISSION_DOCUMENTS: settings.extraction_provider_submission_documents,
        ExtractionSlot.LOSS_RUNS: settings.extraction_provider_loss_runs,
    }[slot]


def provider_named(slot: ExtractionSlot, name: str) -> Provider:
    try:
        return PROVIDERS[slot][name]
    except KeyError:
        known = ", ".join(sorted(PROVIDERS[slot]))
        raise LookupError(
            f"No extraction provider named {name!r} for {slot.value}; known: {known}"
        ) from None


def provider_for(slot: ExtractionSlot) -> tuple[str, Provider]:
    """The configured provider for `slot`: its registered name and the function."""
    name = configured_name(slot)
    return name, provider_named(slot, name)
