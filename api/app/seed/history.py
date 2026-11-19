"""Seed step: the closed history, standing in for an outcome import (contract section 8).

About 600 closed submissions over the 36 months before the as-of date, from the 8
brokers, each ended as declined, withdrawn, lost or bound, with its outcomes: a quoted
outcome when it was quoted, then bound, lost or withdrawn. Their outcomes' source is
`synthetic_history`, which the screens show as synthetic. No premium is invented: an
outcome holds one only when a person or an import reported it.

Since generator 0.4.0 the history also carries what an import would bring beside the
ending: each line's governing state and limits, the insured's premises (with values when
property was requested), the vehicles on commercial auto, and the underwriter who worked
it. Every value comes with its fact, from the import that stands behind it.
"""

from __future__ import annotations

from datetime import UTC, datetime, time
from decimal import Decimal
from typing import Any

from uw_synth import models as synth
from uw_synth.models import anniversary

from app import activity
from app.enums import ActorType, FactSource, OutcomeKind, OutcomeSource, RoleKey, Stage
from app.models import Building, Fact, Location, Outcome, Submission, VehicleGroup
from app.seed.context import SeedContext

ACTOR = "synthetic history"
PROVIDER = "synthetic-history"

_ENDINGS: dict[str, Stage] = {
    "declined": Stage.DECLINED,
    "withdrawn": Stage.WITHDRAWN,
    "lost": Stage.LOST,
    "bound": Stage.BOUND,
}


def _at(day: object) -> datetime:
    return datetime.combine(day, time(12, 0), tzinfo=UTC)  # type: ignore[arg-type]


def run(context: SeedContext) -> None:
    db, org_id = context.db, context.organisation.id
    insureds = {i.id: i for i in context.dataset.insureds}
    underwriters = sorted(
        (u for u in context.users.values() if RoleKey.UNDERWRITER in u.role_keys),
        key=lambda u: u.name,
    )
    for closed in context.dataset.history:
        stage = _ENDINGS[closed.ending]
        coverage = closed.requested_coverage.model_dump(mode="json", exclude_none=True)
        # Who worked it, as the import would say; the same one every time for a seed.
        underwriter = underwriters[closed.id.int % len(underwriters)] if underwriters else None
        submission = Submission(
            id=closed.id,
            organisation_id=org_id,
            reference=closed.reference,
            insured_id=closed.insured_id,
            broker_id=closed.broker_id,
            producer_id=closed.producer_id,
            lines=list(closed.lines),
            effective_date=closed.effective_date,
            expiration_date=anniversary(closed.effective_date),
            stage=stage,
            stage_entered_at=_at(closed.ended_on),
            received_at=_at(closed.received_on),
            # The import stands in for the ending's move (DP1): closed when it ended.
            closed_at=_at(closed.ended_on),
            requested_coverage=coverage,
            assigned_underwriter_id=underwriter.id if underwriter else None,
        )
        db.add(submission)
        db.flush()
        insured = insureds[closed.insured_id]
        # Every value a source supplies has its fact: here the import that stands behind it.
        values: list[tuple[str, Any, str, Any]] = [
            ("submission", submission.id, "lines", list(closed.lines)),
            ("submission", submission.id, "effective_date", closed.effective_date.isoformat()),
            ("insured", closed.insured_id, "legal_name", insured.legal_name),
            ("insured", closed.insured_id, "tax_id", insured.tax_id),
            ("insured", closed.insured_id, "annual_revenue", str(insured.annual_revenue)),
            ("insured", closed.insured_id, "annual_payroll", str(insured.annual_payroll)),
            *(
                [("insured", closed.insured_id, "sic_code", insured.sic_code)]
                if insured.sic_code
                else []
            ),
            *(
                ("submission", submission.id, f"requested_coverage.{line}.{name}", value)
                for line, block in coverage.items()
                for name, value in block.items()
            ),
        ]
        for loc in closed.locations:
            location = Location(
                organisation_id=org_id,
                submission_id=submission.id,
                number=loc.number,
                latitude=loc.latitude,
                longitude=loc.longitude,
                street=loc.address.street,
                city=loc.address.city,
                state=loc.address.state,
                postal_code=loc.address.postal_code,
                county=loc.address.county,
            )
            db.add(location)
            db.flush()
            values += [
                ("location", location.id, field, value)
                for field, value in loc.address.model_dump(exclude_none=True).items()
            ]
            for b in loc.buildings:
                building = Building(
                    organisation_id=org_id, location_id=location.id, **b.model_dump()
                )
                db.add(building)
                db.flush()
                values += [
                    ("building", building.id, field, _plain(value))
                    for field, value in b.model_dump(exclude={"number", "description"}).items()
                ]
        for group in closed.vehicle_groups:
            row = VehicleGroup(
                organisation_id=org_id, submission_id=submission.id, **group.model_dump()
            )
            db.add(row)
            db.flush()
            values += [
                ("vehicle_group", row.id, field, _plain(value))
                for field, value in group.model_dump().items()
                if value is not None
            ]
        for subject_type, subject_id, field, value in values:
            db.add(
                Fact(
                    organisation_id=org_id,
                    submission_id=submission.id,
                    subject_type=subject_type,
                    subject_id=subject_id,
                    field=field,
                    value=value,
                    source_type=FactSource.PROVIDER,
                    provider=PROVIDER,
                    provider_version=context.dataset.generator_version,
                    confidence=Decimal(1),
                    flags=[],
                )
            )
        for outcome in _outcomes(closed):
            db.add(Outcome(organisation_id=org_id, submission_id=submission.id, **outcome))
        activity.record(
            db,
            organisation_id=org_id,
            action="submission.imported",
            subject_type="submission",
            subject_id=submission.id,
            submission_id=submission.id,
            summary=f"Loaded from the synthetic history: {closed.ending}",
            actor_type=ActorType.SYSTEM,
            actor_label=ACTOR,
            # The dates the event record takes from the import (`app.events`).
            details={
                "synthetic": True,
                "ending": closed.ending,
                "stage": stage.value,
                "received_on": closed.received_on.isoformat(),
                "quoted_on": closed.quoted_on.isoformat() if closed.quoted_on else None,
            },
            occurred_at=_at(closed.ended_on),
        )
    db.flush()


def _plain(value: Any) -> Any:
    """A value as a fact holds it: money as a string, a choice as its value."""
    if isinstance(value, Decimal):
        return str(value)
    return getattr(value, "value", value)


def _outcomes(closed: synth.ClosedSubmission) -> list[dict[str, object]]:
    """Quoted when it was quoted, then how it ended. A declined submission, or one
    withdrawn before a quote, has no outcome: it never reached ready for rating."""
    source = OutcomeSource.SYNTHETIC_HISTORY
    found: list[dict[str, object]] = []
    if closed.quoted_on is not None:
        found.append(
            {"kind": OutcomeKind.QUOTED, "occurred_on": closed.quoted_on, "source": source}
        )
        found.append(
            {"kind": OutcomeKind(closed.ending), "occurred_on": closed.ended_on, "source": source}
        )
    return found
