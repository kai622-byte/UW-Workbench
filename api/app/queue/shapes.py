"""What the work queue's routes answer, built from records: the page of submissions and
its sorting, the tab counts, the filter options, one submission in full and its activity."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel
from sqlalchemy import ColumnElement, SQLColumnExpression, and_, case, func, select
from sqlalchemy.orm import Session, contains_eager, lazyload, load_only, selectinload

from app import decisions, workflow
from app.clearance import queries as clearance_queries
from app.enums import ActorType, FactStatus, Line, QueueTab, RoleKey, ScoreState, Stage, Tier
from app.followups import records as follow_ups
from app.models import (
    ActivityEvent,
    Broker,
    BrokerOffice,
    ConfigVersion,
    Fact,
    IndustryType,
    Insured,
    Location,
    Producer,
    Role,
    Score,
    SicMapping,
    Submission,
    User,
    UserRole,
)
from app.portfolio.common import office_of_submission
from app.queue import filters, tabs
from app.rules.industry import current_appetite_version
from app.schemas import (
    ActivityEventOut,
    AllowedActionOut,
    BrokerOfficeOut,
    BrokerSummary,
    FactCounts,
    IndustryOut,
    LineTierOut,
    QueueFilters,
    QueueTabCount,
    ReasonOut,
    StageCount,
    SubmissionDetail,
    SubmissionListItem,
    SubmissionPage,
    UserSummary,
)
from app.triage import score as scoring
from app.triage import tiers

SortKey = Literal[
    "priority",
    "reference",
    "insured",
    "broker",
    "effective_date",
    "stage",
    "underwriter",
    "time_in_stage",
    "sic_code",
    "office",
]


class QueueView(BaseModel):
    filters: QueueFilters | None
    industries: list[IndustryOut]
    underwriter_id: uuid.UUID | None
    tabs: list[QueueTabCount]
    tab: QueueTab | Literal["all"]
    sort: SortKey
    results: SubmissionPage


_STAGE_ORDER = case({stage.value: i for i, stage in enumerate(Stage)}, value=Submission.stage)
# Priority: scored submissions, then those that need information, then those whose decline
# is suggested, then those not yet scored (contract section 7). Within each, by the tier
# (Preferred, Considered, N/A, Undesirable, unknown; a score kept from the earlier
# structure counts as unknown), then the score (depth contract T21).
_STATE_ORDER = case(
    {
        ScoreState.SCORED.value: 0,
        ScoreState.NEEDS_INFORMATION.value: 1,
        ScoreState.DECLINE_SUGGESTED.value: 2,
    },
    value=Score.state,
    else_=3,
)
_TIER_ORDER = case(
    {tier.value: tiers.rank(tier) for tier in Tier},
    value=Score.tier,
    else_=tiers.rank(Tier.NONE),
)


def _sort(key: SortKey, order: Literal["asc", "desc"]) -> list[ColumnElement[Any]]:
    if key == "priority":
        # Highest priority first by default; the opposite order lists the least first.
        if order == "desc":
            return [_STATE_ORDER.asc(), _TIER_ORDER.asc(), Score.value.desc().nulls_last()]
        return [_STATE_ORDER.desc(), _TIER_ORDER.desc(), Score.value.asc().nulls_first()]
    columns: dict[str, SQLColumnExpression[Any]] = {
        "reference": Submission.reference,
        "insured": func.lower(Insured.legal_name),
        "broker": func.lower(Broker.name),
        "effective_date": Submission.effective_date,
        "stage": _STAGE_ORDER,
        "underwriter": func.lower(User.name),
        "sic_code": Insured.sic_code,
        "office": select(func.lower(BrokerOffice.name))
        .where(BrokerOffice.id == office_of_submission())
        .correlate(Submission)
        .scalar_subquery(),
        # Longest in stage means earliest entry, so the direction is flipped below.
        "time_in_stage": Submission.stage_entered_at,
    }
    column = columns[key]
    descending = (order == "desc") != (key == "time_in_stage")
    return [column.desc().nulls_last() if descending else column.asc().nulls_last()]


def _joined() -> Any:
    return (
        select(Submission)
        .join(Submission.insured)
        .join(Submission.broker)
        .outerjoin(Submission.assigned_underwriter)
        .outerjoin(
            Score,
            and_(
                Score.organisation_id == Submission.organisation_id,
                Score.submission_id == Submission.id,
                Score.is_current,
            ),
        )
    )


def submission_page(
    db: Session,
    user: User,
    conditions: list[ColumnElement[bool]],
    tab: QueueTab | None,
    sort: SortKey,
    order: Literal["asc", "desc"],
    page: int,
    page_size: int,
    *,
    total: int | None = None,
) -> SubmissionPage:
    """One page under the same filters as its tab count, or a standalone page for export."""
    base = _joined().where(*conditions)
    if tab is not None:
        base = base.where(tabs.BY_KEY[tab].condition)
    if total is None:
        total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.execute(
        base.add_columns(Score)
        .options(
            load_only(
                Submission.id,
                Submission.reference,
                Submission.version,
                Submission.lines,
                Submission.effective_date,
                Submission.stage,
                Submission.stage_entered_at,
                Submission.received_at,
                Submission.is_renewal,
                Submission.simulated,
                Submission.office_id,
                Submission.producer_id,
            ),
            contains_eager(Submission.insured).load_only(Insured.legal_name, Insured.sic_code),
            contains_eager(Submission.broker).load_only(Broker.name),
            contains_eager(Submission.assigned_underwriter)
            .load_only(User.name, User.title)
            .lazyload("*"),
            selectinload(Submission.office),
            selectinload(Submission.producer).selectinload(Producer.office),
            load_only(Score.value, Score.tier, Score.state, Score.factors, Score.structure),
        )
        .order_by(*_sort(sort, order), Submission.reference)
        .limit(page_size)
        .offset((page - 1) * page_size)
    ).all()
    return SubmissionPage(
        items=_list_items(db, user, [(s, score) for s, score in rows]),
        total=total,
        page=page,
        page_size=page_size,
    )


def tab_counts(db: Session, conditions: list[ColumnElement[bool]]) -> list[QueueTabCount]:
    """Each tab of the work queue with how many submissions it holds under the conditions."""
    counted = _joined().where(*conditions).subquery()
    columns = [func.count().filter(tab.condition).label(tab.key.value) for tab in tabs.TABS]
    # The tab conditions name submission columns; read them from the filtered rows.
    row = db.execute(
        select(*columns).select_from(Submission).where(Submission.id.in_(select(counted.c.id)))
    ).one()
    return [
        QueueTabCount(key=tab.key, label=tab.label, count=getattr(row, tab.key.value))
        for tab in tabs.TABS
    ]


def _industries(
    db: Session, version: ConfigVersion | None, codes: set[str]
) -> dict[str, IndustryOut]:
    """The industry type of each SIC code under the current appetite version."""
    if version is None or not codes:
        return {}
    rows = db.execute(
        select(SicMapping.sic_code, IndustryType.key, IndustryType.name, IndustryType.segment)
        .join(
            IndustryType,
            and_(
                IndustryType.version_id == SicMapping.version_id,
                IndustryType.key == SicMapping.industry_type_key,
            ),
        )
        .where(
            SicMapping.organisation_id == version.organisation_id,
            IndustryType.organisation_id == version.organisation_id,
            SicMapping.version_id == version.id,
            SicMapping.sic_code.in_(codes),
        )
    ).all()
    return {r.sic_code: IndustryOut(key=r.key, name=r.name, segment=r.segment) for r in rows}


def _list_items(
    db: Session, user: User, rows: list[tuple[Submission, Score | None]]
) -> list[SubmissionListItem]:
    if not rows:
        return []
    codes = {s.insured.sic_code for s, _ in rows if s.insured.sic_code}
    version = current_appetite_version(db, user.organisation_id)
    industries = _industries(db, version, codes)
    return [_to_list_item(s, score, industries, version is not None) for s, score in rows]


def _to_list_item(
    submission: Submission,
    score: Score | None,
    industries: dict[str, IndustryOut],
    has_version: bool,
) -> SubmissionListItem:
    code = submission.insured.sic_code
    industry = industries.get(code) if code else None
    missing = (
        None
        if industry
        else "no_appetite_version"
        if not has_version
        else "no_sic_code"
        if not code
        else "not_in_mapping"
    )
    factors = (score.factors or {}) if score else {}
    structure = score.structure if score else None
    reasons = factors.get("reasons", [])
    shown = (
        [r for r in reasons if r.get("decline")] or reasons[:3]
        if score is not None and score.state == ScoreState.DECLINE_SUGGESTED
        else reasons[:3]
    )
    likelihood_to_bind = factors.get("likelihood_to_bind") or {}
    return SubmissionListItem(
        id=submission.id,
        reference=submission.reference,
        version=submission.version,
        insured=submission.insured,
        broker=submission.broker,
        lines=[Line(x) for x in submission.lines],
        effective_date=submission.effective_date,
        stage=submission.stage,
        stage_label=workflow.STAGE_LABELS[submission.stage],
        stage_entered_at=submission.stage_entered_at,
        received_at=submission.received_at,
        assigned_underwriter=submission.assigned_underwriter,
        waiting_on_broker_since=submission.waiting_on_broker_since,
        waiting_reason=submission.waiting_reason,
        is_renewal=submission.is_renewal,
        simulated=submission.simulated,
        sic_code=code,
        office=submission.office or (submission.producer.office if submission.producer else None),
        industry_type=industry,
        industry_missing=missing,
        score=score.value if score else None,
        score_state=score.state if score else None,
        tier=score.tier if score else None,
        reasons=[ReasonOut.model_validate(r) for r in shown],
        structure=structure,
        line_tiers=(
            [
                LineTierOut(line=Line(row["line"]), label=row["label"], tier=Tier(row["tier"]))
                for row in factors.get("lines", [])
            ]
            if structure == 2
            else []
        ),
        likelihood_to_bind=likelihood_to_bind.get("level_words") if structure == 2 else None,
        likelihood_to_bind_words=likelihood_to_bind.get("words") if structure == 2 else None,
        flags_read=_flags_read(factors) if structure == 2 else None,
    )


def _flags_read(factors: dict[str, Any]) -> bool | None:
    """Whether the file was read for the playbook in force; None with no playbook (T20)."""
    flags = factors.get("flags") or {}
    if flags.get("playbook") is None:
        return None
    return flags.get("read") is not None


def underwriters(db: Session, organisation_id: uuid.UUID) -> list[User]:
    """The organisation's active underwriters, by name."""
    return list(
        db.scalars(
            select(User)
            .options(lazyload("*"))
            .join(UserRole, UserRole.user_id == User.id)
            .join(Role, Role.id == UserRole.role_id)
            .where(
                User.organisation_id == organisation_id,
                User.is_active,
                Role.key == RoleKey.UNDERWRITER,
            )
            .order_by(User.name)
        )
    )


