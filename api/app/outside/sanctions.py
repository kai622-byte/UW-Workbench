"""Sanctions screening (depth contract DP6): an outside source, a stand-in at home.

The stand-in screens names against the synthetic list the generator invents
(`uw_synth.depth.sanctions`): invented names, countries and programme labels, and one
planted near match in the seeded book. Every result is marked synthetic and shown that
way. At work the source is a licensed list behind the same `fetch`; only `_entries` and
`_close` change.

A name is close when, with case, punctuation and the legal form (LLC, Ltd., Inc. ...)
set aside, it reads at least `THRESHOLD` alike with an entry. A close name is a
possible match for a person to decide, never a finding that blocks or ends anything.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from difflib import SequenceMatcher
from functools import cache
from typing import Any

from sqlalchemy.orm import Session
from uw_synth.depth import sanctions as synthetic_list

from app.enums import OutsideSource, OutsideStatus
from app.models import OutsideDataResult, OutsideFinding, Submission, User

THRESHOLD = 0.88
KIND = "sanctions_match"
# Legal forms, set aside when names are compared: they say nothing about who it is.
_FORMS = frozenset(
    {
        "llc",
        "ltd",
        "limited",
        "inc",
        "incorporated",
        "co",
        "corp",
        "corporation",
        "company",
        "plc",
        "lp",
        "llp",
        "pllc",
        "gmbh",
        "sa",
        "ag",
        "bv",
        "the",
    }
)


def normalise(name: str) -> str:
    words = re.sub(r"[^a-z0-9 ]+", " ", name.lower()).split()
    return " ".join(w for w in words if w not in _FORMS)


@cache
def _entries() -> tuple[dict[str, Any], ...]:
    return tuple(
        {
            "name": e.name,
            "country": e.country,
            "program": e.program,
            "listed_on": e.listed_on.isoformat(),
            "normalised": normalise(e.name),
        }
        for e in synthetic_list()
    )


def _close(name: str) -> list[dict[str, Any]]:
    """The entries a name is close to, closest first."""
    found = []
    mine = normalise(name)
    for entry in _entries():
        if not mine:
            break
        score = SequenceMatcher(None, mine, entry["normalised"]).ratio()
        if score >= THRESHOLD:
            found.append(
                {
                    **{k: v for k, v in entry.items() if k != "normalised"},
                    "closeness": round(score, 3),
                }
            )
    return sorted(found, key=lambda e: -float(e["closeness"]))


class Sanctions:
    """The stand-in source, as `app.outside.Source` describes one."""

    def __init__(self) -> None:
        self.key: OutsideSource = OutsideSource.SANCTIONS
        self.name = "sanctions-stand-in"
        self.version = "1"
        self.synthetic = True

    def screen(
        self,
        db: Session,
        submission: Submission,
        user: User | None,
        names: list[tuple[str, Any]],
    ) -> OutsideDataResult:
        """Screen `names` (each with the named insured it is, or None for the insured) and
        store the answer, with a finding for each possible match."""
        matches = []
        for name, named_insured_id in names:
            for entry in _close(name):
                matches.append(
                    {"screened_name": name, "named_insured_id": named_insured_id, "entry": entry}
                )
        result = OutsideDataResult(
            organisation_id=submission.organisation_id,
            submission_id=submission.id,
            insured_id=submission.insured_id,
            source=self.key,
            connector=self.name,
            connector_version=self.version,
            requested_by_user_id=user.id if user else None,
            requested_at=datetime.now(UTC),
            status=OutsideStatus.RETURNED if matches else OutsideStatus.NO_MATCH,
            payload={
                "names": [name for name, _ in names],
                "list": "synthetic stand-in",
                "threshold": THRESHOLD,
                "matches": [
                    {
                        **m,
                        "named_insured_id": str(m["named_insured_id"])
                        if m["named_insured_id"]
                        else None,
                    }
                    for m in matches
                ],
            },
            synthetic=self.synthetic,
        )
        db.add(result)
        db.flush()
        for match in matches:
            entry = match["entry"]
            percent = round(float(entry["closeness"]) * 100)
            db.add(
                OutsideFinding(
                    organisation_id=submission.organisation_id,
                    result_id=result.id,
                    kind=KIND,
                    occurred_on=None,
                    summary=(
                        f"Possible match: {match['screened_name']} reads {percent}% alike"
                        f" with {entry['name']} ({entry['country']}, {entry['program']})"
                    ),
                    details={"screened_name": match["screened_name"], **entry},
                    source_reference=entry["name"],
                    matched_name=entry["name"],
                    matched_is_insured=False,
                    hidden=False,
                    named_insured_id=match["named_insured_id"],
                )
            )
        db.flush()
        return result

    def fetch(self, db: Session, submission: Submission, user: User | None) -> OutsideDataResult:
        """Screen the submission's names, as clearance does (`app.clearance.sanctions`)."""
        from app.clearance import sanctions

        return self.screen(db, submission, user, sanctions.names(db, submission))


SOURCE = Sanctions()
