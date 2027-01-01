"""The queries behind the clearance queue and the clearance actions: the flags of a tab,
the submissions cleared today or not qualifying, counting them, and locking submissions
in a fixed order before an action."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import date, datetime, time
from typing import Any

from sqlalchemy import ColumnElement, and_, func, or_, select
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

# Clearance entries sent without a check: each is an act on its own submission. The stored
# words of the recorded and rescinded letter can name more, and `queue.shapes` replaces
# them. An entry of a kind known neither here nor in `visible_activity` is not sent to a
# limited person.
_OWN_SUBMISSION_ACTIONS = frozenset(
    f"clearance.{name}"
    for name in (
        "cleared_without_minimum",
        "extended",
        "lapsed",
        "escalated",
        "revoked",
        "letter_recorded",
        "letter_rejected",
        "letter_rescinded",
        "letter_effective",
    )
)


def cleared_events(organisation_id: uuid.UUID) -> Any:
    """The activity events that moved a submission of the organisation to "cleared"."""
    return select(ActivityEvent).where(
        ActivityEvent.organisation_id == organisation_id,
        ActivityEvent.action == "submission.stage_changed",
        ActivityEvent.details["to_stage"].astext == Stage.CLEARED.value,
    )


def search(organisation_id: uuid.UUID, q: str | None) -> list[ColumnElement[bool]]:
    """The search on a flag's insured or reference, or the other submission's. The other's
    words count only where the reader can open it: a row kept or dropped would tell them
    what they say."""
    if not q or not q.strip():
        return []
    pattern = f"%{q.strip()}%"
    # Kept a query of its own, so that a limited reader's limit falls on the other
    # submission: the limit does not follow the alias the flags are joined to.
    can_open = (
        select(Submission.id).where(Submission.organisation_id == organisation_id).correlate(None)
    )
    return [
        or_(
            Insured.legal_name.ilike(pattern),
            Submission.reference.ilike(pattern),
            and_(
                OTHER.id.in_(can_open),
                or_(OTHER_INSURED.legal_name.ilike(pattern), OTHER.reference.ilike(pattern)),
            ),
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
        .where(ClearanceFinding.organisation_id == organisation_id, *search(organisation_id, q))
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
    return counterparts(db, user.organisation_id, [finding])[0]


def counterparts(
    db: Session, organisation_id: uuid.UUID, findings: Sequence[ClearanceFinding]
) -> list[tuple[Submission | None, bool]]:
    """Query current visibility even when a matched file is in the identity map: once for all."""
    limited = bool(db.info.get("case_restricted"))
    ids = {f.other_submission_id for f in findings if f.other_submission_id}
    policies = {p for f in findings if limited and (p := f.basis.get("incumbent_policy"))}
    asked = select(Submission).where(
        Submission.organisation_id == organisation_id,
        Submission.id.in_(ids) | Submission.reference.in_(policies),
    )
    found = {s.id: s for s in db.scalars(asked)} if ids or policies else {}
    opens = {s.reference for s in found.values()}

    def one(finding: ClearanceFinding) -> tuple[Submission | None, bool]:
        other = found.get(finding.other_submission_id) if finding.other_submission_id else None
        if finding.organisation_id != organisation_id or (
            finding.other_submission_id and not other
        ):
            return None, True
        if not limited or finding.kind == ClearanceKind.TOO_EARLY:
            return other, False
        # A historical basis survives removal of the linked record.
        if not other:
            return None, True
        basis = finding.basis
        if finding.kind == ClearanceKind.SAME_INSURED or finding.other_insured_id:
            insured = finding.other_insured_id
            if (
                not insured
                or other.insured_id != insured
                or (basis.get("other") or {}).get("insured_id") != str(insured)
            ):
                return None, True
        if basis.get("other_reference", other.reference) != other.reference:
            return None, True
        if (policy := basis.get("incumbent_policy")) and policy not in opens:
            return None, True
        return other, False

    return [one(finding) for finding in findings]


def _opens(db: Session, user: User, *where: ColumnElement[bool]) -> bool:
    """Whether the person can open a submission that meets `where`. The database is asked:
    fetching by id returns a submission the session already holds, hidden or not."""
    found = select(Submission.id).where(Submission.organisation_id == user.organisation_id, *where)
    return db.scalar(found.limit(1)) is not None


def visible_renewal(db: Session, submission: Submission) -> Submission | None:
    """The earlier submission this one renews, if the person can open it."""
    if submission.renewal_of_submission_id is None:
        return None
    return db.scalar(
        select(Submission).where(
            Submission.organisation_id == submission.organisation_id,
            Submission.id == submission.renewal_of_submission_id,
        )
    )


def _insured_opens(db: Session, user: User, basis: dict[str, Any]) -> bool:
    """A same-insured match names an insured record: enough to open one filed under it."""
    insured = (basis.get("other") or {}).get("insured_id")
    return bool(insured) and _opens(db, user, Submission.insured_id == insured)


def _basis_opens(db: Session, user: User, event: ActivityEvent) -> bool:
    """Judge a flag raised or withdrawn by the basis the entry itself keeps: a withdrawn
    flag has no row left, and an open one's basis may since have been rewritten. A
    reference is given out again once its submission is deleted, so the one found by it
    must have been there when the entry was written."""
    details = event.details or {}
    if details.get("kind") == ClearanceKind.TOO_EARLY:
        return True  # the hold before the window opens names no other submission
    basis = details.get("basis") or {}
    if reference := basis.get("other_reference"):
        return all(
            _opens(
                db,
                user,
                Submission.reference == named,
                Submission.created_at <= event.occurred_at,
            )
            for named in (reference, basis.get("incumbent_policy"))
            if named
        )
    return _insured_opens(db, user, basis)


def _flag_opens(db: Session, user: User, event: ActivityEvent) -> bool:
    """Judge a flag's answer by the flag: the entry keeps no basis of its own, so with the
    flag gone it is not sent."""
    details = event.details or {}
    query = select(ClearanceFinding).where(
        ClearanceFinding.organisation_id == user.organisation_id,
        ClearanceFinding.submission_id == event.submission_id,
    )
    if key := details.get("finding_id"):
        query = query.where(ClearanceFinding.id == key)
    elif insured := details.get("other_insured_id"):
        query = query.where(ClearanceFinding.other_insured_id == insured)
    else:
        return False
    return any(
        (
            not details.get("other_submission_id")
            or details["other_submission_id"] == str(finding.other_submission_id)
        )
        and not counterpart(db, user, finding)[1]
        for finding in db.scalars(query)
    )


def visible_answers(
    db: Session, organisation_id: uuid.UUID, answers: dict[uuid.UUID, dict[str, Any]]
) -> set[uuid.UUID]:
    """Of the last answer on each of these files, those the person is sent (`_flag_opens`)."""
    if not db.info.get("case_restricted"):
        return set(answers)
    asked = select(ClearanceFinding).where(
        ClearanceFinding.organisation_id == organisation_id,
        ClearanceFinding.id.in_([details.get("finding_id") for details in answers.values()]),
    )
    flags = db.scalars(asked).all()
    return {
        flag.submission_id
        for flag, (_, hidden) in zip(flags, counterparts(db, organisation_id, flags), strict=True)
        if not hidden
        and answers[flag.submission_id].get("other_submission_id") == str(flag.other_submission_id)
    }


def visible_activity(db: Session, user: User, event: ActivityEvent) -> bool:
    """Whether the person is sent this entry, and the event recorded from it. A limited
    person is sent a clearance entry about another submission only if they can open every
    submission it names; one that does not show which those are is not sent. A renewal
    mark is always sent, in the fixed words `queue.shapes` gives it."""
    if not db.info.get("case_restricted"):
        return True
    details = event.details or {}
    if not event.action.startswith("clearance.") or event.action in _OWN_SUBMISSION_ACTIONS:
        return True
    if event.action == "clearance.reply_after_lapse":
        holder = details.get("held_by")
        return bool(holder) and _opens(db, user, Submission.id == holder)
    if event.action in ("clearance.flag_raised", "clearance.flag_withdrawn"):
        return _basis_opens(db, user, event)
    if event.action == "clearance.same_insured_matched":
        return _insured_opens(db, user, details.get("basis") or {})
    if event.action in ("clearance.flag_resolved", "clearance.same_insured_confirmed"):
        return _flag_opens(db, user, event)
    return False
