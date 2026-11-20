"""Outcomes after the hand-off (plan section 10, "Outcomes and stages").

An outcome is a record on a submission that is ready for rating: quoted, bound, lost or
withdrawn, with the date, a note and, if the person has it, the premium exactly as the
rating system reported it. Quoted leaves the submission open; the others end it.
Recording bound or lost creates the quoted outcome if none exists; a withdrawal with no
quoted outcome is not a quote. The premium is stored as entered and never computed,
compared or estimated, and it is not copied into the log.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import case, select
from sqlalchemy.orm import Session

from app import activity, clock
from app.enums import OutcomeKind, OutcomeSource, Stage
from app.models import Outcome, Submission, User
from app.workflow import moves

ENDS: dict[OutcomeKind, Stage] = {
    OutcomeKind.BOUND: Stage.BOUND,
    OutcomeKind.LOST: Stage.LOST,
    OutcomeKind.WITHDRAWN: Stage.WITHDRAWN,
}
WORDS: dict[OutcomeKind, str] = {
    OutcomeKind.QUOTED: "quoted",
    OutcomeKind.BOUND: "bound",
    OutcomeKind.LOST: "lost",
    OutcomeKind.WITHDRAWN: "withdrawn",
    OutcomeKind.INDICATED: "indicated",
}
# Numeric(16, 2): fourteen digits before the point, two after.
_LIMIT = Decimal(10) ** 14


class Refused(ValueError):
    """Why an outcome cannot be recorded, in words for the person who tried."""


def of(db: Session, submission: Submission) -> list[Outcome]:
    return list(
        db.scalars(
            select(Outcome)
            .where(
                Outcome.organisation_id == submission.organisation_id,
                Outcome.submission_id == submission.id,
            )
            # A quote recorded with its ending shares its date and moment: quote first.
            .order_by(
                Outcome.occurred_on,
                case((Outcome.kind == OutcomeKind.QUOTED, 0), else_=1),
                Outcome.created_at,
            )
        )
    )


def check_premium(premium: Decimal | None) -> Decimal | None:
    """The premium as entered, or `Refused` if it cannot be kept exactly."""
    if premium is None:
        return None
    if not premium.is_finite() or premium < 0:
        raise Refused("A premium is an amount of zero or more")
    exponent = premium.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -2 and premium != premium.quantize(Decimal("0.01")):
        raise Refused("A premium has at most two decimal places; enter it as reported")
    if premium >= _LIMIT:
        raise Refused("That premium is too large to keep")
    return premium


def _add(
    db: Session,
    submission: Submission,
    user: User,
    kind: OutcomeKind,
    occurred_on: date,
    premium: Decimal | None,
    note: str | None,
) -> Outcome:
    outcome = Outcome(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        kind=kind,
        occurred_on=occurred_on,
        premium=premium,
        source=OutcomeSource.PERSON,
        recorded_by_user_id=user.id,
        note=note,
    )
    db.add(outcome)
    db.flush()
    summary = f"Recorded {WORDS[kind]} on {occurred_on.isoformat()}"
    if premium is not None:
        summary += ", with the premium as reported"
    if note:
        summary += f": {note}"
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="outcome.recorded",
        subject_type="outcome",
        subject_id=outcome.id,
        submission_id=submission.id,
        summary=summary,
        user=user,
        # The premium stays in the outcome alone (design decision 6).
        details={
            "kind": kind.value,
            "occurred_on": occurred_on.isoformat(),
            "premium_recorded": premium is not None,
            **({"note": note} if note else {}),
        },
    )
    return outcome


def record(
    db: Session,
    submission: Submission,
    user: User,
    *,
    kind: OutcomeKind,
    occurred_on: date,
    premium: Decimal | None = None,
    note: str | None = None,
    today: date | None = None,
) -> list[Outcome]:
    """Record an outcome on a submission ready for rating; returns what was created (the
    quoted outcome first when bound or lost brings one with it)."""
    from app.handoff.endorsements import lock

    lock(db, submission)
    if kind == OutcomeKind.INDICATED:
        # The record exists (depth contract DP2); recording one is the hand-off lane's.
        raise Refused("Recording an indication is not available yet")
    if submission.stage != Stage.READY_FOR_RATING:
        raise Refused("Outcomes are recorded once the submission is ready for rating")
    # A day's grace: the person's today may be ahead of the server's.
    if occurred_on > (today or clock.today(db, submission.organisation_id)) + timedelta(days=1):
        raise Refused("The date cannot be in the future")
    premium = check_premium(premium)
    text = (note or "").strip() or None
    quoted = next((o for o in of(db, submission) if o.kind == OutcomeKind.QUOTED), None)

    if kind == OutcomeKind.QUOTED:
        if quoted is not None:
            raise Refused(f"A quote is already recorded, on {quoted.occurred_on.isoformat()}")
        return [_add(db, submission, user, kind, occurred_on, premium, text)]

    if quoted is not None and occurred_on < quoted.occurred_on:
        raise Refused(
            f"It cannot be {WORDS[kind]} before it was quoted ({quoted.occurred_on.isoformat()})"
        )
    created: list[Outcome] = []
    if quoted is None and kind in (OutcomeKind.BOUND, OutcomeKind.LOST):
        created.append(
            _add(
                db,
                submission,
                user,
                OutcomeKind.QUOTED,
                occurred_on,
                None,
                f"Recorded with the {WORDS[kind]} outcome, which needs a quote",
            )
        )
    created.append(_add(db, submission, user, kind, occurred_on, premium, text))
    moves.move_stage(db, submission, ENDS[kind], user=user, reason=text)
    db.flush()
    return created
