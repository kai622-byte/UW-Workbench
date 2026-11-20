"""The clearance answers built from records: a flag with its wording and choices, a
submission's clearance, the renewal with the earlier values, and a page of the queue."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from app import workflow
from app.clearance import engine, queries, renewal, wording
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
    RenewalOut,
    SubmissionBrief,
)
from app.enums import ClearanceKind, FindingStatus, Line
from app.models import (
    ActivityEvent,
    ClearanceFinding,
    Insured,
    Submission,
    SubmissionLink,
    User,
)
from app.schemas import ClearanceFindingOut, UserSummary
from app.workflow import clearance as clearance_actions
from app.workflow.core import ENDED_STAGES

TAB_LABELS: dict[str, str] = {
    "waiting": "Waiting on a person",
    "not_qualifying": "Not qualifying",
    "resolved": "Resolved",
    "cleared_today": "Cleared today",
}


# -- pieces ----------------------------------------------------------------------------


def brief(submission: Submission) -> SubmissionBrief:
    """A submission in brief, as a flag or the queue shows it."""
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


def item(
    db: Session, user: User, finding: ClearanceFinding, submission: Submission | None = None
) -> FindingItemOut:
    """One flag with the submission it clashes with, its wording and its choices."""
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


def _actor(event: ActivityEvent) -> str:
    return event.actor_user.name if event.actor_user else "The system"


# -- the clearance queue ---------------------------------------------------------------


def queue(
    db: Session,
    user: User,
    tab: ClearanceTab,
    q: str | None,
    sort: ClearanceSort,
    order: Literal["asc", "desc"],
    page: int,
    page_size: int,
) -> ClearancePage:
    """One page of a clearance tab, with the count of every tab."""
    org = user.organisation_id
    tabs = [
        ClearanceTabOut(key=key, label=label, count=queries.count(db, query))
        for key, label, query in (
            ("waiting", TAB_LABELS["waiting"], queries.findings_query(org, "waiting", q)),
            (
                "not_qualifying",
                TAB_LABELS["not_qualifying"],
                queries.not_qualifying_query(org, q),
            ),
            ("resolved", TAB_LABELS["resolved"], queries.findings_query(org, "resolved", q)),
            ("cleared_today", TAB_LABELS["cleared_today"], queries.cleared_query(db, org, q)),
        )
    ]
    descending = order == "desc"
    rows: list[ClearanceRowOut] = []
    when: Any
    if tab == "cleared_today":
        query = queries.cleared_query(db, org, q)
        when = ActivityEvent.occurred_at
    elif tab == "not_qualifying":
        query = queries.not_qualifying_query(org, q)
        when = Submission.stage_entered_at
    else:
        query = queries.findings_query(org, tab, q)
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
            row_item = item(db, user, finding)
            rows.append(
                ClearanceRowOut(
                    key=str(finding.id),
                    submission=row_item.submission,
                    item=row_item,
                    cleared_at=None,
                    cleared_by=None,
                    how=None,
                )
            )
    return ClearancePage(items=rows, total=total, page=page, page_size=page_size, tabs=tabs)


# -- one submission --------------------------------------------------------------------


def clearance(db: Session, user: User, submission: Submission) -> ClearanceOut:
    """A submission's flags, its earlier submissions, and when and by whom it was cleared."""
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
        queries.cleared_events(submission.organisation_id)
        .where(ActivityEvent.submission_id == submission.id)
        .order_by(ActivityEvent.occurred_at.desc())
        .limit(1)
    ).first()
    return ClearanceOut(
        findings=[item(db, user, f, submission) for f in findings],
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


# -- the renewal -----------------------------------------------------------------------


def renewal_out(db: Session, submission: Submission) -> RenewalOut:
    """Whether it is a renewal, of which submission, and each earlier value beside the new."""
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
