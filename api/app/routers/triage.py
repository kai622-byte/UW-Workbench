"""Triage: a submission's score explained, the decisions at triage, re-scoring, the score
settings and the profitability table (contract section 3, `m2c-triage`)."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated, Any, Literal

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app import approval, workflow
from app.auth.deps import DbSession, require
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
    Approval,
    ConfigVersion,
    CustomField,
    Feedback,
    IndustryType,
    ProfitabilityLoad,
    ProfitabilityRow,
    RuleEvaluation,
    Score,
    Submission,
    User,
)
from app.routers.submissions import get_submission_or_404, submission_detail
from app.rules.catalogue import BY_KEY as CATALOGUE
from app.rules.catalogue import LIMIT_REQUESTED
from app.rules.industry import current_appetite_version
from app.rules.loader import current_version
from app.rules.versions import NotADraft
from app.rules.vocabulary import ADDED_PREFIX
from app.schemas import (
    ApprovalOut,
    HitRatioOut,
    IndustryOut,
    ProfitabilityRowOut,
    ReasonOut,
    ScoreFactorOut,
    ScoreOut,
    ScoreSettingsOut,
    SubmissionDetail,
    UserSummary,
    VersionOut,
)
from app.triage import hit_ratio as hr
from app.triage import profitability, run
from app.triage import score as scoring
from app.triage import settings as score_settings
from app.triage.schemas import (
    EarlierScoreOut,
    EnterableOut,
    EnterValueIn,
    IndustryTypesOut,
    LikelihoodOut,
    NoteIn,
    ProfitabilityHistoryOut,
    ProfitabilityLoadOut,
    ProfitabilityPage,
    ProfitabilityRowNamed,
    ReasonIn,
    RescoreAllOut,
    SettingsDraftIn,
    SettingsOverviewOut,
    SettingsVersionOut,
    TriageOut,
)
from app.workflow import triage as actions

router = APIRouter(tags=["triage"])

Reader = Annotated[User, Depends(require(Permission.SUBMISSION_READ))]
Decider = Annotated[User, Depends(require(Permission.TRIAGE_DECIDE))]
SenderOn = Annotated[User, Depends(require(Permission.TRIAGE_SEND_ON))]
Rescorer = Annotated[User, Depends(require(Permission.TRIAGE_RESCORE))]
Reviewer = Annotated[User, Depends(require(Permission.FACT_REVIEW))]
ConfigReader = Annotated[User, Depends(require(Permission.CONFIG_READ))]
Editor = Annotated[User, Depends(require(Permission.CONFIG_EDIT))]

MAX_FILE_BYTES = 10 * 1024 * 1024


def _not_cached(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


# -- a submission's triage ---------------------------------------------------------------


def _owned(db: Session, model: Any, record_id: uuid.UUID | None, org: uuid.UUID) -> Any:
    """A record of the organisation's own by id, or None: every lookup is scoped."""
    if record_id is None:
        return None
    return db.scalar(select(model).where(model.id == record_id, model.organisation_id == org))


def _summary(db: Session, user_id: uuid.UUID | None, org: uuid.UUID) -> UserSummary | None:
    found = _owned(db, User, user_id, org)
    return UserSummary.model_validate(found) if found else None


def score_out(score: Score, appetite_version_id: uuid.UUID | None) -> ScoreOut:
    factors = score.factors or {}
    return ScoreOut(
        id=score.id,
        state=score.state,
        value=score.value,
        tier=score.tier,
        factors=[ScoreFactorOut.model_validate(f) for f in factors.get("factors", [])],
        reasons=[ReasonOut.model_validate(r) for r in factors.get("reasons", [])],
        appetite_version_id=appetite_version_id,
        settings_version_id=score.settings_version_id,
        computed_at=score.computed_at,
    )


def _enterable(db: Session, submission: Submission, factors: dict[str, Any]) -> list[EnterableOut]:
    """The missing values a person can give on the Triage topic."""
    found: list[EnterableOut] = []
    keys = {m["field"] for m in factors.get("missing", [])}
    insured = submission.insured
    if keys & {"industry_type", "industry_segment", "sic_code"} or factors.get("industry", {}).get(
        "missing"
    ) in ("no_sic_code", "not_in_mapping"):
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
    return found


