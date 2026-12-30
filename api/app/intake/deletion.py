"""Deleting a received email, at a person's request, with everything read from it.

For an email that should never have been taken in, for example one carrying real
data. The person who uploaded it may delete it, and so may a manager.

What goes:
- the email and every attachment, from the database and from object storage;
- a submission the email opened, with all its records and facts, and the documents
  other emails added to it;
- from a submission the email only followed up: the documents it brought, the facts
  read from them, and records that only those documents described;
- what the activity log says about all of these. The events stay, so the trail of
  who did what and when survives, but their summaries and details are redacted
  (`app.activity.redact`, the one exception to the append-only log).

A new event records the deletion, who made it and why, without repeating the
email's sender, subject or contents.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import delete, func, or_, select, text, update
from sqlalchemy.orm import Session

from app import activity, decisions
from app.agent import forgetting as agent_forgetting
from app.auth.permissions import Permission, has_permission
from app.enums import EmailLinkRole, EmailStatus
from app.followups import forgetting
from app.intake import erasure
from app.intake.extraction_runs import refresh_submission
from app.models import (
    ActivityEvent,
    AgentRun,
    AiCheck,
    Building,
    Document,
    Draft,
    EmailSubmission,
    Exposure,
    ExposurePeriod,
    Fact,
    InboundEmail,
    Insured,
    Location,
    Loss,
    LossPeriod,
    NamedInsured,
    Outcome,
    OutsideDataResult,
    Submission,
    SubmissionSummary,
    UnderlyingPolicy,
    User,
    Vehicle,
)
from app.storage import email_prefix

# A broker value read from a document, and the column its match was kept in.
_BROKER_IDS = {"broker.office": "office_id", "broker.retailer": "retail_broker_id"}

# Records a document can create, which go when no fact describes them any more.
# Buildings before locations, so a location is judged after its buildings; exposures before
# locations too, since an exposure may name a premises.
_RECORDS: dict[str, type[Any]] = {
    "building": Building,
    "loss": Loss,
    "loss_period": LossPeriod,
    "exposure": Exposure,
    "exposure_period": ExposurePeriod,
    "underlying_policy": UnderlyingPolicy,
    "named_insured": NamedInsured,
    "vehicle": Vehicle,
    "location": Location,
}


@dataclass
class Plan:
    """What deleting an email would remove."""

    opened: list[Submission] = field(default_factory=list)
    followed_up: list[Submission] = field(default_factory=list)
    documents: list[Document] = field(default_factory=list)
    # Documents other emails added to a submission this email opened.
    other_documents: list[Document] = field(default_factory=list)

    linked: set[uuid.UUID] = field(default_factory=set)

    @property
    def other_email_ids(self) -> set[uuid.UUID]:
        return self.linked | {
            d.inbound_email_id for d in self.other_documents if d.inbound_email_id
        }


def refusal(user: User, email: InboundEmail) -> str | None:
    """Why `user` may not delete `email`, or None if they may."""
    if email.retention_hold:
        return "This email is on retention hold"
    if has_permission(user.role_keys, Permission.INTAKE_DELETE_ANY):
        return None
    uploader = email.uploaded_by_user_id == user.id
    if uploader and not has_permission(user.role_keys, Permission.INTAKE_MANAGE):
        return "Your role no longer allows you to delete emails"
    if not uploader:
        if email.uploaded_by is None:
            return (
                "Only an underwriting manager can delete an email that was not uploaded by a person"
            )
        return (
            f"Only {email.uploaded_by.name}, who uploaded this email, "
            "or an underwriting manager can delete it"
        )
    return None


def _linked(
    db: Session, org: uuid.UUID, email: uuid.UUID, opened: set[uuid.UUID]
) -> set[uuid.UUID]:
    return set(
        db.scalars(
            select(EmailSubmission.inbound_email_id).where(
                EmailSubmission.organisation_id == org,
                EmailSubmission.submission_id.in_(opened),
                EmailSubmission.inbound_email_id != email,
            )
        )
    )


def plan(db: Session, email: InboundEmail, *, lock: bool = False) -> Plan:
    result = Plan(documents=list(email.documents))
    for link in email.links:
        if link.role == EmailLinkRole.ORIGIN:
            result.opened.append(link.submission)
    opened = {s.id for s in result.opened}
    for link in email.links:
        if link.role == EmailLinkRole.FOLLOW_UP and link.submission_id not in opened:
            result.followed_up.append(link.submission)
    if lock:
        # A concurrent foreign-key insert must finish before this snapshot of
        # all linked messages and documents, or wait for the deletion.
        affected = opened | {s.id for s in result.followed_up}
        locked = set(
            db.scalars(
                select(Submission.id)
                .where(
                    Submission.organisation_id == email.organisation_id, Submission.id.in_(affected)
                )
                .order_by(Submission.id)
                .with_for_update()
            )
        )
        if locked != affected:
            raise Protected("The linked files changed or are unavailable")
    if opened:
        result.linked = _linked(db, email.organisation_id, email.id, opened)
        result.other_documents = list(
            db.scalars(
                select(Document).where(
                    Document.organisation_id == email.organisation_id,
                    Document.submission_id.in_(opened),
                    or_(
                        Document.inbound_email_id.is_(None),
                        Document.inbound_email_id != email.id,
                    ),
                )
            )
        )
    return result


def try_lock(db: Session, organisation_id: uuid.UUID) -> bool:
    """Take the organisation's intake lock (see app.intake.jobs) without waiting."""
    return bool(
        db.scalar(
            text("SELECT pg_try_advisory_xact_lock(hashtext(:key))"),
            {"key": f"intake:{organisation_id}"},
        )
    )


