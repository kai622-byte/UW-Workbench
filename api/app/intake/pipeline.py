"""The intake pipeline: one email in, submissions with proposed facts out.

`receive_email` stores the email and its attachments unchanged. `process_email`
does the rest and can be run again at any time: each step looks at what is
already done and only does what is missing, so a retry after a failure, a late
document or a person's correction reworks only what it affects.
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, object_session

from app import activity, llm, storage, waiting, workflow
from app.clearance import window as clearance_window
from app.enums import (
    ActorType,
    DocumentType,
    EmailKind,
    EmailLinkRole,
    EmailSource,
    EmailStatus,
    FactSource,
    FactStatus,
    Line,
    RunStatus,
    Stage,
    WaitingEndedBy,
)
from app.extraction import fields
from app.intake import reading, text
from app.intake.emails import parse_eml
from app.intake.extraction_runs import (
    is_extractable,
    latest_run,
    refresh_submission,
    run_extraction,
)
from app.models import (
    Broker,
    Document,
    DocumentPage,
    EmailSubmission,
    Fact,
    InboundEmail,
    Insured,
    Producer,
    Submission,
    User,
)

log = logging.getLogger(__name__)

ACTOR = "intake"
EMAIL_READING_PROVIDER = "email-reading"


def _note(code: str, message: str) -> dict[str, str]:
    return {"code": code, "message": message}


# -- 1. capture ------------------------------------------------------------------


def receive_email(
    db: Session,
    organisation_id: uuid.UUID,
    raw: bytes,
    source: EmailSource,
    user: User | None = None,
) -> tuple[InboundEmail, bool]:
    """Store an email and its attachments unchanged. Returns the email and whether it is
    new; the same bytes received twice are stored once."""
    sha256 = hashlib.sha256(raw).hexdigest()
    existing = db.scalar(
        select(InboundEmail).where(
            InboundEmail.organisation_id == organisation_id, InboundEmail.sha256 == sha256
        )
    )
    if existing is not None:
        return existing, False

    parsed = parse_eml(raw)
    store = storage.get_store()
    email = InboundEmail(
        id=uuid.uuid4(),
        organisation_id=organisation_id,
        source=source,
        message_id=parsed.message_id,
        in_reply_to=parsed.in_reply_to,
        references=parsed.references,
        sender=parsed.sender,
        sender_name=parsed.sender_name,
        forwarded_by=parsed.forwarded_by,
        recipient=parsed.recipient,
        subject=parsed.subject,
        body=parsed.body.replace("\x00", ""),
        received_at=parsed.received_at,
        size_bytes=len(raw),
        sha256=sha256,
        uploaded_by_user_id=user.id if user else None,
        status=EmailStatus.RECEIVED,
        kind=EmailKind.UNKNOWN,
        attention=[],
    )
    email.storage_key = f"{organisation_id}/emails/{email.id}/message.eml"
    store.put(email.storage_key, raw, "message/rfc822")
    db.add(email)
    db.flush()

    for number, attachment in enumerate(parsed.attachments, start=1):
        document = Document(
            id=uuid.uuid4(),
            organisation_id=organisation_id,
            inbound_email_id=email.id,
            type=DocumentType.UNKNOWN,
            filename=attachment.filename[:300],
            content_type=attachment.content_type[:100],
            size_bytes=len(attachment.data),
            sha256=attachment.sha256,
        )
        document.storage_key = (
            f"{organisation_id}/emails/{email.id}/"
            f"{number:02d}-{storage.safe_name(attachment.filename)}"
        )
        store.put(document.storage_key, attachment.data, attachment.content_type)
        pages = text.extract_pages(attachment.filename, attachment.content_type, attachment.data)
        document.page_count = len(pages) or None
        db.add(document)
        db.flush()
        for page_number, page_text in enumerate(pages, start=1):
            db.add(
                DocumentPage(
                    organisation_id=organisation_id,
                    document_id=document.id,
                    page_number=page_number,
                    text=page_text.replace("\x00", ""),
                )
            )
    db.flush()
    db.refresh(email, ["documents"])
    count = len(parsed.attachments)
    activity.record(
        db,
        organisation_id=organisation_id,
        action="email.received",
        subject_type="inbound_email",
        subject_id=email.id,
        summary=f"Email from {email.sender} stored with {count} attachment(s)"
        + (f", forwarded by {email.forwarded_by}" if email.forwarded_by else ""),
        user=user,
        actor_type=None if user else ActorType.SYSTEM,
        actor_label=None if user else ACTOR,
        details={"source": source.value, "subject": email.subject, "sha256": sha256},
    )
    return email, True


# -- 2. read the email -------------------------------------------------------------


def _match_sender(db: Session, email: InboundEmail) -> tuple[Broker | None, Producer | None]:
    producer = db.scalar(
        select(Producer).where(
            Producer.organisation_id == email.organisation_id,
            func.lower(Producer.email) == email.sender,
        )
    )
    if producer is not None:
        return producer.broker, producer
    domain = email.sender.rpartition("@")[2]
    broker = db.scalar(
        select(Broker).where(
            Broker.organisation_id == email.organisation_id,
            func.lower(Broker.email_domain) == domain,
        )
    )
    return broker, None


def _thread_submissions(db: Session, email: InboundEmail) -> list[uuid.UUID]:
    """Submissions linked to the emails this one replies to."""
    replied_to = [m for m in [email.in_reply_to, *email.references] if m]
    if not replied_to:
        return []
    return list(
        db.scalars(
            select(EmailSubmission.submission_id)
            .join(InboundEmail, InboundEmail.id == EmailSubmission.inbound_email_id)
            .where(
                InboundEmail.organisation_id == email.organisation_id,
                InboundEmail.message_id.in_(replied_to),
            )
            .distinct()
        )
    )


def _email_dates(db: Session, submission_ids: list[uuid.UUID]) -> dict[uuid.UUID, tuple[str, str]]:
    """The dates of the first and last email on each submission, as YYYY-MM-DD."""
    if not submission_ids:
        return {}
    rows = db.execute(
        select(
            EmailSubmission.submission_id,
            func.min(InboundEmail.received_at),
            func.max(InboundEmail.received_at),
        )
        .join(InboundEmail, InboundEmail.id == EmailSubmission.inbound_email_id)
        .where(EmailSubmission.submission_id.in_(submission_ids))
        .group_by(EmailSubmission.submission_id)
    )
    return {row[0]: (row[1].date().isoformat(), row[2].date().isoformat()) for row in rows}


def _body_of_reply(db: Session, email: InboundEmail, submission_id: uuid.UUID) -> dict[str, Any]:
    """A reply matched by its thread is still read for what its body gives (a line's
    expiring premium, T7); its kind stays the header's. Without a model it gives nothing
    more, and the reply is linked as ever."""
    submission = db.get(Submission, submission_id)
    if submission is None:
        return {}
    try:
        result = reading.read_email(
            sender=f"{email.sender_name or ''} <{email.sender}>".strip(),
            received=email.received_at.date().isoformat(),
            forwarded_by=email.forwarded_by,
            subject=email.subject,
            body=email.body,
            attachments=[(d.filename, d.pages[0].text if d.pages else "") for d in email.documents],
            open_submissions=[
                {
                    "reference": submission.reference,
                    "insured_name": submission.insured.legal_name,
                    "effective_date": (
                        submission.effective_date.isoformat() if submission.effective_date else None
                    ),
                    "broker": submission.broker.name if submission.broker else None,
                }
            ],
        )
    except (llm.ModelUnavailable, llm.ModelError):
        return {}
    entries = [e for e in result.submissions if e.get("expiring_premiums")][:1]
    return {
        "body_read_by": "model",
        "model": result.model,
        "prompt_version": reading.EMAIL_PROMPT_VERSION,
        "confidence": result.confidence,
        "submissions": entries,
    }


def _read(db: Session, email: InboundEmail, attention: list[dict[str, str]]) -> None:
    """Decide what kind of email this is. A reply to a known thread about one submission
    is a follow-up without asking the model; everything else is read by the model."""
    thread = _thread_submissions(db, email)
    if len(thread) == 1:
        email.kind = EmailKind.FOLLOW_UP
        email.reading = {
            "by": "header",
            "kind": EmailKind.FOLLOW_UP.value,
            "reason": "A reply to the email that started the submission",
            "submission_ids": [str(thread[0])],
            **_body_of_reply(db, email, thread[0]),
        }
        return

    previous = email.reading or {}
    if (
        previous.get("by") == "model"
        and previous.get("confidence", 0) < reading.EMAIL_MIN_CONFIDENCE
    ):
        attention.append(
            _note("uncertain_reading", f"The reading was not sure: {previous.get('reason', '')}")
        )
        return

    broker, _ = _match_sender(db, email)
    conditions = [
        Submission.organisation_id == email.organisation_id,
        Submission.stage.in_(workflow.OPEN_STAGES),
    ]
    if thread:
        conditions.append(Submission.id.in_(thread))
    elif broker is not None:
        conditions.append(Submission.broker_id == broker.id)
    candidates = db.scalars(
        select(Submission).where(*conditions).order_by(Submission.received_at.desc()).limit(25)
    ).all()
    dates = _email_dates(db, [s.id for s in candidates])
    try:
        result = reading.read_email(
            sender=f"{email.sender_name or ''} <{email.sender}>".strip(),
            received=email.received_at.date().isoformat(),
            forwarded_by=email.forwarded_by,
            subject=email.subject,
            body=email.body,
            attachments=[(d.filename, d.pages[0].text if d.pages else "") for d in email.documents],
            open_submissions=[
                {
                    "reference": s.reference,
                    "insured_name": s.insured.legal_name,
                    "effective_date": s.effective_date.isoformat() if s.effective_date else None,
                    "broker": s.broker.name if s.broker else None,
                    "first_email": dates.get(s.id, (None, None))[0],
                    "last_email": dates.get(s.id, (None, None))[1],
                }
                for s in candidates
            ],
        )
    except llm.ModelUnavailable as exc:
        attention.append(_note("model_unavailable", f"The email has not been read: {exc}"))
        return
    except llm.ModelError as exc:
        attention.append(_note("model_error", f"Reading the email failed: {exc}"))
        return

    email.reading = fields.json_safe(result.as_dict())
    activity.record(
        db,
        organisation_id=email.organisation_id,
        action="email.read",
        subject_type="inbound_email",
        subject_id=email.id,
        summary=f"Read as {result.kind.value.replace('_', ' ')}: {result.reason}",
        actor_type=ActorType.MODEL,
        actor_label=result.model,
        details={
            "model": result.model,
            "prompt_version": reading.EMAIL_PROMPT_VERSION,
            "confidence": result.confidence,
            "submissions": len(result.submissions),
        },
    )
    if result.confidence < reading.EMAIL_MIN_CONFIDENCE:
        attention.append(_note("uncertain_reading", f"The reading was not sure: {result.reason}"))
        return
    email.kind = result.kind


# -- 3. classify the documents -------------------------------------------------------


def _classify(db: Session, document: Document, attention: list[dict[str, str]]) -> None:
    previous = document.classification
    if previous is None:
        try:
            previous = reading.classify_document(
                document.filename, [page.text for page in document.pages]
            )
        except llm.ModelUnavailable as exc:
            attention.append(
                _note("model_unavailable", f"{document.filename} has not been classified: {exc}")
            )
            return
        except llm.ModelError as exc:
            attention.append(_note("model_error", f"Classifying {document.filename} failed: {exc}"))
            return
        document.classification = previous
        document.classified_as = DocumentType(previous["type"])
        activity.record(
            db,
            organisation_id=document.organisation_id,
            action="document.classified",
            subject_type="document",
            subject_id=document.id,
            submission_id=document.submission_id,
            summary=f"{document.filename} classified as {previous['type'].replace('_', ' ')}",
            actor_type=ActorType.MODEL,
            actor_label=previous["model"],
            details=previous,
        )
    if previous["confidence"] >= reading.CLASSIFY_MIN_CONFIDENCE:
        document.type = DocumentType(previous["type"])
    else:
        attention.append(
            _note(
                "unclassified_document",
                f"{document.filename} could not be classified with confidence: "
                f"{previous.get('reason', '')}",
            )
        )


# -- 4. decide which submission each document belongs to ---------------------------


def next_reference(db: Session, organisation_id: uuid.UUID, year: int) -> str:
    """The next free submission reference in the organisation for the year, SUB-<year>-00001
    on. Every new submission takes its reference from here, by email or by delivery."""
    prefix = f"SUB-{year}-"
    last = db.scalar(
        select(func.max(Submission.reference)).where(
            Submission.organisation_id == organisation_id, Submission.reference.like(f"{prefix}%")
        )
    )
    return f"{prefix}{(int(last.rsplit('-', 1)[1]) if last else 0) + 1:05d}"


def _parse_date(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value)) if value else None
    except ValueError:
        return None


def _link(db: Session, email: InboundEmail, submission: Submission, role: EmailLinkRole) -> None:
    if any(link.submission_id == submission.id for link in email.links):
        return
    link = EmailSubmission(
        organisation_id=email.organisation_id,
        inbound_email_id=email.id,
        submission_id=submission.id,
        role=role,
    )
    email.links.append(link)
    db.add(link)
    if role == EmailLinkRole.FOLLOW_UP:
        clearance_window.on_reply(db, submission)  # any reply keeps the clearance
    if role == EmailLinkRole.FOLLOW_UP and submission.waiting_on_broker_since is not None:
        # The broker has answered: the submission goes back to its stage's tab.
        waiting.end_waiting(
            db,
            submission,
            WaitingEndedBy.REPLY,
            summary="No longer waiting on the broker: a follow-up email arrived",
            details={"inbound_email_id": str(email.id)},
            actor_label=ACTOR,
        )


def _assign(
    documents: list[Document], submission: Submission, filenames: list[str] | None
) -> list[Document]:
    """Give the email's unassigned documents to `submission`: all of them, or the named ones."""
    assigned = []
    for document in documents:
        if document.submission_id is None and (filenames is None or document.filename in filenames):
            document.submission_id = submission.id
            assigned.append(document)
    return assigned


