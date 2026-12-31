"""The answers of the triage routes, built from the records: a submission's triage with
everything behind its score, the values a person can give, the score settings in
versions, the profitability table a page at a time, and the industry types."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app import approval
from app.auth.permissions import Permission, has_permission
from app.enums import (
    ConfigKind,
    CustomFieldStatus,
    FeedbackSubject,
    Line,
    VersionStatus,
)
from app.extraction import fields as schema_fields
from app.models import (
    ConfigVersion,
    CustomField,
    Feedback,
    IndustryType,
    ProfitabilityLoad,
    ProfitabilityRow,
    ReplayResult,
    ReplayRun,
    RuleEvaluation,
    Score,
    ScoreSettings,
    Submission,
    User,
)
from app.people import user_summary
from app.rules.catalogue import BY_KEY as CATALOGUE
from app.rules.catalogue import LIMIT_REQUESTED
from app.rules.industry import current_appetite_version
from app.rules.loader import current_version
from app.rules.shapes import version_out
from app.rules.values import LINE_LABELS
from app.rules.vocabulary import ADDED_PREFIX
from app.schemas import (
    HitRatioOut,
    IndustryOut,
    ProfitabilityRowOut,
    ReasonOut,
    ScoreComponentOut,
    ScoreOut,
    ScoreSettingsOut,
)
from app.triage import assignment, assistant, profitability, run
from app.triage import bind_model as models
from app.triage import hit_ratio as hr
from app.triage import replay as replays
from app.triage import score as scoring
from app.triage import settings as score_settings
from app.triage.schemas import (
    AssignmentRuleOut,
    AssignmentRulesOut,
    AssistantMessageOut,
    AssistantOut,
    AssistantRuleOut,
    DroppedLineOut,
    EarlierScoreOut,
    EnterableOut,
    FlagScoreOut,
    GroupRecordOut,
    HitRatiosOut,
    IndustryTypesOut,
    LikelihoodModelsOut,
    LikelihoodToBindOut,
    ModelInputOut,
    ModelVersionOut,
    NamedOption,
    ProfitabilityHistoryOut,
    ProfitabilityLoadOut,
    ProfitabilityPage,
    ProfitabilityRowNamed,
    ReplayPage,
    ReplayRowOut,
    ReplayRunOut,
    ReplaysOut,
    ReplayVersionOut,
    SettingsOverviewOut,
    SettingsVersionOut,
    TriageOut,
)
from app.triage.tiers import line_order as tiers_line_order

# -- a submission's triage ---------------------------------------------------------------


def owned(db: Session, model: Any, record_id: uuid.UUID | None, org: uuid.UUID) -> Any:
    """A record of the organisation's own by id, or None: every lookup is scoped."""
    if record_id is None:
        return None
    return db.scalar(select(model).where(model.id == record_id, model.organisation_id == org))


def score_out(score: Score, appetite_version_id: uuid.UUID | None) -> ScoreOut:
    """A score with its components and reasons; one kept from before has its reasons."""
    factors = score.factors or {}
    return ScoreOut(
        id=score.id,
        state=score.state,
        value=score.value,
        tier=score.tier,
        structure=score.structure,
        components=[ScoreComponentOut.model_validate(c) for c in factors.get("components", [])],
        reasons=[ReasonOut.model_validate(r) for r in factors.get("reasons", [])],
        appetite_version_id=appetite_version_id,
        settings_version_id=score.settings_version_id,
        computed_at=score.computed_at,
    )


def _likelihood_to_bind(found: dict[str, Any] | None) -> LikelihoodToBindOut | None:
    if not found:
        return None
    record = found["hit_ratio"]
    return LikelihoodToBindOut(
        level=found["level"],
        level_words=found["level_words"],
        words=found["words"],
        helps=found["helps"],
        since=found["since"],
        until=found["until"],
        days_to_effective_date=found.get("days_to_effective_date"),
        records=found.get("records", []),
        model=found.get("model"),
        in_score=bool(found.get("in_score")),
        min_quotes=found.get("min_quotes"),
        hit_ratio=HitRatioOut(
            broker_id=uuid.UUID(record["broker_id"]),
            binds=record["binds"],
            quotes=record["quotes"],
            ratio=record["ratio"],
            adjusted_ratio=record["adjusted_ratio"],
            book_average=record["book_average"],
            level=record["level"],
            enough_history=record["enough_history"],
        ),
    )


def _flags(factors: dict[str, Any]) -> FlagScoreOut | None:
    found = factors.get("flags")
    if not found:
        return None
    read = found.get("read") or {}
    return FlagScoreOut(
        start=found["start"],
        value=found["value"],
        playbook_version=(found.get("playbook") or {}).get("number"),
        read_at=read.get("at"),
        passages=factors.get("playbook_flags", []),
        words=found["words"],
    )


