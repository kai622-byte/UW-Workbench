"""The outcome import (depth contract DP8): outcomes from another system, in the
workbench's own published layout (`docs/contracts/outcome-import.md`).

A file is checked whole first: a row that cannot be read is reported with its line, and
the file changes nothing. A file that reads is stored once, unchanged, and each row is
matched to one submission, by its reference or, without one, by the insured's name with
the effective date. A matched row lands through `outcomes.land`, the function a person's
outcome uses, so every rule of outcomes holds (an ending not before its quote; bound or
lost brings the quote). A row that matches no submission, or more than one, or that the
outcome rules refuse, waits on the import for a person to settle one by one or dismiss
with a reason. Nothing is guessed.

Loading the same file again lands nothing twice: the same bytes return the import already
held, and a row whose outcome is already recorded is counted as held. A row from the
system of record whose outcome is held reports its line premiums again, and the system of
record's figure takes a line's place (`outcomes.report_line_premium`).
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import activity, storage
from app.enums import ActorType, ImportStatus, Line, OutcomeKind, OutcomeSource
from app.handoff import outcomes
from app.models import Insured, Outcome, OutcomeImport, Submission, User

# The published layout: these headers, in any order (`docs/contracts/outcome-import.md`).
LINE_COLUMNS = {f"premium_{line.value}": line for line in Line}
COLUMNS = (
    "reference",
    "insured_name",
    "effective_date",
    "kind",
    "occurred_on",
    "occurred_at",
    "premium",
    *LINE_COLUMNS,
    "source",
    "note",
)
REQUIRED = ("kind", "occurred_on")
SOURCES = {"import": OutcomeSource.IMPORT, "system_of_record": OutcomeSource.SYSTEM_OF_RECORD}
MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 20_000
# ASCII digits only, as the layout writes them.
_AMOUNT = re.compile(r"^[0-9]+(\.[0-9]{1,2})?$")
_TIME = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
_DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
# The order rows land in, within one submission: the indication, the quote, the ending.
_ORDER = {OutcomeKind.INDICATED: 0, OutcomeKind.QUOTED: 1}

WAITING, LANDED, DISMISSED = "waiting", "landed", "dismissed"
UNMATCHED, AMBIGUOUS, REFUSED = "unmatched", "ambiguous", "refused"


class Refused(ValueError):
    """Why a file or a settlement cannot be taken, in words for the person."""

    def __init__(self, message: str, errors: list[dict[str, Any]] | None = None) -> None:
        super().__init__(message)
        self.errors = errors or []


@dataclass
class Row:
    """One row as read: its line in the file, its values as given, and what they mean."""

    line: int
    values: dict[str, str]
    kind: OutcomeKind
    occurred_on: date
    occurred_at: time | None
    premium: Decimal | None
    line_premiums: dict[Line, Decimal] = field(default_factory=dict)
    source: OutcomeSource = OutcomeSource.IMPORT
    reference: str | None = None
    insured_name: str | None = None
    effective_date: date | None = None
    note: str | None = None


@dataclass
class Result:
    outcome_import: OutcomeImport
    already_loaded: bool = False
    landed: int = 0
    held: int = 0
    replaced: int = 0


# -- reading ------------------------------------------------------------------------------


def _date(text: str, name: str) -> date:
    try:
        if not _DATE.match(text):
            raise ValueError
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"{name} is not a date written as YYYY-MM-DD: {text!r}") from None


def _amount(text: str, name: str) -> Decimal:
    if not _AMOUNT.match(text):
        raise ValueError(
            f"{name} is not an amount written as digits, with at most two decimals and no "
            f"separators or currency: {text!r}"
        )
    try:
        value = outcomes.check_premium(Decimal(text))
    except (InvalidOperation, outcomes.Refused) as exc:
        raise ValueError(f"{name}: {exc}") from None
    assert value is not None
    return value


def _row(line: int, values: dict[str, str]) -> Row:
    get = {k: (v or "").strip() for k, v in values.items()}
    for name in REQUIRED:
        if not get.get(name):
            raise ValueError(f"{name} is empty")
    try:
        kind = OutcomeKind(get["kind"].lower())
    except ValueError:
        words = ", ".join(k.value for k in OutcomeKind)
        raise ValueError(f"kind is not one of {words}: {get['kind']!r}") from None
    at = get.get("occurred_at") or ""
    if at and not _TIME.match(at):
        raise ValueError(f"occurred_at is not a time written as HH:MM: {at!r}")
    source_text = (get.get("source") or "import").lower()
    if source_text not in SOURCES:
        raise ValueError(f"source is not one of {', '.join(SOURCES)}: {get.get('source')!r}")
    reference = get.get("reference") or None
    insured = get.get("insured_name") or None
    effective = get.get("effective_date") or ""
    if not reference and not (insured and effective):
        raise ValueError("a row needs the reference, or the insured's name with the effective date")
    if kind == OutcomeKind.INDICATED and not get.get("premium"):
        raise ValueError("an indicated row needs its figure in premium")
    return Row(
        line=line,
        values={k: v for k, v in get.items() if v},
        kind=kind,
        occurred_on=_date(get["occurred_on"], "occurred_on"),
        occurred_at=time.fromisoformat(at) if at else None,
        premium=_amount(get["premium"], "premium") if get.get("premium") else None,
        line_premiums={
            line_: _amount(get[column], column)
            for column, line_ in LINE_COLUMNS.items()
            if get.get(column)
        },
        source=SOURCES[source_text],
        reference=reference,
        insured_name=insured,
        effective_date=_date(effective, "effective_date") if effective else None,
        note=get.get("note") or None,
    )


def read(content: bytes) -> list[Row]:
    """Every row of the file, or `Refused` listing each row that cannot be read by its
    line (the header is line 1)."""
    if len(content) > MAX_BYTES:
        raise Refused(f"The file is larger than {MAX_BYTES // (1024 * 1024)} MB; split it")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Refused("The file is not text in UTF-8; save it as a UTF-8 CSV") from None
    reader = csv.DictReader(io.StringIO(text, newline=""))
    try:
        return _read_rows(reader)
    except csv.Error as exc:  # a malformed record, or a cell beyond the CSV module's limit
        raise Refused(f"Line {reader.line_num} cannot be read as CSV: {exc}") from None


def _read_rows(reader: csv.DictReader[str]) -> list[Row]:
    headers = [h.strip() for h in reader.fieldnames or []]
    if not headers:
        raise Refused("The file is empty")
    unknown = [h for h in headers if h not in COLUMNS]
    missing = [h for h in REQUIRED if h not in headers]
    repeated = sorted({h for h in headers if headers.count(h) > 1})
    if repeated:
        raise Refused("The header names a column more than once: " + ", ".join(repeated))
    if unknown or missing:
        parts = []
        if unknown:
            parts.append("columns not in the layout: " + ", ".join(unknown))
        if missing:
            parts.append("columns missing: " + ", ".join(missing))
        raise Refused("The header does not follow the layout (" + "; ".join(parts) + ")")
    reader.fieldnames = headers
    rows: list[Row] = []
    errors: list[dict[str, Any]] = []
    for values in reader:
        # The file's own line, where the record ends (a quoted cell may span lines, and a
        # blank line is skipped): what the person finds in their file and settles by.
        line = reader.line_num
        if len(rows) + len(errors) >= MAX_ROWS:
            raise Refused(f"The file has more than {MAX_ROWS} rows; split it")
        if None in values:
            errors.append({"line": line, "error": "the row has more cells than the header"})
            continue
        if not any((v or "").strip() for v in values.values()):
            continue  # a blank line
        try:
            rows.append(_row(line, values))
        except ValueError as exc:
            errors.append({"line": line, "error": str(exc)})
    if errors:
        count = len(errors)
        raise Refused(
            f"{count} row{'s' if count != 1 else ''} cannot be read; nothing was loaded",
            errors,
        )
    if not rows:
        raise Refused("The file has no rows")
    return rows


# -- matching -----------------------------------------------------------------------------


def _name_key(name: str) -> str:
    return " ".join(name.casefold().split())


def candidates(db: Session, organisation_id: uuid.UUID, row: Row) -> list[Submission]:
    """The submissions a row could be: by its reference when it has one, else by the
    insured's name with the effective date."""
    query = select(Submission).where(Submission.organisation_id == organisation_id)
    if row.reference:
        query = query.where(func.upper(Submission.reference) == row.reference.upper())
    else:
        assert row.insured_name and row.effective_date
        query = query.join(Insured, Insured.id == Submission.insured_id).where(
            Insured.organisation_id == organisation_id,
            Submission.effective_date == row.effective_date,
            func.lower(func.regexp_replace(func.trim(Insured.legal_name), r"\s+", " ", "g"))
            == _name_key(row.insured_name),
        )
    return list(db.scalars(query.order_by(Submission.reference)).all())


