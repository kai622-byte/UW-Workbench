"""Triage: a submission's score explained, the decisions at triage, re-scoring, the score
settings and the profitability table (contract section 3)."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status,
)

from app.auth.deps import DbSession, require, require_any
from app.auth.permissions import Permission
from app.enums import Line, ReplayScope
from app.models import Broker, ConfigVersion, ReplayRun, User
from app.routers.common import (
    conflict,
    get_submission_or_404,
    no_store,
    submission_for,
)
from app.routers.submissions import submission_detail
from app.rules.versions import NotADraft
from app.schemas import HitRatioOut, SubmissionDetail
from app.triage import assignment, assistant, memo, profitability, run, shapes
from app.triage import bind_model as models
from app.triage import replay as replays
from app.triage import settings as score_settings
from app.triage.schemas import (
    AssignmentRulesIn,
    AssignmentRulesOut,
    AssistantOut,
    CalibrationMemoOut,
    EnterValueIn,
    HitRatiosOut,
    IndustryTypesOut,
    LikelihoodModelsOut,
    LineIn,
    NoteIn,
    ProfitabilityHistoryOut,
    ProfitabilityLoadOut,
    ProfitabilityPage,
    ReasonIn,
    ReplayIn,
    ReplayPage,
    ReplayRunOut,
    ReplaysOut,
    RescoreAllOut,
    SettingsDraftIn,
    SettingsOverviewOut,
    TriageOut,
)
from app.workflow import ownership
from app.workflow import triage as actions
from app.workflow import version as file_version

router = APIRouter(tags=["triage"])

Reader = Annotated[User, Depends(require(Permission.SUBMISSION_READ))]
Decider = Annotated[User, Depends(require(Permission.TRIAGE_DECIDE))]
SenderOn = Annotated[User, Depends(require(Permission.TRIAGE_SEND_ON))]
Rescorer = Annotated[User, Depends(require(Permission.TRIAGE_RESCORE))]
Reviewer = Annotated[User, Depends(require(Permission.FACT_REVIEW))]
ConfigReader = Annotated[User, Depends(require(Permission.CONFIG_READ))]
Editor = Annotated[User, Depends(require(Permission.CONFIG_EDIT))]
AssignmentManager = Annotated[User, Depends(require(Permission.ASSIGNMENT_MANAGE))]

MAX_FILE_BYTES = 10 * 1024 * 1024


# -- a submission's triage ---------------------------------------------------------------


@router.get("/submissions/{submission_id}/triage")
def get_triage(db: DbSession, user: Reader, submission_id: uuid.UUID) -> TriageOut:
    """The three readings apart (depth contract 20.4): the tier with each line's tier and
    rules, the score with its components and flags, and the likelihood to bind with the broker's
    record; what is missing, and how the score is worked out."""
    return shapes.triage_out(db, user, get_submission_or_404(db, user, submission_id))


@router.post("/submissions/{submission_id}/triage/move-to-review")
def move_to_review(
    db: DbSession, user: Decider, submission_id: uuid.UUID, body: NoteIn
) -> SubmissionDetail:
    """Move a triaged submission on to review (scored, or with a decline suggested)."""
    submission = submission_for(db, user, submission_id, actions.MOVE_TO_REVIEW)
    actions.move_to_review(db, submission, user, body.note)
    db.flush()
    return submission_detail(db, user, submission)


@router.post("/submissions/{submission_id}/triage/send-on")
def send_on(
    db: DbSession, user: SenderOn, submission_id: uuid.UUID, body: ReasonIn
) -> SubmissionDetail:
    """Send a submission that needs information on to review, with a reason."""
    submission = submission_for(db, user, submission_id, actions.SEND_ON)
    try:
        actions.send_on_to_review(db, submission, user, body.reason)
    except actions.Refused as exc:
        raise conflict(exc) from None
    db.flush()
    return submission_detail(db, user, submission)


@router.post("/submissions/{submission_id}/triage/decline")
def decline(
    db: DbSession, user: Decider, submission_id: uuid.UUID, body: ReasonIn
) -> SubmissionDetail:
    """A person declines the submission, with a reason."""
    submission = submission_for(db, user, submission_id, actions.DECLINE)
    try:
        actions.decline(db, submission, user, body.reason)
    except actions.Refused as exc:
        raise conflict(exc) from None
    db.flush()
    return submission_detail(db, user, submission)


@router.post("/submissions/{submission_id}/withdraw")
def withdraw(
    db: DbSession, user: Decider, submission_id: uuid.UUID, body: ReasonIn
) -> SubmissionDetail:
    """Record that the broker withdrew the submission, with a reason."""
    submission = submission_for(db, user, submission_id, actions.WITHDRAW)
    try:
        actions.withdraw(db, submission, user, body.reason)
    except actions.Refused as exc:
        raise conflict(exc) from None
    db.flush()
    return submission_detail(db, user, submission)


@router.post("/submissions/{submission_id}/triage/rescore")
def rescore(db: DbSession, user: Rescorer, submission_id: uuid.UUID) -> TriageOut:
    """Score again against the current appetite rules and score settings."""
    submission = submission_for(db, user, submission_id, actions.RESCORE)
    try:
        actions.rescore(db, submission, user)
    except actions.Refused as exc:
        raise conflict(exc) from None
    db.flush()
    return shapes.triage_out(db, user, submission)


@router.post("/submissions/{submission_id}/triage/drop-line")
def drop_line(db: DbSession, user: Decider, submission_id: uuid.UUID, body: LineIn) -> TriageOut:
    """Drop one line with a reason (DP10): it stays on the file, marked dropped, and
    leaves the tier, the score and the missing list. Never the last line."""
    submission = submission_for(db, user, submission_id, actions.DROP_LINE)
    try:
        actions.drop_line(db, submission, user, body.line, body.reason)
    except actions.Refused as exc:
        raise conflict(exc) from None
    db.flush()
    return shapes.triage_out(db, user, submission)


@router.post("/submissions/{submission_id}/triage/restore-line")
def restore_line(db: DbSession, user: Decider, submission_id: uuid.UUID, body: LineIn) -> TriageOut:
    """Bring a dropped line back; triage scores it again."""
    submission = submission_for(db, user, submission_id, actions.RESTORE_LINE)
    try:
        actions.restore_line(db, submission, user, body.line)
    except actions.Refused as exc:
        raise conflict(exc) from None
    db.flush()
    return shapes.triage_out(db, user, submission)


@router.post("/submissions/{submission_id}/values")
def enter_value(
    db: DbSession, user: Reviewer, submission_id: uuid.UUID, body: EnterValueIn
) -> TriageOut:
    """Give a missing value (a SIC code, a line's governing state, a line's expiring
    premium, which may be the person's own estimate); triage runs again under the versions
    the submission was triaged under."""
    if ownership.gives_expiring_premium(body.path):
        # A line's expiring premium is given from extracted on, not only at triage (T10).
        submission = get_submission_or_404(db, user, submission_id)
        file_version.check(submission)
        refused = ownership.may_give_expiring_premium(submission, user)
        if refused:
            raise HTTPException(status.HTTP_409_CONFLICT, refused)
    else:
        submission = submission_for(db, user, submission_id, actions.ENTER_VALUE)
    try:
        actions.enter_value(db, submission, user, body.path, body.value, body.estimated)
    except actions.NotYours as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    except actions.Refused as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    db.flush()
    return shapes.triage_out(db, user, submission)


@router.post("/triage/rescore")
def rescore_all(db: DbSession, user: Rescorer) -> RescoreAllOut:
    """Re-score every open submission against the current versions."""
    try:
        done = run.rescore_all(db, user.organisation_id, user)
    except run.NotReady as exc:
        raise conflict(exc) from None
    db.commit()  # before answering, so the queue reads the new order
    return RescoreAllOut(rescored=done)


@router.get("/triage/industry-types")
def industry_types(db: DbSession, user: Reader) -> IndustryTypesOut:
    """The industry types of the current appetite guide, for the queue's filter."""
    return shapes.industry_types(db, user)


@router.get("/brokers/{broker_id}/hit-ratio")
def broker_hit_ratio(
    db: DbSession, user: Reader, broker_id: uuid.UUID, as_of: date | None = None
) -> HitRatioOut:
    """A broker's binds and quotes over 24 months, with the adjusted ratio and level."""
    broker = shapes.owned(db, Broker, broker_id, user.organisation_id)
    if broker is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such broker")
    return shapes.hit_ratio_out(db, user, broker.id, as_of)


@router.get("/triage/hit-ratios", dependencies=[Depends(no_store)])
def hit_ratios(
    db: DbSession,
    user: ConfigReader,
    by: Literal["broker", "office", "industry_type"] = "broker",
    as_of: date | None = None,
) -> HitRatiosOut:
    """Every broker's, office's or industry type's hit ratio, each with its counts and
    "not enough history" below the minimum. The score reads the broker's (section 9b)."""
    return shapes.hit_ratios_out(db, user, by, as_of)


# -- assignment rules (DP7) --------------------------------------------------------------


@router.get("/triage/assignment-rules", dependencies=[Depends(no_store)])
def get_assignment_rules(db: DbSession, user: ConfigReader) -> AssignmentRulesOut:
    """The manager's ordered list, in plain words, with what a rule can name."""
    return shapes.assignment_rules_out(db, user)


@router.put("/triage/assignment-rules")
def put_assignment_rules(
    db: DbSession, user: AssignmentManager, body: AssignmentRulesIn
) -> AssignmentRulesOut:
    """Keep the list in the order given. Logged; needs no approval."""
    try:
        assignment.replace(db, user, [assignment.RuleIn(**r.model_dump()) for r in body.rules])
    except assignment.Refused as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    db.commit()
    return shapes.assignment_rules_out(db, user)


# -- the score settings ------------------------------------------------------------------


@router.get("/triage/settings", dependencies=[Depends(no_store)])
def get_settings(db: DbSession, user: ConfigReader) -> SettingsOverviewOut:
    """The current score settings, the version waiting to become current, and earlier ones."""
    return shapes.settings_overview(db, user)


@router.post("/triage/settings", status_code=status.HTTP_201_CREATED)
def start_settings_draft(db: DbSession, user: Editor) -> SettingsOverviewOut:
    """Start a draft from the current settings. It changes no score until approved."""
    try:
        score_settings.create_draft(db, user)
    except score_settings.SettingsRefused as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "; ".join(exc.problems)) from None
    db.commit()
    return shapes.settings_overview(db, user)


