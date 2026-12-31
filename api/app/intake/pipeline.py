"""The intake pipeline: one email in, submissions with proposed facts out.

`receive_email` stores the email and its attachments unchanged. `process_email`
does the rest and can be run again at any time: each step looks at what is
already done and only does what is missing, so a retry after a failure, a late
document or a person's correction reworks only what it affects.
"""

from __future__ import annotations

import hashlib
import logging
import re
import uuid
from datetime import UTC, date, datetime
from email.utils import format_datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import InstrumentedAttribute, Session, object_session

from app import activity, clock, listeners, llm, storage, waiting, workflow
from app.clearance import window as clearance_window
from app.config import get_settings
from app.enums import (
    ActorType,
    DocumentType,
    EmailKind,
    EmailLinkRole,
    EmailSource,
    EmailStatus,
    FactSource,
    Line,
    RunStatus,
    Stage,
    WaitingEndedBy,
)
from app.extraction import fields
from app.intake import brokers, isolation, reading, text
from app.intake.emails import ATTACHED_EMAIL_DEPTH as ATTACHED_EMAIL_DEPTH
from app.intake.emails import Attachment, ParsedEmail, may_hold_files, parse_eml
from app.intake.extraction_runs import (
    is_extractable,
    latest_run,
    refresh_submission,
    run_extraction,
)
from app.intake.msg import is_compound_file, parse_msg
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


def _held_text(value: str, column: InstrumentedAttribute[Any] | None = None) -> str:
    """Keep the original bytes apart. Only the readable copy needs to fit PostgreSQL."""
    clean = fields.UNHOLDABLE.sub("", value)
    return clean if column is None else clean[: column.type.length]


def _note(code: str, message: str) -> dict[str, str]:
    return {"code": code, "message": _held_text(message)}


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

    parsed = isolation.email(raw) if get_settings().installed_org else parse_eml(raw)
    isolation.limits(len(parsed.attachments), sum(len(a.data) for a in parsed.attachments))
    store = storage.get_store()
    email = InboundEmail(
        id=uuid.uuid4(),
        organisation_id=organisation_id,
        source=source,
        message_id=_held_text(parsed.message_id or "", InboundEmail.message_id) or None,
        in_reply_to=_held_text(parsed.in_reply_to or "", InboundEmail.in_reply_to) or None,
        references=[_held_text(ref, InboundEmail.message_id) for ref in parsed.references],
        sender=_held_text(parsed.sender, InboundEmail.sender),
        sender_name=_held_text(parsed.sender_name or "", InboundEmail.sender_name) or None,
        forwarded_by=_held_text(parsed.forwarded_by or "", InboundEmail.forwarded_by) or None,
        recipient=_held_text(parsed.recipient or "", InboundEmail.recipient) or None,
        subject=_held_text(parsed.subject),
        body=_held_text(parsed.body),
        received_at=parsed.received_at,
        size_bytes=len(raw),
        sha256=sha256,
        uploaded_by_user_id=user.id if user else None,
        status=EmailStatus.RECEIVED,
        kind=EmailKind.UNKNOWN,
        attention=[_note("unread_part", note) for note in parsed.notes],
    )
    email.storage_key = storage.email_prefix(organisation_id, email.id) + "message.eml"
    store.put(email.storage_key, raw, "message/rfc822")
    db.add(email)
    db.flush()

    for number, attachment in enumerate(parsed.attachments, start=1):
        _store_attachment(db, store, email, attachment, number)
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


# RFC 2045 section 5.1: a content type is a type and a subtype, each a token.
_CONTENT_TYPE = re.compile(r"[!#$%&'*+\-.^_`|~0-9a-z]+/[!#$%&'*+\-.^_`|~0-9a-z]+")
UNKNOWN_CONTENT_TYPE = "application/octet-stream"


def _held_content_type(content_type: str) -> str:
    """A content type is useful only if the whole type and subtype fit."""
    plain = _held_text(content_type).strip().lower()
    if len(plain) <= Document.content_type.type.length and _CONTENT_TYPE.fullmatch(plain):
        return plain
    return UNKNOWN_CONTENT_TYPE


