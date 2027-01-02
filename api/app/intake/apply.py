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

from app import clock, facts, vin
from app.enums import (
    DocumentType,
    ExposurePeriodKind,
    FactSource,
    FactStatus,
    Line,
    ModelYearFrom,
    NamedInsuredRelation,
    VehicleType,
)
from app.extraction import fields
from app.intake import notes
from app.intake.checks import CheckedValue, Finding
from app.models import (
    Broker,
    BrokerOffice,
    Building,
    ClassRow,
    ClassTable,
    Document,
    Exposure,
    ExposurePeriod,
    ExtractionRun,
    Fact,
    IngestionDelivery,
    Location,
    Loss,
    LossPeriod,
    NamedInsured,
    Submission,
    UnderlyingPolicy,
    Vehicle,
    VehicleGroup,
)
from app.rules.values import LINE_LABELS

DOCUMENT_LABELS = {
    DocumentType.APPLICATION: "the application",
    DocumentType.STATEMENT_OF_VALUES: "the statement of values",
    DocumentType.LOSS_RUN: "the loss run",
    DocumentType.NAMED_INSURED_SCHEDULE: "the schedule of named insureds",
    DocumentType.VEHICLE_SCHEDULE: "the schedule of vehicles",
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
    differs: list[notes.Value] = field(default_factory=list)  # what it says otherwise
    findings: list[Finding] = field(default_factory=list)


class _Writer:
    def __init__(self, db: Session, submission: Submission, source: Source) -> None:
        self.db = db
        self.submission = submission
        self.source = source
        self.result = Applied()
        self.again: set[uuid.UUID] | None = None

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
        if self.again is not None:
            self.again.add(record.id)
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
            if self.again is not None and self.source.same_as(existing):
                return False
            # A proposed value from this same document or delivery, or one that came from
            # neither (the email, the seed), gives way to this one.
            replaceable = (
                self.again is None
                and existing.status == FactStatus.PROPOSED
                and (
                    self.source.same_as(existing)
                    or existing.source_type not in (FactSource.DOCUMENT, FactSource.DELIVERY)
                )
            )
            if not replaceable:
                if fields.same(checked.path.spec, existing.value, value):
                    self.result.unchanged += 1
                else:
                    # Another document, or a person, already said something else. Keep
                    # that, and tell the reviewer what this document says.
                    note = f"{self.source.label} says {_said(checked.path.spec, value)}"
                    if note not in existing.flags:
                        existing.flags = [*existing.flags, note]
                    self.result.conflicts += 1
                    self.result.differs.append(
                        notes.value_of(subject_type, record.id, fact_field, value)
                    )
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


def _said(spec: fields.FieldSpec, value: Any) -> Any:
    """A value in a sentence: lines of business by their names, not as a list."""
    return ", ".join(LINE_LABELS[line] for line in value) if spec.type == "lines" else value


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
    *,
    again: set[uuid.UUID] | None = None,
) -> Applied:
    """Write a batch of checked values, one function for each kind of record. The order
    counts, and the caller commits.

    The submission's own values come first: the named insureds are compared with the
    insured's name, and a vehicle's model year is read against the effective date. An
    exposure is tied to a premises, and a vehicle to its group, only when that is already
    held. The buildings come later, so a premises first named by one is not tied to an
    exposure of the same batch."""
    w = _Writer(db, submission, source)
    w.again = again
    _submission_values(w, values)
    _locations(w, values)
    _exposures(w, values)
    _exposure_periods(w, values)
    _underlying(w, values)
    _named_insureds(w, values)
    _buildings(w, values)
    _losses(w, values)
    _loss_periods(w, values)
    _vehicle_groups(w, values)
    _vehicle_list(w, values)
    _broker(w, values)
    if source.document and source.run and w.result.differs:
        notes.add_paper(submission, source.document, source.run.finished_at, w.result.differs)
    db.flush()
    return w.result


