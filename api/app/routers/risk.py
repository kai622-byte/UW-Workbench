"""Risk analysis (contract section 3, `m2d-risk`): the loss runs and their claims, the
findings and what is missing, waiting on the broker, and outside data."""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status

from app import llm
from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.enums import ClassTableSource, Line, OutsideSource, Stage
from app.guide import spotting
from app.models import ClassTable, User
from app.outside import web
from app.risk import (
    ask,
    class_tables,
    developed,
    drafts,
    exposure,
    factors,
    named_insureds,
    outside,
    shapes,
    waiting,
)
from app.risk import claims as claim_actions
from app.risk import summary as summaries
from app.risk.schemas import (
    AskOut,
    ClaimIn,
    ClassTableDetailOut,
    ClassTablesOut,
    DevelopedOut,
    DraftIn,
    DraftsOut,
    ExcludeIn,
    ExposureViewOut,
    FactorsOut,
    FindingsOut,
    HideIn,
    LossesOut,
    NamedInsuredsOut,
    SummaryViewOut,
    WaitingClearIn,
    WaitingOnIn,
    WaitingViewOut,
    WorkplaceSafetyOut,
)
from app.routers.common import conflict, get_submission_or_404, no_store, submission_for
from app.routers.submissions import submission_detail
from app.schemas import SubmissionDetail
from app.workflow import risk as actions

router = APIRouter(tags=["risk"])

Reader = Annotated[User, Depends(require(Permission.SUBMISSION_READ))]
Noter = Annotated[User, Depends(require(Permission.SUBMISSION_NOTE))]
Reviewer = Annotated[User, Depends(require(Permission.FACT_REVIEW))]
Requester = Annotated[User, Depends(require(Permission.OUTSIDE_DATA_REQUEST))]
Writer = Annotated[User, Depends(require(Permission.SUMMARY_WRITE))]
ConfigReader = Annotated[User, Depends(require(Permission.CONFIG_READ))]
ConfigEditor = Annotated[User, Depends(require(Permission.CONFIG_EDIT))]
FactorLoader = Annotated[User, Depends(require(Permission.FACTORS_LOAD))]

MAX_FILE_BYTES = 10 * 1024 * 1024

SUBMISSION = "/submissions/{submission_id}"
ClaimSort = Literal[
    "claim_number", "line", "date_of_loss", "status", "paid", "reserved", "incurred",
    "source", "description",
]  # fmt: skip


# -- loss runs ---------------------------------------------------------------------------


@router.get(f"{SUBMISSION}/losses")
def losses(
    db: DbSession,
    user: Reader,
    submission_id: uuid.UUID,
    q: str | None = None,
    sort: ClaimSort = "date_of_loss",
    order: Literal["asc", "desc"] = "desc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=500)] = 50,
) -> LossesOut:
    """The loss grid by line and policy year, and one page of the claims with their
    sources."""
    submission = get_submission_or_404(db, user, submission_id)
    return shapes.losses_out(db, submission, q, sort, order, page, page_size)


@router.get(f"{SUBMISSION}/losses/developed")
def losses_developed(
    db: DbSession,
    user: Reader,
    submission_id: uuid.UUID,
    measures: Annotated[str, Query(description="line:measure, comma separated")] = "",
) -> DevelopedOut:
    """The second view of the loss runs: each year's incurred developed and trended with the
    current factor load, against the year's exposure where the periods agree. Never a
    premium."""
    submission = get_submission_or_404(db, user, submission_id)
    chosen = dict(part.split(":", 1) for part in measures.split(",") if part.count(":") == 1)
    return developed.view(db, submission, chosen)


@router.post(f"{SUBMISSION}/claims/{{loss_id}}/exclude")
def exclude_claim(
    db: DbSession, user: Reviewer, submission_id: uuid.UUID, loss_id: uuid.UUID, body: ExcludeIn
) -> LossesOut:
    """Exclude a claim from the loss history, or include it again, with a reason."""
    submission = submission_for(db, user, submission_id, actions.EXCLUDE_CLAIM)
    claim = claim_actions.claim_of(db, submission, loss_id)
    if claim is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Claim not found")
    try:
        claim_actions.set_excluded(db, submission, claim, user, body.excluded, body.reason)
    except claim_actions.Refused as exc:
        raise conflict(exc) from None
    db.flush()
    summaries.mark_if_changed(db, submission)
    return shapes.losses_out(db, submission)


