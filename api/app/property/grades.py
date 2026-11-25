"""Hazard and crime grades on a submission (`m2i-property`, `m5i-property`): fetch them
from the `location_grades` source and show the latest, per peril and kind of crime, with
the insured value at each grade.

Each fetch is stored whole with the time it was made; the screen shows the latest.
Grades are shown for what they are (synthetic at home). They are rule fields (depth
contract 4.4): the evaluator reads the latest through `latest` and cites each grade's
own record. A grade is outside data, not a fact, so no fact listener notices a new
fetch: `request` runs the submission's rules again itself (one call to triage's
re-score), and flags a completed decision that read a grade which has since changed.
A premises whose address is entered or corrected after a fetch is graded again
(`on_facts`). A premises a person removed is not graded and counts in no figure.

From the public sources (depth contract section 16, `m5k-hazards`): with
`LIVE_HAZARD_GRADES` on, a person's fetch is background work (H12). `ask` logs the
request and the endpoint commits before it schedules `fetch_in_new_session`, which reads
the addresses, lets go of its session while the services are asked, then stores the
answer in a new one and runs the same steps as a fetch from the stand-in. The topic
shows `Working` until the answer is stored, and reads the last answer that returned:
a failed try is stored and named, never read as grades (H11).
"""

from __future__ import annotations

import logging
import uuid
from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Annotated, Any

from fastapi import BackgroundTasks, Depends
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from app import activity
from app.background import after_response
from app.db import get_sessionmaker
from app.enums import (
    ActorType,
    Grade,
    GradeKind,
    GradeSubject,
    OutsideSource,
    OutsideStatus,
    Stage,
)
from app.models import (
    ActivityEvent,
    DecisionBasis,
    Location,
    LocationGrade,
    OutsideDataResult,
    OutsideFinding,
    Submission,
    User,
)
from app.outside import location_grades, public_hazards, sources
from app.outside.location_grades import ADDRESS_PARTS, CRIMES, GRADES, HAZARDS, kind_of
from app.property.schemas import (
    FailedTry,
    GradeCard,
    GradedPremises,
    GradeRule,
    GradesOut,
    GradeValue,
    HazardFinding,
    HighPeril,
    PremisesGrades,
)
from app.property.values import (
    address,
    gradable,
    has_property,
    present_buildings,
    present_locations,
    sum_of,
)

if TYPE_CHECKING:
    from app.decisions import FactChange

SOURCE = OutsideSource.LOCATION_GRADES
ACTOR = "Hazard and crime grades"
ASKED = "outside_data.asked"  # a person asked the public sources (H12)
# How long an unanswered request shows `Working`. Past it, the fetch is taken to have
# stopped (a restart), and the person may ask again.
WORKING_FOR = timedelta(minutes=10)

log = logging.getLogger(__name__)


class Refused(ValueError):
    """Why the grades cannot be fetched, in words for the person."""


def request(db: Session, submission: Submission, user: User | None) -> OutsideDataResult:
    """Ask the stand-in about every premises on the submission and store its answer, at
    once. The seed, a corrected address and a person with the public sources off."""
    found = sources().get(SOURCE)
    if found is None:
        raise Refused("The hazard and crime grades source is not connected")
    _check(submission)
    result = found.fetch(db, submission, user)
    _fetched(db, submission, user, result)
    return result


def _check(submission: Submission) -> None:
    if not gradable(submission):
        raise Refused("The submission has neither a property nor a general liability line")
    if not present_locations(submission):
        raise Refused("The submission has no premises to grade")