def _submission_values(w: _Writer, values: list[CheckedValue]) -> None:
    """What the submission and its insured hold themselves: their own values, the added
    fields, the coverage asked for, and the first named insured made from the insured's name."""
    submission = w.submission
    for checked in values:
        group, name = checked.path.group, checked.path.spec.name
        if group is fields.INSURED:
            w.write(submission.insured, "insured", name, name, checked)
            if name == "legal_name" and (
                w.again is None
                or fields.same(checked.path.spec, submission.insured.legal_name, checked.value)
            ):
                _first_named(w, checked)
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
                    add_line(submission, Line.EXCESS)


def _locations(w: _Writer, values: list[CheckedValue]) -> None:
    for index, item in _grouped(values, "locations").items():
        number = item["number"].value if "number" in item else index + 1
        _location(w, number, item)


def _buildings(w: _Writer, values: list[CheckedValue]) -> None:
    """A building's row may give its premises' address too, and makes the premises when
    none with its number is held yet."""
    db, submission = w.db, w.submission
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
            # The column holds only the field's range (a CHECK): out of it, not stored.
            reason = fields.out_of_range(checked.path.spec, checked.value)
            if name == "protection_class" and reason:
                w.skip(
                    "protection_class_out_of_range",
                    f"Building {index + 1}: {reason} (given {checked.value})",
                    [checked.path.text],
                )
                continue
            w.write(building, "building", name, name, checked)


def _losses(w: _Writer, values: list[CheckedValue]) -> None:
    db, submission = w.db, w.submission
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


def _loss_periods(w: _Writer, values: list[CheckedValue]) -> None:
    db, submission = w.db, w.submission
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


def _vehicle_groups(w: _Writer, values: list[CheckedValue]) -> None:
    db, submission = w.db, w.submission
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
        if fields.out_of_range(item["count"].path.spec, item["count"].value):
            w.skip(
                "vehicle_count_not_positive",
                f"Vehicle group {index + 1} has a count of {item['count'].value}",
                [item["count"].path.text],
            )
            continue
        radius = item["radius"].value if "radius" in item else None
        # A group is told apart by every one of its labels, so trucks and trailers, or two
        # garaging states, are never merged (exposure research 6.1).
        identity = {
            "vehicle_type": kind,
            "truck_size": size,
            "radius": radius,
            "unit": _value(item, "unit"),
            "business_use": _value(item, "business_use"),
            "garaging_state": _value(item, "garaging_state"),
        }
        group_row = db.scalar(
            select(VehicleGroup).where(
                VehicleGroup.submission_id == submission.id,
                *(_null_safe(getattr(VehicleGroup, k), v) for k, v in identity.items()),
            )
        )
        if group_row is None:
            group_row = VehicleGroup(
                organisation_id=submission.organisation_id,
                submission_id=submission.id,
                count=item["count"].value,
                **identity,
            )
            db.add(group_row)
            db.flush()
        for name, checked in item.items():
            w.write(group_row, "vehicle_group", name, name, checked)


def _null_safe(column: Any, value: Any) -> Any:
    return column.is_(None) if value is None else column == value


def _value(item: dict[str, CheckedValue], name: str) -> Any:
    return item[name].value if name in item else None


def _exposures(w: _Writer, values: list[CheckedValue]) -> None:
    """One measure of one line (exposure research 6.2). A row with no measure cannot be
    told apart and is not stored; a row with no line is general liability, as an
    application read before the depth contract gave none; an amount may be empty."""
    db, submission = w.db, w.submission
    for index, item in _grouped(values, "exposures").items():
        if "measure" not in item:
            w.skip(
                "exposure_without_measure",
                f"Exposure {index + 1} does not say what it is measured by and was not stored",
                [v.path.text for v in item.values()],
            )
            continue
        line = _value(item, "line") or Line.GENERAL_LIABILITY.value
        location_id = None
        if "location_number" in item:
            location = db.scalar(
                select(Location).where(
                    Location.submission_id == submission.id,
                    Location.number == item["location_number"].value,
                )
            )
            location_id = location.id if location else None
        key = {
            "line": line,
            "class_code": _value(item, "class_code"),
            "state": _value(item, "state"),
            "location_id": location_id,
            "measure": item["measure"].value,
        }
        exposure = db.scalar(
            select(Exposure).where(
                Exposure.submission_id == submission.id,
                *(_null_safe(getattr(Exposure, k), v) for k, v in key.items()),
            )
        )
        if exposure is None:
            exposure = Exposure(
                organisation_id=submission.organisation_id, submission_id=submission.id, **key
            )
            db.add(exposure)
            db.flush()
        for name, checked in item.items():
            # The premises' number is held as the premises itself; its fact keeps the number.
            attribute = None if name == "location_number" else name
            w.write(exposure, "exposure", attribute, name, checked)
        if "line" not in item:
            # No line given: general liability, worked out, resting on the measure's evidence.
            measure = item["measure"]
            spec = fields.EXPOSURES.field("line")
            assert spec is not None
            w.write(
                exposure,
                "exposure",
                None,
                "line",
                CheckedValue(
                    path=fields.Path(fields.EXPOSURES, measure.path.index, spec),
                    raw=measure.raw,
                    value=Line.GENERAL_LIABILITY.value,
                    evidence=measure.evidence,
                    confidence=measure.confidence,
                    flags=["No line given: read as general liability"],
                ),
            )
        _check_class(w, exposure, item, index)