def filter_options(db: Session, user: User) -> QueueFilters:
    """What the work queue's filters offer: stages with their counts, lines, brokers with
    submissions, and the underwriters."""
    counts: dict[Stage, int] = dict(
        db.execute(
            select(Submission.stage, func.count())
            .where(Submission.organisation_id == user.organisation_id)
            .group_by(Submission.stage)
        ).all()
    )
    brokers = db.scalars(
        select(Broker)
        .where(
            Broker.organisation_id == user.organisation_id,
            Broker.id.in_(
                select(Submission.broker_id).where(
                    Submission.organisation_id == user.organisation_id
                )
            ),
        )
        .order_by(Broker.name)
    ).all()
    return QueueFilters(
        stages=[
            StageCount(stage=s, label=workflow.STAGE_LABELS[s], count=counts[s])
            for s in Stage
            if s in counts
        ],
        lines=list(Line),
        brokers=[BrokerSummary.model_validate(b) for b in brokers],
        underwriters=[
            UserSummary.model_validate(u) for u in underwriters(db, user.organisation_id)
        ],
        offices=[
            BrokerOfficeOut.model_validate(o)
            for o in db.scalars(
                select(BrokerOffice)
                .where(
                    BrokerOffice.organisation_id == user.organisation_id,
                    BrokerOffice.id.in_(
                        select(office_of_submission()).where(
                            Submission.organisation_id == user.organisation_id
                        )
                    ),
                )
                .order_by(BrokerOffice.name)
            )
        ],
    )