def _fetched(
    db: Session, submission: Submission, user: User | None, result: OutsideDataResult
) -> None:
    """What follows a stored fetch, from whichever connector: the log, the decisions that
    read a grade it changed, and the rules run again. A failed try changes no grade."""
    payload = result.payload or {}
    graded = sum(1 for e in payload.get("locations", []) if e.get("grades"))
    if result.status == OutsideStatus.FAILED:
        words = "Asking the public sources for hazard grades failed: " + "; ".join(
            public_hazards.SERVICES.get(f["service"], f["service"])
            + (f" for premises {f['premises']}" if f.get("premises") else "")
            + f", {f['reason']}"
            for f in payload.get("failed", [])
        )
    else:
        words = (
            f"Fetched hazard and crime grades from {result.connector}"
            f" ({'synthetic' if result.synthetic else 'public sources'})"
            f" for {graded} premises"
        )
        if payload.get("note"):
            words += f". {payload['note']}"
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="outside_data.requested",
        subject_type="outside_data_result",
        subject_id=result.id,
        submission_id=submission.id,
        summary=words,
        user=user,
        actor_type=None if user else ActorType.SYSTEM,
        actor_label=None if user else ACTOR,
        details={
            "source": str(SOURCE),
            "connector": result.connector,
            "status": str(result.status),
            "premises": graded,
        },
    )
    db.flush()
    if result.status == OutsideStatus.FAILED:
        return
    _flag_changed(db, submission, _graded(db, result))
    from app.risk import summary  # the risk lane's; imported late, it imports widely
    from app.triage import run  # triage's re-score; imported late, triage imports widely

    run.rerun_kept(db, submission, user)
    # No fact changed, so the summary's listener does not run: a score or rule result it
    # cites may have.
    summary.mark_if_changed(db, submission)


# -- from the public sources, in the background (H12) -----------------------------------------


def ask(db: Session, submission: Submission, user: User) -> ActivityEvent | None:
    """Log a person's request to the public sources, for the endpoint to commit and then
    schedule. None when one is already being answered: asking again does not start a
    second (it is safe to ask again)."""
    if sources().get(SOURCE) is None:
        raise Refused("The hazard and crime grades source is not connected")
    _check(submission)
    # One request at a time per submission: a second waits here, then sees the first.
    _lock(db, submission.id)
    if working(db, submission) is not None:
        return None
    asked = present_locations(submission)
    return activity.record(
        db,
        organisation_id=submission.organisation_id,
        action=ASKED,
        subject_type="submission",
        subject_id=submission.id,
        submission_id=submission.id,
        summary=(f"Asked the public sources for the hazard grades of {len(asked)} premises"),
        user=user,
        details={"source": str(SOURCE), "connector": public_hazards.NAME},
    )


def _lock(db: Session, submission_id: uuid.UUID) -> None:
    db.execute(select(Submission.id).where(Submission.id == submission_id).with_for_update())


def working(db: Session, submission: Submission) -> ActivityEvent | None:
    """The request to the public sources still being answered, if any."""
    event = db.scalar(
        select(ActivityEvent)
        .where(
            ActivityEvent.organisation_id == submission.organisation_id,
            ActivityEvent.submission_id == submission.id,
            ActivityEvent.action == ASKED,
        )
        .order_by(ActivityEvent.occurred_at.desc(), ActivityEvent.id.desc())
        .limit(1)
    )
    if event is None or event.occurred_at < datetime.now(UTC) - WORKING_FOR:
        return None
    answered = db.scalar(
        select(OutsideDataResult.id)
        .where(
            OutsideDataResult.organisation_id == submission.organisation_id,
            OutsideDataResult.submission_id == submission.id,
            OutsideDataResult.source == SOURCE,
            OutsideDataResult.payload["asked"].astext == str(event.id),
        )
        .limit(1)
    )
    return None if answered is not None else event


def store(
    db: Session,
    submission: Submission,
    user: User | None,
    answer: dict[str, Any],
    asked_id: uuid.UUID,
    asked_at: datetime,
) -> OutsideDataResult:
    """Store what the public sources answered to one request, and what follows."""
    result = location_grades.store_public(db, submission, user, answer, asked_at)
    result.payload = {**(result.payload or {}), "asked": str(asked_id)}
    db.flush()
    _fetched(db, submission, user, result)
    return result


def _asked_failed(reason: str) -> dict[str, Any]:
    """The answer when asking stopped before the services could answer."""
    return {
        "connector": public_hazards.NAME,
        "connector_version": public_hazards.VERSION,
        "locations": [],
        "failed": [{"premises": None, "service": "public_sources", "reason": reason}],
    }


