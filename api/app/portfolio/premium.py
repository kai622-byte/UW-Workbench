"""Premium as reported (exposure research 6.10, last row; decision E15): the premium of each
line of a bound or a quoted outcome, exactly as a person, an import or the system of record
reported it (`outcome_line_premium`), by line, state and industry type.

- **As reported, never worked out.** Each figure is a reported premium, or the reported
  premiums of one cut added together; nothing is estimated, split or adjusted, and a line
  without a reported premium is counted as lacking it, never as zero.
- **Bound or quoted outcomes only.** An indicated figure is never in it (DP2): the
  indication is a price the underwriter typed, not a premium reported.
- **The share of premium beside the share of exposure** on the same cut, for one measure
  of the line chosen; and the premium for a unit of that measure, over the outcomes that
  have both. These are reporting figures: no rule or score reads them.
- No loss ratio: it needs premium earned and losses from the system of record.

The unit counted is one line of one outcome: a submission bound on two lines is two.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal
from urllib.parse import unquote

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import Line, OutcomeKind
from app.models import Outcome, OutcomeLinePremium, Submission
from app.portfolio import filters
from app.portfolio.book import Entry, read
from app.portfolio.exposure import Held, Key, combined, encode, held_all, measure_label, share
from app.portfolio.schemas import Count, PerUnitOut, PremiumBookOut, PremiumRowOut
from app.risk.schemas import AmountOut
from app.rules.values import LINE_LABELS

Of = Literal["bound", "quoted"]
By = Literal["line", "state", "industry_type"]
UNKNOWN = "unknown"
_KIND: dict[str, OutcomeKind] = {"bound": OutcomeKind.BOUND, "quoted": OutcomeKind.QUOTED}


@dataclass(frozen=True)
class Reported:
    """One line of one bound or quoted outcome, and its premium as reported (or None)."""

    submission_id: uuid.UUID
    line: Line
    state: str | None
    industry: str | None
    premium: Decimal | None


def reported(
    db: Session, organisation_id: uuid.UUID, entries: Sequence[Entry], of: Of
) -> list[Reported]:
    """Every requested line of every outcome of the kind `of`, with its reported premium."""
    kind = _KIND[of]
    by_id = {e.id: e for e in entries}
    if not by_id:
        return []
    outcomes = db.scalars(
        select(Outcome).where(
            Outcome.organisation_id == organisation_id,
            Outcome.submission_id.in_(list(by_id)),
            Outcome.kind == kind,
        )
    ).all()
    premiums: dict[tuple[uuid.UUID, str], Decimal] = {
        (p.outcome_id, str(p.line)): p.premium
        for p in db.scalars(
            select(OutcomeLinePremium).where(
                OutcomeLinePremium.organisation_id == organisation_id,
                OutcomeLinePremium.outcome_id.in_([o.id for o in outcomes]),
            )
        )
    } if outcomes else {}  # fmt: skip
    coverage: dict[uuid.UUID, dict[str, object] | None] = dict(
        db.execute(
            select(Submission.id, Submission.requested_coverage).where(
                Submission.organisation_id == organisation_id, Submission.id.in_(list(by_id))
            )
        ).all()
    )
    out: list[Reported] = []
    seen: set[uuid.UUID] = set()
    # One outcome of the kind per submission: the latest, as a quote made again replaces
    # the first.
    for o in sorted(outcomes, key=lambda o: (o.occurred_on, str(o.id)), reverse=True):
        if o.submission_id in seen:
            continue
        seen.add(o.submission_id)
        e = by_id[o.submission_id]
        blocks = coverage.get(e.id) or {}
        for line in e.lines:
            block = blocks.get(line.value)
            state = block.get("governing_state") if isinstance(block, dict) else None
            out.append(
                Reported(
                    submission_id=e.id,
                    line=line,
                    state=state or None,
                    industry=e.industry.key if e.industry else None,
                    premium=premiums.get((o.id, line.value)),
                )
            )
    return out


def _key(r: Reported, by: By) -> str:
    if by == "line":
        return r.line.value
    if by == "state":
        return r.state or UNKNOWN
    return r.industry or UNKNOWN


def _cut(of: Of, line: str, by: By, key: str, which: str) -> str:
    return "premium:" + encode(of, line, by, key, which)


def members(db: Session, organisation_id: uuid.UUID, args: list[str]) -> set[uuid.UUID]:
    """The `premium` cut: submissions with a reported line in a cut, with or without its
    premium (`given`, `lacking`, or `all`)."""
    from app.portfolio.cuts import BadCut

    if len(args) != 5:
        raise BadCut("premium needs of, line, by, key and which")
    of, line, by, key, which = (unquote(a) for a in args)
    if of not in _KIND or by not in ("line", "state", "industry_type") or which not in (
        "given", "lacking", "all"
    ) or (line and line not in LINE_LABELS):  # fmt: skip
        raise BadCut("premium: of is bound or quoted; which is given, lacking or all")
    entries = read(db, organisation_id, filters.PortfolioFilters())
    return {
        r.submission_id
        for r in reported(db, organisation_id, entries, of)  # type: ignore[arg-type]
        if (not line or r.line.value == line)
        and _key(r, by) == key  # type: ignore[arg-type]
        and (which == "all" or (r.premium is None) == (which == "lacking"))
    }


def _measure_of(h: Held | None, key: Key) -> Decimal | None:
    total = h.total.get(key) if h else None
    return total.value if total else None


def per_unit_members(db: Session, organisation_id: uuid.UUID, args: list[str]) -> set[uuid.UUID]:
    """The `perunit` cut: the submissions a premium per unit rests on (the line's premium
    reported and the measure's total known)."""
    from app.portfolio.cuts import BadCut

    if len(args) != 4:
        raise BadCut("perunit needs of, line, measure and unit")
    of, line, measure, unit = (unquote(a) for a in args)
    if of not in _KIND or line not in LINE_LABELS:
        raise BadCut("perunit: of is bound or quoted, then a line")
    entries = read(db, organisation_id, filters.PortfolioFilters())
    helds = held_all(db, organisation_id, entries)
    return {
        r.submission_id
        for r in reported(db, organisation_id, entries, of)  # type: ignore[arg-type]
        if r.line.value == line
        and r.premium is not None
        and _measure_of(helds.get(r.submission_id), (line, measure, unit)) is not None
    }


def premium_book(
    db: Session,
    organisation_id: uuid.UUID,
    f: filters.PortfolioFilters,
    *,
    of: Of,
    by: By,
    line: Line | None,
    measure: Key | None,
) -> PremiumBookOut:
    entries = read(db, organisation_id, f)
    line = line or f.line
    rows = [r for r in reported(db, organisation_id, entries, of) if not line or r.line == line]
    # The exposure beside the premium is of the same outcomes, not of every risk in view.
    with_outcome = {r.submission_id for r in rows}
    shown = [e for e in entries if e.id in with_outcome]
    helds = held_all(db, organisation_id, shown) if measure else {}
    line_key = line.value if line else ""
    grouped: dict[str, list[Reported]] = defaultdict(list)
    for r in rows:
        grouped[_key(r, by)].append(r)
    total = sum((r.premium for r in rows if r.premium is not None), Decimal(0))
    # The exposure of the chosen measure on the same cut. By state, an exposure row is
    # under its own state, else its premises', else the insured's address, and how many
    # the insured's address placed is counted for the screen to say. A share is known only
    # when its part and the whole are (a row lacking its amount leaves both unknown, never
    # a share of the known part).
    exposure_parts: dict[str, list[AmountOut]] = defaultdict(list)
    exposure_whole: Decimal | None = None
    placed_by_insured = 0
    if measure and by != "line":
        dim = "state" if by == "state" else "industry_type"
        for h in helds.values():
            for part, (_, amounts) in h.parts.get(measure, {}).get(dim, {}).items():
                exposure_parts[part].extend(amounts)
            if dim == "state":
                placed_by_insured += h.by_insured.get(measure, {}).get("state", 0)
        exposure_whole = combined(a for amounts in exposure_parts.values() for a in amounts).value
        # A cut with exposure but no reported line is still a row, so the shares add up.
        for part in exposure_parts:
            grouped.setdefault(part, [])
    names = _labels(db, organisation_id, by)
    out_rows = []
    for key, members in sorted(
        grouped.items(), key=lambda kv: (kv[0] == UNKNOWN, -sum(r.premium or 0 for r in kv[1]))
    ):
        given = [r for r in members if r.premium is not None]
        lacking = [r for r in members if r.premium is None]
        premium = sum((r.premium for r in given if r.premium is not None), Decimal(0))
        out_rows.append(
            PremiumRowOut(
                key=key,
                label=names.get(key, key) if key != UNKNOWN else "unknown",
                lines=Count(
                    key="lines", label="Lines", count=len({r.submission_id for r in members}),
                    queue={"cut": _cut(of, line_key, by, key, "all")},
                ),
                reported=len(given),
                lacking=Count(
                    key="lacking", label="Lacking the line's premium",
                    count=len({r.submission_id for r in lacking}),
                    queue={"cut": _cut(of, line_key, by, key, "lacking")},
                ),
                premium=premium if given else None,
                share_of_premium=share(premium, total) if given else None,
                share_of_exposure=share(combined(exposure_parts[key]).value, exposure_whole)
                if measure and by != "line" and key in exposure_parts
                else None,
            )
        )  # fmt: skip
    return PremiumBookOut(
        of=of,
        by=by,
        line=line,
        measure=measure_label(measure) if measure else None,
        outcomes=len({r.submission_id for r in rows}),
        reported=sum(1 for r in rows if r.premium is not None),
        lacking=sum(1 for r in rows if r.premium is None),
        premium=total if any(r.premium is not None for r in rows) else None,
        rows=out_rows,
        per_unit=_per_unit(of, rows, helds, measure) if measure else None,
        synthetic=sum(1 for e in shown if e.synthetic),
        exposure_rows=sum(a.rows for amounts in exposure_parts.values() for a in amounts),
        exposure_placed_by_insured=placed_by_insured,
    )


def _per_unit(
    of: Of, rows: list[Reported], helds: dict[uuid.UUID, Held], measure: Key
) -> PerUnitOut:
    line = measure[0]
    on_line = [r for r in rows if r.line.value == line]
    resting = [
        r
        for r in on_line
        if r.premium is not None and _measure_of(helds.get(r.submission_id), measure) is not None
    ]
    premium = sum((r.premium for r in resting if r.premium is not None), Decimal(0))
    amount = sum(
        (_measure_of(helds.get(r.submission_id), measure) or Decimal(0) for r in resting),
        Decimal(0),
    )
    return PerUnitOut(
        line=Line(line),
        measure=measure_label(measure),
        premium=premium if resting else None,
        amount=amount if resting else None,
        per_unit=(premium / amount).quantize(Decimal("0.000001")) if resting and amount else None,
        rests_on=Count(
            key="rests_on", label="Rests on", count=len(resting),
            queue={"cut": "perunit:" + encode(of, *measure)},
        ),
        left_out=len(on_line) - len(resting),
    )  # fmt: skip


def _labels(db: Session, organisation_id: uuid.UUID, by: By) -> dict[str, str]:
    if by == "line":
        return dict(LINE_LABELS)
    if by == "industry_type":
        from app.portfolio.views import industry_names

        return industry_names(db, organisation_id)
    return {}