def class_row_for(
    db: Session, organisation_id: Any, line: str, state: str | None, code: str
) -> tuple[ClassTable | None, ClassRow | None]:
    """The current class table for a line and state (one of its own, else the one for
    every state), and the code's row in it. No table: (None, None)."""
    tables = db.scalars(
        select(ClassTable).where(
            ClassTable.organisation_id == organisation_id,
            ClassTable.line == line,
            ClassTable.is_current.is_(True),
        )
    ).all()
    table = next((t for t in tables if state and state in (t.states or [])), None) or next(
        (t for t in tables if not t.states), None
    )
    if table is None:
        return None, None
    row = db.scalar(select(ClassRow).where(ClassRow.table_id == table.id, ClassRow.code == code))
    return table, row


def _check_class(w: _Writer, exposure: Exposure, item: dict[str, CheckedValue], index: int) -> None:
    """A class code not in the current table for its line and state, and a measure that is
    not the one the table gives for the class, are findings; the value is kept (exposure
    research 6.3)."""
    if exposure.class_code is None:
        return
    table, row = class_row_for(
        w.db, w.submission.organisation_id, str(exposure.line), exposure.state, exposure.class_code
    )
    if table is None:
        return
    path = [item["class_code"].path.text] if "class_code" in item else []
    if row is None:
        message = f"Class {exposure.class_code} is not in the class table {table.name}"
        w.result.findings.append(Finding("class_code_not_in_table", "warning", message, path))
        _flag(w, exposure, "class_code", message)
    elif row.measure is not None and row.measure != exposure.measure:
        message = (
            f"Class {exposure.class_code} is measured by {str(row.measure).replace('_', ' ')} "
            f"in {table.name}, not by {str(exposure.measure).replace('_', ' ')}"
        )
        w.result.findings.append(
            Finding(
                "measure_not_the_class_measure",
                "warning",
                message,
                [*path, *([item["measure"].path.text] if "measure" in item else [])],
            )
        )
        _flag(w, exposure, "class_code", message)
        _flag(w, exposure, "measure", message)


def _flag(w: _Writer, exposure: Exposure, field: str, message: str) -> None:
    """A check the writer makes is a flag on the fact, as a check of the reading is."""
    fact = w.db.scalar(
        select(Fact).where(
            Fact.submission_id == w.submission.id,
            Fact.subject_type == "exposure",
            Fact.subject_id == exposure.id,
            Fact.field == field,
        )
    )
    if fact is not None and message not in fact.flags:
        fact.flags = [*fact.flags, message]


