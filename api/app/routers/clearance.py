"""Clearance: the queue of flags, a submission's flags and earlier submissions, resolving
a flag, and the renewal mark with the earlier values beside the new ones."""

from __future__ import annotations

import uuid
from datetime import datetime, time
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.orm import Session, aliased

from app import clock, workflow
from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.clearance import engine, renewal, wording
from app.clearance.schemas import (
    ChoiceOut,
    ClearanceOut,
    ClearancePage,
    ClearanceRowOut,
    ClearanceSort,
    ClearanceTab,
    ClearanceTabOut,
    EarlierSubmissionOut,
    FindingItemOut,
    OtherInsuredOut,
    ReasonIn,
    RenewalIn,
    RenewalOut,
    SubmissionBrief,
)
from app.enums import ClearanceKind, FindingStatus, Line, Stage
from app.models import (
    ActivityEvent,
    ClearanceFinding,
    Insured,
    Submission,
    SubmissionLink,
    User,
)
from app.routers.submissions import get_submission_or_404, submission_detail
from app.schemas import ClearanceFindingOut, ClearanceResolutionIn, SubmissionDetail, UserSummary
from app.workflow import clearance as clearance_actions
from app.workflow.core import ENDED_STAGES, OPEN_STAGES

router = APIRouter(tags=["clearance"])

Reader = Annotated[User, Depends(require(Permission.SUBMISSION_READ))]
Resolver = Annotated[User, Depends(require(Permission.CLEARANCE_RESOLVE))]

TAB_LABELS: dict[str, str] = {
    "waiting": "Waiting on a person",
    "not_qualifying": "Not qualifying",
    "resolved": "Resolved",
    "cleared_today": "Cleared today",
}


# -- pieces ----------------------------------------------------------------------------


def brief(submission: Submission) -> SubmissionBrief:
    return SubmissionBrief(
        id=submission.id,
        reference=submission.reference,
        insured_name=submission.insured.legal_name,
        broker_name=submission.broker.name,
        lines=[Line(x) for x in submission.lines],
        effective_date=submission.effective_date,
        expiration_date=submission.expiration_date,
        stage=submission.stage,
        stage_label=workflow.STAGE_LABELS[submission.stage],
        received_at=submission.received_at,
    )


def _address(insured: Insured) -> str | None:
    parts = [
        insured.street,
        insured.city,
        " ".join(p for p in (insured.state, insured.postal_code) if p),
    ]
    text = ", ".join(p for p in parts if p)
    return text or None


def _same_org(record: Any, organisation_id: uuid.UUID) -> Any:
    """A related record, only if it belongs to the same organisation."""
    return record if record is not None and record.organisation_id == organisation_id else None


def _item(
    db: Session, user: User, finding: ClearanceFinding, submission: Submission | None = None
) -> FindingItemOut:
    org = finding.organisation_id
    submission = submission or db.get_one(Submission, finding.submission_id)
    other = _same_org(
        db.get(Submission, finding.other_submission_id) if finding.other_submission_id else None,
        org,
    )
    other_insured = _same_org(
        db.get(Insured, finding.other_insured_id) if finding.other_insured_id else None, org
    )
    resolver = _same_org(
        db.get(User, finding.resolved_by_user_id) if finding.resolved_by_user_id else None, org
    )
    open_ = finding.status == FindingStatus.OPEN
    kind = ClearanceKind(finding.kind)
    labelled = wording.choices(
        kind, finding.basis, other_ended=other is not None and other.stage in ENDED_STAGES
    )
    by_system = finding.status == FindingStatus.RESOLVED and resolver is None
    out = ClearanceFindingOut.model_validate(finding)
    out.resolved_by = UserSummary.model_validate(resolver) if resolver else None
    return FindingItemOut(
        finding=out,
        raised_at=finding.created_at,
        why=wording.why(kind, finding.basis, by_system=by_system),
        submission=brief(submission),
        other=brief(other) if other else None,
        other_insured=OtherInsuredOut(
            id=other_insured.id,
            legal_name=other_insured.legal_name,
            tax_id=other_insured.tax_id,
            address=_address(other_insured),
        )
        if other_insured
        else None,
        choices=[ChoiceOut(resolution=r, label=label, ends=ends) for r, label, ends in labelled]
        if finding.status == FindingStatus.OPEN
        else [],
        resolution_label=next((label for r, label, _ in labelled if r == finding.resolution), None)
        if finding.resolution
        else None,
        # Whether the person asking may resolve it now, as `allowed_actions` would say.
        can_resolve=open_
        and workflow.ensure_allowed(submission, user, clearance_actions.RESOLVE) is None,
    )


