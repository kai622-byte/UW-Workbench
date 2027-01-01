"""What still holds of the checks on the papers. Keep the original readings on file."""

from __future__ import annotations

import hashlib
import uuid
from collections import defaultdict
from collections.abc import Callable, Iterable
from datetime import date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock
from app.clearance.sanctions import ATTENTION as SANCTIONS
from app.clearance.wording import date_words
from app.enums import AskItemKind, ReceivedBy, Stage
from app.models import ActivityEvent, AskItem, Document, LossPeriod, Submission
from app.property.records import without_address

Note = dict[str, Any]
BY_LINE = "loss_run_not_by_line"
_STANDS = (Stage.READY_FOR_RATING, Stage.BOUND, Stage.LOST, Stage.WITHDRAWN)


def uncovered(file: Submission, covered: set[str]) -> list[str]:
    return [line for line in file.lines if line not in file.dropped and line not in covered]


def by_person[K](items: Iterable[AskItem], key: Callable[[AskItem], K]) -> dict[K, AskItem]:
    """Only the newest request for the same thing can still carry a mark."""
    latest = {key(i): i for i in sorted(items, key=lambda i: (i.created_at, i.updated_at, i.id))}
    return {k: i for k, i in latest.items() if i.received_by == ReceivedBy.PERSON}


def marked_by_hand(day: date, *, plural: bool = False) -> str:
    what = "them" if plural else "it"
    start = "Marked" if plural else "marked"
    return (
        f"{start} as received {date_words(day)} by a person. The file still does not have {what}."
    )


def _current(db: Session, files: list[Submission]) -> dict[uuid.UUID, list[Note]]:
    """The notes that hold, in review order, for one organisation. One that a person's mark
    has settled calls nobody and says so (`settled`): every reader takes that from here."""
    result = {s.id: s.attention or [] for s in files}
    ids = {sid for sid, notes in result.items() if any(n.get("code") == BY_LINE for n in notes)}
    if not ids:
        return result
    covered: dict[uuid.UUID, set[str]] = defaultdict(set)
    for sid, line in db.execute(
        select(LossPeriod.submission_id, LossPeriod.line).where(
            LossPeriod.organisation_id == files[0].organisation_id,
            LossPeriod.submission_id.in_(ids),
        )
    ):
        covered[sid].add(line)
    org = files[0].organisation_id
    marks = by_person(
        db.scalars(
            select(AskItem).where(
                AskItem.organisation_id == org,
                AskItem.submission_id.in_(ids),
                AskItem.kind == AskItemKind.LOSS_RUN_BY_LINE,
            )
        ),
        lambda i: i.submission_id,
    )
    later: dict[uuid.UUID, set[str]] = defaultdict(set)
    if marks:
        # updated_at stands for when a paper came onto the file, including a later
        # placement. Any further write to either row moves this comparison.
        for owner, name, when in db.execute(
            select(Document.submission_id, Document.filename, Document.updated_at).where(
                Document.organisation_id == org, Document.submission_id.in_(marks.keys())
            )
        ):
            if owner is not None and when > marks[owner].updated_at:
                later[owner].add(name)
    for file in files:
        sid = file.id
        if sid not in ids:
            continue
        left = uncovered(file, covered[sid])
        mark = marks.get(sid)
        kept = []
        for note in result[sid]:
            if note.get("code") == BY_LINE:
                if not left:
                    continue
                text = note["message"]
                came_later = any(text.startswith(f"{n}: ") for n in later[sid])
                if mark and mark.received_on and not came_later:
                    extra = marked_by_hand(mark.received_on, plural=True)
                    note = {**note, "message": f"{text}. {extra}", "settled": True}
            kept.append(note)
        result[sid] = kept
    return result


def counted(db: Session, files: list[Submission]) -> dict[uuid.UUID, list[Note]]:
    """Those that call somebody. A hand-off settles them all but a sanctions match; what
    comes after it is news of its own (`app.tick.returned`)."""
    found = _current(db, files)
    for file in files:
        if file.stage == Stage.READY_FOR_RATING:
            found[file.id] = [n for n in found[file.id] if n.get("code") == SANCTIONS]
    return {sid: [n for n in notes if not n.get("settled")] for sid, notes in found.items()}


def of(db: Session, submission: Submission) -> list[Note]:
    """All of a file's, the settled ones last. After a hand-off a warning about a paper stays
    to read; one about a value stands beside the hand-off and in the log, unless it changed
    again. Which papers' were settled, the hand-off's own list says: they carry no time."""
    found = _current(db, [submission])[submission.id]
    if found and (event := last_hand_off(db, submission, stands=True)):
        listed = {line.get("same") for line in (event.details or {}).get("settled", [])}
        day = event.occurred_at.astimezone(clock.zone(db, submission.organisation_id)).date()
        kept = []
        for note in found:
            changed = [datetime.fromisoformat(c["at"]) for c in note.get("changed") or []]
            text = note["message"]
            settled = max(changed) <= event.occurred_at if changed else same(text) in listed
            if settled and note["code"] == "decision_may_not_hold":
                continue
            text = f"{text} · settled by the hand-off on {date_words(day)}"
            kept.append({**note, "message": text, "settled": True} if settled else note)
        found = kept
    return sorted(found, key=lambda n: bool(n.get("settled")))


def changes(file: Submission) -> list[dict[str, Any]]:
    """The last change of each value a decision read, as `app.decisions` noted it."""
    return [change for note in file.attention or [] for change in note.get("changed") or []]


def same(message: str) -> str:
    """Knows a warning again without keeping its words, which can name a paper, and also once
    a deletion took the address out of them."""
    return hashlib.sha256(without_address(message).encode()).hexdigest()[:16]


def last_hand_off(db: Session, file: Submission, stands: bool = False) -> ActivityEvent | None:
    """If it has to stand, none once the file went back to work after it. An outcome, also
    "withdrawn", leaves it standing."""
    kind = ActivityEvent.action == "handoff.handed_off"
    if stands:
        kind |= ActivityEvent.details["to_stage"].astext.not_in(_STANDS)
    last = db.scalar(
        select(ActivityEvent)
        .where(
            ActivityEvent.organisation_id == file.organisation_id,
            ActivityEvent.submission_id == file.id,
            kind,
        )
        .order_by(ActivityEvent.occurred_at.desc())
        .limit(1)
    )
    return last if last and last.action == "handoff.handed_off" else None
