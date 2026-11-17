"""Clearance on one submission (contract section 3, work order `m2a-clearance`).

`run` does what is missing, so it is safe to run again:

1. **The insured.** Compare it with every insured already known (one that has a
   submission received before this one). An exact match (same tax ID, same name) is
   recorded as the same insured by the system; a near match is a `same_insured` flag
   for a person (`matching`).
2. **Earlier submissions.** Link the same insured's submissions from the three years
   before this one (`submission_link`).
3. **Flags.** A duplicate: the same insured, the same broker, a line in common and an
   effective date within 60 days of an open or recently ended submission. A competing
   broker: the same insured, a line in common, another broker, the other still open.
4. **Renewal.** Marked when an earlier submission of the same insured ended bound and
   expires within 60 days of the new effective date, unless a person has set or cleared
   the mark.
5. **Cleared.** With no flag open, an extracted submission moves to "cleared", and the
   values clearance read are recorded as the basis of the decision.

It is run when a submission enters "extracted" (`on_stage`), again when the insured's
name, tax ID or address changes (`on_facts`), after a person resolves a flag, and by
the seed. Flags are only raised on the later of two submissions, so one clash gives one
flag. An open flag that no longer applies is withdrawn; a resolved one is never undone.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.orm import Session

from app import activity, decisions
from app.clearance import matching, wording
from app.enums import (
    ActorType,
    ClearanceKind,
    ClearanceResolution,
    DecisionKind,
    FactSource,
    FactStatus,
    FindingStatus,
    LinkRelation,
    Stage,
)
from app.models import (
    ActivityEvent,
    ClearanceFinding,
    Fact,
    Insured,
    Submission,
    SubmissionLink,
    User,
)
from app.workflow import moves
from app.workflow.core import ENDED_STAGES, OPEN_STAGES

ACTOR = "clearance"
PROVIDER_VERSION = "1"

# The insured's values a match rests on: a change to one runs clearance again.
MATCH_FIELDS = frozenset({"legal_name", "tax_id", "street", "city", "state", "postal_code"})
# A duplicate: effective dates this close, against an open submission or one that ended
# this long before the new one arrived.
DUPLICATE_DAYS = 60
RECENT_DAYS = 60
# Earlier submissions are linked from this far back.
LINK_DAYS = 3 * 365 + 1
# A renewal: the earlier policy expires this close to the new effective date.
RENEWAL_DAYS = 60

# Activity actions that record a person's decision on the renewal mark.
RENEWAL_MARKED = "submission.renewal_marked"
RENEWAL_CLEARED = "submission.renewal_cleared"

# Stages in which clearance still runs: after reading, before the submission has ended.
RUNS_IN = tuple(stage for stage in OPEN_STAGES if stage != Stage.RECEIVED)


def root_id(insured: Insured) -> uuid.UUID:
    """The insured this record is known to be (itself, when it is the first record)."""
    return insured.same_as_insured_id or insured.id


_ROOT: ColumnElement[uuid.UUID] = func.coalesce(Insured.same_as_insured_id, Insured.id)


def _before(submission: Submission) -> ColumnElement[bool]:
    """Submissions received before this one (by id when received at the same moment)."""
    return or_(
        Submission.received_at < submission.received_at,
        and_(Submission.received_at == submission.received_at, Submission.id < submission.id),
    )


def _log(
    db: Session,
    submission: Submission,
    action: str,
    summary: str,
    user: User | None,
    details: dict[str, Any] | None = None,
) -> None:
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action=action,
        subject_type="submission",
        subject_id=submission.id,
        submission_id=submission.id,
        summary=summary,
        user=user,
        actor_type=None if user else ActorType.SYSTEM,
        actor_label=None if user else ACTOR,
        details=details or {},
    )


def _lock(db: Session, submission: Submission) -> None:
    """One clearance run per submission at a time: listeners may start two at once."""
    db.execute(select(Submission.id).where(Submission.id == submission.id).with_for_update())


def run(db: Session, submission: Submission, user: User | None = None) -> None:
    """Run clearance on `submission`, doing only what is missing. `user` is the person
    whose action led to it (resolving a flag), or None for the system."""
    _lock(db, submission)
    db.refresh(submission)
    if submission.stage not in RUNS_IN:
        return
    _match_insured(db, submission)
    _link_earlier(db, submission)
    _raise_flags(db, submission)
    _mark_renewal(db, submission)
    _note_minimum(submission, missing_minimum(db, submission))
    clear_if_nothing_open(db, submission, user)
    db.flush()


# -- 1. the insured --------------------------------------------------------------------


def join_insured(db: Session, insured: Insured, other: Insured) -> uuid.UUID:
    """Record that `insured` is the insured `other` is: every record known to be the same
    as `insured` (its whole group) now points at `other`'s first record. Nothing is
    merged. Both groups are locked while they are joined."""
    old, new = root_id(insured), root_id(other)
    if old == new:
        return new
    group = (
        select(Insured)
        .where(
            Insured.organisation_id == insured.organisation_id,
            _ROOT.in_([old, new]),
        )
        .order_by(Insured.id)
        .with_for_update()
    )
    for member in db.scalars(group):
        if member.id == new:
            continue
        if root_id(member) == old:
            member.same_as_insured_id = new
    db.flush()
    return new


def _latest_submission(db: Session, insured: Insured, submission: Submission) -> Submission | None:
    return db.scalars(
        select(Submission)
        .where(
            Submission.organisation_id == submission.organisation_id,
            Submission.insured_id == insured.id,
            _before(submission),
        )
        .order_by(Submission.received_at.desc(), Submission.id.desc())
        .limit(1)
    ).first()


def open_findings(db: Session, submission: Submission) -> list[ClearanceFinding]:
    return list(
        db.scalars(
            select(ClearanceFinding)
            .where(
                ClearanceFinding.organisation_id == submission.organisation_id,
                ClearanceFinding.submission_id == submission.id,
                ClearanceFinding.status == FindingStatus.OPEN,
            )
            .order_by(ClearanceFinding.created_at, ClearanceFinding.id)
        )
    )


def _findings(db: Session, submission: Submission, kind: ClearanceKind) -> list[ClearanceFinding]:
    return list(
        db.scalars(
            select(ClearanceFinding)
            .where(
                ClearanceFinding.organisation_id == submission.organisation_id,
                ClearanceFinding.submission_id == submission.id,
                ClearanceFinding.kind == kind,
            )
            .order_by(ClearanceFinding.created_at, ClearanceFinding.id)
        )
    )


def _withdraw(db: Session, submission: Submission, finding: ClearanceFinding, why: str) -> None:
    """An open flag that no longer applies is taken away, and the log says so."""
    _log(
        db,
        submission,
        "clearance.flag_withdrawn",
        f"Clearance flag withdrawn: {why}",
        None,
        {"finding_id": str(finding.id), "kind": str(finding.kind), "basis": finding.basis},
    )
    db.delete(finding)


def _match_insured(db: Session, submission: Submission) -> None:
    insured = submission.insured
    mine = root_id(insured)
    known = select(Submission.insured_id).where(
        Submission.organisation_id == submission.organisation_id, _before(submission)
    )
    candidates = db.scalars(
        select(Insured)
        .where(
            Insured.organisation_id == submission.organisation_id,
            Insured.id.in_(known),
            _ROOT.not_in([mine]),
        )
        .order_by(Insured.id)
    ).all()
    best: dict[uuid.UUID, tuple[matching.Match, Insured]] = {}
    for candidate in candidates:
        match = matching.compare(insured, candidate)
        if match is None:
            continue
        root = root_id(candidate)
        held = best.get(root)
        if held is None or matching.strength_order(match) < matching.strength_order(held[0]):
            best[root] = (match, candidate)

    existing = _findings(db, submission, ClearanceKind.SAME_INSURED)
    roots_of: dict[uuid.UUID, uuid.UUID] = {}
    for finding in existing:
        if finding.other_insured_id is not None:
            recorded = db.get(Insured, finding.other_insured_id)
            if recorded is not None and recorded.organisation_id == submission.organisation_id:
                roots_of[finding.id] = root_id(recorded)

    def answered(root: uuid.UUID, match: matching.Match, candidate: Insured) -> bool:
        """A flag about this insured is open, or a person (or the system) has answered
        one about the same comparison."""
        for finding in existing:
            if roots_of.get(finding.id) != root:
                continue
            if finding.status == FindingStatus.OPEN:
                return True
            if matching.signature_of(finding.basis) == match.signature_with(insured, candidate):
                return True
        return False

    ordered = sorted(best.items(), key=lambda kv: (matching.strength_order(kv[1][0]), str(kv[0])))
    # The system records one exact match, when the insured is not yet known to be another.
    if insured.same_as_insured_id is None:
        for root, (match, other) in ordered:
            if match.strength != "exact" or answered(root, match, other):
                continue
            join_insured(db, insured, other)
            earlier = _latest_submission(db, other, submission)
            finding = ClearanceFinding(
                organisation_id=submission.organisation_id,
                submission_id=submission.id,
                kind=ClearanceKind.SAME_INSURED,
                other_submission_id=earlier.id if earlier else None,
                other_insured_id=other.id,
                basis=match.basis(insured, other),
                status=FindingStatus.RESOLVED,
                resolution=ClearanceResolution.SAME_INSURED,
                reason="Same tax ID and the same name",
                resolved_at=datetime.now(UTC),
            )
            db.add(finding)
            _log(
                db,
                submission,
                "clearance.same_insured_matched",
                f"Matched to an insured already known, {other.legal_name}: same tax ID and name",
                None,
                {"other_insured_id": str(other.id), "basis": finding.basis},
            )
            db.flush()
            mine = root
            break

    still_near: set[uuid.UUID] = set()
    for root, (match, other) in ordered:
        if root == mine:
            continue
        still_near.add(root)
        if answered(root, match, other):
            # An open flag shows what matches now.
            for finding in existing:
                if roots_of.get(finding.id) == root and finding.status == FindingStatus.OPEN:
                    finding.basis = match.basis(insured, other)
                    finding.other_insured_id = other.id
            continue
        earlier = _latest_submission(db, other, submission)
        finding = ClearanceFinding(
            organisation_id=submission.organisation_id,
            submission_id=submission.id,
            kind=ClearanceKind.SAME_INSURED,
            other_submission_id=earlier.id if earlier else None,
            other_insured_id=other.id,
            basis=match.basis(insured, other),
            status=FindingStatus.OPEN,
        )
        db.add(finding)
        db.flush()
        _log(
            db,
            submission,
            "clearance.flag_raised",
            f"Clearance flag: possibly the same insured as {other.legal_name}",
            None,
            {"finding_id": str(finding.id), "kind": "same_insured", "basis": finding.basis},
        )
    for finding in existing:
        if finding.status != FindingStatus.OPEN:
            continue
        about = roots_of.get(finding.id)
        if about is None or about == mine or about not in still_near:
            _withdraw(db, submission, finding, "the insureds no longer look alike")
    db.flush()


# -- 2. earlier submissions ------------------------------------------------------------


def same_insured_earlier(db: Session, submission: Submission) -> list[Submission]:
    """The same insured's submissions received before this one, newest first."""
    return list(
        db.scalars(
            select(Submission)
            .join(Insured, Insured.id == Submission.insured_id)
            .where(
                Submission.organisation_id == submission.organisation_id,
                _ROOT.in_([root_id(submission.insured)]),
                Submission.id != submission.id,
                _before(submission),
            )
            .order_by(Submission.received_at.desc(), Submission.id.desc())
        )
    )