def _cleared_events(organisation_id: uuid.UUID) -> Any:
    return select(ActivityEvent).where(
        ActivityEvent.organisation_id == organisation_id,
        ActivityEvent.action == "submission.stage_changed",
        ActivityEvent.details["to_stage"].astext == Stage.CLEARED.value,
    )


def _actor(event: ActivityEvent) -> str:
    return event.actor_user.name if event.actor_user else "The system"


# -- the clearance queue ---------------------------------------------------------------

_OTHER = aliased(Submission)
_OTHER_INSURED = aliased(Insured)


def _search(q: str | None) -> list[ColumnElement[bool]]:
    if not q or not q.strip():
        return []
    pattern = f"%{q.strip()}%"
    return [
        or_(
            Insured.legal_name.ilike(pattern),
            Submission.reference.ilike(pattern),
            _OTHER_INSURED.legal_name.ilike(pattern),
            _OTHER.reference.ilike(pattern),
        )
    ]


def _findings_query(organisation_id: uuid.UUID, tab: ClearanceTab, q: str | None) -> Any:
    query = (
        select(ClearanceFinding)
        .join(Submission, Submission.id == ClearanceFinding.submission_id)
        .join(Insured, Insured.id == Submission.insured_id)
        .outerjoin(_OTHER, _OTHER.id == ClearanceFinding.other_submission_id)
        .outerjoin(_OTHER_INSURED, _OTHER_INSURED.id == _OTHER.insured_id)
        .where(ClearanceFinding.organisation_id == organisation_id, *_search(q))
    )
    if tab == "waiting":
        return query.where(
            ClearanceFinding.status == FindingStatus.OPEN, Submission.stage.in_(OPEN_STAGES)
        )
    return query.where(ClearanceFinding.status == FindingStatus.RESOLVED)


def _today(db: Session, organisation_id: uuid.UUID) -> datetime:
    """The start of the real day in the organisation's time zone, for "cleared today":
    it is compared with when clearance was written, which is real time."""
    return datetime.combine(
        clock.real_today(db, organisation_id), time(0, 0), tzinfo=clock.zone(db, organisation_id)
    )


def _cleared_query(db: Session, organisation_id: uuid.UUID, q: str | None) -> Any:
    query = (
        _cleared_events(organisation_id)
        .where(ActivityEvent.occurred_at >= _today(db, organisation_id))
        .join(Submission, Submission.id == ActivityEvent.submission_id)
        .join(Insured, Insured.id == Submission.insured_id)
    )
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        query = query.where(
            or_(Insured.legal_name.ilike(pattern), Submission.reference.ilike(pattern))
        )
    return query


def _not_qualifying_query(organisation_id: uuid.UUID, q: str | None) -> Any:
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


def _count(db: Session, query: Any) -> int:
    return db.scalar(select(func.count()).select_from(query.subquery())) or 0


