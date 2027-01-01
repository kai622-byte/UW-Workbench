"""The clearance answers built from records: a flag with its wording and choices, a
submission's clearance, the renewal with the earlier values, and a page of the queue."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any, Literal

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from app import clock, workflow
from app.auth.permissions import Permission, has_permission
from app.clearance import engine, holds, letters, queries, renewal, sanctions, window, wording
from app.clearance import settings as clearance_settings
from app.clearance.schemas import (
    BrokerChoiceOut,
    ChoiceOut,
    ClearanceOut,
    ClearancePage,
    ClearanceRowOut,
    ClearanceSettingsOut,
    ClearanceSort,
    ClearanceStatusOut,
    ClearanceTab,
    ClearanceTabOut,
    DocumentChoiceOut,
    EarlierSubmissionOut,
    FindingItemOut,
    LetterOut,
    OtherInsuredOut,
    RenewalOut,
    SanctionsMatchOut,
    ScreeningOut,
    SettingOut,
    SubmissionBrief,
)
from app.enums import ClearanceKind, FindingStatus, Line, RoleKey, SanctionsResolution, Stage
from app.models import (
    ActivityEvent,
    Broker,
    BrokerOfRecordLetter,
    ClearanceFinding,
    Document,
    Insured,
    OutsideDataResult,
    OutsideFinding,
    Role,
    Submission,
    SubmissionLink,
    User,
)
from app.outside.sanctions import answered_by, list_words
from app.schemas import ClearanceFindingOut, UserSummary
from app.workflow import clearance as clearance_actions
from app.workflow.core import ENDED_STAGES

TAB_LABELS: dict[str, str] = {
    "waiting": "Waiting on a person",
    "not_qualifying": "Not qualifying",
    "too_early": "Too early",
    "escalated": "Escalated",
    "sanctions": "OFAC",
    "resolved": "Resolved",
    "cleared_today": "Cleared today",
}


# -- pieces ----------------------------------------------------------------------------


def brief(submission: Submission) -> SubmissionBrief:
    """A submission in brief, as a flag or the queue shows it."""
    return SubmissionBrief(
        id=submission.id,
        version=submission.version,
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
    other, hidden = queries.counterpart(db, user, finding)
    if hidden:
        # The stored basis and free-form resolution may repeat the other party's details, and
        # the kind and the answer say what the other file is to this one.
        out = ClearanceFindingOut.model_validate(finding)
        out.other_submission_id = out.other_insured_id = None
        out.basis = {}
        out.kind = out.resolution = out.reason = None
        return FindingItemOut(
            finding=out,
            raised_at=finding.created_at,
            why="A possible conflict with another file",
            submission=brief(submission),
            other=None,
            other_insured=None,
            choices=[],
            resolution_label=None,
            can_resolve=False,
            elsewhere=f"{holds.elsewhere(db, org, 'this')}. They find it in Clearance."
            if finding.status == FindingStatus.OPEN
            else None,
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
    today = clock.today(db, org)
    waiting = {
        r: letters.waits_for(db, submission, finding, r, other, today) for r, _, _ in labelled
    } if open_ else {}  # fmt: skip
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
        choices=[
            ChoiceOut(
                resolution=r,
                label=label,
                ends=ends,
                allowed=waiting.get(r) is None,
                waits_for=waiting.get(r),
            )
            for r, label, ends in labelled
        ]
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
    queries_by_tab: dict[str, Any] = {
        "waiting": queries.findings_query(org, "waiting", q),
        "not_qualifying": queries.not_qualifying_query(org, q),
        "too_early": queries.findings_query(org, "too_early", q),
        "escalated": queries.escalated_query(org, q, clock.today(db, org)),
        "sanctions": queries.sanctions_query(org, q),
        "resolved": queries.findings_query(org, "resolved", q),
        "cleared_today": queries.cleared_query(db, org, q),
    }
    tabs = [
        ClearanceTabOut(key=key, label=TAB_LABELS[key], count=queries.count(db, query))
        for key, query in queries_by_tab.items()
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
    elif tab == "escalated":
        query = queries.escalated_query(org, q, clock.today(db, org))
        when = Submission.clearance_escalated_at
    elif tab == "sanctions":
        query = queries.sanctions_query(org, q)
        when = OutsideDataResult.requested_at
    else:
        query = queries.findings_query(org, tab, q)
        when = (
            ClearanceFinding.created_at
            if tab in ("waiting", "too_early")
            else ClearanceFinding.resolved_at
        )
    waits = tab in ("waiting", "too_early", "escalated", "sanctions")
    columns: dict[str, ColumnElement[Any]] = {
        # Longest waiting first means the earliest time first; most recently resolved
        # or cleared first otherwise.
        "waiting": when.asc() if (descending == waits) else when.desc(),
        "insured": func.lower(Insured.legal_name).desc()
        if descending
        else func.lower(Insured.legal_name).asc(),
        "received": Submission.received_at.desc() if descending else Submission.received_at.asc(),
    }
    total = tabs[[t.key for t in tabs].index(tab)].count
    # The flags that hold a hand-off stand before the others.
    first = [Submission.stage != Stage.IN_REVIEW] if tab == sort == "waiting" else []
    found = db.scalars(
        query.order_by(*first, columns[sort], Submission.reference)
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
    elif tab == "escalated":
        for submission in found:
            rows.append(
                ClearanceRowOut(
                    key=str(submission.id),
                    submission=brief(submission),
                    item=None,
                    cleared_at=None,
                    cleared_by=None,
                    how=submission.clearance_escalation_reason,
                    status=status_out(db, submission),
                    can_revoke=workflow.ensure_allowed(submission, user, clearance_actions.REVOKE)
                    is None,
                )
            )
    elif tab == "sanctions":
        for finding in found:
            result = db.get_one(OutsideDataResult, finding.result_id)
            submission = db.get_one(Submission, result.submission_id)
            rows.append(
                ClearanceRowOut(
                    key=str(finding.id),
                    submission=brief(submission),
                    item=None,
                    cleared_at=None,
                    cleared_by=None,
                    how=finding.summary,
                    match=match_out(db, finding, result, sanctions.last_success(db, submission)),
                    can_decide=workflow.ensure_allowed(
                        submission, user, clearance_actions.RESOLVE_SANCTIONS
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
                    # A limited person is not told why: the reason can name a submission
                    # they cannot open.
                    how=None
                    if db.info.get("case_restricted")
                    else (event.details or {}).get("reason"),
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
    others = {f.other_submission_id for f in findings if f.other_submission_id is not None}
    clashing = db.scalars(
        select(Submission)
        .where(Submission.organisation_id == user.organisation_id, Submission.id.in_(others))
        .order_by(Submission.id)
    )
    broker_ids = dict.fromkeys(engine.retailer_id(s) for s in clashing)
    broker_ids.pop(engine.retailer_id(submission), None)
    screened = sanctions.last(db, submission)
    last_screened = sanctions.last_success(db, submission)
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
        status=status_out(db, submission),
        letters=_letters_out(db, submission),
        letter_documents=[_document(d) for d in letters.documents(db, submission)],
        file_documents=[_document(d) for d in letters.file_documents(db, submission)],
        brokers=[
            BrokerChoiceOut(id=b.id, name=b.name)
            for i in broker_ids
            if (b := _same_org(db.get(Broker, i), submission.organisation_id)) is not None
        ],
        screening=ScreeningOut(
            screened_at=screened.requested_at,
            names=list((screened.payload or {}).get("names") or []),
            synthetic=screened.synthetic,
            connector=screened.connector,
            answered_by=answered_by(screened),
            not_screened=sanctions.not_screened_words(db, submission),
            not_compared=sanctions.not_compared_words(screened),
        )
        if screened
        else None,
        sanctions=[
            match_out(db, f, db.get_one(OutsideDataResult, f.result_id), last_screened)
            for f in sanctions.matches(db, submission)
        ],
    )


def _document(document: Document) -> DocumentChoiceOut:
    return DocumentChoiceOut(
        id=document.id, filename=document.filename, received_at=document.created_at
    )


def _name(db: Session, user_id: uuid.UUID | None, organisation_id: uuid.UUID) -> str | None:
    if user_id is None:
        return None
    found = _same_org(db.get(User, user_id), organisation_id)
    return found.name if found else None


def status_out(db: Session, submission: Submission) -> ClearanceStatusOut:
    """How long the clearance holds, and whether it lapsed, was escalated or revoked."""
    org = submission.organisation_id
    today = clock.today(db, org)
    settings = clearance_settings.current(db, org)
    held = window.too_early(submission, settings, today) and submission.stage.value == "extracted"
    manager = db.scalar(
        select(Role.name).where(
            Role.organisation_id == org, Role.key == RoleKey.UNDERWRITING_MANAGER
        )
    )
    return ClearanceStatusOut(
        cleared_until=submission.cleared_until,
        status=window.status(submission, today),
        lapsed=window.is_lapsed(submission, today),
        revoked=window.is_revoked(submission),
        manager_role=manager or "manager",
        opens_on=window.opens_on(submission, settings) if held else None,
        escalated_at=submission.clearance_escalated_at,
        escalated_by=_name(db, submission.clearance_escalated_by_user_id, org),
        escalation_reason=submission.clearance_escalation_reason,
        revoked_at=submission.clearance_revoked_at,
        revoked_by=_name(db, submission.clearance_revoked_by_user_id, org),
        revocation_reason=submission.clearance_revocation_reason,
    )


def _letters_out(db: Session, submission: Submission) -> list[LetterOut]:
    """The insured's letters. A limited person is sent those recorded on a submission they
    can open, with the broker one replaces only where they see that broker on a submission
    of the insured. `letters.letters_for` itself stays whole: whether a choice waits for a
    letter is worked out from every one of them."""
    found = letters.letters_for(db, submission)
    if not db.info.get("case_restricted"):
        return [letter_out(db, x, submission) for x in found]
    opens = set(
        db.scalars(
            select(Submission.id).where(
                Submission.organisation_id == submission.organisation_id,
                Submission.id.in_([x.submission_id for x in found if x.submission_id]),
            )
        )
    )
    seen = {engine.retailer_id(s) for s in (submission, *engine.same_insured_all(db, submission))}
    sent = []
    for letter in found:
        if letter.submission_id not in opens:
            continue
        out = letter_out(db, letter, submission)
        if letter.from_broker_id not in seen:
            out.from_broker = None
        sent.append(out)
    return sent


def letter_out(db: Session, letter: BrokerOfRecordLetter, submission: Submission) -> LetterOut:
    org = submission.organisation_id
    on = _same_org(db.get(Submission, letter.submission_id) if letter.submission_id else None, org)
    document = _same_org(db.get(Document, letter.document_id) if letter.document_id else None, org)
    rescinding = _same_org(
        db.get(Document, letter.rescinding_document_id) if letter.rescinding_document_id else None,
        org,
    )
    from_broker = _same_org(
        db.get(Broker, letter.from_broker_id) if letter.from_broker_id else None, org
    )
    return LetterOut(
        id=letter.id,
        submission_id=on.id if on else None,
        submission_reference=on.reference if on else None,
        on_this_file=letter.submission_id == submission.id,
        from_broker=from_broker.name if from_broker else None,
        to_broker=db.get_one(Broker, letter.to_broker_id).name,
        lines=[Line(x) for x in letter.lines],
        document_id=document.id if document else None,
        document_name=document.filename if document else None,
        on_letterhead=letter.on_letterhead,
        signed_by=letter.signed_by,
        signer_title=letter.signer_title,
        letter_date=letter.letter_date,
        received_at=letter.received_at,
        effective_on=letter.effective_on,
        status=letter.status,
        status_reason=letter.status_reason,
        rescinding_document_name=rescinding.filename if rescinding else None,
        recorded_by=_name(db, letter.recorded_by_user_id, org),
    )


def match_out(
    db: Session,
    finding: OutsideFinding,
    result: OutsideDataResult,
    last_screened: OutsideDataResult | None,
) -> SanctionsMatchOut:
    """A possible match; `last_screened` is the file's last screening that did not fail."""
    details = finding.details or {}
    listed, published = details.get("listed_on"), details.get("published")
    alternate = details.get("matched") if details.get("matched_as") else None
    return SanctionsMatchOut(
        id=finding.id,
        screened_name=str(details.get("screened_name") or ""),
        matched_name=finding.matched_name or "",
        alternate_name=alternate,
        alternate_type=details.get("matched_as") if alternate else None,
        kind=details.get("kind"),
        programmes=list(details.get("programmes") or []),
        list_name=list_words(details) if "list" in details else None,
        number=details.get("number"),
        published=date.fromisoformat(published) if published else None,
        country=details.get("country"),
        program=details.get("program"),
        listed_on=date.fromisoformat(listed) if listed else None,
        closeness=float(details.get("closeness") or 0),
        summary=finding.summary,
        synthetic=result.synthetic,
        screened_at=result.requested_at,
        last_screened_at=last_screened.requested_at if last_screened else result.requested_at,
        resolution=SanctionsResolution(finding.resolution) if finding.resolution else None,
        resolution_label=sanctions.RESOLUTION_LABELS[SanctionsResolution(finding.resolution)]
        if finding.resolution
        else None,
        reason=finding.resolution_reason,
        resolved_by=_name(db, finding.resolved_by_user_id, finding.organisation_id),
        resolved_at=finding.resolved_at,
    )


# -- the settings ----------------------------------------------------------------------


def settings_out(db: Session, user: User) -> ClearanceSettingsOut:
    found = clearance_settings.current(db, user.organisation_id)
    values = clearance_settings.values(found)
    return ClearanceSettingsOut(
        settings=[
            SettingOut(
                key=key,
                label=clearance_settings.LABELS[key],
                value=values[key],
                default=default,
                minimum=clearance_settings.BOUNDS[key][0],
                maximum=clearance_settings.BOUNDS[key][1],
            )
            for key, default in clearance_settings.DEFAULTS.items()
        ],
        changed_by=_name(db, found.changed_by_user_id, user.organisation_id),
        changed_at=found.updated_at if found.changed_by_user_id else None,
        can_edit=has_permission(user.role_keys, Permission.CONFIG_EDIT),
    )


# -- the renewal -----------------------------------------------------------------------


def renewal_out(db: Session, submission: Submission) -> RenewalOut:
    """Whether it is a renewal, of which submission, and each earlier value beside the new."""
    earlier = queries.visible_renewal(db, submission)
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
