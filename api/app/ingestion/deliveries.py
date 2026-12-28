"""Taking a delivery in, and landing it as a submission (plan section 9a).

A delivery is stored unchanged before anything else happens. It then lands through the
same checks (`app.intake.checks`) and the same writer (`app.intake.apply`) as the
built-in reader's values: one pass per document the delivery cites, and one for the
values it sent without evidence, which are marked unevidenced. A failed check is a
finding on the delivery and a flag on the fact; no value is dropped or changed. A
delivery that cannot be placed (an unknown broker) waits for a person with the reason,
as an email does. A landed submission enters "extracted" through `move_stage`, so
clearance and triage follow as for any other.

Safe to run again: a delivery that has its submission is not landed twice, and a repeat
of the sender's own reference is answered with the first result.
"""

from __future__ import annotations

import base64
import binascii
import dataclasses
import hashlib
import logging
import uuid
from collections import Counter
from datetime import UTC, datetime
from typing import Any

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy import text as sql
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import activity, clock, facts, storage
from app.enums import (
    ActorType,
    DeliveryStatus,
    DocumentType,
    FactSource,
    Line,
    Stage,
)
from app.extraction import fields
from app.extraction.interface import ExtractedValue, ExtractionResult, PageText, StoredDocument
from app.intake import apply, checks, text
from app.intake.checks import CROSS_DOCUMENT_PREFIX, CheckedValue, DocumentValues, Finding
from app.intake.pipeline import next_reference
from app.models import (
    Broker,
    Document,
    DocumentPage,
    Fact,
    IngestionDelivery,
    IngestionSender,
    Insured,
    Producer,
    Submission,
    User,
)
from app.schemas import DeliveryIn, DeliveryValueIn
from app.workflow import moves

log = logging.getLogger(__name__)

ACTOR = "ingestion"
MAX_DELIVERY_BYTES = 40 * 1024 * 1024

# Attention codes this stage raises on a submission; listed in `decisions.KEPT_ATTENTION`
# so the intake's own checks, if they run again, keep them.
UNREADABLE = "delivery_unreadable"

# Which kind of document a delivered file is, from the fields its values cite.
_KIND_OF_PREFIX = {
    "claims": DocumentType.LOSS_RUN,
    "loss_run": DocumentType.LOSS_RUN,
    "loss_periods": DocumentType.LOSS_RUN,
    "sov": DocumentType.STATEMENT_OF_VALUES,
    "buildings": DocumentType.STATEMENT_OF_VALUES,
    "named_insureds": DocumentType.NAMED_INSURED_SCHEDULE,
    "vehicle_list": DocumentType.VEHICLE_SCHEDULE,
}


class NotADelivery(ValueError):
    """The request body is not a delivery in the published shape."""


# The longest product version the delivery's record holds (`ingestion_delivery`).
MAX_VERSION = 100


def parse(raw: bytes) -> DeliveryIn:
    try:
        payload = DeliveryIn.model_validate_json(raw)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in error['loc']) or 'body'}: {error['msg']}"
            for error in exc.errors()[:10]
        )
        raise NotADelivery(f"Not a delivery in the published shape: {problems}") from exc
    if payload.product_version is not None and len(payload.product_version) > MAX_VERSION:
        raise NotADelivery(
            f"Not a delivery in the published shape: product_version is longer than "
            f"{MAX_VERSION} characters"
        )
    return payload


class WrongProduct(ValueError):
    """The delivery names a product other than the one its sender's key was issued for."""


def _finding(code: str, severity: str, message: str, paths: list[str] | None = None) -> Finding:
    return Finding(code, severity, message, paths or [])  # type: ignore[arg-type]


# -- taking it in ---------------------------------------------------------------------