def _link_earlier(db: Session, submission: Submission) -> None:
    since = submission.received_at - timedelta(days=LINK_DAYS)
    wanted = {s.id for s in same_insured_earlier(db, submission) if s.received_at >= since}
    links = db.scalars(
        select(SubmissionLink).where(
            SubmissionLink.organisation_id == submission.organisation_id,
            SubmissionLink.submission_id == submission.id,
        )
    )
    have = set()
    for link in links:
        if link.earlier_submission_id in wanted:
            have.add(link.earlier_submission_id)
        else:
            db.delete(link)
    for earlier_id in sorted(wanted - have):
        db.add(
            SubmissionLink(
                organisation_id=submission.organisation_id,
                submission_id=submission.id,
                earlier_submission_id=earlier_id,
                relation=LinkRelation.SAME_INSURED,
            )
        )
    db.flush()


# -- 3. duplicates and competing brokers -----------------------------------------------


def _days_apart(a: date | None, b: date | None) -> int | None:
    if a is None or b is None:
        return None
    return abs((a - b).days)


def incumbent_policy(submission: Submission, earlier: list[Submission]) -> Submission | None:
    """The bound policy whose broker is the incumbent (contract A-P4): the same insured's
    earlier submission that ended bound, shares a line with this one and expires within
    60 days of its effective date; the closest if several."""
    found = [
        (apart, s)
        for s in earlier
        if s.stage == Stage.BOUND
        and any(line in s.lines for line in submission.lines)
        and (apart := _days_apart(s.expiration_date, submission.effective_date)) is not None
        and apart <= RENEWAL_DAYS
    ]
    return min(found, key=lambda pair: (pair[0], str(pair[1].id)))[1] if found else None