def _candidate_words(submissions: list[Submission]) -> list[dict[str, Any]]:
    return [
        {
            "submission_id": str(s.id),
            "reference": s.reference,
            "insured": s.insured.legal_name,
            "effective_date": s.effective_date.isoformat() if s.effective_date else None,
            "stage": s.stage.value,
        }
        for s in submissions
    ]


# -- landing ------------------------------------------------------------------------------


def _held(db: Session, submission: Submission, row: Row) -> Outcome | None:
    """The outcome a row reports, if it is already recorded: the same kind on the same
    date. A different ending is refused, with the reason, for a person to look at."""
    for outcome in outcomes.of(db, submission):
        if outcome.occurred_on != row.occurred_on:
            continue
        if outcome.kind == row.kind:
            return outcome
    return None


def land_row(
    db: Session, outcome_import: OutcomeImport, submission: Submission, row: Row, today: date
) -> str:
    """Land one row on `submission`: `landed`, `held` (already recorded) or `replaced`
    (held, and the system of record's line premiums took a line's place). Raises
    `outcomes.Refused` with the reason, changing nothing."""
    from app.handoff.endorsements import lock

    origin = outcomes.Origin(row.source, outcome_import=outcome_import)
    lock(db, submission)  # one writer per submission, as a person's outcome takes
    held = _held(db, submission, row)
    if held is not None:
        changed = 0
        # Only the system of record speaks again on a held outcome (D2): its figures take
        # a line's place; a repeated import row lands nothing.
        again = row.line_premiums if row.source == OutcomeSource.SYSTEM_OF_RECORD else {}
        for line, premium in outcomes.check_lines(submission, held.kind, again).items():
            done = outcomes.report_line_premium(
                db, submission, held, line, premium, origin, row.occurred_on
            )
            changed += done in ("replaced", "added")
        return "replaced" if changed else "held"
    with db.begin_nested():
        outcomes.land(
            db,
            submission,
            origin,
            kind=row.kind,
            occurred_on=row.occurred_on,
            occurred_at=row.occurred_at,
            premium=row.premium,
            line_premiums=row.line_premiums,
            note=row.note,
            today=today,
        )
    return "landed"


