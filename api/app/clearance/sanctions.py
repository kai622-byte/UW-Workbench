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
off. A possible match is one name screened and one entry of a list (`match_key`): one
still returned keeps its finding, so its age and a person's decision stay with it; one no
longer returned is set aside, saying why. The stand-in never sets aside a match from
OFAC's lists. A screening that failed counts as not screened (OF6), and so does the
stand-in's while OFAC's lists are the ones that answer; either holds the hand-off.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, object_session

from app import activity, listeners
from app.enums import ActorType, OutsideSource, OutsideStatus, SanctionsResolution
from app.models import NamedInsured, OutsideDataResult, OutsideFinding, Submission, User
from app.outside.sanctions import (
    KIND,
    NOT_COMPARED,
    NOT_HELD,
    STAND_IN_WORDS,
    Answering,
    answered_by,
    answering,
    compare,
    described,
    list_words,
    live,
    match_key,
    screened_key,
    store,
)

log = logging.getLogger(__name__)

ACTOR = "clearance"
ATTENTION = "sanctions_match"
SET_ASIDE_FOR_OFAC = "Screened against OFAC's lists"
NAME_GONE = "The name is no longer on the file"
READ_STAND_IN = "its last screening read a stand-in list of invented names, not OFAC's"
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
    found: OutsideDataResult | None = db.scalar(
        select(OutsideDataResult)
        .where(
            OutsideDataResult.organisation_id == submission.organisation_id,
            OutsideDataResult.submission_id == submission.id,
            OutsideDataResult.source == OutsideSource.SANCTIONS,
        )
        .order_by(OutsideDataResult.requested_at.desc(), OutsideDataResult.id.desc())
        .limit(1)
    )
    return found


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


def _key(finding: OutsideFinding) -> tuple[Any, ...]:
    return match_key(str(finding.details.get("screened_name") or ""), finding.details)


def screen(
    db: Session,
    submission: Submission,
    user: User | None = None,
    answer: Answering | None = None,
) -> bool:
    """Screen the submission's names if they differ from the last screening, or the list
    that answers now is not the one it read. True when it screened."""
    wanted = names(db, submission)
    answer = answer or answering()
    if not _due(last(db, submission), wanted, answer):
        return False
    was_screened = screened(db, submission)
    before = matches(db, submission)
    held = {_key(f): f for f in before}
    compared = compare(wanted, answer)
    result = store(
        db,
        submission,
        user,
        wanted,
        answer,
        compared,
        new=lambda m: match_key(m["screened_name"], m["entry"]) not in held,
    )
    if result.status == OutsideStatus.FAILED:
        _log(db, submission, user, result, wanted, 0, changed=True)
        note(db, submission)
        return True
    returned = {match_key(m["screened_name"], m["entry"]): m for m in compared.matches}
    for key, match in returned.items():
        if (kept := held.get(key)) is not None and kept.resolution is None:
            for name, value in described(match).items():
                if getattr(kept, name) != value:
                    setattr(kept, name, value)
    on_file = {screened_key(name) for name, _ in wanted}
    set_aside = 0
    for finding in before:
        if finding.resolution is not None or _key(finding) in returned:
            continue
        earlier = db.get_one(OutsideDataResult, finding.result_id)
        if result.synthetic and not earlier.synthetic:
            continue  # the stand-in never stands in for OFAC's lists
        # Set aside by screening (a match a person hid elsewhere included: the activity
        # log keeps who hid it), so it no longer counts.
        finding.hidden_by_user_id = None
        finding.hidden = True
        finding.hidden_reason = _set_aside_because(finding, earlier, result, on_file)
        set_aside += 1
    db.flush()
    new_open = sum(1 for key in returned if key not in held)
    open_count = sum(1 for key in returned if key not in held or held[key].resolution is None)
    changed = bool(new_open or set_aside) or not was_screened
    _log(db, submission, user, result, wanted, open_count, changed=changed)
    note(db, submission)
    return True


def _set_aside_because(
    finding: OutsideFinding,
    earlier: OutsideDataResult,
    result: OutsideDataResult,
    on_file: set[str],
) -> str:
    if earlier.synthetic and not result.synthetic:
        return SET_ASIDE_FOR_OFAC
    if screened_key(str(finding.details.get("screened_name") or "")) not in on_file:
        return NAME_GONE
    if result.synthetic:
        return f"No longer a possible match on {STAND_IN_WORDS}"
    published = (result.payload or {}).get("published") or {}
    details = {**finding.details, "published": published.get(finding.details.get("list"))}
    return f"No longer a possible match on {list_words(details)}"


