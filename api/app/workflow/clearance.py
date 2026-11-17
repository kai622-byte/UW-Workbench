"""Actions at clearance: resolving a flag, and setting or clearing the renewal mark.

A flag is resolved by a person with a reason (contract section 3):

- possibly the same insured: the same insured (the record is joined to the one already
  known; nothing is merged and no earlier value is confirmed), or not the same;
- a duplicate: carry on, or block this one as a duplicate;
- a competing broker: this one proceeds (the other ends as blocked), the other proceeds
  (this one ends as blocked), or carry on with both.

When the last open flag on an extracted submission is resolved without ending it,
clearance runs again (a same-insured answer may raise a duplicate) and, with nothing
left open, the submission moves to "cleared".
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, object_session

from app import activity
from app.auth.permissions import Permission
from app.enums import ClearanceKind, ClearanceResolution, FindingStatus, Stage
from app.models import ClearanceFinding, Insured, Submission, User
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
            )
            .limit(1)
        )
        is not None
    )


def actions(submission: Submission) -> list[Action]:
    found = []
    from app.clearance import engine

    open_flag = submission.stage in _RESOLVABLE and _has_open_flag(submission)
    if open_flag:
        found.append(RESOLVE)
    # Not qualifying and nothing else in the way (contract amendment 1, A-P3).
    if submission.stage == Stage.EXTRACTED and not open_flag and not engine.qualifies(submission):
        found.append(CLEAR_WITHOUT_MINIMUM)
    if submission.stage in _RENEWAL_STAGES:
        found.append(SET_RENEWAL)
    return found


def _log(db: Session, submission: Submission, user: User, action: str, summary: str,
         details: dict[str, object]) -> None:  # fmt: skip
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


def _resolve(finding: ClearanceFinding, resolution: ClearanceResolution, reason: str,
             user: User | None) -> None:  # fmt: skip
    finding.status = FindingStatus.RESOLVED
    finding.resolution = resolution
    finding.reason = reason
    finding.resolved_by_user_id = user.id if user else None
    finding.resolved_at = datetime.now(UTC)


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
    # The incumbent keeps the account against its own bound policy (contract A-C2):
    # "the other proceeds" stands although that policy has ended.
    incumbent_is_other = finding.basis.get("incumbent") == "other"
    if (
        resolution == ClearanceResolution.THE_OTHER_PROCEEDS
        and other is not None
        and other.stage in ENDED_STAGES
        and not incumbent_is_other
    ):
        raise Refused(
            f"{other.reference} has ended ({other.stage.value.replace('_', ' ')}):"
            " carry on, or let this one proceed"
        )
    if resolution == ClearanceResolution.THIS_ONE_PROCEEDS:
        if other is None:
            raise Refused("The other submission no longer exists")
        if other.stage == Stage.READY_FOR_RATING:
            raise Refused(
                f"{other.reference} is already ready for rating: carry on, or let the other proceed"
            )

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
            f"a duplicate of {other.reference}" if other and kind == ClearanceKind.DUPLICATE
            else f"{other.reference} proceeds" if other
            else label.lower()
        )  # fmt: skip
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