def _store_attachment(
    db: Session, store: storage.Store, email: InboundEmail, attachment: Attachment, number: int
) -> Document:
    """Store one attachment unchanged as a document of `email`, with its page text.
    `number` orders the stored files of the email."""
    filename = (
        _held_text(attachment.filename).strip()[: Document.filename.type.length]
        or f"attachment-{number}"
    )
    content_type = _held_content_type(attachment.content_type)
    document = Document(
        id=uuid.uuid4(),
        organisation_id=email.organisation_id,
        inbound_email_id=email.id,
        type=DocumentType.UNKNOWN,
        filename=filename,
        content_type=content_type,
        size_bytes=len(attachment.data),
        sha256=attachment.sha256,
    )
    document.storage_key = (
        storage.email_prefix(email.organisation_id, email.id)
        + f"{number:02d}-{storage.safe_name(filename)}"
    )
    store.put(document.storage_key, attachment.data, content_type)
    pages = text.extract_pages(filename, content_type, attachment.data)
    document.page_count = len(pages) or None
    document.pages = [
        DocumentPage(
            organisation_id=email.organisation_id,
            page_number=page_number,
            text=_held_text(page_text),
        )
        for page_number, page_text in enumerate(pages, start=1)
    ]
    db.add(document)
    db.flush()
    return document


# -- 1b. open an email attached to the email -------------------------------------------

ATTACHED_EMAIL_REASON = (
    "An email attached to the email; its own attachments were taken as documents"
)

OUTLOOK_MESSAGE_TYPE = "application/vnd.ms-outlook"

UNREADABLE = "attached_email_unreadable"
TOO_DEEP = "attached_email_too_deep"
PARTLY_READ = "attached_email_partly_read"
UNSEEN_NOTES = frozenset({UNREADABLE, TOO_DEEP, PARTLY_READ, "sealed_file", "unread_part"})


def unseen_notes(email: InboundEmail) -> list[dict[str, Any]]:
    return [note for note in email.attention if note["code"] in UNSEEN_NOTES]


def _sealed_files(email: InboundEmail, attention: list[dict[str, str]]) -> None:
    for doc in email.documents:
        if doc.content_type in {"application/ms-tnef", "application/vnd.ms-tnef"} or (
            doc.filename.lower() == "winmail.dat"
        ):
            if may_hold_files(storage.verified(storage.get_store(), doc.storage_key, doc.sha256)):
                attention.append(
                    _note(
                        "sealed_file",
                        "winmail.dat may hold files that cannot be opened here: open the email in "
                        "your mail program, attach the files to a new email and upload that "
                        "email in Intake",
                    )
                )
        elif doc.content_type in {"application/pkcs7-mime", "application/x-pkcs7-mime"}:
            attention.append(
                _note(
                    "sealed_file",
                    "This email is encrypted and cannot be read here: open it in your mail "
                    "program, copy it into a new email and upload that email in Intake",
                )
            )


def _from_office(db: Session, email: InboundEmail) -> bool:
    return email.source == EmailSource.UPLOAD or brokers.is_own_address(
        db, email.organisation_id, email.forwarded_by or email.sender
    )


def _brought_since(db: Session, email: InboundEmail) -> bool:
    """Receipt order counts, even for an old message uploaded by the office today."""
    later = (
        select(InboundEmail)
        .join(Document)
        .where(
            InboundEmail.organisation_id == email.organisation_id,
            Document.organisation_id == email.organisation_id,
            Document.submission_id.in_([link.submission_id for link in email.links]),
            InboundEmail.created_at > email.created_at,
        )
    )
    return any(not unseen_notes(other) and _from_office(db, other) for other in db.scalars(later))


def _settle_notes(db: Session, email: InboundEmail) -> None:
    if unseen_notes(email):
        if not _brought_since(db, email):
            return
        email.attention = [n for n in email.attention if n["code"] not in UNSEEN_NOTES]
    files_for = {d.submission_id for d in email.documents if d.submission_id}
    if not files_for or not _from_office(db, email):
        return
    earlier = (
        select(InboundEmail)
        .join(EmailSubmission)
        .where(
            InboundEmail.organisation_id == email.organisation_id,
            EmailSubmission.organisation_id == email.organisation_id,
            EmailSubmission.submission_id.in_(files_for),
            InboundEmail.created_at < email.created_at,
        )
    )
    for other in db.scalars(earlier):
        if unseen_notes(other):
            other.attention = [n for n in other.attention if n["code"] not in UNSEEN_NOTES]
            if not other.attention:
                other.status = EmailStatus.PROCESSED