def queue_view(
    db: Session,
    user: User,
    params: filters.QueueFilterParams,
    tab: QueueTab | Literal["all"] | None,
    sort: SortKey | None,
    order: Literal["asc", "desc"],
    page: int,
    page_size: int,
    anyone: bool,
    include_filters: bool,
) -> QueueView:
    from app.triage import shapes as triage_shapes

    options = filter_options(db, user) if include_filters else None
    if params.unassigned:
        params.underwriter_id = None
    elif (
        options
        and not anyone
        and params.underwriter_id is None
        and any(u.id == user.id for u in options.underwriters)
    ):
        params.underwriter_id = user.id
    conditions = filters.conditions(db, user, params)
    counts = tab_counts(db, conditions)
    totals = {t.key: t.count for t in counts}
    selected: QueueTab | Literal["all"] = (
        tab
        if tab is not None
        else next((key for key in tabs.OPENING_ORDER if totals[key]), QueueTab.TO_WORK)
    )
    if sort is None:
        sort = "priority" if selected == QueueTab.TO_WORK else "time_in_stage"
    results = submission_page(
        db,
        user,
        conditions,
        None if selected == "all" else selected,
        sort,
        order,
        page,
        page_size,
        total=sum(totals.values()) if selected == "all" else totals[selected],
    )
    return QueueView(
        filters=options,
        industries=triage_shapes.industry_types(db, user).items if options else [],
        underwriter_id=params.underwriter_id,
        tabs=counts,
        tab=selected,
        sort=sort,
        results=results,
    )


