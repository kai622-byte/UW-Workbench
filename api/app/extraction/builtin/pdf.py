"""PDF extraction: the whole document goes to the model; evidence comes back with each value."""

from __future__ import annotations

from app import llm
from app.enums import DocumentType
from app.extraction.builtin import prompts
from app.extraction.interface import ExtractedValue, ProviderUnavailable, StoredDocument

TASKS = {
    DocumentType.APPLICATION: "extract.application",
    DocumentType.STATEMENT_OF_VALUES: "extract.statement_of_values",
    DocumentType.LOSS_RUN: "extract.loss_run",
    DocumentType.NAMED_INSURED_SCHEDULE: "extract.named_insured_schedule",
    DocumentType.VEHICLE_SCHEDULE: "extract.vehicle_schedule",
}


def extract_pdf(document: StoredDocument, kind: DocumentType) -> list[ExtractedValue]:
    try:
        reply = llm.get_client().structured(
            task=TASKS[kind],
            prompt_version=prompts.PDF_PROMPT_VERSIONS[kind],
            system=prompts.pdf_system(kind),
            parts=[
                llm.Part.of_pdf(document.data),
                llm.Part.of_text(f"File name: {document.filename}. Extract the listed fields."),
            ],
            schema=prompts.VALUES_SCHEMA,
            # A long loss run is several hundred values, each with its quote.
            max_tokens=64000,
        )
    except llm.ModelUnavailable as exc:
        raise ProviderUnavailable(str(exc)) from exc
    values = []
    for item in reply.data.get("values", []):
        confidence = item.get("confidence")
        values.append(
            ExtractedValue(
                field=str(item.get("field", "")),
                value=item.get("value"),
                page=item.get("page"),
                quote=item.get("quote") or None,
                confidence=min(1.0, max(0.0, float(confidence)))
                if confidence is not None
                else None,
            )
        )
    return values
