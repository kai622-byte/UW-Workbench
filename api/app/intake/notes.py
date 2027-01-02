"""What still holds of the checks on the papers. Keep the original readings on file.

Where papers disagree, the note names the values it is about (record and field, never the
row that holds the value, which a deletion writes anew) and when the paper came. A value is
settled once a person confirms or corrects it after that, or removes its record.
"""

from __future__ import annotations

import hashlib
import re
import uuid
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Iterator, Sequence
from datetime import date, datetime
from typing import Any

from sqlalchemy import ARRAY, Text, Uuid, func, literal, select, union_all
from sqlalchemy.orm import Session

from app import clock, rows
from app.clearance.sanctions import ATTENTION as SANCTIONS
from app.clearance.wording import date_words
from app.enums import AskItemKind, ReceivedBy, Stage
from app.extraction import fields
from app.intake.checks import CROSS_DOCUMENT_PREFIX, Finding, name_key
from app.models import (
    ActivityEvent,
    AskItem,
    Building,
    Document,
    Fact,
    InboundEmail,
    Location,
    LossPeriod,
    Submission,
)
from app.property.records import without_address
from app.rules.values import LINE_LABELS

Note = dict[str, Any]
Value = dict[str, Any]  # a value of the file: its record and field, and what a paper says
Key = tuple[str, str, str]
BY_LINE = "loss_run_not_by_line"
DIFFERS = "paper_differs"
OWN = ("submission", "insured")
_DIFFERS = "differs from the file"
# What a line names first; the rest follow by how many values they have.
_FIRST = (
    "effective_date", "lines", "each_occurrence", "general_aggregate", "products_aggregate",
    "liability_limit", "employers_liability_limit", "limit", "attachment_point",
    "legal_name", "tax_id", "annual_revenue", "annual_payroll",
)  # fmt: skip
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


def value_of(subject_type: str, subject_id: uuid.UUID, field: str, says: Any = None) -> Value:
    return {
        "subject_type": subject_type, "subject_id": str(subject_id), "field": field, "says": says,
    }  # fmt: skip


def key_of(value: Value) -> Key:
    return value["subject_type"], value["subject_id"], value["field"]


def key_of_fact(fact: Fact) -> Key:
    return fact.subject_type, str(fact.subject_id), fact.field


def add_paper(file: Submission, paper: Document, came: datetime, differs: list[Value]) -> None:
    """Keep what a paper says otherwise, one note for each paper. After a deletion a paper is
    compared again, but only where something went: what it said elsewhere stays."""
    others = [n for n in file.attention if n.get("paper") != str(paper.id)]
    values = {key_of(v): v for n in file.attention if n not in others for v in n["values"]}
    values |= {key_of(v): v for v in differs}
    note = {
        "code": DIFFERS, "severity": "error", "message": f"{paper.filename} {_DIFFERS}",
        "fields": [], "paper": str(paper.id), "came": came.isoformat(),
        "values": list(values.values()),
    }  # fmt: skip
    file.attention = [*others, note]


def papers(db: Session, file: Submission) -> list[Note]:
    """The notes of the papers still on the file, each with the name it is told apart by."""
    when = {k: f" ({words})" for k, words in received(db, file.documents).items()}
    names = {str(p.id): p.filename + when.get(p.id, "") for p in file.documents}
    return [
        {**n, "message": f"{names[n['paper']]} {_DIFFERS}"}
        for n in file.attention
        if n.get("paper") in names
    ]


def across(
    file: Submission, finding: Finding, facts: Sequence[Fact], came: dict[str, datetime]
) -> Note:
    """The note for what the check across papers found, with the time of the last paper that
    takes part: one that differs from what the file holds, or the one that value came from.
    One that only agrees does not bring a settled note back."""
    kind, field, number = finding.about or ("", "", None)
    record = {"insured": file.insured_id, "submission": file.id}.get(kind) or next(
        (p.id for p in file.locations if p.number == number), None
    )
    source = next((f for f in facts if (f.subject_id, f.field) == (record, field)), None)
    held = source and name_key(str(source.value))
    part = {p for p, says in finding.said.items() if says is None or name_key(str(says)) != held}
    if source and str(source.document_id) in came:
        part.add(str(source.document_id))
    last = max(came[paper] for paper in part or finding.said)
    note = {**finding.as_dict(), "came": last.isoformat()}
    return note if record is None else {**note, "values": [value_of(kind, record, field)]}


