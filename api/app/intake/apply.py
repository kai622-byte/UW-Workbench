"""Turn checked values into the submission's records and their facts.

The typed tables (insured, building, loss...) take the value; a fact for the
same record and field says where it came from: a document's reading (the page and
quote, and the provider and version that read it) or an outside delivery (the
product and version that sent it). Both land here through the same writer
(plan section 9a). Everything written here is proposed until a person confirms it.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import facts
from app.enums import DocumentType, FactSource, FactStatus, Line
from app.extraction import fields
from app.intake.checks import CheckedValue, Finding
from app.models import (
    Building,
    Document,
    ExtractionRun,
    Fact,
    IngestionDelivery,
    LiabilityExposure,
    Location,
    Loss,
    LossPeriod,
    Submission,
    VehicleGroup,
)

DOCUMENT_LABELS = {
    DocumentType.APPLICATION: "the application",
    DocumentType.STATEMENT_OF_VALUES: "the statement of values",
    DocumentType.LOSS_RUN: "the loss run",
}


@dataclass(frozen=True)
class Source:
    """Where a batch of values came from: a document's reading or an outside delivery."""

    kind: FactSource  # DOCUMENT or DELIVERY
    provider: str
    provider_version: str | None
    # How a conflict note names it: "the application (acme.pdf)", "Ingestor 2.1".
    label: str
    document: Document | None = None
    run: ExtractionRun | None = None
    delivery: IngestionDelivery | None = None

    @classmethod
    def reading(cls, document: Document, run: ExtractionRun) -> Source:
        name = DOCUMENT_LABELS.get(document.type, document.filename)
        return cls(
            FactSource.DOCUMENT,
            run.provider,
            run.provider_version,
            f"{name.capitalize()} ({document.filename})",
            document=document,
            run=run,
        )

    @classmethod
    def delivered(cls, delivery: IngestionDelivery, document: Document | None = None) -> Source:
        version = f" {delivery.product_version}" if delivery.product_version else ""
        return cls(
            FactSource.DELIVERY,
            delivery.product,
            delivery.product_version,
            f"{delivery.product}{version} (delivery {delivery.external_id})",
            document=document,
            delivery=delivery,
        )

    def same_as(self, fact: Fact) -> bool:
        """Whether `fact` came from this same document or delivery."""
        if self.kind == FactSource.DELIVERY and self.delivery is not None:
            return fact.delivery_id == self.delivery.id
        return self.document is not None and fact.document_id == self.document.id


@dataclass
class Applied:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    conflicts: int = 0
    findings: list[Finding] = field(default_factory=list)