def triage_out(db: Session, user: User, submission: Submission) -> TriageOut:
    score = scoring.current_score(db, submission)
    waiting = next(
        (a.get("message") for a in submission.attention or [] if a.get("code") == run.WAITING),
        None,
    )
    if score is None:
        return TriageOut(score=None, waiting=waiting)
    factors = score.factors or {}
    org = submission.organisation_id
    evaluation = _owned(db, RuleEvaluation, score.evaluation_id, org)
    appetite_now = current_appetite_version(db, submission.organisation_id)
    settings_now = current_version(db, submission.organisation_id, ConfigKind.SCORE_SETTINGS)
    settings_version = _owned(db, ConfigVersion, score.settings_version_id, org)
    settings_used = score_settings.settings_of(db, settings_version) if settings_version else None
    evidence: dict[str, Any] = next(
        (f.get("evidence", {}) for f in factors.get("factors", []) if f["key"] == "hit_ratio"), {}
    )
    likelihood = factors.get("likelihood")
    industry = factors.get("industry") or {}
    table = next(
        (
            f.get("evidence", {}).get("table")
            for f in factors.get("factors", [])
            if f["key"] == "profitability"
        ),
        None,
    )
    mine = db.scalar(
        select(Feedback.verdict).where(
            Feedback.organisation_id == user.organisation_id,
            Feedback.user_id == user.id,
            Feedback.subject_type == FeedbackSubject.SCORE,
            Feedback.subject_id == score.id,
        )
    )
    earlier_rows = db.execute(
        select(Score, RuleEvaluation)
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
        lines=factors.get("lines", []),
        submission_rules=factors.get("submission_rules", []),
        unevaluated=factors.get("unevaluated", []),
        missing=factors.get("missing", []),
        enterable=_enterable(db, submission, factors),
        notes=factors.get("notes", []),
        likelihood=(
            LikelihoodOut(
                level=likelihood["level"],
                level_words=likelihood["level_words"],
                words=likelihood["words"],
                helps=likelihood["helps"],
                since=likelihood["since"],
                until=likelihood["until"],
                days_to_effective_date=likelihood.get("days_to_effective_date"),
                hit_ratio=HitRatioOut(
                    broker_id=uuid.UUID(evidence["broker_id"]),
                    binds=evidence["binds"],
                    quotes=evidence["quotes"],
                    ratio=evidence["ratio"],
                    adjusted_ratio=evidence["adjusted_ratio"],
                    book_average=evidence["book_average"],
                    level=evidence["level"],
                    enough_history=evidence["enough_history"],
                ),
            )
            if likelihood and evidence
            else None
        ),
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
        profitability_synthetic=table.get("synthetic") if table else None,
        my_feedback=mine,
        earlier=[
            EarlierScoreOut(
                id=s.id,
                state=s.state,
                value=s.value,
                tier=s.tier,
                computed_at=s.computed_at,
                trigger=e.trigger if e else None,
                appetite_version=(s.factors or {}).get("appetite_version", {}).get("number"),
                settings_version=(s.factors or {}).get("settings_version", {}).get("number"),
            )
            for s, e in earlier_rows
        ],
    )


@router.get("/submissions/{submission_id}/triage")
def get_triage(db: DbSession, user: Reader, submission_id: uuid.UUID) -> TriageOut:
    """The score with everything behind it: each line's tier and rules, the profitability
    rows, the broker's record, what is missing, and how the score is worked out."""
    return triage_out(db, user, get_submission_or_404(db, user, submission_id))


def _do(db: Session, user: User, submission_id: uuid.UUID, action: workflow.Action) -> Submission:
    submission = get_submission_or_404(db, user, submission_id)
    reason = workflow.ensure_allowed(submission, user, action)
    if reason is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, reason)
    return submission


def _refused(exc: Exception) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, str(exc))


@router.post("/submissions/{submission_id}/triage/move-to-review")
def move_to_review(
    db: DbSession, user: Decider, submission_id: uuid.UUID, body: NoteIn
) -> SubmissionDetail:
    """Move a triaged submission on to review (scored, or with a decline suggested)."""
    submission = _do(db, user, submission_id, actions.MOVE_TO_REVIEW)
    actions.move_to_review(db, submission, user, body.note)
    db.flush()
    return submission_detail(db, user, submission)


@router.post("/submissions/{submission_id}/triage/send-on")
def send_on(
    db: DbSession, user: SenderOn, submission_id: uuid.UUID, body: ReasonIn
) -> SubmissionDetail:
    """Send a submission that needs information on to review, with a reason."""
    submission = _do(db, user, submission_id, actions.SEND_ON)
    try:
        actions.send_on_to_review(db, submission, user, body.reason)
    except actions.Refused as exc:
        raise _refused(exc) from None
    db.flush()
    return submission_detail(db, user, submission)


@router.post("/submissions/{submission_id}/triage/decline")
def decline(
    db: DbSession, user: Decider, submission_id: uuid.UUID, body: ReasonIn
) -> SubmissionDetail:
    """A person declines the submission, with a reason."""
    submission = _do(db, user, submission_id, actions.DECLINE)
    try:
        actions.decline(db, submission, user, body.reason)
    except actions.Refused as exc:
        raise _refused(exc) from None
    db.flush()
    return submission_detail(db, user, submission)