class Protected(ValueError):
    pass


def delete_email(
    db: Session,
    email: InboundEmail,
    user: User,
    reason: str,
    *,
    proof: dict[str, str | None] | None = None,
) -> list[str]:
    """Return the storage keys to remove after commit. Only their fingerprints and
    trusted content hashes go to independent recovery, never the paths.

    The order counts: every lock and refusal that decides whether the email may go comes
    before the first write, and the log before anything goes. The written work is cleared
    under locks of its own and adds files, so they are listed after it. The caller commits."""
    removal = _locked_plan(db, email, user)
    org, kept = email.organisation_id, removal.followed_up
    opened = {s.id for s in removal.opened}
    affected = opened | {s.id for s in kept}
    own_documents = {d.id for d in removal.documents}
    keys: dict[str, str | None] = {email.storage_key: email.sha256}
    keys.update({d.storage_key: d.sha256 for d in [*removal.documents, *removal.other_documents]})

    _log_deletion(db, email, user, reason, removal, opened=opened, affected=affected)
    filenames = [d.filename for d in removal.documents]
    for submission in kept:
        _remove_documents(db, submission, own_documents, filenames)
    _forget_work(db, email, keys, opened=opened, affected=affected)
    for key in keys:
        erasure.enqueue(db, org, email.id, "object", key)
    erasure.enqueue(db, org, email.id, "prefix", email_prefix(org, email.id))
    _delete_rows(db, email, removal, opened=opened, own_documents=own_documents)
    # The database's cascades went past the session: what stays is read again.
    db.expire_all()

    for submission in kept:
        refresh_submission(db, db.get_one(Submission, submission.id))
    if proof is not None:
        proof.update({erasure.fingerprint(key): value for key, value in keys.items()})
    return list(keys)


def _locked_plan(db: Session, email: InboundEmail, user: User) -> Plan:
    """What goes, with every row locked that decides whether it may. Raises Protected when
    any of it may not: another organisation's, on hold, or named by a recorded outcome.
    Nothing is written before it returns, so a new refusal and its lock belong here. The
    clean-up of written work takes locks of its own later."""
    db.refresh(email, with_for_update=True)
    if email.organisation_id != user.organisation_id or email.retention_hold:
        raise Protected("This email cannot be removed")
    removal = plan(db, email, lock=True)
    opened = {s.id for s in removal.opened}
    kept = removal.followed_up
    affected = opened | {s.id for s in kept}
    org = email.organisation_id
    if any(s.organisation_id != org for s in removal.opened + kept) or any(
        d.organisation_id != org for d in removal.documents + removal.other_documents
    ):
        raise Protected("Inconsistent email ownership")
    if affected:
        # A hold on another uploader's follow-up must protect it even if the
        # request is scoped to the current person's own inbox.
        mail = InboundEmail.__table__.alias()
        held = list(
            db.scalars(
                select(mail.c.retention_hold)
                .where(
                    mail.c.organisation_id == org,
                    mail.c.id.in_(removal.other_email_ids),
                )
                .order_by(mail.c.id)
                .with_for_update()
            )
        )
        if (
            len(held) != len(removal.other_email_ids)
            or any(held)
            or db.scalar(
                select(Outcome.id)
                .where(Outcome.organisation_id == org, Outcome.submission_id.in_(opened))
                .limit(1)
            )
        ):
            raise Protected("This deletion would remove protected records")
    return removal


