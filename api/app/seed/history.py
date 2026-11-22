"""Seed step: the closed history, its outcomes arriving through the outcome import
(contract section 8; depth contract DP8).

About 600 closed submissions over the 36 months before the as-of date, from the 8
brokers. A declined submission, or one withdrawn before a quote, is written ended, as the
history has it: it never reached ready for rating. A quoted one is written ready for
rating, and its outcomes (the quote, then bound, lost or withdrawn) arrive through the
outcome import the generator writes (0.6.0, `dataset.outcome_import`), landed by
`app.handoff.imports` exactly as a file a person loads: each row through the function a
person's outcome uses, its quote's snapshot marked reconstructed. The outcomes' source is
`synthetic_history`, which the screens show as synthetic. No premium is invented: the
figures are the synthetic system's report, as the file gives them.

Since generator 0.4.0 the history also carries what an import would bring beside the
ending: each line's governing state and limits, the insured's premises (with values when
property was requested), the vehicles on commercial auto, and the underwriter who worked
it. Every value comes with its fact, from the import that stands behind it.
"""

from __future__ import annotations

from datetime import UTC, datetime, time
from decimal import Decimal
from typing import Any

from uw_synth.models import anniversary

from app import activity
from app.enums import ActorType, FactSource, OutcomeSource, RoleKey, Stage
from app.handoff import imports
from app.models import Building, Fact, Location, Submission, VehicleGroup
from app.seed.context import SeedContext

ACTOR = "synthetic history"
PROVIDER = "synthetic-history"
IMPORT_FILENAME = "synthetic-history-outcomes.csv"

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
        # A quoted one waits ready for rating until its outcomes land from the import.
        quoted = closed.quoted_on is not None
        stage = Stage.READY_FOR_RATING if quoted else _ENDINGS[closed.ending]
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
            stage_entered_at=_at(closed.quoted_on if quoted else closed.ended_on),
            received_at=_at(closed.received_on),
            # Unquoted, the history stands in for the ending's move (DP1): closed when it
            # ended. Quoted, the import's ending closes it.
            closed_at=None if quoted else _at(closed.ended_on),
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
        activity.record(
            db,
            organisation_id=org_id,
            action="submission.imported",
            subject_type="submission",
            subject_id=submission.id,
            submission_id=submission.id,
            summary=(
                "Loaded from the synthetic history: quoted, its outcomes from the import"
                if quoted
                else f"Loaded from the synthetic history: {closed.ending}"
            ),
            actor_type=ActorType.SYSTEM,
            actor_label=ACTOR,
            # The dates the event record takes from the history (`app.events`): received,
            # and the ending of one never quoted. A quoted one's quote and ending are the
            # import's outcomes, each its own event at its date and time.
            details={
                "synthetic": True,
                "ending": closed.ending,
                "stage": stage.value,
                "received_on": closed.received_on.isoformat(),
                "quoted_on": None,
            },
            occurred_at=_at(closed.received_on if quoted else closed.ended_on),
        )
    db.flush()
    _import_outcomes(context)


def _import_outcomes(context: SeedContext) -> None:
    """The generator's outcome import, loaded as a file is, by the system."""
    rows = [
        {
            "reference": row.reference,
            "insured_name": row.insured_name,
            "effective_date": row.effective_date.isoformat(),
            "kind": row.kind,
            "occurred_on": row.occurred_on.isoformat(),
            "occurred_at": row.occurred_at.strftime("%H:%M") if row.occurred_at else None,
            "premium": row.premium,
            **{f"premium_{line}": premium for line, premium in row.line_premiums.items()},
        }
        for row in context.dataset.outcome_import
    ]
    if not rows:
        return
    result = imports.load(
        context.db,
        context.organisation.id,
        None,
        IMPORT_FILENAME,
        imports.csv_of(rows),
        context.dataset.as_of,
        source=OutcomeSource.SYNTHETIC_HISTORY,
    )
    waiting = len(result.outcome_import.unmatched or [])
    if waiting:
        raise RuntimeError(f"{waiting} rows of the synthetic outcome import did not land")


def _plain(value: Any) -> Any:
    """A value as a fact holds it: money as a string, a choice as its value."""
    if isinstance(value, Decimal):
        return str(value)
    return getattr(value, "value", value)
