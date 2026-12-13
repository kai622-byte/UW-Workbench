"""Actions at clearance: resolving a flag, setting or clearing the renewal mark, broker of
record letters, escalating and revoking a clearance, and deciding a sanctions match.

A flag is resolved by a person with a reason (contract section 3):

- possibly the same insured: the same insured (the record is joined to the one already
  known; nothing is merged and no earlier value is confirmed), or not the same;
- a duplicate: carry on, or block this one as a duplicate;
- a competing broker: this one proceeds (the other ends as blocked), the other proceeds
  (this one ends as blocked), or carry on with both.

When the last open flag on an extracted submission is resolved without ending it,
clearance runs again (a same-insured answer may raise a duplicate) and, with nothing
left open, the submission moves to "cleared".

The depth lane (whole-path 10.3, B1 and B2; depth contract section 3): a choice that
displaces the incumbent's or the cleared broker waits for an effective broker of record
letter (`app.clearance.letters.waits_for`); a cleared submission kept alive without
substance is escalated by a person with `clearance:resolve`, and revoked, or left, by a
person with `clearance:revoke`; a possible sanctions match is decided by a person.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, object_session

from app import activity
from app.auth.permissions import Permission
from app.enums import (
    ClearanceKind,
    ClearanceResolution,
    FindingStatus,
    SanctionsResolution,
    Stage,
)
from app.models import (
    Broker,
    BrokerOfRecordLetter,
    ClearanceFinding,
    Document,
    Insured,
    OutsideFinding,
    Submission,
    User,
)
from app.workflow.core import ENDED_STAGES, Action

RESOLVE = Action(
    "resolve_clearance",
    "Resolve clearance flag",
    Permission.CLEARANCE_RESOLVE,
    needs_person=True,
)
CLEAR_WITHOUT_MINIMUM = Action(
    "clear_without_minimum",
    "Clear without the minimum, with a reason",
    Permission.CLEARANCE_RESOLVE,
    needs_person=True,
)
SET_RENEWAL = Action(
    "set_renewal", "Mark or unmark as a renewal", Permission.CLEARANCE_RESOLVE, needs_person=True
)
RECORD_LETTER = Action(
    "record_letter",
    "Record a broker of record letter",
    Permission.CLEARANCE_RESOLVE,
    needs_person=True,
)
REJECT_LETTER = Action(
    "reject_letter",
    "Reject a broker of record letter",
    Permission.CLEARANCE_RESOLVE,
    needs_person=True,
)
RECORD_RESCISSION = Action(
    "record_rescission",
    "Record a rescinding letter",
    Permission.CLEARANCE_RESOLVE,
    needs_person=True,
)
ESCALATE = Action(
    "escalate_clearance",
    "Escalate the clearance, with a reason",
    Permission.CLEARANCE_RESOLVE,
    needs_person=True,
)
REVOKE = Action(
    "revoke_clearance",
    "Revoke the clearance, with a reason",
    Permission.CLEARANCE_REVOKE,
    needs_person=True,
)
RESTORE = Action(
    "restore_clearance",
    "Restore a revoked clearance, with a reason",
    Permission.CLEARANCE_REVOKE,
    needs_person=True,
)
RESOLVE_SANCTIONS = Action(
    "resolve_sanctions_match",
    "Decide a possible sanctions match",
    Permission.CLEARANCE_RESOLVE,
    needs_person=True,
)

# A flag is resolved where the submission stands, from extracted to in review (contract
# section 3, amendment 1 A-C6): a flag found after clearance (the insured's values
# changed) is resolved like any other, beside the attention item that names the
# clearance decision. Not once the submission is ready for rating. The renewal mark can
# be changed over the same stages.
_RESOLVABLE = (Stage.EXTRACTED, Stage.CLEARED, Stage.TRIAGED, Stage.IN_REVIEW)
_RENEWAL_STAGES = _RESOLVABLE


class Refused(ValueError):
    """Why a resolution cannot be made, in words for the person who tried."""


def _has_open_flag(submission: Submission) -> bool:
    db = object_session(submission)
    if db is None:
        return False
    return (
        db.scalar(
            select(ClearanceFinding.id)
            .where(
                ClearanceFinding.organisation_id == submission.organisation_id,
                ClearanceFinding.submission_id == submission.id,
                ClearanceFinding.status == FindingStatus.OPEN,
                # Held as too early waits on its day, not on a person.
                ClearanceFinding.kind != ClearanceKind.TOO_EARLY,
            )
            .limit(1)
        )
        is not None
    )


def actions(submission: Submission) -> list[Action]:
    found = []
    from app.clearance import engine, letters, sanctions, window

    open_flag = submission.stage in _RESOLVABLE and _has_open_flag(submission)
    if open_flag:
        found.append(RESOLVE)
    # Not qualifying and nothing else in the way (contract amendment 1, A-P3).
    if submission.stage == Stage.EXTRACTED and not open_flag and not engine.qualifies(submission):
        found.append(CLEAR_WITHOUT_MINIMUM)
    if submission.stage in _RENEWAL_STAGES:
        found.append(SET_RENEWAL)
    db = object_session(submission)
    if db is None or submission.stage not in _RESOLVABLE:
        return found
    if letters.documents(db, submission):
        found.append(RECORD_LETTER)
    if letters.pending_here(db, submission):
        found += [REJECT_LETTER, RECORD_RESCISSION]
    # Escalated while the clearance holds (whole-path B2); revoked once escalated.
    from app import clock

    # Only a clearance that still holds the insured: not lapsed, not revoked.
    holding = (
        submission.stage in window.HOLDING
        and submission.cleared_until is not None
        and window.holds_insured(submission, clock.today(db, submission.organisation_id))
    )
    if holding and submission.clearance_escalated_at is None:
        found.append(ESCALATE)
    if holding and submission.clearance_escalated_at is not None:
        found.append(REVOKE)
    if submission.stage in window.HOLDING and window.is_revoked(submission):
        found.append(RESTORE)
    if sanctions.undecided(db, submission):  # a match to decide, not merely unscreened
        found.append(RESOLVE_SANCTIONS)
    return found


def _log(
    db: Session,
    submission: Submission,
    user: User,
    action: str,
    summary: str,
    details: dict[str, object],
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
        details=details,
    )


def _resolve(
    finding: ClearanceFinding, resolution: ClearanceResolution, reason: str, user: User | None
) -> None:
    finding.status = FindingStatus.RESOLVED
    finding.resolution = resolution
    finding.reason = reason
    finding.resolved_by_user_id = user.id if user else None
    finding.resolved_at = datetime.now(UTC)


def resolution_waits_for(
    db: Session,
    submission: Submission,
    finding: ClearanceFinding,
    resolution: ClearanceResolution,
    other: Submission | None,
    today: date,
) -> str | None:
    """The same refusal on the choice and when the person takes it under a lock."""
    # The incumbent keeps the account against its own bound policy (contract A-C2):
    # "the other proceeds" stands although that policy has ended.
    incumbent_is_other = finding.basis.get("incumbent") == "other"
    if (
        resolution == ClearanceResolution.THE_OTHER_PROCEEDS
        and other is not None
        and other.stage in ENDED_STAGES
        and not incumbent_is_other
    ):
        return (
            f"{other.reference} has ended ({other.stage.value.replace('_', ' ')}):"
            " carry on, or let this one proceed"
        )
    if resolution == ClearanceResolution.THIS_ONE_PROCEEDS:
        if other is None:
            return "The other submission no longer exists"
        if other.stage == Stage.READY_FOR_RATING:
            return (
                f"{other.reference} is already ready for rating: carry on, or let the other proceed"
            )
    # Displacing the incumbent's or the cleared broker needs an effective broker of record
    # letter (whole-path 10.3, B1).
    from app.clearance import letters

    return letters.waits_for(db, submission, finding, resolution, other, today)


def resolve_clearance(
    db: Session,
    submission: Submission,
    finding: ClearanceFinding,
    resolution: ClearanceResolution,
    reason: str,
    user: User,
) -> None:
    """Resolve one open flag on `submission` as `user`. Raises `Refused`."""
    from app.clearance import engine, wording
    from app.workflow import moves

    reason = reason.strip()
    if not reason:
        raise Refused("A reason is required")
    if finding.status != FindingStatus.OPEN:
        raise Refused("This flag has already been resolved")
    kind = ClearanceKind(finding.kind)
    if kind == ClearanceKind.TOO_EARLY:
        raise Refused(
            "Held until the window opens on"
            f" {wording.date_words(date.fromisoformat(finding.basis['opens_on']))}: it is"
            " cleared then if nothing else is open"
        )
    allowed = [choice for choice, _ in wording.CHOICES[kind]]
    if resolution not in allowed:
        words = ", ".join(wording.RESOLUTION_LABELS[c].lower() for c in allowed)
        raise Refused(f"This flag is resolved with one of: {words}")
    other = db.get(Submission, finding.other_submission_id) if finding.other_submission_id else None
    if other is not None and other.organisation_id != submission.organisation_id:
        other = None
    if other is not None:
        # Checked as it stands now, under a lock: it may have moved on since the flag.
        db.execute(select(Submission.id).where(Submission.id == other.id).with_for_update())
        db.refresh(other)
    from app import clock

    waiting = resolution_waits_for(
        db, submission, finding, resolution, other, clock.today(db, submission.organisation_id)
    )
    if waiting is not None:
        raise Refused(waiting)

    label = wording.RESOLUTION_LABELS[resolution]
    _resolve(finding, resolution, reason, user)
    _log(
        db,
        submission,
        user,
        "clearance.flag_resolved",
        f"Clearance flag resolved: {label.lower()}: {reason}",
        {
            "finding_id": str(finding.id),
            "kind": kind.value,
            "resolution": resolution.value,
            "reason": reason,
            "other_submission_id": str(other.id) if other else None,
        },
    )

    if resolution == ClearanceResolution.SAME_INSURED and finding.other_insured_id:
        known = db.get(Insured, finding.other_insured_id)
        if known is not None:
            engine.join_insured(db, submission.insured, known)
            _log(
                db,
                submission,
                user,
                "clearance.same_insured_confirmed",
                f"Recorded as the same insured as {known.legal_name}",
                {"other_insured_id": str(known.id)},
            )
    elif resolution in (
        ClearanceResolution.BLOCKED_AS_DUPLICATE,
        ClearanceResolution.THE_OTHER_PROCEEDS,
    ):
        why = (
            f"a duplicate of {other.reference}"
            if other and kind == ClearanceKind.DUPLICATE
            else f"the same retailer through another wholesaler as {other.reference}"
            if other and kind == ClearanceKind.SECOND_WHOLESALER
            else f"{other.reference} proceeds"
            if other
            else label.lower()
        )
        moves.move_stage(db, submission, Stage.BLOCKED, user=user, reason=f"{why}: {reason}")
    elif resolution == ClearanceResolution.THIS_ONE_PROCEEDS and other is not None:
        if other.stage not in ENDED_STAGES:
            moves.move_stage(
                db,
                other,
                Stage.BLOCKED,
                user=user,
                reason=f"{submission.reference} proceeds: {reason}",
            )
        # A flag on the other submission about this one is answered by the same choice.
        for mirror in db.scalars(
            select(ClearanceFinding).where(
                ClearanceFinding.organisation_id == submission.organisation_id,
                ClearanceFinding.submission_id == other.id,
                ClearanceFinding.other_submission_id == submission.id,
                ClearanceFinding.status == FindingStatus.OPEN,
            )
        ):
            _resolve(mirror, ClearanceResolution.THE_OTHER_PROCEEDS, reason, user)
    db.flush()

    if submission.stage not in ENDED_STAGES:
        # A same-insured answer may raise a duplicate; with nothing open, it is cleared.
        engine.run(db, submission, user)


def set_renewal(
    db: Session,
    submission: Submission,
    is_renewal: bool,
    renewal_of: Submission | None,
    reason: str | None,
    user: User,
) -> None:
    """Set or clear the renewal mark as `user`, naming the earlier submission renewed.
    Raises `Refused` if that is not one of the same insured's earlier submissions."""
    from app.clearance import engine

    reason = (reason or "").strip() or None
    if is_renewal:
        linked = {s.id for s in engine.same_insured_earlier(db, submission)}
        if renewal_of is None:
            found = engine.renewal_candidates(db, submission)
            renewal_of = found[0] if found else None
        elif renewal_of.id not in linked:
            raise Refused("A renewal renews one of the same insured's earlier submissions")
    else:
        renewal_of = None
    if submission.is_renewal == is_renewal and (
        submission.renewal_of_submission_id == (renewal_of.id if renewal_of else None)
    ):
        raise Refused("The renewal mark is already set that way")
    submission.is_renewal = is_renewal
    submission.renewal_of_submission_id = renewal_of.id if renewal_of else None
    engine.write_renewal_fact(db, submission, user)
    if is_renewal:
        summary = "Marked as a renewal" + (f" of {renewal_of.reference}" if renewal_of else "")
    else:
        summary = "Renewal mark cleared"
    _log(
        db,
        submission,
        user,
        engine.RENEWAL_MARKED if is_renewal else engine.RENEWAL_CLEARED,
        f"{summary}: {reason}" if reason else summary,
        {
            "renewal_of_submission_id": str(renewal_of.id) if renewal_of else None,
            **({"reason": reason} if reason else {}),
        },
    )
    db.flush()


