"""Turn checked values into the submission's records and their facts.

The typed tables (insured, building, loss...) take the value; a fact for the
same record and field says which document, page and quote it came from and
which provider and version read it. Everything written here is proposed until
a person confirms it.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import DocumentType, FactSource, FactStatus
from app.extraction import fields
from app.intake.checks import CheckedValue, Finding
from app.models import (
    Building,
    Document,
    ExtractionRun,
    Fact,
    LiabilityExposure,
    Location,
    Loss,
    Submission,
)

DOCUMENT_LABELS = {
    DocumentType.APPLICATION: "the application",
    DocumentType.STATEMENT_OF_VALUES: "the statement of values",
    DocumentType.LOSS_RUN: "the loss run",
}


@dataclass
class Applied:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    conflicts: int = 0
    findings: list[Finding] = field(default_factory=list)


class _Writer:
    def __init__(
        self, db: Session, submission: Submission, document: Document, run: ExtractionRun
    ) -> None:
        self.db = db
        self.submission = submission
        self.document = document
        self.run = run
        self.result = Applied()

    def write(
        self,
        record: Any,
        subject_type: str,
        attribute: str | None,
        fact_field: str,
        checked: CheckedValue,
    ) -> bool:
        """Record `checked` as the fact for (record, fact_field) and set the typed value.
        Returns False, changing no value, when another source already holds the fact."""
        value = fields.to_json(checked.value)
        existing = self.db.scalar(
            select(Fact).where(
                Fact.submission_id == self.submission.id,
                Fact.subject_type == subject_type,
                Fact.subject_id == record.id,
                Fact.field == fact_field,
            )
        )
        if existing is not None:
            # A proposed value from this document's earlier run, or one that did not come
            # from a document at all (the email, the seed), gives way to this reading.
            replaceable = existing.status == FactStatus.PROPOSED and (
                existing.document_id == self.document.id
                or existing.source_type != FactSource.DOCUMENT
            )
            if not replaceable:
                if fields.same(checked.path.spec, existing.value, value):
                    self.result.unchanged += 1
                else:
                    # Another document, or a person, already said something else. Keep
                    # that, and tell the reviewer what this document says.
                    source = DOCUMENT_LABELS.get(self.document.type, self.document.filename)
                    note = f"{source.capitalize()} ({self.document.filename}) says {value}"
                    if note not in existing.flags:
                        existing.flags = [*existing.flags, note]
                    self.result.conflicts += 1
                return False
            fact = existing
            self.result.updated += 1
        else:
            fact = Fact(
                organisation_id=self.submission.organisation_id,
                submission_id=self.submission.id,
                subject_type=subject_type,
                subject_id=record.id,
                field=fact_field,
            )
            self.db.add(fact)
            self.result.created += 1
        fact.value = value
        fact.source_type = FactSource.DOCUMENT
        fact.source_user_id = None
        fact.document_id = self.document.id
        fact.page = checked.raw.page
        fact.cell = checked.raw.cell
        fact.quote = checked.raw.quote
        fact.provider = self.run.provider
        fact.provider_version = self.run.provider_version
        fact.extraction_run_id = self.run.id
        fact.source_path = checked.path.text
        fact.evidence = checked.evidence
        fact.flags = list(checked.flags)
        fact.confidence = checked.confidence
        fact.status = FactStatus.PROPOSED
        if attribute is not None:
            setattr(record, attribute, checked.value)
        return True

    def skip(self, code: str, message: str, paths: list[str]) -> None:
        self.result.findings.append(Finding(code, "error", message, paths))


def _grouped(values: list[CheckedValue], prefix: str) -> dict[int, dict[str, CheckedValue]]:
    items: dict[int, dict[str, CheckedValue]] = {}
    for value in values:
        if value.path.group.prefix == prefix and value.path.index is not None:
            items.setdefault(value.path.index, {})[value.path.spec.name] = value
    return dict(sorted(items.items()))


def _location(w: _Writer, number: int, address: dict[str, CheckedValue]) -> Location:
    location = w.db.scalar(
        select(Location).where(Location.submission_id == w.submission.id, Location.number == number)
    )
    if location is None:
        location = Location(
            organisation_id=w.submission.organisation_id,
            submission_id=w.submission.id,
            number=number,
            # Filled just below from the same row; empty when the document gives no address.
            street="",
            city="",
            state="",
            postal_code="",
        )
        w.db.add(location)
        w.db.flush()
    for name in ("street", "city", "state", "postal_code"):
        if name in address:
            w.write(location, "location", name, name, address[name])
    return location


def apply(
    db: Session,
    submission: Submission,
    document: Document,
    run: ExtractionRun,
    values: list[CheckedValue],
) -> Applied:
    w = _Writer(db, submission, document, run)

    for checked in values:
        group, name = checked.path.group, checked.path.spec.name
        if group is fields.INSURED:
            w.write(submission.insured, "insured", name, name, checked)
        elif group is fields.SUBMISSION:
            w.write(submission, "submission", name, name, checked)
        elif group in (fields.COVERAGE_PROPERTY, fields.COVERAGE_LIABILITY):
            line = group.prefix.split(".", 1)[1]
            fact_field = f"requested_coverage.{line}.{name}"
            if w.write(submission, "submission", None, fact_field, checked):
                coverage = {k: dict(v) for k, v in (submission.requested_coverage or {}).items()}
                coverage.setdefault(line, {})[name] = fields.to_json(checked.value)
                submission.requested_coverage = coverage

    for index, item in _grouped(values, "locations").items():
        number = item["number"].value if "number" in item else index + 1
        _location(w, number, item)

    for index, item in _grouped(values, "exposures").items():
        code = item.get("class_code")
        if code is None:
            w.skip(
                "exposure_without_class",
                f"Liability classification {index + 1} has no class code and was not stored",
                [v.path.text for v in item.values()],
            )
            continue
        exposure = db.scalar(
            select(LiabilityExposure).where(
                LiabilityExposure.submission_id == submission.id,
                LiabilityExposure.class_code == code.value,
            )
        )
        if exposure is None:
            if "exposure_basis" not in item or "exposure_amount" not in item:
                w.skip(
                    "exposure_incomplete",
                    f"Class {code.value} has no exposure basis or amount and was not stored",
                    [v.path.text for v in item.values()],
                )
                continue
            exposure = LiabilityExposure(
                organisation_id=submission.organisation_id,
                submission_id=submission.id,
                class_code=code.value,
                exposure_basis=item["exposure_basis"].value,
                exposure_amount=item["exposure_amount"].value,
            )
            db.add(exposure)
            db.flush()
        for name, checked in item.items():
            w.write(exposure, "liability_exposure", name, name, checked)

    for index, item in _grouped(values, "buildings").items():
        location_number = item["location_number"].value if "location_number" in item else 1
        building_number = item["building_number"].value if "building_number" in item else 1
        location = _location(w, location_number, item)
        building = db.scalar(
            select(Building).where(
                Building.location_id == location.id, Building.number == building_number
            )
        )
        if building is None:
            building = Building(
                organisation_id=submission.organisation_id,
                location_id=location.id,
                number=building_number,
            )
            db.add(building)
            db.flush()
        for name, checked in item.items():
            if name in (
                "location_number",
                "building_number",
                "street",
                "city",
                "state",
                "postal_code",
            ):
                continue
            if name == "protection_class" and not 1 <= checked.value <= 10:
                w.skip(
                    "protection_class_out_of_range",
                    f"Protection class {checked.value} for building {index + 1} is not 1 to 10",
                    [checked.path.text],
                )
                continue
            w.write(building, "building", name, name, checked)

    header = {v.path.spec.name: v for v in values if v.path.group is fields.LOSS_RUN}
    for index, item in _grouped(values, "claims").items():
        number = item.get("claim_number")
        if number is None:
            w.skip(
                "claim_without_number",
                f"Claim {index + 1} has no claim number and was not stored; it needs a person",
                [v.path.text for v in item.values()],
            )
            continue
        loss = db.scalar(
            select(Loss).where(
                Loss.submission_id == submission.id, Loss.claim_number == number.value
            )
        )
        if loss is None:
            loss = Loss(
                id=uuid.uuid4(),
                organisation_id=submission.organisation_id,
                submission_id=submission.id,
                claim_number=number.value,
                paid=Decimal(0),
                reserved=Decimal(0),
            )
            db.add(loss)
            db.flush()
        for name, checked in item.items():
            w.write(loss, "loss", name, name, checked)
        # The carrier and valuation date are printed once and apply to every claim.
        for name in ("carrier", "valuation_date"):
            if name in header:
                w.write(loss, "loss", name, name, header[name])
        if loss.policy_period_start is not None:
            loss.policy_year = loss.policy_period_start.year

    db.flush()
    return w.result