def _log_deletion(
    db: Session,
    email: InboundEmail,
    user: User,
    reason: str,
    removal: Plan,
    *,
    opened: set[uuid.UUID],
    affected: set[uuid.UUID],
) -> None:
    """Record the deletion, and blank what the log says about everything that goes. The
    facts must still be there: they are counted, and their entries are found by them."""
    org, kept = email.organisation_id, removal.followed_up
    own_documents = {d.id for d in removal.documents}
    all_documents = own_documents | {d.id for d in removal.other_documents}
    removed_facts = set(
        db.scalars(
            select(Fact.id).where(
                Fact.organisation_id == org,
                or_(Fact.submission_id.in_(opened), Fact.document_id.in_(own_documents)),
            )
        )
    )

    # The record of the deletion. It names nothing the email said.
    event = activity.record(
        db,
        organisation_id=email.organisation_id,
        action="email.deleted",
        subject_type="inbound_email",
        subject_id=email.id,
        submission_id=kept[0].id if len(kept) == 1 else None,
        summary=(
            "Deleted a received email"
            + (f" and the {len(opened)} submission(s) it opened" if opened else "")
            + (" and the documents it added" if kept else "")
        ),
        user=user,
        details={
            "reason": reason,
            "submissions_deleted": [s.reference for s in removal.opened],
            "submissions_changed": [s.reference for s in kept],
            "documents_deleted": len(all_documents),
            "facts_deleted": len(removed_facts),
        },
    )
    db.flush()

    # What the log already says about them is redacted; the events themselves stay.
    events = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.organisation_id == email.organisation_id,
            ActivityEvent.id != event.id,
            or_(
                (ActivityEvent.subject_type == "inbound_email")
                & (ActivityEvent.subject_id == email.id),
                (ActivityEvent.subject_type == "document")
                & ActivityEvent.subject_id.in_(all_documents),
                (ActivityEvent.subject_type == "fact")
                & ActivityEvent.subject_id.in_(removed_facts),
                ActivityEvent.submission_id.in_(opened),
                ActivityEvent.submission_id.in_(affected) & ActivityEvent.action.like("agent.%"),
                ActivityEvent.details["inbound_email_id"].astext == str(email.id),
            ),
        )
    ).all()
    activity.redact(db, list(events), deletion_event_id=event.id, clear_submission=opened)


def _forget_work(
    db: Session,
    email: InboundEmail,
    keys: dict[str, str | None],
    *,
    opened: set[uuid.UUID],
    affected: set[uuid.UUID],
) -> None:
    """Take out what was written from the files and may quote them: follow-ups, agent runs,
    what their web search returned, drafts and summaries. Adds the runs' stored records to
    `keys`."""
    org = email.organisation_id
    # Follow-ups that name a deleted file lose it, before its rows go.
    forgetting.forget(db, org, affected)
    agent_forgetting.forget(db, org, affected, email_id=email.id, digests=keys)
    retained = affected - opened
    web_ids = select(AgentRun.web_result_id).where(
        AgentRun.organisation_id == org, AgentRun.submission_id.in_(retained)
    )
    db.execute(
        delete(OutsideDataResult).where(
            OutsideDataResult.organisation_id == org,
            OutsideDataResult.submission_id.in_(retained),
            OutsideDataResult.id.in_(web_ids),
        )
    )
    for model in (AiCheck, AgentRun, Draft, SubmissionSummary):
        db.execute(
            delete(model).where(model.organisation_id == org, model.submission_id.in_(retained))
        )