def _incumbent_basis(policy: Submission) -> dict[str, Any]:
    return {
        "incumbent_broker": policy.broker.name,
        "incumbent_policy": policy.reference,
        "incumbent_expires": policy.expiration_date.isoformat() if policy.expiration_date else None,
    }


def _clash(
    submission: Submission, other: Submission, incumbent: Submission | None = None
) -> tuple[ClearanceKind, dict[str, Any]] | None:
    """Whether `other` (the same insured, received earlier) clashes with `submission`.
    `incumbent` is the bound policy whose broker is protected (contract A-C2), if any."""
    common = [line for line in submission.lines if line in other.lines]
    if not common:
        return None
    apart = _days_apart(submission.effective_date, other.effective_date)
    basis: dict[str, Any] = {
        "same_insured": "same_record" if other.insured_id == submission.insured_id else "linked",
        "lines": common,
        "this_broker": submission.broker.name,
        "other_broker": other.broker.name,
        "this_effective": submission.effective_date.isoformat()
        if submission.effective_date
        else None,
        "other_effective": other.effective_date.isoformat() if other.effective_date else None,
        "days_apart": apart,
        "other_reference": other.reference,
        "other_stage": other.stage.value,
    }
    if other.broker_id == submission.broker_id:
        recent = other.stage not in ENDED_STAGES or (
            other.stage_entered_at >= submission.received_at - timedelta(days=RECENT_DAYS)
        )
        # An effective date that is not known cannot rule a duplicate out: a person looks.
        if recent and (apart is None or apart <= DUPLICATE_DAYS):
            return ClearanceKind.DUPLICATE, basis
        return None
    if incumbent is not None and other.id == incumbent.id:
        # Another broker on the incumbent's expiring policy: protected, a person decides.
        return ClearanceKind.COMPETING_BROKER, {
            **basis, "incumbent": "other", **_incumbent_basis(incumbent)
        }  # fmt: skip
    if other.stage not in ENDED_STAGES:
        # Between two open submissions the incumbent's broker is protected, whoever
        # submitted first.
        if incumbent is not None and incumbent.broker_id in (
            submission.broker_id,
            other.broker_id,
        ):
            side = "this" if incumbent.broker_id == submission.broker_id else "other"
            basis = {**basis, "incumbent": side, **_incumbent_basis(incumbent)}
        return ClearanceKind.COMPETING_BROKER, basis
    return None