def received(db: Session, papers: Sequence[Document]) -> dict[uuid.UUID, str]:
    """When a paper was received, in words, for those that share their name with another."""
    named = Counter(p.filename for p in papers)
    same = [p for p in papers if named[p.filename] > 1]
    if not same:
        return {}
    org = same[0].organisation_id
    zone, mail = clock.zone(db, org), InboundEmail.__table__.c
    # Asked of the table: in a shared installation the email itself can be hidden from a person
    # who has the file, and the day must not differ by who reads it.
    sent = select(mail.id, mail.received_at).where(
        mail.organisation_id == org, mail.id.in_({p.inbound_email_id for p in same})
    )
    days_of = dict(db.execute(sent).all())
    at = {p.id: days_of.get(p.inbound_email_id, p.created_at).astimezone(zone) for p in same}
    days = Counter((p.filename, at[p.id].date()) for p in same)
    return {p.id: _received(at[p.id], days[p.filename, at[p.id].date()] > 1) for p in same}


_STATED = re.compile(r"(?<= says )\d{4}-\d\d-\d\d(?=;|$| ·)")


def on_screen(message: str) -> str:
    """A note with the dates its papers give written for a person. An agent reads it as it is."""

    def words(found: re.Match[str]) -> str:
        try:
            return date_words(date.fromisoformat(found[0]))
        except ValueError:
            return found[0]

    return _STATED.sub(words, message)


def in_a_remark(value: Any) -> str:
    """What a paper says, as it is stored in the remark: lines by their names, not as a list."""
    return ", ".join(LINE_LABELS[x] for x in value) if isinstance(value, list) else str(value)


def remarks(db: Session, file: Submission, facts: Sequence[Fact]) -> dict[uuid.UUID, list[str]]:
    """The remarks at each value, for a person. Where papers share a name, a remark says when
    its own was received: the one whose note gives this value so, else the only other one."""
    when = received(db, file.documents)
    says = {
        (note["paper"], key_of(v), in_a_remark(v["says"]))
        for note in file.attention if note["code"] == DIFFERS for v in note["values"]
    }  # fmt: skip

    def named(fact: Fact, remark: str) -> list[str]:
        head, _, said = remark.partition(" says ")
        papers = [p for p in file.documents if p.id in when and head.endswith(f"({p.filename})")]
        own = [p for p in papers if (str(p.id), key_of_fact(fact), said) in says]
        other = [p for p in papers if p.id != fact.document_id]
        return [
            f"{head[:-1]}, {when[p.id]}) says {said}"
            for p in own or (other if len(other) == 1 else [])
        ] or [remark]

    return {f.id: [words for flag in f.flags for words in named(f, flag)] for f in facts}


def _received(at: datetime, with_time: bool) -> str:
    words = f"received {date_words(at.date())}"
    return f"{words}, {at:%I:%M %p}".replace(", 0", ", ") if with_time else words


def order(key: Key) -> int:
    """Where a value of the file or its insured stands in a line; every other comes last."""
    last = key[2].rpartition(".")[2]
    return _FIRST.index(last) if key[0] in OWN and last in _FIRST else len(_FIRST)


def _differs(left: list[Value]) -> str:
    """How a paper's line ends: how many values, and the names of the first three kinds."""
    names: Counter[str] = Counter()
    rank: dict[str, int] = {}
    for value in left:
        found = fields.spec_for_fact(value["subject_type"], value["field"])
        name = found[1].label if found else value["field"].rpartition(".")[2].replace("_", " ")
        name = name if name[1:2].isupper() else name[:1].lower() + name[1:]
        names[name] += 1
        rank[name] = min(order(key_of(value)), rank.get(name, len(_FIRST)))
    first = sorted(names, key=lambda n: (rank[n], -names[n]))[:3]
    words = [f"{n} ({names[n]})" if names[n] > 1 else n for n in first]
    if more := len(left) - sum(names[n] for n in first):
        words.append(f"{more} more")
    listed = " and ".join(filter(None, [", ".join(words[:-1]), words[-1]]))
    return f" in {len(left)} value{'s' if len(left) > 1 else ''}: {listed}"