class _Writer:
    def __init__(self, db: Session, submission: Submission, source: Source) -> None:
        self.db = db
        self.submission = submission
        self.source = source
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
            # A proposed value from this same document or delivery, or one that came from
            # neither (the email, the seed), gives way to this one.
            replaceable = existing.status == FactStatus.PROPOSED and (
                self.source.same_as(existing)
                or existing.source_type not in (FactSource.DOCUMENT, FactSource.DELIVERY)
            )
            if not replaceable:
                if fields.same(checked.path.spec, existing.value, value):
                    self.result.unchanged += 1
                else:
                    # Another document, or a person, already said something else. Keep
                    # that, and tell the reviewer what this document says.
                    note = f"{self.source.label} says {value}"
                    if note not in existing.flags:
                        existing.flags = [*existing.flags, note]
                    self.result.conflicts += 1
                    if self.source.kind == FactSource.DELIVERY:
                        # Documents' disagreements are found by the checks across them;
                        # a delivery's are raised here, for a person to settle.
                        _delivery_conflict(self.submission, checked.path.text, note)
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
        fact.source_type = self.source.kind
        fact.source_user_id = None
        fact.document_id = self.source.document.id if self.source.document else None
        fact.delivery_id = self.source.delivery.id if self.source.delivery else None
        fact.page = checked.raw.page
        fact.cell = checked.raw.cell
        fact.quote = checked.raw.quote
        fact.provider = self.source.provider
        fact.provider_version = self.source.provider_version
        fact.extraction_run_id = self.source.run.id if self.source.run else None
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
    source: Source,
    values: list[CheckedValue],
) -> Applied:
    w = _Writer(db, submission, source)

    for checked in values:
        group, name = checked.path.group, checked.path.spec.name
        if group is fields.INSURED:
            w.write(submission.insured, "insured", name, name, checked)
        elif group is fields.SUBMISSION:
            w.write(submission, "submission", name, name, checked)
        elif group.prefix == "custom" or group.prefix.startswith("custom."):
            # An added field: its value lives in custom_values, its fact on the submission.
            if w.write(submission, "submission", None, checked.path.text, checked):
                facts.set_custom_value(submission, checked.path.text, checked.value)
        elif group in fields.COVERAGE_GROUPS:
            line = group.prefix.split(".", 1)[1]
            fact_field = f"requested_coverage.{line}.{name}"
            if w.write(submission, "submission", None, fact_field, checked):
                coverage = {k: dict(v) for k, v in (submission.requested_coverage or {}).items()}
                coverage.setdefault(line, {})[name] = fields.to_json(checked.value)
                submission.requested_coverage = coverage
                # Asking for an excess limit puts the excess line on the submission.
                if group is fields.COVERAGE_EXCESS and name == "limit":
                    _add_line(submission, Line.EXCESS)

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
            # Paid and reserved stay empty until a value is read: missing is not zero.
            loss = Loss(
                id=uuid.uuid4(),
                organisation_id=submission.organisation_id,
                submission_id=submission.id,
                claim_number=number.value,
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

    for index, item in _grouped(values, "loss_periods").items():
        if "line" not in item or "period_start" not in item or "period_end" not in item:
            w.skip(
                "loss_period_incomplete",
                f"Policy period {index + 1} has no line, start or end and was not stored",
                [v.path.text for v in item.values()],
            )
            continue
        period = db.scalar(
            select(LossPeriod).where(
                LossPeriod.submission_id == submission.id,
                LossPeriod.line == item["line"].value,
                LossPeriod.period_start == item["period_start"].value,
            )
        )
        if period is None:
            period = LossPeriod(
                organisation_id=submission.organisation_id,
                submission_id=submission.id,
                line=item["line"].value,
                period_start=item["period_start"].value,
                period_end=item["period_end"].value,
            )
            db.add(period)
            db.flush()
        for name, checked in item.items():
            w.write(period, "loss_period", name, name, checked)

    for index, item in _grouped(values, "vehicles").items():
        if "vehicle_type" not in item or "count" not in item:
            w.skip(
                "vehicles_incomplete",
                f"Vehicle group {index + 1} has no type or count and was not stored",
                [v.path.text for v in item.values()],
            )
            continue
        kind = item["vehicle_type"].value
        size = item["truck_size"].value if "truck_size" in item else None
        if size is not None and kind != "trucks_tractors_trailers":
            w.skip(
                "truck_size_not_a_truck",
                f"Vehicle group {index + 1} gives a truck size for {kind.replace('_', ' ')}",
                [item["truck_size"].path.text],
            )
            continue
        if item["count"].value < 1:
            w.skip(
                "vehicle_count_not_positive",
                f"Vehicle group {index + 1} has a count of {item['count'].value}",
                [item["count"].path.text],
            )
            continue
        radius = item["radius"].value if "radius" in item else None
        group_row = db.scalar(
            select(VehicleGroup).where(
                VehicleGroup.submission_id == submission.id,
                VehicleGroup.vehicle_type == kind,
                VehicleGroup.truck_size.is_(None)
                if size is None
                else VehicleGroup.truck_size == size,
                VehicleGroup.radius.is_(None) if radius is None else VehicleGroup.radius == radius,
            )
        )
        if group_row is None:
            group_row = VehicleGroup(
                organisation_id=submission.organisation_id,
                submission_id=submission.id,
                vehicle_type=kind,
                truck_size=size,
                radius=radius,
                count=item["count"].value,
            )
            db.add(group_row)
            db.flush()
        for name, checked in item.items():
            w.write(group_row, "vehicle_group", name, name, checked)

    db.flush()
    return w.result


def _delivery_conflict(submission: Submission, path: str, note: str) -> None:
    item = {
        "code": "delivery_conflict",
        "severity": "warning",
        "message": f"{path}: {note}, which differs from the value already held",
        "fields": [path],
    }
    if item not in submission.attention:
        submission.attention = [*submission.attention, item]


def _add_line(submission: Submission, line: Line) -> None:
    if line.value not in submission.lines:
        order = [x.value for x in Line]
        submission.lines = sorted([*submission.lines, line.value], key=order.index)