@router.post(f"{SUBMISSION}/claims")
def add_claim(db: DbSession, user: Reviewer, submission_id: uuid.UUID, body: ClaimIn) -> LossesOut:
    """Add a claim by hand. Each value is a fact naming the person."""
    submission = submission_for(db, user, submission_id, actions.ADD_CLAIM)
    values = body.model_dump(exclude_none=True)
    try:
        claim_actions.add_claim(db, submission, user, values)
    except claim_actions.Refused as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    db.flush()
    db.expire(submission, ["losses"])
    summaries.mark_if_changed(db, submission)
    return shapes.losses_out(db, submission)


# -- findings ----------------------------------------------------------------------------


@router.get(f"{SUBMISSION}/findings")
def findings(db: DbSession, user: Reader, submission_id: uuid.UUID) -> FindingsOut:
    """What the appetite rules found, the notes that need a person, what is missing and
    which documents have not arrived."""
    submission = get_submission_or_404(db, user, submission_id)
    return shapes.findings_out(db, submission)


# -- waiting on, the prepared ask and drafts (m5d-risk) -------------------------------------


@router.get(f"{SUBMISSION}/waiting-on")
def waiting_on(db: DbSession, user: Reader, submission_id: uuid.UUID) -> WaitingViewOut:
    """Who the file waits on, for what and by when."""
    submission = get_submission_or_404(db, user, submission_id)
    return shapes.waiting_out(db, submission)


@router.post(f"{SUBMISSION}/waiting-on")
def set_waiting_on(
    db: DbSession, user: Noter, submission_id: uuid.UUID, body: WaitingOnIn
) -> SubmissionDetail:
    """Say who the file waits on, for what and by when; an open wait is replaced."""
    submission = submission_for(db, user, submission_id, actions.SET_WAITING_ON)
    try:
        waiting.set_waiting_on(db, submission, user, body.party, body.thing, body.due_on)
    except waiting.Refused as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    db.flush()
    return submission_detail(db, user, submission)


@router.post(f"{SUBMISSION}/waiting-on/clear")
def clear_waiting_on(
    db: DbSession, user: Noter, submission_id: uuid.UUID, body: WaitingClearIn
) -> SubmissionDetail:
    """The file no longer waits."""
    submission = submission_for(db, user, submission_id, actions.SET_WAITING_ON)
    try:
        waiting.clear(db, submission, user, body.note)
    except waiting.Refused as exc:
        raise conflict(exc) from None
    db.flush()
    return submission_detail(db, user, submission)


@router.get(f"{SUBMISSION}/ask")
def prepared_ask(db: DbSession, user: Reader, submission_id: uuid.UUID) -> AskOut:
    """What is missing now, and what was asked of the broker, each ticked off when it came
    (by the fact listener, `app.risk.ask.on_facts`). Reading changes nothing."""
    submission = get_submission_or_404(db, user, submission_id)
    return shapes.ask_out(db, submission)


@router.post(f"{SUBMISSION}/ask/{{item_id}}/received")
def ask_item_received(
    db: DbSession, user: Noter, submission_id: uuid.UUID, item_id: uuid.UUID
) -> AskOut:
    """Tick an item off by hand: it arrived some other way."""
    submission = submission_for(db, user, submission_id, actions.COPY_DRAFT)
    item = next((i for i in ask.open_items(db, submission) if i.id == item_id), None)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Open ask item not found")
    ask.mark_received(db, submission, item, user)
    db.flush()
    return shapes.ask_out(db, submission)


@router.get(f"{SUBMISSION}/drafts")
def get_drafts(db: DbSession, user: Reader, submission_id: uuid.UUID) -> DraftsOut:
    """The drafts written for the broker, newest first. Nothing here is ever sent."""
    submission = get_submission_or_404(db, user, submission_id)
    return shapes.drafts_out(db, submission, user)


