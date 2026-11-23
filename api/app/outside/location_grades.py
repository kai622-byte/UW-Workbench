"""Hazard and crime grades for each premises: the second outside source (contract
section 4.2, decision P28).

At home the source is a deterministic stand-in. It grades each location from its place:
a lean by state (storm surge on the Gulf and southern Atlantic coast, hail and tornado on
the plains, earthquake in the west and along the New Madrid zone, lightning in the
south-east, wildfire in the west), moved up or down a step by a hash of the address. The
same address always gets the same grades; nothing is read from the clock or from global
random state. Every result it stores is marked synthetic and shown that way.

A real source replaces `_grade_location` and keeps the rest: the answer as received is
stored unchanged in `payload`, and each grade becomes a `location_grade` row.

Who answers (depth contract section 16, lane `m5k-hazards`): with `LIVE_HAZARD_GRADES` off,
the stand-in, as above. With it on, the public services (`app.outside.public_hazards`),
asked in the background; `store_public` stores what they answered. If no premises was
found, the stand-in answers instead, labelled synthetic, with a line saying so (H4).
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.config import get_settings
from app.enums import Grade, GradeKind, GradeSubject, OutsideSource, OutsideStatus
from app.models import (
    Location,
    LocationGrade,
    OutsideDataResult,
    OutsideFinding,
    Submission,
    User,
)
from app.outside import public_hazards

GRADES: tuple[Grade, ...] = (
    Grade.VERY_LOW,
    Grade.LOW,
    Grade.MODERATE,
    Grade.HIGH,
    Grade.VERY_HIGH,
)
HAZARDS: tuple[GradeSubject, ...] = (
    GradeSubject.FLOOD,
    GradeSubject.HAIL,
    GradeSubject.LIGHTNING,
    GradeSubject.TORNADO,
    GradeSubject.STORM_SURGE,
    GradeSubject.EARTHQUAKE,
    GradeSubject.WILDFIRE,
)
CRIMES: tuple[GradeSubject, ...] = (
    GradeSubject.BURGLARY,
    GradeSubject.THEFT,
    GradeSubject.VANDALISM,
    GradeSubject.ROBBERY,
    GradeSubject.ASSAULT,
)
# The order the stand-in reads the address's hash in. The subjects added by the depth
# contract (DP11, E13) come last, so an address keeps the grades it had before them.
_HASH_ORDER: tuple[GradeSubject, ...] = (
    GradeSubject.FLOOD,
    GradeSubject.HAIL,
    GradeSubject.LIGHTNING,
    GradeSubject.TORNADO,
    GradeSubject.STORM_SURGE,
    GradeSubject.EARTHQUAKE,
    GradeSubject.BURGLARY,
    GradeSubject.THEFT,
    GradeSubject.VANDALISM,
    GradeSubject.WILDFIRE,
    GradeSubject.ROBBERY,
    GradeSubject.ASSAULT,
)


def kind_of(subject: GradeSubject) -> GradeKind:
    return GradeKind.HAZARD if subject in HAZARDS else GradeKind.CRIME


# The lean by state, as a step on the five grades (0 very low to 4 very high). A state
# not listed takes the default. Invented for the synthetic world, not a real map.
_GULF = {"TX", "LA", "MS", "AL", "FL"}
_SOUTH_ATLANTIC = {"GA", "SC", "NC"}
_OTHER_COAST = {"VA", "MD", "DE", "NJ", "NY", "CT", "RI", "MA", "NH", "ME", "CA", "OR", "WA"}
_PLAINS = {"TX", "OK", "KS", "NE", "SD", "ND", "CO", "WY", "MT", "MN", "IA", "MO", "NM"}
_TORNADO = {"OK", "KS", "NE", "TX", "MO", "AR", "IA", "IL", "IN", "MS", "AL", "TN", "KY", "LA"}
_QUAKE_WEST = {"CA"}
_QUAKE = {"OR", "WA", "NV", "UT", "ID", "MT", "AK", "HI"}
_QUAKE_MIDWEST = {"MO", "TN", "AR", "KY", "SC"}
_LIGHTNING_HIGH = {"FL"}
_LIGHTNING = {"LA", "MS", "AL", "GA", "SC", "NC", "TX", "OK", "TN"}
_LIGHTNING_LOW = {"CA", "OR", "WA"}
_WILDFIRE_HIGH = {"CA"}
_WILDFIRE = {"OR", "WA", "NV", "AZ", "NM", "CO", "UT", "ID", "MT", "WY"}
_WILDFIRE_SOME = {"TX", "OK", "SD", "NE", "FL", "AK", "HI"}


def _lean(subject: GradeSubject, state: str) -> int:
    s = state.upper()
    if subject == GradeSubject.STORM_SURGE:
        return 3 if s in _GULF else 2 if s in _SOUTH_ATLANTIC else 1 if s in _OTHER_COAST else 0
    if subject == GradeSubject.HAIL:
        return 3 if s in _PLAINS else 1 if s in _LIGHTNING_LOW else 2
    if subject == GradeSubject.TORNADO:
        return 3 if s in _TORNADO else 0 if s in _QUAKE_WEST | _LIGHTNING_LOW else 1
    if subject == GradeSubject.EARTHQUAKE:
        return 4 if s in _QUAKE_WEST else 3 if s in _QUAKE else 2 if s in _QUAKE_MIDWEST else 0
    if subject == GradeSubject.LIGHTNING:
        return (
            4 if s in _LIGHTNING_HIGH else 3 if s in _LIGHTNING else 1 if s in _LIGHTNING_LOW else 2
        )
    if subject == GradeSubject.FLOOD:
        return 3 if s in {"LA", "FL"} else 2 if s in _GULF | _SOUTH_ATLANTIC else 1
    if subject == GradeSubject.WILDFIRE:
        return (
            4 if s in _WILDFIRE_HIGH else 3 if s in _WILDFIRE else 1 if s in _WILDFIRE_SOME else 0
        )
    if subject in (GradeSubject.ROBBERY, GradeSubject.ASSAULT):
        return 1  # violent crime: low, moved by the address
    return 2  # crime: moderate, moved by the address


def _step(digest: bytes, at: int, subject: GradeSubject, lean: int) -> int:
    """The address's own step from the lean: mostly none, sometimes one up or down. A
    lean of very low stays very low for storm surge (no coast, no surge)."""
    if subject == GradeSubject.STORM_SURGE and lean == 0:
        return 0
    roll = digest[at] % 10
    shift = -1 if roll < 2 else 1 if roll >= 7 else 0
    if kind_of(subject) == GradeKind.CRIME and roll == 9:
        shift = 2
    return max(0, min(len(GRADES) - 1, lean + shift))


def _grade_location(street: str, city: str, state: str, postal_code: str) -> dict[str, str]:
    """What the stand-in answers for one address: deterministic for its inputs."""
    key = "|".join(p.strip().lower() for p in (street, city, state, postal_code))
    digest = hashlib.sha256(key.encode()).digest()
    return {
        str(subject): str(GRADES[_step(digest, i, subject, _lean(subject, state))])
        for i, subject in enumerate(_HASH_ORDER)
    }


ADDRESS_PARTS = ("street", "city", "state", "postal_code")


def complete(location: Location) -> bool:
    """Whether the address can be graded: every part given. An address read only in part
    gets no grade, never one made up from what is there."""
    return all(str(getattr(location, part) or "").strip() for part in ADDRESS_PARTS)


def _address(location: Location) -> dict[str, Any]:
    return {
        "number": location.number,
        "street": location.street,
        "city": location.city,
        "state": location.state,
        "postal_code": location.postal_code,
    }


class LocationGrades:
    """The stand-in source, as `app.outside.Source` describes one."""

    def __init__(self) -> None:
        self.key: OutsideSource = OutsideSource.LOCATION_GRADES
        self.name = "location-grades-stand-in"
        # 2: wildfire, robbery and assault (depth contract DP11); the others as before.
        self.version = "2"
        self.synthetic = True

    def fetch(self, db: Session, submission: Submission, user: User | None) -> OutsideDataResult:
        # A premises a person removed (depth contract DP12) is not asked about.
        locations = sorted(
            (loc for loc in submission.locations if loc.removed_at is None),
            key=lambda loc: loc.number,
        )
        answered = [
            {
                **_address(loc),
                "grades": _grade_location(loc.street, loc.city, loc.state, loc.postal_code)
                if complete(loc)
                else {},
                **({} if complete(loc) else {"not_graded": "address incomplete"}),
            }
            for loc in locations
        ]
        graded = any(entry["grades"] for entry in answered)
        result = OutsideDataResult(
            organisation_id=submission.organisation_id,
            submission_id=submission.id,
            insured_id=submission.insured_id,
            source=self.key,
            connector=self.name,
            connector_version=self.version,
            requested_by_user_id=user.id if user else None,
            requested_at=datetime.now(UTC),
            status=OutsideStatus.RETURNED if graded else OutsideStatus.NO_MATCH,
            payload={"locations": answered},
            synthetic=self.synthetic,
        )
        db.add(result)
        db.flush()
        for loc, answer in zip(locations, answered, strict=True):
            for subject, grade in answer["grades"].items():
                db.add(
                    LocationGrade(
                        organisation_id=submission.organisation_id,
                        location_id=loc.id,
                        result_id=result.id,
                        kind=kind_of(GradeSubject(subject)),
                        subject=GradeSubject(subject),
                        grade=Grade(grade),
                    )
                )
        db.flush()
        return result


SOURCE = LocationGrades()


# -- who answers (depth contract 16) -----------------------------------------------------------


class PublicHazards:
    """The public services as a connector: its name, version and that it is not
    synthetic. It does not fetch with a session (H12): `public_hazards.ask` asks, with
    none held, and `store_public` stores the answer."""

    key: OutsideSource = OutsideSource.LOCATION_GRADES
    name = public_hazards.NAME
    version = public_hazards.VERSION
    synthetic = False


PUBLIC = PublicHazards()
NO_ADDRESS_FOUND = (
    "No premises was found by the public sources (no complete address the Census"
    " Bureau's geocoder matched to one place): the stand-in answered"
)


def live() -> bool:
    """Whether the public services answer (H2). Off by default; the test suite forces it
    off, and the seed fetches through the stand-in whatever it says."""
    return get_settings().live_hazard_grades


def answering() -> LocationGrades | PublicHazards:
    """The connector a fetch now would ask first."""
    return PUBLIC if live() else SOURCE


def premises_to_ask(submission: Submission) -> list[public_hazards.Premises]:
    """The premises a person has not removed, as the services are asked about them."""
    return [
        public_hazards.Premises(
            number=loc.number,
            street=loc.street or "",
            city=loc.city or "",
            state=loc.state or "",
            postal_code=loc.postal_code or "",
        )
        for loc in sorted(
            (loc for loc in submission.locations if loc.removed_at is None),
            key=lambda loc: loc.number,
        )
    ]


PREMISES_CHANGED = "the premises changed while the public sources were asked; refresh to ask again"


def _changed_while_asked(submission: Submission, entries: list[dict[str, Any]]) -> bool:
    """Whether a premises was added, removed or given another address after the request
    read them: the answer is for the premises as they were."""
    asked = {
        int(e["number"]): tuple(str(e.get(part) or "") for part in ADDRESS_PARTS) for e in entries
    }
    now = {
        p.number: (p.street, p.city, p.state, p.postal_code) for p in premises_to_ask(submission)
    }
    return asked != now


def store_public(
    db: Session,
    submission: Submission,
    user: User | None,
    answer: dict[str, Any],
    asked_at: datetime,
) -> OutsideDataResult:
    """Store what the public services answered (H3, H4, H10, H11).

    - The geocoder or the Index failed for any premises: `failed`, with no grades and no
      findings; the stand-in does not fill in.
    - At least one premises found: the public services' answer, not synthetic, with a
      grade for each hazard the Index rated and a finding for each service that answered.
    - None found: the stand-in answers, labelled synthetic, and says no address was found.
    """
    entries = answer.get("locations", [])
    if not answer.get("failed") and _changed_while_asked(submission, entries):
        # Graded as they stand now, they would carry an answer the services never gave.
        answer = {**answer, "failed": [{"premises": None, "service": "public_sources",
                                         "reason": PREMISES_CHANGED}]}  # fmt: skip
    if not answer.get("failed") and not any(public_hazards.found(e) for e in entries):
        result = SOURCE.fetch(db, submission, user)
        result.requested_at = asked_at
        result.payload = {
            **(result.payload or {}),
            "note": NO_ADDRESS_FOUND,
            "public_sources": answer,
        }
        db.flush()
        return result
    failed = bool(answer.get("failed"))
    result = OutsideDataResult(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        insured_id=submission.insured_id,
        source=PUBLIC.key,
        connector=PUBLIC.name,
        connector_version=PUBLIC.version,
        requested_by_user_id=user.id if user else None,
        requested_at=asked_at,
        status=OutsideStatus.FAILED if failed else OutsideStatus.RETURNED,
        payload=answer,
        synthetic=PUBLIC.synthetic,
    )
    db.add(result)
    db.flush()
    if failed:
        return result
    locations = {loc.number: loc for loc in submission.locations if loc.removed_at is None}
    for entry in entries:
        loc = locations.get(int(entry["number"]))
        if loc is None or not public_hazards.found(entry):
            continue
        for subject, grade in entry.get("grades", {}).items():
            db.add(
                LocationGrade(
                    organisation_id=submission.organisation_id,
                    location_id=loc.id,
                    result_id=result.id,
                    kind=kind_of(GradeSubject(subject)),
                    subject=GradeSubject(subject),
                    grade=Grade(grade),
                )
            )
        for kind, values in entry.get("findings", {}).items():
            db.add(
                OutsideFinding(
                    organisation_id=submission.organisation_id,
                    result_id=result.id,
                    kind=kind,
                    summary=public_hazards.finding_words(kind, values),
                    details={"premises": loc.number, **values},
                    source_reference=public_hazards.SOURCE_REFERENCES[kind],
                    matched_name=str(entry["matched"]["address"])[:300],
                )
            )
    db.flush()
    return result