def is_attached_email(document: Document) -> bool:
    """An .eml or an Outlook message file (.msg), by its content type or its name; which
    of the two it is, is read from its bytes (`_parse_email_file`)."""
    return document.content_type in (
        "message/rfc822",
        OUTLOOK_MESSAGE_TYPE,
    ) or document.filename.lower().endswith((".eml", ".msg"))


def _parse_email_file(data: bytes, filename: str) -> ParsedEmail:
    """An attached email read by the parser its bytes call for: an Outlook message file
    is a compound file, whatever its name says, and anything else is read as an .eml.
    `filename` words what the file did not give up (`ParsedEmail.notes`)."""
    if get_settings().installed_org:
        return isolation.email(data, filename)
    return parse_msg(data, filename) if is_compound_file(data) else parse_eml(data)


def _is_opened_record(classification: dict[str, Any]) -> bool:
    return (
        classification.get("by") == "code" and classification.get("reason") == ATTACHED_EMAIL_REASON
    )


def opened_record(document: Document) -> dict[str, Any] | None:
    """The record intake wrote when it opened the document as an attached email, whatever
    a person has set its type to since (a person's choice keeps the earlier one as
    `previous`). Its `attached_email` holds who wrote that email and its subject; a record
    written before that was kept has none until the email's next pass fills it in."""
    classification = document.classification
    while classification:
        if _is_opened_record(classification):
            return classification
        classification = classification.get("previous")
    return None


def was_opened(document: Document) -> bool:
    """Whether intake opened the document as an attached email."""
    return opened_record(document) is not None


def _attached_email_record(parsed: ParsedEmail) -> dict[str, str | None]:
    """Who wrote an attached email, kept with the record of opening it so the email's
    detail can say whose it is without reading the stored file again. An Outlook file
    may hold no internet address: the sender is then None, never made up."""
    sender = _held_text(parsed.sender).strip().lower()
    return {
        "sender": sender or None,
        "sender_name": _held_text(parsed.sender_name or "").strip() or None,
        "subject": _held_text(parsed.subject),
    }


def _with_attached_email(
    classification: dict[str, Any], record: dict[str, str | None]
) -> dict[str, Any]:
    """`classification` with `record` added to the opening record in its chain, copied so
    the column is written as a new value; everything else is kept as it was."""
    if _is_opened_record(classification):
        return {**classification, "attached_email": record}
    previous = classification.get("previous")
    if not previous:
        return classification
    return {**classification, "previous": _with_attached_email(previous, record)}


def _sender_words(parsed: ParsedEmail) -> str:
    """Who sent an attached email. An Outlook message file sent inside one Exchange
    organisation may hold no internet address, only a name: it is said so."""
    if not parsed.sender:
        if parsed.sender_name:
            return f"{parsed.sender_name} (no internet address in the file)"
        return "an unknown sender"
    return parsed.sender


def _attached_email_page(parsed: ParsedEmail) -> str:
    sender = _sender_words(parsed)
    if parsed.sender and parsed.sender_name:
        sender = f"{parsed.sender_name} <{parsed.sender}>"
    lines = [
        f"From: {sender}",
        f"To: {parsed.recipient or ''}",
        f"Date: {format_datetime(parsed.received_at) if parsed.dated else 'unknown'}",
        f"Subject: {parsed.subject}",
        "",
        parsed.body,
    ]
    return _held_text("\n".join(lines))


def _unreadable(document: Document) -> dict[str, str]:
    return _note(
        UNREADABLE,
        f"{document.filename} could not be opened as an email; it is kept as a document",
    )


def _parse_attached(
    document: Document, data: bytes, attention: list[dict[str, str]]
) -> ParsedEmail | None:
    """The attached email, or None with a note when the file cannot be read as one. A
    sender can attach anything under an .eml or .msg name, nested past what the parser
    can follow (RecursionError), damaged or not an email at all: that one file stays a
    document, and the rest of the email carries on."""
    try:
        return _parse_email_file(data, document.filename)
    except Exception as exc:  # one attached file must not stop the whole email
        log.warning(
            "could not open %s (document %s) as an email: %r", document.filename, document.id, exc
        )
        attention.append(_unreadable(document))
        return None


