"""Seed step: the closed history, standing in for an outcome import (contract section 8).

About 600 closed submissions over the 36 months before the as-of date, from the 8
brokers, each ended as declined, withdrawn, lost or bound, with its outcomes: a quoted
outcome when it was quoted, then bound, lost or withdrawn. Their outcomes' source is
`synthetic_history`, which the screens show as synthetic. No premium is invented: an
outcome holds one only when a person or an import reported it.
"""

from __future__ import annotations

from datetime import UTC, datetime, time
from decimal import Decimal

from uw_synth import models as synth
from uw_synth.models import anniversary

from app import activity
from app.enums import ActorType, FactSource, OutcomeKind, OutcomeSource, Stage
from app.models import Fact, Outcome, Submission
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
    for closed in context.dataset.history:
        stage = _ENDINGS[closed.ending]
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
            requested_coverage={},
        )
        db.add(submission)
        db.flush()
        # Every value a source supplies has its fact: here the import that stands behind it.
        for subject_type, subject_id, field, value in (
            ("submission", submission.id, "lines", list(closed.lines)),
            ("submission", submission.id, "effective_date", closed.effective_date.isoformat()),
            ("insured", closed.insured_id, "legal_name", insureds[closed.insured_id].legal_name),
            ("insured", closed.insured_id, "tax_id", insureds[closed.insured_id].tax_id),
        ):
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
            details={"synthetic": True, "ending": closed.ending},
            occurred_at=_at(closed.ended_on),
        )
    db.flush()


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