def _raise_flags(db: Session, submission: Submission) -> None:
    wanted: dict[tuple[ClearanceKind, uuid.UUID | None], dict[str, Any]] = {}
    earlier = same_insured_earlier(db, submission)
    incumbent = incumbent_policy(submission, earlier)
    for other in earlier:
        clash = _clash(submission, other, incumbent)
        if clash is not None:
            wanted[(clash[0], other.id)] = clash[1]
    existing = [
        f
        for kind in (ClearanceKind.DUPLICATE, ClearanceKind.COMPETING_BROKER)
        for f in _findings(db, submission, kind)
    ]
    have = {(f.kind, f.other_submission_id) for f in existing}
    for finding in existing:
        key = (finding.kind, finding.other_submission_id)
        if finding.status == FindingStatus.OPEN and key not in wanted:
            _withdraw(db, submission, finding, "the submissions no longer clash")
        elif finding.status == FindingStatus.OPEN:
            now = wanted.get(key)
            if now is not None and finding.basis != now:
                finding.basis = now  # an open flag shows what clashes now
    for (kind, other_id), basis in wanted.items():
        if (kind, other_id) in have:
            continue
        finding = ClearanceFinding(
            organisation_id=submission.organisation_id,
            submission_id=submission.id,
            kind=kind,
            other_submission_id=other_id,
            other_insured_id=None,
            basis=basis,
            status=FindingStatus.OPEN,
        )
        db.add(finding)
        db.flush()
        words = "a duplicate of" if kind == ClearanceKind.DUPLICATE else "a competing broker on"
        _log(
            db,
            submission,
            "clearance.flag_raised",
            f"Clearance flag: possibly {words} {basis['other_reference']}",
            None,
            {"finding_id": str(finding.id), "kind": kind.value, "basis": basis},
        )
    db.flush()


# -- 4. the renewal mark ---------------------------------------------------------------


def person_decided_renewal(db: Session, submission: Submission) -> bool:
    return (
        db.scalar(
            select(ActivityEvent.id)
            .where(
                ActivityEvent.organisation_id == submission.organisation_id,
                ActivityEvent.submission_id == submission.id,
                ActivityEvent.action.in_((RENEWAL_MARKED, RENEWAL_CLEARED)),
                ActivityEvent.actor_user_id.is_not(None),
            )
            .limit(1)
        )
        is not None
    )