def _open_attached_emails(
    db: Session, email: InboundEmail, attention: list[dict[str, str]]
) -> None:
    """Take the attachments of an email attached to `email` (an internal referral that
    carries the broker's email as a file) as documents of `email`, so they are read like
    the email's own. Safe to run again: an attachment already among the email's documents,
    by its content, is not taken twice.

    Depth is counted from the attached emails no other attached email holds, so a run
    after the first does not open, as if at the top, an email that was too deep before.

    A stored file that cannot be read raises: the pass fails and a retry starts again
    here, where a note would let the email be placed with its documents never taken."""
    store = storage.get_store()
    by_sha = {d.sha256: d for d in email.documents}
    parsed: dict[uuid.UUID, ParsedEmail] = {}
    for document in email.documents:
        if not is_attached_email(document):
            continue
        found = _parse_attached(
            document, storage.verified(store, document.storage_key, document.sha256), attention
        )
        if found is not None:
            parsed[document.id] = found
    if not parsed:
        return
    held = {a.sha256 for p in parsed.values() for a in p.attachments}
    queue = [(d, 1) for d in email.documents if d.id in parsed and d.sha256 not in held]
    seen = {d.id for d, _ in queue}
    number = len(email.documents)
    total = sum(d.size_bytes for d in email.documents)

    while queue:
        document, depth = queue.pop(0)
        inner = parsed[document.id]
        attention.extend(_note(PARTLY_READ, note) for note in inner.notes)
        added: list[Document] = []
        omitted = 0
        for attachment in inner.attachments:
            child = by_sha.get(attachment.sha256)
            if child is None:
                if (
                    number >= isolation.MAX_ATTACHMENTS
                    or total + len(attachment.data) > isolation.MAX_EXPANDED
                ):
                    omitted += 1
                    continue
                number += 1
                total += len(attachment.data)
                child = _store_attachment(db, store, email, attachment, number)
                by_sha[child.sha256] = child
                added.append(child)
            if child.id in seen or not is_attached_email(child):
                continue
            if depth >= ATTACHED_EMAIL_DEPTH:
                attention.append(
                    _note(
                        TOO_DEEP,
                        f"{child.filename} was not opened: it sits more than three emails deep",
                    )
                )
                continue
            if child.id not in parsed:
                found = _parse_attached(child, attachment.data, attention)
                if found is None:
                    continue
                parsed[child.id] = found
            seen.add(child.id)
            queue.append((child, depth + 1))

        if omitted:
            attention.append(
                _note(
                    PARTLY_READ,
                    f"{document.filename}: {omitted} omitted at the combined reading limit",
                )
            )
        opened_now = not document.pages
        if not document.pages:
            document.pages.append(
                DocumentPage(
                    organisation_id=email.organisation_id,
                    page_number=1,
                    text=_attached_email_page(inner),
                )
            )
            document.page_count = 1
        if document.type == DocumentType.UNKNOWN and document.classification is None:
            document.type = DocumentType.OTHER
            document.classification = {
                "by": "code",
                "type": DocumentType.OTHER.value,
                "confidence": 1.0,
                "reason": ATTACHED_EMAIL_REASON,
                "attached_email": _attached_email_record(inner),
            }
            opened_now = True
        elif document.classification is not None:
            record = opened_record(document)
            if record is not None and "attached_email" not in record:
                document.classification = _with_attached_email(
                    document.classification, _attached_email_record(inner)
                )
        if added or opened_now:
            sender = _held_text(inner.sender)
            if added:
                taken = f"{len(added)} document(s) taken from it"
            elif omitted:
                taken = "no documents were taken from it"
            elif inner.attachments:
                taken = (
                    "no documents were taken from it: its attachments were already among the"
                    " email's documents"
                )
            else:
                taken = "no documents were taken from it: it has no attachments"
            if omitted:
                taken += f", {omitted} omitted at the combined reading limit"
            activity.record(
                db,
                organisation_id=email.organisation_id,
                action="email.attachment_opened",
                subject_type="inbound_email",
                subject_id=email.id,
                summary=(
                    f"Opened {document.filename}, an email from"
                    f" {_held_text(_sender_words(inner))}: {taken}"
                ),
                actor_type=ActorType.SYSTEM,
                actor_label=ACTOR,
                details={
                    "document_id": str(document.id),
                    "sender": sender,
                    "subject": _held_text(inner.subject),
                    "document_ids": [str(d.id) for d in added],
                    **({"omitted": omitted} if omitted else {}),
                },
            )
    db.flush()
    db.refresh(email, ["documents"])


# -- 2. read the email -------------------------------------------------------------