@router.put("/triage/settings/{version_id}")
def edit_settings_draft(
    db: DbSession, user: Editor, version_id: uuid.UUID, body: SettingsDraftIn
) -> SettingsOverviewOut:
    """Change a draft's numbers. Submit and approve it through the configuration routes."""
    version = shapes.owned(db, ConfigVersion, version_id, user.organisation_id)
    if version is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such version")
    # The reply that is on its way would overwrite what is saved now.
    busy = assistant.blockers(db, version)
    if busy:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Not now: {'; '.join(busy)}.")
    try:
        score_settings.edit_draft(db, user, version, body.model_dump())
    except score_settings.SettingsRefused as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "; ".join(exc.problems)
        ) from None
    except NotADraft as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    db.commit()
    return shapes.settings_overview(db, user)


# -- the likelihood model (D6) ------------------------------------------------------------


@router.get("/triage/likelihood-models", dependencies=[Depends(no_store)])
def likelihood_models(db: DbSession, user: ConfigReader) -> LikelihoodModelsOut:
    """The approved likelihood model, the version waiting, and earlier ones."""
    return shapes.likelihood_models_out(db, user)


@router.post("/triage/likelihood-models", status_code=status.HTTP_201_CREATED)
async def load_likelihood_model(
    db: DbSession, user: Editor, file: Annotated[UploadFile, File()]
) -> LikelihoodModelsOut:
    """Load a fitted model file as a draft version. It changes no score until it is
    submitted and approved through the configuration routes."""
    raw = await file.read(models.MAX_BYTES + 1)
    try:
        models.load(db, user, raw, file.filename or "model.json")
    except models.ModelRefused as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "; ".join(exc.faults)) from None
    db.commit()
    return shapes.likelihood_models_out(db, user)


