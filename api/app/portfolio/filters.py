"""The portfolio's filter bar, as SQL conditions on `submission`.

The work queue applies the same conditions (`app/queue/filters.py`), so a count in
the portfolio opens the very submissions it counted. Each condition stands alone (it
joins nothing), so it can be added to any select of submissions.

What the portfolio means by each:

- **Period:** the effective date. A submission without one is in no period.
- **Governing state:** a submission is in every state one of its requested lines is
  written in; with no line's state known it is under "unknown".
- **Industry type:** from the insured's SIC code through the current appetite version's
  mapping; with no code, an unmapped code or no approved version it is "unknown".
- **Reached a stage:** its stage is that one or later on the way to ready for rating, the
  activity log shows it moved there or further, or it has an outcome (only a submission
  ready for rating gets one). The closed history logs no stage changes, so an ended one
  without a quote counts only as received.
- **Outcome:** it has an outcome of that kind. Quoted means a quoted outcome, or a bound
  one (recording it creates the quote); a withdrawal without one is not a quote, and
  neither is an indication (contract C10).
- **Office:** the submission's broker office, or its producer's when it names none.
- **Cut:** a set the portfolio's own views define (`app.portfolio.cuts`), so a figure
  that no plain filter can open (an exposure part, a size band, a time on the Operations
  page) still opens exactly the submissions behind it.
- **Removed records** (depth contract DP12) count for nothing: a premises or building a
  person removed is no premises and has no value.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date
from typing import Annotated, Literal

from fastapi import Query
from sqlalchemy import ColumnElement, and_, cast, exists, false, func, not_, or_, select
from sqlalchemy.orm import Session, aliased

from app.enums import Line, OutcomeKind, ScoreState, Stage, Tier
from app.models import (
    ActivityEvent,
    Building,
    Insured,
    Location,
    Outcome,
    Score,
    SicMapping,
    Submission,
    VehicleGroup,
)
from app.rules.industry import current_appetite_version
from app.workflow import OPEN_STAGES

UNKNOWN = "unknown"

# The way to ready for rating, in order. "Bound" is past it.
PIPELINE: tuple[Stage, ...] = (
    Stage.RECEIVED,
    Stage.EXTRACTED,
    Stage.CLEARED,
    Stage.TRIAGED,
    Stage.IN_REVIEW,
    Stage.READY_FOR_RATING,
)
ENDINGS: tuple[Stage, ...] = (
    Stage.BOUND,
    Stage.LOST,
    Stage.WITHDRAWN,
    Stage.DECLINED,
    Stage.BLOCKED,
)

OutcomeFilter = Literal["quoted", "bound", "lost", "withdrawn", "indicated"]
LackingFilter = Literal[
    "annual_revenue", "annual_payroll", "total_insured_value", "vehicles", "premises"
]  # fmt: skip


@dataclass
class PortfolioFilters:
    """The filter bar. Every field is also a work-queue filter of the same name."""

    effective_from: date | None = None
    effective_to: date | None = None
    underwriter_id: uuid.UUID | None = None
    unassigned: bool = False
    broker_id: uuid.UUID | None = None
    office_id: uuid.UUID | None = None
    producer_id: uuid.UUID | None = None
    line: Line | None = None
    industry_type: Annotated[
        str | None, Query(description='An industry type\'s key, or "unknown"')
    ] = None
    segment: str | None = None
    state: Annotated[
        str | None, Query(description='A two-letter governing state, or "unknown"')
    ] = None
    tier: Tier | None = None
    score_state: ScoreState | None = None
    triaged: bool | None = None
    stage: Stage | None = None
    open: bool = False
    # Not on the bar: the portfolio's links add them to open what a count counted. A row
    # for a line or state adds `and_line` or `and_state`, so it narrows the bar's own
    # line or state instead of replacing it (a submission has several of each).
    outcome: OutcomeFilter | None = None
    reached: Stage | None = None
    and_line: Line | None = None
    and_state: str | None = None
    lacking: LackingFilter | None = None
    cut: Annotated[
        str | None, Query(max_length=1000, description="A set a portfolio figure opens")
    ] = None


def later_than(stage: Stage) -> tuple[Stage, ...]:
    """The stages that mean `stage` was reached: itself and those after it on the way to
    ready for rating, and bound."""
    if stage not in PIPELINE:
        return (stage,)
    return (*PIPELINE[PIPELINE.index(stage) :], Stage.BOUND)


def reached_condition(stage: Stage) -> ColumnElement[bool]:
    if stage == Stage.RECEIVED:
        return Submission.id.is_not(None)
    later = [s.value for s in later_than(stage)]
    logged = exists(
        select(ActivityEvent.id).where(
            ActivityEvent.organisation_id == Submission.organisation_id,
            ActivityEvent.submission_id == Submission.id,
            ActivityEvent.action == "submission.stage_changed",
            ActivityEvent.details["to_stage"].astext.in_(later),
        )
    )
    parts = [Submission.stage.in_(later), logged]
    if stage in PIPELINE:
        # Only a submission that was ready for rating has an outcome.
        parts.append(
            exists(
                select(Outcome.id).where(
                    Outcome.organisation_id == Submission.organisation_id,
                    Outcome.submission_id == Submission.id,
                )
            )
        )
    return or_(*parts)


def reached(stage_now: Stage, logged_to: set[str], has_outcome: bool) -> set[Stage]:
    """The same rule as `reached_condition`, for a submission already read."""
    found = {Stage.RECEIVED}
    for stage in PIPELINE[1:]:
        later = later_than(stage)
        if stage_now in later or any(s.value in logged_to for s in later) or has_outcome:
            found.add(stage)
    return found


# Recording bound creates the quoted outcome if none exists (contract C10), so it means the
# submission was quoted. Lost does not: lost after an indication with no quote is not a
# quote, and a lost that was quoted has its
# quoted outcome. A withdrawal alone is not a quote either.
QUOTED_KINDS = (OutcomeKind.QUOTED, OutcomeKind.BOUND)


def outcome_condition(kind: OutcomeKind) -> ColumnElement[bool]:
    kinds = QUOTED_KINDS if kind == OutcomeKind.QUOTED else (kind,)
    return exists(
        select(Outcome.id).where(
            Outcome.organisation_id == Submission.organisation_id,
            Outcome.submission_id == Submission.id,
            Outcome.kind.in_(kinds),
        )
    )


def _line_state(line: Line) -> ColumnElement[str]:
    found: ColumnElement[str] = Submission.requested_coverage[line.value]["governing_state"].astext
    return found


def has_line(line: Line) -> ColumnElement[bool]:
    return and_(
        Submission.lines.contains(cast([line.value], Submission.lines.type)),
        not_(Submission.dropped_lines.contains([{"line": line.value}])),
    )


def state_condition(state: str) -> ColumnElement[bool]:
    if state == UNKNOWN:
        return and_(
            *(
                or_(not_(has_line(line)), func.coalesce(_line_state(line), "") == "")
                for line in Line
            )
        )
    return or_(*(and_(has_line(line), _line_state(line) == state) for line in Line))


def states_of(lines: list[str], coverage: dict[str, object]) -> set[str]:
    """The governing states of a submission's requested lines (the same rule as
    `state_condition`); empty when none is known."""
    found: set[str] = set()
    for line in lines:
        block = coverage.get(line)
        if isinstance(block, dict):
            value = block.get("governing_state")
            if isinstance(value, str) and value:
                found.add(value)
    return found


def _codes(db: Session, organisation_id: uuid.UUID, **where: str) -> list[str] | None:
    """The SIC codes the current appetite version maps to an industry type (or to any
    with the given key or segment); None with no approved version."""
    from app.models import IndustryType

    version = current_appetite_version(db, organisation_id)
    if version is None:
        return None
    query = (
        select(SicMapping.sic_code)
        .join(
            IndustryType,
            and_(
                IndustryType.version_id == SicMapping.version_id,
                IndustryType.key == SicMapping.industry_type_key,
            ),
        )
        .where(SicMapping.version_id == version.id)
    )
    if "key" in where:
        query = query.where(IndustryType.key == where["key"])
    if "segment" in where:
        query = query.where(IndustryType.segment == where["segment"])
    return list(db.scalars(query))


def _insured_with(codes: list[str]) -> ColumnElement[bool]:
    # Its own alias: the work queue's select already joins `insured`.
    insured = aliased(Insured)
    return Submission.insured_id.in_(
        select(insured.id).where(
            insured.organisation_id == Submission.organisation_id, insured.sic_code.in_(codes)
        )
    )


def industry_condition(db: Session, organisation_id: uuid.UUID, key: str) -> ColumnElement[bool]:
    mapped = _codes(db, organisation_id)
    if key == UNKNOWN:
        if mapped is None:
            return Submission.id.is_not(None)
        return not_(_insured_with(mapped))
    codes = _codes(db, organisation_id, key=key)
    return _insured_with(codes) if codes else false()


def segment_condition(db: Session, organisation_id: uuid.UUID, segment: str) -> ColumnElement[bool]:
    codes = _codes(db, organisation_id, segment=segment)
    return _insured_with(codes) if codes else false()


def _current_score(**where: object) -> ColumnElement[bool]:
    # Its own alias: the work queue's select already joins the current score.
    score = aliased(Score)
    return exists(
        select(score.id).where(
            score.organisation_id == Submission.organisation_id,
            score.submission_id == Submission.id,
            score.is_current,
            *(getattr(score, name) == value for name, value in where.items()),
        )
    )


def conditions(
    db: Session, organisation_id: uuid.UUID, f: PortfolioFilters
) -> list[ColumnElement[bool]]:
    """Every filter in `f` as a condition on `submission`, for `organisation_id`."""
    found: list[ColumnElement[bool]] = [Submission.organisation_id == organisation_id]
    found += _range(f.effective_from, f.effective_to)
    if f.unassigned:
        found.append(Submission.assigned_underwriter_id.is_(None))
    elif f.underwriter_id:
        found.append(Submission.assigned_underwriter_id == f.underwriter_id)
    if f.broker_id:
        found.append(Submission.broker_id == f.broker_id)
    if f.office_id:
        found.append(office_condition(f.office_id))
    if f.line:
        found.append(has_line(f.line))
    if f.tier:
        found.append(_current_score(tier=f.tier))
    if f.score_state:
        found.append(_current_score(state=f.score_state))
    if f.stage:
        found.append(Submission.stage == f.stage)
    if f.industry_type:
        found.append(industry_condition(db, organisation_id, f.industry_type))
    return found + extra_conditions(db, organisation_id, f)


def extra_conditions(
    db: Session, organisation_id: uuid.UUID, f: PortfolioFilters
) -> list[ColumnElement[bool]]:
    """The filters the work queue did not have before the portfolio: the queue adds these
    to its own (`app/queue/filters.py`)."""
    found: list[ColumnElement[bool]] = []
    if f.producer_id:
        found.append(Submission.producer_id == f.producer_id)
    if f.segment:
        found.append(segment_condition(db, organisation_id, f.segment))
    if f.state:
        found.append(state_condition(f.state))
    if f.triaged is not None:
        found.append(_current_score() if f.triaged else not_(_current_score()))
    if f.open:
        found.append(Submission.stage.in_(OPEN_STAGES))
    if f.outcome:
        found.append(outcome_condition(OutcomeKind(f.outcome)))
    if f.reached:
        found.append(reached_condition(f.reached))
    if f.and_line:
        found.append(has_line(f.and_line))
    if f.and_state:
        found.append(state_condition(f.and_state))
    if f.lacking:
        found.append(lacking_condition(f.lacking))
    if f.cut:
        from app.portfolio import cuts

        found.append(cuts.condition(db, organisation_id, f.cut))
    return found


def office_of_submission() -> ColumnElement[uuid.UUID]:
    """The submission's office, or its producer's when it names none: the work queue's
    own rule (`app.queue.filters`), so the office filter is the same in both."""
    from app.queue.filters import office_of_submission as of_submission

    found: ColumnElement[uuid.UUID] = of_submission()
    return found


def office_condition(office_id: uuid.UUID) -> ColumnElement[bool]:
    return office_of_submission() == office_id


def lacking_condition(measure: str) -> ColumnElement[bool]:
    """The measure applies to the submission but its value is missing (the same rule as
    `book.read`): no revenue or payroll on the insured; on property, no building or one
    without all three values; on commercial auto, no vehicles; no premises at all."""
    if measure in ("annual_revenue", "annual_payroll"):
        insured = aliased(Insured)
        return Submission.insured_id.in_(
            select(insured.id).where(
                insured.organisation_id == Submission.organisation_id,
                getattr(insured, measure).is_(None),
            )
        )
    if measure == "total_insured_value":
        location, building = aliased(Location), aliased(Building)
        buildings = (
            select(building.id)
            .join(location, location.id == building.location_id)
            .where(
                location.organisation_id == Submission.organisation_id,
                location.submission_id == Submission.id,
                location.removed_at.is_(None),
                building.removed_at.is_(None),
            )
        )
        incomplete = buildings.where(
            or_(
                building.building_value.is_(None),
                building.contents_value.is_(None),
                building.business_income_value.is_(None),
            )
        )
        return and_(has_line(Line.PROPERTY), or_(not_(exists(buildings)), exists(incomplete)))
    if measure == "vehicles":
        group = aliased(VehicleGroup)
        return and_(
            has_line(Line.COMMERCIAL_AUTO),
            not_(
                exists(
                    select(group.id).where(
                        group.organisation_id == Submission.organisation_id,
                        group.submission_id == Submission.id,
                        group.removed_at.is_(None),
                    )
                )
            ),
        )
    location = aliased(Location)
    return not_(
        exists(
            select(location.id).where(
                location.organisation_id == Submission.organisation_id,
                location.submission_id == Submission.id,
                location.removed_at.is_(None),
            )
        )
    )


def _range(start: date | None, end: date | None) -> list[ColumnElement[bool]]:
    found: list[ColumnElement[bool]] = []
    if start:
        found.append(Submission.effective_date >= start)
    if end:
        found.append(Submission.effective_date <= end)
    return found


def range_conditions(start: date | None, end: date | None) -> list[ColumnElement[bool]]:
    """The period alone, for the queue (which reads the other filters itself)."""
    return _range(start, end)