def _unsettled(
    db: Session, files: Sequence[Submission]
) -> Callable[[Submission, Note], list[Value]]:
    """For a note about values, those nobody has settled since its paper came."""
    named = {
        (f.id, v["subject_type"], uuid.UUID(v["subject_id"]), v["field"])
        for f in files for n in f.attention or [] for v in n.get("values", [])
    }  # fmt: skip
    if not named:
        return lambda file, note: []
    org = files[0].organisation_id
    # Four lists side by side ask for these values alone. Conditions one by one would bring
    # back every value of the records. Two files can share one insured, so the file counts.
    columns = zip(zip(*named, strict=True), (Uuid, Text, Uuid, Text), strict=True)
    lists: list[Any] = [literal(list(column), ARRAY(kind)) for column, kind in columns]
    ask = func.unnest(*lists).table_valued("file", "kind", "record", "field").render_derived()
    asked: list[Any] = [*ask.c, Fact.value, Fact.reviewed_at]
    held = {
        (file, kind, str(record), name): (value, reviewed)
        for file, kind, record, name, value, reviewed in db.execute(
            select(*asked).where(
                Fact.organisation_id == org, Fact.submission_id == ask.c.file,
                Fact.subject_type == ask.c.kind, Fact.subject_id == ask.c.record,
                Fact.field == ask.c.field,
            )
        )
    }  # fmt: skip
    kinds, records = {n[1] for n in named}, {n[2] for n in named}
    gone: list[Any] = [
        select(k.model.id).where(
            k.model.organisation_id == org, k.model.id.in_(records),
            k.model.removed_at.is_not(None),
        )
        for k in rows.KINDS.values() if k.subject in kinds
    ]  # fmt: skip
    if "building" in kinds:
        gone.append(
            select(Building.id).join(Location).where(
                Building.organisation_id == org, Building.id.in_(records),
                Building.removed_at.is_(None), Location.removed_at.is_not(None),
            )
        )  # fmt: skip
    removed = {str(record) for record in db.scalars(union_all(*gone))} if gone else set()

    def left(file: Submission, note: Note) -> Iterator[Value]:
        came = datetime.fromisoformat(note["came"])
        for value in note["values"]:
            found = held.get((file.id, *key_of(value)))  # a value that is gone settles nothing
            holds, reviewed = found or (None, None)
            if value["subject_id"] in removed or (reviewed and reviewed > came):
                continue
            spec = fields.spec_for_fact(value["subject_type"], value["field"])
            says = value["says"]  # nothing, where a sentence names the value: then it ends above
            if found and spec and says is not None and fields.same(spec[1], holds, says):
                continue
            yield {**value, "settled_before": bool(reviewed)}

    return lambda file, note: list(left(file, note))


def _disagreements(db: Session, files: Sequence[Submission]) -> dict[uuid.UUID, list[Note]]:
    """Each file's notes, where a paper has its line and the check across papers its sentence
    while nobody has settled a value they name."""
    unsettled, found = _unsettled(db, files), {}
    for file in files:
        kept: list[Note] = []
        for note in file.attention or []:
            message = note["message"]
            if "values" not in note:
                kept.append(note)
            elif left := unsettled(file, note):
                said = {"message": message.removeprefix(CROSS_DOCUMENT_PREFIX)}
                if note["code"] == DIFFERS:
                    words = _differs(left)
                    said = {"message": message + words, "logged": f"A document {_DIFFERS}{words}"}
                kept.append({**note, **said, "values": left})
        found[file.id] = kept
    return found


def _said_once(notes: list[Note]) -> list[Note]:
    """Without the sentences about a value that a paper's line names. A line the hand-off has
    settled stands for none that came after it."""
    lines: dict[bool, set[Key]] = {True: set(), False: set()}
    for n in notes:
        if n["code"] == DIFFERS:
            lines[bool(n.get("settled"))].update(map(key_of, n["values"]))

    def named(note: Note) -> bool:
        said = lines[False] | (lines[True] if note.get("settled") else set())
        return note["code"] != DIFFERS and said.issuperset(map(key_of, note["values"]))

    return [n for n in notes if "values" not in n or not named(n)]


def _current(db: Session, files: list[Submission]) -> dict[uuid.UUID, list[Note]]:
    """The notes that hold, in review order, for one organisation. One that a person's mark
    has settled calls nobody and says so (`settled`): every reader takes that from here."""
    result = _disagreements(db, files)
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
    return {k: [n for n in _said_once(v) if not n.get("settled")] for k, v in found.items()}


def of(db: Session, submission: Submission) -> list[Note]:
    """All of a file's, the settled ones last. After a hand-off a warning about a paper stays
    to read; one about a value stands beside the hand-off and in the log, unless it changed
    again. Of a warning that names no value the hand-off's own list says it was settled, unless
    its paper came later: two papers can share a name and a fault."""
    found = _current(db, [submission])[submission.id]
    if found and (event := last_hand_off(db, submission, stands=True)):
        listed = {line.get("same") for line in (event.details or {}).get("settled", [])}
        day = event.occurred_at.astimezone(clock.zone(db, submission.organisation_id)).date()
        kept = []
        for note in found:
            at = [note["came"]] if "came" in note else [c["at"] for c in note.get("changed") or []]
            text, last = note["message"], max(map(datetime.fromisoformat, at), default=None)
            names = "values" in note or note.get("changed")
            settled = (not last or last <= event.occurred_at) and (names or same(text) in listed)
            if settled and note["code"] == "decision_may_not_hold":
                continue
            text = f"{text} · settled by the hand-off on {date_words(day)}"
            kept.append({**note, "message": text, "settled": True} if settled else note)
        found = kept
    return sorted(_said_once(found), key=lambda n: bool(n.get("settled")))


def contradicted(db: Session, file: Submission) -> set[Key]:
    """The values where a person's word is older than a paper that says something else."""
    asking = [note for note in of(db, file) if not note.get("settled")]
    return {key_of(v) for n in asking for v in n.get("values", []) if v["settled_before"]}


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