def submission_detail(db: Session, user: User, submission: Submission) -> SubmissionDetail:
    """One submission in full, with its stage and the actions allowed next."""
    locations = db.scalars(
        select(Location)
        .where(Location.submission_id == submission.id)
        .options(selectinload(Location.buildings))
        .order_by(Location.number)
    ).all()
    fact_counts: dict[FactStatus, int] = dict(
        db.execute(
            select(Fact.status, func.count())
            .where(Fact.submission_id == submission.id)
            .group_by(Fact.status)
        ).all()
    )
    # A removed premises or building leaves the totals (depth contract DP12).
    buildings = [
        b
        for loc in locations
        if loc.removed_at is None
        for b in loc.buildings
        if b.removed_at is None
    ]
    totals = [b.total_insured_value for b in buildings]
    known = sum((b.known_insured_value for b in buildings), Decimal(0))
    tiv = (
        sum((t for t in totals if t is not None), Decimal(0))
        if buildings and all(t is not None for t in totals)
        else None
    )
    renewed = clearance_queries.visible_renewal(db, submission)
    return SubmissionDetail(
        **_list_items(db, user, [(submission, scoring.current_score(db, submission))])[
            0
        ].model_dump(exclude={"insured", "broker", "office"}),
        insured=submission.insured,
        broker=submission.broker,
        producer=submission.producer,
        expiration_date=submission.expiration_date,
        prior_carrier=submission.prior_carrier,
        originating_email=submission.originating_email,
        requested_coverage=submission.requested_coverage,
        total_insured_value=tiv,
        known_insured_value=known,
        locations=locations,
        exposures=submission.exposures,
        exposure_periods=submission.exposure_periods,
        underlying_policies=submission.underlying_policies,
        named_insureds=submission.named_insureds,
        vehicles=submission.vehicles,
        office=submission.office,
        retail_broker=submission.retail_broker,
        dropped_lines=submission.dropped_lines or [],
        losses=submission.losses,
        fact_counts=FactCounts(**{FactStatus(k).value: v for k, v in fact_counts.items()}),
        vehicle_groups=submission.vehicle_groups,
        loss_periods=submission.loss_periods,
        attention=submission.attention,
        # The checks across documents: values that disagree. Other attention items
        # (a decision that may no longer hold, intake's own notes) are not conflicts.
        conflict_count=sum(
            1
            for a in submission.attention
            if a.get("code") not in decisions.KEPT_ATTENTION | {"lines_assumed"}
        ),
        custom_values=submission.custom_values or {},
        renewal_of_submission_id=renewed.id if renewed else None,
        document_count=len(submission.documents),
        allowed_actions=[
            AllowedActionOut.model_validate(a) for a in workflow.allowed_actions(submission, user)
        ],
    )


