"""The prepared ask (depth contract 4.2, `ask_item`): the list of what is missing, worked
out by code, as it was asked of the broker.

What is missing: the fields the rules need, a line's governing state, loss run years, a
loss run not by line of business, missing documents, and the list of named insureds
(`app.risk.findings`). It is written as `ask_item` rows when a draft is made
(`app.risk.drafts`). An item is ticked off when what it names arrives, by email, by a
delivery or by a person. A change of value or a paper read prompts another check of
what is still missing. Nothing is sent.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app import activity, clock
from app.decisions import FactChange
from app.enums import (
    ActorType,
    AskItemKind,
    DocumentType,
    FactSource,
    Line,
    NamedInsuredRelation,
    ReceivedBy,
)
from app.intake import notes
from app.intake.checks import DocumentValues
from app.intake.extraction_runs import read_from, typed_values
from app.models import AskItem, Document, Fact, IngestionDelivery, Submission, User
from app.risk import findings as risk_findings
from app.risk.grid import loss_grid
from app.triage.score import current_score

ACTOR = "the prepared ask"


@dataclass(frozen=True)
class Missing:
    """One thing missing now, as an ask item would name it."""

    kind: AskItemKind
    label: str
    field: str | None
    line: Line | None
    # A note about it calls somebody, so an earlier mark does not end the request.
    calls: bool = False

    @property
    def key(self) -> tuple[str, str | None, str | None, str]:
        return _identity(self.kind, self.field, self.line, self.label)


def _identity(kind: AskItemKind | str, field: str | None, line: Line | str | None,
              label: str) -> tuple[str, str | None, str | None, str]:  # fmt: skip
    """What an item names: its field or document and line. Its wording counts only where
    nothing else tells two apart (a loss run year), so reworded labels tick nothing off."""
    kind = AskItemKind(kind)
    return (
        kind.value,
        field,
        str(line.value if isinstance(line, Line) else line) if line else None,
        label if kind == AskItemKind.LOSS_RUN_YEAR else "",
    )


def _key(item: AskItem) -> tuple[str, str | None, str | None, str]:
    return _identity(item.kind, item.field, item.line, item.label)


def missing(db: Session, submission: Submission) -> list[Missing]:
    """What the broker would be asked for now, in the order the findings list it."""
    found = risk_findings.findings(
        db, submission, current_score(db, submission), loss_grid(submission)
    )
    out: list[Missing] = []
    for item in found.missing:
        line = Line(item.line) if item.line else None
        if item.kind in ("field", "governing_state"):
            out.append(Missing(AskItemKind.FIELD, item.label, item.field, line))
        elif item.kind == "loss_run_year":
            out.append(Missing(AskItemKind.LOSS_RUN_YEAR, item.label, None, line))
        # A value read but not confirmed is the underwriter's to check, not the broker's.
    for item in found.documents:
        line = Line(item.line) if item.line else None
        if item.field == DocumentType.NAMED_INSURED_SCHEDULE.value:
            out.append(Missing(AskItemKind.NAMED_INSUREDS, item.label, item.field, None))
        else:
            out.append(Missing(AskItemKind.DOCUMENT, item.label, item.field, line))
    by_line = [n for n in notes.of(db, submission) if n.get("code") == notes.BY_LINE]
    if by_line:
        out.append(
            Missing(
                AskItemKind.LOSS_RUN_BY_LINE,
                "Loss runs by line of business, with the policy periods for each line",
                "loss_run",
                None,
                calls=any(not n.get("settled") for n in by_line),
            )
        )
    return out


def marked(items: list[AskItem], missing: list[Missing]) -> dict[uuid.UUID, AskItem]:
    """The marks that end a request for what the file still lacks."""
    lacks = {m.key for m in missing if not m.calls}
    return {i.id: i for k, i in notes.by_person(items, _key).items() if k in lacks}


def to_request(missing: list[Missing], marks: dict[uuid.UUID, AskItem]) -> list[Missing]:
    ended = {_key(i) for i in marks.values()}
    return [m for m in missing if m.key not in ended]


def words(submission: Submission, item: AskItem) -> str:
    if item.kind == AskItemKind.LOSS_RUN_BY_LINE and item.received_on is None:
        left = notes.uncovered(submission, {p.line for p in submission.loss_periods})
        if left and len(left) < len(set(submission.lines) - submission.dropped):
            names = [risk_findings.line_label(line).lower() for line in left]
            lines = " and ".join([", ".join(names[:-1]), names[-1]]) if len(names) > 1 else names[0]
            return f"Loss runs by line of business: still missing for {lines}"
    return item.label


def open_items(db: Session, submission: Submission) -> list[AskItem]:
    return list(
        db.scalars(
            select(AskItem)
            .where(
                AskItem.organisation_id == submission.organisation_id,
                AskItem.submission_id == submission.id,
                AskItem.received_on.is_(None),
            )
            .order_by(AskItem.created_at, AskItem.label)
        )
    )


def all_items(db: Session, submission: Submission) -> list[AskItem]:
    return list(
        db.scalars(
            select(AskItem)
            .where(
                AskItem.organisation_id == submission.organisation_id,
                AskItem.submission_id == submission.id,
            )
            .order_by(AskItem.received_on.is_not(None), AskItem.created_at, AskItem.label)
        )
    )


def ask(db: Session, submission: Submission, wanted: list[Missing]) -> list[AskItem]:
    """The open ask items for `wanted`: those already asked stay as they were, the rest
    are written now, asked today."""
    today = clock.today(db, submission.organisation_id)
    existing = all_items(db, submission)
    held = {_key(i): i for i in existing if i.received_on is None}
    items: list[AskItem] = []
    for want in to_request(wanted, marked(existing, wanted)):
        item = held.get(want.key)
        if item is None:
            item = AskItem(
                organisation_id=submission.organisation_id,
                submission_id=submission.id,
                kind=want.kind,
                label=want.label,
                field=want.field,
                line=want.line,
                asked_on=today,
            )
            db.add(item)
            held[want.key] = item
        items.append(item)
    db.flush()
    return items


def _loss_runs_for(submission: Submission, item: AskItem) -> set[uuid.UUID]:
    """Periods or claims on the requested line. Only a period proves coverage of a year."""
    lines = {item.line} if item.line else set(submission.lines) - submission.dropped
    periods = [p for p in submission.loss_periods if p.line in lines]
    if item.kind == AskItemKind.LOSS_RUN_YEAR:
        grid = loss_grid(submission)
        for year in grid.years if grid else []:
            if item.label.endswith(f" {year.label}"):
                return {
                    p.id for p in periods if p.period_start < year.end and p.period_end > year.start
                }
        return set()
    return {p.id for p in periods} | {c.id for c in submission.losses if c.line in lines}


def _received_by(db: Session, submission: Submission, item: AskItem) -> ReceivedBy | None:
    """A loss run must have come onto the file since the question. Every write to the
    document row sets updated_at, including tying a previously unsorted email to the file.
    Deleting another email can rewrite a fact without changing its document."""
    if item.line and (item.line in submission.dropped or item.line not in submission.lines):
        return None
    query = select(Fact).where(
        Fact.organisation_id == submission.organisation_id,
        Fact.submission_id == submission.id,
        Fact.updated_at >= item.created_at,
    )
    recent = select(Document.id).where(
        Document.organisation_id == submission.organisation_id,
        Document.submission_id == submission.id,
        Document.updated_at >= item.created_at,
    )
    if item.kind == AskItemKind.FIELD:
        query = query.where(Fact.field == item.field)
    elif (
        item.kind in (AskItemKind.LOSS_RUN_YEAR, AskItemKind.LOSS_RUN_BY_LINE)
        or item.field == DocumentType.LOSS_RUN
    ):
        ids = _loss_runs_for(submission, item)
        recent = recent.where(Document.type == DocumentType.LOSS_RUN)
        if ids and (run_ids := set(db.scalars(recent))):
            # A repeated reading leaves the facts on the earlier paper.
            periods, losses = submission.loss_periods, submission.losses
            ends = {(p.line, p.period_start): p.period_end for p in periods if p.id in ids}
            claims = {(c.line, c.claim_number) for c in losses if c.claim_number and c.id in ids}
            for doc, run in read_from(db, submission):
                if doc.id in run_ids:
                    dv = DocumentValues(doc.id, doc.filename, doc.type, typed_values(run, doc.type))
                    for p in dv.items("loss_periods").values():
                        key = p.get("line"), p.get("period_start")
                        if key in ends and p.get("period_end") and p["period_end"] >= ends[key]:
                            return ReceivedBy.EMAIL
                    for row in dv.items("claims").values():
                        if (row.get("line"), row.get("claim_number")) in claims:
                            return ReceivedBy.EMAIL
        query = query.where(Fact.subject_id.in_(ids), Fact.source_type != FactSource.USER)
    else:
        document = db.scalar(
            select(Document)
            .where(
                Document.organisation_id == submission.organisation_id,
                Document.submission_id == submission.id,
                Document.type == item.field,
            )
            .order_by(Document.created_at.desc())
            .limit(1)
        )
        if document is not None:
            if document.delivery_id:
                return ReceivedBy.DELIVERY
            return ReceivedBy.EMAIL if document.inbound_email_id else None
        if item.kind != AskItemKind.NAMED_INSUREDS:
            return None
        first = NamedInsuredRelation.FIRST_NAMED
        others = [n.id for n in submission.named_insureds if n.relation != first]
        query = query.where(Fact.subject_id.in_(others))
    deliveries = select(IngestionDelivery.id).where(
        IngestionDelivery.organisation_id == submission.organisation_id,
        IngestionDelivery.submission_id == submission.id,
        IngestionDelivery.received_at > item.created_at,
    )
    query = query.where(
        or_(
            Fact.source_type == FactSource.USER,
            (Fact.source_type == FactSource.DOCUMENT) & Fact.document_id.in_(recent),
            # Receipt uses the application clock. Require later creation on the database clock too.
            (Fact.created_at > item.created_at) & Fact.delivery_id.in_(deliveries),
        )
    )
    fact = db.scalar(
        query.order_by(Fact.updated_at.desc().nulls_last(), Fact.created_at.desc()).limit(1)
    )
    if fact is None:
        return None
    if fact.source_type == FactSource.USER:
        return ReceivedBy.PERSON
    if fact.source_type == FactSource.DELIVERY:
        return ReceivedBy.DELIVERY
    return ReceivedBy.EMAIL


def _close(db: Session, item: AskItem, today: date, by: ReceivedBy | None) -> bool:
    """Close an open item once: True only for the call that closed it, so two readers at
    once (two tabs, a read beside the listener) never log it twice."""
    closed = db.execute(
        update(AskItem)
        .where(AskItem.id == item.id, AskItem.received_on.is_(None))
        .values(received_on=today, received_by=by)
        .returning(AskItem.id)
    ).first()
    db.refresh(item, ["received_on", "received_by"])
    return closed is not None


def tick_off(db: Session, submission: Submission) -> list[AskItem]:
    """Close every open item that is no longer missing. With a value or document behind
    it, it was received, and by whom is recorded; with none (the rules stopped reading the
    field, the effective date moved the years), it is no longer missing, and says so: it
    is never recorded as received without evidence."""
    still = {m.key for m in missing(db, submission)}
    today = clock.today(db, submission.organisation_id)
    done: list[AskItem] = []
    for item in open_items(db, submission):
        if _key(item) in still:
            continue
        by = _received_by(db, submission, item)
        if not _close(db, item, today, by):
            continue
        done.append(item)
        received = by is not None
        activity.record(
            db,
            organisation_id=submission.organisation_id,
            action="ask.item_received" if received else "ask.item_not_needed",
            subject_type="ask_item",
            subject_id=item.id,
            submission_id=submission.id,
            summary=(
                f"Received what was asked for: {item.label}"
                if received
                else f"No longer missing, but not received: {item.label}"
            ),
            actor_type=ActorType.SYSTEM,
            actor_label=ACTOR,
            details={"kind": str(item.kind), "received_by": str(by) if by else None},
        )
    return done


def mark_received(db: Session, submission: Submission, item: AskItem, user: User,
                  today: date | None = None) -> None:  # fmt: skip
    """A person ticks an item off by hand: it arrived some other way."""
    day = today or clock.today(db, submission.organisation_id)
    if not _close(db, item, day, ReceivedBy.PERSON):
        return
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="ask.item_received",
        subject_type="ask_item",
        subject_id=item.id,
        submission_id=submission.id,
        summary=f"Marked as received: {item.label}",
        user=user,
        details={"kind": str(item.kind), "received_by": "person"},
    )


def ask_again(db: Session, submission: Submission, item_id: uuid.UUID, user: User) -> bool:
    marks = marked(all_items(db, submission), missing(db, submission))
    if item_id not in marks:
        return False
    item = marks[item_id]
    item.received_on = item.received_by = None
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        action="ask.item_asked_again",
        subject_type="ask_item",
        subject_id=item.id,
        summary=f"Asked for again: {item.label}",
        user=user,
    )
    return True


def on_paper(db: Session, submission: Submission, payload: None) -> None:
    """A repeated value brings no change of fact, but its paper may answer a request."""
    if open_items(db, submission):
        tick_off(db, submission)


def on_facts(db: Session, submission: Submission, changes: list[FactChange]) -> None:
    """Listener (`FACT_LISTENERS`): a changed value may bring what an item asked for."""
    if any(c.value_changed for c in changes) and open_items(db, submission):
        tick_off(db, submission)