def _delete_rows(
    db: Session,
    email: InboundEmail,
    removal: Plan,
    *,
    opened: set[uuid.UUID],
    own_documents: set[uuid.UUID],
) -> None:
    """Delete the rows, the email's last, and mark the other emails whose submission went."""
    org = email.organisation_id
    # Database cascades remove each submission's records, facts, documents and runs.
    insured_ids = {s.insured_id for s in removal.opened}
    db.execute(delete(Fact).where(Fact.organisation_id == org, Fact.document_id.in_(own_documents)))
    db.execute(
        delete(Submission).where(Submission.organisation_id == org, Submission.id.in_(opened))
    )
    db.execute(
        delete(Document).where(Document.organisation_id == org, Document.id.in_(own_documents))
    )
    for insured_id in insured_ids:
        cases = Submission.__table__.alias()
        in_use = db.scalar(
            select(func.count())
            .select_from(cases)
            .where(cases.c.organisation_id == org, cases.c.insured_id == insured_id)
        )
        if not in_use:
            db.execute(
                delete(Insured).where(Insured.organisation_id == org, Insured.id == insured_id)
            )
    db.execute(
        update(InboundEmail)
        .where(InboundEmail.organisation_id == org, InboundEmail.id.in_(removal.other_email_ids))
        .values(
            status=EmailStatus.NEEDS_REVIEW,
            attention=[
                {
                    "code": "submission_deleted",
                    "message": "The submission this email added to was deleted with another email",
                }
            ],
        )
    )
    db.execute(
        delete(InboundEmail).where(InboundEmail.organisation_id == org, InboundEmail.id == email.id)
    )


def _remove_documents(
    db: Session, submission: Submission, documents: set[uuid.UUID], filenames: list[str]
) -> None:
    """Take out of a submission that stays what the deleted documents put into it."""
    facts = db.scalars(
        select(Fact).where(Fact.submission_id == submission.id, Fact.document_id.in_(documents))
    ).all()
    touched: dict[str, set[uuid.UUID]] = {}
    for fact in facts:
        touched.setdefault(fact.subject_type, set()).add(fact.subject_id)
        if fact.subject_type in ("insured", "submission"):
            _clear_value(db, submission, fact)
    # A decision that rested on a value the deleted documents gave may no longer hold.
    decisions.facts_removed(db, list(facts))
    db.execute(
        delete(Fact).where(Fact.submission_id == submission.id, Fact.document_id.in_(documents))
    )
    db.flush()

    # A record goes when the deleted documents were all that described it.
    for subject_type, model in _RECORDS.items():
        for record_id in touched.get(subject_type, set()):
            described = db.scalar(
                select(func.count())
                .select_from(Fact)
                .where(Fact.subject_type == subject_type, Fact.subject_id == record_id)
            )
            if not described:
                db.execute(delete(model).where(model.id == record_id))

    # Notes on other facts that quote what a deleted document said.
    if filenames:
        for fact in db.scalars(select(Fact).where(Fact.submission_id == submission.id)):
            kept_flags = [f for f in fact.flags if not any(name in f for name in filenames)]
            if kept_flags != fact.flags:
                fact.flags = kept_flags
    db.flush()


def _clear_value(db: Session, submission: Submission, fact: Fact) -> None:
    """Blank a value a deleted document set on the insured or the submission, where the
    record allows it to be empty. Required values (the insured's name, the lines) stay."""
    if fact.subject_type == "submission" and fact.field.startswith("requested_coverage."):
        _, line, name = fact.field.split(".", 2)
        coverage = {k: dict(v) for k, v in (submission.requested_coverage or {}).items()}
        coverage.get(line, {}).pop(name, None)
        submission.requested_coverage = {k: v for k, v in coverage.items() if v}
        return
    if fact.subject_type == "submission" and fact.field in _BROKER_IDS:
        # The office or retailer matched from the value goes with it.
        setattr(submission, _BROKER_IDS[fact.field], None)
        return
    record = submission.insured if fact.subject_type == "insured" else submission
    column = type(record).__table__.columns.get(fact.field)
    if column is not None and column.nullable:
        setattr(record, fact.field, None)
