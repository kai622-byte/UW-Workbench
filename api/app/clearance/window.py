"""The clearance window and how long a clearance lasts (whole-path 10.3, B2).

- **Too early.** A submission is not cleared more than the settings' window (90 days)
  before its effective date: clearance holds it with a `too_early` flag that says the day
  the window opens, and the daily job (`open_windows`) runs clearance again from that day.
- **Cleared until.** Clearing sets `cleared_until` to the day plus the settings' expiry
  (60 days, A-C4). Any reply from the broker (a follow-up email on the submission) moves
  it to that reply's day plus the expiry (A-C5), through `on_reply`.
- **Lapsed.** Past `cleared_until` with no reply, the clearance lapses (`lapse_clearances`
  logs it once). A lapsed or revoked submission stays open and says so; it no longer
  holds the insured, so it stops counting as a clash for other brokers' submissions, and
  a reply clears a lapsed one again if no other broker holds it. Nothing here ends a submission.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import activity, clock
from app.clearance import settings as clearance_settings
from app.enums import ActorType, ClearanceKind, FindingStatus, Stage
from app.models import ActivityEvent, ClearanceFinding, ClearanceSettings, Organisation, Submission

ACTOR = "clearance"
# Where a clearance holds the insured: cleared, and not yet handed off.
HOLDING = (Stage.CLEARED, Stage.TRIAGED, Stage.IN_REVIEW)
LAPSED = "clearance.lapsed"


def opens_on(submission: Submission, settings: ClearanceSettings) -> date | None:
    """The first day the submission may be cleared; None when its effective date is unknown."""
    if submission.effective_date is None:
        return None
    return submission.effective_date - timedelta(days=settings.window_days)


def too_early(submission: Submission, settings: ClearanceSettings, today: date) -> bool:
    day = opens_on(submission, settings)
    return day is not None and today < day


def is_lapsed(submission: Submission, today: date) -> bool:
    """Past `cleared_until` with no reply, while the clearance would still hold."""
    return (
        submission.stage in HOLDING
        and submission.cleared_until is not None
        and today > submission.cleared_until
    )


def is_revoked(submission: Submission) -> bool:
    return submission.clearance_revoked_at is not None


def holds_insured(submission: Submission, today: date) -> bool:
    """Whether its clearance still holds the insured against other brokers: not lapsed
    and not revoked. A submission not yet cleared, or ended, is judged as before."""
    return not is_revoked(submission) and not is_lapsed(submission, today)


def protects_broker(submission: Submission, today: date) -> bool:
    """Hand-off stops expiry, but the broker keeps the risk while it is open."""
    return holds_insured(submission, today) and (
        submission.stage == Stage.READY_FOR_RATING
        or (submission.stage in HOLDING and submission.cleared_until is not None)
    )


def status(submission: Submission, today: date) -> str | None:
    """The clearance in a word or two, as the file says it."""
    if is_revoked(submission):
        return "clearance revoked"
    if is_lapsed(submission, today):
        return "clearance lapsed"
    if submission.stage in HOLDING and submission.cleared_until is not None:
        return "cleared"
    return None


def set_cleared(db: Session, submission: Submission, today: date) -> None:
    """At clearance: cleared until the day plus the settings' expiry."""
    settings = clearance_settings.current(db, submission.organisation_id)
    submission.cleared_until = today + timedelta(days=settings.expiry_days)


def _log(
    db: Session, submission: Submission, action: str, summary: str, details: dict[str, Any]
) -> None:
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action=action,
        subject_type="submission",
        subject_id=submission.id,
        submission_id=submission.id,
        summary=summary,
        actor_type=ActorType.SYSTEM,
        actor_label=ACTOR,
        details=details,
    )


def on_reply(db: Session, submission: Submission, day: date | None = None) -> None:
    """A reply from the broker on the submission (A-C5), on `day` (today, as the
    organisation counts days, when it reached the workbench): its clearance runs from that
    day. A lapsed clearance is cleared again; a revoked one is not, since revoking is a
    person's decision."""
    from app.clearance import wording

    if submission.stage not in HOLDING or submission.cleared_until is None:
        return
    if is_revoked(submission):
        return
    settings = clearance_settings.current(db, submission.organisation_id)
    day = day or clock.today(db, submission.organisation_id)
    until = day + timedelta(days=settings.expiry_days)
    if until <= submission.cleared_until:
        return
    was_lapsed = is_lapsed(submission, day)
    if was_lapsed and (holder := held_by_another(db, submission, day)) is not None:
        # Another broker's clearance holds the insured now: the reply does not take it
        # back. A person decides.
        _log(
            db,
            submission,
            "clearance.reply_after_lapse",
            f"The broker replied after the clearance lapsed; {holder.reference}"
            f" ({holder.broker.name}) holds the insured now, so it is not cleared again",
            {"held_by": str(holder.id)},
        )
        return
    before = submission.cleared_until
    submission.cleared_until = until
    words = "cleared again" if was_lapsed else "cleared"
    _log(
        db,
        submission,
        "clearance.extended",
        f"The broker replied: {words} until {wording.date_words(until)}",
        {"cleared_until": until.isoformat(), "before": before.isoformat(), "lapsed": was_lapsed},
    )
    db.flush()


