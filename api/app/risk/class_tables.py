"""Class tables (exposure research 6.2, decisions E2 and E12): what a class code means,
what the class is measured by, and its groups. Our own tables at home; the bureaus' at
work, from the files the carrier loads, never from memory.

The CUO loads a table from a CSV file with the columns `code`, `description`, `measure`,
`unit_label`, `group` and `hazard_group` (the last four may be empty), for one line and
for some states or every state. Logged, without approval (decision P16's way): a class
table moves no score. At most one table is current per line and state: a load replaces
the current tables of its line whose states it covers. Earlier loads are kept.

A code not in the current table, or a measure that differs from the table's, is the
check's finding (`app.intake.apply`), shown on the exposure row.
"""

from __future__ import annotations

import csv
import hashlib
import io
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import activity
from app.enums import TERM_MEASURES, ActorType, ClassTableSource, Line
from app.models import ClassRow, ClassTable, User

COLUMNS = ("code", "description", "measure", "unit_label", "group", "hazard_group")
REQUIRED = ("code", "description")
MAX_ROWS = 20_000


class LoadRefused(ValueError):
    """Why a file cannot be loaded, one line per problem."""

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        super().__init__("; ".join(problems))


@dataclass(frozen=True)
class Row:
    code: str
    description: str
    measure: str | None
    unit_label: str | None
    group: str | None
    hazard_group: str | None


def parse(content: bytes) -> list[Row]:
    """The rows of a CSV file, or `LoadRefused` naming every problem found."""
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise LoadRefused(["The file is not text in UTF-8; save it as CSV (UTF-8)"]) from None
    reader = csv.DictReader(io.StringIO(text))
    header = [(h or "").strip().lower() for h in (reader.fieldnames or [])]
    missing = [c for c in REQUIRED if c not in header]
    if missing:
        raise LoadRefused([f"The file has no column {', '.join(missing)}"])
    measures = {m.value for m in TERM_MEASURES}
    problems: list[str] = []
    rows: list[Row] = []
    seen: dict[str, int] = {}
    for number, raw in enumerate(reader, start=2):
        cells = {(k or "").strip().lower(): (v or "").strip() for k, v in raw.items() if k}
        if not any(cells.values()):
            continue
        code, description = cells.get("code", ""), cells.get("description", "")
        measure = cells.get("measure", "").lower().replace(" ", "_") or None
        wrong = []
        if not code:
            wrong.append("code is empty")
        elif len(code) > 20:
            wrong.append(f"code {code!r} is longer than 20 characters")
        if not description:
            wrong.append("description is empty")
        if measure is not None and measure not in measures:
            wrong.append(f"measure {measure!r} is not one of {', '.join(sorted(measures))}")
        if wrong:
            problems.append(f"Row {number}: " + "; ".join(wrong))
            continue
        if code in seen:
            problems.append(f"Row {number}: repeats the code {code} of row {seen[code]}")
            continue
        seen[code] = number
        rows.append(
            Row(
                code,
                description[:300],
                measure,
                (cells.get("unit_label") or None) and cells["unit_label"][:100],
                (cells.get("group") or None) and cells["group"][:100],
                (cells.get("hazard_group") or None) and cells["hazard_group"][:40],
            )
        )
        if len(rows) > MAX_ROWS:
            problems.append(f"More than {MAX_ROWS} rows")
            break
    if not rows and not problems:
        problems.append("The file has no rows")
    if problems:
        raise LoadRefused(problems[:50])
    return rows


def _states(states: list[str]) -> list[str]:
    cleaned = sorted({s.strip().upper() for s in states if s.strip()})
    wrong = [s for s in cleaned if len(s) != 2 or not s.isalpha()]
    if wrong:
        raise LoadRefused([f"{', '.join(wrong)}: not two-letter state codes"])
    return cleaned


def load(
    db: Session,
    organisation_id: uuid.UUID,
    content: bytes,
    filename: str,
    *,
    line: Line,
    name: str,
    states: list[str],
    source: ClassTableSource,
    user: User | None,
) -> ClassTable:
    """Load a class table for `line` and `states` (none: every state with no table of its
    own). It replaces the current tables of the line for those states. Logged as `user`,
    or as the seed when there is none. Raises `LoadRefused`, having written nothing."""
    rows = parse(content)
    covered = _states(states)
    title = name.strip()[:200]
    if not title:
        raise LoadRefused(["Give the table a name"])
    replaced = []
    for table in db.scalars(
        select(ClassTable).where(
            ClassTable.organisation_id == organisation_id,
            ClassTable.line == line,
            ClassTable.is_current.is_(True),
        )
    ):
        held = set(table.states or [])
        if held & set(covered) and held - set(covered):
            # Replacing part of a table would leave its other states with none of their own.
            raise LoadRefused(
                [
                    f"{table.name} also covers {', '.join(sorted(held - set(covered)))}: load "
                    f"the new table for all of {', '.join(sorted(held))}, or more"
                ]
            )
        if (not held and not covered) or held & set(covered):
            table.is_current = False
            replaced.append(table.name)
    db.flush()
    table = ClassTable(
        id=uuid.uuid4(),
        organisation_id=organisation_id,
        line=line,
        name=title,
        source=source,
        states=covered,
        filename=filename[:300],
        sha256=hashlib.sha256(content).hexdigest(),
        loaded_by_user_id=user.id if user else None,
        row_count=len(rows),
        is_current=True,
    )
    db.add(table)
    db.flush()
    db.add_all(
        ClassRow(
            organisation_id=organisation_id,
            table_id=table.id,
            code=r.code,
            description=r.description,
            measure=r.measure,
            unit_label=r.unit_label,
            group=r.group,
            hazard_group=r.hazard_group,
        )
        for r in rows
    )
    db.flush()
    where = ", ".join(covered) if covered else "every state"
    activity.record(
        db,
        organisation_id=organisation_id,
        action="class_table.loaded",
        subject_type="class_table",
        subject_id=table.id,
        summary=f"Loaded the class table {title} for {line.value.replace('_', ' ')}, {where}: "
        f"{len(rows)} classes",
        user=user,
        actor_type=None if user else ActorType.SYSTEM,
        actor_label=None if user else "seed",
        details={
            "filename": table.filename,
            "line": line.value,
            "states": covered,
            "rows": len(rows),
            "replaced": replaced,
        },
    )
    return table


def tables(db: Session, organisation_id: uuid.UUID) -> list[ClassTable]:
    """Every load, the current ones first, then newest first."""
    return list(
        db.scalars(
            select(ClassTable)
            .where(ClassTable.organisation_id == organisation_id)
            .order_by(ClassTable.is_current.desc(), ClassTable.line, ClassTable.created_at.desc())
        )
    )


def rows_of(db: Session, table: ClassTable) -> list[ClassRow]:
    return list(
        db.scalars(select(ClassRow).where(ClassRow.table_id == table.id).order_by(ClassRow.code))
    )