def fetch_in_new_session(
    submission_id: uuid.UUID,
    user_id: uuid.UUID,
    asked_id: uuid.UUID,
    transport: public_hazards.Transport = None,
) -> None:
    """Ask the public sources and store the answer. No session is held while a service
    is awaited (the capacity rule of 22 November 2026). Whatever goes wrong, the request
    is settled: stored as a failed try, named, so the topic never waits on it."""
    asked_at = datetime.now(UTC)
    try:
        with get_sessionmaker()() as db:
            submission = db.get(Submission, submission_id)
            if submission is None:
                return
            premises = location_grades.premises_to_ask(submission)
        answer = public_hazards.ask(premises, transport)
    except Exception as exc:
        log.exception("asking the public hazard sources for %s failed", submission_id)
        answer = _asked_failed(f"stopped unexpectedly ({type(exc).__name__})")
    try:
        _store_in_new_session(submission_id, user_id, answer, asked_id, asked_at)
    except Exception as exc:
        log.exception("storing the public hazard grades for %s failed", submission_id)
        try:
            failed = _asked_failed(f"could not be stored ({type(exc).__name__})")
            _store_in_new_session(submission_id, user_id, failed, asked_id, asked_at)
        except Exception:
            log.exception("storing the failed try for %s failed too", submission_id)


def _store_in_new_session(
    submission_id: uuid.UUID,
    user_id: uuid.UUID,
    answer: dict[str, Any],
    asked_id: uuid.UUID,
    asked_at: datetime,
) -> None:
    with get_sessionmaker()() as db:
        # Attention items and the rules are written here: wait for any change to the
        # submission in flight, then read it as it now stands.
        _lock(db, submission_id)
        submission = db.get_one(Submission, submission_id, populate_existing=True)
        store(db, submission, db.get(User, user_id), answer, asked_id, asked_at)
        db.commit()


class Scheduler:
    """Runs a fetch from the public sources after the response. Tests replace it."""

    def __init__(self, background: BackgroundTasks) -> None:
        self._background = background

    def fetch(self, submission_id: uuid.UUID, user_id: uuid.UUID, asked_id: uuid.UUID) -> None:
        after_response(self._background, fetch_in_new_session, submission_id, user_id, asked_id)


def get_scheduler(background: BackgroundTasks) -> Scheduler:
    return Scheduler(background)


GradesScheduler = Annotated[Scheduler, Depends(get_scheduler)]


# -- what changed between fetches ------------------------------------------------------------

Graded = dict[tuple[uuid.UUID, str], tuple[str, uuid.UUID]]


def _graded(db: Session, result: OutsideDataResult | None) -> Graded:
    """(premises, subject) -> (grade, the grade's record) in one fetch."""
    if result is None:
        return {}
    return {
        (g.location_id, str(g.subject)): (str(g.grade), g.id)
        for g in db.scalars(
            select(LocationGrade).where(
                LocationGrade.organisation_id == result.organisation_id,
                LocationGrade.result_id == result.id,
            )
        )
    }


def _flag_changed(db: Session, submission: Submission, after: Graded) -> None:
    """An attention item for each completed decision that read a grade which the new
    fetch changed or no longer gives. Each grade a decision cites is read from its own
    record, whichever fetch it came from, so a fetch in between that changed nothing
    does not hide a later change. A premises a person removed is not asked about, so its
    grades are not compared: its removal flagged the decisions already. Nothing is
    reversed; a person decides."""
    from app.decisions import DECISION_LABELS
    from app.enums import DecisionKind
    from app.property.records import may_not_hold

    bases = db.scalars(
        select(DecisionBasis).where(
            DecisionBasis.organisation_id == submission.organisation_id,
            DecisionBasis.submission_id == submission.id,
            DecisionBasis.current.is_(True),
        )
    ).all()
    cited_ids = {
        uuid.UUID(r["subject_id"])
        for basis in bases
        for r in basis.facts
        if r["subject_type"] == "location_grade"
    }
    cited = (
        {
            g.id: g
            for g in db.scalars(
                select(LocationGrade).where(
                    LocationGrade.organisation_id == submission.organisation_id,
                    LocationGrade.id.in_(cited_ids),
                )
            )
        }
        if cited_ids
        else {}
    )
    present = {loc.id: loc.number for loc in present_locations(submission)}
    items = list(submission.attention or [])
    for basis in bases:
        label = DECISION_LABELS[DecisionKind(basis.decision)]
        for read in basis.facts:
            if read["subject_type"] != "location_grade":
                continue
            was = cited.get(uuid.UUID(read["subject_id"]))
            if was is None or was.location_id not in present:
                continue
            subject = str(was.subject)
            now = after.get((was.location_id, subject))
            if now is not None and now[0] == str(was.grade):
                continue
            may_not_hold(
                items,
                basis,
                f"The {subject.replace('_', ' ')} grade of premises {present[was.location_id]} has"
                f" changed since {label}: the decision may no longer hold",
                [read["field"]],
            )
    if items != (submission.attention or []):
        submission.attention = items