def _is_simulated(email: InboundEmail) -> bool:
    """Whether the original email carries the header of the real-business cases. A
    sender writes the header, so it is honoured only on an email a person uploaded: the
    cases are rendered and uploaded by a person, and never reach the mailbox (A20)."""
    if email.source != EmailSource.UPLOAD:
        return False
    return parse_eml(storage.get_store().get(email.storage_key)).simulated


def _create_submission(
    db: Session,
    email: InboundEmail,
    broker: Broker,
    producer: Producer | None,
    entry: dict[str, Any],
    *,
    simulated: bool,
) -> Submission:
    organisation_id = email.organisation_id
    given = str(entry.get("insured_name") or "").strip() or "Unknown insured"
    # The name as its column holds it (depth contract 13); the fact says if it was changed.
    spec = fields.INSURED.field("legal_name")
    name = str(fields.json_safe(given))[: spec.max_length if spec else 300].strip()
    name_flags = (
        []
        if name == given
        else ["The email gave a name that could not be held as given: check it against the email"]
    )
    insured = Insured(id=uuid.uuid4(), organisation_id=organisation_id, legal_name=name)
    db.add(insured)
    db.flush()
    valid = {line.value for line in Line}
    lines = [line for line in entry.get("lines", []) if line in valid]
    effective = _parse_date(entry.get("effective_date"))
    premiums, unclear = _premiums(entry, lines)
    submission = Submission(
        id=uuid.uuid4(),
        organisation_id=organisation_id,
        reference=next_reference(db, organisation_id, email.received_at.year),
        insured_id=insured.id,
        broker_id=broker.id,
        producer_id=producer.id if producer else None,
        # The office is read from the producer's (depth contract 4.1).
        office_id=producer.office_id if producer else None,
        # Until the application is read, general liability is assumed if the email names
        # no line; the submission says so, and the application's reading replaces it.
        lines=lines or [Line.GENERAL_LIABILITY.value],
        effective_date=effective,
        stage=Stage.RECEIVED,
        stage_entered_at=datetime.now(UTC),
        received_at=email.received_at,
        # Read from the original email by `_route`, and nowhere else (depth contract A20).
        simulated=simulated,
        originating_email={
            "message_id": email.message_id,
            "sender": email.sender,
            "recipient": email.recipient,
            "subject": email.subject,
            "body": email.body,
            "received_at": email.received_at.isoformat(),
        },
        requested_coverage={
            line: {"expiring_premium": fields.to_json(amount)} for line, amount in premiums.items()
        },
        attention=(
            []
            if lines
            else [
                _note(
                    "lines_assumed",
                    "The email does not say which lines are wanted: general liability is assumed"
                    " until the application is read",
                )
            ]
        )
        + unclear,
    )
    submission.insured = insured
    submission.broker = broker
    submission.producer = producer
    db.add(submission)
    db.flush()

    # What the email said is a fact too, until a document says it with evidence.
    read = email.reading or {}
    version = (
        f"{read.get('prompt_version')}+{read.get('model')}" if read.get("by") == "model" else None
    )
    stated: list[tuple[str, uuid.UUID, str, Any]] = [("insured", insured.id, "legal_name", name)]
    if lines:
        stated.append(("submission", submission.id, "lines", lines))
    if effective:
        stated.append(("submission", submission.id, "effective_date", effective.isoformat()))
    for line, amount in premiums.items():
        stated.append(
            (
                "submission",
                submission.id,
                f"requested_coverage.{line}.expiring_premium",
                fields.to_json(amount),
            )
        )
    for subject_type, subject_id, field, value in stated:
        db.add(
            Fact(
                organisation_id=organisation_id,
                submission_id=submission.id,
                subject_type=subject_type,
                subject_id=subject_id,
                field=field,
                value=value,
                source_type=FactSource.PROVIDER if version else FactSource.USER,
                provider=EMAIL_READING_PROVIDER if version else None,
                provider_version=version,
                source_user_id=None if version else read.get("user_id"),
                confidence=round(float(read.get("confidence", 0.5)), 3) if version else 1,
                flags=name_flags if field == "legal_name" else [],
            )
        )
    activity.record(
        db,
        organisation_id=organisation_id,
        action="submission.received",
        subject_type="submission",
        subject_id=submission.id,
        submission_id=submission.id,
        summary=f"Received from {email.sender}",
        actor_type=ActorType.SYSTEM,
        actor_label=ACTOR,
        details={"subject": email.subject, "inbound_email_id": str(email.id)},
    )
    return submission