@router.get("/clearance")
def clearance_queue(
    db: DbSession,
    user: Reader,
    tab: ClearanceTab = "waiting",
    q: Annotated[str | None, Query(description="Insured name or reference contains")] = None,
    sort: ClearanceSort = "waiting",
    order: Literal["asc", "desc"] = "desc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> ClearancePage:
    """Flags waiting on a person, flags resolved, and submissions cleared today, each
    beside the submission it clashes with. "waiting" sorts the longest-waiting first."""
    org = user.organisation_id
    tabs = [
        ClearanceTabOut(key=key, label=label, count=_count(db, query))
        for key, label, query in (
            ("waiting", TAB_LABELS["waiting"], _findings_query(org, "waiting", q)),
            (
                "not_qualifying",
                TAB_LABELS["not_qualifying"],
                _not_qualifying_query(org, q),
            ),
            ("resolved", TAB_LABELS["resolved"], _findings_query(org, "resolved", q)),
            ("cleared_today", TAB_LABELS["cleared_today"], _cleared_query(db, org, q)),
        )
    ]
    descending = order == "desc"
    rows: list[ClearanceRowOut] = []
    when: Any
    if tab == "cleared_today":
        query = _cleared_query(db, org, q)
        when = ActivityEvent.occurred_at
    elif tab == "not_qualifying":
        query = _not_qualifying_query(org, q)
        when = Submission.stage_entered_at
    else:
        query = _findings_query(org, tab, q)
        when = ClearanceFinding.created_at if tab == "waiting" else ClearanceFinding.resolved_at
    columns: dict[str, ColumnElement[Any]] = {
        # Longest waiting first means the earliest time first; most recently resolved
        # or cleared first otherwise.
        "waiting": when.asc() if (descending == (tab == "waiting")) else when.desc(),
        "insured": func.lower(Insured.legal_name).desc()
        if descending
        else func.lower(Insured.legal_name).asc(),
        "received": Submission.received_at.desc() if descending else Submission.received_at.asc(),
    }
    total = tabs[[t.key for t in tabs].index(tab)].count
    found = db.scalars(
        query.order_by(columns[sort], Submission.reference)
        .limit(page_size)
        .offset((page - 1) * page_size)
    ).all()
    if tab == "not_qualifying":
        for submission in found:
            note: dict[str, Any] = next(
                (a for a in submission.attention if a.get("code") == engine.NOT_QUALIFYING), {}
            )
            rows.append(
                ClearanceRowOut(
                    key=str(submission.id),
                    submission=brief(submission),
                    item=None,
                    cleared_at=None,
                    cleared_by=None,
                    how=note.get("message"),
                    missing=list(note.get("missing") or []),
                    can_clear=workflow.ensure_allowed(
                        submission, user, clearance_actions.CLEAR_WITHOUT_MINIMUM
                    )
                    is None,
                )
            )
    elif tab == "cleared_today":
        for event in found:
            submission = db.get_one(Submission, event.submission_id)
            rows.append(
                ClearanceRowOut(
                    key=str(event.id),
                    submission=brief(submission),
                    item=None,
                    cleared_at=event.occurred_at,
                    cleared_by=_actor(event),
                    how=(event.details or {}).get("reason"),
                )
            )
    else:
        for finding in found:
            item = _item(db, user, finding)
            rows.append(
                ClearanceRowOut(
                    key=str(finding.id),
                    submission=item.submission,
                    item=item,
                    cleared_at=None,
                    cleared_by=None,
                    how=None,
                )
            )
    return ClearancePage(items=rows, total=total, page=page, page_size=page_size, tabs=tabs)


# -- one submission --------------------------------------------------------------------


def _clearance(db: Session, user: User, submission: Submission) -> ClearanceOut:
    findings = db.scalars(
        select(ClearanceFinding)
        .where(
            ClearanceFinding.organisation_id == submission.organisation_id,
            ClearanceFinding.submission_id == submission.id,
        )
        .order_by(ClearanceFinding.created_at, ClearanceFinding.id)
    ).all()
    links = db.execute(
        select(SubmissionLink, Submission)
        .join(Submission, Submission.id == SubmissionLink.earlier_submission_id)
        .where(
            SubmissionLink.organisation_id == submission.organisation_id,
            SubmissionLink.submission_id == submission.id,
        )
        .order_by(Submission.received_at.desc())
    ).all()
    cleared = db.scalars(
        _cleared_events(submission.organisation_id)
        .where(ActivityEvent.submission_id == submission.id)
        .order_by(ActivityEvent.occurred_at.desc())
        .limit(1)
    ).first()
    return ClearanceOut(
        findings=[_item(db, user, f, submission) for f in findings],
        earlier=[
            EarlierSubmissionOut(
                earlier_submission_id=link.earlier_submission_id,
                relation=link.relation,
                earlier=brief(earlier),
            )
            for link, earlier in links
        ],
        cleared_at=cleared.occurred_at if cleared else None,
        cleared_by=_actor(cleared) if cleared else None,
    )


@router.get("/submissions/{submission_id}/clearance")
def get_clearance(db: DbSession, user: Reader, submission_id: uuid.UUID) -> ClearanceOut:
    """The submission's flags, how each was resolved, and the same insured's earlier
    submissions from the last three years."""
    return _clearance(db, user, get_submission_or_404(db, user, submission_id))


def _lock(db: Session, user: User, ids: set[uuid.UUID | None]) -> None:
    db.execute(
        select(Submission.id)
        .where(
            Submission.organisation_id == user.organisation_id,
            Submission.id.in_([i for i in ids if i is not None]),
        )
        .order_by(Submission.id)
        .with_for_update()
    )


@router.post("/submissions/{submission_id}/clearance/{finding_id}/resolve")
def resolve(
    db: DbSession,
    user: Resolver,
    submission_id: uuid.UUID,
    finding_id: uuid.UUID,
    body: ClearanceResolutionIn,
) -> SubmissionDetail:
    """Resolve one flag, with a reason. The answer is the submission as it now stands."""
    submission = get_submission_or_404(db, user, submission_id)
    finding = db.scalar(
        select(ClearanceFinding).where(
            ClearanceFinding.id == finding_id,
            ClearanceFinding.submission_id == submission.id,
            ClearanceFinding.organisation_id == user.organisation_id,
        )
    )
    if finding is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Flag not found")
    # Both submissions are locked, in a fixed order, before anything is checked: two
    # people resolving the same clash at once are taken one after the other.
    _lock(db, user, {submission.id, finding.other_submission_id})
    db.refresh(submission)
    db.refresh(finding, with_for_update=True)
    refused = workflow.ensure_allowed(submission, user, clearance_actions.RESOLVE)
    if refused is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, refused)
    try:
        clearance_actions.resolve_clearance(
            db, submission, finding, body.resolution, body.reason, user
        )
    except clearance_actions.Refused as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    db.flush()
    db.refresh(submission)
    return submission_detail(db, user, submission)