def receive(db: Session, sender: IngestionSender, raw: bytes) -> tuple[IngestionDelivery, bool]:
    """Store a delivery unchanged and land it. Returns the delivery and whether it is new;
    a repeat of the sender's `external_id` returns the first one, not taken in again.
    Raises NotADelivery, storing nothing, for a body that is not in the published shape."""
    payload = parse(raw)
    if payload.product.strip().casefold() != sender.product.strip().casefold():
        # Every value is recorded as delivered by `product`: a key speaks for one product.
        raise WrongProduct(
            f"This key was issued for {sender.product}; the delivery says {payload.product}"
        )
    existing = _existing(db, sender, payload.external_id)
    if existing is not None:
        return existing, False

    now = datetime.now(UTC)
    delivery = IngestionDelivery(
        id=uuid.uuid4(),
        organisation_id=sender.organisation_id,
        sender_id=sender.id,
        external_id=payload.external_id,
        product=payload.product,
        product_version=payload.product_version,
        received_at=now,
        sha256=hashlib.sha256(raw).hexdigest(),
        status=DeliveryStatus.RECEIVED,
        findings=[],
        value_count=0,
    )
    delivery.storage_key = f"{sender.organisation_id}/deliveries/{delivery.id}/delivery.json"
    try:
        with db.begin_nested():
            db.add(delivery)
            db.flush()
    except IntegrityError:
        # The same reference arrived twice at once: the other request took it in.
        found = _existing(db, sender, payload.external_id)
        if found is None:
            raise
        return found, False
    # Kept exactly as received, before anything reads it.
    storage.get_store().put(delivery.storage_key, raw, "application/json")
    sender.last_delivery_at = now
    activity.record(
        db,
        organisation_id=sender.organisation_id,
        action="delivery.received",
        subject_type="ingestion_delivery",
        subject_id=delivery.id,
        summary=f"Delivery {payload.external_id} from {sender.name} ({_product(delivery)}) "
        f"stored with {len(payload.documents)} document(s) and {len(payload.values)} value(s)",
        actor_type=ActorType.SYSTEM,
        actor_label=ACTOR,
        details={"sender_id": str(sender.id), "sha256": delivery.sha256},
    )
    land(db, delivery, payload)
    return delivery, True


def _existing(db: Session, sender: IngestionSender, external_id: str) -> IngestionDelivery | None:
    return db.scalar(
        select(IngestionDelivery).where(
            IngestionDelivery.sender_id == sender.id,
            IngestionDelivery.external_id == external_id,
        )
    )


def _product(delivery: IngestionDelivery) -> str:
    version = f" {delivery.product_version}" if delivery.product_version else ""
    return f"{delivery.product}{version}"


# -- landing it -----------------------------------------------------------------------


def land(
    db: Session,
    delivery: IngestionDelivery,
    payload: DeliveryIn | None = None,
    *,
    broker: Broker | None = None,
) -> None:
    """Land a stored delivery as a submission, as far as it will go. Does nothing to one
    that already has its submission. Whatever goes wrong is kept on the delivery as a
    failure, for a person to take in again; nothing half-written is left behind."""
    # One organisation's submissions are opened one at a time, emails and deliveries alike,
    # so two cannot take the same reference (the lock `app.intake.jobs` takes); and the
    # delivery's row is locked, so two people taking it in at once land it once.
    db.execute(
        sql("SELECT pg_advisory_xact_lock(hashtext(:key))"),
        {"key": f"intake:{delivery.organisation_id}"},
    )
    db.refresh(delivery, with_for_update=True)
    if delivery.submission_id is not None:
        return
    if payload is None:
        payload = parse(
            storage.verified(storage.get_store(), delivery.storage_key, delivery.sha256)
        )
    try:
        with db.begin_nested():
            _land(db, delivery, payload, broker)
    except Exception as exc:  # whatever went wrong is the delivery's failure, not a 500
        log.exception("landing delivery %s failed", delivery.external_id)
        delivery.status = DeliveryStatus.FAILED
        delivery.error = f"Landing the delivery failed: {type(exc).__name__}: {exc}"
        delivery.submission_id = None
        db.flush()
        _log_outcome(db, delivery, "delivery.failed", delivery.error)


def _log_outcome(db: Session, delivery: IngestionDelivery, action: str, why: str) -> None:
    """A delivery that did not land: logged, so a later retry does not erase the record."""
    activity.record(
        db,
        organisation_id=delivery.organisation_id,
        action=action,
        subject_type="ingestion_delivery",
        subject_id=delivery.id,
        summary=f"Delivery {delivery.external_id}: {why}",
        actor_type=ActorType.SYSTEM,
        actor_label=ACTOR,
        details={"findings": [f.get("code") for f in delivery.findings]},
    )