def _exposure_periods(w: _Writer, values: list[CheckedValue]) -> None:
    """An earlier year exists only where a figure was given."""
    db, submission = w.db, w.submission
    needed = ("line", "measure", "period_start", "period_end", "amount")
    for index, item in _grouped(values, "exposure_periods").items():
        if any(name not in item for name in needed):
            w.skip(
                "exposure_period_incomplete",
                f"Earlier year {index + 1} has no line, measure, dates or amount and was not "
                "stored",
                [v.path.text for v in item.values()],
            )
            continue
        period = db.scalar(
            select(ExposurePeriod).where(
                ExposurePeriod.submission_id == submission.id,
                ExposurePeriod.line == item["line"].value,
                ExposurePeriod.measure == item["measure"].value,
                ExposurePeriod.period_start == item["period_start"].value,
            )
        )
        if period is None:
            period = ExposurePeriod(
                organisation_id=submission.organisation_id,
                submission_id=submission.id,
                line=item["line"].value,
                measure=item["measure"].value,
                period_start=item["period_start"].value,
                period_end=item["period_end"].value,
                amount=item["amount"].value,
                kind=_value(item, "kind") or ExposurePeriodKind.NOT_STATED,
            )
            db.add(period)
            db.flush()
        for name, checked in item.items():
            w.write(period, "exposure_period", name, name, checked)


def _underlying(w: _Writer, values: list[CheckedValue]) -> None:
    """A policy under the excess asked for. Its premium is held as reported and never
    calculated with."""
    db, submission = w.db, w.submission
    for index, item in _grouped(values, "underlying").items():
        if "line" not in item:
            w.skip(
                "underlying_without_line",
                f"Underlying policy {index + 1} does not say its line and was not stored",
                [v.path.text for v in item.values()],
            )
            continue
        policy = db.scalar(
            select(UnderlyingPolicy).where(
                UnderlyingPolicy.submission_id == submission.id,
                UnderlyingPolicy.line == item["line"].value,
                _null_safe(UnderlyingPolicy.description, _value(item, "description")),
                _null_safe(UnderlyingPolicy.carrier, _value(item, "carrier")),
            )
        )
        if policy is None:
            policy = UnderlyingPolicy(
                organisation_id=submission.organisation_id,
                submission_id=submission.id,
                line=item["line"].value,
            )
            db.add(policy)
            db.flush()
        for name, checked in item.items():
            w.write(policy, "underlying_policy", name, name, checked)


def _named_insureds(w: _Writer, values: list[CheckedValue]) -> None:
    """Every organisation the submission asks to cover. The insured's own name is the first
    named insured; any other name needs its relation, which is never guessed."""
    db, submission = w.db, w.submission
    insured_name = fields.match_key(submission.insured.legal_name or "")
    for index, item in _grouped(values, "named_insureds").items():
        if "name" not in item:
            w.skip(
                "named_insured_without_name",
                f"Named insured {index + 1} has no name and was not stored",
                [v.path.text for v in item.values()],
            )
            continue
        name = item["name"].value
        relation = _value(item, "relation")
        if relation is None and fields.match_key(name) == insured_name:
            relation = NamedInsuredRelation.FIRST_NAMED.value
        if (
            w.again is not None
            and relation == NamedInsuredRelation.FIRST_NAMED
            and fields.match_key(name) != insured_name
        ):
            continue
        db.refresh(submission, ["named_insureds"])
        existing = [n for n in submission.named_insureds if not n.removed]
        named = next(
            (
                n
                for n in submission.named_insureds
                if fields.match_key(n.name) == fields.match_key(name)
            ),
            None,
        )
        if named is not None and named.removed:
            w.skip(
                "removed_named_insured",
                f"{name} is listed, but a person removed it from this submission: "
                'it stays removed unless somebody restores it under "Named insureds"',
                [item["name"].path.text],
            )
            if w.again is None:
                continue
        if named is None and relation is None:
            w.skip(
                "named_insured_without_relation",
                f"Named insured {name} does not say how it is related to the insured and was "
                "not stored; it needs a person",
                [v.path.text for v in item.values()],
            )
            continue
        first = next((n for n in existing if n.relation == NamedInsuredRelation.FIRST_NAMED), None)
        if (
            relation == NamedInsuredRelation.FIRST_NAMED.value
            and first is not None
            and first is not named
        ):
            w.skip(
                "second_first_named_insured",
                f"{name} is given as the first named insured, but {first.name} already is; "
                "it needs a person",
                [v.path.text for v in item.values()],
            )
            continue
        if named is None:
            named = NamedInsured(
                organisation_id=submission.organisation_id,
                submission_id=submission.id,
                name=name,
                relation=relation,
            )
            db.add(named)
            db.flush()
        for field_name, checked in item.items():
            w.write(named, "named_insured", field_name, field_name, checked)
        if "relation" not in item and named.relation == NamedInsuredRelation.FIRST_NAMED:
            # The relation was not given: it is the insured's own name. Its fact rests on
            # the name's evidence and says how it was worked out.
            given = item["name"]
            spec = fields.NAMED_INSUREDS.field("relation")
            assert spec is not None
            w.write(
                named,
                "named_insured",
                None,
                "relation",
                CheckedValue(
                    path=fields.Path(fields.NAMED_INSUREDS, given.path.index, spec),
                    raw=given.raw,
                    value=NamedInsuredRelation.FIRST_NAMED.value,
                    evidence=given.evidence,
                    confidence=given.confidence,
                    flags=["The insured's own name: the first named insured"],
                ),
            )


