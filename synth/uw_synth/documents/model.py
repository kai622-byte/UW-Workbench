"""What a rendered package is made of, and the answer key that goes with it.

Every value printed in a document is recorded as a `Label`: the field it fills
in the workbench schema, the correct value, and where it was printed. The
labels are the test set extraction is scored against.

Field paths (the contract with the workbench's extraction schema):

    insured.legal_name | dba | tax_id | industry_code | industry_description |
            year_established | annual_revenue | annual_payroll | employees |
            street | city | state | postal_code
    submission.lines | effective_date | expiration_date | prior_carrier
    coverage.property.deductible | valuation
    coverage.general_liability.each_occurrence | general_aggregate |
            products_aggregate | deductible
    locations[i].number | street | city | state | postal_code
    coverage.excess.governing_state | limit | attachment_point
    exposures[i].line | class_code | class_description | state | measure | unit_label |
            amount
    exposure_periods[i].line | measure | period_start | period_end | amount | kind
    underlying[i].line | description | carrier | period_start | period_end | limit_each |
            limit_aggregate | premium
    named_insureds[i].name | relation | operations | state | tax_id
    broker.office | retailer
    sov.insured_name | total_insured_value
    buildings[i].location_number | building_number | street | city | state |
            postal_code | occupancy | construction_type | year_built | stories |
            square_feet | protection_class | sprinklered | building_value |
            contents_value | business_income_value | roof_year
    loss_run.carrier | insured_name | valuation_date | claim_count |
            total_paid | total_reserved | total_incurred
    claims[i].claim_number | policy_period_start | policy_period_end |
            date_of_loss | date_reported | line | status | paid | reserved |
            description
    loss_periods[i].line | period_start | period_end | valuation_date
    vehicle_list[i].vin | model_year | make | model | vehicle_type | truck_size | unit

A value the ground truth does not have (an amount left blank) is printed blank and has no
label. Values are JSON: money and other numbers as plain decimal strings or integers,
dates as ISO strings, vocabularies as the workbench's own keys.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

DocumentKind = Literal[
    "application",
    "statement_of_values",
    "loss_run",
    "named_insured_schedule",
    "vehicle_schedule",
    "broker_of_record_letter",  # generator 0.6.1: recorded by a person, never read
    "other",
]
ApplicationStyle = Literal["plain", "boxed"]
SovFormat = Literal["pdf", "xlsx_simple", "xlsx_titled"]
LossRunLayout = Literal["pdf_table", "pdf_detail", "xlsx_flat", "xlsx_block"]
# The two schedules of generator 0.6.0: a PDF or a spreadsheet.
ScheduleFormat = Literal["pdf", "xlsx"]

APPLICATION_STYLES: tuple[ApplicationStyle, ...] = ("plain", "boxed")
SOV_FORMATS: tuple[SovFormat, ...] = ("pdf", "xlsx_simple", "xlsx_titled")
LOSS_RUN_LAYOUTS: tuple[LossRunLayout, ...] = ("pdf_table", "pdf_detail", "xlsx_flat", "xlsx_block")
SCHEDULE_FORMATS: tuple[ScheduleFormat, ...] = ("pdf", "xlsx")

PDF = "application/pdf"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class Model(BaseModel):
    model_config = ConfigDict(frozen=True)


class Label(Model):
    field: str
    value: Any
    page: int | None = None  # PDF page, from 1
    cell: str | None = None  # "Sheet!B7" in a spreadsheet
    text: str  # exactly as printed


class Variant(Model):
    """Which layout each document in a package uses."""

    application: ApplicationStyle
    statement_of_values: SovFormat
    loss_run: LossRunLayout
    named_insured_schedule: ScheduleFormat = "pdf"
    vehicle_schedule: ScheduleFormat = "xlsx"


class RenderedDocument(Model):
    kind: DocumentKind
    layout: str
    filename: str
    content_type: str
    data: bytes
    labels: list[Label]
    # The submission it belongs to; None for a document that belongs to none.
    submission_reference: str | None

    def answer_key_entry(self) -> dict[str, Any]:
        """The document in an email's answer-key entry: what it is and every label."""
        return {
            "filename": self.filename,
            "kind": self.kind,
            "layout": self.layout,
            "submission": self.submission_reference,
            "labels": [label.model_dump() for label in self.labels],
        }


class RenderedEmail(Model):
    filename: str
    data: bytes  # the .eml, attachments included
    message_id: str
    expected: Literal["new_submission", "follow_up", "unrelated"]
    # References of the generated submissions this email carries or follows up.
    submission_references: list[str]
    documents: list[RenderedDocument]

    def answer_key_entry(self) -> dict[str, Any]:
        """The email's entry in `answer_key.json`: the one place the entry is written.
        Every answer key is a list of these; a writer with more to say about an email (the
        demonstration cases' planted details and sources) adds its own keys after these.
        The entry is the caller's to change: it shares no list with the email."""
        return {
            "email": self.filename,
            "expected": self.expected,
            "submissions": list(self.submission_references),
            "documents": [document.answer_key_entry() for document in self.documents],
        }


def canonical(value: Any) -> Any:
    """A ground-truth value as it appears in a label."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, date):
        return value.isoformat()
    return value


class Labels:
    """Collects labels while a document is drawn."""

    def __init__(self) -> None:
        self.items: list[Label] = []

    def add(
        self, field: str, value: Any, text: str, *, page: int | None = None, cell: str | None = None
    ) -> None:
        self.items.append(
            Label(field=field, value=canonical(value), page=page, cell=cell, text=text)
        )
