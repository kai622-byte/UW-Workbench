"""Outcomes after the hand-off (plan section 10, "Outcomes and stages"; depth contract DP2,
DP3, D2).

An outcome is a record on a submission that is ready for rating: indicated, quoted,
bound, lost or withdrawn, with the date, a time of day where the source gives one, a
note and, if the person has it, the premium exactly as the rating system reported it.

- Indicated holds the figure the underwriter typed from the rating system (DP2). At most
  one, before or without a quote; it leaves the submission open, is not a quote, and its
  figure is read by no rule and no score.
- Quoted leaves the submission open; bound, lost and withdrawn end it. Recording bound or
  lost creates the quoted outcome if none exists; a withdrawal with no quote is not one,
  and neither is lost after an indication with no quote (the owner, 22 November 2026).
- A quoted or bound outcome may carry a premium for each line, as reported. A line
  without one is unknown; the lines are never summed into the outcome's premium nor split
  from it. A later figure from the system of record takes a line's place, and the log
  keeps both figures (exposure research 6.2).

Every premium is stored as entered and never computed, compared or estimated. A person's
outcome and an imported row land through `land`, so every rule here holds for both.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import case, select
from sqlalchemy.orm import Session

from app import activity, clock
from app.enums import ActorType, Line, OutcomeKind, OutcomeSource, Stage
from app.models import Outcome, OutcomeImport, OutcomeLinePremium, Submission, User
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
# The kinds that may carry a premium for each line (exposure research 6.2).
WITH_LINE_PREMIUMS = (OutcomeKind.QUOTED, OutcomeKind.BOUND)
# Who records an outcome that is not a person's, as the log names it.
IMPORT_ACTOR = "outcome import"
# Numeric(16, 2): fourteen digits before the point, two after.
_LIMIT = Decimal(10) ** 14


class Refused(ValueError):
    """Why an outcome cannot be recorded, in words for the person who tried."""


@dataclass(frozen=True)
class Origin:
    """Where an outcome comes from: a person, or a row of an outcome import."""

    source: OutcomeSource
    user: User | None = None
    outcome_import: OutcomeImport | None = None

    @property
    def is_person(self) -> bool:
        return self.source == OutcomeSource.PERSON


def of(db: Session, submission: Submission) -> list[Outcome]:
    return list(
        db.scalars(
            select(Outcome)
            .where(
                Outcome.organisation_id == submission.organisation_id,
                Outcome.submission_id == submission.id,
            )
            # On one day: the indication, then the quote, then the ending.
            .order_by(
                Outcome.occurred_on,
                case(
                    (Outcome.kind == OutcomeKind.INDICATED, 0),
                    (Outcome.kind == OutcomeKind.QUOTED, 1),
                    else_=2,
                ),
                Outcome.created_at,
            )
        )
    )


def line_premiums_of(
    db: Session, outcome_ids: list[object]
) -> dict[object, list[OutcomeLinePremium]]:
    """Outcome id → its line premiums, in the order of the lines."""
    found: dict[object, list[OutcomeLinePremium]] = {}
    if not outcome_ids:
        return found
    order = {line: i for i, line in enumerate(Line)}
    rows = db.scalars(
        select(OutcomeLinePremium).where(OutcomeLinePremium.outcome_id.in_(outcome_ids))
    ).all()  # the outcomes' ids were read within one organisation
    for row in sorted(rows, key=lambda r: order[Line(r.line)]):
        found.setdefault(row.outcome_id, []).append(row)
    return found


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


def check_lines(
    submission: Submission, kind: OutcomeKind, given: dict[Line, Decimal] | None
) -> dict[Line, Decimal]:
    """The line premiums given, checked: each on a line of the submission not dropped,
    and only with a quoted or bound outcome."""
    if not given:
        return {}
    if kind not in WITH_LINE_PREMIUMS:
        raise Refused(
            f"A premium for each line goes with a quoted or bound outcome, not {WORDS[kind]}"
        )
    lines = set(submission.lines or [])
    checked: dict[Line, Decimal] = {}
    for line, premium in given.items():
        line = Line(line)
        if line not in lines:
            raise Refused(
                f"{line.value.replace('_', ' ').capitalize()} is not a line of this submission"
            )
        if line.value in submission.dropped:
            raise Refused(
                f"{line.value.replace('_', ' ').capitalize()} was dropped, so it has no premium"
            )
        value = check_premium(premium)
        if value is not None:
            checked[line] = value
    return checked


def moment(
    db: Session, submission: Submission, occurred_on: date, occurred_at: time | None
) -> datetime:
    """When an outcome happened: its time of day where it has one, in the organisation's
    own time zone (the time a person or a file gives is local); else noon UTC on its date,
    as the event record dates a day."""
    if occurred_at is None:
        return datetime.combine(occurred_on, time(12, 0), tzinfo=UTC)
    zone = clock.zone(db, submission.organisation_id)
    return datetime.combine(occurred_on, occurred_at, tzinfo=zone).astimezone(UTC)


def _log(
    db: Session,
    submission: Submission,
    origin: Origin,
    *,
    action: str,
    subject_type: str,
    subject_id: object,
    summary: str,
    details: dict[str, object],
) -> None:
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action=action,
        subject_type=subject_type,
        subject_id=subject_id,  # type: ignore[arg-type]
        submission_id=submission.id,
        summary=summary,
        user=origin.user if origin.is_person else None,
        actor_type=None if origin.is_person else ActorType.SYSTEM,
        actor_label=None if origin.is_person else IMPORT_ACTOR,
        details=details,
    )


def _add(
    db: Session,
    submission: Submission,
    origin: Origin,
    kind: OutcomeKind,
    occurred_on: date,
    occurred_at: time | None,
    premium: Decimal | None,
    note: str | None,
    line_premiums: dict[Line, Decimal] | None = None,
) -> Outcome:
    outcome = Outcome(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        kind=kind,
        occurred_on=occurred_on,
        occurred_at=occurred_at,
        premium=premium,
        source=origin.source,
        recorded_by_user_id=origin.user.id if origin.is_person and origin.user else None,
        note=note,
        import_id=origin.outcome_import.id if origin.outcome_import else None,
    )
    db.add(outcome)
    db.flush()
    for line, value in (line_premiums or {}).items():
        db.add(
            OutcomeLinePremium(
                organisation_id=submission.organisation_id,
                outcome_id=outcome.id,
                line=line,
                premium=value,
                source=origin.source,
                recorded_by_user_id=outcome.recorded_by_user_id,
                reported_on=occurred_on,
            )
        )
    db.flush()
    when = occurred_on.isoformat() + (f" at {occurred_at.strftime('%H:%M')}" if occurred_at else "")
    summary = f"Recorded {WORDS[kind]} on {when}"
    if kind == OutcomeKind.INDICATED:
        summary += ", with the figure from the rating system"
    elif premium is not None:
        summary += ", with the premium as reported"
    if line_premiums:
        count = len(line_premiums)
        summary += f", and a premium for {count} line{'s' if count != 1 else ''}"
    if not origin.is_person:
        summary += " (from an outcome import)"
    if note:
        summary += f": {note}"
    _log(
        db,
        submission,
        origin,
        action="outcome.recorded",
        subject_type="outcome",
        subject_id=outcome.id,
        summary=summary,
        # The premium stays in the outcome alone (design decision 6).
        details={
            "kind": kind.value,
            "occurred_on": occurred_on.isoformat(),
            **(
                {
                    "occurred_at": occurred_at.isoformat(),
                    # The moment, in UTC, the event record dates it at (DP3).
                    "occurred_moment": moment(db, submission, occurred_on, occurred_at).isoformat(),
                }
                if occurred_at
                else {}
            ),
            "premium_recorded": premium is not None,
            "line_premiums": sorted(line.value for line in line_premiums or {}),
            "source": origin.source.value,
            **({"import_id": str(origin.outcome_import.id)} if origin.outcome_import else {}),
            **({"note": note} if note else {}),
        },
    )
    if kind == OutcomeKind.QUOTED:
        from app.handoff import snapshot

        snapshot.take(db, submission, outcome, reconstructed=not origin.is_person)
    return outcome


def report_line_premium(
    db: Session,
    submission: Submission,
    outcome: Outcome,
    line: Line,
    premium: Decimal,
    origin: Origin,
    reported_on: date,
) -> str:
    """A line's premium reported again, for an outcome that holds one. The system of
    record's figure takes the place of a person's or an import's, logged with both; a
    figure from anywhere else never replaces one already held. Returns what happened:
    `added`, `replaced`, `same` or `kept`."""
    value = check_premium(premium)
    assert value is not None
    held = db.scalar(
        select(OutcomeLinePremium).where(
            OutcomeLinePremium.outcome_id == outcome.id, OutcomeLinePremium.line == line
        )
    )
    if held is None:
        db.add(
            OutcomeLinePremium(
                organisation_id=submission.organisation_id,
                outcome_id=outcome.id,
                line=line,
                premium=value,
                source=origin.source,
                recorded_by_user_id=origin.user.id if origin.is_person and origin.user else None,
                reported_on=reported_on,
            )
        )
        db.flush()
        _log(
            db,
            submission,
            origin,
            action="outcome.line_premium_reported",
            subject_type="outcome",
            subject_id=outcome.id,
            summary=(
                f"A premium for {_line_words(line)} reported on the {WORDS[outcome.kind]} outcome"
            ),
            details={"line": line.value, "source": origin.source.value},
        )
        return "added"
    if held.premium == value and held.source == origin.source:
        return "same"
    if origin.source != OutcomeSource.SYSTEM_OF_RECORD:
        return "kept"
    was, was_source = held.premium, held.source
    held.premium = value
    held.source = origin.source
    held.recorded_by_user_id = None
    held.reported_on = reported_on
    db.flush()
    # The one place a premium enters the log: the contract keeps both figures (D2).
    _log(
        db,
        submission,
        origin,
        action="outcome.line_premium_replaced",
        subject_type="outcome",
        subject_id=outcome.id,
        summary=(
            f"The system of record's premium for {_line_words(line)} took the place of "
            f"the one reported by {_source_words(OutcomeSource(was_source))}"
        ),
        details={
            "line": line.value,
            "was": str(was),
            "was_source": OutcomeSource(was_source).value,
            "now": str(value),
            "now_source": origin.source.value,
        },
    )
    return "replaced"


def _line_words(line: Line) -> str:
    return line.value.replace("_", " ")


def _source_words(source: OutcomeSource) -> str:
    return {
        OutcomeSource.PERSON: "a person",
        OutcomeSource.IMPORT: "an import",
        OutcomeSource.SYNTHETIC_HISTORY: "the synthetic history",
        OutcomeSource.SYSTEM_OF_RECORD: "the system of record",
    }[source]


def _before(occurred_on: date, occurred_at: time | None, earlier: Outcome) -> bool:
    """Whether an outcome on `occurred_on` (at `occurred_at`) comes before `earlier`: by
    date, and on the same date by time where both have one (both are the organisation's
    local time of day)."""
    if occurred_on != earlier.occurred_on:
        return occurred_on < earlier.occurred_on
    return (
        occurred_at is not None
        and earlier.occurred_at is not None
        and occurred_at < earlier.occurred_at
    )


def land(
    db: Session,
    submission: Submission,
    origin: Origin,
    *,
    kind: OutcomeKind,
    occurred_on: date,
    occurred_at: time | None = None,
    premium: Decimal | None = None,
    line_premiums: dict[Line, Decimal] | None = None,
    note: str | None = None,
    today: date | None = None,
) -> list[Outcome]:
    """Record an outcome on a submission ready for rating, from a person or an import;
    returns what was created (the quoted outcome first when bound or lost brings one with
    it). Raises `Refused` with the reason, changing nothing."""
    from app.handoff.endorsements import lock

    lock(db, submission)
    kind = OutcomeKind(kind)
    if submission.stage != Stage.READY_FOR_RATING:
        raise Refused("Outcomes are recorded once the submission is ready for rating")
    # A day's grace: the person's today may be ahead of the server's.
    if occurred_on > (today or clock.today(db, submission.organisation_id)) + timedelta(days=1):
        raise Refused("The date cannot be in the future")
    premium = check_premium(premium)
    lines = check_lines(submission, kind, line_premiums)
    text = (note or "").strip() or None
    held = of(db, submission)
    quoted = next((o for o in held if o.kind == OutcomeKind.QUOTED), None)
    indicated = next((o for o in held if o.kind == OutcomeKind.INDICATED), None)

    if kind == OutcomeKind.INDICATED:
        if indicated is not None:
            raise Refused(
                f"An indication is already recorded, on {indicated.occurred_on.isoformat()}"
            )
        if quoted is not None:
            raise Refused("An indication comes before the quote, and a quote is recorded")
        if premium is None:
            raise Refused("An indication holds the figure you got from the rating system: type it")
        return [_add(db, submission, origin, kind, occurred_on, occurred_at, premium, text)]

    if indicated is not None and _before(occurred_on, occurred_at, indicated):
        raise Refused(
            f"It cannot be {WORDS[kind]} before it was indicated "
            f"({indicated.occurred_on.isoformat()})"
        )
    if kind == OutcomeKind.QUOTED:
        if quoted is not None:
            raise Refused(f"A quote is already recorded, on {quoted.occurred_on.isoformat()}")
        return [_add(db, submission, origin, kind, occurred_on, occurred_at, premium, text, lines)]

    if quoted is not None and _before(occurred_on, occurred_at, quoted):
        raise Refused(
            f"It cannot be {WORDS[kind]} before it was quoted ({quoted.occurred_on.isoformat()})"
        )
    created: list[Outcome] = []
    # Bound needs a quote; so does lost, unless an indication is what was lost: lost after
    # an indication with no quote is not a quote (the owner, 22 November 2026).
    needs_quote = kind == OutcomeKind.BOUND or (kind == OutcomeKind.LOST and indicated is None)
    if quoted is None and needs_quote:
        created.append(
            _add(
                db,
                submission,
                origin,
                OutcomeKind.QUOTED,
                occurred_on,
                occurred_at,
                None,
                f"Recorded with the {WORDS[kind]} outcome, which needs a quote",
            )
        )
    created.append(
        _add(db, submission, origin, kind, occurred_on, occurred_at, premium, text, lines)
    )
    if origin.is_person:
        moves.move_stage(db, submission, ENDS[kind], user=origin.user, reason=text)
    else:
        moves.move_stage(db, submission, ENDS[kind], actor_label=IMPORT_ACTOR, reason=text)
        # An import reports the past: the submission closed when the outcome happened.
        submission.stage_entered_at = submission.closed_at = moment(
            db, submission, occurred_on, occurred_at
        )
    db.flush()
    return created


def record(
    db: Session,
    submission: Submission,
    user: User,
    *,
    kind: OutcomeKind,
    occurred_on: date,
    occurred_at: time | None = None,
    premium: Decimal | None = None,
    line_premiums: dict[Line, Decimal] | None = None,
    note: str | None = None,
    today: date | None = None,
) -> list[Outcome]:
    """A person records an outcome (`land`, as `user`)."""
    return land(
        db,
        submission,
        Origin(OutcomeSource.PERSON, user=user),
        kind=kind,
        occurred_on=occurred_on,
        occurred_at=occurred_at,
        premium=premium,
        line_premiums=line_premiums,
        note=note,
        today=today,
    )
