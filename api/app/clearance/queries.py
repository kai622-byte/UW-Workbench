"""The queries behind the clearance queue and the clearance actions: the flags of a tab,
the submissions cleared today or not qualifying, counting them, and locking submissions
in a fixed order before an action."""

from __future__ import annotations

import uuid
from datetime import date, datetime, time
from typing import Any

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.orm import Session, aliased

from app import clock
from app.clearance import engine, window
from app.clearance.schemas import ClearanceTab
from app.enums import ClearanceKind, FindingStatus, OutsideSource, Stage
from app.models import (
    ActivityEvent,
    ClearanceFinding,
    Insured,
    OutsideDataResult,
    OutsideFinding,
    Submission,
    User,
)
from app.outside.sanctions import KIND as SANCTIONS_KIND
from app.workflow.core import OPEN_STAGES

OTHER = aliased(Submission)
OTHER_INSURED = aliased(Insured)


def cleared_events(organisation_id: uuid.UUID) -> Any:
    """The activity events that moved a submission of the organisation to "cleared"."""
    return select(ActivityEvent).where(
        ActivityEvent.organisation_id == organisation_id,
        ActivityEvent.action == "submission.stage_changed",
        ActivityEvent.details["to_stage"].astext == Stage.CLEARED.value,
    )


def search(q: str | None) -> list[ColumnElement[bool]]:
    """The search on a flag's insured or reference, or the other submission's."""
    if not q or not q.strip():
        return []
    pattern = f"%{q.strip()}%"
    return [
        or_(
            Insured.legal_name.ilike(pattern),
            Submission.reference.ilike(pattern),
            OTHER_INSURED.legal_name.ilike(pattern),
            OTHER.reference.ilike(pattern),
        )
    ]


def findings_query(organisation_id: uuid.UUID, tab: ClearanceTab, q: str | None) -> Any:
    """The flags waiting on a person, those held as too early, or those resolved."""
    query = (
        select(ClearanceFinding)
        .join(Submission, Submission.id == ClearanceFinding.submission_id)
        .join(Insured, Insured.id == Submission.insured_id)
        .outerjoin(OTHER, OTHER.id == ClearanceFinding.other_submission_id)
        .outerjoin(OTHER_INSURED, OTHER_INSURED.id == OTHER.insured_id)
        .where(ClearanceFinding.organisation_id == organisation_id, *search(q))
    )
    if tab == "waiting":
        # A submission held as too early waits on the day, not on a person.
        return query.where(
            ClearanceFinding.status == FindingStatus.OPEN,
            Submission.stage.in_(OPEN_STAGES),
            ClearanceFinding.kind != ClearanceKind.TOO_EARLY,
        )
    if tab == "too_early":
        return query.where(
            ClearanceFinding.status == FindingStatus.OPEN,
            Submission.stage == Stage.EXTRACTED,
            ClearanceFinding.kind == ClearanceKind.TOO_EARLY,
        )
    return query.where(ClearanceFinding.status == FindingStatus.RESOLVED)


def _searched(query: Any, q: str | None) -> Any:
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        query = query.where(
            or_(Insured.legal_name.ilike(pattern), Submission.reference.ilike(pattern))
        )
    return query


def escalated_query(organisation_id: uuid.UUID, q: str | None, today: date) -> Any:
    """Escalated clearances still holding (not lapsed, not revoked) on `today`: for the
    roles that may revoke them (B2)."""
    query = (
        select(Submission)
        .join(Insured, Insured.id == Submission.insured_id)
        .where(
            Submission.organisation_id == organisation_id,
            Submission.stage.in_(window.HOLDING),
            Submission.clearance_escalated_at.is_not(None),
            Submission.clearance_revoked_at.is_(None),
            Submission.cleared_until >= today,
        )
    )
    return _searched(query, q)


def sanctions_query(organisation_id: uuid.UUID, q: str | None) -> Any:
    """Possible sanctions matches waiting on a person, on open submissions (DP6)."""
    query = (
        select(OutsideFinding)
        .join(OutsideDataResult, OutsideDataResult.id == OutsideFinding.result_id)
        .join(Submission, Submission.id == OutsideDataResult.submission_id)
        .join(Insured, Insured.id == Submission.insured_id)
        .where(
            OutsideFinding.organisation_id == organisation_id,
            OutsideDataResult.source == OutsideSource.SANCTIONS,
            OutsideFinding.kind == SANCTIONS_KIND,
            or_(OutsideFinding.hidden.is_(False), OutsideFinding.hidden_by_user_id.is_not(None)),
            OutsideFinding.resolution.is_(None),
            Submission.stage.in_(OPEN_STAGES),
        )
    )
    return _searched(query, q)


def today(db: Session, organisation_id: uuid.UUID) -> datetime:
    """The start of the real day in the organisation's time zone, for "cleared today":
    it is compared with when clearance was written, which is real time."""
    return datetime.combine(
        clock.real_today(db, organisation_id), time(0, 0), tzinfo=clock.zone(db, organisation_id)
    )


def cleared_query(db: Session, organisation_id: uuid.UUID, q: str | None) -> Any:
    """The events of submissions cleared today."""
    query = (
        cleared_events(organisation_id)
        .where(ActivityEvent.occurred_at >= today(db, organisation_id))
        .join(Submission, Submission.id == ActivityEvent.submission_id)
        .join(Insured, Insured.id == Submission.insured_id)
    )
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        query = query.where(
            or_(Insured.legal_name.ilike(pattern), Submission.reference.ilike(pattern))
        )
    return query


def not_qualifying_query(organisation_id: uuid.UUID, q: str | None) -> Any:
    """Extracted submissions that lack the minimum to be cleared (contract A-P2)."""
    query = (
        select(Submission)
        .join(Insured, Insured.id == Submission.insured_id)
        .where(
            Submission.organisation_id == organisation_id,
            Submission.stage == Stage.EXTRACTED,
            Submission.attention.contains([{"code": engine.NOT_QUALIFYING}]),
        )
    )
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        query = query.where(
            or_(Insured.legal_name.ilike(pattern), Submission.reference.ilike(pattern))
        )
    return query


def count(db: Session, query: Any) -> int:
    """How many rows a query gives."""
    return db.scalar(select(func.count()).select_from(query.subquery())) or 0


def lock(db: Session, user: User, ids: set[uuid.UUID | None]) -> None:
    """Lock the submissions, in order of id, so two actions on them run one after the other."""
    db.execute(
        select(Submission.id)
        .where(
            Submission.organisation_id == user.organisation_id,
            Submission.id.in_([i for i in ids if i is not None]),
        )
        .order_by(Submission.id)
        .with_for_update()
    )


def counterpart(
    db: Session, user: User, finding: ClearanceFinding
) -> tuple[Submission | None, bool]:
    """Query current visibility even when the matched file is in the identity map."""
    other = (
        db.scalar(
            select(Submission).where(
                Submission.id == finding.other_submission_id,
                Submission.organisation_id == user.organisation_id,
            )
        )
        if finding.other_submission_id
        else None
    )
    hidden = bool(
        finding.organisation_id != user.organisation_id
        or (finding.other_submission_id and not other)
        or (
            finding.other_insured_id
            and db.info.get("case_restricted")
            and (
                not other
                or other.insured_id != finding.other_insured_id
                or (finding.basis.get("other") or {}).get(
                    "insured_id", str(finding.other_insured_id)
                )
                != str(finding.other_insured_id)
            )
        )
    )
    return other, hidden
