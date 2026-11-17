"""Workplace safety inspection history: the first outside source (contract section 4.2).

At home the source is a deterministic stand-in. It answers from the synthetic world:
the same insured always gets the same inspections, worked out from its name and tax ID,
with dates counted back from the submission's effective date, never from the clock.
Every result it stores is marked synthetic and shown that way. Now and then it also
returns an inspection of a business with a similar name, as a real register would, so a
person can see the name it was matched to and hide one that is not this insured.

A real source replaces `_answer` and keeps the rest: the result as received is stored
unchanged in `payload`, and each inspection becomes a finding with its source reference.
"""

from __future__ import annotations

import hashlib
import random
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.enums import OutsideSource, OutsideStatus
from app.models import OutsideDataResult, OutsideFinding, Submission, User

PLACEHOLDER_NAMES = {"unknown insured", ""}

_KINDS = (
    ("planned", "Planned inspection"),
    ("complaint", "Complaint inspection"),
    ("accident", "Inspection after an accident"),
    ("referral", "Inspection on a referral"),
    ("follow_up", "Follow-up inspection"),
)
_VIOLATIONS = (
    ("serious", "serious"),
    ("other", "other than serious"),
    ("repeat", "repeat"),
)
_SIMILAR = ("Holdings", "Group", "Services", "of the South", "Partners")


def _money(value: Decimal) -> str:
    return f"${value:,.0f}"


def _summary(kind: str, violations: dict[str, int], penalty: Decimal, closed: bool) -> str:
    """An inspection in words, written by code from its values."""
    words = dict(_KINDS)[kind]
    found = [
        f"{n} {word} violation{'s' if n != 1 else ''}"
        for key, word in _VIOLATIONS
        if (n := violations.get(key, 0))
    ]
    what = ", ".join(found) if found else "no violations"
    money = f", penalties {_money(penalty)}" if penalty else ""
    return f"{words}: {what}{money} ({'closed' if closed else 'open'})"


def _similar(name: str, rng: random.Random) -> str:
    core = name
    for suffix in (" LLC", " Inc.", " Inc", " Co.", " Corp.", " Ltd"):
        if core.endswith(suffix):
            core = core[: -len(suffix)]
            break
    return f"{core} {rng.choice(_SIMILAR)} LLC"


def _answer(name: str, tax_id: str | None, city: str | None, state: str | None,
            as_of: date) -> dict[str, Any]:  # fmt: skip
    """What the stand-in register says about a business: deterministic for its inputs."""
    seed = hashlib.sha256(f"{name.strip().lower()}|{tax_id or ''}".encode()).hexdigest()
    rng = random.Random(int(seed[:16], 16))
    if name.strip().lower() in PLACEHOLDER_NAMES or rng.random() < 0.12:
        return {"query": {"name": name, "state": state}, "establishments": []}
    count = rng.choices((0, 1, 2, 3, 4), weights=(25, 30, 22, 14, 9))[0]
    establishment = {
        "name": name.upper(),
        "city": (city or "").upper() or None,
        "state": state,
        "is_queried_business": True,
    }
    establishments = [establishment]
    other = None
    if count and rng.random() < 0.3:
        other = {
            "name": _similar(name, rng).upper(),
            "city": (city or "").upper() or None,
            "state": state,
            "is_queried_business": False,
        }
        establishments.append(other)
    inspections = []
    for i in range(count):
        opened = as_of - timedelta(days=rng.randint(60, 5 * 365))
        kind = rng.choices([k for k, _ in _KINDS], weights=(40, 25, 12, 8, 15))[0]
        violations: dict[str, int] = {}
        for key, _ in _VIOLATIONS:
            n = rng.choices((0, 1, 2, 3), weights=(55, 25, 13, 7))[0]
            if key == "repeat":
                n = n if rng.random() < 0.2 else 0
            if n:
                violations[key] = n
        penalty = Decimal(0)
        for key, n in violations.items():
            each = {"serious": 4200, "other": 900, "repeat": 11500}[key]
            penalty += Decimal(each * n) * Decimal(rng.choice((50, 75, 100))) / 100
        closed = (as_of - opened).days > 240 or rng.random() < 0.5
        on = other if (other is not None and i == count - 1) else establishment
        inspections.append(
            {
                "activity_number": f"WS-{seed[i * 6 : i * 6 + 8].upper()}",
                "establishment": on["name"],
                "city": on["city"],
                "state": on["state"],
                "opened_on": opened.isoformat(),
                "kind": kind,
                "violations": violations,
                "penalty": str(penalty.quantize(Decimal("0.01"))),
                "closed": closed,
                "of_queried_business": on is establishment,
            }
        )
    inspections.sort(key=lambda x: str(x["opened_on"]), reverse=True)
    return {
        "query": {"name": name, "state": state},
        "establishments": establishments,
        "inspections": inspections,
    }


class WorkplaceSafety:
    """The stand-in source, as `app.outside.Source` describes one."""

    def __init__(self) -> None:
        self.key: OutsideSource = OutsideSource.WORKPLACE_SAFETY
        self.name = "workplace-safety-stand-in"
        self.version = "1"
        self.synthetic = True

    def fetch(self, db: Session, submission: Submission, user: User | None) -> OutsideDataResult:
        insured = submission.insured
        as_of = submission.effective_date or submission.received_at.date()
        payload = _answer(insured.legal_name, insured.tax_id, insured.city, insured.state, as_of)
        found = bool(payload["establishments"])
        status = OutsideStatus.RETURNED if found else OutsideStatus.NO_MATCH
        result = OutsideDataResult(
            organisation_id=submission.organisation_id,
            submission_id=submission.id,
            insured_id=insured.id,
            source=self.key,
            connector=self.name,
            connector_version=self.version,
            requested_by_user_id=user.id if user else None,
            requested_at=datetime.now(UTC),
            status=status,
            payload=payload,
            synthetic=self.synthetic,
        )
        db.add(result)
        db.flush()
        for inspection in payload.get("inspections", []):
            penalty = Decimal(inspection["penalty"])
            db.add(
                OutsideFinding(
                    organisation_id=submission.organisation_id,
                    result_id=result.id,
                    kind="inspection",
                    occurred_on=date.fromisoformat(inspection["opened_on"]),
                    summary=_summary(
                        inspection["kind"], inspection["violations"], penalty, inspection["closed"]
                    ),
                    details={
                        "kind": inspection["kind"],
                        "violations": inspection["violations"],
                        "penalty": inspection["penalty"],
                        "closed": inspection["closed"],
                        "city": inspection["city"],
                        "state": inspection["state"],
                    },
                    source_reference=inspection["activity_number"],
                    matched_name=inspection["establishment"],
                    matched_is_insured=bool(inspection["of_queried_business"]),
                    hidden=False,
                )
            )
        db.flush()
        return result


SOURCE = WorkplaceSafety()
