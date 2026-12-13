"""Clearance: the queue of flags, a submission's flags and earlier submissions, resolving
a flag, and the renewal mark with the earlier values beside the new ones; the depth
lane's broker of record letters, escalation and revocation, sanctions matches, and the
clearance settings."""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select

from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.clearance import queries, shapes
from app.clearance import settings as clearance_settings
from app.clearance.schemas import (
    ClearanceOut,
    ClearancePage,
    ClearanceSettingsIn,
    ClearanceSettingsOut,
    ClearanceSort,
    ClearanceTab,
    LetterIn,
    ReasonIn,
    RenewalIn,
    RenewalOut,
    RescissionIn,
    SanctionsDecisionIn,
)
from app.models import (
    Broker,
    BrokerOfRecordLetter,
    ClearanceFinding,
    Document,
    OutsideDataResult,
    OutsideFinding,
    Submission,
    User,
)
from app.routers.common import check_allowed, get_submission_or_404, submission_for
from app.routers.submissions import submission_detail
from app.schemas import ClearanceResolutionIn, SubmissionDetail
from app.workflow import clearance as clearance_actions

router = APIRouter(tags=["clearance"])

Reader = Annotated[User, Depends(require(Permission.SUBMISSION_READ))]
Resolver = Annotated[User, Depends(require(Permission.CLEARANCE_RESOLVE))]
Revoker = Annotated[User, Depends(require(Permission.CLEARANCE_REVOKE))]
ConfigReader = Annotated[User, Depends(require(Permission.CONFIG_READ))]
ConfigEditor = Annotated[User, Depends(require(Permission.CONFIG_EDIT))]


def _refused(exc: Exception) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc))


def _locked(db: DbSession, user: User, submission_id: uuid.UUID) -> Submission:
    submission = get_submission_or_404(db, user, submission_id)
    queries.lock(db, user, {submission.id})
    db.refresh(submission)
    return submission


def _document(db: DbSession, submission: Submission, document_id: uuid.UUID) -> Document:
    found = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.organisation_id == submission.organisation_id,
            Document.submission_id == submission.id,
        )
    )
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found on this file")
    return found


def _organisation_document(
    db: DbSession, submission: Submission, document_id: uuid.UUID
) -> Document:
    """A document in the organisation; whether it is on a file of this insured is the
    letter code's to say."""
    found = db.scalar(
        select(Document).where(
            Document.id == document_id, Document.organisation_id == submission.organisation_id
        )
    )
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    return found


def _letter(db: DbSession, submission: Submission, letter_id: uuid.UUID) -> BrokerOfRecordLetter:
    found = db.scalar(
        select(BrokerOfRecordLetter)
        .where(
            BrokerOfRecordLetter.id == letter_id,
            BrokerOfRecordLetter.organisation_id == submission.organisation_id,
            BrokerOfRecordLetter.submission_id == submission.id,
        )
        .with_for_update()
    )
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Letter not found on this file")
    return found