def _first_named(w: _Writer, legal_name: CheckedValue) -> None:
    """Every submission has its first named insured, the insured (depth contract 4.2): made
    from the insured's legal name when none is held yet, with facts resting on that name's
    evidence. A schedule's or a person's first named insured is not changed here."""
    db, submission = w.db, w.submission
    held = [
        n
        for n in db.scalars(select(NamedInsured).where(NamedInsured.submission_id == submission.id))
        if n.removed_at is None and n.relation == NamedInsuredRelation.FIRST_NAMED
    ]
    if held:
        return
    named = NamedInsured(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        name=legal_name.value,
        relation=NamedInsuredRelation.FIRST_NAMED,
    )
    db.add(named)
    db.flush()
    for field_name, value in (("name", legal_name.value), ("relation", "first_named")):
        spec = fields.NAMED_INSUREDS.field(field_name)
        assert spec is not None
        w.write(
            named,
            "named_insured",
            None,
            field_name,
            CheckedValue(
                path=fields.Path(fields.NAMED_INSUREDS, 0, spec),
                raw=legal_name.raw,
                value=value,
                evidence=legal_name.evidence,
                confidence=legal_name.confidence,
                flags=["The insured's own name: the first named insured"],
            ),
        )


def _vehicle_list(w: _Writer, values: list[CheckedValue]) -> None:
    """One vehicle per identification number. Its model year is read by code from the
    number where it is well formed, else taken as the document gives it; a number that
    fails its check digit is kept, with a finding. The type, size and unit place it in its
    group when exactly one group fits; they are not stored on it."""
    db, submission = w.db, w.submission
    effective = submission.effective_date or clock.today(db, submission.organisation_id)
    for index, item in _grouped(values, "vehicle_list").items():
        if "vin" not in item:
            w.skip(
                "vehicle_without_vin",
                f"Vehicle {index + 1} has no identification number and was not stored",
                [v.path.text for v in item.values()],
            )
            continue
        number = vin.normalise(item["vin"].value)
        if len(number) > 17:
            w.skip(
                "vin_too_long",
                f"Vehicle {index + 1}'s identification number {number} is longer than 17 "
                "characters and was not stored; it needs a person",
                [item["vin"].path.text],
            )
            continue
        vehicle = db.scalar(
            select(Vehicle).where(Vehicle.submission_id == submission.id, Vehicle.vin == number)
        )
        if vehicle is None:
            vehicle = Vehicle(
                organisation_id=submission.organisation_id,
                submission_id=submission.id,
                vin=number,
            )
            db.add(vehicle)
            db.flush()
        # The fact keeps the number as read; the record holds it without spaces or dashes.
        w.write(vehicle, "vehicle", None, "vin", item["vin"])
        for name in ("make", "model"):
            if name in item:
                w.write(vehicle, "vehicle", name, name, item[name])
        # Next year's models are sold before their model year.
        from_vin = vin.model_year(number, effective.year + 1)
        if from_vin is None:
            w.result.findings.append(
                Finding(
                    "vin_not_well_formed",
                    "warning",
                    f"Vehicle {number} is not a well-formed identification number (its check "
                    "digit or characters do not hold); it is kept, and its model year is taken "
                    "as the document gives it",
                    [item["vin"].path.text],
                )
            )
            if "model_year" in item and w.write(
                vehicle, "vehicle", "model_year", "model_year", item["model_year"]
            ):
                vehicle.model_year_from = ModelYearFrom.DOCUMENT
        else:
            given = item.get("model_year")
            flags = ["Read by code from the identification number"]
            if given is not None and given.value != from_vin:
                flags.append(f"The document gives the model year as {given.value}")
            read = CheckedValue(
                path=fields.Path(
                    fields.VEHICLE_LIST,
                    index,
                    fields.VEHICLE_LIST.field("model_year"),  # type: ignore[arg-type]
                ),
                raw=item["vin"].raw,
                value=from_vin,
                evidence=item["vin"].evidence,
                confidence=item["vin"].confidence,
                flags=flags,
            )
            if w.write(vehicle, "vehicle", "model_year", "model_year", read):
                vehicle.model_year_from = ModelYearFrom.VIN
        if vehicle.vehicle_group_id is None and "vehicle_type" in item:
            vehicle.vehicle_group_id = _group_for(db, submission, item)