# Entries whose stored words can name another broker's submission, or a file of theirs: a
# typed reason among them, which a person may use to name the submission renewed.
_FIXED_WORDS = {
    "clearance.letter_recorded": "Broker of record letter recorded",
    "clearance.letter_rescinded": "Broker of record letter rescinded",
    "submission.renewal_marked": "Marked as a renewal",
    "submission.renewal_cleared": "Renewal mark cleared",
}


def _without_reasons(entry: ActivityEventOut) -> ActivityEventOut:
    """What a limited person is told of a block, a clearing, a letter recorded or rescinded
    and a renewal mark set or removed: that it happened. The reason and the stored words
    can name a submission they cannot open, so every such entry reads this way, whether or
    not one is involved, and only the details listed here are copied."""
    details = entry.details
    to_stage = details.get("to_stage") if entry.action == "submission.stage_changed" else None
    changes: dict[str, Any]
    if to_stage in (Stage.BLOCKED, Stage.CLEARED):
        changes = {"details": {key: details.get(key) for key in ("from_stage", "to_stage")}}
        if to_stage == Stage.CLEARED:
            changes["summary"] = "Moved to cleared"
        else:
            # Not who: the person who chose may be known to work the other submission.
            changes |= {
                "summary": "Moved to blocked at clearance",
                "actor_type": ActorType.SYSTEM,
                "actor_name": "Clearance",
            }
    elif entry.action == "clearance.cleared_without_minimum":
        missing = details.get("missing") or []
        changes = {
            "summary": f"Cleared without the minimum (no {', no '.join(missing)})",
            "details": {"missing": missing},
        }
    elif entry.action in _FIXED_WORDS:
        changes = {"summary": _FIXED_WORDS[entry.action], "details": {}}
    else:
        return entry
    return entry.model_copy(update=changes)


def activity_events(db: Session, user: User, submission: Submission) -> list[ActivityEventOut]:
    """Everything that has happened to the submission, newest first."""
    events = db.scalars(
        select(ActivityEvent)
        .where(
            ActivityEvent.submission_id == submission.id,
            ActivityEvent.organisation_id == user.organisation_id,
        )
        .order_by(ActivityEvent.occurred_at.desc(), ActivityEvent.id)
    ).all()

    drafts = follow_ups.hidden_references(
        db, user, {e.subject_id for e in events if e.subject_type == "follow_up" and e.subject_id}
    )
    hidden = {
        e.id: "A follow-up was copied"
        for e in events
        if e.subject_type == "follow_up" and e.subject_id in drafts
    }
    entries = [
        ActivityEventOut(
            id=e.id,
            occurred_at=e.occurred_at,
            actor_type=e.actor_type,
            actor_name=e.actor_user.name if e.actor_user else (e.actor_label or "System"),
            action=e.action,
            summary=hidden.get(e.id, e.summary),
            details={} if e.id in hidden else e.details,
        )
        for e in events
        if clearance_queries.visible_activity(db, user, e)
    ]
    if db.info.get("case_restricted"):
        return [_without_reasons(entry) for entry in entries]
    return entries
