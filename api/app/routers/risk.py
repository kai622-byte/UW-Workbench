"""Risk analysis (contract section 3, `m2d-risk`): the loss runs and their claims, the
findings and what is missing, waiting on the broker, and outside data."""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status

from app import llm
from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.enums import ClassTableSource, Line, OutsideSource
from app.models import ClassTable, User
from app.risk import claims as claim_actions
from app.risk import class_tables, exposure, factors, named_insureds, outside, shapes, waiting
from app.risk import summary as summaries
from app.risk.schemas import (
    ClaimIn,
    ClassTableDetailOut,
    ClassTablesOut,
    ExcludeIn,
    ExposureViewOut,
    FactorsOut,
    FindingsOut,
    HideIn,
    LossesOut,
    NamedInsuredsOut,
    RepliedIn,
    SummaryViewOut,
    WaitingIn,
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


# -- waiting on the broker ---------------------------------------------------------------


@router.post(f"{SUBMISSION}/waiting")
def mark_waiting(
    db: DbSession, user: Noter, submission_id: uuid.UUID, body: WaitingIn
) -> SubmissionDetail:
    """Mark the submission as waiting on the broker, saying what was asked for."""
    submission = submission_for(db, user, submission_id, actions.MARK_WAITING)
    try:
        waiting.mark_waiting(db, submission, user, body.reason)
    except waiting.Refused as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    db.flush()
    return submission_detail(db, user, submission)


@router.post(f"{SUBMISSION}/replied")
def mark_replied(
    db: DbSession, user: Noter, submission_id: uuid.UUID, body: RepliedIn
) -> SubmissionDetail:
    """The broker replied: the submission is no longer waiting."""
    submission = submission_for(db, user, submission_id, actions.MARK_REPLIED)
    try:
        waiting.mark_replied(db, submission, user, body.note)
    except waiting.Refused as exc:
        raise conflict(exc) from None
    db.flush()
    return submission_detail(db, user, submission)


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
    try:
        outside.set_hidden(db, submission, finding, user, body.hidden, body.reason)
    except outside.Refused as exc:
        raise conflict(exc) from None
    db.flush()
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