def on_facts(db: Session, submission: Submission, changes: list[FactChange]) -> None:
    """Listener (`FACT_LISTENERS`), for property's part of a premises or building added,
    corrected, removed or restored (the shared rows, `app.rows`, tell the listeners as
    for any change of value). Safe to run again.

    - A premises' address corrected, at any stage, loses its position, which was for the
      address it had (a position is never guessed from an address).
    - A premises or building removed: a completed decision that read a grade of it, or of
      its premises, is flagged (`app.property.records`).
    - An address entered, corrected or restored after the grades were fetched, in
      review, asks for the grades again, so no grade stands for an address the premises
      no longer has and a restored premises is graded. It fetches only while a premises
      has no grade at its address."""
    from app.property.records import flag_grade_decisions, removed_rows

    gone = {
        c.subject_id
        for c in changes
        if c.subject_type in ("location", "building") and c.value is None and c.value_changed
    }
    if gone:
        flag_grade_decisions(db, submission, removed_rows(submission, gone))
    address_changes = [
        c
        for c in changes
        if c.subject_type == "location" and c.field in ADDRESS_PARTS and c.value_changed
    ]
    # A correction: one value for another. A removal (to nothing) or a first value is not.
    corrected = {
        c.subject_id for c in address_changes if c.previous is not None and c.value is not None
    }
    for loc in submission.locations:
        # Removed or not: a position kept for the old address would come back with it.
        if loc.id in corrected and (loc.latitude is not None or loc.longitude is not None):
            loc.latitude = None
            loc.longitude = None
            activity.record(
                db,
                organisation_id=submission.organisation_id,
                action="premises.position_cleared",
                subject_type="location",
                subject_id=loc.id,
                submission_id=submission.id,
                summary=f"Position of premises {loc.number} cleared: its address changed",
                actor_type=ActorType.SYSTEM,
                actor_label=ACTOR,
            )
    if not address_changes or submission.stage != Stage.IN_REVIEW or not gradable(submission):
        return
    result = latest(db, submission)
    if result is None or not present_locations(submission):
        return  # never fetched: a person asks for them
    if location_grades.live() and result.connector == public_hazards.NAME:
        # The public sources are asked only in the background, never inside a change of
        # value: the topic says the address changed, and a person refreshes. Grades the
        # stand-in gave are graded again at once, as with the setting off.
        return
    asked = {int(e["number"]): e for e in (result.payload or {}).get("locations", [])}
    if not any(
        loc.number not in asked or _moved(loc, asked[loc.number])
        for loc in present_locations(submission)
    ):
        return
    try:
        request(db, submission, None)
    except Refused:
        return  # the source is not connected: the topic says so when it is opened


def latest(db: Session, submission: Submission) -> OutsideDataResult | None:
    """The last answer that returned: a failed try holds no grade (H11), so the grades,
    the rules and every figure keep reading the answer before it."""
    found: OutsideDataResult | None = db.scalar(
        select(OutsideDataResult)
        .where(
            OutsideDataResult.organisation_id == submission.organisation_id,
            OutsideDataResult.submission_id == submission.id,
            OutsideDataResult.source == SOURCE,
            OutsideDataResult.status != OutsideStatus.FAILED,
        )
        .order_by(OutsideDataResult.requested_at.desc(), OutsideDataResult.id.desc())
        .limit(1)
    )
    return found


def _last_failed(
    db: Session, submission: Submission, shown: OutsideDataResult | None
) -> FailedTry | None:
    """The last try, when it failed after the answer shown."""
    last: OutsideDataResult | None = db.scalar(
        select(OutsideDataResult)
        .where(
            OutsideDataResult.organisation_id == submission.organisation_id,
            OutsideDataResult.submission_id == submission.id,
            OutsideDataResult.source == SOURCE,
        )
        .order_by(OutsideDataResult.requested_at.desc(), OutsideDataResult.id.desc())
        .limit(1)
    )
    if last is None or last.status != OutsideStatus.FAILED or (shown and last.id == shown.id):
        return None
    failed = (last.payload or {}).get("failed", [])
    return FailedTry(
        at=last.requested_at,
        services=sorted(
            {
                public_hazards.SERVICES.get(str(f.get("service")), str(f.get("service")))
                for f in failed
            }
        ),
        premises=sorted({int(f["premises"]) for f in failed if f.get("premises")}),
    )