@router.post("/submissions/{submission_id}/withdraw")
def withdraw(
    db: DbSession, user: Decider, submission_id: uuid.UUID, body: ReasonIn
) -> SubmissionDetail:
    """Record that the broker withdrew the submission, with a reason."""
    submission = _do(db, user, submission_id, actions.WITHDRAW)
    try:
        actions.withdraw(db, submission, user, body.reason)
    except actions.Refused as exc:
        raise _refused(exc) from None
    db.flush()
    return submission_detail(db, user, submission)


@router.post("/submissions/{submission_id}/triage/rescore")
def rescore(db: DbSession, user: Rescorer, submission_id: uuid.UUID) -> TriageOut:
    """Score again against the current appetite rules and score settings."""
    submission = _do(db, user, submission_id, actions.RESCORE)
    try:
        actions.rescore(db, submission, user)
    except actions.Refused as exc:
        raise _refused(exc) from None
    db.flush()
    return triage_out(db, user, submission)


@router.post("/submissions/{submission_id}/values")
def enter_value(
    db: DbSession, user: Reviewer, submission_id: uuid.UUID, body: EnterValueIn
) -> TriageOut:
    """Give a missing value (a SIC code, a line's governing state); triage runs again
    under the versions the submission was triaged under."""
    submission = _do(db, user, submission_id, actions.ENTER_VALUE)
    try:
        actions.enter_value(db, submission, user, body.path, body.value)
    except actions.Refused as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    db.flush()
    return triage_out(db, user, submission)


@router.post("/triage/rescore")
def rescore_all(db: DbSession, user: Rescorer) -> RescoreAllOut:
    """Re-score every open submission against the current versions."""
    try:
        done = run.rescore_all(db, user.organisation_id, user)
    except run.NotReady as exc:
        raise _refused(exc) from None
    db.commit()  # before answering, so the queue reads the new order
    return RescoreAllOut(rescored=done)


@router.get("/triage/industry-types")
def industry_types(db: DbSession, user: Reader) -> IndustryTypesOut:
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


@router.get("/brokers/{broker_id}/hit-ratio")
def broker_hit_ratio(
    db: DbSession, user: Reader, broker_id: uuid.UUID, as_of: date | None = None
) -> HitRatioOut:
    """A broker's binds and quotes over 24 months, with the adjusted ratio and level."""
    from app.models import Broker

    broker = db.scalar(
        select(Broker).where(Broker.id == broker_id, Broker.organisation_id == user.organisation_id)
    )
    if broker is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such broker")
    h = hr.hit_ratio(db, user.organisation_id, broker.id, as_of=as_of)
    return HitRatioOut(
        broker_id=broker.id,
        binds=h.binds,
        quotes=h.quotes,
        ratio=h.ratio,
        adjusted_ratio=h.adjusted_ratio,
        book_average=h.book_average,
        level=h.level,
        enough_history=h.enough_history,
    )


# -- the score settings ------------------------------------------------------------------


def _version_out(db: Session, version: ConfigVersion) -> VersionOut:
    org = version.organisation_id
    rounds = db.scalars(
        select(Approval)
        .where(Approval.version_id == version.id, Approval.organisation_id == org)
        .order_by(Approval.round)
    ).all()
    return VersionOut(
        id=version.id,
        kind=version.kind,
        number=version.number,
        status=version.status,
        origin=version.origin,
        based_on_version_id=version.based_on_version_id,
        created_by=_summary(db, version.created_by_user_id, org),
        created_at=version.created_at,
        approved_at=version.approved_at,
        approvals=[
            ApprovalOut(
                id=a.id,
                round=a.round,
                submitted_by=_summary(db, a.submitted_by_user_id, org),
                submitted_at=a.submitted_at,
                submitter_note=a.submitter_note,
                decision=a.decision,
                decided_by=_summary(db, a.decided_by_user_id, org),
                decided_at=a.decided_at,
                comment=a.comment,
            )
            for a in rounds
        ],
    )


def _settings_version(db: Session, version: ConfigVersion) -> SettingsVersionOut | None:
    settings = score_settings.settings_of(db, version)
    if settings is None:
        return None
    blockers = (
        approval.READY[ConfigKind.SCORE_SETTINGS](db, version)
        if version.status == VersionStatus.DRAFT
        else []
    )
    return SettingsVersionOut(
        version=_version_out(db, version),
        settings=ScoreSettingsOut(
            version_id=version.id,
            weight_appetite=settings.weight_appetite,
            weight_profitability=settings.weight_profitability,
            weight_hit_ratio=settings.weight_hit_ratio,
            points_prefer=settings.points_prefer,
            points_flag=settings.points_flag,
            tier_points=settings.tier_points,
            hit_ratio_k=settings.hit_ratio_k,
            hit_ratio_min_quotes=settings.hit_ratio_min_quotes,
        ),
        words=score_settings.words(settings),
        blockers=blockers,
    )


