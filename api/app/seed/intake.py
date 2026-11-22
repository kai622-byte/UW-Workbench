"""Seed step: the synthetic book of submissions, as intake would have received them.

The generator (`uw_synth`) invents the outside world: brokers, insureds and what each
submission package says. This step loads it as intake would have left it: received, or
read and "extracted", with every value proposed and none yet reviewed. The book goes no
further here: each later stage has its own seed step that runs that stage's own code on
it (AGENTS.md, "Synthetic data"). The closed history is `history.py`'s.
"""

from __future__ import annotations

import hashlib
import random
import uuid
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

from uw_synth import models as synth
from uw_synth.documents import (
    RenderedDocument,
    render_broker_of_record_letter,
    render_documents,
)

from app import activity, storage, workflow
from app.enums import (
    ActorType,
    ClassTableSource,
    DocumentType,
    FactSource,
    FactStatus,
    ModelYearFrom,
    RoleKey,
    Stage,
)
from app.intake import text
from app.models import (
    Broker,
    BrokerOffice,
    Building,
    ClassRow,
    ClassTable,
    Document,
    DocumentPage,
    Exposure,
    ExposurePeriod,
    Fact,
    Insured,
    Location,
    Loss,
    LossPeriod,
    NamedInsured,
    Producer,
    Submission,
    UnderlyingPolicy,
    Vehicle,
    VehicleGroup,
)
from app.seed.context import SeedContext

SEED_ACTOR = "seed"
SEED_PROVIDER = "synthetic-seed"

