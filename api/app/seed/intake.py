"""Seed step: the synthetic book of submissions, as intake would have received them.

The generator (`uw_synth`) invents the outside world: brokers, insureds and what each
submission package says. This step loads it and adds the workbench's own state: how
far each submission has got, who it is assigned to, and its history.

It still places submissions at later stages (cleared, triaged, in review) itself. The
contract step stops the seeded book at "extracted" and gives each stage its own seed
step that runs that stage's code (AGENTS.md, "Synthetic data").
"""

from __future__ import annotations

import random
import uuid
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

from uw_synth import models as synth

from app import activity, workflow
from app.enums import ActorType, FactSource, FactStatus, RoleKey, Stage
from app.models import (
    Broker,
    Building,
    Fact,
    Insured,
    LiabilityExposure,
    Location,
    Loss,
    Producer,
    Submission,
)
from app.seed.context import SeedContext

SEED_ACTOR = "seed"
SEED_PROVIDER = "synthetic-seed"

# How far the seeded submissions have got. Later stages need rating results and decisions,
# which arrive with their milestones.
STAGE_WEIGHTS: list[tuple[Stage, int]] = [
    (Stage.RECEIVED, 5),
    (Stage.EXTRACTED, 8),
    (Stage.CLEARED, 8),
    (Stage.TRIAGED, 15),
    (Stage.IN_REVIEW, 14),
]
_PIPELINE = [stage for stage, _ in STAGE_WEIGHTS]

NOTES = [
    "Asked the broker for updated roof information on the main building.",
    "Loss runs look complete for all five years. Reviewing the large loss detail.",
    "Sprinkler status on the schedule does not match the broker's email. Checking.",
    "Called the producer; they expect two other markets to quote.",
]


def _address(address: synth.Address) -> dict[str, str]:
    return address.model_dump()


def _json(value: Any) -> Any:
    """A value as it is stored in a fact: JSON, with money and dates as strings."""
    if isinstance(value, Decimal | date | uuid.UUID):
        return str(value)
    return value


