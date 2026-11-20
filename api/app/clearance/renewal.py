"""A renewal's earlier values beside the new ones (contract `RenewalComparisonOut`).

Each value is read from the facts of its own submission, so each side names its own
source: the document and page it was read from, the import that supplied it, or the
person who entered it. Two values differ only when both are known and say different
things; a value one side lacks is shown as unknown and is not counted as a change.
The effective and expiration dates are the terms being compared, not values in them.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import FactSource, FactStatus, Line
from app.extraction import fields
from app.facts import provider_words
from app.models import Document, Fact, Submission, User
from app.schemas import RenewalComparisonOut, RenewalValueOut

LINE_WORDS = {
    Line.GENERAL_LIABILITY.value: "General liability",
    Line.COMMERCIAL_AUTO.value: "Commercial auto",
    Line.WORKERS_COMPENSATION.value: "Workers compensation",
    Line.EXCESS.value: "Excess",
    Line.PROPERTY.value: "Property",
}

# The insured's and the submission's values, in the order they are shown.
_INSURED_FIELDS = (
    "legal_name", "dba", "tax_id", "street", "city", "state", "postal_code", "sic_code",
    "industry_code", "industry_description", "year_established", "annual_revenue",
    "annual_payroll", "employees",
)  # fmt: skip
_SUBMISSION_FIELDS = ("lines", "prior_carrier")
# Not compared: they say which term each submission is for.
_TERM_FIELDS = {"effective_date", "expiration_date", "is_renewal"}


@dataclass(frozen=True)
class _Value:
    value: Any
    source: str


def _source(fact: Fact, documents: dict[uuid.UUID, str], people: dict[uuid.UUID, str]) -> str:
    if fact.source_type == FactSource.DOCUMENT and fact.document_id:
        where = documents.get(fact.document_id, "a document")
        if fact.cell:
            where += f", cell {fact.cell}"
        elif fact.page:
            where += f", page {fact.page}"
    elif fact.source_type == FactSource.USER and fact.source_user_id:
        where = f"entered by {people.get(fact.source_user_id, 'a person')}"
    elif fact.source_type == FactSource.DELIVERY:
        where = f"delivered by {provider_words(fact.provider)}"
    else:
        where = f"from {provider_words(fact.provider)}"
    if fact.status == FactStatus.CONFIRMED:
        where += ", confirmed"
    elif fact.status == FactStatus.OVERRIDDEN:
        where += ", corrected"
    return where


def _values(db: Session, submission: Submission) -> dict[tuple[str, str], _Value]:
    facts = db.scalars(
        select(Fact).where(
            Fact.organisation_id == submission.organisation_id,
            Fact.submission_id == submission.id,
            Fact.subject_type.in_(("insured", "submission")),
        )
    ).all()
    document_ids = {f.document_id for f in facts if f.document_id}
    user_ids = {f.source_user_id for f in facts if f.source_user_id}
    documents: dict[uuid.UUID, str] = {}
    if document_ids:
        found = select(Document.id, Document.filename).where(
            Document.organisation_id == submission.organisation_id, Document.id.in_(document_ids)
        )
        documents = {row[0]: row[1] for row in db.execute(found).all()}
    people = (
        dict(
            db.execute(
                select(User.id, User.name).where(
                    User.organisation_id == submission.organisation_id, User.id.in_(user_ids)
                )
            ).all()
        )
        if user_ids
        else {}
    )
    return {
        (f.subject_type, f.field): _Value(f.value, _source(f, documents, people))
        for f in facts
        if f.value is not None
    }


def _label(subject: str, field: str) -> str:
    found = fields.spec_for_fact(subject, field)
    spec_label = found[1].label if found else field.replace("_", " ").capitalize()
    if field.startswith("requested_coverage."):
        line = field.split(".")[1]
        return f"{LINE_WORDS.get(line, line)}: {spec_label.lower()}"
    return spec_label


def _number(value: Any) -> Decimal | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def _differs(subject: str, field: str, earlier: Any, now: Any) -> bool:
    if earlier is None or now is None:
        return False
    if isinstance(earlier, list) and isinstance(now, list):
        return sorted(map(str, earlier)) != sorted(map(str, now))
    found = fields.spec_for_fact(subject, field)
    if found is not None:
        spec = found[1]
        try:
            return not fields.same(spec, fields.coerce(spec, earlier), fields.coerce(spec, now))
        except (ValueError, TypeError):
            pass
    a, b = _number(earlier), _number(now)
    if a is not None and b is not None:
        return a != b
    return str(earlier).strip().casefold() != str(now).strip().casefold()


def _keys(
    earlier: dict[tuple[str, str], _Value], now: dict[tuple[str, str], _Value]
) -> list[tuple[str, str]]:
    keys = [("insured", f) for f in _INSURED_FIELDS] + [
        ("submission", f) for f in _SUBMISSION_FIELDS
    ]
    order = list(LINE_WORDS)

    def by_line(key: tuple[str, str]) -> tuple[int, str]:
        line = key[1].split(".")[1]
        return (order.index(line) if line in order else len(order), key[1])

    coverage = sorted(
        {
            k
            for k in (*earlier, *now)
            if k[0] == "submission" and k[1].startswith("requested_coverage.")
        },
        key=by_line,
    )
    extra = sorted(
        k
        for k in (*earlier, *now)
        if k not in keys and k not in coverage and k[1] not in _TERM_FIELDS
        and k[0] == "insured"
    )  # fmt: skip
    return keys + coverage + extra


def compare(db: Session, submission: Submission, earlier: Submission) -> RenewalComparisonOut:
    before, after = _values(db, earlier), _values(db, submission)
    rows = []
    for subject, field in _keys(before, after):
        old, new = before.get((subject, field)), after.get((subject, field))
        if old is None and new is None:
            continue
        rows.append(
            RenewalValueOut(
                field=f"{subject}.{field}",
                label=_label(subject, field),
                earlier=old.value if old else None,
                earlier_source=old.source if old else None,
                now=new.value if new else None,
                now_source=new.source if new else None,
                differs=_differs(
                    subject, field, old.value if old else None, new.value if new else None
                ),
            )
        )
    return RenewalComparisonOut(
        earlier_submission_id=earlier.id,
        values=rows,
        changed=sum(1 for r in rows if r.differs),
    )


def types(comparison: RenewalComparisonOut) -> dict[str, str]:
    """Each compared field's type in the field schema, so a screen can show its value."""
    found: dict[str, str] = {}
    for row in comparison.values:
        subject, _, name = row.field.partition(".")
        spec = fields.spec_for_fact(subject, name)
        found[row.field] = spec[1].type if spec else "text"
    return found


def largest(comparison: RenewalComparisonOut, count: int = 3) -> list[str]:
    """The changes to name first: amounts and counts by how far they moved (as a share
    of the earlier value), then the other changes in the order they are shown."""
    moved: list[tuple[Decimal, int, str]] = []
    others: list[str] = []
    for index, row in enumerate(comparison.values):
        if not row.differs:
            continue
        subject, _, name = row.field.partition(".")
        found = fields.spec_for_fact(subject, name)
        amount = found is not None and found[1].type in ("money", "number", "integer")
        a, b = _number(row.earlier), _number(row.now)
        if amount and name != "year_established" and a is not None and b is not None and a != 0:
            moved.append((abs(b - a) / abs(a), index, row.field))
        else:
            others.append(row.field)
    ranked = [field for _, _, field in sorted(moved, key=lambda m: (-m[0], m[1]))]
    return (ranked + others)[:count]
