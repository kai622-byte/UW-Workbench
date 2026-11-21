"""The factor table (depth contract DP13; exposure research 6.7, decision E8): development
factors by line and maturity, a loss trend by line and an exposure trend by line and money
measure, loaded by the pricing actuary alone (`factors:load`), in numbered loads, logged
without approval: it moves no score, and it never feeds a premium (design decision 6).

The file is CSV with the columns `line`, `kind` (`development`, `loss_trend`,
`exposure_trend`), `maturity_months` (development), `measure` (exposure trend), `factor`
(development) and `annual_rate` (trends, as a fraction: 0.06 for 6% a year). A load
replaces the current one; earlier loads are kept, and the developed view names the load
it used.
"""

from __future__ import annotations

import csv
import hashlib
import io
import uuid
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app import activity
from app.enums import MEASURE_KINDS, ActorType, ExposureMeasure, FactorKind, Line
from app.models import FactorLoad, FactorRow, User

COLUMNS = ("line", "kind", "maturity_months", "measure", "factor", "annual_rate")
PLACES = Decimal("0.0001")  # as the columns hold them
MAX_FACTOR = Decimal(100)
MAX_RATE = Decimal("0.5")
MAX_ROWS = 5_000


class LoadRefused(ValueError):
    """Why a file cannot be loaded, one line per problem."""

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        super().__init__("; ".join(problems))


@dataclass(frozen=True)
class Row:
    line: Line
    kind: FactorKind
    maturity_months: int | None
    measure: ExposureMeasure | None
    factor: Decimal | None
    annual_rate: Decimal | None


def _decimal(text: str) -> Decimal | None:
    try:
        value = Decimal(text)
    except InvalidOperation:
        return None
    return value if value.is_finite() and abs(value) < Decimal(10) ** 6 else None