# The seeded open book stops at "extracted" (contract section 8): most have been read.
STAGE_WEIGHTS: list[tuple[Stage, int]] = [
    (Stage.RECEIVED, 1),
    (Stage.EXTRACTED, 6),
]
_PIPELINE = [stage for stage, _ in STAGE_WEIGHTS]
# The planted cases clearance shows, of generator 0.6.0 and 0.6.1: kept read, so clearance
# runs on each (a plant drawn as only received would show nothing).
_CLEARANCE_PLANTS = {
    "second_wholesaler",
    "other_retailer",
    "sanctions_near_match",
    "too_early",
    "clearance_lapse",
    "broker_of_record_letter",
}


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
        self.class_tables()
        for broker in self.dataset.brokers:
            self.db.add(
                Broker(
                    id=broker.id,
                    organisation_id=self.org_id,
                    name=broker.name,
                    appointed=broker.appointed,
                    email_domain=broker.email_domain,
                    kind=broker.kind,
                    **_address(broker.address),
                )
            )
            for office in broker.offices:
                self.db.add(
                    BrokerOffice(
                        id=office.id,
                        organisation_id=self.org_id,
                        broker_id=broker.id,
                        name=office.name,
                        city=office.city,
                        state=office.state,
                    )
                )
            self.db.flush()
            for producer in broker.producers:
                self.db.add(
                    Producer(
                        id=producer.id,
                        organisation_id=self.org_id,
                        broker_id=broker.id,
                        name=producer.name,
                        email=producer.email,
                        phone=producer.phone,
                        office_id=producer.office_id,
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
            # The planted clearance cases are read, so clearance runs on them (the draw is
            # still made, so the stages of the rest are unchanged).
            if submission.planted in _CLEARANCE_PLANTS or submission.letter is not None:
                stage = Stage.EXTRACTED
            self.submission(submission, insureds[submission.insured_id], stage)
        self.db.flush()
        self.planted_loss_run()
        self.planted_letters()

    def planted_loss_run(self) -> None:
        """The loss run of the submission whose claim was planted for the playbook (depth
        contract section 8), stored as it was received, so a "look for" has the words to
        find on its page. Its values are the seeded ones already; nothing reads it again.
        No other seeded submission has its documents: the book is held as values."""
        source = next((s for s in self.dataset.submissions if s.planted_claim), None)
        if source is None:
            return
        rendered = next(
            (d for d in render_documents(self.dataset, source) if d.kind == "loss_run"), None
        )
        if rendered is None:
            return
        self._store(
            source, rendered, DocumentType.LOSS_RUN, "the seeded loss run of the planted claim"
        )

    def planted_letters(self) -> None:
        """The broker of record letters of generator 0.6.1 (whole-path 10.3, B1), each stored
        on its submission as it was received. Whether one is recorded is a person's step,
        clearance's seed step among them; nothing here records one."""
        for source in self.dataset.submissions:
            if source.letter is None:
                continue
            self._store(
                source,
                render_broker_of_record_letter(self.dataset, source),
                DocumentType.BROKER_OF_RECORD_LETTER,
                "a seeded broker of record letter",
                received_at=source.letter.received_at,
            )

    def _store(
        self,
        source: synth.Submission,
        rendered: RenderedDocument,
        type_: DocumentType,
        reason: str,
        *,
        received_at: datetime | None = None,
    ) -> None:
        """Store a rendered document on its submission; `received_at`, when given, is when
        it arrived, if later than the submission."""
        document = Document(
            id=uuid.uuid5(source.id, rendered.filename),
            organisation_id=self.org_id,
            submission_id=source.id,
            type=type_,
            classification={"by": "seed", "reason": reason},
            filename=rendered.filename[:300],
            content_type=rendered.content_type[:100],
            size_bytes=len(rendered.data),
            sha256=hashlib.sha256(rendered.data).hexdigest(),
        )
        if received_at is not None:
            document.created_at = received_at
        document.storage_key = (
            f"{self.org_id}/seed/{document.id}/{storage.safe_name(rendered.filename)}"
        )
        storage.get_store().put(document.storage_key, rendered.data, rendered.content_type)
        pages = text.extract_pages(rendered.filename, rendered.content_type, rendered.data)
        document.page_count = len(pages) or None
        self.db.add(document)
        self.db.flush()
        for number, page in enumerate(pages, start=1):
            self.db.add(
                DocumentPage(
                    organisation_id=self.org_id,
                    document_id=document.id,
                    page_number=number,
                    text=page.replace("\x00", ""),
                )
            )
        self.db.flush()

    def class_tables(self) -> None:
        """Our own class tables, one per line, for every state (exposure research section 5).
        Loaded by nobody: `loaded_by_user_id` stays empty for the seed."""
        by_line: dict[str, list[synth.ClassRow]] = {}
        for row in self.dataset.class_rows:
            by_line.setdefault(row.line, []).append(row)
        for line, rows in by_line.items():
            body = "\n".join(f"{r.code}|{r.description}|{r.measure}" for r in rows)
            table = ClassTable(
                organisation_id=self.org_id,
                line=line,
                name=f"Our own {line.replace('_', ' ')} classes",
                source=ClassTableSource.OWN,
                states=[],
                filename=f"{line}-classes.synthetic",
                sha256=hashlib.sha256(body.encode()).hexdigest(),
                row_count=len(rows),
                is_current=True,
            )
            self.db.add(table)
            self.db.flush()
            for r in rows:
                self.db.add(
                    ClassRow(
                        organisation_id=self.org_id,
                        table_id=table.id,
                        code=r.code,
                        description=r.description,
                        measure=r.measure,
                        group=r.group,
                        hazard_group=r.hazard_group,
                    )
                )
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

        # Nothing is reviewed or assigned yet: those are later stages' work.
        underwriter = None
        reviewed_at = None

        submission = Submission(
            id=source.id,
            organisation_id=self.org_id,
            reference=source.reference,
            insured_id=source.insured_id,
            broker_id=source.broker_id,
            producer_id=source.producer_id,
            office_id=source.office_id,
            retail_broker_id=source.retail_broker_id,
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
                **({"sic_code": insured.sic_code} if insured.sic_code else {}),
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
        coverage = source.requested_coverage.model_dump(mode="json", exclude_none=True)
        self.fact(
            submission.id,
            "submission",
            submission.id,
            {
                f"requested_coverage.{line}.{name}": value
                for line, block in coverage.items()
                for name, value in block.items()
            },
            reviewed_at,
        )
        groups: list[tuple[synth.VehicleGroup, VehicleGroup]] = []
        for group in source.vehicle_groups:
            vehicle_row = VehicleGroup(
                organisation_id=self.org_id, submission_id=submission.id, **group.model_dump()
            )
            self.db.add(vehicle_row)
            self.db.flush()
            groups.append((group, vehicle_row))
            self.fact(
                submission.id,
                "vehicle_group",
                vehicle_row.id,
                {k: v for k, v in group.model_dump().items() if v is not None},
                reviewed_at,
            )
        for vehicle in source.vehicles:
            # The group it belongs to, when exactly one fits (as the writer places it).
            fits = [
                row
                for group, row in groups
                if group.vehicle_type == vehicle.vehicle_type
                and (vehicle.truck_size is None or group.truck_size == vehicle.truck_size)
                and (vehicle.unit is None or group.unit == vehicle.unit)
            ]
            listed = Vehicle(
                organisation_id=self.org_id,
                submission_id=submission.id,
                vehicle_group_id=fits[0].id if len(fits) == 1 else None,
                vin=vehicle.vin,
                model_year=vehicle.model_year,
                model_year_from=ModelYearFrom.DOCUMENT,
                make=vehicle.make,
                model=vehicle.model,
            )
            self.db.add(listed)
            self.db.flush()
            self.fact(
                submission.id,
                "vehicle",
                listed.id,
                {
                    "vin": vehicle.vin,
                    "model_year": vehicle.model_year,
                    **{k: v for k, v in (("make", vehicle.make), ("model", vehicle.model)) if v},
                },
                reviewed_at,
            )
        for period in source.loss_periods:
            period_row = LossPeriod(
                organisation_id=self.org_id, submission_id=submission.id, **period.model_dump()
            )
            self.db.add(period_row)
            self.db.flush()
            self.fact(
                submission.id,
                "loss_period",
                period_row.id,
                period.model_dump(
                    include={"line", "period_start", "period_end", "carrier", "valuation_date"},
                    exclude_none=True,
                ),
                reviewed_at,
            )

        placed: list[tuple[synth.Location, uuid.UUID]] = []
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
            placed.append((loc, location.id))
            for b in loc.buildings:
                values = b.model_dump()
                building = Building(organisation_id=self.org_id, location_id=location.id, **values)
                self.db.add(building)
                self.db.flush()
                del values["number"], values["description"]
                values = {k: v for k, v in values.items() if v is not None}
                self.fact(submission.id, "building", building.id, values, reviewed_at)

        numbers = {loc.number: loc_id for loc, loc_id in placed}
        for exposure in source.exposures:
            values = exposure.model_dump(exclude={"location_number"})
            row = Exposure(
                organisation_id=self.org_id,
                submission_id=submission.id,
                location_id=numbers.get(exposure.location_number)
                if exposure.location_number
                else None,
                **values,
            )
            self.db.add(row)
            self.db.flush()
            self.fact(
                submission.id,
                "exposure",
                row.id,
                exposure.model_dump(exclude_none=True, exclude={"class_description"}),
                reviewed_at,
            )
        for year in source.exposure_periods:
            earlier = ExposurePeriod(
                organisation_id=self.org_id, submission_id=submission.id, **year.model_dump()
            )
            self.db.add(earlier)
            self.db.flush()
            self.fact(submission.id, "exposure_period", earlier.id, year.model_dump(), reviewed_at)
        for policy in source.underlying:
            policy_row = UnderlyingPolicy(
                organisation_id=self.org_id, submission_id=submission.id, **policy.model_dump()
            )
            self.db.add(policy_row)
            self.db.flush()
            self.fact(
                submission.id,
                "underlying_policy",
                policy_row.id,
                policy.model_dump(exclude_none=True),
                reviewed_at,
            )
        named_rows: dict[str, NamedInsured] = {}
        for named in source.named_insureds:
            named_row = NamedInsured(
                organisation_id=self.org_id,
                submission_id=submission.id,
                under_named_insured_id=named_rows[named.under].id
                if named.under in named_rows
                else None,
                **named.model_dump(exclude={"under"}),
            )
            self.db.add(named_row)
            self.db.flush()
            named_rows[named.name] = named_row
            self.fact(
                submission.id,
                "named_insured",
                named_row.id,
                named.model_dump(
                    include={"name", "relation", "operations", "state", "tax_id"},
                    exclude_none=True,
                ),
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
                loss.model_dump(include={"line", "date_of_loss", "paid", "reserved", "status"}),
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


def run(context: SeedContext) -> None:
    _Loader(context).load()
