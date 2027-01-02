"""Reviewing extracted values: the facts on a submission as the review screen shows
them, and a person's confirmation or correction of a value."""

from __future__ import annotations

import uuid
from collections import Counter
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app import activity
from app import facts as facts_module
from app.clearance.wording import date_words
from app.enums import Evidence, ExtractionSlot, FactSource, FactStatus
from app.extraction import confidence, fields
from app.intake import notes
from app.models import (
    Building,
    Exposure,
    ExposurePeriod,
    ExtractionRun,
    Fact,
    Insured,
    Location,
    Loss,
    LossPeriod,
    NamedInsured,
    Submission,
    UnderlyingPolicy,
    User,
    Vehicle,
    VehicleGroup,
)
from app.people import names as people_names
from app.rules.values import LINE_LABELS as _LINE_WORDS
from app.rules.values import exposure_label, words
from app.schemas import FactCounts, FactList, FactOut, SlotConfidence

_MODELS: dict[str, type[Any]] = {
    "insured": Insured,
    "submission": Submission,
    "location": Location,
    "building": Building,
    "exposure": Exposure,
    "exposure_period": ExposurePeriod,
    "underlying_policy": UnderlyingPolicy,
    "named_insured": NamedInsured,
    "vehicle": Vehicle,
    "loss": Loss,
    "vehicle_group": VehicleGroup,
    "loss_period": LossPeriod,
}
# The order records are listed in on the review screen.
_SUBJECT_ORDER = [
    "insured", "submission", "named_insured", "location", "building", "exposure",
    "exposure_period", "underlying_policy", "vehicle_group", "vehicle", "loss_period", "loss",
]  # fmt: skip


_VEHICLE_TYPES = {
    "public": "public autos",
    "special": "special types",
    "dealers_garages": "auto dealers and garages",
}


def _group_order(g: VehicleGroup) -> tuple[Any, ...]:
    return g.vehicle_type, g.truck_size is None, g.truck_size, g.created_at, g.id


def _vehicle_heading(group: VehicleGroup) -> str:
    kind = _VEHICLE_TYPES.get(group.vehicle_type, words(group.vehicle_type))
    detail = (group.truck_size, group.radius, group.garaging_state)
    labels = ", ".join(words(value) for value in detail if value)
    noun = "vehicle" if group.count == 1 else "vehicles"
    return f"{group.count} {noun}: {kind}" + (f" ({labels})" if labels else "")


class _Labels:
    """Names each record a fact can be about, and sorts facts the way a person reads them."""

    def __init__(
        self, db: Session, submission: Submission, facts: list[Fact], *, name_groups: bool
    ) -> None:
        self._labels: dict[uuid.UUID, tuple[int, str]] = {
            submission.insured_id: (0, "Insured"),
            submission.id: (0, "Submission"),
        }
        locations = db.scalars(
            select(Location)
            .where(Location.submission_id == submission.id)
            .options(selectinload(Location.buildings))
            .order_by(Location.number)
        ).all()
        for location in locations:
            self._labels[location.id] = (location.number, f"Location {location.number}")
            for building in location.buildings:
                self._labels[building.id] = (
                    location.number * 1000 + building.number,
                    f"Location {location.number}, building {building.number}",
                )
        for position, exposure in enumerate(submission.exposures):
            self._labels[exposure.id] = (position, exposure_label(exposure))
        for position, period in enumerate(submission.exposure_periods):
            self._labels[period.id] = (
                position,
                f"{_LINE_WORDS[period.line]} {period.measure.replace('_', ' ')}, "
                f"{period.period_start.isoformat()}",
            )
        for position, policy in enumerate(submission.underlying_policies):
            self._labels[policy.id] = (
                position,
                f"Underlying {policy.line.replace('_', ' ')}"
                + (f", {policy.carrier}" if policy.carrier else ""),
            )
        for position, named in enumerate(submission.named_insureds):
            self._labels[named.id] = (position, f"Named insured {named.name}")
        for position, vehicle in enumerate(submission.vehicles):
            self._labels[vehicle.id] = (position, f"Vehicle {vehicle.vin}")
        for position, run in enumerate(submission.loss_periods):
            self._labels[run.id] = (
                position,
                f"Loss run, {_LINE_WORDS[run.line].lower()}, "
                f"{date_words(run.period_start)} to {date_words(run.period_end)}",
            )

        # A correction keeps the original source. A single value from a document or delivery
        # is enough to tell that the person did not enter the whole record.
        read = {f.subject_id for f in facts if f.source_type != FactSource.USER}

        def added_by_hand(record_id: uuid.UUID) -> str:
            return "" if record_id in read else ", added by hand"

        if name_groups:
            groups = sorted(submission.vehicle_groups, key=_group_order)
            headings = [_vehicle_heading(group) for group in groups]
            totals, seen = Counter(headings), Counter[str]()
            for position, (group, name) in enumerate(zip(groups, headings, strict=True)):
                seen[name] += 1
                number = f" ({seen[name]} of {totals[name]})" if totals[name] > 1 else ""
                self._labels[group.id] = (position, name + number + added_by_hand(group.id))
        claims = sorted(
            submission.losses, key=lambda c: (c.date_of_loss or date.min, c.claim_number or "")
        )
        for position, loss in enumerate(claims):
            label = f"Claim {loss.claim_number or '(no number)'}"
            self._labels[loss.id] = (position, label + added_by_hand(loss.id))

    def label(self, fact: Fact) -> str:
        if fact.subject_type == "submission" and fact.field.startswith("requested_coverage."):
            return "Coverage requested"
        if fact.subject_type == "submission" and fact.field.startswith("broker."):
            return "Broker"
        return self._labels.get(fact.subject_id, (0, fact.subject_type.replace("_", " ")))[1]

    def sort_key(self, fact: Fact) -> tuple[int, int, int, str]:
        subject = (
            _SUBJECT_ORDER.index(fact.subject_type) if fact.subject_type in _SUBJECT_ORDER else 99
        )
        found = fields.spec_for_fact(fact.subject_type, fact.field)
        position = found[0].fields.index(found[1]) if found else 999
        if fact.field.startswith("requested_coverage."):
            position += 100
        return (subject, self._labels.get(fact.subject_id, (0, ""))[0], position, fact.field)


