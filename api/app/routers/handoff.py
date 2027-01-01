"""The hand-off: a submission's endorsements and outcomes, adjusting the
endorsements, the hand-off ready for rating, recording outcomes, the endorsement
catalogue and the endorsement rules as a grid for the CUO view.

Loading, deciding, submitting and approving an endorsement rules version go through
the configuration routes (`/api/config/versions/...`), with `kind=endorsement_rules`."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import func, select

from app import clock
from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.enums import ConfigKind
from app.handoff import endorsements, imports, outcomes, shapes
from app.handoff.schemas import (
    DismissIn,
    EndorsementGridOut,
    HandOffIn,
    HandoffOut,
    ImportLoadedOut,
    OutcomeImportOut,
    OutcomeImportsOut,
    RerunOut,
    SettleIn,
)
from app.models import OutcomeImport, Submission, User
from app.routers.common import get_submission_or_404, submission_for
from app.routers.submissions import submission_detail
from app.rules.loader import current_version
from app.schemas import EndorsementChangeIn, EndorsementOut, OutcomeIn, SubmissionDetail
from app.workflow import handoff as actions

router = APIRouter(tags=["handoff"])

Reader = Annotated[User, Depends(require(Permission.SUBMISSION_READ))]
Decider = Annotated[User, Depends(require(Permission.HANDOFF_DECIDE))]
Recorder = Annotated[User, Depends(require(Permission.OUTCOME_RECORD))]
ConfigReader = Annotated[User, Depends(require(Permission.CONFIG_READ))]
Importer = Annotated[User, Depends(require(Permission.OUTCOME_IMPORT))]
# How many unreadable rows a refusal names; the rest are counted.
SHOWN_ERRORS = 20


@router.get("/submissions/{submission_id}/handoff")
def get_handoff(db: DbSession, user: Reader, submission_id: uuid.UUID) -> HandoffOut:
    """The endorsements by line, each with the rule that recommended it or the person who
    added it; the hand-off; the outcomes."""
    return shapes.handoff_out(db, get_submission_or_404(db, user, submission_id), user)


@router.post("/submissions/{submission_id}/endorsements")
def adjust_endorsements(
    db: DbSession, user: Decider, submission_id: uuid.UUID, body: EndorsementChangeIn
) -> HandoffOut:
    """Add or remove an endorsement on a requested line, with a reason."""
    submission = submission_for(db, user, submission_id, actions.ADJUST_ENDORSEMENTS)
    try:
        actions.adjust_endorsements(
            db,
            submission,
            user,
            line=body.line,
            code=body.endorsement_code,
            selected=body.selected,
            reason=body.reason,
        )
    except endorsements.Refused as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    db.flush()
    return shapes.handoff_out(db, submission, user)


@router.post("/submissions/{submission_id}/endorsements/run-again")
def run_again(db: DbSession, user: Decider, submission_id: uuid.UUID) -> RerunOut:
    """Run the current endorsement rules again, keeping every change a person made, and
    say what differs."""
    submission = submission_for(db, user, submission_id, actions.ADJUST_ENDORSEMENTS)
    try:
        rerun = endorsements.run_again(db, submission, user)
    except endorsements.Refused as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    db.flush()
    return RerunOut(
        version_number=rerun.version_number,
        newly_recommended=shapes.words(rerun.newly_recommended),
        no_longer_recommended=shapes.words(rerun.no_longer_recommended),
        kept=shapes.words(rerun.kept),
        handoff=shapes.handoff_out(db, submission, user),
    )


@router.post("/submissions/{submission_id}/hand-off")
def hand_off(
    db: DbSession, user: Decider, submission_id: uuid.UUID, body: HandOffIn
) -> SubmissionDetail:
    """Hand the submission off as ready for rating, with its endorsement set."""
    submission = submission_for(db, user, submission_id, actions.HAND_OFF)
    try:
        actions.hand_off(db, submission, user, body.note)
    except endorsements.Refused as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    db.flush()
    return submission_detail(db, user, submission)


@router.post("/submissions/{submission_id}/outcomes")
def record_outcome(
    db: DbSession, user: Recorder, submission_id: uuid.UUID, body: OutcomeIn
) -> SubmissionDetail:
    """Record indicated, quoted, bound, lost or withdrawn, with the premium as reported
    (for an indication, the figure typed from the rating system) and a premium for each
    line if given."""
    submission = submission_for(db, user, submission_id, actions.RECORD_OUTCOME)
    try:
        actions.record_outcome(
            db,
            submission,
            user,
            kind=body.kind,
            occurred_on=body.occurred_on,
            occurred_at=body.occurred_at,
            premium=body.premium,
            line_premiums=body.line_premiums,
            note=body.note,
        )
    except outcomes.Refused as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    db.flush()
    return submission_detail(db, user, submission)


@router.get("/handoff/endorsements")
def endorsement_catalogue(db: DbSession, user: Reader) -> list[EndorsementOut]:
    """The endorsement catalogue, by code; with its title once one has been loaded."""
    return [
        EndorsementOut.model_validate(e)
        for e in shapes.endorsement_catalogue(db, user.organisation_id)
    ]


@router.get("/handoff/endorsement-rules")
def endorsement_grid(
    db: DbSession, user: ConfigReader, version_id: Annotated[uuid.UUID | None, Query()] = None
) -> EndorsementGridOut:
    """An endorsement rules version (the current one unless named) as a grid of industry
    type by line, each cell the endorsements recommended there."""
    org = user.organisation_id
    if version_id is not None:
        version = shapes.endorsement_rules_version(db, org, version_id)
        if version is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "No such version")
    else:
        version = current_version(db, org, ConfigKind.ENDORSEMENT_RULES)
    return shapes.endorsement_grid(db, org, version)


# -- the outcome import (DP8) ---------------------------------------------------------------


@router.get("/outcome-imports")
def list_imports(db: DbSession, user: Importer) -> OutcomeImportsOut:
    """Every outcome import, newest first, each with its rows that waited for a person."""
    return shapes.imports_out(db, user.organisation_id)


@router.post("/outcome-imports", status_code=status.HTTP_201_CREATED)
def load_import(
    db: DbSession, user: Importer, file: Annotated[UploadFile, File()]
) -> ImportLoadedOut:
    """Load an outcome file in the published layout. A file with a row that cannot be read
    changes nothing; the same file twice lands nothing twice. A plain function, so the
    landing (one row at a time) runs in the threadpool and never holds the event loop."""
    raw = file.file.read(imports.MAX_BYTES + 1)
    try:
        result = imports.load(
            db,
            user.organisation_id,
            user,
            file.filename or "outcomes.csv",
            raw,
            clock.today(db, user.organisation_id),
        )
    except imports.Refused as exc:
        detail = str(exc)
        if exc.errors:
            shown = "; ".join(f"line {e['line']}: {e['error']}" for e in exc.errors[:SHOWN_ERRORS])
            more = len(exc.errors) - SHOWN_ERRORS
            detail += f". {shown}" + (f"; and {more} more" if more > 0 else "")
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail) from None
    db.flush()
    return ImportLoadedOut(
        outcome_import=shapes.import_out(db, result.outcome_import),
        already_loaded=result.already_loaded,
        landed=result.landed,
        held=result.held,
        replaced=result.replaced,
    )


def _import_or_404(db: DbSession, user: User, import_id: uuid.UUID) -> OutcomeImport:
    """The import, locked so two people settling rows at once do not lose one."""
    found = imports.import_of(db, user.organisation_id, import_id)
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Outcome import not found")
    db.execute(select(OutcomeImport.id).where(OutcomeImport.id == found.id).with_for_update())
    db.refresh(found)
    return found


@router.get("/outcome-imports/{import_id}")
def get_import(
    db: DbSession,
    user: Importer,
    import_id: uuid.UUID,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> OutcomeImportOut:
    """One import, with the page of waiting rows from `offset`."""
    found = imports.import_of(db, user.organisation_id, import_id)
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Outcome import not found")
    return shapes.import_out(db, found, offset)


@router.post("/outcome-imports/{import_id}/rows/{line}/settle")
def settle_row(
    db: DbSession, user: Importer, import_id: uuid.UUID, line: int, body: SettleIn
) -> OutcomeImportOut:
    """Say which submission a waiting row is, by its reference; the row lands there
    through the same function a person's outcome uses."""
    found = _import_or_404(db, user, import_id)
    submission = db.scalar(
        select(Submission).where(
            Submission.organisation_id == user.organisation_id,
            func.upper(Submission.reference) == body.reference.strip().upper(),
        )
    )
    if submission is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No submission has that reference")
    try:
        imports.settle(db, found, line, submission, user, clock.today(db, user.organisation_id))
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except imports.Refused as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    db.flush()
    return shapes.import_out(db, found)


@router.post("/outcome-imports/{import_id}/rows/{line}/dismiss")
def dismiss_row(
    db: DbSession, user: Importer, import_id: uuid.UUID, line: int, body: DismissIn
) -> OutcomeImportOut:
    """Set a waiting row aside, with a reason; it lands nowhere."""
    found = _import_or_404(db, user, import_id)
    try:
        imports.dismiss(db, found, line, body.reason, user)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except imports.Refused as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    db.flush()
    return shapes.import_out(db, found)