def _group_for(db: Session, submission: Submission, item: dict[str, CheckedValue]) -> Any:
    kind = item["vehicle_type"].value
    query = select(VehicleGroup).where(
        VehicleGroup.submission_id == submission.id, VehicleGroup.vehicle_type == kind
    )
    if kind == VehicleType.TRUCKS_TRACTORS_TRAILERS.value:
        if "truck_size" in item:
            query = query.where(VehicleGroup.truck_size == item["truck_size"].value)
        if "unit" in item:
            query = query.where(VehicleGroup.unit == item["unit"].value)
    groups = [g for g in db.scalars(query) if g.removed_at is None]
    return groups[0].id if len(groups) == 1 else None


def _broker(w: _Writer, values: list[CheckedValue]) -> None:
    """The broker's office and, on a wholesaler's submission, the retailer, as text with a
    fact on the submission. Each is matched to a known office or broker by name; one that
    matches none, or more than one, is left for a person."""
    db, submission = w.db, w.submission
    given = {v.path.spec.name: v for v in values if v.path.group is fields.BROKER}
    if "office" in given:
        checked = given["office"]
        if w.write(submission, "submission", None, "broker.office", checked):
            wanted = fields.match_key(checked.value)
            offices = db.scalars(
                select(BrokerOffice).where(BrokerOffice.broker_id == submission.broker_id)
            ).all()
            found = [
                o
                for o in offices
                if wanted in (fields.match_key(o.name), fields.match_key(o.city or ""))
            ]
            if len(found) == 1:
                submission.office_id = found[0].id
            else:
                _attention(
                    submission,
                    "office_not_matched",
                    f"The broker's office is given as {checked.value}, which matches "
                    + ("none of its offices" if not found else "more than one of its offices"),
                    "broker.office",
                )
    if "retailer" in given:
        checked = given["retailer"]
        if w.write(submission, "submission", None, "broker.retailer", checked):
            wanted = fields.match_key(checked.value)
            brokers = db.scalars(
                select(Broker).where(Broker.organisation_id == submission.organisation_id)
            ).all()
            found_brokers = [b for b in brokers if fields.match_key(b.name) == wanted]
            if len(found_brokers) == 1 and found_brokers[0].id != submission.broker_id:
                submission.retail_broker_id = found_brokers[0].id
            else:
                _attention(
                    submission,
                    "retailer_not_matched",
                    f"The retail broker is given as {checked.value}, which matches no single "
                    "known broker",
                    "broker.retailer",
                )


def _attention(submission: Submission, code: str, message: str, path: str) -> None:
    item = {"code": code, "severity": "warning", "message": message, "fields": [path]}
    if item not in submission.attention:
        submission.attention = [*submission.attention, item]


def _delivery_conflict(submission: Submission, path: str, note: str) -> None:
    item = {
        "code": "delivery_conflict",
        "severity": "warning",
        "message": f"{path}: {note}, which differs from the value already held",
        "fields": [path],
    }
    if item not in submission.attention:
        submission.attention = [*submission.attention, item]


def add_line(submission: Submission, line: Line) -> None:
    if line.value not in submission.lines:
        order = [x.value for x in Line]
        submission.lines = sorted([*submission.lines, line.value], key=order.index)