def _waiting_entry(row: Row, problem: str, reason: str, found: list[Submission]) -> dict[str, Any]:
    return {
        "line": row.line,
        "row": row.values,
        "problem": problem,
        "reason": reason,
        "candidates": _candidate_words(found),
        "state": WAITING,
    }


def _status(entries: list[dict[str, Any]]) -> ImportStatus:
    waiting = any(e["state"] == WAITING for e in entries)
    return ImportStatus.UNSETTLED if waiting else ImportStatus.LOADED


def load(
    db: Session,
    organisation_id: uuid.UUID,
    user: User | None,
    filename: str,
    content: bytes,
    today: date,
    *,
    source: OutcomeSource | None = None,
) -> Result:
    """Load an outcome file as `user` (or, with none, as the system: the seed's history).
    `source` marks every row's outcomes with that source instead of the file's own (the
    seed's synthetic history). Raises `Refused` when the file cannot be read."""
    digest = hashlib.sha256(content).hexdigest()
    # Two loads of the same file at once: the second waits, then finds the first.
    db.execute(
        select(
            func.pg_advisory_xact_lock(func.hashtext(f"outcome-import:{organisation_id}:{digest}"))
        )
    )
    held = db.scalar(
        select(OutcomeImport).where(
            OutcomeImport.organisation_id == organisation_id,
            OutcomeImport.sha256 == digest,
        )
    )
    if held is not None:
        return Result(held, already_loaded=True)
    rows = read(content)
    if source is not None:
        for row in rows:
            row.source = source
    import_id = uuid.uuid4()
    key = f"{organisation_id}/outcome-imports/{import_id}/{storage.safe_name(filename)}"
    outcome_import = OutcomeImport(
        id=import_id,
        organisation_id=organisation_id,
        filename=filename[:300],
        storage_key=key,
        sha256=digest,
        loaded_by_user_id=user.id if user else None,
        row_count=len(rows),
        matched=0,
        unmatched=[],
        status=ImportStatus.UNSETTLED,
    )
    db.add(outcome_import)
    db.flush()
    result = Result(outcome_import)
    waiting: list[dict[str, Any]] = []
    matched: list[tuple[Submission, Row]] = []
    for row in rows:
        found = candidates(db, organisation_id, row)
        if len(found) == 1:
            matched.append((found[0], row))
        elif not found:
            how = f"reference {row.reference}" if row.reference else "insured and effective date"
            waiting.append(_waiting_entry(row, UNMATCHED, f"No submission has this {how}", found))
        else:
            waiting.append(
                _waiting_entry(
                    row, AMBIGUOUS, f"{len(found)} submissions have this insured and date", found
                )
            )
    # Within a submission: the indication, then the quote, then the ending.
    # The kind decides the order before the date, so an ending dated before its quote is
    # refused as it would be for a person, rather than landing first and closing the file.
    matched.sort(
        key=lambda m: (m[0].reference, _ORDER.get(m[1].kind, 2), m[1].occurred_on, m[1].line)
    )
    for submission, row in matched:
        try:
            done = land_row(db, outcome_import, submission, row, today)
        except outcomes.Refused as exc:
            waiting.append(_waiting_entry(row, REFUSED, str(exc), [submission]))
            continue
        if done == "landed":
            result.landed += 1
        elif done == "replaced":
            result.replaced += 1
        else:
            result.held += 1
    waiting.sort(key=lambda e: e["line"])
    outcome_import.unmatched = waiting
    outcome_import.matched = result.landed + result.held + result.replaced
    outcome_import.status = _status(waiting)
    db.flush()
    activity.record(
        db,
        organisation_id=organisation_id,
        action="outcome_import.loaded",
        subject_type="outcome_import",
        subject_id=outcome_import.id,
        summary=(
            f"Outcome import {filename} loaded: {len(rows)} rows, {result.landed} landed, "
            f"{result.held + result.replaced} already held, {len(waiting)} waiting for a person"
        ),
        user=user,
        actor_type=None if user else ActorType.SYSTEM,
        actor_label=None if user else outcomes.IMPORT_ACTOR,
        details={
            "rows": len(rows),
            "landed": result.landed,
            "held": result.held,
            "replaced": result.replaced,
            "waiting": len(waiting),
            "sha256": digest,
        },
    )
    # Stored once, unchanged, after the records it explains are in the transaction.
    storage.get_store().put(key, content, "text/csv")
    return result


