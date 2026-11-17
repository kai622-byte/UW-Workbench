"""The profitability table: a tier label and a note per line, state and industry type
(contract P14, plan design decision 6). A lookup for triage; never a premium.

The CUO loads a table from a CSV file with the columns `line`, `state`, `industry_type`,
`tier` and `note`. A load replaces the current table and is logged; it needs no
approval (contract P16). Earlier loads are kept.
"""

from __future__ import annotations

import csv
import io
import uuid
from dataclasses import dataclass

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app import activity
from app.enums import ActorType, Line
from app.models import ProfitabilityLoad, ProfitabilityRow, User

COLUMNS = ("line", "state", "industry_type", "tier", "note")
MAX_ROWS = 50_000


class LoadRefused(ValueError):
    """Why a file cannot be loaded, one line per problem."""

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        super().__init__("; ".join(problems))


@dataclass(frozen=True)
class Row:
    line: Line
    state: str
    industry_type_key: str
    tier: str
    note: str | None


def parse(content: bytes) -> list[Row]:
    """The rows of a CSV file, or `LoadRefused` naming every problem found."""
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise LoadRefused(["The file is not text in UTF-8; save it as CSV (UTF-8)"]) from None
    reader = csv.DictReader(io.StringIO(text))
    header = [(h or "").strip().lower() for h in (reader.fieldnames or [])]
    missing = [c for c in COLUMNS if c not in header and c != "note"]
    if missing:
        raise LoadRefused([f"The file has no column {', '.join(missing)}"])
    problems: list[str] = []
    rows: list[Row] = []
    seen: dict[tuple[str, str, str], int] = {}
    lines = {x.value for x in Line}
    for number, raw in enumerate(reader, start=2):
        cells = {(k or "").strip().lower(): (v or "").strip() for k, v in raw.items()}
        if not any(cells.values()):
            continue
        line, state = cells.get("line", ""), cells.get("state", "").upper()
        key, tier = cells.get("industry_type", ""), cells.get("tier", "")
        wrong = []
        if line not in lines:
            wrong.append(f"line {line!r} is not one of {', '.join(sorted(lines))}")
        if len(state) != 2 or not state.isalpha():
            wrong.append(f"state {state!r} is not a two-letter code")
        if not key:
            wrong.append("industry type is empty")
        if not tier:
            wrong.append("tier is empty")
        if wrong:
            problems.append(f"Row {number}: " + "; ".join(wrong))
            continue
        at = (line, state, key)
        if at in seen:
            problems.append(
                f"Row {number}: repeats row {seen[at]} for the same line, state and industry type"
            )
            continue
        seen[at] = number
        rows.append(Row(Line(line), state, key, tier[:40], cells.get("note") or None))
        if len(rows) > MAX_ROWS:
            problems.append(f"More than {MAX_ROWS} rows")
            break
    if not rows and not problems:
        problems.append("The file has no rows")
    if problems:
        raise LoadRefused(problems[:50])
    return rows


def load(
    db: Session,
    organisation_id: uuid.UUID,
    content: bytes,
    filename: str,
    *,
    synthetic: bool,
    user: User | None = None,
) -> ProfitabilityLoad:
    """Load a table from `content`; it becomes the current one. Logged as `user`, or as
    the seed when there is none. Raises `LoadRefused`, having written nothing."""
    rows = parse(content)
    db.execute(
        update(ProfitabilityLoad)
        .where(
            ProfitabilityLoad.organisation_id == organisation_id,
            ProfitabilityLoad.is_current.is_(True),
        )
        .values(is_current=False)
    )
    db.flush()
    loaded = ProfitabilityLoad(
        id=uuid.uuid4(),
        organisation_id=organisation_id,
        filename=filename[:300],
        loaded_by_user_id=user.id if user else None,
        synthetic=synthetic,
        row_count=len(rows),
        is_current=True,
    )
    db.add(loaded)
    db.flush()
    db.add_all(
        ProfitabilityRow(
            organisation_id=organisation_id,
            load_id=loaded.id,
            line=r.line,
            state=r.state,
            industry_type_key=r.industry_type_key,
            tier=r.tier,
            note=r.note,
        )
        for r in rows
    )
    db.flush()
    activity.record(
        db,
        organisation_id=organisation_id,
        action="profitability.loaded",
        subject_type="profitability_load",
        subject_id=loaded.id,
        summary=(
            f"Loaded the profitability table from {loaded.filename}: {len(rows)} rows"
            f"{' (synthetic)' if synthetic else ''}"
        ),
        user=user,
        actor_type=None if user else ActorType.SYSTEM,
        actor_label=None if user else "seed",
        details={"filename": loaded.filename, "rows": len(rows), "synthetic": synthetic},
    )
    return loaded


def current_load(db: Session, organisation_id: uuid.UUID) -> ProfitabilityLoad | None:
    found: ProfitabilityLoad | None = db.scalar(
        select(ProfitabilityLoad).where(
            ProfitabilityLoad.organisation_id == organisation_id,
            ProfitabilityLoad.is_current.is_(True),
        )
    )
    return found


def lookup(
    db: Session, load: ProfitabilityLoad | None, line: Line, state: str, industry_type_key: str
) -> ProfitabilityRow | None:
    """The row for a line, its governing state and the industry type, if the table has one."""
    if load is None:
        return None
    found: ProfitabilityRow | None = db.scalar(
        select(ProfitabilityRow).where(
            ProfitabilityRow.organisation_id == load.organisation_id,
            ProfitabilityRow.load_id == load.id,
            ProfitabilityRow.line == line,
            ProfitabilityRow.state == state.upper(),
            ProfitabilityRow.industry_type_key == industry_type_key,
        )
    )
    return found