def match_address(
    db: Session, organisation_id: uuid.UUID, address: str
) -> tuple[Broker | None, Producer | None]:
    """The broker, and the producer when the address is a contact's, that a lower-cased
    email address is: a producer by address, else a broker by the address's domain."""
    if not address:
        return None, None
    producer = db.scalar(
        select(Producer).where(
            Producer.organisation_id == organisation_id,
            func.lower(Producer.email) == address,
        )
    )
    if producer is not None:
        return producer.broker, producer
    domain = address.rpartition("@")[2]
    broker = db.scalar(
        select(Broker).where(
            Broker.organisation_id == organisation_id,
            func.lower(Broker.email_domain) == domain,
        )
    )
    return broker, None


def match_sender(db: Session, email: InboundEmail) -> tuple[Broker | None, Producer | None]:
    """The broker, and the producer when the address is a contact's, that the email's
    sender is (`match_address`)."""
    return match_address(db, email.organisation_id, email.sender)


def attached_senders(email: InboundEmail) -> list[tuple[Document, dict[str, Any]]]:
    """Each attached email intake opened, in document order, with who wrote it as the
    opening record holds it (`opened_record`); empty for a record that holds none yet.
    Read from the records alone: no stored file is read."""
    found = []
    for document in email.documents:
        record = opened_record(document)
        if record is not None:
            found.append((document, dict(record.get("attached_email") or {})))
    return found


def _attached_contact(db: Session, email: InboundEmail, broker: Broker) -> Producer | None:
    """The one contact of `broker` who wrote an attached email intake opened, or None
    when none did or more than one did: a person named the broker, and the contact, and
    so the office, follows from who wrote the email that was passed on."""
    contacts: dict[uuid.UUID, Producer] = {}
    for _document, sender in attached_senders(email):
        _matched, producer = match_address(db, email.organisation_id, sender.get("sender") or "")
        if producer is not None and producer.broker_id == broker.id:
            contacts[producer.id] = producer
    return next(iter(contacts.values())) if len(contacts) == 1 else None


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

    broker, _ = match_sender(db, email)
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
    """Whether the original email, or an email attached to it that intake opened, carries
    the header of the real-business cases: a referral passes a case on as a file, as a
    forward passes it on inline. A sender writes the header, so it is honoured only on an
    email a person uploaded: the cases are rendered and uploaded by a person, and never
    reach the mailbox (A20). An Outlook message file carries it only in the internet
    headers it keeps (`msg.parse_msg`)."""
    if email.source != EmailSource.UPLOAD:
        return False
    store = storage.get_store()
    reader = isolation.email if get_settings().installed_org else parse_eml
    if reader(storage.verified(store, email.storage_key, email.sha256)).simulated:
        return True
    return any(
        _parse_email_file(storage.verified(store, d.storage_key, d.sha256), d.filename).simulated
        for d in email.documents
        if was_opened(d)
    )


UNKNOWN_INSURED = "Unknown insured"
LINES_ASSUMED = _note(
    "lines_assumed",
    "The email does not say which lines are wanted: general liability is assumed"
    " until a document says which",
)


def stated_name(entry: dict[str, Any]) -> tuple[str, list[str]]:
    given = str(entry.get("insured_name") or "").strip() or UNKNOWN_INSURED
    # The name as its column holds it (depth contract 13); the fact says if it was changed.
    spec = fields.INSURED.field("legal_name")
    name = str(fields.json_safe(given))[: spec.max_length if spec else 300].strip()
    name_flags = (
        []
        if name == given
        else ["The email gave a name that could not be held as given: check it against the email"]
    )
    return name, name_flags