# -- settling -----------------------------------------------------------------------------


def _entry(outcome_import: OutcomeImport, line: int) -> dict[str, Any]:
    entry = next((e for e in outcome_import.unmatched or [] if e["line"] == line), None)
    if entry is None:
        raise LookupError("No such row on this import")
    if entry["state"] != WAITING:
        raise Refused("That row is already settled")
    return entry


def _replace(outcome_import: OutcomeImport, line: int, changes: dict[str, Any]) -> None:
    # A new list, so the change to the JSON is saved.
    outcome_import.unmatched = [
        {**e, **changes} if e["line"] == line else e for e in outcome_import.unmatched or []
    ]
    outcome_import.status = _status(outcome_import.unmatched)


def settle(
    db: Session,
    outcome_import: OutcomeImport,
    line: int,
    submission: Submission,
    user: User,
    today: date,
) -> str:
    """A person says which submission a waiting row is; it lands there through the same
    function. Raises `Refused` (the outcome rules' reason) and changes nothing if it
    cannot land."""
    entry = _entry(outcome_import, line)
    row = _row(line, entry["row"])
    try:
        done = land_row(db, outcome_import, submission, row, today)
    except outcomes.Refused as exc:
        raise Refused(str(exc)) from None
    outcome_import.matched = (outcome_import.matched or 0) + 1
    _replace(
        outcome_import,
        line,
        {
            "state": LANDED,
            "submission_id": str(submission.id),
            "reference": submission.reference,
            "settled_by_user_id": str(user.id),
            "settled_at": datetime.now(UTC).isoformat(),
        },
    )
    db.flush()
    activity.record(
        db,
        organisation_id=outcome_import.organisation_id,
        action="outcome_import.row_settled",
        subject_type="outcome_import",
        subject_id=outcome_import.id,
        submission_id=submission.id,
        summary=(
            f"Row {line} of outcome import {outcome_import.filename} settled as "
            f"{submission.reference}"
        ),
        user=user,
        details={"line": line, "landed": done},
    )
    return done


