"""The filtered submissions, read once, with what the views count about each.

Every count the views give is a count of these entries, and every entry was chosen by
the same conditions the work queue applies (`filters`), so a figure and its link agree.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.enums import Line, OutcomeKind, OutcomeSource, ScoreState, Stage, Tier
from app.models import (
    ActivityEvent,
    Building,
    IndustryType,
    Insured,
    Location,
    Outcome,
    Score,
    SicMapping,
    Submission,
    VehicleGroup,
)
from app.portfolio import filters
from app.rules.industry import current_appetite_version


@dataclass(frozen=True)
class Industry:
    key: str
    name: str
    segment: str


@dataclass
class Entry:
    id: uuid.UUID
    reference: str
    lines: list[Line]
    stage: Stage
    effective_date: date | None
    broker_id: uuid.UUID
    # The submission's office, or its producer's (`filters.office_of_submission`).
    office_id: uuid.UUID | None
    producer_id: uuid.UUID | None
    underwriter_id: uuid.UUID | None
    states: set[str]
    industry: Industry | None
    tier: Tier | None  # None: not yet triaged
    score_state: ScoreState | None
    quoted: bool
    bound: bool
    # A recorded outcome of the kind "indicated": never a quote.
    indicated: bool
    synthetic: bool
    reached: set[Stage]
    annual_revenue: Decimal | None
    annual_payroll: Decimal | None
    # Known only when every building on it has all three values (contract P31).
    total_insured_value: Decimal | None
    vehicles: int | None
    premises: int | None
    outcomes: list[Outcome] = field(default_factory=list)


def industries(db: Session, organisation_id: uuid.UUID) -> dict[str, Industry]:
    """Each SIC code's industry type under the current appetite version."""
    version = current_appetite_version(db, organisation_id)
    if version is None:
        return {}
    rows = db.execute(
        select(SicMapping.sic_code, IndustryType.key, IndustryType.name, IndustryType.segment)
        .join(
            IndustryType,
            and_(
                IndustryType.version_id == SicMapping.version_id,
                IndustryType.key == SicMapping.industry_type_key,
            ),
        )
        .where(SicMapping.version_id == version.id)
    ).all()
    return {r.sic_code: Industry(r.key, r.name, r.segment) for r in rows}


def read(db: Session, organisation_id: uuid.UUID, f: filters.PortfolioFilters) -> list[Entry]:
    """The submissions `f` selects, with what each view needs about them."""
    rows = db.execute(
        select(
            Submission.id,
            Submission.reference,
            Submission.lines,
            Submission.dropped_lines,
            Submission.stage,
            Submission.effective_date,
            Submission.broker_id,
            filters.office_of_submission().label("office_id"),
            Submission.producer_id,
            Submission.assigned_underwriter_id,
            Submission.requested_coverage,
            Insured.sic_code,
            Insured.annual_revenue,
            Insured.annual_payroll,
        )
        .join(Insured, Insured.id == Submission.insured_id)
        .where(
            Insured.organisation_id == organisation_id,
            *filters.conditions(db, organisation_id, f),
        )
        .order_by(Submission.reference)
    ).all()
    ids = [r.id for r in rows]
    if not ids:
        return []

    scores = {
        s.submission_id: s
        for s in db.scalars(
            select(Score).where(
                Score.organisation_id == organisation_id,
                Score.submission_id.in_(ids),
                Score.is_current,
            )
        )
    }
    outcomes: dict[uuid.UUID, list[Outcome]] = defaultdict(list)
    for o in db.scalars(
        select(Outcome)
        .where(Outcome.organisation_id == organisation_id, Outcome.submission_id.in_(ids))
        .order_by(Outcome.occurred_on)
    ):
        outcomes[o.submission_id].append(o)
    logged: dict[uuid.UUID, set[str]] = defaultdict(set)
    imported: set[uuid.UUID] = set()
    for submission_id, action, to_stage, synthetic in db.execute(
        select(
            ActivityEvent.submission_id,
            ActivityEvent.action,
            ActivityEvent.details["to_stage"].astext,
            ActivityEvent.details["synthetic"].astext,
        ).where(
            ActivityEvent.organisation_id == organisation_id,
            ActivityEvent.submission_id.in_(ids),
            ActivityEvent.action.in_(("submission.stage_changed", "submission.imported")),
        )
    ):
        if action == "submission.stage_changed" and to_stage:
            logged[submission_id].add(to_stage)
        elif synthetic == "true":
            imported.add(submission_id)
    premises = dict(
        db.execute(
            select(Location.submission_id, func.count())
            .where(
                Location.organisation_id == organisation_id,
                Location.submission_id.in_(ids),
                Location.removed_at.is_(None),
            )
            .group_by(Location.submission_id)
        ).all()
    )
    vehicles = dict(
        db.execute(
            select(VehicleGroup.submission_id, func.sum(VehicleGroup.count))
            .where(
                VehicleGroup.organisation_id == organisation_id,
                VehicleGroup.submission_id.in_(ids),
                VehicleGroup.removed_at.is_(None),
            )
            .group_by(VehicleGroup.submission_id)
        ).all()
    )
    values: dict[uuid.UUID, list[Decimal | None]] = defaultdict(list)
    for submission_id, building in db.execute(
        select(Location.submission_id, Building)
        .join(Building, Building.location_id == Location.id)
        .where(
            Location.organisation_id == organisation_id,
            Building.organisation_id == organisation_id,
            Location.submission_id.in_(ids),
            # A premises or building a person removed counts for nothing (DP12).
            Location.removed_at.is_(None),
            Building.removed_at.is_(None),
        )
    ):
        values[submission_id].append(building.total_insured_value)

    by_code = industries(db, organisation_id)
    entries: list[Entry] = []
    for r in rows:
        score = scores.get(r.id)
        found = outcomes.get(r.id, [])
        kinds = {o.kind for o in found}
        building_values = values.get(r.id, [])
        tiv = (
            sum((v for v in building_values if v is not None), Decimal(0))
            if building_values and all(v is not None for v in building_values)
            else None
        )
        dropped = {item["line"] for item in r.dropped_lines}
        lines = [Line(line) for line in r.lines if line not in dropped]
        entries.append(
            Entry(
                id=r.id,
                reference=r.reference,
                lines=lines,
                stage=r.stage,
                effective_date=r.effective_date,
                broker_id=r.broker_id,
                office_id=r.office_id,
                producer_id=r.producer_id,
                underwriter_id=r.assigned_underwriter_id,
                states=filters.states_of(
                    [line.value for line in lines], r.requested_coverage or {}
                ),
                industry=by_code.get(r.sic_code) if r.sic_code else None,
                tier=score.tier if score else None,
                score_state=score.state if score else None,
                quoted=bool(kinds & set(filters.QUOTED_KINDS)),
                bound=OutcomeKind.BOUND in kinds,
                indicated=OutcomeKind.INDICATED in kinds,
                synthetic=r.id in imported
                or any(o.source == OutcomeSource.SYNTHETIC_HISTORY for o in found),
                reached=filters.reached(r.stage, logged.get(r.id, set()), bool(found)),
                annual_revenue=r.annual_revenue,
                annual_payroll=r.annual_payroll,
                total_insured_value=tiv,
                vehicles=int(vehicles[r.id]) if r.id in vehicles else None,
                premises=int(premises[r.id]) if r.id in premises else None,
                outcomes=found,
            )
        )
    return entries