def stated_facts(
    submission: Submission, decision: dict[str, Any], entry: dict[str, Any]
) -> list[Fact]:
    """What the email said is a fact too, until a document says it with evidence."""
    result: list[Fact] = []
    organisation_id = submission.organisation_id
    name, name_flags = stated_name(entry)
    valid = {line.value for line in Line}
    lines = [line for line in entry.get("lines", []) if line in valid]
    effective = _parse_date(entry.get("effective_date"))
    premiums, _ = _premiums(entry, lines)
    read = decision.get("previous") or decision
    version_read = f"{read.get('prompt_version')}+{read.get('model')}"
    stated: list[tuple[str, uuid.UUID, str, Any]] = [
        ("insured", submission.insured_id, "legal_name", name)
    ]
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
    # Earlier decisions recorded the whole entry as the person's.
    personal = decision.get("by") == "user" and not any(
        "given" in e for e in decision["submissions"]
    )
    for subject_type, subject_id, field, value in stated:
        version = None if personal or field in entry.get("given", []) else version_read
        result.append(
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
                source_user_id=None if version else decision.get("user_id"),
                confidence=round(float(read.get("confidence", 0.5)), 3) if version else 1,
                flags=name_flags if field == "legal_name" else [],
            )
        )
    return result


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
    name, _ = stated_name(entry)
    insured = Insured(id=uuid.uuid4(), organisation_id=organisation_id, legal_name=name)
    db.add(insured)
    db.flush()
    valid = {line.value for line in Line}
    lines = [line for line in entry.get("lines", []) if line in valid]
    effective = _parse_date(entry.get("effective_date"))
    premiums, unclear = _premiums(entry, lines)
    in_office = email.received_at.astimezone(clock.zone(db, organisation_id))
    submission = Submission(
        id=uuid.uuid4(),
        organisation_id=organisation_id,
        reference=next_reference(db, organisation_id, in_office.year),
        insured_id=insured.id,
        broker_id=broker.id,
        producer_id=producer.id if producer else None,
        # The office is read from the producer's (depth contract 4.1).
        office_id=producer.office_id if producer else None,
        # General liability is assumed if the email names
        # no line, until a document names the requested lines.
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
        attention=([] if lines else [LINES_ASSUMED]) + unclear,
    )
    submission.insured = insured
    submission.broker = broker
    submission.producer = producer
    db.add(submission)
    db.flush()

    db.add_all(stated_facts(submission, email.reading or {}, entry))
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


def _route(db: Session, email: InboundEmail, attention: list[dict[str, str]]) -> None:
    read = dict(email.reading or {})
    entries: list[dict[str, Any]] = [dict(e) for e in read.get("submissions", [])]
    documents = list(email.documents)

    if email.kind == EmailKind.NEW_SUBMISSION:
        if not any(link.role == EmailLinkRole.ORIGIN for link in email.links):
            broker, producer = match_sender(db, email)
            if read.get("broker_id"):
                broker = db.get(Broker, uuid.UUID(read["broker_id"]))
                producer = (
                    producer if producer and broker and producer.broker_id == broker.id else None
                )
                if producer is None and broker is not None:
                    producer = _attached_contact(db, email, broker)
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


def _distinct(attention: list[dict[str, str]]) -> list[dict[str, str]]:
    """The same problem with several documents is one line in the queue."""
    return list({(n["code"], n["message"]): n for n in attention}.values())


def _paper_read(db: Session, submission: Submission) -> None:
    """What was asked of the broker may have come, also where no value has changed."""
    told = listeners.Pending(
        "app.risk.ask:on_paper", submission.id, submission.organisation_id, None
    )
    listeners.queue(db, [told])


def process_email(db: Session, email: InboundEmail) -> None:
    """Work an email as far as it will go. Safe to run again."""
    attention: list[dict[str, str]] = []
    db.refresh(email, ["documents", "links"])
    # Once the email is placed its documents are settled; nothing new is given to it.
    if email.links:
        attention.extend(unseen_notes(email))
    else:
        attention.extend(n for n in email.attention if n["code"] == "unread_part")
        _open_attached_emails(db, email, attention)
        _sealed_files(email, attention)

    if email.kind == EmailKind.UNKNOWN:
        _read(db, email, attention)
    if email.kind == EmailKind.UNRELATED:
        # A model may read an email as unrelated because it could not see inside an
        # attached email; then a person is told. A person's own decision stands quietly.
        decided_by_person = (email.reading or {}).get("by") == "user"
        unseen = [n for n in attention if n["code"] in UNSEEN_NOTES]
        email.attention = [] if decided_by_person else _distinct(unseen)
        email.status = EmailStatus.NEEDS_REVIEW if email.attention else EmailStatus.UNRELATED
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
        _paper_read(db, link.submission)

    email.attention = _distinct(attention)
    if email.links:
        _settle_notes(db, email)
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
        entries = [dict(item) for item in previous.get("submissions", [])] or [{}]
        first = entries[0]
        given = []
        if insured_name:
            first["insured_name"] = insured_name
            given.append("legal_name")
        if lines:
            first["lines"] = [line.value for line in lines]
            given.append("lines")
        if effective_date:
            first["effective_date"] = effective_date.isoformat()
            given.append("effective_date")
        first["given"] = given
        decided["submissions"] = entries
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
        submission = db.get_one(Submission, document.submission_id)
        refresh_submission(db, submission)
        _paper_read(db, submission)
    if email is not None:
        process_email(db, email)
