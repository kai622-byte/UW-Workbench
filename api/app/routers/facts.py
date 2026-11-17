"""Facts: what was extracted, where from, and a person's confirmation or correction."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app import activity, workflow
from app import facts as facts_module
from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.enums import Evidence, ExtractionSlot, FactSource, FactStatus
from app.extraction import confidence, fields
from app.models import (
    Building,
    ExtractionRun,
    Fact,
    Insured,
    LiabilityExposure,
    Location,
    Loss,
    LossPeriod,
    Submission,
    User,
    VehicleGroup,
)
from app.routers.submissions import get_submission_or_404
from app.schemas import (
    ConfirmFactsRequest,
    FactCounts,
    FactList,
    FactOut,
    OverrideRequest,
    SlotConfidence,
)
from app.workflow import intake as intake_actions

router = APIRouter(tags=["facts"])

Reader = Annotated[User, Depends(require(Permission.SUBMISSION_READ))]
Reviewer = Annotated[User, Depends(require(Permission.FACT_REVIEW))]

_MODELS: dict[str, type[Any]] = {
    "insured": Insured,
    "submission": Submission,
    "location": Location,
    "building": Building,
    "liability_exposure": LiabilityExposure,
    "loss": Loss,
    "vehicle_group": VehicleGroup,
    "loss_period": LossPeriod,
}
# The order records are listed in on the review screen.
_SUBJECT_ORDER = [
    "insured", "submission", "location", "building", "liability_exposure", "vehicle_group",
    "loss_period", "loss",
]  # fmt: skip


class _Labels:
    """Names each record a fact can be about, and sorts facts the way a person reads them."""

    def __init__(self, db: Session, submission: Submission) -> None:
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
        for position, exposure in enumerate(submission.liability_exposures):
            self._labels[exposure.id] = (position, f"Liability class {exposure.class_code}")
        claims = sorted(
            submission.losses, key=lambda c: (c.date_of_loss or date.min, c.claim_number or "")
        )
        for position, loss in enumerate(claims):
            self._labels[loss.id] = (position, f"Claim {loss.claim_number or '(no number)'}")

    def label(self, fact: Fact) -> str:
        if fact.subject_type == "submission" and fact.field.startswith("requested_coverage."):
            return "Coverage requested"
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


def _fact_out(fact: Fact, labels: _Labels, reviewers: dict[uuid.UUID, str]) -> FactOut:
    found = fields.spec_for_fact(fact.subject_type, fact.field)
    spec = found[1] if found else None
    return FactOut(
        id=fact.id,
        subject_type=fact.subject_type,
        subject_id=fact.subject_id,
        subject_label=labels.label(fact),
        field=fact.field,
        label=spec.label if spec else fact.field.replace("_", " ").capitalize(),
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
    )


def _needs_attention(fact: Fact) -> bool:
    return fact.status == FactStatus.PROPOSED and (
        bool(fact.flags)
        or (fact.source_type == FactSource.DOCUMENT and fact.evidence != Evidence.VERIFIED)
    )


def _fact_list(db: Session, submission: Submission) -> FactList:
    facts = list(db.scalars(select(Fact).where(Fact.submission_id == submission.id)))
    labels = _Labels(db, submission)
    reviewer_ids = {f.reviewed_by_user_id for f in facts if f.reviewed_by_user_id}
    reviewers: dict[uuid.UUID, str] = {}
    if reviewer_ids:
        rows = db.execute(select(User.id, User.name).where(User.id.in_(reviewer_ids))).all()
        reviewers = {row.id: row.name for row in rows}
    facts.sort(key=labels.sort_key)
    counts = FactCounts()
    for fact in facts:
        setattr(counts, fact.status.value, getattr(counts, fact.status.value) + 1)
    return FactList(
        facts=[_fact_out(f, labels, reviewers) for f in facts],
        counts=counts,
        needs_attention=sum(1 for f in facts if _needs_attention(f)),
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


def _get_fact(db: Session, user: User, fact_id: uuid.UUID) -> tuple[Fact, Submission]:
    fact = db.scalar(
        select(Fact).where(Fact.id == fact_id, Fact.organisation_id == user.organisation_id)
    )
    if fact is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fact not found")
    return fact, db.get_one(Submission, fact.submission_id)


def _check(submission: Submission, user: User) -> None:
    reason = workflow.ensure_allowed(submission, user, intake_actions.REVIEW_FACTS)
    if reason is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, reason)


def _set_typed_value(db: Session, fact: Fact, submission: Submission, value: Any) -> None:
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


@router.get("/submissions/{submission_id}/facts")
def list_facts(db: DbSession, user: Reader, submission_id: uuid.UUID) -> FactList:
    """Every fact on the submission with its provenance: document, page or cell, quote,
    the provider and version that read it, what the checks flagged, and its review status."""
    return _fact_list(db, get_submission_or_404(db, user, submission_id))


@router.post("/facts/{fact_id}/confirm")
def confirm_fact(db: DbSession, user: Reviewer, fact_id: uuid.UUID) -> FactList:
    """Accept a proposed value as it stands."""
    fact, submission = _get_fact(db, user, fact_id)
    _check(submission, user)
    if fact.status != FactStatus.PROPOSED:
        raise HTTPException(status.HTTP_409_CONFLICT, f"This value is already {fact.status.value}")
    _confirm(db, submission, user, [fact])
    return _fact_list(db, submission)


@router.post("/submissions/{submission_id}/facts/confirm")
def confirm_facts(
    db: DbSession, user: Reviewer, submission_id: uuid.UUID, body: ConfirmFactsRequest
) -> FactList:
    """Accept several proposed values at once. Values already reviewed are left alone."""
    submission = get_submission_or_404(db, user, submission_id)
    _check(submission, user)
    facts = db.scalars(
        select(Fact).where(
            Fact.submission_id == submission.id,
            Fact.id.in_(body.fact_ids),
            Fact.status == FactStatus.PROPOSED,
        )
    ).all()
    if facts:
        _confirm(db, submission, user, list(facts))
    return _fact_list(db, submission)


def _confirm(db: Session, submission: Submission, user: User, facts: list[Fact]) -> None:
    now = datetime.now(UTC)
    for fact in facts:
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
            f"Confirmed {one.subject_type.replace('_', ' ')} {one.field.replace('_', ' ')}"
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


@router.post("/facts/{fact_id}/override")
def override_fact(
    db: DbSession, user: Reviewer, fact_id: uuid.UUID, body: OverrideRequest
) -> FactList:
    """Replace a value with the reviewer's own, with a reason. The value that was proposed
    is kept beside it."""
    fact, submission = _get_fact(db, user, fact_id)
    _check(submission, user)
    found = fields.spec_for_fact(fact.subject_type, fact.field)
    if found is None and fact.field.startswith("custom."):
        custom = facts_module.custom_spec(db, submission.organisation_id, fact.field)
        found = (custom.group, custom.spec) if custom else None
    typed: Any = body.value
    if found is not None:
        try:
            typed = fields.coerce(found[1], body.value)
        except ValueError as exc:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"Not a valid {found[1].label.lower()}: {exc}",
            ) from exc
        if fact.field == "protection_class" and not 1 <= typed <= 10:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Protection class is 1 to 10"
            )
    elif body.value is None or body.value == "":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Give a value")
    new_value = fields.to_json(typed)
    if new_value == fact.value:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "That is the current value; confirm it instead"
        )

    before = fact.value
    # The first proposed value is the one kept, however many times it is corrected.
    if fact.status != FactStatus.OVERRIDDEN:
        fact.original_value = before
    fact.value = new_value
    fact.status = FactStatus.OVERRIDDEN
    fact.override_reason = body.reason.strip()
    fact.reviewed_by_user_id = user.id
    fact.reviewed_at = datetime.now(UTC)
    _set_typed_value(db, fact, submission, typed)
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="fact.overridden",
        subject_type="fact",
        subject_id=fact.id,
        submission_id=submission.id,
        summary=f"Corrected {fact.subject_type.replace('_', ' ')} {fact.field.replace('_', ' ')}",
        user=user,
        details={
            "from": before,
            "to": new_value,
            "reason": fact.override_reason,
            "provider": fact.provider,
            "provider_version": fact.provider_version,
        },
    )
    db.flush()
    return _fact_list(db, submission)