def _findings(db: Session, result: OutsideDataResult) -> dict[int, list[HazardFinding]]:
    """The flood zone, elevation and seismic findings of an answer, by premises (H10)."""
    out: dict[int, list[HazardFinding]] = {}
    order = {kind: i for i, kind in enumerate(public_hazards.FINDING_KINDS)}
    rows = db.scalars(
        select(OutsideFinding).where(
            OutsideFinding.organisation_id == result.organisation_id,
            OutsideFinding.result_id == result.id,
        )
    ).all()
    hiders = {f.hidden_by_user_id for f in rows if f.hidden_by_user_id}
    names = {
        u.id: u.name
        for u in db.scalars(
            select(User).where(User.organisation_id == result.organisation_id, User.id.in_(hiders))
        )
    }
    for f in rows:
        number = (f.details or {}).get("premises")
        if number is None:
            continue
        out.setdefault(int(number), []).append(
            HazardFinding(
                id=f.id,
                kind=f.kind,
                summary=f.summary,
                source=f.source_reference,
                hidden=f.hidden,
                hidden_reason=f.hidden_reason,
                hidden_by=names.get(f.hidden_by_user_id) if f.hidden_by_user_id else None,
            )
        )
    for found in out.values():
        found.sort(key=lambda x: order.get(x.kind, len(order)))
    return out


def _fetches(db: Session, submission: Submission) -> int:
    """The answers that returned; a failed try is named on its own (`last_failed`)."""
    return len(
        db.scalars(
            select(OutsideDataResult.id).where(
                OutsideDataResult.organisation_id == submission.organisation_id,
                OutsideDataResult.submission_id == submission.id,
                OutsideDataResult.source == SOURCE,
                OutsideDataResult.status != OutsideStatus.FAILED,
            )
        ).all()
    )


def grades(db: Session, submission: Submission) -> GradesOut:
    source = location_grades.answering()
    locations = present_locations(submission)
    result = latest(db, submission)
    base = GradesOut(
        has_property=has_property(submission),
        gradable=gradable(submission),
        source_name=source.name,
        synthetic=source.synthetic,
        premises=len(locations),
        working=working(db, submission) is not None,
        last_failed=_last_failed(db, submission, result),
    )
    if result is None:
        # No grade fetched: a rule on a grade could not be evaluated on any premises.
        return base.model_copy(update={"rules": rules_on_grades(db, submission, {})})
    rows = db.scalars(
        select(LocationGrade).where(
            LocationGrade.organisation_id == submission.organisation_id,
            LocationGrade.result_id == result.id,
        )
    ).all()
    by_location: dict[object, dict[str, Grade]] = {}
    for g in rows:
        by_location.setdefault(g.location_id, {})[str(g.subject)] = g.grade
    asked = {int(entry["number"]): entry for entry in (result.payload or {}).get("locations", [])}
    public = result.connector == public_hazards.NAME
    findings = _findings(db, result) if public else {}
    cards = []
    for subject in (*HAZARDS, *CRIMES):
        found = [
            by_location[loc.id][subject]
            for loc in locations
            if subject in by_location.get(loc.id, {})
        ]
        spread = Counter(found)
        highest = max(found, key=GRADES.index) if found else None
        cards.append(
            GradeCard(
                kind=kind_of(subject),
                subject=subject,
                highest=highest,
                at_highest=spread[highest] if highest else 0,
                spread={grade: spread.get(grade, 0) for grade in GRADES},
                not_graded=len(locations) - len(found),
                at_highest_premises=[
                    loc.number
                    for loc in locations
                    if highest and by_location.get(loc.id, {}).get(subject) == highest
                ],
                by_grade=value_by_grade(locations, by_location, subject),
                does_not_apply_premises=[
                    loc.number
                    for loc in locations
                    if subject in by_location.get(loc.id, {})
                    and str(subject) in asked.get(loc.number, {}).get("does_not_apply", [])
                ],
            )
        )
    high = GRADES.index(Grade.HIGH)
    high_perils = [
        HighPeril(
            subject=card.subject,
            highest=card.highest,
            premises=sum(n for grade, n in card.spread.items() if GRADES.index(grade) >= high),
        )
        for card in cards
        if card.kind == GradeKind.HAZARD
        and card.highest is not None
        and GRADES.index(card.highest) >= high
    ]
    requester = (
        db.scalar(
            select(User.name).where(
                User.id == result.requested_by_user_id,
                User.organisation_id == submission.organisation_id,
            )
        )
        if result.requested_by_user_id
        else None
    )
    return base.model_copy(
        update={
            "synthetic": result.synthetic,
            "source_name": result.connector,
            "public": public,
            "note": (result.payload or {}).get("note"),
            "fetched_at": result.requested_at,
            "status": result.status,
            "requested_by": requester,
            "fetches": _fetches(db, submission),
            "cards": cards,
            "high_perils": high_perils,
            "rules": rules_on_grades(db, submission, by_location),
            "by_premises": [
                PremisesGrades(
                    location_id=loc.id,
                    number=loc.number,
                    address=address(loc),
                    grades=by_location.get(loc.id, {}),
                    address_changed=_moved(loc, asked.get(loc.number)),
                    not_graded_reason=(
                        str(asked[loc.number]["not_graded"])
                        if loc.number in asked and asked[loc.number].get("not_graded")
                        else None
                    ),
                    **(_public_premises(asked.get(loc.number, {}), findings) if public else {}),
                )
                for loc in locations
            ],
        }
    )


