"""Sanctions screening at clearance (depth contract DP6).

Clearance screens the first named insured (the insured) and every named insured that is
not removed, through the `sanctions` outside source, and screens again when a name
changes or one is added: `screen` does it only when the names differ from the last
screening, so it is safe to run again. A possible match is an outside finding
(`sanctions_match`) and a held attention item. A person with `clearance:resolve` marks it
"not a match" or "confirmed match", with a reason (`resolve`). While a possible match is
open, the hand-off is not offered (`match_open`, called by the hand-off's workflow file).
A confirmed match stays on the file; a person decides what follows. Nothing here blocks,
declines or ends a submission.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, object_session

from app import activity
from app.enums import ActorType, OutsideSource, SanctionsResolution
from app.models import NamedInsured, OutsideDataResult, OutsideFinding, Submission, User
from app.outside.sanctions import KIND, SOURCE

ACTOR = "clearance"
ATTENTION = "sanctions_match"
RESOLUTION_LABELS = {
    SanctionsResolution.NOT_A_MATCH: "Not a match",
    SanctionsResolution.CONFIRMED_MATCH: "Confirmed match",
}


class Refused(ValueError):
    """Why the resolution cannot be made, in words for the person."""


def names(db: Session, submission: Submission) -> list[tuple[str, uuid.UUID | None]]:
    """The names to screen: the insured's, then each named insured not removed, once each
    (by how they read), with the named insured each one is."""
    found: list[tuple[str, uuid.UUID | None]] = []
    seen: set[str] = set()
    named = db.scalars(
        select(NamedInsured)
        .where(
            NamedInsured.organisation_id == submission.organisation_id,
            NamedInsured.submission_id == submission.id,
            NamedInsured.removed_at.is_(None),
        )
        .order_by(NamedInsured.created_at, NamedInsured.id)
    ).all()
    first = next((n for n in named if n.relation == "first_named"), None)
    # The insured's legal name, then every named insured, the first named included: its
    # name on a schedule may read otherwise than the legal name.
    candidates: list[tuple[str, uuid.UUID | None]] = [
        (submission.insured.legal_name, first.id if first else None),
        *((n.name, n.id) for n in named),
    ]
    for name, named_id in candidates:
        key = " ".join((name or "").lower().split())
        if not key or key in seen:
            continue
        seen.add(key)
        found.append((name, named_id))
    return found


def _results(db: Session, submission: Submission) -> list[OutsideDataResult]:
    return list(
        db.scalars(
            select(OutsideDataResult)
            .where(
                OutsideDataResult.organisation_id == submission.organisation_id,
                OutsideDataResult.submission_id == submission.id,
                OutsideDataResult.source == OutsideSource.SANCTIONS,
            )
            .order_by(OutsideDataResult.requested_at, OutsideDataResult.id)
        )
    )


def matches(db: Session, submission: Submission) -> list[OutsideFinding]:
    """Every possible match on the submission that screening has not set aside, oldest
    first. A match is decided here and nowhere else: one a person hid through the outside
    data screens still counts."""
    return list(
        db.scalars(
            select(OutsideFinding)
            .join(OutsideDataResult, OutsideDataResult.id == OutsideFinding.result_id)
            .where(
                OutsideFinding.organisation_id == submission.organisation_id,
                OutsideDataResult.submission_id == submission.id,
                OutsideFinding.kind == KIND,
                or_(
                    OutsideFinding.hidden.is_(False),
                    OutsideFinding.hidden_by_user_id.is_not(None),
                ),
            )
            .order_by(OutsideDataResult.requested_at, OutsideFinding.id)
        )
    )


def _pair(finding: OutsideFinding) -> tuple[str, str]:
    return (
        " ".join(str(finding.details.get("screened_name", "")).lower().split()),
        str(finding.matched_name or ""),
    )


def screen(db: Session, submission: Submission, user: User | None = None) -> bool:
    """Screen the submission's names if they differ from the last screening. True when it
    screened. A match already decided by a person is not asked again; a match whose name
    is no longer on the file is hidden, saying why."""
    wanted = names(db, submission)
    earlier = _results(db, submission)
    if earlier and list((earlier[-1].payload or {}).get("names") or []) == [n for n, _ in wanted]:
        return False
    before = matches(db, submission)
    result = SOURCE.screen(db, submission, user, wanted)
    new = [f for f in matches(db, submission) if f.result_id == result.id]
    decided = {_pair(f): f for f in before if f.resolution is not None}
    still = {_pair(f) for f in new}
    for finding in new:
        if (old := decided.get(_pair(finding))) is not None:
            finding.hidden = True
            label = RESOLUTION_LABELS[SanctionsResolution(str(old.resolution))]
            finding.hidden_reason = f"Already decided: {label.lower()}"
    for finding in before:
        if finding.resolution is not None:
            continue
        # Set aside by screening (a match a person hid elsewhere included: the activity
        # log keeps who hid it), so it no longer counts.
        finding.hidden_by_user_id = None
        finding.hidden = True
        finding.hidden_reason = (
            "Screened again" if _pair(finding) in still else "The name is no longer on the file"
        )
    db.flush()
    open_count = sum(1 for f in new if not f.hidden)
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="sanctions.screened",
        subject_type="outside_data_result",
        subject_id=result.id,
        submission_id=submission.id,
        summary=(
            f"Screened {len(wanted)} name{'s' if len(wanted) != 1 else ''} against the"
            f" sanctions list (synthetic): "
            + (
                f"{open_count} possible match{'es' if open_count != 1 else ''}"
                if open_count
                else "no possible match"
            )
        ),
        user=user,
        actor_type=None if user else ActorType.SYSTEM,
        actor_label=None if user else ACTOR,
        details={"names": len(wanted), "possible_matches": open_count},
    )
    note(db, submission)
    return True


def note(db: Session, submission: Submission) -> None:
    """Keep the held attention item in step: while a possible match is open, and for a
    confirmed match, which stays on the file."""
    found = matches(db, submission)
    open_ = [f for f in found if f.resolution is None]
    confirmed = [f for f in found if f.resolution == SanctionsResolution.CONFIRMED_MATCH]
    others = [a for a in submission.attention if a.get("code") != ATTENTION]
    if open_:
        f = open_[0]
        more = f" and {len(open_) - 1} more" if len(open_) > 1 else ""
        others.append(
            {
                "code": ATTENTION,
                "severity": "warning",
                "message": (
                    f"Possible sanctions match: {f.details.get('screened_name')} is close to"
                    f" {f.matched_name} on the synthetic list{more}. The hand-off waits until"
                    " a person decides"
                ),
                "fields": [],
            }
        )
    elif confirmed:
        f = confirmed[0]
        others.append(
            {
                "code": ATTENTION,
                "severity": "warning",
                "message": (
                    f"Confirmed sanctions match: {f.details.get('screened_name')} is"
                    f" {f.matched_name} on the synthetic list. A person decides what follows"
                ),
                "fields": [],
            }
        )
    if others != submission.attention:
        submission.attention = others


# Where screening runs and a match is decided: read, and not yet handed off.
SCREENED_IN = ("extracted", "cleared", "triaged", "in_review")


def screened(db: Session, submission: Submission) -> bool:
    return bool(_results(db, submission))


def undecided(db: Session, submission: Submission) -> list[OutsideFinding]:
    """The possible matches that wait on a person's decision."""
    return [f for f in matches(db, submission) if f.resolution is None]


