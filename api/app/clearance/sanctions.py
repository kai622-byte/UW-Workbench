"""Sanctions screening at clearance (depth contract DP6), shown as "OFAC screening"
(section 21).

Clearance screens the first named insured (the insured) and every named insured that is
not removed, through the `sanctions` outside source, and screens again when a name
changes or one is added: `screen` does it only when the names differ from the last
screening, so it is safe to run again. A possible match is an outside finding
(`sanctions_match`) and a held attention item. A person with `clearance:resolve` marks it
"not a match" or "confirmed match", with a reason (`resolve`). While a possible match is
open, the hand-off is not offered (`match_open`, called by the hand-off's workflow file).
A confirmed match stays on the file; a person decides what follows. Nothing here blocks,
declines or ends a submission.

A file is screened again too when the list that answers now is not the one its last
screening read (OF7): a newer publication of OFAC's lists, OFAC's lists after the stand-in,
a copy held after a screening failed for want of one, or the stand-in once the setting is
off. An open match from the stand-in is then set aside, saying so. A screening that failed
counts as not screened (OF6), which holds the hand-off.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, object_session

from app import activity
from app.enums import ActorType, OutsideSource, OutsideStatus, SanctionsResolution
from app.models import NamedInsured, OutsideDataResult, OutsideFinding, Submission, User
from app.outside.sanctions import (
    KIND,
    NOT_HELD,
    SOURCE,
    Answering,
    answered_by,
    answering,
    list_words,
)

ACTOR = "clearance"
ATTENTION = "sanctions_match"
SET_ASIDE_FOR_OFAC = "Screened against OFAC's lists"
NOT_SCREENED_NOTE = f"Not screened: {NOT_HELD}. The hand-off waits until the names are screened"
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


def last(db: Session, submission: Submission) -> OutsideDataResult | None:
    """The file's last screening, if any."""
    found = _results(db, submission)
    return found[-1] if found else None


def _due(
    previous: OutsideDataResult | None, wanted: list[tuple[str, Any]], answer: Answering
) -> bool:
    if previous is None:
        return True
    payload = previous.payload or {}
    if list(payload.get("names") or []) != [n for n, _ in wanted]:
        return True
    return (previous.connector, payload.get("publication")) != (
        answer.connector,
        answer.publication,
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


def screen(
    db: Session,
    submission: Submission,
    user: User | None = None,
    answer: Answering | None = None,
) -> bool:
    """Screen the submission's names if they differ from the last screening, or the list
    that answers now is not the one it read. True when it screened. A match already
    decided by a person is not asked again; an open match is set aside, saying why."""
    wanted = names(db, submission)
    answer = answer or answering()
    if not _due(last(db, submission), wanted, answer):
        return False
    before = matches(db, submission)
    result = SOURCE.screen(db, submission, user, wanted, answer)
    if result.status == OutsideStatus.FAILED:
        _log(db, submission, user, result, len(wanted), 0)
        note(db, submission)
        return True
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
        earlier = db.get_one(OutsideDataResult, finding.result_id)
        finding.hidden_by_user_id = None
        finding.hidden = True
        if earlier.synthetic and not result.synthetic:
            finding.hidden_reason = SET_ASIDE_FOR_OFAC
        elif _pair(finding) in still:
            finding.hidden_reason = "Screened again"
        else:
            finding.hidden_reason = "The name is no longer on the file"
    db.flush()
    _log(db, submission, user, result, len(wanted), sum(1 for f in new if not f.hidden))
    note(db, submission)
    return True


def _log(
    db: Session,
    submission: Submission,
    user: User | None,
    result: OutsideDataResult,
    screened: int,
    open_count: int,
) -> None:
    names_words = f"{screened} name{'s' if screened != 1 else ''}"
    if result.status == OutsideStatus.FAILED:
        action = "sanctions.not_screened"
        summary = f"OFAC screening of {names_words} not done: {NOT_HELD}"
    else:
        action = "sanctions.screened"
        found = (
            f"{open_count} possible match{'es' if open_count != 1 else ''}"
            if open_count
            else "no possible match"
        )
        synthetic = " (synthetic)" if result.synthetic else ""
        summary = f"Screened {names_words} against {answered_by(result)}{synthetic}: {found}"
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action=action,
        subject_type="outside_data_result",
        subject_id=result.id,
        submission_id=submission.id,
        summary=summary,
        user=user,
        actor_type=None if user else ActorType.SYSTEM,
        actor_label=None if user else ACTOR,
        details={
            "names": screened,
            "possible_matches": open_count,
            "connector": result.connector,
            "publication": (result.payload or {}).get("publication"),
        },
    )


def note(db: Session, submission: Submission) -> None:
    """Keep the held attention item in step: while a possible match is open, and for a
    confirmed match, which stays on the file."""
    found = matches(db, submission)
    open_ = [f for f in found if f.resolution is None]
    confirmed = [f for f in found if f.resolution == SanctionsResolution.CONFIRMED_MATCH]
    others = [a for a in submission.attention if a.get("code") != ATTENTION]
    message = None
    if open_:
        f = open_[0]
        more = f" and {len(open_) - 1} more" if len(open_) > 1 else ""
        message = (
            f"Possible sanctions match: {f.details.get('screened_name')} is close to"
            f" {f.matched_name} on {list_words(f.details)}{more}. The hand-off waits until a"
            " person decides"
        )
    elif confirmed:
        f = confirmed[0]
        message = (
            f"Confirmed sanctions match: {f.details.get('screened_name')} is"
            f" {f.matched_name} on {list_words(f.details)}. A person decides what follows"
        )
    elif submission.stage.value in SCREENED_IN and not screened(db, submission):
        previous = last(db, submission)
        if previous is not None and previous.status == OutsideStatus.FAILED:
            message = NOT_SCREENED_NOTE
    if message is not None:
        others.append({"code": ATTENTION, "severity": "warning", "message": message, "fields": []})
    if others != submission.attention:
        submission.attention = others


# Where screening runs and a match is decided: read, and not yet handed off.
SCREENED_IN = ("extracted", "cleared", "triaged", "in_review")


def screened(db: Session, submission: Submission) -> bool:
    """Whether the names have been screened: a screening that failed is not one (OF6)."""
    previous = last(db, submission)
    return previous is not None and previous.status != OutsideStatus.FAILED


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


def screen_unscreened(db: Session, organisation: Any, as_of: Any) -> dict[str, Any]:
    """The tick's job: screen each file from extracted to in review that is due (`screen`):
    one not screened yet, one whose screening failed, and one whose last screening read
    another list than the one that answers now (OF7). Safe to run again."""
    answer = answering()
    done = 0
    for submission in db.scalars(
        select(Submission)
        .where(
            Submission.organisation_id == organisation.id,
            Submission.stage.in_(SCREENED_IN),
        )
        .order_by(Submission.reference)
    ).all():
        with db.begin_nested():
            done += int(screen(db, submission, answer=answer))
    return {"screened": done, "connector": answer.connector, "publication": answer.publication}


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