@router.get("/clearance")
def clearance_queue(
    db: DbSession,
    user: Reader,
    tab: ClearanceTab = "waiting",
    q: Annotated[str | None, Query(description="Insured name or reference contains")] = None,
    sort: ClearanceSort = "waiting",
    order: Literal["asc", "desc"] = "desc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> ClearancePage:
    """Flags waiting on a person, flags resolved, and submissions cleared today, each
    beside the submission it clashes with. "waiting" sorts the longest-waiting first."""
    return shapes.queue(db, user, tab, q, sort, order, page, page_size)


@router.get("/clearance/settings")
def get_settings(db: DbSession, user: ConfigReader) -> ClearanceSettingsOut:
    """The numbers of clearance (whole-path 10.3, B5)."""
    return shapes.settings_out(db, user)


@router.put("/clearance/settings")
def put_settings(
    db: DbSession, user: ConfigEditor, body: ClearanceSettingsIn
) -> ClearanceSettingsOut:
    """Change the numbers of clearance; logged, without approval (A-P7)."""
    try:
        clearance_settings.change(db, user, body.model_dump(exclude_none=True))
    except clearance_settings.Refused as exc:
        raise _refused(exc) from exc
    db.flush()
    return shapes.settings_out(db, user)


@router.get("/submissions/{submission_id}/clearance")
def get_clearance(db: DbSession, user: Reader, submission_id: uuid.UUID) -> ClearanceOut:
    """The submission's flags, how each was resolved, and the same insured's earlier
    submissions from the last three years."""
    return shapes.clearance(db, user, get_submission_or_404(db, user, submission_id))


@router.post("/submissions/{submission_id}/clearance/{finding_id}/resolve")
def resolve(
    db: DbSession,
    user: Resolver,
    submission_id: uuid.UUID,
    finding_id: uuid.UUID,
    body: ClearanceResolutionIn,
) -> SubmissionDetail:
    """Resolve one flag, with a reason. The answer is the submission as it now stands."""
    submission = get_submission_or_404(db, user, submission_id)
    finding = db.scalar(
        select(ClearanceFinding).where(
            ClearanceFinding.id == finding_id,
            ClearanceFinding.submission_id == submission.id,
            ClearanceFinding.organisation_id == user.organisation_id,
        )
    )
    if finding is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Flag not found")
    # Both submissions are locked, in a fixed order, before anything is checked: two
    # people resolving the same clash at once are taken one after the other.
    queries.lock(db, user, {submission.id, finding.other_submission_id})
    db.refresh(submission)
    db.refresh(finding, with_for_update=True)
    check_allowed(submission, user, clearance_actions.RESOLVE)
    try:
        clearance_actions.resolve_clearance(
            db, submission, finding, body.resolution, body.reason, user
        )
    except clearance_actions.Refused as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    db.flush()
    db.refresh(submission)
    return submission_detail(db, user, submission)


@router.get("/submissions/{submission_id}/renewal")
def get_renewal(db: DbSession, user: Reader, submission_id: uuid.UUID) -> RenewalOut:
    """Whether it is a renewal, and if so each earlier value beside the new one."""
    return shapes.renewal_out(db, get_submission_or_404(db, user, submission_id))


@router.put("/submissions/{submission_id}/renewal")
def put_renewal(
    db: DbSession, user: Resolver, submission_id: uuid.UUID, body: RenewalIn
) -> SubmissionDetail:
    """Set or clear the renewal mark."""
    submission = get_submission_or_404(db, user, submission_id)
    queries.lock(db, user, {submission.id})
    db.refresh(submission)
    check_allowed(submission, user, clearance_actions.SET_RENEWAL)
    renewal_of = None
    if body.renewal_of_submission_id is not None:
        renewal_of = db.scalar(
            select(Submission).where(
                Submission.id == body.renewal_of_submission_id,
                Submission.organisation_id == user.organisation_id,
            )
        )
        if renewal_of is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Earlier submission not found")
    try:
        clearance_actions.set_renewal(
            db, submission, body.is_renewal, renewal_of, body.reason, user
        )
    except clearance_actions.Refused as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    db.flush()
    return submission_detail(db, user, submission)


@router.post("/submissions/{submission_id}/clearance/clear-without-minimum")
def clear_without_minimum(
    db: DbSession, user: Resolver, submission_id: uuid.UUID, body: ReasonIn
) -> SubmissionDetail:
    """Clear a submission that lacks the minimum (contract amendment 1, A-P3), with a reason."""
    submission = get_submission_or_404(db, user, submission_id)
    queries.lock(db, user, {submission.id})
    db.refresh(submission)
    check_allowed(submission, user, clearance_actions.CLEAR_WITHOUT_MINIMUM)
    try:
        clearance_actions.clear_without_minimum(db, submission, body.reason, user)
    except clearance_actions.Refused as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    db.flush()
    return submission_detail(db, user, submission)


# -- broker of record letters (whole-path 10.3, B1) ----------------------------------------


@router.post("/submissions/{submission_id}/clearance/letters")
def record_letter(
    db: DbSession, user: Resolver, submission_id: uuid.UUID, body: LetterIn
) -> SubmissionDetail:
    """Record a broker of record letter from a document on the file, as the person
    confirms it: on letterhead, signed, by whom. One missing either is recorded rejected."""
    submission = _locked(db, user, submission_id)
    check_allowed(submission, user, clearance_actions.RECORD_LETTER)
    from_broker = None
    if body.from_broker_id is not None:
        from_broker = db.scalar(
            select(Broker).where(
                Broker.id == body.from_broker_id, Broker.organisation_id == user.organisation_id
            )
        )
        if from_broker is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Broker not found")
    try:
        clearance_actions.record_letter(
            db, submission, user, document=_document(db, submission, body.document_id),
            on_letterhead=body.on_letterhead, signed=body.signed, signed_by=body.signed_by,
            signer_title=body.signer_title, letter_date=body.letter_date,
            received_on=body.received_on, lines=[x.value for x in body.lines],
            from_broker=from_broker,
        )  # fmt: skip
    except clearance_actions.Refused as exc:
        raise _refused(exc) from exc
    db.flush()
    return submission_detail(db, user, submission)


@router.post("/submissions/{submission_id}/clearance/letters/{letter_id}/reject")
def reject_letter(
    db: DbSession, user: Resolver, submission_id: uuid.UUID, letter_id: uuid.UUID, body: ReasonIn
) -> SubmissionDetail:
    """Reject a pending letter, with the reason."""
    submission = _locked(db, user, submission_id)
    check_allowed(submission, user, clearance_actions.REJECT_LETTER)
    try:
        clearance_actions.reject_letter(
            db, submission, _letter(db, submission, letter_id), body.reason, user
        )
    except clearance_actions.Refused as exc:
        raise _refused(exc) from exc
    db.flush()
    return submission_detail(db, user, submission)


@router.post("/submissions/{submission_id}/clearance/letters/{letter_id}/rescind")
def record_rescission(
    db: DbSession,
    user: Resolver,
    submission_id: uuid.UUID,
    letter_id: uuid.UUID,
    body: RescissionIn,
) -> SubmissionDetail:
    """Record the existing broker's rescinding letter, received before the letter took
    effect."""
    submission = _locked(db, user, submission_id)
    check_allowed(submission, user, clearance_actions.RECORD_RESCISSION)
    try:
        clearance_actions.record_rescission(
            db,
            submission,
            _letter(db, submission, letter_id),
            _organisation_document(db, submission, body.document_id),
            body.received_on,
            user,
        )
    except clearance_actions.Refused as exc:
        raise _refused(exc) from exc
    db.flush()
    return submission_detail(db, user, submission)


# -- escalating and revoking a clearance (whole-path 10.3, B2) -----------------------------


@router.post("/submissions/{submission_id}/clearance/escalate")
def escalate(
    db: DbSession, user: Resolver, submission_id: uuid.UUID, body: ReasonIn
) -> SubmissionDetail:
    """Escalate a clearance kept alive without substance, with a reason."""
    submission = _locked(db, user, submission_id)
    check_allowed(submission, user, clearance_actions.ESCALATE)
    try:
        clearance_actions.escalate_clearance(db, submission, body.reason, user)
    except clearance_actions.Refused as exc:
        raise _refused(exc) from exc
    db.flush()
    return submission_detail(db, user, submission)


@router.post("/submissions/{submission_id}/clearance/revoke")
def revoke(
    db: DbSession, user: Revoker, submission_id: uuid.UUID, body: ReasonIn
) -> SubmissionDetail:
    """Revoke an escalated clearance, with a reason. The submission stays open."""
    submission = submission_for(
        db, user, submission_id, clearance_actions.REVOKE, with_competitors=True
    )
    try:
        clearance_actions.revoke_clearance(db, submission, body.reason, user)
    except clearance_actions.Refused as exc:
        raise _refused(exc) from exc
    db.flush()
    return submission_detail(db, user, submission)


@router.post("/submissions/{submission_id}/clearance/restore")
def restore(
    db: DbSession, user: Revoker, submission_id: uuid.UUID, body: ReasonIn
) -> SubmissionDetail:
    submission = submission_for(
        db, user, submission_id, clearance_actions.RESTORE, with_competitors=True
    )
    try:
        clearance_actions.restore_clearance(db, submission, body.reason, user)
    except clearance_actions.Refused as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    return submission_detail(db, user, submission)


# -- a possible sanctions match (depth contract DP6) ----------------------------------------


@router.post("/submissions/{submission_id}/clearance/sanctions/{finding_id}/resolve")
def resolve_sanctions(
    db: DbSession,
    user: Resolver,
    submission_id: uuid.UUID,
    finding_id: uuid.UUID,
    body: SanctionsDecisionIn,
) -> SubmissionDetail:
    """Not a match, or a confirmed match, with a reason."""
    submission = _locked(db, user, submission_id)
    check_allowed(submission, user, clearance_actions.RESOLVE_SANCTIONS)
    finding = db.scalar(
        select(OutsideFinding)
        .join(OutsideDataResult, OutsideDataResult.id == OutsideFinding.result_id)
        .where(
            OutsideFinding.id == finding_id,
            OutsideFinding.organisation_id == user.organisation_id,
            OutsideDataResult.submission_id == submission.id,
        )
        .with_for_update(of=OutsideFinding)
    )
    if finding is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Match not found on this file")
    try:
        clearance_actions.resolve_sanctions_match(
            db, submission, finding, body.resolution, body.reason, user
        )
    except clearance_actions.Refused as exc:
        raise _refused(exc) from exc
    db.flush()
    return submission_detail(db, user, submission)