def _match_broker(
    db: Session, organisation_id: uuid.UUID, email: str
) -> tuple[Broker | None, Producer | None]:
    """The broker's contact, by the producer's address or else the broker's domain. When
    the address or domain fits more than one broker, none: a person chooses."""
    address = email.strip().lower()
    producers = db.scalars(
        select(Producer).where(
            Producer.organisation_id == organisation_id, func.lower(Producer.email) == address
        )
    ).all()
    if len({p.broker_id for p in producers}) == 1:
        return producers[0].broker, producers[0] if len(producers) == 1 else None
    if producers:
        return None, None
    domain = address.rpartition("@")[2]
    brokers = db.scalars(
        select(Broker).where(
            Broker.organisation_id == organisation_id, func.lower(Broker.email_domain) == domain
        )
    ).all()
    return (brokers[0], None) if len(brokers) == 1 else (None, None)


def _value(payload: DeliveryIn, path: str) -> Any:
    return next((v.value for v in payload.values if v.path == path), None)


def _lines(payload: DeliveryIn) -> list[str]:
    """The lines the delivery's values speak of, when it does not list them."""
    found: set[str] = set()
    for item in payload.values:
        if item.path.startswith("coverage."):
            found.add(item.path.split(".")[1])
        elif item.path.startswith(("vehicles[", "vehicle_list[")):
            found.add(Line.COMMERCIAL_AUTO.value)
        elif item.path.startswith("underlying["):
            found.add(Line.EXCESS.value)
        # An exposure's line is not a line asked for: the general liability under an excess
        # is measured, not requested (exposure research 6.2).
        elif item.path.startswith("buildings["):
            found.add(Line.PROPERTY.value)
    return [line.value for line in Line if line.value in found]


