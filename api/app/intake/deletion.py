"""Deleting a received email, at a person's request, with everything read from it.

For an email that should never have been taken in, for example one carrying real
data. The person who uploaded it may delete it, and so may a manager.

What goes:
- the email and every attachment, from the database and from object storage;
- a submission the email opened, with all its records and facts, and the documents
  other emails added to it;
- from a submission the email only followed up: the documents it brought, the facts
  read from them, and records that only those documents described;
- summaries and details of the corresponding activity events (`app.activity.redact`).
  Who did what and when stays. On a submission that stays, some entries about flags
  and insureds keep their words.

A new event records the deletion, who made it and why, without repeating the
email's sender, subject or contents.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Literal

from sqlalchemy import delete, func, or_, select, text, update
from sqlalchemy.orm import Session

from app import activity, decisions, enums, listeners, workflow
from app.agent import forgetting as agent_forgetting
from app.auth.permissions import Permission, has_permission
from app.enums import EmailLinkRole, EmailStatus, FactSource, FactStatus, Line, Stage
from app.followups import forgetting
from app.intake import apply, erasure, extraction_runs, notes, pipeline, review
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
    QuoteSnapshot,
    Score,
    Submission,
    SubmissionSummary,
    UnderlyingPolicy,
    User,
    Vehicle,
    VehicleGroup,
)
from app.outside.location_grades import ADDRESS_PARTS
from app.property import records
from app.storage import email_prefix
from app.triage import run as triage
from app.triage.score import without_words_of

DECIDED = (Stage.READY_FOR_RATING, *workflow.ENDED_STAGES)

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
    "vehicle_group": VehicleGroup,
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
    def changed(self) -> list[Submission]:
        owners = {d.submission_id for d in self.documents}
        return [s for s in self.followed_up if s.id in owners]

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


def score_effect(submission: Submission) -> Literal["again", "stays"] | None:
    if submission.stage in DECIDED:
        return "stays"
    return "again" if submission.stage in triage.SCORED_STAGES else None


def affected_facts(
    db: Session, submission: Submission, documents: set[uuid.UUID]
) -> tuple[list[Fact], list[Fact]]:
    gone: list[Fact] = []
    kept: list[Fact] = []
    for fact in db.scalars(
        select(Fact).where(
            Fact.organisation_id == submission.organisation_id, Fact.submission_id == submission.id
        )
    ):
        (gone if fact.document_id in documents else kept).append(fact)
    return gone, kept


def reviewed(submission: Submission, gone: list[Fact], kept: list[Fact]) -> int:
    supported = {submission.id, submission.insured_id, *(f.subject_id for f in kept)}
    return sum(
        f.status == FactStatus.CONFIRMED
        or (f.status == FactStatus.OVERRIDDEN and f.subject_id not in supported)
        for f in gone
    )


def name_after(
    db: Session, submission: Submission, gone: list[Fact], removed: set[uuid.UUID]
) -> str | None:
    if not any(f.field == "legal_name" and f.status != FactStatus.OVERRIDDEN for f in gone):
        return None
    for document, run in extraction_runs.read_from(db, submission):
        if document.id in removed:
            continue
        if name := extraction_runs.typed_values(run, document.type).get("insured.legal_name"):
            break
    else:
        _, entry = extraction_runs.opening_email(db, submission)
        name, _ = pipeline.stated_name(entry or {})
    return str(name) if name != submission.insured.legal_name else None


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
    org, kept = email.organisation_id, removal.changed
    opened = {s.id for s in removal.opened}
    affected = opened | {s.id for s in kept}
    own_documents = {d.id for d in removal.documents}
    keys: dict[str, str | None] = {email.storage_key: email.sha256}
    keys.update({d.storage_key: d.sha256 for d in [*removal.documents, *removal.other_documents]})

    _log_deletion(db, email, user, reason, removal, opened=opened, affected=affected)
    pending: list[listeners.Pending] = db.info.setdefault(listeners._PENDING, [])
    start = len(pending)
    filenames = [d.filename for d in removal.documents]
    for submission in kept:
        _remove_documents(db, submission, own_documents, filenames, user)
        _forget_words(db, submission, {str(d) for d in own_documents})
    _forget_work(db, email, keys, opened=opened, affected=affected)
    for key in keys:
        erasure.enqueue(db, org, email.id, "object", key)
    erasure.enqueue(db, org, email.id, "prefix", email_prefix(org, email.id))
    _delete_rows(db, email, removal, opened=opened, own_documents=own_documents)
    # The database's cascades went past the session: what stays is read again.
    db.expire_all()

    for submission in kept:
        extraction_runs.refresh_submission(db, submission)
        if triage.rerun_kept(db, submission):
            # The synchronous scoring already includes these changes, even removed rows
            # which can no longer appear in the new decision's basis.
            pending[start:] = [
                job
                for job in pending[start:]
                if job.target != "app.triage.run:on_facts" or job.submission_id != submission.id
            ]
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

    deletions = []
    for submission in kept or (None,):
        changed = submission is not None and submission.id in affected
        effect = score_effect(submission) if submission and changed else None
        words = "Deleted a received email"
        if opened:
            words += f" and the {len(opened)} submission(s) it opened"
        if changed:
            words += " and the documents it added"
        if effect == "stays":
            words += "; the stage and the score stay as they were decided"
        elif effect == "again":
            words += "; the score is worked out again without them"
        event = activity.record(
            db,
            organisation_id=org,
            action="email.deleted",
            subject_type="inbound_email",
            subject_id=email.id,
            submission_id=submission.id if submission else None,
            summary=words,
            user=user,
            details={
                "reason": reason,
                "submissions_deleted": [s.reference for s in removal.opened],
                "submissions_changed": [submission.reference] if submission and changed else [],
                "documents_deleted": len(all_documents),
                "facts_deleted": len(removed_facts),
            },
        )
        deletions.append(event.id)
    db.flush()

    # What the log already says about them is redacted; the events themselves stay.
    events = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.organisation_id == email.organisation_id,
            ActivityEvent.id.not_in(deletions),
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
    activity.redact(db, list(events), deletion_event_id=deletions[0], clear_submission=opened)


def _forget_words(db: Session, submission: Submission, documents: set[str]) -> None:
    org = submission.organisation_id
    for score in db.scalars(
        select(Score).where(Score.organisation_id == org, Score.submission_id == submission.id)
    ):
        score.factors = without_words_of(score.factors, documents)
    for snapshot in db.scalars(
        select(QuoteSnapshot).where(
            QuoteSnapshot.organisation_id == org, QuoteSnapshot.submission_id == submission.id
        )
    ):
        if held := snapshot.known.get("score"):
            clean = without_words_of(held["factors"], documents)
            snapshot.known = {**snapshot.known, "score": {**held, "factors": clean}}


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
    decided = select(Submission.id).where(
        Submission.organisation_id == org, Submission.stage.in_(DECIDED)
    )
    db.execute(
        delete(AiCheck).where(
            AiCheck.organisation_id == org,
            AiCheck.submission_id.in_(retained),
            AiCheck.finished_at.is_(None) | AiCheck.submission_id.not_in(decided),
        )
    )
    for model in (AgentRun, Draft, SubmissionSummary):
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


_TYPED = (
    "organisation_id",
    "submission_id",
    "subject_type",
    "subject_id",
    "field",
    "value",
    "reviewed_by_user_id",
    "reviewed_at",
    "estimated",
)
_LIMIT = "requested_coverage.excess.limit"


def _remove_documents(
    db: Session, submission: Submission, documents: set[uuid.UUID], filenames: list[str], by: User
) -> None:
    scope = (
        Fact.organisation_id == submission.organisation_id,
        Fact.submission_id == submission.id,
    )
    removed, kept = affected_facts(db, submission, documents)
    before = {(c["subject_id"], c["field"]): c for c in notes.changes(submission)}
    # To the decisions the values of a row that a person removed went then, not now.
    went = {
        f.subject_id
        for f in removed
        if (kind := _RECORDS.get(f.subject_type))
        and getattr(db.get_one(kind, f.subject_id), "removed_at", None)
    }
    db.execute(delete(Fact).where(*scope, Fact.document_id.in_(documents)))
    # A correction alone does not establish that a building belongs on this submission.
    supported = {f.subject_id for f in kept}
    for fact in kept:
        fact.flags = [
            flag for flag in fact.flags if not any(f"({name}) says " in flag for name in filenames)
        ]
    for fact in removed:
        if fact.status == FactStatus.OVERRIDDEN:
            db.add(
                Fact(
                    **{k: getattr(fact, k) for k in _TYPED},
                    source_type=FactSource.USER,
                    source_user_id=fact.reviewed_by_user_id,
                    status=FactStatus.CONFIRMED,
                    confidence=1,
                )
            )
        elif fact.field in _BROKER_IDS:
            _clear_value(db, submission, fact)
    lost = {f.field for f in removed}
    submission.attention = [
        a
        for a in submission.attention
        if not (
            a["code"] in ("office_not_matched", "retailer_not_matched")
            and lost.intersection(a["fields"])
        )
    ]
    # A schedule can precede the application or opening email that names the insured.
    if restored := name_after(db, submission, removed, documents):
        submission.insured.legal_name = restored
    supported.update(extraction_runs.apply_again(db, submission, documents))
    dropped = _drop_records(db, submission, removed, supported)
    # A first named insured now gone may have stood in the way of another.
    if any(f.subject_type == "named_insured" and f.subject_id in dropped for f in removed):
        extraction_runs.apply_again(db, submission, documents)
    current = {(f.subject_id, f.field): f for f in db.scalars(select(Fact).where(*scope))}
    decision, entry = extraction_runs.opening_email(db, submission)
    if entry:
        for fact in pipeline.stated_facts(submission, decision, entry):
            key = (fact.subject_id, fact.field)
            if fact.field in lost and key not in current:
                value = (
                    date.fromisoformat(fact.value) if fact.field == "effective_date" else fact.value
                )
                review.set_typed_value(db, fact, submission, value)
                db.add(fact)
                current[key] = fact
    missing = [f for f in removed if (f.subject_id, f.field) not in current]
    for fact in removed:
        if fact.subject_id in dropped:
            continue
        replacement = current.get((fact.subject_id, fact.field))
        if replacement is None:
            _clear_value(db, submission, fact)
        elif replacement.value == fact.value:
            continue
        if fact.subject_type == "location" and fact.field in ADDRESS_PARTS:
            location = db.get_one(Location, fact.subject_id)
            location.latitude = location.longitude = location.county = None
    if lost.intersection(("lines", _LIMIT)):
        _settle_lines(submission, current.get((submission.id, "lines")))
    decisions.facts_removed(db, [f for f in missing if f.subject_id not in went])
    db.flush()
    # A warning says what its value was before, and that may have stood in the papers that go.
    gone = {(str(f.subject_id), f.field): f.value for f in removed}
    stands = {(str(f.subject_id), f.field): f.value for f in current.values()}
    # So may the address of a premises that a person removed.
    places = [records.label(p) for p in submission.locations if p.id not in dropped]
    warnings = []
    for note in submission.attention:
        changed = []
        for change in note.get("changed") or []:
            place = change["subject_id"], change["field"]
            if place in gone:
                # What another paper or a person says too was changed by nobody.
                same = stands.get(place) == gone[place]
                who = {"user_id": str(by.id), "by": by.name}
                change = before.get(place) if same else change | who
                change = change and {**change, **dict.fromkeys(("read", "was"), "a deleted value")}
            changed += [change] if change else []
        if not any(note["message"].startswith(f"{place} ") for place in places):
            note = {**note, "message": records.without_address(note["message"])}
        warnings.append({**note, "changed": changed} if note.get("changed") else note)
    submission.attention = warnings
    db.flush()


def _drop_records(
    db: Session, submission: Submission, removed: list[Fact], supported: set[uuid.UUID]
) -> set[uuid.UUID]:
    touched: dict[str, set[uuid.UUID]] = {}
    for fact in removed:
        touched.setdefault(fact.subject_type, set()).add(fact.subject_id)
    dropped: set[uuid.UUID] = set()
    for kind, model in _RECORDS.items():
        for key in touched.get(kind, set()):
            row = db.get_one(model, key)
            if kind in ("building", "exposure") and row.location_id:
                touched.setdefault("location", set()).add(row.location_id)
            if key in supported or (
                kind == "location"
                and (
                    any(b.id not in dropped for b in row.buildings)
                    or any(
                        e.id not in dropped and e.location_id == key for e in submission.exposures
                    )
                )
            ):
                continue
            dropped.add(key)
            query = delete(model).where(
                model.organisation_id == submission.organisation_id, model.id == key
            )
            if hasattr(model, "removed_at"):
                query = query.where(model.removed_at.is_not_distinct_from(row.removed_at))
            db.execute(query)
    if dropped:
        db.execute(
            delete(Fact).where(
                Fact.organisation_id == submission.organisation_id,
                Fact.submission_id == submission.id,
                Fact.subject_id.in_(dropped),
            )
        )
    return dropped


def _settle_lines(submission: Submission, lines: Fact | None) -> None:
    submission.lines = lines.value if lines else [Line.GENERAL_LIABILITY.value]
    if not lines and not any(a["code"] == "lines_assumed" for a in submission.attention):
        submission.attention = [*submission.attention, pipeline.LINES_ASSUMED]
    if lines and (lines.source_type == FactSource.USER or lines.status == FactStatus.OVERRIDDEN):
        return
    if submission.requested_coverage.get("excess", {}).get("limit") is not None:
        apply.add_line(submission, Line.EXCESS)


def _clear_value(db: Session, submission: Submission, fact: Fact) -> None:
    if fact.subject_type == "submission" and fact.field.startswith("requested_coverage."):
        _, line, name = fact.field.split(".", 2)
        coverage = {k: dict(v) for k, v in (submission.requested_coverage or {}).items()}
        coverage.get(line, {}).pop(name, None)
        submission.requested_coverage = {k: v for k, v in coverage.items() if v}
        return
    if fact.subject_type == "submission" and fact.field in _BROKER_IDS:
        producer = submission.producer
        default = producer.office_id if producer and fact.field == "broker.office" else None
        setattr(submission, _BROKER_IDS[fact.field], default)
        return
    if fact.field.startswith("custom."):
        review.set_typed_value(db, fact, submission, None)
        return
    if fact.subject_type == "insured":
        record: Any = submission.insured
    elif fact.subject_type == "submission":
        record = submission
    else:
        record = db.get(_RECORDS[fact.subject_type], fact.subject_id)
    column = type(record).__table__.columns.get(fact.field)
    if fact.field == "legal_name":
        record.legal_name = pipeline.UNKNOWN_INSURED
    elif isinstance(record, ExposurePeriod) and fact.field == "kind":
        record.kind = enums.ExposurePeriodKind.NOT_STATED
    elif (
        column is not None
        and fact.field != "claim_number"
        and (column.nullable or isinstance(record, (Insured, Location)))
    ):
        setattr(record, fact.field, None if column.nullable else "")
    if fact.subject_type == "loss" and fact.field == "policy_period_start":
        record.policy_year = None
    if fact.field == "model_year":
        record.model_year_from = None