def _premiums(submission: Submission, user: User) -> list[EnterableOut]:
    """Each requested line's expiring premium not given yet, when this person may give it
    (depth contract T10): from extracted to in review, with or without a score yet."""
    from app.workflow import ownership

    if ownership.may_give_expiring_premium(submission, user) is not None:
        return []
    coverage = submission.requested_coverage or {}
    found = []
    for line in sorted(set(submission.lines) - submission.dropped, key=tiers_line_order):
        if (coverage.get(line) or {}).get("expiring_premium") not in (None, ""):
            continue
        group = next(
            (g for g in schema_fields.COVERAGE_GROUPS if g.prefix == f"coverage.{line}"), None
        )
        spec = group.field("expiring_premium") if group else None
        if spec is None:
            continue
        found.append(
            EnterableOut(
                path=f"coverage.{line}.expiring_premium",
                label=f"{LINE_LABELS.get(line, line)}: {spec.label.lower()}",
                kind=spec.type,
                hint=spec.hint,
                may_be_estimated=spec.may_be_estimated,
            )
        )
    return found


def takes_values(submission: Submission) -> bool:
    """Whether a missing value can be given on the Triage topic at this stage."""
    from app.workflow import triage as actions

    return actions.ENTER_VALUE in actions.actions(submission)


def enterable(
    db: Session, submission: Submission, factors: dict[str, Any]
) -> tuple[list[EnterableOut], set[str]]:
    """The missing values a person can give on the Triage topic."""
    found: list[EnterableOut] = []
    offered: set[str] = set()
    keys = {m["field"] for m in factors.get("missing", [])}
    insured = submission.insured
    if keys & {"industry_type", "industry_segment", "sic_code"} or factors.get("industry", {}).get(
        "missing"
    ) in ("no_sic_code", "not_in_mapping"):
        offered.update({"industry_type", "industry_segment", "sic_code"})
        spec = schema_fields.INSURED.field("sic_code")
        assert spec is not None
        found.append(
            EnterableOut(
                path="insured.sic_code",
                label=spec.label,
                kind=spec.type,
                hint=spec.hint,
                has_value=bool((insured.sic_code or "").strip()),
                value=insured.sic_code,
            )
        )
    for line in factors.get("lines", []):
        if line.get("governing_state"):
            continue
        group = next(
            (g for g in schema_fields.COVERAGE_GROUPS if g.prefix == f"coverage.{line['line']}"),
            None,
        )
        spec = group.field("governing_state") if group else None
        if spec is None:
            continue
        offered.add(f"requested_coverage.{line['line']}.governing_state")
        found.append(
            EnterableOut(
                path=f"coverage.{line['line']}.governing_state",
                label=f"{line['label']}: governing state",
                kind=spec.type,
                hint=spec.hint,
            )
        )
    # Each missing field with the lines its rules were about (every requested line when a
    # rule names none), so a line's own value gets that line's path.
    wanted: list[tuple[str, str | None]] = []
    for item in factors.get("unevaluated", []):
        lines = [item["line"]] if item.get("line") else list(submission.lines)
        for key in item.get("missing_fields", []):
            wanted += [(key, line) for line in lines] + [(key, None)]
    labels = {x["line"]: x["label"] for x in factors.get("lines", [])}
    coverage = submission.requested_coverage or {}
    paths = {e.path for e in found}

    def add(entry: EnterableOut) -> None:
        offered.add(key)
        if entry.path not in paths:
            paths.add(entry.path)
            found.append(entry)

    for key, line in sorted(set(wanted), key=lambda w: (w[0], w[1] or "")):
        if key.startswith(ADDED_PREFIX):
            name = key.removeprefix(ADDED_PREFIX)
            field = db.scalar(
                select(CustomField).where(
                    CustomField.organisation_id == submission.organisation_id,
                    CustomField.key == name,
                    CustomField.status == CustomFieldStatus.ACTIVE,
                )
            )
            if field is None or (field.scope == "line") != (line is not None):
                continue
            if field.line is not None and field.line != line:
                continue
            values = submission.custom_values or {}
            held = (values.get(line) or {}).get(name) if line else values.get(name)
            if held not in (None, ""):
                continue  # this line has its value; the rule lacked another line's
            where = f"{labels.get(line, line)}: " if line else ""
            add(
                EnterableOut(
                    path=f"{ADDED_PREFIX}{line}.{name}" if line else key,
                    label=f"{where}{field.label}",
                    kind=str(field.type),
                    choices=list(field.choices or []),
                )
            )
            continue
        if line is not None and key in ("limit_requested", "general_aggregate"):
            path = (
                LIMIT_REQUESTED.get(Line(line))
                if key == "limit_requested"
                else "requested_coverage.general_liability.general_aggregate"
                if line == Line.GENERAL_LIABILITY.value
                else None
            )
            if path is None:
                continue
            name = path.rsplit(".", 1)[1]
            if (coverage.get(line) or {}).get(name) not in (None, ""):
                continue
            group = next(
                (g for g in schema_fields.COVERAGE_GROUPS if g.prefix == f"coverage.{line}"), None
            )
            spec = group.field(name) if group else None
            if spec is None:
                continue
            add(
                EnterableOut(
                    path=f"coverage.{line}.{name}",
                    label=f"{labels.get(line, line)}: {spec.label}",
                    kind=spec.type,
                    hint=spec.hint,
                )
            )
            continue
        if line is not None:
            continue
        spec = schema_fields.INSURED.field(key) or schema_fields.SUBMISSION.field(key)
        if spec is None or key == "sic_code" or CATALOGUE.get(key, None) is None:
            continue
        prefix = "insured" if schema_fields.INSURED.field(key) else "submission"
        add(
            EnterableOut(
                path=f"{prefix}.{key}",
                label=spec.label,
                kind=spec.type,
                hint=spec.hint,
                choices=list(spec.choices or ()),
            )
        )
    return found, offered