def _public_premises(
    entry: dict[str, Any], findings: dict[int, list[HazardFinding]]
) -> dict[str, Any]:
    """What the public sources said of one premises beyond its grades."""
    if not entry:
        return {}
    matched = entry.get("matched") or {}
    tract = entry.get("tract") or {}
    return {
        "matched_address": matched.get("address"),
        "tract": tract.get("tract"),
        "tracts_here": [str(t.get("tract")) for t in entry.get("tracts_here", [])],
        "unknown": {
            GradeSubject(subject): words for subject, words in entry.get("unknown", {}).items()
        },
        "does_not_apply": [GradeSubject(s) for s in entry.get("does_not_apply", [])],
        "findings": findings.get(int(entry["number"]), []),
        "findings_failed": [
            public_hazards.SERVICES.get(f["service"], f["service"])
            for f in entry.get("findings_failed", [])
        ],
    }


_RULE_SETS = {"appetite_rules": "Appetite rules", "playbook_rules": "Playbook"}


def rules_on_grades(
    db: Session, submission: Submission, by_location: dict[object, dict[str, Grade]]
) -> list[GradeRule]:
    """Each rule of the current appetite and playbook runs that tests a premises' grade,
    with what it said: the premises it fired on and their grades, or the premises with no
    grade it needed. The evaluator decides; this only reads its results."""
    from app.enums import EvaluationKind, RuleResultKind
    from app.models import ConfigVersion, Rule, RuleResult
    from app.rules.evaluate import current_evaluation
    from app.rules.vocabulary import vocabulary
    from app.rules.wording import word_rule

    locations = {loc.id: loc for loc in present_locations(submission)}
    out: list[GradeRule] = []
    for kind in (EvaluationKind.APPETITE_RULES, EvaluationKind.PLAYBOOK_RULES):
        evaluation = current_evaluation(db, submission, kind)
        if evaluation is None:
            continue
        # The words of the version the rules ran under, not of the current one.
        version = db.get(ConfigVersion, evaluation.version_id)
        vocab = None
        for result, rule in db.execute(
            select(RuleResult, Rule)
            .join(Rule, Rule.id == RuleResult.rule_id)
            .where(
                RuleResult.organisation_id == submission.organisation_id,
                RuleResult.evaluation_id == evaluation.id,
            )
            .order_by(Rule.ordinal)
        ).all():
            subjects = [
                str(c["field"]).removeprefix("grade_")
                for c in rule.conditions or []
                if str(c.get("field", "")).startswith("grade_")
            ]
            if not subjects:
                continue
            if vocab is None:
                vocab = vocabulary(db, submission.organisation_id, version)
            if result.result == RuleResultKind.FIRED:
                # A rule on a building tests its premises' grade: name the premises.
                premises_of = {b.id: loc.id for loc in locations.values() for b in loc.buildings}
                ids = [uuid.UUID(str(x["id"])) for x in result.subjects or [] if x.get("id")]
                found = {premises_of.get(i, i) for i in ids}
                named = [locations[i] for i in found if i in locations]
            elif result.result == RuleResultKind.COULD_NOT_EVALUATE:
                named = [
                    loc
                    for loc in locations.values()
                    if any(sub not in by_location.get(loc.id, {}) for sub in subjects)
                ]
            else:
                named = []
            out.append(
                GradeRule(
                    rule_id=rule.id,
                    rule_set=_RULE_SETS.get(str(kind), str(kind)),
                    version_number=version.number if version else None,
                    name=rule.name,
                    words=word_rule(vocab, rule),
                    result=str(result.result),
                    subjects=subjects,
                    premises=[
                        GradedPremises(
                            location_id=loc.id,
                            number=loc.number,
                            address=address(loc),
                            grades={sub: by_location.get(loc.id, {}).get(sub) for sub in subjects},
                        )
                        for loc in sorted(named, key=lambda x: x.number)
                    ],
                )
            )
    return out


