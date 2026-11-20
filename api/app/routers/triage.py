"""Triage: a submission's score explained, the decisions at triage, re-scoring, the score
settings and the profitability table (contract section 3, `m2c-triage`)."""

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

from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.enums import Line
from app.models import Broker, ConfigVersion, User
from app.routers.common import (
    conflict,
    get_submission_or_404,
    no_store,
    submission_for,
)
from app.routers.submissions import submission_detail
from app.rules.versions import NotADraft
from app.schemas import HitRatioOut, SubmissionDetail
from app.triage import profitability, run, shapes
from app.triage import settings as score_settings
from app.triage.schemas import (
    EnterValueIn,
    IndustryTypesOut,
    NoteIn,
    ProfitabilityHistoryOut,
    ProfitabilityLoadOut,
    ProfitabilityPage,
    ReasonIn,
    RescoreAllOut,
    SettingsDraftIn,
    SettingsOverviewOut,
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


# -- a submission's triage ---------------------------------------------------------------


@router.get("/submissions/{submission_id}/triage")
def get_triage(db: DbSession, user: Reader, submission_id: uuid.UUID) -> TriageOut:
    """The score with everything behind it: each line's tier and rules, the profitability
    rows, the broker's record, what is missing, and how the score is worked out."""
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


@router.post("/submissions/{submission_id}/values")
def enter_value(
    db: DbSession, user: Reviewer, submission_id: uuid.UUID, body: EnterValueIn
) -> TriageOut:
    """Give a missing value (a SIC code, a line's governing state); triage runs again
    under the versions the submission was triaged under."""
    submission = submission_for(db, user, submission_id, actions.ENTER_VALUE)
    try:
        actions.enter_value(db, submission, user, body.path, body.value)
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