@router.post(f"{SUBMISSION}/drafts", status_code=status.HTTP_201_CREATED)
def write_draft(db: DbSession, user: Noter, submission_id: uuid.UUID, body: DraftIn) -> DraftsOut:
    """Write a draft from a template, from what is missing (writing the ask items it names)
    or, for a decline, the reason given. A follow-up may be worded by a model."""
    submission = submission_for(db, user, submission_id, actions.COPY_DRAFT)
    try:
        drafts.write(
            db,
            submission,
            body.template,
            user,
            reason=body.reason,
            worded_by_model=body.worded_by_model,
            figure=body.figure,
        )
    except drafts.Refused as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except llm.ModelUnavailable as exc:
        raise conflict(exc) from None
    except llm.ModelError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from None
    db.flush()
    return shapes.drafts_out(db, submission, user)


@router.post(f"{SUBMISSION}/drafts/{{draft_id}}/copy")
def copy_draft(
    db: DbSession, user: Noter, submission_id: uuid.UUID, draft_id: uuid.UUID
) -> DraftsOut:
    """Mark the draft copied, to paste into the person's own mail. Nothing is sent."""
    submission = submission_for(db, user, submission_id, actions.COPY_DRAFT)
    draft = drafts.draft_of(db, submission, draft_id)
    if draft is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Draft not found")
    drafts.copy(db, submission, draft, user)
    db.flush()
    return shapes.drafts_out(db, submission, user)


# -- outside data ------------------------------------------------------------------------


@router.get(f"{SUBMISSION}/outside/workplace-safety")
def workplace_safety(db: DbSession, user: Reader, submission_id: uuid.UUID) -> WorkplaceSafetyOut:
    """The latest workplace safety answer for the insured, with its findings."""
    submission = get_submission_or_404(db, user, submission_id)
    return shapes.workplace_safety_out(db, user, submission)


@router.post(f"{SUBMISSION}/outside/workplace-safety")
def request_workplace_safety(
    db: DbSession, user: Requester, submission_id: uuid.UUID
) -> WorkplaceSafetyOut:
    """Ask the workplace safety source about the insured, or ask again."""
    submission = submission_for(db, user, submission_id, actions.REQUEST_OUTSIDE_DATA)
    try:
        outside.request(db, submission, user, OutsideSource.WORKPLACE_SAFETY)
    except outside.Refused as exc:
        raise conflict(exc) from None
    db.flush()
    summaries.mark_if_changed(db, submission)
    return shapes.workplace_safety_out(db, user, submission)


@router.post(f"{SUBMISSION}/outside/findings/{{finding_id}}/hide")
def hide_finding(
    db: DbSession, user: Requester, submission_id: uuid.UUID, finding_id: uuid.UUID, body: HideIn
) -> WorkplaceSafetyOut:
    """Hide a finding that is not about this insured, or show it again, with a reason."""
    submission = submission_for(db, user, submission_id, actions.HIDE_FINDING)
    finding = outside.finding_of(db, submission, finding_id)
    if finding is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Finding not found")
    if submission.stage == Stage.TRIAGED and not web.is_web_finding(db, finding):
        # Depth contract 17, section 3: while triaged, only a web finding is hidden.
        raise HTTPException(
            status.HTTP_409_CONFLICT, "While the submission is triaged only a web finding is hidden"
        )
    try:
        outside.set_hidden(db, submission, finding, user, body.hidden, body.reason)
    except outside.Refused as exc:
        raise conflict(exc) from None
    db.flush()
    if body.hidden:
        # A flag that rested on it stops counting and the score follows, by code alone
        # (the owner, 24 November 2026). Shown again, it counts after the next reading.
        spotting.drop_unshown(db, submission, user)
    summaries.mark_if_changed(db, submission)
    return shapes.workplace_safety_out(db, user, submission)


# -- the summary -------------------------------------------------------------------------


@router.get(f"{SUBMISSION}/summary")
def summary(db: DbSession, user: Reader, submission_id: uuid.UUID) -> SummaryViewOut:
    """The current summary written by a model, with what each sentence cites."""
    submission = get_submission_or_404(db, user, submission_id)
    # A source it cites may have changed in a way no fact records (a re-score): look.
    summaries.mark_if_changed(db, submission)
    return shapes.summary_out(db, user, submission)


@router.post(f"{SUBMISSION}/summary")
def write_summary(db: DbSession, user: Writer, submission_id: uuid.UUID) -> SummaryViewOut:
    """Have the summary written again from the submission as it stands."""
    submission = submission_for(db, user, submission_id, actions.WRITE_SUMMARY)
    try:
        summaries.write(db, submission, user)
    except llm.ModelUnavailable as exc:
        raise conflict(exc) from None
    except (llm.ModelError, summaries.NothingKept) as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from None
    db.flush()
    return shapes.summary_out(db, user, submission)