def triage_out(db: Session, user: User, submission: Submission) -> TriageOut:
    """A submission's triage: the current score with everything behind it."""
    score = scoring.current_score(db, submission)
    waiting = next(
        (a.get("message") for a in submission.attention or [] if a.get("code") == run.WAITING),
        None,
    )
    if score is None:
        return TriageOut(score=None, waiting=waiting, enterable=_premiums(submission, user))
    factors = score.factors or {}
    org = submission.organisation_id
    evaluation = owned(db, RuleEvaluation, score.evaluation_id, org)
    appetite_now = current_appetite_version(db, submission.organisation_id)
    settings_now = current_version(db, submission.organisation_id, ConfigKind.SCORE_SETTINGS)
    settings_version = owned(db, ConfigVersion, score.settings_version_id, org)
    settings_used = score_settings.settings_of(db, settings_version) if settings_version else None
    industry = factors.get("industry") or {}
    structure = score.structure
    mine = db.scalar(
        select(Feedback.verdict).where(
            Feedback.organisation_id == user.organisation_id,
            Feedback.user_id == user.id,
            Feedback.subject_type == FeedbackSubject.SCORE,
            Feedback.subject_id == score.id,
        )
    )
    earlier_rows = db.execute(
        select(
            Score.id,
            Score.state,
            Score.value,
            Score.tier,
            Score.structure,
            Score.computed_at,
            RuleEvaluation.trigger,
            Score.factors["appetite_version"]["number"].as_integer().label("appetite_version"),
            Score.factors["settings_version"]["number"].as_integer().label("settings_version"),
        )
        .select_from(Score)
        .outerjoin(
            RuleEvaluation,
            (RuleEvaluation.id == Score.evaluation_id) & (RuleEvaluation.organisation_id == org),
        )
        .where(
            Score.organisation_id == org,
            Score.submission_id == submission.id,
            Score.is_current.is_(False),
        )
        .order_by(Score.computed_at.desc())
        .limit(10)
    ).all()
    return TriageOut(
        score=score_out(score, evaluation.version_id if evaluation else None),
        waiting=waiting,
        dropped=[
            DroppedLineOut(
                line=d["line"],
                label=LINE_LABELS.get(d["line"], d["line"]),
                reason=d.get("reason") or "",
                user=d.get("user"),
                at=d.get("at"),
            )
            for d in submission.dropped_lines or []
        ],
        assigned_by=assignment.assigned_by(db, submission),
        structure=structure,
        earlier_structure=scoring.EARLIER_STRUCTURE if structure == 1 else None,
        tier=factors.get("tier") if structure == 2 else None,
        flags=_flags(factors) if structure == 2 else None,
        playbook_version=(factors.get("playbook") or {}).get("number"),
        lines=factors.get("lines", []) if structure == 2 else [],
        submission_rules=factors.get("submission_rules", []) if structure == 2 else [],
        unevaluated=factors.get("unevaluated", []),
        missing=factors.get("missing", []),
        enterable=[
            *enterable(db, submission, factors)[0],
            *(_premiums(submission, user) if structure == 2 else []),
        ],
        notes=factors.get("notes", []),
        likelihood_to_bind=_likelihood_to_bind(factors.get("likelihood_to_bind"))
        if structure == 2
        else None,
        facts_read=factors.get("facts_read", {}),
        industry=IndustryOut(**industry) if industry.get("key") else None,
        industry_missing=industry.get("words"),
        appetite_version=(factors.get("appetite_version") or {}).get("number"),
        settings_version=(factors.get("settings_version") or {}).get("number"),
        appetite_is_current=bool(
            evaluation and appetite_now and evaluation.version_id == appetite_now.id
        ),
        settings_is_current=bool(settings_now and settings_now.id == score.settings_version_id),
        how_worked_out=score_settings.words(settings_used) if settings_used else [],
        my_feedback=mine,
        earlier=[
            EarlierScoreOut(
                id=s.id,
                state=s.state,
                value=s.value,
                tier=s.tier,
                structure=s.structure,
                computed_at=s.computed_at,
                trigger=s.trigger,
                appetite_version=s.appetite_version,
                settings_version=s.settings_version,
            )
            for s in earlier_rows
        ],
    )