def not_compared_words(result: OutsideDataResult) -> list[str]:
    """Each name a screening could not compare, in words for a person."""
    return [f"{name} {NOT_COMPARED}" for name in (result.payload or {}).get("not_compared") or []]


def _log(
    db: Session,
    submission: Submission,
    user: User | None,
    result: OutsideDataResult,
    wanted: list[tuple[str, Any]],
    open_count: int,
    *,
    changed: bool,
) -> None:
    """The log entry, evidence that the names were screened against this list. One that
    changes nothing for a person (no new open match, nothing set aside, screened before)
    does not raise the submission's version, as work following a change does not."""
    count = len(wanted)
    names_words = f"{count} name{'s' if count != 1 else ''}"
    if result.status == OutsideStatus.FAILED:
        action = "sanctions.not_screened"
        summary = f"OFAC screening of {names_words} not done: {NOT_HELD}"
    else:
        action = "sanctions.screened"
        not_compared = not_compared_words(result)
        compared = count - len(not_compared)
        if open_count:
            found = f"{open_count} possible match{'es' if open_count != 1 else ''}"
        elif compared:
            found = "no possible match"
        else:
            found = "no name compared"
        synthetic = " (synthetic)" if result.synthetic else ""
        screened = f"Screened {names_words} against {answered_by(result)}{synthetic}: {found}"
        summary = "; ".join([screened, *not_compared])
    following = db.info.get(listeners.FOLLOW_UP)
    if not changed:
        db.info[listeners.FOLLOW_UP] = True
    try:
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
                "names": count,
                "possible_matches": open_count,
                "connector": result.connector,
                "publication": (result.payload or {}).get("publication"),
            },
        )
    finally:
        if following is None:
            db.info.pop(listeners.FOLLOW_UP, None)
        else:
            db.info[listeners.FOLLOW_UP] = following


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
    elif submission.stage.value in SCREENED_IN and (why := why_not_screened(db, submission)):
        message = f"Not screened: {why}. The hand-off waits until the names are screened"
    if message is not None:
        others.append({"code": ATTENTION, "severity": "warning", "message": message, "fields": []})
    if others != submission.attention:
        submission.attention = others


# Where screening runs and a match is decided: read, and not yet handed off.
SCREENED_IN = ("extracted", "cleared", "triaged", "in_review")


def screened(db: Session, submission: Submission) -> bool:
    """Whether the names have been screened: a screening that failed is not one (OF6), nor
    is the stand-in's while OFAC's lists are the ones that answer."""
    previous = last(db, submission)
    return previous is not None and _why_not(previous) is None


def _why_not(previous: OutsideDataResult) -> str | None:
    if previous.status == OutsideStatus.FAILED:
        return NOT_HELD
    if previous.synthetic and live():
        return READ_STAND_IN
    return None


def not_screened_words(db: Session, submission: Submission) -> str | None:
    """Why the names count as not screened and what happens next, for the card."""
    why = why_not_screened(db, submission)
    if why is None:
        return None
    if why == NOT_HELD:
        return f"{why}. The daily run screens the names once OFAC's lists are held."
    return f"{why}. The daily run screens the names against OFAC's lists."


def why_not_screened(db: Session, submission: Submission) -> str | None:
    """Why a file screened once counts as not screened, in words for a person; None when
    it is screened or was never screened."""
    previous = last(db, submission)
    return _why_not(previous) if previous is not None else None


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
    another list than the one that answers now (OF7). Safe to run again.

    Each file is locked first, as clearance and a person's decision lock it, then read
    afresh, so a decision made meanwhile is seen and the two never wait on each other. A
    file that fails is logged and counted, and the others stand."""
    answer = answering()
    done = failed = 0
    for submission_id in db.scalars(
        select(Submission.id)
        .where(
            Submission.organisation_id == organisation.id,
            Submission.stage.in_(SCREENED_IN),
        )
        .order_by(Submission.reference)
    ).all():
        try:
            with db.begin_nested():
                db.execute(
                    select(Submission.id).where(Submission.id == submission_id).with_for_update()
                )
                db.expire_all()
                submission = db.get_one(Submission, submission_id)
                if submission.stage.value in SCREENED_IN:
                    done += int(screen(db, submission, answer=answer))
        except Exception:
            log.exception("OFAC screening failed for submission %s", submission_id)
            failed += 1
    return {
        "screened": done,
        "failed": failed,
        "connector": answer.connector,
        "publication": answer.publication,
    }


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
    # Read before the finding changes: loading an expired user would flush half a decision.
    user_id = user.id
    finding.resolution = resolution
    finding.resolved_by_user_id = user_id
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