def held_by_another(
    db: Session, submission: Submission, today: date, *, restoring_line: str | None = None
) -> Submission | None:
    """Another retailer's submission for the same insured and term whose clearance holds
    the insured now, if any."""
    from app.clearance import engine, wholesale

    settings = clearance_settings.current(db, submission.organisation_id)
    group = engine.same_insured_all(db, submission)
    lines = {restoring_line} if restoring_line is not None else set(submission.active_lines)
    for other in group:
        if wholesale.same_retailer(other, submission):
            continue
        if lines.isdisjoint(other.active_lines):
            continue
        if (
            other.effective_date is not None
            and submission.effective_date is not None
            and abs((other.effective_date - submission.effective_date).days)
            > settings.duplicate_days
        ):
            continue
        if protects_broker(other, today):
            return other
    return None


def _open(db: Session, organisation_id: Any, kind: ClearanceKind) -> list[ClearanceFinding]:
    return list(
        db.scalars(
            select(ClearanceFinding)
            .join(Submission, Submission.id == ClearanceFinding.submission_id)
            .where(
                ClearanceFinding.organisation_id == organisation_id,
                ClearanceFinding.kind == kind,
                ClearanceFinding.status == FindingStatus.OPEN,
                Submission.stage == Stage.EXTRACTED,
            )
            .order_by(Submission.received_at, Submission.id)
        )
    )


def open_windows(db: Session, organisation: Organisation, as_of: date) -> dict[str, int]:
    """The tick's job: run clearance again on every submission held as too early whose
    window has opened, so it clears if nothing else is open. Safe to run again."""
    from app.clearance import engine

    settings = clearance_settings.current(db, organisation.id)
    opened = cleared = 0
    for finding in _open(db, organisation.id, ClearanceKind.TOO_EARLY):
        submission = db.get_one(Submission, finding.submission_id)
        if too_early(submission, settings, as_of):
            continue
        opened += 1
        with db.begin_nested():  # one submission's failure does not stop the others
            engine.run(db, submission, today=as_of)
        cleared += int(submission.stage == Stage.CLEARED)
    return {"opened": opened, "cleared": cleared}


def _lapse_logged(db: Session, submission: Submission) -> bool:
    """Whether this clearance (this `cleared_until`) has been logged as lapsed."""
    assert submission.cleared_until is not None
    return (
        db.scalar(
            select(ActivityEvent.id)
            .where(
                ActivityEvent.organisation_id == submission.organisation_id,
                ActivityEvent.submission_id == submission.id,
                ActivityEvent.action == LAPSED,
                ActivityEvent.details["cleared_until"].astext
                == submission.cleared_until.isoformat(),
            )
            .limit(1)
        )
        is not None
    )


def release(db: Session, submission: Submission, today: date) -> int:
    """Run clearance again on the submissions flagged against this one, now that it no
    longer holds the insured: a flag that no longer applies is withdrawn. Returns how many
    were cleared by it."""
    from app.clearance import engine

    cleared = 0
    flagged = db.scalars(
        select(Submission)
        .join(ClearanceFinding, ClearanceFinding.submission_id == Submission.id)
        .where(
            ClearanceFinding.organisation_id == submission.organisation_id,
            ClearanceFinding.other_submission_id == submission.id,
            ClearanceFinding.status == FindingStatus.OPEN,
        )
        .order_by(Submission.received_at, Submission.id)
    ).unique()
    for other in list(flagged):
        with db.begin_nested():
            engine.run(db, other, today=today)
        cleared += int(other.stage == Stage.CLEARED)
    return cleared


def _backfill(db: Session, organisation: Organisation) -> int:
    """A clearance from before `cleared_until` existed holds from the day it was cleared
    plus the expiry, so it can lapse like any other."""
    from app.clearance import queries

    settings = clearance_settings.current(db, organisation.id)
    zone = clock.zone(db, organisation)
    done = 0
    for submission in db.scalars(
        select(Submission).where(
            Submission.organisation_id == organisation.id,
            Submission.stage.in_(HOLDING),
            Submission.cleared_until.is_(None),
        )
    ).all():
        cleared = db.scalar(
            queries.cleared_events(organisation.id)
            .where(ActivityEvent.submission_id == submission.id)
            .order_by(ActivityEvent.occurred_at.desc())
            .limit(1)
        )
        if cleared is None:
            continue
        day = cleared.occurred_at.astimezone(zone).date()
        submission.cleared_until = day + timedelta(days=settings.expiry_days)
        done += 1
    db.flush()
    return done


def lapse_clearances(db: Session, organisation: Organisation, as_of: date) -> dict[str, int]:
    """The tick's job: log each clearance past `cleared_until` as lapsed, once, and run
    clearance again on what was flagged against it. Safe to run again."""
    from app.clearance import wording

    backfilled = _backfill(db, organisation)
    lapsed = released = 0
    for submission in db.scalars(
        select(Submission)
        .where(
            Submission.organisation_id == organisation.id,
            Submission.stage.in_(HOLDING),
            Submission.cleared_until.is_not(None),
            Submission.cleared_until < as_of,
            Submission.clearance_revoked_at.is_(None),
        )
        .order_by(Submission.reference)
    ).all():
        if _lapse_logged(db, submission):
            continue
        assert submission.cleared_until is not None
        lapsed += 1
        _log(
            db,
            submission,
            LAPSED,
            f"Clearance lapsed: no reply from the broker since it was cleared until"
            f" {wording.date_words(submission.cleared_until)}. It stays open and no longer"
            " holds the insured",
            {"cleared_until": submission.cleared_until.isoformat(), "as_of": as_of.isoformat()},
        )
        released += release(db, submission, as_of)
    db.flush()
    return {"lapsed": lapsed, "cleared_by_it": released, "backfilled": backfilled}
