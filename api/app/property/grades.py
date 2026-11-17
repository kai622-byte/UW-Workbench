"""Hazard and crime grades on a submission (`m2i-property`): fetch them from the
`location_grades` source and show the latest, per peril and kind of crime.

Each fetch is stored whole with the time it was made; the screen shows the latest.
Grades are shown for what they are (synthetic at home) and decide nothing: they are not
rule fields in this iteration.
"""

from __future__ import annotations

from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import activity
from app.enums import Grade, GradeKind, OutsideSource
from app.models import LocationGrade, OutsideDataResult, Submission, User
from app.outside import sources
from app.outside.location_grades import CRIMES, GRADES, HAZARDS, kind_of
from app.property.schemas import GradeCard, GradesOut, HighPeril, PremisesGrades
from app.property.values import address, has_property

SOURCE = OutsideSource.LOCATION_GRADES


class Refused(ValueError):
    """Why the grades cannot be fetched, in words for the person."""


def request(db: Session, submission: Submission, user: User | None) -> OutsideDataResult:
    """Ask the grades source about every premises on the submission and store its answer."""
    found = sources().get(SOURCE)
    if found is None:
        raise Refused("The hazard and crime grades source is not connected")
    if not has_property(submission):
        raise Refused("The submission has no property line")
    if not submission.locations:
        raise Refused("The submission has no premises to grade")
    result = found.fetch(db, submission, user)
    graded = sum(1 for e in (result.payload or {}).get("locations", []) if e.get("grades"))
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="outside_data.requested",
        subject_type="outside_data_result",
        subject_id=result.id,
        submission_id=submission.id,
        summary=(
            f"Fetched hazard and crime grades from {found.name}"
            f" ({'synthetic' if found.synthetic else 'live'})"
            f" for {graded} premises"
        ),
        user=user,
        details={"source": str(SOURCE), "status": str(result.status), "premises": graded},
    )
    return result


def latest(db: Session, submission: Submission) -> OutsideDataResult | None:
    found: OutsideDataResult | None = db.scalar(
        select(OutsideDataResult)
        .where(
            OutsideDataResult.organisation_id == submission.organisation_id,
            OutsideDataResult.submission_id == submission.id,
            OutsideDataResult.source == SOURCE,
        )
        .order_by(OutsideDataResult.requested_at.desc(), OutsideDataResult.id.desc())
        .limit(1)
    )
    return found


def _fetches(db: Session, submission: Submission) -> int:
    return len(
        db.scalars(
            select(OutsideDataResult.id).where(
                OutsideDataResult.organisation_id == submission.organisation_id,
                OutsideDataResult.submission_id == submission.id,
                OutsideDataResult.source == SOURCE,
            )
        ).all()
    )


def grades(db: Session, submission: Submission) -> GradesOut:
    source = sources()[SOURCE]
    locations = sorted(submission.locations, key=lambda loc: loc.number)
    base = GradesOut(
        has_property=has_property(submission),
        source_name=source.name,
        synthetic=source.synthetic,
        premises=len(locations),
    )
    result = latest(db, submission)
    if result is None:
        return base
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
            "fetched_at": result.requested_at,
            "status": result.status,
            "requested_by": requester,
            "fetches": _fetches(db, submission),
            "cards": cards,
            "high_perils": high_perils,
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
                )
                for loc in locations
            ],
        }
    )


def _moved(location: object, asked: dict[str, object] | None) -> bool:
    """Whether the premises' address differs from the one that was graded."""
    if asked is None:
        return False
    return any(
        str(getattr(location, key) or "").strip().lower()
        != str(asked.get(key) or "").strip().lower()
        for key in ("street", "city", "state", "postal_code")
    )