def match_open(submission: Submission) -> bool:
    """Whether a possible sanctions match waits on a person, or the names have not been
    screened yet (not screened is not "no match")."""
    db = object_session(submission)
    if db is None:
        return False
    if submission.stage.value in SCREENED_IN and not screened(db, submission):
        return True
    return any(f.resolution is None for f in matches(db, submission))


def screen_unscreened(db: Session, organisation: Any, as_of: Any) -> dict[str, int]:
    """The tick's job: screen any submission that has not been screened yet (one read
    before sanctions screening existed, say). Safe to run again."""
    done = 0
    for submission in db.scalars(
        select(Submission)
        .where(
            Submission.organisation_id == organisation.id,
            Submission.stage.in_(SCREENED_IN),
            ~select(OutsideDataResult.id)
            .where(
                OutsideDataResult.submission_id == Submission.id,
                OutsideDataResult.source == OutsideSource.SANCTIONS,
            )
            .exists(),
        )
        .order_by(Submission.reference)
    ).all():
        with db.begin_nested():
            done += int(screen(db, submission))
    return {"screened": done}


def resolve(
    db: Session,
    submission: Submission,
    finding: OutsideFinding,
    resolution: SanctionsResolution,
    reason: str,
    user: User,
) -> None:
    """A person's decision on a possible match, with a reason. Raises `Refused`."""
    reason = reason.strip()
    if not reason:
        raise Refused("A reason is required")
    if finding.kind != KIND or (finding.hidden and finding.hidden_by_user_id is None):
        raise Refused("Not a possible sanctions match on this file")
    if finding.resolution is not None:
        raise Refused("This match has already been decided")
    finding.resolution = resolution
    finding.resolved_by_user_id = user.id
    finding.resolved_at = datetime.now(UTC)
    finding.resolution_reason = reason
    db.flush()
    label = RESOLUTION_LABELS[resolution]
    details: dict[str, Any] = {
        "finding_id": str(finding.id),
        "resolution": resolution.value,
        "reason": reason,
    }
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="sanctions.resolved",
        subject_type="outside_finding",
        subject_id=finding.id,
        submission_id=submission.id,
        summary=f"Sanctions match on {finding.details.get('screened_name')}: {label.lower()}:"
        f" {reason}",
        user=user,
        details=details,
    )
    note(db, submission)
    db.flush()