def clear_without_minimum(db: Session, submission: Submission, reason: str, user: User) -> None:
    """Clear a submission that lacks the minimum, as `user`, with a reason (contract
    amendment 1, A-P3). Raises `Refused`."""
    from app.clearance import engine

    reason = reason.strip()
    if not reason:
        raise Refused("A reason is required")
    missing = engine.missing_minimum(db, submission)
    if not missing:
        raise Refused("This submission qualifies: it is cleared without an override")
    _log(
        db,
        submission,
        user,
        "clearance.cleared_without_minimum",
        f"Cleared without the minimum (no {', no '.join(missing)}): {reason}",
        {"missing": missing, "reason": reason},
    )
    if not engine.clear_if_nothing_open(db, submission, user, without_minimum=reason):
        raise Refused("A clearance flag is still open: resolve it first")
    db.flush()


# -- broker of record letters (whole-path 10.3, B1) ----------------------------------------


def record_letter(
    db: Session,
    submission: Submission,
    user: User,
    *,
    document: Document,
    on_letterhead: bool,
    signed: bool,
    signed_by: str | None,
    signer_title: str | None,
    letter_date: date | None,
    received_on: date | None,
    lines: list[str],
    from_broker: Broker | None,
) -> BrokerOfRecordLetter:
    from app.clearance import letters
    from app.enums import Line

    try:
        return letters.record_letter(
            db,
            submission,
            user,
            document=document,
            on_letterhead=on_letterhead,
            signed=signed,
            signed_by=signed_by,
            signer_title=signer_title,
            letter_date=letter_date,
            received_on=received_on,
            lines=[Line(x) for x in lines],
            from_broker=from_broker,
        )
    except letters.Refused as exc:
        raise Refused(str(exc)) from exc


