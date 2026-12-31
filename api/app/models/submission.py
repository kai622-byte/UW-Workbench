"""The submission and what it describes: documents, exposures and losses."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from geoalchemy2 import Geography
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, deferred, mapped_column, relationship

from app.enums import (
    BusinessUse,
    ConstructionType,
    DocumentType,
    EmailKind,
    EmailLinkRole,
    EmailSource,
    EmailStatus,
    ExposureMeasure,
    ExposurePeriodKind,
    ExtractionSlot,
    Line,
    LossStatus,
    ModelYearFrom,
    NamedInsuredRelation,
    RadiusBand,
    RunStatus,
    Stage,
    TruckSize,
    UnderlyingLine,
    VehicleType,
    VehicleUnit,
    WaitingParty,
)
from app.models.base import Base, IdMixin, TenantMixin, TimestampMixin, text_enum
from app.models.market import AddressMixin, Broker, BrokerOffice, Insured, Producer
from app.models.org import User
from app.models.unattended import WaitingOn

_LINES = ", ".join(f"'{line.value}'" for line in Line)


class RemovalMixin:
    """A removal is a mark, not a deletion (depth contract DP12): the row stays, shown
    struck through, and leaves every total and every rule, as an excluded claim does."""

    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    removed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    removed_reason: Mapped[str | None] = mapped_column(Text)

    @property
    def removed(self) -> bool:
        return self.removed_at is not None


class Submission(Base, IdMixin, TenantMixin, TimestampMixin):
    __tablename__ = "submission"
    __table_args__ = (
        UniqueConstraint("organisation_id", "reference"),
        CheckConstraint(
            f"cardinality(lines) > 0 AND lines <@ ARRAY[{_LINES}]::varchar[]", name="lines_valid"
        ),
        Index("ix_submission_organisation_id_stage", "organisation_id", "stage"),
    )

    reference: Mapped[str] = mapped_column(String(30))
    insured_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("insured.id"), index=True)
    broker_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("broker.id"), index=True)
    producer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("producer.id"))
    # The broker's office (depth contract 4.1): read from the producer's, or entered.
    office_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("broker_office.id"))
    # The retailer behind a wholesaler's submission; empty when the broker is the retailer
    # (whole-path 10.3, B4).
    retail_broker_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("broker.id"))
    lines: Mapped[list[str]] = mapped_column(ARRAY(String(40)))
    effective_date: Mapped[date | None] = mapped_column(Date)
    expiration_date: Mapped[date | None] = mapped_column(Date)
    stage: Mapped[Stage] = mapped_column(text_enum(Stage, "stage"), default=Stage.RECEIVED)
    stage_entered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    assigned_underwriter_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id"), index=True
    )
    prior_carrier: Mapped[str | None] = mapped_column(String(200))
    # The email that started it: message_id, sender, recipient, subject, body, received_at.
    originating_email: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # Limits and deductibles the broker asked for, by line.
    requested_coverage: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    # What the checks across its documents found for a person to look at:
    # a list of {code, message, fields}. Rewritten each time intake works the submission.
    # This is what was found, not what still holds: whoever shows or counts the notes
    # asks `app/intake/notes.py` (`of`, `counted`), never this column.
    attention: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default="[]"
    )
    # Rises by one with every change to the submission or its records (depth contract
    # DP18), in `app.activity.record`. An action sends the version its screen was drawn
    # from and is refused when it has moved (`app.workflow.ensure_allowed`).
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    # Handed off ready for rating (DP1), and ended: set by `move_stage`, never by hand.
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_renewal: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    renewal_of_submission_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("submission.id"))
    # Current values of the fields the configuration owner added, by key (with a fact
    # beside each). Fields on a line are kept under the line: {"excess": {"key": ...}}.
    custom_values: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    # Clearance, whole-path 10.3, B2: when the clearance lapses (empty when not cleared),
    # and an escalation and a revocation, each with who and why.
    cleared_until: Mapped[date | None] = mapped_column(Date)
    clearance_escalated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    clearance_escalated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id")
    )
    clearance_escalation_reason: Mapped[str | None] = mapped_column(Text)
    clearance_revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    clearance_revoked_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id")
    )
    clearance_revocation_reason: Mapped[str | None] = mapped_column(Text)
    # Lines a person dropped (depth contract DP10): [{line, reason, user_id, at}]. A
    # dropped line stays on the file and leaves the tier, the score, the missing list and
    # the hand-off.
    dropped_lines: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default="[]"
    )
    # A demonstration case that names a real business (depth contract A20): set by intake
    # from the header the real-business cases' renderer writes, when it opens the
    # submission from an email a person uploaded, and by nothing else. A sender writes
    # the header, so it marks a demonstration, never anything to trust. No route takes it.
    simulated: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    insured: Mapped[Insured] = relationship(lazy="joined")
    broker: Mapped[Broker] = relationship(lazy="joined", foreign_keys=[broker_id])
    retail_broker: Mapped[Broker | None] = relationship(foreign_keys=[retail_broker_id])
    office: Mapped[BrokerOffice | None] = relationship()
    producer: Mapped[Producer | None] = relationship(lazy="joined")
    assigned_underwriter: Mapped[User | None] = relationship(
        lazy="joined", foreign_keys=[assigned_underwriter_id]
    )
    locations: Mapped[list[Location]] = relationship(
        back_populates="submission", order_by="Location.number"
    )
    exposures: Mapped[list[Exposure]] = relationship(
        order_by="Exposure.line, Exposure.class_code, Exposure.state, Exposure.measure"
    )
    exposure_periods: Mapped[list[ExposurePeriod]] = relationship(
        order_by="ExposurePeriod.line, ExposurePeriod.measure, ExposurePeriod.period_start"
    )
    vehicles: Mapped[list[Vehicle]] = relationship(order_by="Vehicle.vin")
    underlying_policies: Mapped[list[UnderlyingPolicy]] = relationship(
        order_by="UnderlyingPolicy.line, UnderlyingPolicy.period_start"
    )
    named_insureds: Mapped[list[NamedInsured]] = relationship(
        order_by="NamedInsured.created_at, NamedInsured.name"
    )
    losses: Mapped[list[Loss]] = relationship(order_by="Loss.date_of_loss.desc()")
    vehicle_groups: Mapped[list[VehicleGroup]] = relationship(
        order_by="VehicleGroup.vehicle_type, VehicleGroup.truck_size"
    )
    loss_periods: Mapped[list[LossPeriod]] = relationship(
        order_by="LossPeriod.line, LossPeriod.period_start"
    )
    documents: Mapped[list[Document]] = relationship(
        order_by="Document.created_at, Document.filename"
    )
    # Who the file waits on now, if anyone (`app.waiting`): the one row not yet ended.
    waiting: Mapped[WaitingOn | None] = relationship(
        primaryjoin="and_(WaitingOn.submission_id == Submission.id, WaitingOn.ended_at.is_(None))",
        lazy="selectin",
        viewonly=True,
        uselist=False,
    )

    @property
    def dropped(self) -> set[str]:
        """The lines a person dropped (DP10)."""
        return {item["line"] for item in self.dropped_lines or []}

    @property
    def waiting_on_broker_since(self) -> datetime | None:
        """When the file started waiting on the broker, if it does."""
        waiting = self.waiting
        return waiting.since if waiting and waiting.party == WaitingParty.BROKER else None

    @property
    def waiting_reason(self) -> str | None:
        waiting = self.waiting
        return waiting.thing if waiting and waiting.party == WaitingParty.BROKER else None


class InboundEmail(Base, IdMixin, TenantMixin, TimestampMixin):
    """An email as it arrived. The .eml is kept unchanged in object storage."""

    __tablename__ = "inbound_email"
    retention_hold: Mapped[bool] = mapped_column(Boolean, server_default="false", default=False)
    __table_args__ = (UniqueConstraint("organisation_id", "sha256"),)

    source: Mapped[EmailSource] = mapped_column(text_enum(EmailSource, "email_source"))
    message_id: Mapped[str | None] = mapped_column(String(500), index=True)
    in_reply_to: Mapped[str | None] = mapped_column(String(500))
    references: Mapped[list[str]] = mapped_column(JSONB, default=list)
    sender: Mapped[str] = mapped_column(String(320))
    sender_name: Mapped[str | None] = mapped_column(String(200))
    # Who forwarded it to the mailbox, when it was forwarded; sender is then the original's.
    forwarded_by: Mapped[str | None] = mapped_column(String(320))
    recipient: Mapped[str | None] = mapped_column(String(320))
    subject: Mapped[str] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    storage_key: Mapped[str] = mapped_column(String(500))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    uploaded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    uploaded_by: Mapped[User | None] = relationship()

    status: Mapped[EmailStatus] = mapped_column(
        text_enum(EmailStatus, "email_status"), default=EmailStatus.RECEIVED
    )
    kind: Mapped[EmailKind] = mapped_column(
        text_enum(EmailKind, "email_kind"), default=EmailKind.UNKNOWN
    )
    # How the kind was decided: by a reply header, the model's reading, or a person.
    reading: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # Why it is in the intake queue: a list of {code, message}.
    attention: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default="[]"
    )

    documents: Mapped[list[Document]] = relationship(
        order_by="Document.created_at, Document.filename", back_populates="inbound_email"
    )
    links: Mapped[list[EmailSubmission]] = relationship(back_populates="inbound_email")


class MailboxStatus(Base, IdMixin, TenantMixin, TimestampMixin):
    """The last check of a mailbox that intake watches, so people can see it is working."""

    __tablename__ = "mailbox_status"
    __table_args__ = (UniqueConstraint("organisation_id", "address"),)

    address: Mapped[str] = mapped_column(String(320))
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Emails taken in on that check, and the last time any were.
    taken: Mapped[int] = mapped_column(Integer, default=0)
    last_taken_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Why the check failed, or None when it worked.
    error: Mapped[str | None] = mapped_column(Text)


class EmailSubmission(Base, IdMixin, TenantMixin):
    """Which submissions an email started or followed up. One email can carry several."""

    __tablename__ = "email_submission"
    __table_args__ = (UniqueConstraint("inbound_email_id", "submission_id"),)

    inbound_email_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("inbound_email.id", ondelete="CASCADE"), index=True
    )
    submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("submission.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[EmailLinkRole] = mapped_column(text_enum(EmailLinkRole, "email_link_role"))

    inbound_email: Mapped[InboundEmail] = relationship(back_populates="links")
    submission: Mapped[Submission] = relationship()


class Document(Base, IdMixin, TenantMixin, TimestampMixin):
    """An original file, kept unchanged in object storage."""

    __tablename__ = "document"

    # Empty until intake has decided which submission the document belongs to.
    submission_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("submission.id", ondelete="CASCADE"), index=True
    )
    inbound_email_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("inbound_email.id", ondelete="SET NULL"), index=True
    )
    # For a file an outside delivery carried.
    delivery_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ingestion_delivery.id", ondelete="SET NULL"), index=True
    )
    # How the type was decided: {by: "model" | "user", confidence, reason, model, ...}.
    classification: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    type: Mapped[DocumentType] = mapped_column(
        text_enum(DocumentType, "document_type"), default=DocumentType.UNKNOWN
    )
    # The model's own answer, kept when a person sets the type (depth contract DP20);
    # empty for a document the model never classified (one an outside product delivered).
    classified_as: Mapped[DocumentType | None] = mapped_column(
        text_enum(DocumentType, "document_classified_as")
    )
    # Who set the type, when a person did.
    type_set_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    filename: Mapped[str] = mapped_column(String(300))
    content_type: Mapped[str] = mapped_column(String(100))
    storage_key: Mapped[str] = mapped_column(String(500))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    page_count: Mapped[int | None] = mapped_column(Integer)

    pages: Mapped[list[DocumentPage]] = relationship(order_by="DocumentPage.page_number")
    inbound_email: Mapped[InboundEmail | None] = relationship(back_populates="documents")
    runs: Mapped[list[ExtractionRun]] = relationship(
        order_by="ExtractionRun.started_at", back_populates="document"
    )


class ExtractionRun(Base, IdMixin, TenantMixin):
    """One call to an extraction provider for one document, with what it returned."""

    __tablename__ = "extraction_run"

    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("document.id", ondelete="CASCADE"), index=True
    )
    submission_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("submission.id", ondelete="CASCADE"), index=True
    )
    slot: Mapped[ExtractionSlot] = mapped_column(text_enum(ExtractionSlot, "extraction_slot"))
    # The name the provider is registered under, and the version it reported.
    provider: Mapped[str] = mapped_column(String(100))
    provider_version: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[RunStatus] = mapped_column(text_enum(RunStatus, "run_status"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # The provider's output exactly as received, before any check.
    raw_output: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)
    # What the checks found: a list of {code, severity, message, fields}.
    findings: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    value_count: Mapped[int] = mapped_column(Integer, default=0)
    # Average confidence of the values read, and how many fell below 70%
    # (app.extraction.confidence). None when no values were read.
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))
    low_confidence_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    document: Mapped[Document] = relationship(back_populates="runs")


class DocumentPage(Base, IdMixin, TenantMixin):
    """Page text, so a quoted piece of evidence can be checked against its page."""

    __tablename__ = "document_page"
    __table_args__ = (UniqueConstraint("document_id", "page_number"),)

    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("document.id", ondelete="CASCADE"), index=True
    )
    page_number: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)


class Location(Base, IdMixin, TenantMixin, TimestampMixin, AddressMixin, RemovalMixin):
    __tablename__ = "location"
    __table_args__ = (
        UniqueConstraint("submission_id", "number"),
        Index("ix_location_geog", "geog", postgresql_using="gist"),
    )

    submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("submission.id", ondelete="CASCADE"), index=True
    )
    number: Mapped[int] = mapped_column(Integer)
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    # PostGIS point derived from latitude and longitude, for accumulation queries (M6).
    geog: Mapped[Any] = deferred(
        mapped_column(
            Geography("POINT", srid=4326, spatial_index=False),
            Computed(
                "ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)::geography", persisted=True
            ),
        )
    )

    submission: Mapped[Submission] = relationship(back_populates="locations")
    buildings: Mapped[list[Building]] = relationship(
        back_populates="location", order_by="Building.number", lazy="selectin"
    )


class Building(Base, IdMixin, TenantMixin, TimestampMixin, RemovalMixin):
    __tablename__ = "building"
    __table_args__ = (
        UniqueConstraint("location_id", "number"),
        CheckConstraint("protection_class BETWEEN 1 AND 10", name="protection_class_range"),
    )

    location_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("location.id", ondelete="CASCADE"), index=True
    )
    number: Mapped[int] = mapped_column(Integer)
    description: Mapped[str | None] = mapped_column(String(200))
    construction_type: Mapped[ConstructionType | None] = mapped_column(
        text_enum(ConstructionType, "construction_type")
    )
    occupancy: Mapped[str | None] = mapped_column(String(200))
    year_built: Mapped[int | None] = mapped_column(Integer)
    stories: Mapped[int | None] = mapped_column(Integer)
    square_feet: Mapped[int | None] = mapped_column(Integer)
    protection_class: Mapped[int | None] = mapped_column(Integer)
    sprinklered: Mapped[bool | None] = mapped_column(Boolean)
    building_value: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    contents_value: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    business_income_value: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    # The year the roof was laid or last replaced (exposure research 6.1). Its age is
    # worked out against the effective date, never stored.
    roof_year: Mapped[int | None] = mapped_column(Integer)

    location: Mapped[Location] = relationship(back_populates="buildings")

    @property
    def total_insured_value(self) -> Decimal | None:
        """Known only when all three values are given (contract decision P31); a value
        that was not given is unknown, never zero."""
        parts = (self.building_value, self.contents_value, self.business_income_value)
        if any(part is None for part in parts):
            return None
        return sum((part for part in parts if part is not None), Decimal(0))

    @property
    def known_insured_value(self) -> Decimal:
        """The sum of the values that were given: shown as "at least" when one is missing."""
        parts = (self.building_value, self.contents_value, self.business_income_value)
        return sum((part for part in parts if part is not None), Decimal(0))


class Exposure(Base, IdMixin, TenantMixin, TimestampMixin, RemovalMixin):
    """One measure of one line for the term asked for (exposure research 6.2): a class's
    sales, a class and state's payroll, the line's drivers. Was `liability_exposure`.

    `line` is the line the measure describes, which need not be a line asked of us (the
    general liability under an excess). An amount not given is empty: unknown, never zero.
    At most one row per line, class, state, premises and measure."""

    __tablename__ = "exposure"
    __table_args__ = (
        UniqueConstraint(
            "submission_id",
            "line",
            "class_code",
            "state",
            "location_id",
            "measure",
            name="uq_exposure_one_row",
            postgresql_nulls_not_distinct=True,
        ),
    )

    submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("submission.id", ondelete="CASCADE"), index=True
    )
    line: Mapped[Line] = mapped_column(text_enum(Line, "line"))
    class_code: Mapped[str | None] = mapped_column(String(20))
    class_description: Mapped[str | None] = mapped_column(String(300))
    state: Mapped[str | None] = mapped_column(String(2))
    location_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("location.id", ondelete="SET NULL")
    )
    measure: Mapped[ExposureMeasure] = mapped_column(text_enum(ExposureMeasure, "exposure_measure"))
    # What is counted, for the measure `each`.
    unit_label: Mapped[str | None] = mapped_column(String(100))
    amount: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))


class ExposurePeriod(Base, IdMixin, TenantMixin, TimestampMixin, RemovalMixin):
    """One measure of one line in an earlier policy year, as a total for the line
    (exposure research 6.2). A row exists only where a figure was given."""

    __tablename__ = "exposure_period"
    __table_args__ = (UniqueConstraint("submission_id", "line", "measure", "period_start"),)

    submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("submission.id", ondelete="CASCADE"), index=True
    )
    line: Mapped[Line] = mapped_column(text_enum(Line, "line"))
    measure: Mapped[ExposureMeasure] = mapped_column(text_enum(ExposureMeasure, "exposure_measure"))
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Numeric(16, 2))
    kind: Mapped[ExposurePeriodKind] = mapped_column(
        text_enum(ExposurePeriodKind, "exposure_period_kind"),
        default=ExposurePeriodKind.NOT_STATED,
    )


class Vehicle(Base, IdMixin, TenantMixin, TimestampMixin, RemovalMixin):
    """One vehicle on the list a submission supplies (exposure research 6.2): its
    identification number, model year, make and model, nothing else. Its age is worked out
    against the effective date, never stored. A group's count stays what the submission
    states."""

    __tablename__ = "vehicle"
    __table_args__ = (UniqueConstraint("submission_id", "vin"),)

    submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("submission.id", ondelete="CASCADE"), index=True
    )
    vehicle_group_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("vehicle_group.id", ondelete="SET NULL")
    )
    vin: Mapped[str] = mapped_column(String(17))
    model_year: Mapped[int | None] = mapped_column(Integer)
    # As the schedule prints them or a person types them (depth contract 14, V1).
    make: Mapped[str | None] = mapped_column(String(100))
    model: Mapped[str | None] = mapped_column(String(100))
    model_year_from: Mapped[ModelYearFrom | None] = mapped_column(
        text_enum(ModelYearFrom, "model_year_from")
    )


class UnderlyingPolicy(Base, IdMixin, TenantMixin, TimestampMixin, RemovalMixin):
    """One policy under the excess asked for (exposure research 6.2). `premium` is that
    policy's premium exactly as the submission reports it, with its fact and source:
    shown, and never calculated with, tested by a rule or read by a score."""

    __tablename__ = "underlying_policy"

    submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("submission.id", ondelete="CASCADE"), index=True
    )
    line: Mapped[UnderlyingLine] = mapped_column(text_enum(UnderlyingLine, "underlying_line"))
    # For `other`, and for a lower excess layer what it sits on.
    description: Mapped[str | None] = mapped_column(String(300))
    carrier: Mapped[str | None] = mapped_column(String(200))
    period_start: Mapped[date | None] = mapped_column(Date)
    period_end: Mapped[date | None] = mapped_column(Date)
    limit_each: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    limit_aggregate: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    premium: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))


class NamedInsured(Base, IdMixin, TenantMixin, TimestampMixin, RemovalMixin):
    """An organisation the submission asks to cover (depth contract 4.2). Exactly one
    `first_named`, which is the insured."""

    __tablename__ = "named_insured"
    __table_args__ = (
        Index(
            "uq_named_insured_one_first",
            "submission_id",
            unique=True,
            postgresql_where=text("relation = 'first_named' AND removed_at IS NULL"),
        ),
    )

    submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("submission.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(300))
    relation: Mapped[NamedInsuredRelation] = mapped_column(
        text_enum(NamedInsuredRelation, "named_insured_relation")
    )
    relation_note: Mapped[str | None] = mapped_column(Text)
    operations: Mapped[str | None] = mapped_column(Text)
    state: Mapped[str | None] = mapped_column(String(2))
    tax_id: Mapped[str | None] = mapped_column(String(20))
    under_named_insured_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("named_insured.id", ondelete="SET NULL")
    )


class Loss(Base, IdMixin, TenantMixin, TimestampMixin):
    __tablename__ = "loss"

    submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("submission.id", ondelete="CASCADE"), index=True
    )
    # One row per claim. Line, policy year and status are empty when a loss run does not
    # give them; the checks then send the claim to a person.
    line: Mapped[Line | None] = mapped_column(text_enum(Line, "line"))
    policy_year: Mapped[int | None] = mapped_column(Integer)
    policy_period_start: Mapped[date | None] = mapped_column(Date)
    policy_period_end: Mapped[date | None] = mapped_column(Date)
    carrier: Mapped[str | None] = mapped_column(String(200))
    claim_number: Mapped[str | None] = mapped_column(String(60))
    date_of_loss: Mapped[date | None] = mapped_column(Date)
    date_reported: Mapped[date | None] = mapped_column(Date)
    description: Mapped[str | None] = mapped_column(String(500))
    # Missing when the loss run did not give them: never zero (AGENTS.md).
    paid: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    reserved: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    status: Mapped[LossStatus | None] = mapped_column(text_enum(LossStatus, "loss_status"))
    # The date the carrier's figures were valued at.
    valuation_date: Mapped[date | None] = mapped_column(Date)
    # A claim a person took out of the loss history: still shown, left out of totals.
    excluded: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    excluded_reason: Mapped[str | None] = mapped_column(Text)
    excluded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    excluded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @property
    def incurred(self) -> Decimal | None:
        """Paid plus reserved; unknown if either is missing."""
        if self.paid is None or self.reserved is None:
            return None
        return self.paid + self.reserved


class LossPeriod(Base, IdMixin, TenantMixin, TimestampMixin):
    """A policy period a loss run covers, with or without claims (contract 4.2)."""

    __tablename__ = "loss_period"
    __table_args__ = (UniqueConstraint("submission_id", "line", "period_start"),)

    submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("submission.id", ondelete="CASCADE"), index=True
    )
    line: Mapped[Line] = mapped_column(text_enum(Line, "line"))
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    carrier: Mapped[str | None] = mapped_column(String(200))
    # The date the loss run values its claims at; empty, and the developed view says so.
    valuation_date: Mapped[date | None] = mapped_column(Date)


class VehicleGroup(Base, IdMixin, TenantMixin, TimestampMixin, RemovalMixin):
    """One kind of vehicle on a commercial auto submission, with a count. Labels only."""

    __tablename__ = "vehicle_group"
    __table_args__ = (
        CheckConstraint("count > 0", name="count_positive"),
        CheckConstraint(
            "truck_size IS NULL OR vehicle_type = 'trucks_tractors_trailers'",
            name="truck_size_only_for_trucks",
        ),
    )

    submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("submission.id", ondelete="CASCADE"), index=True
    )
    vehicle_type: Mapped[VehicleType] = mapped_column(text_enum(VehicleType, "vehicle_type"))
    truck_size: Mapped[TruckSize | None] = mapped_column(text_enum(TruckSize, "truck_size"))
    radius: Mapped[RadiusBand | None] = mapped_column(text_enum(RadiusBand, "radius_band"))
    count: Mapped[int] = mapped_column(Integer)
    # Exposure research 6.1: the first two for trucks, tractors and trailers only. All
    # four may be empty. Labels only: no bureau codes, weights or distances.
    unit: Mapped[VehicleUnit | None] = mapped_column(text_enum(VehicleUnit, "vehicle_unit"))
    business_use: Mapped[BusinessUse | None] = mapped_column(text_enum(BusinessUse, "business_use"))
    garaging_state: Mapped[str | None] = mapped_column(String(2))
    # The group's vehicles at cost new or stated amount, as given.
    total_value: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