# -- the renewal -----------------------------------------------------------------------


def _renewal(db: Session, submission: Submission) -> RenewalOut:
    earlier = _same_org(
        db.get(Submission, submission.renewal_of_submission_id)
        if submission.renewal_of_submission_id
        else None,
        submission.organisation_id,
    )
    comparison = renewal.compare(db, submission, earlier) if earlier else None
    candidates = db.scalars(
        select(Submission)
        .join(SubmissionLink, SubmissionLink.earlier_submission_id == Submission.id)
        .where(
            SubmissionLink.organisation_id == submission.organisation_id,
            SubmissionLink.submission_id == submission.id,
        )
        .order_by(Submission.received_at.desc())
    ).all()
    return RenewalOut(
        is_renewal=submission.is_renewal,
        renewal_of=brief(earlier) if earlier else None,
        comparison=comparison,
        largest=renewal.largest(comparison) if comparison else [],
        types=renewal.types(comparison) if comparison else {},
        candidates=[brief(s) for s in candidates],
    )


@router.get("/submissions/{submission_id}/renewal")
def get_renewal(db: DbSession, user: Reader, submission_id: uuid.UUID) -> RenewalOut:
    """Whether it is a renewal, and if so each earlier value beside the new one."""
    return _renewal(db, get_submission_or_404(db, user, submission_id))


@router.put("/submissions/{submission_id}/renewal")
def put_renewal(
    db: DbSession, user: Resolver, submission_id: uuid.UUID, body: RenewalIn
) -> SubmissionDetail:
    """Set or clear the renewal mark."""
    submission = get_submission_or_404(db, user, submission_id)
    _lock(db, user, {submission.id})
    db.refresh(submission)
    refused = workflow.ensure_allowed(submission, user, clearance_actions.SET_RENEWAL)
    if refused is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, refused)
    renewal_of = None
    if body.renewal_of_submission_id is not None:
        renewal_of = db.scalar(
            select(Submission).where(
                Submission.id == body.renewal_of_submission_id,
                Submission.organisation_id == user.organisation_id,
            )
        )
        if renewal_of is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Earlier submission not found")
    try:
        clearance_actions.set_renewal(
            db, submission, body.is_renewal, renewal_of, body.reason, user
        )
    except clearance_actions.Refused as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    db.flush()
    return submission_detail(db, user, submission)


@router.post("/submissions/{submission_id}/clearance/clear-without-minimum")
def clear_without_minimum(
    db: DbSession, user: Resolver, submission_id: uuid.UUID, body: ReasonIn
) -> SubmissionDetail:
    """Clear a submission that lacks the minimum (contract amendment 1, A-P3), with a reason."""
    submission = get_submission_or_404(db, user, submission_id)
    _lock(db, user, {submission.id})
    db.refresh(submission)
    refused = workflow.ensure_allowed(submission, user, clearance_actions.CLEAR_WITHOUT_MINIMUM)
    if refused is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, refused)
    try:
        clearance_actions.clear_without_minimum(db, submission, body.reason, user)
    except clearance_actions.Refused as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    db.flush()
    return submission_detail(db, user, submission)