def _land(
    db: Session, delivery: IngestionDelivery, payload: DeliveryIn, chosen: Broker | None
) -> None:
    organisation_id = delivery.organisation_id
    findings: list[dict[str, Any]] = []

    # 1. Whose submission: the broker, by the contact the delivery names.
    broker, producer = (
        (chosen, None)
        if chosen is not None
        else _match_broker(db, organisation_id, payload.broker.email)
    )
    if broker is None or broker.organisation_id != organisation_id:
        delivery.status = DeliveryStatus.RECEIVED
        delivery.findings = [
            _finding(
                "unknown_broker",
                "error",
                f"{payload.broker.name} <{payload.broker.email}> is not a known broker contact, "
                "or fits more than one broker",
            ).as_dict()
        ]
        delivery.error = (
            f"Attention needed: {payload.broker.email} is not a known broker contact, "
            "or fits more than one broker. Choose the broker to take the delivery in."
        )
        db.flush()
        _log_outcome(db, delivery, "delivery.waiting", "needs attention: choose the broker")
        return

    # 2. The insured: without a name there is nothing to open a submission for.
    # Read as text, whatever its length: a name longer than the column still opens the
    # submission (cut to fit there), and the checks say its fact could not be held.
    name_spec = dataclasses.replace(fields.INSURED.field("legal_name"), max_length=None)  # type: ignore[type-var]
    try:
        raw_name = _value(payload, "insured.legal_name")
        name = str(fields.coerce(name_spec, raw_name)).strip() if raw_name is not None else ""  # type: ignore[arg-type]
    except ValueError:
        name = ""
    if not name:
        delivery.status = DeliveryStatus.REJECTED
        delivery.findings = [
            _finding(
                "no_insured",
                "error",
                "The delivery gives no readable insured name (insured.legal_name), so no "
                "submission can be opened from it",
                ["insured.legal_name"],
            ).as_dict()
        ]
        delivery.error = (
            "Rejected: no insured name. The sender should deliver it again, with the "
            "insured's name, under a new reference."
        )
        db.flush()
        _log_outcome(db, delivery, "delivery.rejected", "rejected, as it names no insured")
        return

    submission = _open_submission(db, delivery, payload, broker, producer, name)

    # 3. The documents it carries, stored as originals.
    documents = _store_documents(db, delivery, submission, payload, findings)

    # 4. Its values, through the same checks and writer as a document's reading.
    groups = _group(payload, documents, findings)
    resolve_custom = lambda path: facts.custom_spec(db, organisation_id, path)  # noqa: E731
    count = 0
    read: list[DocumentValues] = []
    for document, items in groups:
        stored = _stored(document) if document is not None else None
        result = ExtractionResult(
            provider=delivery.product,
            version=delivery.product_version or "",
            values=[
                ExtractedValue(
                    field=item.path,
                    value=item.value,
                    page=item.evidence.page if item.evidence else None,
                    cell=item.evidence.cell if item.evidence else None,
                    quote=item.evidence.quote if item.evidence else None,
                )
                for item in items
            ],
        )
        values, found = checks.check_result(stored, None, result, resolve_custom)
        # A group that came to nothing is said by its own findings; "no values" adds nothing.
        found = [f for f in found if f.code != "no_values"]
        if values:
            written = apply.apply(
                db,
                submission,
                apply.Source.delivered(delivery, document.document if document else None),
                values,
            )
            found.extend(written.findings)
            count += len(values)
        where = document.filename if document is not None else None
        findings.extend({**f.as_dict(), "document": where} for f in found)
        if document is not None and values:
            document.type = _kind(values)
            read.append(
                DocumentValues(
                    document.id,
                    document.filename,
                    document.type,
                    {v.path.text: v.value for v in values},
                )
            )

    # 5. Do the documents agree with one another? As for an email's documents.
    across = checks.cross_document(read)
    findings.extend({**f.as_dict(), "document": None} for f in across)
    _flag_across(db, submission, across)

    # 6. What a person must look at: values that could not be read or stored, and
    # documents that disagree.
    unreadable = [
        f
        for f in findings
        if f["code"] in ("invalid_value", "document_unreadable") or f["code"] in _SKIPPED
    ]
    attention = list(submission.attention)
    for f in unreadable:
        attention.append(
            {
                "code": UNREADABLE,
                "severity": "error",
                "message": f"{_product(delivery)} delivered something that was not stored: "
                f"{f['message']}",
                "fields": f.get("fields", []),
            }
        )
    attention.extend(f.as_dict() for f in across)
    submission.attention = attention

    delivery.findings = findings
    delivery.value_count = count
    delivery.status = DeliveryStatus.PROCESSED
    delivery.error = None
    delivery.submission_id = submission.id
    db.flush()

    moves.move_stage(db, submission, Stage.EXTRACTED, actor_label=ACTOR)
    problems = sum(1 for f in findings if f["severity"] == "error")
    activity.record(
        db,
        organisation_id=organisation_id,
        action="delivery.processed",
        subject_type="ingestion_delivery",
        subject_id=delivery.id,
        submission_id=submission.id,
        summary=f"Delivery {delivery.external_id} landed as {submission.reference}: "
        f"{count} value(s)" + (f", {problems} check(s) failed" if problems else ""),
        actor_type=ActorType.SYSTEM,
        actor_label=ACTOR,
        details={
            "values": count,
            "documents": len(documents),
            "findings": [f["code"] for f in findings],
        },
    )
    db.flush()


# Findings of the writer: a record it could not store (`apply.apply`).
_SKIPPED = {
    # The writer's records not stored (`app.intake.apply`), each needing a person.
    "exposure_without_measure",
    "exposure_period_incomplete",
    "underlying_without_line",
    "named_insured_without_name",
    "named_insured_without_relation",
    "second_first_named_insured",
    "vehicle_without_vin",
    "vin_too_long",
    # Before the depth contract.
    "exposure_without_class",
    "exposure_incomplete",
    "protection_class_out_of_range",
    "claim_without_number",
    "loss_period_incomplete",
    "vehicles_incomplete",
    "truck_size_not_a_truck",
    "vehicle_count_not_positive",
}


