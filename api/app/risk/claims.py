"""The claims table: each claim with the place it was read from, and what a person may
do to the loss history (contract P26).

Excluding a claim, or including it again, takes a reason and writes a fact for
`excluded` naming the person, so it goes through `fact_changed` like any other changed
value. A claim added by hand goes through the contract's `add_record`. After either,
triage scores again under the versions the submission was triaged under, so the
calculated values the rules read follow the change.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import activity, facts
from app.enums import FactSource, FactStatus, Stage
from app.extraction import fields
from app.models import Document, Fact, Loss, Submission, User

# The claim's values, in the order they say most about where a claim sits on the page.
_ANCHOR_FIELDS = ("claim_number", "date_of_loss", "date_reported", "paid", "reserved")
_RERUN_STAGES = (Stage.TRIAGED, Stage.IN_REVIEW)


class Refused(ValueError):
    """Why a change to the loss history cannot be made, in words for the person."""


@dataclass
class Source:
    """Where a claim came from: a place in a document, a delivery, or a person."""

    kind: str  # "document", "delivery", "provider", "person", "unknown"
    label: str
    document_id: uuid.UUID | None = None
    filename: str | None = None
    page: int | None = None
    quote: str | None = None
    cell: str | None = None
    anchors: list[str] = field(default_factory=list)


def _source(claim_facts: list[Fact], documents: dict[uuid.UUID, Document],
            people: dict[uuid.UUID, str]) -> Source:  # fmt: skip
    by_field = {f.field: f for f in claim_facts}
    lead = next((by_field[n] for n in _ANCHOR_FIELDS if n in by_field), None)
    lead = lead or (claim_facts[0] if claim_facts else None)
    if lead is None:
        return Source("unknown", "unknown")
    if lead.source_type == FactSource.DOCUMENT and lead.document_id in documents:
        document = documents[lead.document_id]
        where = f" {lead.cell}" if lead.cell else f" p{lead.page}" if lead.page else ""
        anchors = [
            f.quote
            for n in _ANCHOR_FIELDS
            if (f := by_field.get(n)) is not None and f.quote and f is not lead
        ]
        return Source(
            "document",
            f"{document.filename}{where}",
            document.id,
            document.filename,
            lead.page,
            lead.quote,
            lead.cell,
            anchors,
        )
    if lead.source_type == FactSource.DELIVERY:
        return Source("delivery", f"Delivered by {lead.provider or 'an outside product'}")
    if lead.source_type == FactSource.USER:
        who = people.get(lead.source_user_id) if lead.source_user_id else None
        return Source("person", f"Added by {who or 'a person'}")
    if lead.source_type == FactSource.PROVIDER and lead.provider:
        if "synthetic" in lead.provider:
            words = facts.provider_words(lead.provider)
            return Source("provider", words[0].upper() + words[1:])
        version = f" {lead.provider_version}" if lead.provider_version else ""
        return Source("provider", f"{lead.provider}{version}, no document")
    return Source("unknown", "unknown")


@dataclass
class ClaimRow:
    claim: Loss
    source: Source
    excluded_by: str | None
    # Values a person has not yet confirmed, by field.
    proposed: list[str]


def rows(db: Session, submission: Submission) -> list[ClaimRow]:
    """Every claim on the submission, excluded ones included, each with its source."""
    from app.models import User as UserModel

    claims = list(submission.losses)
    if not claims:
        return []
    found = db.scalars(
        select(Fact).where(
            Fact.organisation_id == submission.organisation_id,
            Fact.submission_id == submission.id,
            Fact.subject_type == "loss",
        )
    ).all()
    by_claim: dict[uuid.UUID, list[Fact]] = {}
    for fact in found:
        by_claim.setdefault(fact.subject_id, []).append(fact)
    document_ids = {f.document_id for f in found if f.document_id}
    documents = {
        d.id: d
        for d in db.scalars(
            select(Document).where(
                Document.organisation_id == submission.organisation_id,
                Document.id.in_(document_ids),
            )
        )
    }
    user_ids = {f.source_user_id for f in found if f.source_user_id} | {
        c.excluded_by_user_id for c in claims if c.excluded_by_user_id
    }
    people = {
        u.id: u.name
        for u in db.scalars(
            select(UserModel).where(
                UserModel.organisation_id == submission.organisation_id,
                UserModel.id.in_(user_ids),
            )
        )
    }
    result = []
    for claim in claims:
        claim_facts = [f for f in by_claim.get(claim.id, []) if f.field != "excluded"]
        result.append(
            ClaimRow(
                claim=claim,
                source=_source(claim_facts, documents, people),
                excluded_by=people.get(claim.excluded_by_user_id)
                if claim.excluded_by_user_id
                else None,
                proposed=sorted({f.field for f in claim_facts if f.status == FactStatus.PROPOSED}),
            )
        )
    return result


# -- search and sort, done here so the screen does neither ------------------------------

SORT_KEYS = (
    "claim_number",
    "line",
    "date_of_loss",
    "status",
    "paid",
    "reserved",
    "incurred",
    "source",
    "description",
)


def claim_of(db: Session, submission: Submission, loss_id: uuid.UUID) -> Loss | None:
    """A claim on the submission, by id; None when there is none."""
    claim: Loss | None = db.scalar(
        select(Loss).where(
            Loss.id == loss_id,
            Loss.submission_id == submission.id,
            Loss.organisation_id == submission.organisation_id,
        )
    )
    return claim


def _text(row: ClaimRow) -> str:
    c = row.claim
    parts = [
        c.claim_number,
        c.description,
        c.carrier,
        c.line.value.replace("_", " ") if c.line else None,
        c.status.value if c.status else None,
        row.source.label,
        c.excluded_reason,
    ]
    # Dates as stored and as shown ("2025-03-14", "Mar 14, 2025"); amounts with and
    # without their commas, so what is on screen can be searched.
    for day in (c.date_of_loss, c.date_reported):
        if day is not None:
            parts += [day.isoformat(), f"{day:%b} {day.day}, {day.year}"]
    for amount in (c.paid, c.reserved, c.incurred):
        if amount is not None:
            parts += [f"{amount:.0f}", f"{amount:,.0f}", f"${amount:,.0f}"]
    return " ".join(p for p in parts if p).lower()


def _key(row: ClaimRow, sort: str) -> Any:
    c = row.claim
    value: Any = {
        "claim_number": c.claim_number,
        "line": c.line.value if c.line else None,
        "date_of_loss": c.date_of_loss,
        "status": c.status.value if c.status else None,
        "paid": c.paid,
        "reserved": c.reserved,
        "incurred": c.incurred,
        "source": row.source.label,
        "description": c.description,
    }[sort]
    return value


def search_and_sort(
    found: list[ClaimRow], q: str | None, sort: str, descending: bool
) -> list[ClaimRow]:
    words = (q or "").lower().split()
    kept = [r for r in found if all(w in _text(r) for w in words)]
    # A missing value sorts last whichever way the column is sorted: it is not zero.
    known = [r for r in kept if _key(r, sort) is not None]
    unknown = [r for r in kept if _key(r, sort) is None]
    known.sort(key=lambda r: (_key(r, sort), r.claim.claim_number or ""), reverse=descending)
    unknown.sort(key=lambda r: r.claim.claim_number or "")
    return known + unknown


# -- what a person does to the loss history ----------------------------------------------


def _reason(reason: str | None) -> str:
    text = (reason or "").strip()
    if not text:
        raise Refused("A reason is required")
    return text


def _rescore(db: Session, submission: Submission, user: User) -> None:
    """Triage scores again on the changed loss history, under the versions it was
    triaged under (it owns the score; this only asks)."""
    if submission.stage not in _RERUN_STAGES:
        return
    from app.triage import run

    db.flush()
    db.expire(submission, ["losses"])
    run.rerun_kept(db, submission, user)


def set_excluded(
    db: Session, submission: Submission, claim: Loss, user: User, excluded: bool,
    reason: str | None,
) -> None:  # fmt: skip
    """Exclude a claim from the loss history, or include it again, with a reason."""
    text = _reason(reason)
    if claim.excluded == excluded:
        raise Refused("The claim is already excluded" if excluded else "The claim is included")
    now = datetime.now(UTC)
    claim.excluded = excluded
    claim.excluded_reason = text if excluded else None
    claim.excluded_by_user_id = user.id if excluded else None
    claim.excluded_at = now if excluded else None
    fact = db.scalar(
        select(Fact).where(
            Fact.organisation_id == submission.organisation_id,
            Fact.submission_id == submission.id,
            Fact.subject_type == "loss",
            Fact.subject_id == claim.id,
            Fact.field == "excluded",
        )
    )
    if fact is None:
        fact = Fact(
            organisation_id=submission.organisation_id,
            submission_id=submission.id,
            subject_type="loss",
            subject_id=claim.id,
            field="excluded",
            source_type=FactSource.USER,
            confidence=Decimal(1),
            flags=[],
        )
        db.add(fact)
    fact.value = excluded
    fact.source_user_id = user.id
    fact.status = FactStatus.CONFIRMED
    fact.reviewed_by_user_id = user.id
    fact.reviewed_at = now
    db.flush()
    name = claim.claim_number or "(no number)"
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="claim.excluded" if excluded else "claim.included",
        subject_type="loss",
        subject_id=claim.id,
        submission_id=submission.id,
        summary=(
            f"Excluded claim {name} from the loss history: {text}"
            if excluded
            else f"Included claim {name} in the loss history again: {text}"
        ),
        user=user,
        details={"claim_number": claim.claim_number, "excluded": excluded, "reason": text},
    )
    _rescore(db, submission, user)


ADDABLE = ("claim_number", "line", "date_of_loss", "date_reported", "status", "paid",
           "reserved", "description", "policy_period_start", "policy_period_end")  # fmt: skip


def add_claim(db: Session, submission: Submission, user: User, values: dict[str, Any]) -> Loss:
    """Add a claim by hand through the contract's `add_record`: each value a fact naming
    the person. An amount left out is missing, not zero."""
    unknown = sorted(set(values) - set(ADDABLE))
    if unknown:
        raise Refused(f"A claim has no field {unknown[0]}")
    number = str(values.get("claim_number") or "").strip()
    if number and any(
        (c.claim_number or "").strip().lower() == number.lower() for c in submission.losses
    ):
        raise Refused(f"Claim {number} is already on this submission")
    try:
        claim: Loss = facts.add_record(db, submission, "claims", values, user)
    except facts.ValueRefused as exc:
        raise Refused(str(exc)) from None
    _rescore(db, submission, user)
    return claim


def label_of(name: str) -> str:
    spec = fields.CLAIMS.field(name)
    return spec.label if spec else name.replace("_", " ").capitalize()


def iso(value: date | None) -> str | None:
    return value.isoformat() if value else None