def parse(content: bytes) -> list[Row]:
    """The rows of a CSV file, or `LoadRefused` naming every problem found."""
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise LoadRefused(["The file is not text in UTF-8; save it as CSV (UTF-8)"]) from None
    reader = csv.DictReader(io.StringIO(text))
    header = [(h or "").strip().lower() for h in (reader.fieldnames or [])]
    missing = [c for c in ("line", "kind") if c not in header]
    if missing:
        raise LoadRefused([f"The file has no column {', '.join(missing)}"])
    lines = {x.value for x in Line}
    kinds = {k.value for k in FactorKind}
    money = {m.value for m, kind in MEASURE_KINDS.items() if kind == "money"}
    problems: list[str] = []
    rows: list[Row] = []
    seen: dict[tuple[str, str, str], int] = {}
    for number, raw in enumerate(reader, start=2):
        cells = {(k or "").strip().lower(): (v or "").strip() for k, v in raw.items() if k}
        if not any(cells.values()):
            continue
        line, kind = cells.get("line", ""), cells.get("kind", "")
        wrong: list[str] = []
        if line not in lines:
            wrong.append(f"line {line!r} is not one of {', '.join(sorted(lines))}")
        if kind not in kinds:
            wrong.append(f"kind {kind!r} is not one of {', '.join(sorted(kinds))}")
        months = factor = rate = None
        measure: str | None = None
        if kind == FactorKind.DEVELOPMENT:
            raw_months = cells.get("maturity_months", "")
            ascii_digits = raw_months.isascii() and raw_months.isdigit() and len(raw_months) <= 4
            months = int(raw_months) if ascii_digits else None
            factor = _decimal(cells.get("factor", ""))
            factor = factor.quantize(PLACES) if factor is not None else None
            if months is None or months <= 0:
                wrong.append("a development row needs maturity_months, 1 to 9999 months")
            if factor is None or not Decimal(0) < factor <= MAX_FACTOR:
                wrong.append(
                    f"a development row needs a factor above zero and at most {MAX_FACTOR}"
                )
            if cells.get("annual_rate"):
                wrong.append("a development row takes no annual_rate")
        elif kind in kinds:
            rate = _decimal(cells.get("annual_rate", ""))
            rate = rate.quantize(PLACES) if rate is not None else None
            if rate is None or not -MAX_RATE <= rate <= MAX_RATE:
                wrong.append(
                    f"a trend row needs annual_rate as a fraction between -{MAX_RATE} and "
                    f"{MAX_RATE}, such as 0.06"
                )
            if cells.get("factor") or cells.get("maturity_months"):
                wrong.append("a trend row takes no factor or maturity_months")
            if kind == FactorKind.EXPOSURE_TREND:
                measure = cells.get("measure", "") or None
                if measure not in money:
                    wrong.append(
                        "an exposure trend row needs a money measure: " + ", ".join(sorted(money))
                    )
            elif cells.get("measure"):
                wrong.append("only an exposure trend row names a measure")
        if wrong:
            problems.append(f"Row {number}: " + "; ".join(wrong))
            continue
        at = (line, kind, str(months if kind == FactorKind.DEVELOPMENT else measure))
        if at in seen:
            problems.append(f"Row {number}: repeats row {seen[at]}")
            continue
        seen[at] = number
        rows.append(
            Row(
                Line(line),
                FactorKind(kind),
                months,
                ExposureMeasure(measure) if measure else None,
                factor,
                rate,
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


def load(
    db: Session,
    organisation_id: uuid.UUID,
    content: bytes,
    filename: str,
    *,
    note: str | None,
    synthetic: bool,
    user: User,
) -> FactorLoad:
    """Load a factor table from `content` as `user`; it becomes the current one and takes
    the next number. Raises `LoadRefused`, having written nothing."""
    rows = parse(content)
    number = (
        db.scalar(
            select(func.max(FactorLoad.number)).where(FactorLoad.organisation_id == organisation_id)
        )
        or 0
    ) + 1
    db.execute(
        update(FactorLoad)
        .where(FactorLoad.organisation_id == organisation_id, FactorLoad.is_current.is_(True))
        .values(is_current=False)
    )
    db.flush()
    loaded = FactorLoad(
        id=uuid.uuid4(),
        organisation_id=organisation_id,
        number=number,
        filename=filename[:300],
        sha256=hashlib.sha256(content).hexdigest(),
        loaded_by_user_id=user.id,
        note=(note or "").strip() or None,
        row_count=len(rows),
        is_current=True,
        synthetic=synthetic,
    )
    db.add(loaded)
    db.flush()
    db.add_all(
        FactorRow(
            organisation_id=organisation_id,
            load_id=loaded.id,
            line=r.line,
            kind=r.kind,
            maturity_months=r.maturity_months,
            measure=r.measure,
            factor=r.factor,
            annual_rate=r.annual_rate,
        )
        for r in rows
    )
    db.flush()
    activity.record(
        db,
        organisation_id=organisation_id,
        action="factors.loaded",
        subject_type="factor_load",
        subject_id=loaded.id,
        summary=f"Loaded factor table {number} from {loaded.filename}: {len(rows)} rows"
        f"{' (synthetic)' if synthetic else ''}",
        user=user,
        actor_type=None if user else ActorType.SYSTEM,
        details={
            "number": number,
            "filename": loaded.filename,
            "rows": len(rows),
            "synthetic": synthetic,
        },
    )
    return loaded


def current(db: Session, organisation_id: uuid.UUID) -> FactorLoad | None:
    found: FactorLoad | None = db.scalar(
        select(FactorLoad).where(
            FactorLoad.organisation_id == organisation_id, FactorLoad.is_current.is_(True)
        )
    )
    return found


def loads(db: Session, organisation_id: uuid.UUID) -> list[FactorLoad]:
    return list(
        db.scalars(
            select(FactorLoad)
            .where(FactorLoad.organisation_id == organisation_id)
            .order_by(FactorLoad.number.desc())
        )
    )


def rows_of(db: Session, load: FactorLoad) -> list[FactorRow]:
    return list(
        db.scalars(
            select(FactorRow)
            .where(FactorRow.load_id == load.id)
            .order_by(FactorRow.line, FactorRow.kind, FactorRow.maturity_months, FactorRow.measure)
        )
    )


def csv_of(
    rows: list[tuple[str, str, int | None, str | None, Decimal | None, Decimal | None]],
) -> bytes:
    """A factor file in the published layout, for the seed's synthetic table."""
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(COLUMNS)
    for line, kind, months, measure, factor, rate in rows:
        writer.writerow(
            ["" if v is None else v for v in (line, kind, months, measure, factor, rate)]
        )
    return out.getvalue().encode()