def value_by_grade(
    locations: list[Location], by_location: dict[object, dict[str, Grade]], subject: str
) -> list[GradeValue]:
    """The premises at each grade of one subject and their insured value (decision P31:
    unknown when a building's value is), highest grade first, then the premises not
    graded. Only grades some premises has are listed."""
    groups: dict[Grade | None, list[Location]] = {}
    for loc in locations:
        groups.setdefault(by_location.get(loc.id, {}).get(subject), []).append(loc)
    order: list[Grade | None] = [g for g in reversed(GRADES) if g in groups]
    if None in groups:
        order.append(None)
    out = []
    for grade in order:
        buildings = [b for loc in groups[grade] for b in present_buildings(loc)]
        out.append(
            GradeValue(
                grade=grade,
                premises=len(groups[grade]),
                buildings=len(buildings),
                value=sum_of(buildings, "total"),
            )
        )
    return out


def insured_value_by_grade(
    db: Session, submission: Submission
) -> dict[GradeSubject, list[GradeValue]]:
    """For every subject, the insured value at each grade in the latest fetch, with the
    premises not graded and their value. The Exposure topic and the portfolio call this,
    so every screen says the same."""
    return insured_value_by_grade_all(db, submission.organisation_id, [submission])[submission.id]


def insured_value_by_grade_all(
    db: Session, organisation_id: uuid.UUID, submissions: list[Submission]
) -> dict[uuid.UUID, dict[GradeSubject, list[GradeValue]]]:
    """`insured_value_by_grade` for each of `submissions` in two queries, not two each: the
    portfolio reads the whole book. The latest answer is `latest`'s: the last that did not
    fail, by when it was asked, then id."""
    ids = [s.id for s in submissions]
    results = {
        r.submission_id: r.id
        for r in db.scalars(
            select(OutsideDataResult)
            .where(
                OutsideDataResult.organisation_id == organisation_id,
                OutsideDataResult.submission_id.in_(ids),
                OutsideDataResult.source == SOURCE,
                OutsideDataResult.status != OutsideStatus.FAILED,
            )
            .order_by(
                OutsideDataResult.submission_id,
                OutsideDataResult.requested_at.desc(),
                OutsideDataResult.id.desc(),
            )
            .ext(distinct_on(OutsideDataResult.submission_id))
        )
    }
    by_result: dict[uuid.UUID, dict[object, dict[str, Grade]]] = {}
    if results:
        for g in db.scalars(
            select(LocationGrade).where(
                LocationGrade.organisation_id == organisation_id,
                LocationGrade.result_id.in_(list(results.values())),
            )
        ):
            by_result.setdefault(g.result_id, {}).setdefault(g.location_id, {})[str(g.subject)] = (
                g.grade
            )
    out: dict[uuid.UUID, dict[GradeSubject, list[GradeValue]]] = {}
    for submission in submissions:
        result_id = results.get(submission.id)
        by_location = by_result.get(result_id, {}) if result_id else {}
        locations = present_locations(submission)
        out[submission.id] = {
            subject: value_by_grade(locations, by_location, subject)
            for subject in (*HAZARDS, *CRIMES)
        }
    return out


def _moved(location: object, asked: dict[str, object] | None) -> bool:
    """Whether the premises' address differs from the one that was graded."""
    if asked is None:
        return False
    return any(
        str(getattr(location, key) or "").strip().lower()
        != str(asked.get(key) or "").strip().lower()
        for key in ("street", "city", "state", "postal_code")
    )