def reject_letter(
    db: Session, submission: Submission, letter: BrokerOfRecordLetter, reason: str, user: User
) -> None:
    from app.clearance import letters

    if letter.submission_id != submission.id:
        raise Refused("The letter is on another file")
    try:
        letters.reject_letter(db, submission, letter, reason, user)
    except letters.Refused as exc:
        raise Refused(str(exc)) from exc


def record_rescission(
    db: Session,
    submission: Submission,
    letter: BrokerOfRecordLetter,
    document: Document,
    received_on: date,
    user: User,
) -> None:
    from app.clearance import letters

    if letter.submission_id != submission.id:
        raise Refused("The letter is on another file")
    try:
        letters.record_rescission(db, submission, letter, document, received_on, user)
    except letters.Refused as exc:
        raise Refused(str(exc)) from exc


# -- escalating and revoking a clearance (whole-path 10.3, B2) -----------------------------


def escalate_clearance(db: Session, submission: Submission, reason: str, user: User) -> None:
    """A person says the clearance is kept alive without substance, with a reason. Whether
    a reply is substantial is their judgement, never the system's. Raises `Refused`."""
    reason = reason.strip()
    if not reason:
        raise Refused("A reason is required")
    if submission.clearance_escalated_at is not None:
        raise Refused("The clearance has already been escalated")
    submission.clearance_escalated_at = datetime.now(UTC)
    submission.clearance_escalated_by_user_id = user.id
    submission.clearance_escalation_reason = reason
    _log(
        db,
        submission,
        user,
        "clearance.escalated",
        f"Clearance escalated, kept alive without substance: {reason}",
        {"reason": reason},
    )
    db.flush()