def _label(fact: Fact, spec: fields.FieldSpec | None) -> str:
    """A field's label; a line's expiring premium names its line, since the five read
    alike under the submission's heading."""
    from app.rules.values import LINE_LABELS
    from app.workflow import ownership

    if spec is None:
        return fact.field.replace("_", " ").capitalize()
    if ownership.gives_expiring_premium(fact.field):
        line = fact.field.split(".")[1]
        return f"{LINE_LABELS.get(line, line)}: {spec.label.lower()}"
    return spec.label


def _fact_out(
    fact: Fact, labels: _Labels, reviewers: dict[uuid.UUID, str], *, contradicted: bool
) -> FactOut:
    found = fields.spec_for_fact(fact.subject_type, fact.field)
    spec = found[1] if found else None
    return FactOut(
        id=fact.id,
        subject_type=fact.subject_type,
        subject_id=fact.subject_id,
        subject_label=labels.label(fact),
        field=fact.field,
        label=_label(fact, spec),
        value=fact.value,
        value_type=spec.type if spec else "text",
        choices=list(spec.choices) if spec else [],
        status=fact.status,
        confidence=fact.confidence,
        source_type=fact.source_type,
        document_id=fact.document_id,
        page=fact.page,
        cell=fact.cell,
        quote=fact.quote,
        provider=fact.provider,
        provider_version=fact.provider_version,
        evidence=fact.evidence,
        flags=fact.flags,
        original_value=fact.original_value,
        override_reason=fact.override_reason,
        reviewed_by=reviewers.get(fact.reviewed_by_user_id) if fact.reviewed_by_user_id else None,
        reviewed_at=fact.reviewed_at,
        estimated=fact.estimated,
        may_be_estimated=bool(spec and spec.may_be_estimated),
        contradicted=contradicted,
    )


def _needs_attention(fact: Fact) -> bool:
    return fact.status == FactStatus.PROPOSED and (
        bool(fact.flags)
        or (fact.source_type == FactSource.DOCUMENT and fact.evidence != Evidence.VERIFIED)
    )


def fact_list(db: Session, submission: Submission, *, name_groups: bool = True) -> FactList:
    """Every fact on the submission, sorted and labelled for the review screen, with counts."""
    facts = list(db.scalars(select(Fact).where(Fact.submission_id == submission.id)))
    labels = _Labels(db, submission, facts, name_groups=name_groups)
    reviewers = people_names(db, (f.reviewed_by_user_id for f in facts), submission.organisation_id)
    facts.sort(key=labels.sort_key)
    contradicted = notes.contradicted(db, submission)
    again = {f.id for f in facts if notes.key_of_fact(f) in contradicted}
    rows = [_fact_out(f, labels, reviewers, contradicted=f.id in again) for f in facts]
    if name_groups:  # A model is given the remarks as they are stored.
        said = notes.remarks(db, submission, facts)
        for row in rows:
            row.flags = said[row.id]
    counts = FactCounts()
    for fact in facts:
        setattr(counts, fact.status.value, getattr(counts, fact.status.value) + 1)
    return FactList(
        facts=rows,
        counts=counts,
        needs_attention=sum(1 for f in facts if _needs_attention(f)) + len(again),
        confidence=_confidence_by_slot(db, facts),
    )