# -- replays ---------------------------------------------------------------------------


@router.get("/triage/replays", dependencies=[Depends(no_store)])
def list_replays(db: DbSession, user: ConfigReader) -> ReplaysOut:
    """The latest replays, and the versions that can be replayed."""
    return shapes.replays_out(db, user)


@router.post("/triage/replays", status_code=status.HTTP_201_CREATED)
def run_replay(
    db: DbSession, user: Editor, scheduler: replays.ReplayScheduler, body: ReplayIn
) -> ReplayRunOut:
    """Replay chosen versions over the open book or the closed history. It runs after
    the answer, is never current and changes no score."""
    try:
        run = replays.start(
            db,
            user,
            user.organisation_id,
            {k: str(v) for k, v in body.versions.items()},
            ReplayScope(body.scope),
        )
    except replays.Refused as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    db.commit()  # before the work is scheduled (AGENTS.md)
    scheduler.replay(run.id)
    return shapes.replay_run_out(db, run)


@router.get("/triage/replays/{run_id}", dependencies=[Depends(no_store)])
def get_replay(
    db: DbSession,
    user: ConfigReader,
    run_id: uuid.UUID,
    sort: shapes.ReplaySort = "rank",
    order: Literal["asc", "desc"] = "asc",
    changed: bool = False,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> ReplayPage:
    """A replay's rows: each submission's tier and rank now and replayed."""
    run = shapes.owned(db, ReplayRun, run_id, user.organisation_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such replay")
    return shapes.replay_page(db, run, sort, order, changed, page, page_size)


@router.get("/triage/calibration-memo", dependencies=[Depends(no_store)])
def calibration_memo(db: DbSession, user: ConfigReader) -> CalibrationMemoOut | None:
    """The latest weekly calibration memo, written by code; none before the first."""
    found = memo.latest_memo(db, user.organisation_id)
    if found is None:
        return None
    return CalibrationMemoOut(
        for_week=found.for_week, written_at=found.written_at, sections=found.sections
    )


# -- the triage design assistant ----------------------------------------------------------

Discussant = Annotated[
    User, Depends(require_any(Permission.CONFIG_EDIT, Permission.CONFIG_APPROVE))
]


@router.get("/triage/assistant", dependencies=[Depends(no_store)])
def get_assistant(db: DbSession, user: ConfigReader) -> AssistantOut:
    """The conversation on the assistant's draft, with what each reply proposed and its
    replay over the closed history."""
    return shapes.assistant_out(db, user)


@router.post("/triage/assistant", status_code=status.HTTP_201_CREATED)
def start_assistant(db: DbSession, user: Discussant) -> AssistantOut:
    """Start a conversation on a draft copied from the approved appetite rules."""
    try:
        assistant.start(db, user)
    except assistant.Refused as exc:
        raise conflict(exc) from None
    db.commit()
    return shapes.assistant_out(db, user)


@router.post("/triage/assistant/messages", status_code=status.HTTP_201_CREATED)
async def post_to_assistant(
    db: DbSession,
    user: Discussant,
    scheduler: assistant.AssistantScheduler,
    text: Annotated[str, Form(min_length=1, max_length=8000)],
    files: Annotated[list[UploadFile] | None, File()] = None,
) -> AssistantOut:
    """Write to the assistant, with supporting files; it replies after the answer."""
    version = assistant.current_draft(db, user.organisation_id)
    if version is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Start a conversation first")
    if len(files or []) > assistant.MAX_FILES:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"At most {assistant.MAX_FILES} files with one message",
        )
    read = [(f.filename or "file", await f.read(assistant.MAX_FILE_BYTES + 1)) for f in files or []]
    try:
        message = assistant.post(db, user, version, text, read)
    except assistant.Refused as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    db.commit()  # before the reply is scheduled (AGENTS.md)
    scheduler.reply(version.id, message.id)
    return shapes.assistant_out(db, user)


# -- the profitability table -----------------------------------------------------------------


@router.get("/triage/profitability", dependencies=[Depends(no_store)])
def get_profitability(
    db: DbSession,
    user: ConfigReader,
    q: Annotated[str | None, Query(description="Industry type contains")] = None,
    line: Line | None = None,
    state: Annotated[str | None, Query(max_length=2)] = None,
    tier: Annotated[str | None, Query(max_length=40)] = None,
    sort: shapes.ProfitabilitySort = "line",
    order: Literal["asc", "desc"] = "asc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=500)] = 50,
) -> ProfitabilityPage:
    """The current table, searched, filtered and sorted here, a page at a time."""
    return shapes.profitability_page(db, user, q, line, state, tier, sort, order, page, page_size)


@router.get("/triage/profitability/loads", dependencies=[Depends(no_store)])
def profitability_loads(db: DbSession, user: ConfigReader) -> ProfitabilityHistoryOut:
    """Every load of the table, newest first."""
    return shapes.profitability_loads(db, user)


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
    return shapes.load_out(db, loaded)