def _open_submission(
    db: Session,
    delivery: IngestionDelivery,
    payload: DeliveryIn,
    broker: Broker,
    producer: Producer | None,
    name: str,
) -> Submission:
    organisation_id = delivery.organisation_id
    insured = Insured(id=uuid.uuid4(), organisation_id=organisation_id, legal_name=name[:300])
    db.add(insured)
    db.flush()
    # The delivery's own list of lines is written as a fact below; until then, the lines
    # its values speak of, or general liability, said so, if it names none.
    lines = _lines(payload)
    assumed = not lines and _value(payload, "submission.lines") is None
    received = delivery.received_at or datetime.now(UTC)
    in_office = received.astimezone(clock.zone(db, organisation_id))
    submission = Submission(
        id=uuid.uuid4(),
        organisation_id=organisation_id,
        reference=next_reference(db, organisation_id, in_office.year),
        insured_id=insured.id,
        broker_id=broker.id,
        producer_id=producer.id if producer else None,
        # The office is read from the producer's (depth contract 4.1).
        office_id=producer.office_id if producer else None,
        lines=lines or [Line.GENERAL_LIABILITY.value],
        stage=Stage.RECEIVED,
        stage_entered_at=datetime.now(UTC),
        received_at=received,
        requested_coverage={},
        attention=[
            {
                "code": "lines_assumed",
                "message": "The delivery does not say which lines are wanted: general "
                "liability is assumed",
            }
        ]
        if assumed
        else [],
    )
    submission.insured = insured
    submission.broker = broker
    submission.producer = producer
    db.add(submission)
    db.flush()
    activity.record(
        db,
        organisation_id=organisation_id,
        action="submission.received",
        subject_type="submission",
        subject_id=submission.id,
        submission_id=submission.id,
        summary=f"Delivered by {_product(delivery)} (delivery {delivery.external_id})",
        actor_type=ActorType.SYSTEM,
        actor_label=ACTOR,
        details={"delivery_id": str(delivery.id), "broker_email": payload.broker.email},
    )
    return submission


def _store_documents(
    db: Session,
    delivery: IngestionDelivery,
    submission: Submission,
    payload: DeliveryIn,
    findings: list[dict[str, Any]],
) -> dict[str, tuple[Document, bytes]]:
    store = storage.get_store()
    documents: dict[str, tuple[Document, bytes]] = {}
    for number, item in enumerate(payload.documents, start=1):
        if item.name in documents:
            findings.append(
                {
                    **_finding(
                        "duplicate_document",
                        "warning",
                        f"The delivery carries {item.name} more than once; the first is kept",
                    ).as_dict(),
                    "document": item.name,
                }
            )
            continue
        try:
            data = base64.b64decode(item.content_base64, validate=True)
        except (binascii.Error, ValueError):
            findings.append(
                {
                    **_finding(
                        "document_unreadable",
                        "error",
                        f"{item.name} is not valid base64 and was not stored; values that "
                        "cite it are checked as if it had not been delivered",
                    ).as_dict(),
                    "document": item.name,
                }
            )
            continue
        document = Document(
            id=uuid.uuid4(),
            organisation_id=delivery.organisation_id,
            submission_id=submission.id,
            delivery_id=delivery.id,
            # Until its values say what it is (`_kind`).
            type=DocumentType.OTHER,
            filename=item.name[:300],
            content_type=item.content_type[:100],
            size_bytes=len(data),
            sha256=hashlib.sha256(data).hexdigest(),
        )
        document.storage_key = (
            f"{delivery.organisation_id}/deliveries/{delivery.id}/"
            f"{number:02d}-{storage.safe_name(item.name)}"
        )
        store.put(document.storage_key, data, item.content_type)
        pages = text.extract_pages(item.name, item.content_type, data)
        document.page_count = len(pages) or None
        db.add(document)
        db.flush()
        for page_number, page_text in enumerate(pages, start=1):
            db.add(
                DocumentPage(
                    organisation_id=delivery.organisation_id,
                    document_id=document.id,
                    page_number=page_number,
                    text=page_text.replace("\x00", ""),
                )
            )
        db.flush()
        db.refresh(document, ["pages"])
        documents[item.name] = (document, data)
    return documents