# -- exposure and named insureds (m5d-risk) ----------------------------------------------


@router.get(f"{SUBMISSION}/exposure")
def exposure_view(db: DbSession, user: Reader, submission_id: uuid.UUID) -> ExposureViewOut:
    """Each line's measures with their totals and parts, the worked-out figures, the
    excess tower, the vehicles' ages, and the catastrophe and crime grades with the
    insured value at each. Unlike measures are never added."""
    submission = get_submission_or_404(db, user, submission_id)
    return exposure.view(db, submission)


@router.get(f"{SUBMISSION}/named-insureds")
def named_insureds_view(db: DbSession, user: Reader, submission_id: uuid.UUID) -> NamedInsuredsOut:
    """Every organisation under the first named insured, with how it is related and where
    that was read."""
    submission = get_submission_or_404(db, user, submission_id)
    return named_insureds.view(db, submission)


# -- class tables ----------------------------------------------------------------------------


async def _read(file: UploadFile) -> bytes:
    content = await file.read(MAX_FILE_BYTES + 1)
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "The file is larger than 10 MB")
    return content


def _refused(problems: list[str]) -> HTTPException:
    return HTTPException(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "\n".join([f"The file was not loaded. {len(problems)} problems:", *problems]),
    )


@router.get("/risk/class-tables", dependencies=[Depends(no_store)])
def get_class_tables(db: DbSession, user: ConfigReader) -> ClassTablesOut:
    """Every load of a class table, the current ones first."""
    return shapes.class_tables_out(db, user)


@router.get("/risk/class-tables/{table_id}", dependencies=[Depends(no_store)])
def get_class_table(db: DbSession, user: ConfigReader, table_id: uuid.UUID) -> ClassTableDetailOut:
    """One load of a class table with its rows."""
    table = db.get(ClassTable, table_id)
    if table is None or table.organisation_id != user.organisation_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Class table not found")
    return shapes.class_table_detail_out(db, table)


@router.post("/risk/class-tables", status_code=status.HTTP_201_CREATED)
async def load_class_table(
    db: DbSession,
    user: ConfigEditor,
    file: Annotated[UploadFile, File()],
    line: Annotated[Line, Form()],
    name: Annotated[str, Form()],
    states: Annotated[str, Form()] = "",
    source: Annotated[ClassTableSource, Form()] = ClassTableSource.OWN,
) -> ClassTableDetailOut:
    """Load a class table for a line, for the states named (none: every state with no
    table of its own). It replaces the current table of the line for those states, and is
    logged. Every bad row is named, and then nothing is loaded."""
    content = await _read(file)
    try:
        table = class_tables.load(
            db,
            user.organisation_id,
            content,
            file.filename or "classes.csv",
            line=line,
            name=name,
            states=states.replace(";", ",").split(","),
            source=source,
            user=user,
        )
    except class_tables.LoadRefused as exc:
        raise _refused(exc.problems) from None
    db.flush()
    return shapes.class_table_detail_out(db, table)


# -- the factor table ------------------------------------------------------------------------


@router.get("/risk/factors", dependencies=[Depends(no_store)])
def get_factors(db: DbSession, user: Reader) -> FactorsOut:
    """The current factor load with its rows, and every earlier load."""
    return shapes.factors_out(db, user)


@router.post("/risk/factors", status_code=status.HTTP_201_CREATED)
async def load_factors(
    db: DbSession,
    user: FactorLoader,
    file: Annotated[UploadFile, File()],
    note: Annotated[str, Form()] = "",
) -> FactorsOut:
    """Load a factor table (the pricing actuary alone). It becomes the current load, takes
    the next number and is logged; it moves no score and never feeds a premium."""
    content = await _read(file)
    try:
        factors.load(
            db,
            user.organisation_id,
            content,
            file.filename or "factors.csv",
            note=note,
            synthetic=False,
            user=user,
        )
    except factors.LoadRefused as exc:
        raise _refused(exc.problems) from None
    db.flush()
    return shapes.factors_out(db, user)