PREMIUM_UNCLEAR = "premium_unclear"


def _premiums(
    entry: dict[str, Any], lines: list[str]
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Each requested line's expiring premium as the email states it, typed as the field
    reads money (depth contract T7), and an attention item for each line the email leaves
    unclear: an amount that cannot be read, or two different amounts for one line. Neither
    is chosen between or guessed: a person gives the figure."""
    group = {g.prefix.split(".", 1)[1]: g for g in fields.COVERAGE_GROUPS}
    found: dict[str, Any] = {}
    unclear: dict[str, str] = {}
    for item in entry.get("expiring_premiums") or []:
        line = str((item or {}).get("line", ""))
        spec = group[line].field("expiring_premium") if line in group else None
        if spec is None or line not in lines or line in unclear:
            continue
        words = line.replace("_", " ")
        try:
            amount = fields.coerce(spec, item.get("amount"))
        except ValueError:
            amount = None
        if amount is None:
            found.pop(line, None)
            unclear[line] = f"The email's expiring premium for {words} cannot be read as an amount"
        elif line in found and found[line] != amount:
            found.pop(line)
            unclear[line] = f"The email gives two different expiring premiums for {words}"
        else:
            found[line] = amount
    notes: list[dict[str, Any]] = [
        {**_note(PREMIUM_UNCLEAR, f"{message}: a person gives the figure"), "fields": [
            f"requested_coverage.{line}.expiring_premium"
        ]}
        for line, message in unclear.items()
    ]  # fmt: skip
    return found, notes


def _later_premiums(
    db: Session, email: InboundEmail, submission: Submission, entry: dict[str, Any]
) -> None:
    """A premium the broker gives in a later email lands as the first does (T7): never over
    a figure a person gave or confirmed, and only where it differs from what is held. Safe
    to run again."""
    premiums, unclear = _premiums(entry, list(submission.lines))
    read = email.reading or {}
    by_model = "model" in (read.get("by"), read.get("body_read_by"))
    version = f"{read.get('prompt_version')}+{read.get('model')}" if by_model else None
    coverage = {k: dict(v) for k, v in (submission.requested_coverage or {}).items()}
    for line, amount in premiums.items():
        field = f"requested_coverage.{line}.expiring_premium"
        held = db.scalars(
            select(Fact).where(
                Fact.organisation_id == submission.organisation_id,
                Fact.submission_id == submission.id,
                Fact.subject_type == "submission",
                Fact.subject_id == submission.id,
                Fact.field == field,
            )
        ).all()
        if any(f.source_type == FactSource.USER or f.status != FactStatus.PROPOSED for f in held):
            continue
        value = fields.to_json(amount)
        if (coverage.get(line) or {}).get("expiring_premium") == value:
            continue
        coverage.setdefault(line, {})["expiring_premium"] = value
        db.add(
            Fact(
                organisation_id=submission.organisation_id,
                submission_id=submission.id,
                subject_type="submission",
                subject_id=submission.id,
                field=field,
                value=value,
                source_type=FactSource.PROVIDER if version else FactSource.USER,
                provider=EMAIL_READING_PROVIDER if version else None,
                provider_version=version,
                source_user_id=None if version else read.get("user_id"),
                confidence=round(float(read.get("confidence", 0.5)), 3) if version else 1,
                flags=[],
            )
        )
    submission.requested_coverage = coverage
    if unclear:
        kept = list(submission.attention or [])
        said = {(a.get("code"), a.get("message")) for a in kept}
        kept += [n for n in unclear if (n["code"], n["message"]) not in said]
        submission.attention = kept


def _route(db: Session, email: InboundEmail, attention: list[dict[str, str]]) -> None:
    read = dict(email.reading or {})
    entries: list[dict[str, Any]] = [dict(e) for e in read.get("submissions", [])]
    documents = list(email.documents)

    if email.kind == EmailKind.NEW_SUBMISSION:
        if not any(link.role == EmailLinkRole.ORIGIN for link in email.links):
            broker, producer = _match_sender(db, email)
            if read.get("broker_id"):
                broker = db.get(Broker, uuid.UUID(read["broker_id"]))
                producer = (
                    producer if producer and broker and producer.broker_id == broker.id else None
                )
            if broker is None or broker.organisation_id != email.organisation_id:
                attention.append(
                    _note("unknown_sender", f"{email.sender} is not a known broker contact")
                )
                return
            if not entries:
                attention.append(
                    _note(
                        "no_submission_named", "The email names no insured to open a submission for"
                    )
                )
                return
            # Read once for the email, from its original (depth contract A20).
            simulated = _is_simulated(email)
            for entry in entries:
                submission = _create_submission(
                    db, email, broker, producer, entry, simulated=simulated
                )
                entry["submission_id"] = str(submission.id)
                _link(db, email, submission, EmailLinkRole.ORIGIN)
                _assign(
                    documents, submission, None if len(entries) == 1 else entry.get("attachments")
                )
            read["submissions"] = entries
            email.reading = read

    elif email.kind == EmailKind.FOLLOW_UP:
        targets: list[tuple[Submission, list[str] | None]] = []
        for submission_id in read.get("submission_ids", []):
            found = db.get(Submission, uuid.UUID(submission_id))
            if found is not None and found.organisation_id == email.organisation_id:
                targets.append((found, None))
        for entry in entries if not targets else []:
            found = db.scalar(
                select(Submission).where(
                    Submission.organisation_id == email.organisation_id,
                    Submission.reference == entry.get("existing_reference"),
                )
            )
            if found is not None:
                targets.append((found, entry.get("attachments") if len(entries) > 1 else None))
                _later_premiums(db, email, found, entry)
        if len(targets) == 1 and read.get("submission_ids") and len(entries) == 1:
            # A reply matched by its thread: the body read says what it gives.
            _later_premiums(db, email, targets[0][0], entries[0])
        if not targets:
            attention.append(
                _note("follow_up_unmatched", "The submission this email follows up was not found")
            )
            return
        for submission, filenames in targets:
            _link(db, email, submission, EmailLinkRole.FOLLOW_UP)
            added = _assign(documents, submission, filenames)
            if added:
                # A late document reworks only what it affects: it is read on its own, and
                # the checks across documents run again. Nothing else is redone.
                activity.record(
                    db,
                    organisation_id=email.organisation_id,
                    action="submission.document_added",
                    subject_type="submission",
                    subject_id=submission.id,
                    submission_id=submission.id,
                    summary="Follow-up email added " + ", ".join(d.filename for d in added),
                    actor_type=ActorType.SYSTEM,
                    actor_label=ACTOR,
                    details={
                        "inbound_email_id": str(email.id),
                        "document_ids": [str(d.id) for d in added],
                        "reworks": ["extraction of the new documents", "cross-document checks"],
                    },
                )

    unassigned = [d.filename for d in documents if d.submission_id is None]
    if unassigned:
        attention.append(
            _note(
                "unassigned_documents",
                "Not matched to a submission: " + ", ".join(unassigned),
            )
        )


# -- the whole pass ----------------------------------------------------------------


def process_email(db: Session, email: InboundEmail) -> None:
    """Work an email as far as it will go. Safe to run again."""
    attention: list[dict[str, str]] = []
    db.refresh(email, ["documents", "links"])

    if email.kind == EmailKind.UNKNOWN:
        _read(db, email, attention)
    if email.kind == EmailKind.UNRELATED:
        email.status = EmailStatus.UNRELATED
        email.attention = []
        db.flush()
        return

    # With no model to read the email there is none to classify with; say it once.
    no_model = any(note["code"] == "model_unavailable" for note in attention)
    for document in email.documents:
        if document.type == DocumentType.UNKNOWN and not no_model:
            _classify(db, document, attention)

    if email.kind != EmailKind.UNKNOWN:
        _route(db, email, attention)
    db.flush()

    for document in email.documents:
        if document.submission_id is None or not is_extractable(document):
            continue
        run = latest_run(document)
        if run is None or run.status != RunStatus.SUCCEEDED:
            run = run_extraction(db, document, email.body)
        if run is not None and run.status == RunStatus.SUCCEEDED and not run.value_count:
            attention.append(
                _note(
                    "nothing_read",
                    f"The {run.provider} provider read no values from {document.filename}",
                )
            )
        if run is not None and run.status != RunStatus.SUCCEEDED:
            attention.append(
                _note(
                    "extraction_unavailable"
                    if run.status == RunStatus.UNAVAILABLE
                    else "extraction_failed",
                    f"{document.filename} has not been read: {run.error}",
                )
            )

    for link in email.links:
        refresh_submission(db, link.submission)

    # The same problem with several documents is one line in the queue.
    email.attention = list({(n["code"], n["message"]): n for n in attention}.values())
    email.status = EmailStatus.NEEDS_REVIEW if email.attention else EmailStatus.PROCESSED
    db.flush()


# -- a person's corrections ----------------------------------------------------------


def resolve_email(
    db: Session,
    email: InboundEmail,
    user: User,
    *,
    kind: EmailKind,
    broker: Broker | None = None,
    insured_name: str | None = None,
    lines: list[Line] | None = None,
    effective_date: date | None = None,
    submission: Submission | None = None,
) -> None:
    """Record a person's decision on an email the pipeline could not place. The pipeline
    then carries on from there with `process_email`."""
    previous = email.reading or {}
    decided: dict[str, Any] = {
        "by": "user",
        "user_id": str(user.id),
        "kind": kind.value,
        "confidence": 1.0,
        "reason": f"Decided by {user.name}",
        "previous": {k: v for k, v in previous.items() if k != "previous"} or None,
    }
    if kind == EmailKind.NEW_SUBMISSION:
        suggested = (previous.get("submissions") or [{}])[0]
        decided["submissions"] = [
            {
                "insured_name": insured_name or suggested.get("insured_name") or "",
                "lines": [x.value for x in lines] if lines else suggested.get("lines", []),
                "effective_date": effective_date.isoformat()
                if effective_date
                else suggested.get("effective_date", ""),
                "attachments": [d.filename for d in email.documents],
                "existing_reference": "",
            }
        ]
        if broker is not None:
            decided["broker_id"] = str(broker.id)
    elif kind == EmailKind.FOLLOW_UP and submission is not None:
        decided["submission_ids"] = [str(submission.id)]
    email.kind = kind
    email.reading = decided
    activity.record(
        db,
        organisation_id=email.organisation_id,
        action="email.resolved",
        subject_type="inbound_email",
        subject_id=email.id,
        submission_id=submission.id if submission else None,
        summary=f"Marked as {kind.value.replace('_', ' ')}",
        user=user,
        details={"kind": kind.value, "previous_kind": previous.get("kind")},
    )


class AlreadyRead(Exception):
    """A person set another type for a document that has been read."""


ALREADY_READ_MESSAGE = (
    "This document has already been read, so it is not read again as another type. "
    "To read it as another type, upload it again as a new file."
)


ALREADY_READ_AGAIN_MESSAGE = (
    "This document has already been read, so it is not read again. "
    "To read it again, upload it again as a new file."
)


def has_been_read(document: Document) -> bool:
    """Whether a provider has read values from the document. Reading it again would spend a
    model call twice; a read that failed, or found nothing, may be tried again. A document
    an outside product delivered counts as read when a delivered value cites it."""
    if document.delivery_id is not None:
        db = object_session(document)
        cited = db is not None and db.scalar(
            select(Fact.id).where(Fact.document_id == document.id).limit(1)
        )
        if cited:
            return True
    return any(run.status == RunStatus.SUCCEEDED and run.value_count > 0 for run in document.runs)


def set_document_type(db: Session, document: Document, kind: DocumentType, user: User) -> None:
    """A person says what a document is. The model's own answer stays in `classified_as`
    (depth contract DP20). A document already read is not read again: the person is
    asked for a new file instead, so no model call is spent on it twice."""
    if has_been_read(document):
        raise AlreadyRead(ALREADY_READ_MESSAGE)
    previous = document.type
    document.type = kind
    document.type_set_by_user_id = user.id
    document.classification = {
        "by": "user",
        "user_id": str(user.id),
        "type": kind.value,
        "confidence": 1.0,
        "reason": f"Set by {user.name}",
        "previous": document.classification,
    }
    activity.record(
        db,
        organisation_id=document.organisation_id,
        action="document.classified",
        subject_type="document",
        subject_id=document.id,
        submission_id=document.submission_id,
        summary=f"{document.filename} set to {kind.value.replace('_', ' ')}",
        user=user,
        details={"from": previous.value, "to": kind.value},
    )


def reread_document(db: Session, document: Document) -> None:
    """Run the configured provider on one document again after a read that failed or
    found nothing. Checked again here, under the intake lock the job holds, so two
    requests made before either read has finished spend one model call, not two."""
    if has_been_read(document):
        return
    email = document.inbound_email
    run_extraction(db, document, email.body if email else None)
    if document.submission_id is not None:
        refresh_submission(db, db.get_one(Submission, document.submission_id))
    if email is not None:
        process_email(db, email)