def renewal_candidates(db: Session, submission: Submission) -> list[Submission]:
    """Linked earlier submissions that ended bound and expire within 60 days of the new
    effective date, closest first."""
    if submission.effective_date is None:
        return []
    linked = db.scalars(
        select(Submission)
        .join(SubmissionLink, SubmissionLink.earlier_submission_id == Submission.id)
        .where(
            SubmissionLink.organisation_id == submission.organisation_id,
            SubmissionLink.submission_id == submission.id,
            Submission.stage == Stage.BOUND,
        )
    ).all()
    found = [
        (apart, s)
        for s in linked
        if (apart := _days_apart(s.expiration_date, submission.effective_date)) is not None
        and apart <= RENEWAL_DAYS
    ]
    return [s for _, s in sorted(found, key=lambda pair: (pair[0], str(pair[1].id)))]


def write_renewal_fact(db: Session, submission: Submission, user: User | None) -> None:
    """The mark is a value rules can test: it has its fact, naming the person or the
    system that set it."""
    fact = db.scalar(
        select(Fact).where(
            Fact.organisation_id == submission.organisation_id,
            Fact.submission_id == submission.id,
            Fact.subject_type == "submission",
            Fact.subject_id == submission.id,
            Fact.field == "is_renewal",
        )
    )
    if fact is None:
        fact = Fact(
            organisation_id=submission.organisation_id,
            submission_id=submission.id,
            subject_type="submission",
            subject_id=submission.id,
            field="is_renewal",
            flags=[],
        )
        db.add(fact)
    now = datetime.now(UTC)
    fact.value = submission.is_renewal
    fact.confidence = Decimal(1)
    if user is None:
        fact.source_type = FactSource.PROVIDER
        fact.provider = ACTOR
        fact.provider_version = PROVIDER_VERSION
        fact.source_user_id = None
        fact.status = FactStatus.PROPOSED
        fact.reviewed_by_user_id = None
        fact.reviewed_at = None
    else:
        fact.source_type = FactSource.USER
        fact.provider = None
        fact.provider_version = None
        fact.source_user_id = user.id
        fact.status = FactStatus.CONFIRMED
        fact.reviewed_by_user_id = user.id
        fact.reviewed_at = now


def _mark_renewal(db: Session, submission: Submission) -> None:
    """The system's mark. Once a person has set or cleared it, it is theirs. After
    clearance it is only ever added; before, it follows what matching finds."""
    if person_decided_renewal(db, submission):
        return
    candidates = renewal_candidates(db, submission)
    still_open = submission.stage == Stage.EXTRACTED
    if not candidates:
        if submission.is_renewal and still_open:
            submission.is_renewal = False
            submission.renewal_of_submission_id = None
            write_renewal_fact(db, submission, None)
            _log(db, submission, RENEWAL_CLEARED,
                 "Renewal mark cleared: no bound earlier submission matches now", None)  # fmt: skip
            db.flush()
        return
    earlier = candidates[0]
    if submission.is_renewal and (
        not still_open or submission.renewal_of_submission_id == earlier.id
    ):
        return
    submission.is_renewal = True
    submission.renewal_of_submission_id = earlier.id
    write_renewal_fact(db, submission, None)
    _log(
        db,
        submission,
        RENEWAL_MARKED,
        f"Marked as a renewal of {earlier.reference}, bound, expiring"
        f" {wording.date_words(earlier.expiration_date) if earlier.expiration_date else 'unknown'}",
        None,
        {"renewal_of_submission_id": str(earlier.id)},
    )
    db.flush()


# -- 5. the qualifying submission (contract A-P1 to A-P3) ------------------------------

NOT_QUALIFYING = "not_qualifying"
# The name intake gives an insured when the email names none (`app.intake.pipeline`): a
# placeholder, not a named insured, although intake records it as a value.
INTAKE_PLACEHOLDER_NAME = "Unknown insured"
# The submission's own values that decide whether it qualifies: a change runs clearance.
QUALIFYING_FIELDS = frozenset({"effective_date", "lines"})