def industry_types(db: Session, user: User) -> IndustryTypesOut:
    """The industry types of the current appetite guide, for the queue's filter."""
    version = current_appetite_version(db, user.organisation_id)
    if version is None:
        return IndustryTypesOut(items=[])
    rows = db.scalars(
        select(IndustryType)
        .where(
            IndustryType.version_id == version.id,
            IndustryType.organisation_id == version.organisation_id,
        )
        .order_by(IndustryType.segment, IndustryType.name)
    ).all()
    return IndustryTypesOut(
        items=[IndustryOut(key=r.key, name=r.name, segment=r.segment) for r in rows]
    )


def hit_ratio_out(db: Session, user: User, broker_id: uuid.UUID, as_of: date | None) -> HitRatioOut:
    """A broker's binds and quotes over 24 months, with the adjusted ratio and level."""
    h = hr.hit_ratio(db, user.organisation_id, broker_id, as_of=as_of)
    return HitRatioOut(
        broker_id=broker_id,
        binds=h.binds,
        quotes=h.quotes,
        ratio=h.ratio,
        adjusted_ratio=h.adjusted_ratio,
        book_average=h.book_average,
        level=h.level,
        enough_history=h.enough_history,
    )


# -- the score settings ------------------------------------------------------------------


def settings_out(settings: score_settings.Settings) -> ScoreSettingsOut:
    """A version's numbers, of either structure."""
    return ScoreSettingsOut(
        version_id=settings.version_id,
        structure=settings.structure,
        components=[
            ScoreComponentOut(
                key=c.key,
                label=c.label,
                on=c.on,
                available=c.available,
                always_on=c.always_on,
                weight=c.weight,
            )
            for c in settings.components
        ],
        tier_values=settings.tier_values,
        points_prefer=settings.points_prefer,
        points_flag=settings.points_flag,
        hit_ratio_k=settings.hit_ratio_k,
        hit_ratio_min_quotes=settings.hit_ratio_min_quotes,
        weight_appetite=settings.weight_appetite,
        weight_profitability=settings.weight_profitability,
        weight_hit_ratio=settings.weight_hit_ratio,
        tier_points=settings.tier_points,
    )


def _settings_version(db: Session, version: ConfigVersion) -> SettingsVersionOut | None:
    """A settings version with its numbers, in words, and what keeps a draft back."""
    settings = score_settings.settings_of(db, version)
    if settings is None:
        return None
    blockers = (
        approval.READY[ConfigKind.SCORE_SETTINGS](db, version) + assistant.blockers(db, version)
        if version.status == VersionStatus.DRAFT
        else []
    )
    starts_from = None
    if version.status == VersionStatus.DRAFT and not settings.scorable:
        start = score_settings.Settings.of(
            version,
            ScoreSettings(
                **score_settings.stored(score_settings.check(score_settings.start_values(settings)))
            ),
        )
        starts_from = settings_out(start)
    return SettingsVersionOut(
        version=version_out(db, version),
        settings=settings_out(settings),
        words=score_settings.words(settings),
        blockers=blockers,
        starts_from=starts_from,
    )


def settings_overview(db: Session, user: User) -> SettingsOverviewOut:
    """The current score settings, the version waiting, and earlier ones."""
    org = user.organisation_id
    current = current_version(db, org, ConfigKind.SCORE_SETTINGS)
    waiting = score_settings.draft_version(db, org)
    earlier = db.scalars(
        select(ConfigVersion)
        .where(
            ConfigVersion.organisation_id == org,
            ConfigVersion.kind == ConfigKind.SCORE_SETTINGS,
            ConfigVersion.status.in_((VersionStatus.SUPERSEDED, VersionStatus.DISCARDED)),
        )
        .order_by(ConfigVersion.number.desc())
    ).all()
    return SettingsOverviewOut(
        current=_settings_version(db, current) if current else None,
        waiting=_settings_version(db, waiting) if waiting else None,
        earlier=[version_out(db, v) for v in earlier],
        can_edit=has_permission(user.role_keys, Permission.CONFIG_EDIT),
    )


