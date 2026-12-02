"""The Named insureds topic (depth contract 4.2, `docs/screens.md` section 12): every
organisation the submission asks to cover, under the first named insured, each with how it
is related, its operations and state, and where that was read.

The list is "supplied" when a schedule of named insureds arrived or any organisation other
than the first named insured is held. Otherwise the topic says "not supplied" and the
missing-document check asks for the list (`app.risk.findings`). A person adds, corrects
and removes one through the shared rows (`app.rows`) and the value review.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import measures
from app.enums import DocumentType, NamedInsuredRelation
from app.models import Document, NamedInsured, Submission
from app.risk.exposure import _Lookup
from app.risk.schemas import NamedInsuredNodeOut, NamedInsuredsOut

RELATION_WORDS = {
    NamedInsuredRelation.FIRST_NAMED: "first named insured",
    NamedInsuredRelation.SUBSIDIARY: "subsidiary",
    NamedInsuredRelation.AFFILIATE: "affiliate",
    NamedInsuredRelation.PARENT: "parent",
    NamedInsuredRelation.JOINT_VENTURE: "joint venture",
    NamedInsuredRelation.TRADING_NAME: "trading name",
    NamedInsuredRelation.OTHER: "other",
}


def _schedule_arrived(db: Session, submission: Submission) -> bool:
    return (
        db.scalar(
            select(Document.id)
            .where(
                Document.organisation_id == submission.organisation_id,
                Document.submission_id == submission.id,
                Document.type == DocumentType.NAMED_INSURED_SCHEDULE,
            )
            .limit(1)
        )
        is not None
    )


def supplied(db: Session, submission: Submission) -> bool:
    """Whether the list of named insureds was supplied: a schedule arrived, or any
    organisation other than the first named insured is held (removed ones too: a person
    removed them from a list that was given)."""
    if _schedule_arrived(db, submission):
        return True
    return any(n.relation != NamedInsuredRelation.FIRST_NAMED for n in submission.named_insureds)


def view(db: Session, submission: Submission) -> NamedInsuredsOut:
    lookup = _Lookup.load(db, submission)
    held = list(submission.named_insureds)
    first = next(
        (
            n
            for n in held
            if n.relation == NamedInsuredRelation.FIRST_NAMED and n.removed_at is None
        ),
        None,
    )
    ids = {n.id for n in held}

    def node(n: NamedInsured) -> NamedInsuredNodeOut:
        # An organisation names whom it sits under; otherwise it sits under the first.
        parent = n.under_named_insured_id if n.under_named_insured_id in ids else None
        if parent is None and first is not None and n is not first:
            parent = first.id
        return NamedInsuredNodeOut(
            id=n.id,
            name=n.name,
            relation=NamedInsuredRelation(n.relation),
            relation_words=RELATION_WORDS[NamedInsuredRelation(n.relation)],
            relation_note=n.relation_note,
            operations=n.operations,
            state=n.state,
            tax_id=n.tax_id,
            under=parent,
            depth=0,
            source=lookup.source("named_insured", n.id, ("name", "relation")),
            proposed=[
                field
                for field, fact in lookup.row("named_insured", n.id).items()
                if str(fact.status) == "proposed"
            ],
            removed_at=n.removed_at,
            removed_reason=n.removed_reason,
        )

    nodes = {n.id: node(n) for n in held}
    children: dict[uuid.UUID | None, list[NamedInsuredNodeOut]] = {}
    for n in nodes.values():
        children.setdefault(n.under, []).append(n)
    ordered: list[NamedInsuredNodeOut] = []

    def walk(parent: uuid.UUID | None, depth: int, seen: set[uuid.UUID]) -> None:
        for child in sorted(
            children.get(parent, []),
            key=lambda c: (
                c.relation != NamedInsuredRelation.FIRST_NAMED,
                c.removed_at is not None,
                c.name,
            ),
        ):
            if child.id in seen:
                continue
            seen.add(child.id)
            ordered.append(child.model_copy(update={"depth": depth}))
            walk(child.id, depth + 1, seen)

    seen: set[uuid.UUID] = set()
    walk(None, 0, seen)
    # Anything left in a loop of "under" sits at the top, so nothing is lost.
    ordered += [n for n in nodes.values() if n.id not in seen]
    present = measures.present(held)
    return NamedInsuredsOut(
        supplied=supplied(db, submission),
        schedule_arrived=_schedule_arrived(db, submission),
        count=len(present),
        first_named=first.name if first else None,
        first_named_id=first.id if first else None,
        nodes=ordered,
    )