def missing_minimum(db: Session, submission: Submission) -> list[str]:
    """What a submission lacks to qualify for clearance, in words; empty if it qualifies.
    A named insured and the lines count only when a source gave them (a fact): intake's
    placeholder name and the line it assumes when the email names none do not."""
    insured = submission.insured
    given = [
        (row[0], row[1], row[2])
        for row in db.execute(
            select(Fact.subject_type, Fact.field, Fact.value).where(
                Fact.organisation_id == submission.organisation_id,
                Fact.submission_id == submission.id,
                or_(
                    and_(
                        Fact.subject_type == "insured",
                        Fact.subject_id == insured.id,
                        Fact.field == "legal_name",
                    ),
                    and_(
                        Fact.subject_type == "submission",
                        Fact.subject_id == submission.id,
                        Fact.field == "lines",
                    ),
                ),
            )
        ).all()
    ]
    named = any(
        subject == "insured" and str(value or "").strip() not in ("", INTAKE_PLACEHOLDER_NAME)
        for subject, _, value in given
    )
    stated = any(subject == "submission" and value for subject, _, value in given)
    missing = []
    if not named or (insured.legal_name or "").strip() in ("", INTAKE_PLACEHOLDER_NAME):
        missing.append("named insured")
    if not all((insured.street, insured.city, insured.state, insured.postal_code)):
        missing.append("mailing address")
    if submission.effective_date is None:
        missing.append("effective date")
    if not stated or not submission.lines:
        missing.append("lines stated by the broker")
    return missing


def _note_minimum(submission: Submission, missing: list[str]) -> None:
    """Keep the `not_qualifying` attention item in step with what is missing."""
    others = [a for a in submission.attention if a.get("code") != NOT_QUALIFYING]
    if missing:
        others.append(
            {
                "code": NOT_QUALIFYING,
                "severity": "warning",
                "message": "Not a qualifying submission: no " + ", no ".join(missing),
                "fields": [],
                "missing": missing,
            }
        )
    if others != submission.attention:
        submission.attention = others


def qualifies(submission: Submission) -> bool:
    """As clearance last found it (the attention item), without asking the database."""
    return not any(a.get("code") == NOT_QUALIFYING for a in submission.attention)


# -- 6. cleared ------------------------------------------------------------------------

# The values clearance read, recorded when it completes (contract P19).
_READS_INSURED = ("legal_name", "tax_id", "street", "city", "state", "postal_code")
_READS_SUBMISSION = ("lines", "effective_date")


def clear_if_nothing_open(
    db: Session, submission: Submission, user: User | None, without_minimum: str | None = None
) -> bool:
    """Move an extracted submission with no open flag to "cleared", if it qualifies or a
    person clears it without the minimum (`without_minimum` is their reason). True if it
    moved."""
    if submission.stage != Stage.EXTRACTED or open_findings(db, submission):
        return False
    if without_minimum is None and not qualifies(submission):
        return False
    resolved = db.scalar(
        select(func.count())
        .select_from(ClearanceFinding)
        .where(
            ClearanceFinding.organisation_id == submission.organisation_id,
            ClearanceFinding.submission_id == submission.id,
            ClearanceFinding.status == FindingStatus.RESOLVED,
            ClearanceFinding.resolved_by_user_id.is_not(None),
        )
    )
    reason = (
        "nothing to flag"
        if not resolved
        else f"{resolved} flag{'' if resolved == 1 else 's'} resolved by a person"
    )
    if without_minimum is not None:
        reason = f"without the minimum: {without_minimum}"
    moves.move_stage(db, submission, Stage.CLEARED, user=user, actor_label=ACTOR, reason=reason)
    reads = [("insured", submission.insured_id, f) for f in _READS_INSURED] + [
        ("submission", submission.id, f) for f in _READS_SUBMISSION
    ]
    decisions.record_basis(db, submission, DecisionKind.CLEARANCE, reads, user)
    db.flush()
    return True


# -- listeners -------------------------------------------------------------------------


def on_stage(db: Session, submission: Submission, move: moves.Move) -> None:
    """Listener (`STAGE_LISTENERS`): clearance runs when a submission enters extracted."""
    if move.moved_to == Stage.EXTRACTED:
        run(db, submission)


def on_facts(db: Session, submission: Submission, changes: list[decisions.FactChange]) -> None:
    """Listener (`FACT_LISTENERS`): run again when the insured's name, tax ID or address
    changes, or the effective date or lines (whether it qualifies), once it has been read."""
    if any(
        c.value_changed
        and (
            (c.subject_type == "insured" and c.field in MATCH_FIELDS)
            or (c.subject_type == "submission" and c.field in QUALIFYING_FIELDS)
        )
        for c in changes
    ):
        run(db, submission)