def _settings_overview(db: Session, user: User) -> SettingsOverviewOut:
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
        earlier=[_version_out(db, v) for v in earlier],
        can_edit=has_permission(user.role_keys, Permission.CONFIG_EDIT),
    )


@router.get("/triage/settings", dependencies=[Depends(_not_cached)])
def get_settings(db: DbSession, user: ConfigReader) -> SettingsOverviewOut:
    """The current score settings, the version waiting to become current, and earlier ones."""
    return _settings_overview(db, user)


@router.post("/triage/settings", status_code=status.HTTP_201_CREATED)
def start_settings_draft(db: DbSession, user: Editor) -> SettingsOverviewOut:
    """Start a draft from the current settings. It changes no score until approved."""
    try:
        score_settings.create_draft(db, user)
    except score_settings.SettingsRefused as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "; ".join(exc.problems)) from None
    db.commit()
    return _settings_overview(db, user)


@router.put("/triage/settings/{version_id}")
def edit_settings_draft(
    db: DbSession, user: Editor, version_id: uuid.UUID, body: SettingsDraftIn
) -> SettingsOverviewOut:
    """Change a draft's numbers. Submit and approve it through the configuration routes."""
    version = db.scalar(
        select(ConfigVersion).where(
            ConfigVersion.id == version_id, ConfigVersion.organisation_id == user.organisation_id
        )
    )
    if version is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such version")
    try:
        score_settings.edit_draft(db, user, version, body.model_dump())
    except score_settings.SettingsRefused as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "; ".join(exc.problems)
        ) from None
    except NotADraft as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    db.commit()
    return _settings_overview(db, user)


# -- the profitability table -----------------------------------------------------------------


def _load_out(db: Session, load: ProfitabilityLoad) -> ProfitabilityLoadOut:
    return ProfitabilityLoadOut(
        id=load.id,
        filename=load.filename,
        loaded_by=_summary(db, load.loaded_by_user_id, load.organisation_id),
        loaded_at=load.created_at,
        synthetic=load.synthetic,
        row_count=load.row_count,
        is_current=load.is_current,
    )


ProfitabilitySort = Literal["line", "state", "industry_type", "tier"]


@router.get("/triage/profitability", dependencies=[Depends(_not_cached)])
def get_profitability(
    db: DbSession,
    user: ConfigReader,
    q: Annotated[str | None, Query(description="Industry type contains")] = None,
    line: Line | None = None,
    state: Annotated[str | None, Query(max_length=2)] = None,
    tier: Annotated[str | None, Query(max_length=40)] = None,
    sort: ProfitabilitySort = "line",
    order: Literal["asc", "desc"] = "asc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=500)] = 50,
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
    current = score_settings.current(db, user.organisation_id)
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
        load=_load_out(db, load),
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
        tiers_without_points=[t for t in tiers if current and t not in current.tier_points],
    )


@router.get("/triage/profitability/loads", dependencies=[Depends(_not_cached)])
def profitability_loads(db: DbSession, user: ConfigReader) -> ProfitabilityHistoryOut:
    """Every load of the table, newest first."""
    loads = db.scalars(
        select(ProfitabilityLoad)
        .where(ProfitabilityLoad.organisation_id == user.organisation_id)
        .order_by(ProfitabilityLoad.created_at.desc())
    ).all()
    return ProfitabilityHistoryOut(loads=[_load_out(db, x) for x in loads])


@router.post("/triage/profitability", status_code=status.HTTP_201_CREATED)
async def load_profitability(
    db: DbSession,
    user: Editor,
    file: Annotated[UploadFile, File()],
    synthetic: Annotated[bool, Form()] = False,
) -> ProfitabilityLoadOut:
    """Load a new table from a CSV file; it replaces the current one, and is logged.
    Every bad row is named, and then nothing is loaded."""
    content = await file.read(MAX_FILE_BYTES + 1)
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "The file is larger than 10 MB")
    try:
        loaded = profitability.load(
            db,
            user.organisation_id,
            content,
            file.filename or "profitability.csv",
            synthetic=synthetic,
            user=user,
        )
    except profitability.LoadRefused as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "\n".join([f"The file was not loaded. {len(exc.problems)} problems:", *exc.problems]),
        ) from None
    db.commit()
    return _load_out(db, loaded)