def _group(
    payload: DeliveryIn,
    documents: dict[str, tuple[Document, bytes]],
    findings: list[dict[str, Any]],
) -> list[tuple[_Held | None, list[DeliveryValueIn]]]:
    """The values by the document they cite; those with no evidence, or citing a document
    that was not delivered, last and on their own. A path given twice keeps the first."""
    seen: set[str] = set()
    by_document: dict[str | None, list[DeliveryValueIn]] = {}
    for item in payload.values:
        if item.path in seen:
            findings.append(
                {
                    **_finding(
                        "duplicate_field",
                        "warning",
                        f"The delivery gives {item.path} more than once; the first is kept",
                        [item.path],
                    ).as_dict(),
                    "document": None,
                }
            )
            continue
        seen.add(item.path)
        if item.estimated:
            findings.append(
                {
                    **_finding(
                        "estimated_not_taken",
                        "warning",
                        f"The delivery marks {item.path} as an estimate; only a person marks "
                        "an estimate, so the value is kept unmarked",
                        [item.path],
                    ).as_dict(),
                    "document": None,
                }
            )
        name = item.evidence.document if item.evidence else None
        by_document.setdefault(name if name in documents else None, []).append(item)
    groups: list[tuple[_Held | None, list[DeliveryValueIn]]] = [
        (_Held(*documents[name]), items) for name, items in by_document.items() if name
    ]
    if None in by_document:
        groups.append((None, by_document[None]))
    return groups


class _Held:
    """A delivered document with its bytes, as the checks and the writer want it."""

    def __init__(self, document: Document, data: bytes) -> None:
        self.document = document
        self.data = data

    @property
    def id(self) -> uuid.UUID:
        return self.document.id

    @property
    def filename(self) -> str:
        return self.document.filename

    @property
    def type(self) -> DocumentType:
        return self.document.type

    @type.setter
    def type(self, kind: DocumentType) -> None:
        self.document.type = kind


def _stored(held: _Held) -> StoredDocument:
    document = held.document
    return StoredDocument(
        id=document.id,
        filename=document.filename,
        content_type=document.content_type,
        sha256=document.sha256,
        data=held.data,
        pages=[PageText(number=p.page_number, text=p.text) for p in document.pages],
    )


def _kind(values: list[CheckedValue]) -> DocumentType:
    """What a delivered file is, by the fields its values cite."""
    kinds = Counter(
        _KIND_OF_PREFIX.get(v.path.group.prefix.split(".")[0], DocumentType.APPLICATION)
        for v in values
    )
    return kinds.most_common(1)[0][0]


def _flag_across(db: Session, submission: Submission, findings: list[Finding]) -> None:
    """A disagreement across documents is also a flag on each fact it names."""
    if not findings:
        return
    for fact in db.scalars(
        select(Fact).where(
            Fact.submission_id == submission.id, Fact.source_type == FactSource.DELIVERY
        )
    ):
        added = [f.message for f in findings if fact.source_path and fact.source_path in f.fields]
        if added:
            kept = [flag for flag in fact.flags if not flag.startswith(CROSS_DOCUMENT_PREFIX)]
            fact.flags = kept + added


# -- a person's part --------------------------------------------------------------------


def take_in_again(
    db: Session, delivery: IngestionDelivery, user: User, broker: Broker | None = None
) -> None:
    """A person takes a waiting or failed delivery in again, naming the broker if the
    delivery's contact is not known. Logged as theirs. Two people at once take it in once."""
    db.refresh(delivery, with_for_update=True)
    if delivery.submission_id is not None:
        return
    activity.record(
        db,
        organisation_id=delivery.organisation_id,
        action="delivery.taken_in_again",
        subject_type="ingestion_delivery",
        subject_id=delivery.id,
        summary=f"Delivery {delivery.external_id} taken in again"
        + (f", from broker {broker.name}" if broker else ""),
        user=user,
        details={"broker_id": str(broker.id)} if broker else {},
    )
    land(db, delivery, broker=broker)