def revoke_clearance(db: Session, submission: Submission, reason: str, user: User) -> None:
    """Revoke an escalated clearance, with a reason. The submission stays open, says so,
    and no longer holds the insured; nothing ends it. Raises `Refused`."""
    from app import clock
    from app.clearance import window

    reason = reason.strip()
    if not reason:
        raise Refused("A reason is required")
    if submission.clearance_escalated_at is None:
        raise Refused("Only an escalated clearance is revoked")
    if submission.clearance_revoked_at is not None:
        raise Refused("The clearance has already been revoked")
    submission.clearance_revoked_at = datetime.now(UTC)
    submission.clearance_revoked_by_user_id = user.id
    submission.clearance_revocation_reason = reason
    _log(
        db,
        submission,
        user,
        "clearance.revoked",
        f"Clearance revoked: {reason}. It stays open and no longer holds the insured",
        {"reason": reason},
    )
    db.flush()
    window.release(db, submission, clock.today(db, submission.organisation_id))


def restore_clearance(db: Session, submission: Submission, reason: str, user: User) -> None:
    """Undo a revocation only while the insured is still available to this broker."""
    from app import clock
    from app.clearance import engine, window

    reason = reason.strip()
    if not reason:
        raise Refused("A reason is required")
    if submission.stage not in window.HOLDING or not window.is_revoked(submission):
        raise Refused("Only a revoked clearance can be restored")
    if engine.open_findings(db, submission):
        raise Refused("Resolve the open clearance flags first")
    today = clock.today(db, submission.organisation_id)
    holder = window.held_by_another(db, submission, today)
    if holder is not None:
        raise Refused(f"{holder.reference} holds the insured for another broker")
    submission.clearance_revoked_at = None
    submission.clearance_revoked_by_user_id = None
    submission.clearance_revocation_reason = None
    submission.clearance_escalated_at = None
    submission.clearance_escalated_by_user_id = None
    submission.clearance_escalation_reason = None
    window.set_cleared(db, submission, today)
    _log(
        db,
        submission,
        user,
        "clearance.restored",
        f"Clearance restored until {submission.cleared_until}: {reason}",
        {"reason": reason, "cleared_until": str(submission.cleared_until)},
    )
    db.flush()


# -- a possible sanctions match (depth contract DP6) ----------------------------------------


def resolve_sanctions_match(
    db: Session,
    submission: Submission,
    finding: OutsideFinding,
    resolution: SanctionsResolution,
    reason: str,
    user: User,
) -> None:
    from app.clearance import sanctions

    try:
        sanctions.resolve(db, submission, finding, resolution, reason, user)
    except sanctions.Refused as exc:
        raise Refused(str(exc)) from exc