class _Loader:
    def __init__(self, context: SeedContext) -> None:
        self.db = context.db
        self.org_id = context.organisation.id
        self.dataset = dataset = context.dataset
        users = context.users
        self.rng = random.Random(dataset.seed)
        self.underwriters = [u for u in users.values() if RoleKey.UNDERWRITER in u.role_keys]
        self.assistant = next(
            u for u in users.values() if RoleKey.UNDERWRITING_ASSISTANT in u.role_keys
        )
        # "Now" for the seeded history: the start of the as-of day.
        self.now = datetime.combine(dataset.as_of, time(0, 0), tzinfo=UTC)

    def load(self) -> None:
        for broker in self.dataset.brokers:
            self.db.add(
                Broker(
                    id=broker.id,
                    organisation_id=self.org_id,
                    name=broker.name,
                    appointed=broker.appointed,
                    email_domain=broker.email_domain,
                    **_address(broker.address),
                )
            )
            for producer in broker.producers:
                self.db.add(
                    Producer(
                        id=producer.id,
                        organisation_id=self.org_id,
                        broker_id=broker.id,
                        name=producer.name,
                        email=producer.email,
                        phone=producer.phone,
                    )
                )
        for insured in self.dataset.insureds:
            self.db.add(
                Insured(
                    organisation_id=self.org_id,
                    **insured.model_dump(exclude={"mailing_address"}),
                    **_address(insured.mailing_address),
                )
            )
        self.db.flush()
        insureds = {i.id: i for i in self.dataset.insureds}
        stages = [stage for stage, _ in STAGE_WEIGHTS]
        weights = [weight for _, weight in STAGE_WEIGHTS]
        for submission in self.dataset.submissions:
            stage = self.rng.choices(stages, weights=weights)[0]
            self.submission(submission, insureds[submission.insured_id], stage)
        self.db.flush()

    def fact(
        self,
        submission_id: uuid.UUID,
        subject_type: str,
        subject_id: uuid.UUID,
        values: dict[str, Any],
        reviewed_at: datetime | None,
    ) -> None:
        for field, value in values.items():
            self.db.add(
                Fact(
                    organisation_id=self.org_id,
                    submission_id=submission_id,
                    subject_type=subject_type,
                    subject_id=subject_id,
                    field=field,
                    value=_json(value),
                    source_type=FactSource.PROVIDER,
                    provider=SEED_PROVIDER,
                    provider_version=self.dataset.generator_version,
                    confidence=Decimal("1.000"),
                    status=FactStatus.CONFIRMED if reviewed_at else FactStatus.PROPOSED,
                    reviewed_by_user_id=self.assistant.id if reviewed_at else None,
                    reviewed_at=reviewed_at,
                )
            )

    def event(
        self, submission: Submission, when: datetime, action: str, summary: str, **details: Any
    ) -> None:
        activity.record(
            self.db,
            organisation_id=self.org_id,
            action=action,
            subject_type="submission",
            subject_id=submission.id,
            submission_id=submission.id,
            summary=summary,
            actor_type=ActorType.SYSTEM,
            actor_label=SEED_ACTOR,
            details={"seeded": True, **details},
            occurred_at=when,
        )

    def submission(self, source: synth.Submission, insured: synth.Insured, stage: Stage) -> None:
        rng = self.rng
        received_at = source.email.received_at
        # Spread the stage changes between receipt and "now".
        steps = _PIPELINE.index(stage)
        span = (self.now - received_at).total_seconds()
        offsets = sorted(rng.uniform(0.02, 0.98) * span for _ in range(steps))
        entered = [received_at] + [received_at + timedelta(seconds=int(o)) for o in offsets]

        underwriter = None
        if steps >= _PIPELINE.index(Stage.TRIAGED):
            underwriter = rng.choice(self.underwriters)
        # Facts are reviewed by the time a submission has cleared.
        reviewed_at = entered[2] if steps >= _PIPELINE.index(Stage.CLEARED) else None

        submission = Submission(
            id=source.id,
            organisation_id=self.org_id,
            reference=source.reference,
            insured_id=source.insured_id,
            broker_id=source.broker_id,
            producer_id=source.producer_id,
            lines=list(source.lines),
            effective_date=source.effective_date,
            expiration_date=source.expiration_date,
            stage=stage,
            stage_entered_at=entered[-1],
            received_at=received_at,
            assigned_underwriter_id=underwriter.id if underwriter else None,
            prior_carrier=source.prior_carrier,
            originating_email=source.email.model_dump(mode="json"),
            requested_coverage=source.requested_coverage.model_dump(mode="json", exclude_none=True),
        )
        self.db.add(submission)
        self.db.flush()

        self.fact(
            submission.id,
            "insured",
            insured.id,
            {
                "legal_name": insured.legal_name,
                "tax_id": insured.tax_id,
                "industry_code": insured.industry_code,
            },
            reviewed_at,
        )
        self.fact(
            submission.id,
            "submission",
            submission.id,
            {"effective_date": source.effective_date, "lines": list(source.lines)},
            reviewed_at,
        )

        for loc in source.locations:
            location = Location(
                organisation_id=self.org_id,
                submission_id=submission.id,
                number=loc.number,
                latitude=loc.latitude,
                longitude=loc.longitude,
                **_address(loc.address),
            )
            self.db.add(location)
            self.db.flush()
            for b in loc.buildings:
                values = b.model_dump()
                building = Building(organisation_id=self.org_id, location_id=location.id, **values)
                self.db.add(building)
                self.db.flush()
                del values["number"], values["description"]
                self.fact(submission.id, "building", building.id, values, reviewed_at)

        for exposure in source.liability_exposures:
            row = LiabilityExposure(
                organisation_id=self.org_id, submission_id=submission.id, **exposure.model_dump()
            )
            self.db.add(row)
            self.db.flush()
            self.fact(
                submission.id,
                "liability_exposure",
                row.id,
                exposure.model_dump(include={"class_code", "exposure_basis", "exposure_amount"}),
                reviewed_at,
            )

        for loss in source.losses:
            loss_row = Loss(
                organisation_id=self.org_id, submission_id=submission.id, **loss.model_dump()
            )
            self.db.add(loss_row)
            self.db.flush()
            self.fact(
                submission.id,
                "loss",
                loss_row.id,
                loss.model_dump(include={"date_of_loss", "paid", "reserved", "status"}),
                reviewed_at,
            )

        self.event(
            submission,
            received_at,
            "submission.received",
            f"Received from {source.email.sender}",
            subject=source.email.subject,
        )
        for index in range(1, steps + 1):
            new_stage = _PIPELINE[index]
            self.event(
                submission,
                entered[index],
                "submission.stage_changed",
                f"Moved to {workflow.STAGE_LABELS[new_stage].lower()}",
                from_stage=_PIPELINE[index - 1].value,
                to_stage=new_stage.value,
            )
            if new_stage == Stage.TRIAGED and underwriter:
                self.event(
                    submission,
                    entered[index],
                    "submission.assigned",
                    f"Assigned to {underwriter.name}",
                    to_user_id=str(underwriter.id),
                )
        if stage == Stage.IN_REVIEW and underwriter and rng.random() < 0.5:
            when = entered[-1] + (self.now - entered[-1]) * rng.uniform(0.2, 0.9)
            activity.record(
                self.db,
                organisation_id=self.org_id,
                action="submission.note_added",
                subject_type="submission",
                subject_id=submission.id,
                submission_id=submission.id,
                summary="Added a note",
                user=underwriter,
                details={"seeded": True, "note": rng.choice(NOTES)},
                occurred_at=when,
            )


def run(context: SeedContext) -> None:
    _Loader(context).load()
