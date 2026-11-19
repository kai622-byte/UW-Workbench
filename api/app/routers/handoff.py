"""The hand-off (`m2e-handoff`): a submission's endorsements and outcomes, adjusting the
endorsements, the hand-off ready for rating, recording outcomes, the endorsement
catalogue and the endorsement rules as a grid for the CUO view.

Loading, deciding, submitting and approving an endorsement rules version go through
`m2b-rules`' routes (`/api/config/versions/...`), with `kind=endorsement_rules`."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.enums import ConfigKind
from app.handoff import endorsements, outcomes, shapes
from app.handoff.schemas import EndorsementGridOut, HandOffIn, HandoffOut, RerunOut
from app.models import User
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


@router.get("/submissions/{submission_id}/handoff")
def get_handoff(db: DbSession, user: Reader, submission_id: uuid.UUID) -> HandoffOut:
    """The endorsements by line, each with the rule that recommended it or the person who
    added it; the hand-off; the outcomes."""
    return shapes.handoff_out(db, get_submission_or_404(db, user, submission_id))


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
    return shapes.handoff_out(db, submission)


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
        handoff=shapes.handoff_out(db, submission),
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
    """Record quoted, bound, lost or withdrawn, with the premium as reported if given."""
    submission = submission_for(db, user, submission_id, actions.RECORD_OUTCOME)
    try:
        actions.record_outcome(
            db,
            submission,
            user,
            kind=body.kind,
            occurred_on=body.occurred_on,
            premium=body.premium,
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
