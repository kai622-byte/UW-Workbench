"""Risk analysis answers built from records: the loss grid and a page of the claims, the
findings, the workplace safety answer with its findings, and the current summary."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock, llm
from app.auth.permissions import Permission, has_permission
from app.enums import DraftTemplate, FeedbackSubject, OutsideSource, WaitingParty
from app.handoff import indication
from app.intake import notes
from app.models import (
    AskItem,
    ClassTable,
    FactorLoad,
    Feedback,
    Submission,
    SubmissionSummary,
    User,
)
from app.outside import sources
from app.people import names as people_names
from app.risk import ask, class_tables, drafts, factors, outside, waiting
from app.risk import claims as claim_actions
from app.risk import findings as risk_findings
from app.risk import summary as summaries
from app.risk.grid import loss_grid
from app.risk.schemas import (
    AskItemOut,
    AskMissingOut,
    AskOut,
    ClaimOut,
    ClaimSourceOut,
    ClassRowOut,
    ClassTableDetailOut,
    ClassTableOut,
    ClassTablesOut,
    DraftOut,
    DraftsOut,
    FactorLoadOut,
    FactorRowOut,
    FactorsOut,
    FindingsOut,
    FindingWithFeedbackOut,
    FiredRuleOut,
    LossesOut,
    NoteOut,
    SummaryViewOut,
    UnevaluatedOut,
    WaitingOnOut,
    WaitingViewOut,
    WorkplaceSafetyOut,
)
from app.schemas import LossOut, OutsideDataResultOut, OutsideFindingOut, SummaryOut
from app.triage.score import current_score
from app.triage.shapes import enterable, takes_values


def losses_out(
    db: Session,
    submission: Submission,
    q: str | None = None,
    sort: str = "date_of_loss",
    order: str = "desc",
    page: int = 1,
    page_size: int = 50,
) -> LossesOut:
    """The loss grid by line and policy year, and one page of the claims with their sources."""
    grid = loss_grid(submission)
    found = claim_actions.rows(db, submission)
    matched = claim_actions.search_and_sort(found, q, sort, order != "asc")
    shown = matched[(page - 1) * page_size : page * page_size]
    return LossesOut(
        effective_date=submission.effective_date,
        grid=grid.out if grid else None,
        totals=grid.totals if grid else {},
        unplaced=len(grid.unplaced) if grid else 0,
        outside_years=len(grid.outside) if grid else 0,
        excluded=sum(1 for r in found if r.claim.excluded),
        claims=[
            ClaimOut(
                **LossOut.model_validate(r.claim).model_dump(),
                source=ClaimSourceOut(**vars(r.source)),
                excluded_by=r.excluded_by,
                excluded_at=r.claim.excluded_at,
                proposed=r.proposed,
            )
            for r in shown
        ],
        total=len(found),
        matched=len(matched),
        page=page,
        page_size=page_size,
    )


def findings_out(db: Session, submission: Submission) -> FindingsOut:
    """What the appetite rules found, the notes, what is missing and the documents that
    have not arrived, with the labels of the fields a rule lacked."""
    score = current_score(db, submission)
    found = risk_findings.findings(db, submission, score, loss_grid(submission), for_display=True)
    labels = {
        m["field"]: m["label"] for m in ((score.factors or {}) if score else {}).get("missing", [])
    }
    return FindingsOut(
        triaged=found.triaged,
        state=found.state,
        appetite_version=found.appetite_version,
        rules=[FiredRuleOut.model_validate(r) for r in found.rules],
        comments=[FiredRuleOut.model_validate(r) for r in found.comments],
        unevaluated=[
            UnevaluatedOut(
                **u, missing_labels=[labels.get(k, k) for k in u.get("missing_fields", [])]
            )
            for u in found.unevaluated
        ],
        notes=[NoteOut.model_validate(n) for n in found.notes],
        missing=found.missing,
        documents=found.documents,
        proposed_total=found.proposed_total,
        needs_attention=found.needs_attention,
    )


def workplace_safety_out(db: Session, user: User, submission: Submission) -> WorkplaceSafetyOut:
    """The latest workplace safety answer for the insured, with its findings and what the
    person said about each."""
    source = sources()[OutsideSource.WORKPLACE_SAFETY]
    result = outside.latest(db, submission, OutsideSource.WORKPLACE_SAFETY)
    if result is None:
        return WorkplaceSafetyOut(source_name=source.name, synthetic=source.synthetic, result=None)
    found = outside.results_findings(db, result)
    mine = {
        f.subject_id: f.verdict
        for f in db.scalars(
            select(Feedback).where(
                Feedback.organisation_id == user.organisation_id,
                Feedback.user_id == user.id,
                Feedback.subject_type == FeedbackSubject.FINDING,
                Feedback.subject_id.in_([f.id for f in found]),
            )
        )
    }
    people = people_names(
        db,
        [f.hidden_by_user_id for f in found] + [result.requested_by_user_id],
        user.organisation_id,
    )
    return WorkplaceSafetyOut(
        source_name=source.name,
        synthetic=result.synthetic,
        result=OutsideDataResultOut.model_validate(result),
        findings=[
            FindingWithFeedbackOut(
                **OutsideFindingOut.model_validate(f).model_dump(),
                my_feedback=mine.get(f.id),
                hidden_by=people.get(f.hidden_by_user_id) if f.hidden_by_user_id else None,
            )
            for f in found
        ],
        requested_by=people.get(result.requested_by_user_id)
        if result.requested_by_user_id
        else None,
        fetches=outside.fetch_count(db, submission, OutsideSource.WORKPLACE_SAFETY),
    )


def summary_out(db: Session, user: User, submission: Submission) -> SummaryViewOut:
    """The current summary, with who asked for it, the person's own feedback and how many
    came before."""
    configured = llm.status() != "not_configured"
    found = summaries.current(db, submission)
    if found is None:
        return SummaryViewOut(model_configured=configured)
    mine = db.scalar(
        select(Feedback.verdict).where(
            Feedback.organisation_id == user.organisation_id,
            Feedback.user_id == user.id,
            Feedback.subject_type == FeedbackSubject.SUMMARY,
            Feedback.subject_id == found.id,
        )
    )
    who = (
        db.scalar(
            select(User.name).where(
                User.id == found.requested_by_user_id,
                User.organisation_id == user.organisation_id,
            )
        )
        if found.requested_by_user_id
        else None
    )
    earlier = len(
        db.scalars(
            select(SubmissionSummary.id).where(
                SubmissionSummary.organisation_id == user.organisation_id,
                SubmissionSummary.submission_id == submission.id,
                SubmissionSummary.is_current.is_(False),
            )
        ).all()
    )
    shown = SummaryOut.model_validate(found)
    # Where each number stands in each sentence; worked out on reading for a summary kept
    # before the positions were held (depth contract 19, K11).
    # And whether it was kept within each part's limit, from the prompt it was written
    # under (K12): one kept before the limits was not.
    sections = summaries.with_numbers(found.sections or {})
    sections["limited"] = summaries.kept_within_limits(found.prompt_version)
    shown = shown.model_copy(update={"sections": sections})
    return SummaryViewOut(
        model_configured=configured,
        summary=shown,
        requested_by=who,
        my_feedback=mine,
        earlier=earlier,
    )


# -- class tables and the factor table -------------------------------------------


def class_tables_out(db: Session, user: User) -> ClassTablesOut:
    loaded = class_tables.tables(db, user.organisation_id)
    names = people_names(db, (t.loaded_by_user_id for t in loaded), user.organisation_id)
    return ClassTablesOut(
        tables=[class_table_out(t, names) for t in loaded],
        can_load=has_permission(user.role_keys, Permission.CONFIG_EDIT),
    )


def class_table_out(table: ClassTable, names: dict[uuid.UUID, str]) -> ClassTableOut:
    return ClassTableOut(
        id=table.id,
        line=str(table.line),
        name=table.name,
        source=str(table.source),
        states=list(table.states or []),
        filename=table.filename,
        row_count=table.row_count,
        is_current=table.is_current,
        loaded_by=names.get(table.loaded_by_user_id) if table.loaded_by_user_id else None,
        loaded_at=table.created_at,
    )


def class_table_detail_out(db: Session, table: ClassTable) -> ClassTableDetailOut:
    names = people_names(db, [table.loaded_by_user_id], table.organisation_id)
    return ClassTableDetailOut(
        table=class_table_out(table, names),
        rows=[
            ClassRowOut(
                code=r.code,
                description=r.description,
                measure=str(r.measure) if r.measure else None,
                unit_label=r.unit_label,
                group=r.group,
                hazard_group=r.hazard_group,
            )
            for r in class_tables.rows_of(db, table)
        ],
    )


def factor_load_out(load: FactorLoad, names: dict[uuid.UUID, str]) -> FactorLoadOut:
    return FactorLoadOut(
        id=load.id,
        number=load.number,
        filename=load.filename,
        note=load.note,
        row_count=load.row_count,
        is_current=load.is_current,
        synthetic=load.synthetic,
        loaded_by=names.get(load.loaded_by_user_id) if load.loaded_by_user_id else None,
        loaded_at=load.created_at,
    )


def factors_out(db: Session, user: User) -> FactorsOut:
    loads = factors.loads(db, user.organisation_id)
    names = people_names(db, (x.loaded_by_user_id for x in loads), user.organisation_id)
    current = next((x for x in loads if x.is_current), None)
    return FactorsOut(
        current=factor_load_out(current, names) if current else None,
        rows=[
            FactorRowOut(
                line=str(r.line),
                kind=str(r.kind),
                maturity_months=r.maturity_months,
                measure=str(r.measure) if r.measure else None,
                factor=r.factor,
                annual_rate=r.annual_rate,
            )
            for r in (factors.rows_of(db, current) if current else [])
        ],
        loads=[factor_load_out(x, names) for x in loads],
        can_load=has_permission(user.role_keys, Permission.FACTORS_LOAD),
    )


# -- waiting on, the prepared ask and drafts -------------------------------------


def waiting_out(db: Session, submission: Submission) -> WaitingViewOut:
    current = submission.waiting
    parties = waiting.parties(db, submission.organisation_id)
    if current is None:
        return WaitingViewOut(current=None, parties=parties)
    names = people_names(db, [current.set_by_user_id], submission.organisation_id)
    today = clock.today(db, submission.organisation_id)
    return WaitingViewOut(
        current=WaitingOnOut(
            party=WaitingParty(current.party),
            party_words=waiting.party_words(db, submission.organisation_id, current.party),
            thing=current.thing,
            due_on=current.due_on,
            since=current.since,
            set_by=names.get(current.set_by_user_id) if current.set_by_user_id else None,
            overdue=bool(current.due_on and current.due_on < today),
        ),
        parties=parties,
    )


def _by_hand(item: AskItem, offered: set[str]) -> str:
    assert item.received_on
    words = notes.marked_by_hand(item.received_on)
    return words[:-1] + ": enter it in Triage." if item.field in offered else words


def ask_out(db: Session, submission: Submission) -> AskOut:
    items = ask.all_items(db, submission)
    missing = ask.missing(db, submission)
    marks = ask.marked(items, missing)
    offered: set[str] = set()
    if marks and takes_values(submission) and (score := current_score(db, submission)):
        _, offered = enterable(db, submission, score.factors or {})
    asked = {ask._key(i): i.asked_on for i in items if i.received_on is None}
    return AskOut(
        missing=[
            AskMissingOut(
                kind=m.kind.value,
                label=m.label,
                field=m.field,
                line=m.line.value if m.line else None,
                asked_on=asked.get(m.key),
            )
            for m in ask.to_request(missing, marks)
        ],
        items=[
            AskItemOut(
                id=i.id,
                kind=str(i.kind),
                label=ask.words(submission, i),
                by_hand=_by_hand(i, offered) if i.id in marks else None,
                field=i.field,
                line=str(i.line) if i.line else None,
                asked_on=i.asked_on,
                received_on=i.received_on,
                received_by=str(i.received_by) if i.received_by else None,
            )
            for i in items
        ],
    )


def drafts_out(db: Session, submission: Submission, user: User | None = None) -> DraftsOut:
    found = drafts.drafts_of(db, submission)
    names = people_names(db, (d.created_by_user_id for d in found), submission.organisation_id)
    return DraftsOut(
        drafts=[
            DraftOut(
                id=d.id,
                template=str(d.template),
                template_words=drafts.TEMPLATE_WORDS[DraftTemplate(d.template)],
                body=d.body,
                items=list(d.items or []),
                written_by=str(d.written_by),
                model=d.model,
                prompt_version=d.prompt_version,
                created_by=names.get(d.created_by_user_id) if d.created_by_user_id else None,
                created_at=d.created_at,
                copied_at=d.copied_at,
            )
            for d in found
        ],
        templates=[
            {"value": t.value, "label": drafts.TEMPLATE_WORDS[t]}
            for t in drafts.TEMPLATES
            if t != DraftTemplate.INDICATION or indication.offered(db, submission, user)
        ],
        model_configured=llm.status() == "configured",
    )