def _confidence_by_slot(db: Session, facts: list[Fact]) -> list[SlotConfidence]:
    """How sure the readings were of the values now on the submission, per slot: as
    read, whatever a person has since confirmed or overridden."""
    run_ids = {f.extraction_run_id for f in facts if f.extraction_run_id}
    if not run_ids:
        return []
    rows = db.execute(
        select(ExtractionRun.id, ExtractionRun.slot).where(ExtractionRun.id.in_(run_ids))
    )
    slots: dict[uuid.UUID, ExtractionSlot] = {row.id: row.slot for row in rows}
    by_slot: dict[ExtractionSlot, list[Decimal]] = {}
    for fact in facts:
        if fact.extraction_run_id in slots:
            by_slot.setdefault(slots[fact.extraction_run_id], []).append(fact.confidence)
    out = []
    for slot in ExtractionSlot:
        if summary := confidence.summarise(by_slot.get(slot, [])):
            out.append(
                SlotConfidence(
                    slot=slot, confidence=summary.average, values=summary.values, low=summary.low
                )
            )
    return out


def set_typed_value(db: Session, fact: Fact, submission: Submission, value: Any) -> None:
    """Write a corrected value to the record the fact is about."""
    if fact.subject_type == "submission" and fact.field.startswith("custom."):
        facts_module.set_custom_value(submission, fact.field, value)
        return
    if fact.subject_type == "submission" and fact.field.startswith("requested_coverage."):
        _, line, name = fact.field.split(".", 2)
        coverage = {k: dict(v) for k, v in (submission.requested_coverage or {}).items()}
        coverage.setdefault(line, {})[name] = fields.to_json(value)
        submission.requested_coverage = coverage
        return
    model = _MODELS.get(fact.subject_type)
    record = db.get(model, fact.subject_id) if model else None
    if record is not None and hasattr(record, fact.field):
        setattr(record, fact.field, value)


def _reviewed_label(fact: Fact) -> str:
    found = fields.spec_for_fact(fact.subject_type, fact.field)
    label = _label(fact, found[1] if found else None)
    if fact.subject_type in ("submission", "insured"):
        return label
    return f"{label} ({fact.subject_type.replace('_', ' ')})"


def confirm(db: Session, submission: Submission, user: User, facts: list[Fact]) -> None:
    """Accept values as they stand, logged as one event. A correction stays one."""
    now = datetime.now(UTC)
    for fact in facts:
        if fact.status == FactStatus.PROPOSED:
            fact.status = FactStatus.CONFIRMED
        fact.reviewed_by_user_id = user.id
        fact.reviewed_at = now
    one = facts[0]
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="fact.confirmed",
        subject_type="fact" if len(facts) == 1 else "submission",
        subject_id=one.id if len(facts) == 1 else submission.id,
        submission_id=submission.id,
        summary=(
            f"Confirmed {_reviewed_label(one)}"
            if len(facts) == 1
            else f"Confirmed {len(facts)} extracted values"
        ),
        user=user,
        details={
            "fact_ids": [str(f.id) for f in facts],
            "flagged": sum(1 for f in facts if f.flags),
        },
    )
    db.flush()


def override(
    db: Session,
    submission: Submission,
    user: User,
    fact: Fact,
    typed: Any,
    new_value: Any,
    reason: str,
    estimated: bool = False,
) -> None:
    """Replace a fact's value with a reviewer's checked one, with a reason, keeping the
    value first proposed beside it, and write it to the record the fact is about. A value
    the reviewer gives as their own estimate (depth contract T8) is theirs: the fact then
    names them as its source, keeping the reader's provider beside the first value."""
    before = fact.value
    if estimated:
        fact.source_type = FactSource.USER
        fact.source_user_id = user.id
    fact.estimated = estimated
    # The first proposed value is the one kept, however many times it is corrected.
    if fact.status != FactStatus.OVERRIDDEN:
        fact.original_value = before
    fact.value = new_value
    fact.status = FactStatus.OVERRIDDEN
    fact.override_reason = reason.strip()
    fact.reviewed_by_user_id = user.id
    fact.reviewed_at = datetime.now(UTC)
    # A correction is in range (`fields.entered`): a reader's out-of-range flag goes. A
    # negative loss amount stays flagged after a correction; a corrected one is not.
    found = fields.spec_for_fact(fact.subject_type, fact.field)
    if found is not None:
        kept = [
            f
            for f in fact.flags or []
            if not fields.is_out_of_range_flag(f) and f != fields.negative_flag(found[1])
        ]
        fact.flags = kept + fields.doubts(found[1], typed)
    set_typed_value(db, fact, submission, typed)
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="fact.overridden",
        subject_type="fact",
        subject_id=fact.id,
        submission_id=submission.id,
        summary=f"Corrected {_reviewed_label(fact)}",
        user=user,
        details={
            "from": before,
            "to": new_value,
            "reason": fact.override_reason,
            "provider": fact.provider,
            "provider_version": fact.provider_version,
            "estimated": estimated,
        },
    )