def dismiss(db: Session, outcome_import: OutcomeImport, line: int, reason: str, user: User) -> None:
    """A person sets a waiting row aside, with a reason; it lands nowhere."""
    text = (reason or "").strip()
    if not text:
        raise Refused("Say why the row is dismissed")
    _entry(outcome_import, line)
    _replace(
        outcome_import,
        line,
        {
            "state": DISMISSED,
            "dismiss_reason": text,
            "settled_by_user_id": str(user.id),
            "settled_at": datetime.now(UTC).isoformat(),
        },
    )
    db.flush()
    activity.record(
        db,
        organisation_id=outcome_import.organisation_id,
        action="outcome_import.row_dismissed",
        subject_type="outcome_import",
        subject_id=outcome_import.id,
        summary=f"Row {line} of outcome import {outcome_import.filename} dismissed: {text}",
        user=user,
        details={"line": line, "reason": text},
    )


def imports_of(db: Session, organisation_id: uuid.UUID, limit: int = 20) -> list[OutcomeImport]:
    """Every import with rows still waiting for a person, however old, and the latest
    others up to `limit`; newest first."""
    query = select(OutcomeImport).where(OutcomeImport.organisation_id == organisation_id)
    waiting = list(
        db.scalars(
            query.where(OutcomeImport.status == ImportStatus.UNSETTLED).order_by(
                OutcomeImport.created_at.desc()
            )
        )
    )
    latest = list(db.scalars(query.order_by(OutcomeImport.created_at.desc()).limit(limit)))
    found = {i.id: i for i in [*waiting, *latest]}
    return sorted(found.values(), key=lambda i: i.created_at, reverse=True)


def import_of(
    db: Session, organisation_id: uuid.UUID, import_id: uuid.UUID
) -> OutcomeImport | None:
    found: OutcomeImport | None = db.scalar(
        select(OutcomeImport).where(
            OutcomeImport.organisation_id == organisation_id, OutcomeImport.id == import_id
        )
    )
    return found


def csv_of(rows: list[dict[str, Any]]) -> bytes:
    """Rows (column → value) written in the layout, for the seed and the tests."""
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=list(COLUMNS), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: "" if v is None else str(v) for k, v in row.items()})
    return out.getvalue().encode("utf-8")