# -- the profitability table -----------------------------------------------------------------


def load_out(db: Session, load: ProfitabilityLoad) -> ProfitabilityLoadOut:
    """A load of the table, with who loaded it."""
    return ProfitabilityLoadOut(
        id=load.id,
        filename=load.filename,
        loaded_by=user_summary(db, load.loaded_by_user_id, load.organisation_id),
        loaded_at=load.created_at,
        synthetic=load.synthetic,
        row_count=load.row_count,
        is_current=load.is_current,
    )


ProfitabilitySort = Literal["line", "state", "industry_type", "tier"]


def profitability_page(
    db: Session,
    user: User,
    q: str | None,
    line: Line | None,
    state: str | None,
    tier: str | None,
    sort: ProfitabilitySort,
    order: Literal["asc", "desc"],
    page: int,
    page_size: int,
) -> ProfitabilityPage:
    """The current table, searched, filtered and sorted here, a page at a time."""
    load = profitability.current_load(db, user.organisation_id)
    if load is None:
        return ProfitabilityPage(
            load=None, items=[], total=0, page=page, page_size=page_size, tiers=[], states=[]
        )
    org = user.organisation_id
    conditions: list[Any] = [
        ProfitabilityRow.organisation_id == org,
        ProfitabilityRow.load_id == load.id,
    ]
    if q and q.strip():
        pattern = f"%{q.strip().lower().replace(' ', '_')}%"
        conditions.append(
            or_(
                ProfitabilityRow.industry_type_key.ilike(pattern),
                ProfitabilityRow.note.ilike(f"%{q.strip()}%"),
            )
        )
    if line:
        conditions.append(ProfitabilityRow.line == line)
    if state:
        conditions.append(ProfitabilityRow.state == state.upper())
    if tier:
        conditions.append(ProfitabilityRow.tier == tier)
    columns = {
        "line": ProfitabilityRow.line,
        "state": ProfitabilityRow.state,
        "industry_type": ProfitabilityRow.industry_type_key,
        "tier": ProfitabilityRow.tier,
    }
    column = columns[sort]
    ordering = [
        column.desc() if order == "desc" else column.asc(),
        ProfitabilityRow.line,
        ProfitabilityRow.state,
        ProfitabilityRow.industry_type_key,
    ]
    total = db.scalar(select(func.count()).select_from(ProfitabilityRow).where(*conditions)) or 0
    rows = db.scalars(
        select(ProfitabilityRow)
        .where(*conditions)
        .order_by(*ordering)
        .limit(page_size)
        .offset((page - 1) * page_size)
    ).all()
    tiers = sorted(db.scalars(select(ProfitabilityRow.tier).where(*conditions[:2]).distinct()))
    states = sorted(db.scalars(select(ProfitabilityRow.state).where(*conditions[:2]).distinct()))
    appetite = current_appetite_version(db, user.organisation_id)
    names = (
        dict(
            db.execute(
                select(IndustryType.key, IndustryType.name).where(
                    IndustryType.version_id == appetite.id, IndustryType.organisation_id == org
                )
            ).all()
        )
        if appetite
        else {}
    )
    return ProfitabilityPage(
        load=load_out(db, load),
        items=[
            ProfitabilityRowNamed(
                **ProfitabilityRowOut.model_validate(r).model_dump(),
                industry_type_name=names.get(r.industry_type_key),
            )
            for r in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
        tiers=tiers,
        states=states,
    )


def profitability_loads(db: Session, user: User) -> ProfitabilityHistoryOut:
    """Every load of the table, newest first."""
    loads = db.scalars(
        select(ProfitabilityLoad)
        .where(ProfitabilityLoad.organisation_id == user.organisation_id)
        .order_by(ProfitabilityLoad.created_at.desc())
    ).all()
    return ProfitabilityHistoryOut(loads=[load_out(db, x) for x in loads])


# -- assignment rules (DP7) ------------------------------------------------------------


def assignment_rules_out(db: Session, user: User) -> AssignmentRulesOut:
    """The assignment rules in order, in words, with how many each has assigned."""
    from app.models import ActivityEvent, Broker
    from app.queue.shapes import underwriters

    org = user.organisation_id
    rule_id = ActivityEvent.details["rule_id"].astext.label("rule_id")
    counts: dict[str, int] = {
        row.rule_id: row.n
        for row in db.execute(
            select(rule_id, func.count().label("n"))
            .where(
                ActivityEvent.organisation_id == org,
                ActivityEvent.action == assignment.ASSIGNED,
                ActivityEvent.details["rule_id"].astext.is_not(None),
            )
            .group_by(rule_id)
        )
    }
    version = current_appetite_version(db, org)
    types = (
        list(
            db.scalars(
                select(IndustryType)
                .where(IndustryType.organisation_id == org, IndustryType.version_id == version.id)
                .order_by(IndustryType.name)
            )
        )
        if version
        else []
    )
    return AssignmentRulesOut(
        rules=[
            AssignmentRuleOut(
                id=r.id,
                ordinal=r.ordinal,
                line=r.line,
                industry_segment=r.industry_segment,
                industry_type_key=r.industry_type_key,
                state=r.state,
                broker_id=r.broker_id,
                assign_to_user_id=r.assign_to_user_id,
                team=[uuid.UUID(x) for x in r.team] if r.team else None,
                active=r.active,
                words=assignment.describe(db, r),
                assigned=int(counts.get(str(r.id), 0)),
            )
            for r in assignment.rules(db, org)
        ],
        underwriters=[NamedOption(id=str(u.id), name=u.name) for u in underwriters(db, org)],
        brokers=[
            NamedOption(id=str(b.id), name=b.name)
            for b in db.scalars(
                select(Broker).where(Broker.organisation_id == org).order_by(Broker.name)
            )
        ],
        industry_types=[IndustryOut(key=t.key, name=t.name, segment=t.segment) for t in types],
        segments=sorted({t.segment for t in types if t.segment}),
        can_manage=has_permission(user.role_keys, Permission.ASSIGNMENT_MANAGE),
    )


# -- hit ratio by broker, office and industry type ---------------------------------------


def hit_ratios_out(db: Session, user: User, by: str, as_of: date | None) -> HitRatiosOut:
    """Every broker's, office's or industry type's record in the window, with counts."""
    from app import clock
    from app.models import Broker, BrokerOffice

    org = user.organisation_id
    as_of = as_of or clock.today(db, org)
    current = score_settings.current(db, org)
    k = current.hit_ratio_k if current else Decimal(10)
    min_quotes = current.hit_ratio_min_quotes if current else 10
    version = current_appetite_version(db, org)
    counts = hr.counts_by(db, org, as_of, by, version.id if version else None)
    whole = hr.Counts(
        sum(c.binds for c in counts.values()),
        sum(c.quotes for c in counts.values()),
        sum(c.synthetic for c in counts.values()),
    )
    names: dict[Any, str] = {}
    keys = [key for key in counts if key is not None]
    if by == "broker" and keys:
        names = {
            b.id: b.name
            for b in db.scalars(
                select(Broker).where(Broker.organisation_id == org, Broker.id.in_(keys))
            )
        }
    elif by == "office" and keys:
        names = {
            o.id: f"{o.name} ({o.broker.name})"
            for o in db.scalars(
                select(BrokerOffice).where(
                    BrokerOffice.organisation_id == org, BrokerOffice.id.in_(keys)
                )
            )
        }
    elif by == "industry_type" and keys and version is not None:
        names = {
            t.key: t.name
            for t in db.scalars(
                select(IndustryType).where(
                    IndustryType.organisation_id == org, IndustryType.version_id == version.id
                )
            )
        }
    items = []
    for key, c in counts.items():
        found = hr.record_of(key, c, whole, k, min_quotes)
        items.append(
            GroupRecordOut(
                by=by,
                label=scoring.GROUP_WORDS[by],
                key=str(key) if key is not None else None,
                name=names.get(key) if key is not None else None,
                binds=found.binds,
                quotes=found.quotes,
                ratio=found.ratio,
                adjusted_ratio=found.adjusted_ratio,
                enough_history=found.enough_history,
                level=found.level,
                unknown=key is None,
            )
        )
    items.sort(key=lambda r: (r.unknown, -r.quotes, (r.name or "").lower()))
    since, until = hr.window(as_of)
    return HitRatiosOut(
        by=by,
        items=items,
        book_binds=whole.binds,
        book_quotes=whole.quotes,
        book_average=whole.ratio,
        book_synthetic=whole.synthetic,
        min_quotes=min_quotes,
        k=k,
        since=since,
        until=until,
    )


# -- the likelihood model (D6) ---------------------------------------------------------


def _signed(x: float) -> str:
    return f"{x:+.4g}"


def _input_words(item: dict[str, Any]) -> str:
    """An input's terms in plain words, written by code from the file."""
    encoding = item["encoding"]
    if encoding == "linear":
        words = f"{_signed(item['coefficient'])} log-odds per unit"
        if item.get("transform") == "log1p":
            words += " of log(1 + value)"
        if item.get("center"):
            words += f" above {item['center']:g}"
        if item.get("clamp"):
            low, high = item["clamp"]
            words += f", the value held between {low:g} and {high:g}"
        return words
    if encoding == "bands":
        return "; ".join(
            f"{models.band_words(b)}: {_signed(b['coefficient'])}" for b in item["bands"]
        )
    parts = [f"{item['reference']}: 0 (compared with)"]
    parts += [f"{level}: {_signed(c)}" for level, c in item["levels"].items()]
    if "other" in item:
        parts.append(f"any other: {_signed(item['other'])}")
    return "; ".join(parts)


def model_version_out(db: Session, version: ConfigVersion) -> ModelVersionOut | None:
    model = models.model_of(db, version)
    if model is None:
        return None
    data = model.coefficients or {}
    return ModelVersionOut(
        version=version_out(db, version),
        name=str(data.get("name", "")),
        description=str(data.get("description", "")),
        fitted_on=model.fitted_on,
        synthetic=bool(model.fitted_on.get("synthetic")),
        intercept=f"{float(data.get('intercept', 0)):+.4g}",
        inputs=[
            ModelInputOut(
                name=item["name"],
                label=models.REGISTRY[item["name"]].label,
                words=_input_words(item),
            )
            for item in data.get("inputs", [])
            if item.get("name") in models.REGISTRY
        ],
        hit_ratio=data.get("hit_ratio"),
        filename=model.filename,
        sha256=model.sha256,
        blockers=approval.READY[ConfigKind.BIND_MODEL](db, version)
        if version.status == VersionStatus.DRAFT
        else [],
    )


def likelihood_models_out(db: Session, user: User) -> LikelihoodModelsOut:
    org = user.organisation_id
    current = current_version(db, org, ConfigKind.BIND_MODEL)
    waiting = models.waiting_version(db, org)
    earlier = db.scalars(
        select(ConfigVersion)
        .where(
            ConfigVersion.organisation_id == org,
            ConfigVersion.kind == ConfigKind.BIND_MODEL,
            ConfigVersion.status.not_in((VersionStatus.DRAFT, VersionStatus.SUBMITTED)),
            *([ConfigVersion.id != current.id] if current else []),
        )
        .order_by(ConfigVersion.number.desc())
    ).all()
    return LikelihoodModelsOut(
        current=model_version_out(db, current) if current else None,
        waiting=model_version_out(db, waiting) if waiting else None,
        earlier=[version_out(db, v) for v in earlier],
        can_edit=has_permission(user.role_keys, Permission.CONFIG_EDIT),
    )


# -- replays ---------------------------------------------------------------------------

ReplaySort = Literal["rank", "current_rank", "moved", "reference"]


def _replay_version(version: ConfigVersion) -> ReplayVersionOut:
    return ReplayVersionOut(
        kind=str(version.kind),
        kind_words=replays.KIND_WORDS[ConfigKind(version.kind)],
        id=version.id,
        number=version.number,
        status=str(version.status),
    )


def replay_run_out(db: Session, run: ReplayRun) -> ReplayRunOut:
    org = run.organisation_id
    versions = [owned(db, ConfigVersion, uuid.UUID(v), org) for v in (run.versions or {}).values()]
    return ReplayRunOut(
        id=run.id,
        scope=str(run.scope),
        status=replays.shown_status(run),
        ran_at=run.ran_at,
        requested_by=user_summary(db, run.requested_by_user_id, org),
        versions=[_replay_version(v) for v in versions if v is not None],
        counts=run.counts or {},
    )


def replays_out(db: Session, user: User) -> ReplaysOut:
    org = user.organisation_id
    return ReplaysOut(
        runs=[replay_run_out(db, r) for r in replays.latest(db, org)],
        replayable=[_replay_version(v) for v in replays.replayable(db, org)],
        can_run=has_permission(user.role_keys, Permission.CONFIG_EDIT),
    )


def replay_page(
    db: Session,
    run: ReplayRun,
    sort: ReplaySort,
    order: Literal["asc", "desc"],
    changed: bool,
    page: int,
    page_size: int,
) -> ReplayPage:
    """One page of a replay's rows, sorted and filtered here."""
    rows = list(
        db.scalars(
            select(ReplayResult).where(
                ReplayResult.run_id == run.id, ReplayResult.organisation_id == run.organisation_id
            )
        )
    )
    items = []
    for r in rows:
        f = r.factors or {}
        now = f.get("current") or {}
        items.append(
            ReplayRowOut(
                submission_id=r.submission_id,
                reference=f.get("reference", ""),
                insured=f.get("insured", ""),
                state=r.state,
                value=r.value,
                tier=r.tier,
                rank=int(f.get("rank", 0)),
                current_state=now.get("state", ""),
                current_value=now.get("value"),
                current_tier=now.get("tier", ""),
                current_rank=int(now.get("rank", 0)),
                current_kept=bool(now.get("kept")),
                outcome=f.get("outcome"),
                reasons=f.get("reasons", []),
            )
        )
    # Compared as the run's own counts compare (20.4): a kept score of the earlier
    # structure by its order and state only, its tier words never set beside the new ones;
    # with nothing to compare, nothing changes and the order is the replayed one.
    beside = (run.counts or {}).get("compared_with", replays.APPROVED)
    if changed and beside != replays.NOTHING:
        items = [
            i
            for i in items
            if i.current_state
            and (
                i.rank != i.current_rank
                or str(i.state) != i.current_state
                or (beside == replays.APPROVED and str(i.tier) != i.current_tier)
            )
        ]
    keys = {
        "rank": lambda i: (i.rank, i.reference),
        "current_rank": lambda i: (i.current_rank, i.reference),
        "moved": lambda i: (abs(i.rank - i.current_rank), i.reference),
        "reference": lambda i: (i.reference,),
    }
    if beside == replays.NOTHING:
        keys["current_rank"] = keys["moved"] = keys["rank"]
    items.sort(key=keys[sort], reverse=order == "desc")
    total = len(items)
    start = (page - 1) * page_size
    return ReplayPage(
        run=replay_run_out(db, run),
        items=items[start : start + page_size],
        total=total,
        page=page,
        page_size=page_size,
    )


# -- the triage design assistant -------------------------------------------------------


def assistant_out(db: Session, user: User) -> AssistantOut:
    from app.enums import Decision, MessageAuthor
    from app.guide import chat
    from app.models import GuideNote, Rule
    from app.rules.vocabulary import vocabulary
    from app.rules.wording import word_rule

    org = user.organisation_id
    can_post = has_permission(user.role_keys, Permission.CONFIG_EDIT) or has_permission(
        user.role_keys, Permission.CONFIG_APPROVE
    )
    version = assistant.current_draft(db, org)
    if version is None:
        return AssistantOut(version=None, state="idle", can_start=can_post, can_post=False)
    vocab = vocabulary(db, org, version)
    now = chat.state(db, version, drafted=False)
    rules = {str(r.id): r for r in db.scalars(select(Rule).where(Rule.version_id == version.id))}
    notes = {
        str(n.id): n
        for n in db.scalars(select(GuideNote).where(GuideNote.version_id == version.id))
    }
    out = []
    for m in chat.messages(db, version):
        proposed = m.proposed or {}
        run = (
            owned(db, ReplayRun, uuid.UUID(proposed["replay_id"]), org)
            if proposed.get("replay_id")
            else None
        )
        settings_version = (
            owned(db, ConfigVersion, uuid.UUID(proposed["settings_version_id"]), org)
            if proposed.get("settings_version_id")
            else None
        )
        out.append(
            AssistantMessageOut(
                id=m.id,
                author=str(m.author),
                who=(
                    user_summary(db, m.user_id, org).name  # type: ignore[union-attr]
                    if m.user_id and user_summary(db, m.user_id, org)
                    else (m.model if m.author == MessageAuthor.MODEL else None)
                ),
                body=m.body,
                at=m.created_at,
                files=[f["name"] for f in proposed.get("files", [])],
                rules=[
                    AssistantRuleOut(
                        id=rules[r].id,
                        words=word_rule(vocab, rules[r]),
                        decision=str(rules[r].decision),
                    )
                    for r in proposed.get("rules", [])
                    if r in rules
                ],
                notes=[notes[n].text for n in proposed.get("notes", []) if n in notes],
                settings=proposed.get("settings", {}),
                settings_version=settings_version.number if settings_version else None,
                problems=[
                    *proposed.get("problems", []),
                    *([proposed["settings_problem"]] if proposed.get("settings_problem") else []),
                    *([proposed["replay_problem"]] if proposed.get("replay_problem") else []),
                ],
                replay=replay_run_out(db, run) if run else None,
            )
        )
    undecided = sum(1 for r in rules.values() if r.decision == Decision.UNDECIDED) + sum(
        1 for n in notes.values() if n.decision == Decision.UNDECIDED
    )
    return AssistantOut(
        version=version_out(db, version),
        state=now.state,
        failure=now.failure,
        messages=out,
        blockers=approval.READY[ConfigKind.APPETITE_RULES](db, version)
        if version.status == VersionStatus.DRAFT
        else [],
        undecided=undecided,
        can_start=False,
        can_post=can_post and version.status == VersionStatus.DRAFT,
    )
