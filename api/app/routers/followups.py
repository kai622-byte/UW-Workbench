"""Follow-ups to a broker's contact, the tick's numbers (depth contract 15, routes) and
the switch for file status and follow-ups (depth contract 18).

A follow-up is read and copied only by the person it was written for: anyone else's
answers 404, as another organisation's record does. Copying is all the workbench knows
of one: nothing is sent, and there is no route to send. The tick's numbers are read
under `config:read` and changed under `config:edit`, logged, without approval. Every
signed-in person reads whether file status and follow-ups are on; it is changed under
`config:edit`, logged, without approval, and acts at once for today.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import select

from app.auth.deps import CurrentUser, DbSession, require
from app.auth.permissions import Permission, has_permission
from app.config import get_settings
from app.followups import contact as contacts
from app.followups import copying, numbers, records, steps, switch
from app.followups.shapes import (
    FileFollowUpOut,
    FollowUpOut,
    FollowUpsOut,
    SwitchIn,
    SwitchOut,
    TickSettingsIn,
    TickSettingsOut,
    follow_up_out,
    settings_out,
    switch_out,
)
from app.models import FollowUp, FollowUpFile, User
from app.routers.common import get_submission_or_404, no_store

router = APIRouter(tags=["follow-ups"])

Noter = Annotated[User, Depends(require(Permission.SUBMISSION_NOTE))]
ConfigReader = Annotated[User, Depends(require(Permission.CONFIG_READ))]
ConfigEditor = Annotated[User, Depends(require(Permission.CONFIG_EDIT))]
CHANGED_CODE = "follow_up_changed"
MOST_COPIED = 20


@router.get("/follow-ups")
def my_follow_ups(db: DbSession, user: Noter, response: Response) -> FollowUpsOut:
    """The follow-ups prepared for you, and the last you copied."""
    no_store(response)
    mine = select(FollowUp).where(
        records.readable(user.organisation_id),
        FollowUp.organisation_id == user.organisation_id,
        FollowUp.user_id == user.id,
    )
    ready = db.scalars(
        mine.where(FollowUp.copied_at.is_(None), FollowUp.removed_at.is_(None)).order_by(
            FollowUp.written_at
        )
    ).all()
    copied = db.scalars(
        mine.where(FollowUp.copied_at.is_not(None))
        .order_by(FollowUp.copied_at.desc())
        .limit(MOST_COPIED)
    ).all()
    return FollowUpsOut(
        ready=[follow_up_out(db, f) for f in ready],
        copied=[follow_up_out(db, f) for f in copied],
    )


@router.get("/follow-ups/{follow_up_id}")
def read_follow_up(
    db: DbSession, user: Noter, follow_up_id: uuid.UUID, response: Response
) -> FollowUpOut:
    """One of your follow-ups, with its text and the files it covers."""
    no_store(response)
    try:
        return follow_up_out(db, copying.own(db, user, follow_up_id))
    except copying.NotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Follow-up not found") from None


class CopyIn(BaseModel):
    # When the text the person read was written (`written_at` as they were given it).
    written_at: datetime | None = None


@router.post("/follow-ups/{follow_up_id}/copied", response_model=FollowUpOut)
def copy_follow_up(
    db: DbSession, user: Noter, follow_up_id: uuid.UUID, body: CopyIn | None = None
) -> FollowUpOut | JSONResponse:
    """Mark your follow-up copied. Nothing is sent. Refused with 409
    `follow_up_changed` when what it names changed since it was written: it is written
    again and given back (as `follow_up`, empty when nothing is due any more)."""
    try:
        read = body.written_at if body else None
        return follow_up_out(db, copying.copy(db, user, follow_up_id, read))
    except copying.NotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Follow-up not found") from None
    except copying.Refused as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    except copying.Changed as exc:
        again = follow_up_out(db, exc.follow_up) if exc.follow_up is not None else None
        # Kept: the follow-up is written again whether or not this copy goes through.
        db.commit()
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "detail": copying.CHANGED[:1].upper() + copying.CHANGED[1:],
                "code": CHANGED_CODE,
                "follow_up": again.model_dump(mode="json") if again else None,
            },
        )


@router.get("/submissions/{submission_id}/follow-up")
def file_follow_up(
    db: DbSession, user: Noter, submission_id: uuid.UUID, response: Response
) -> FileFollowUpOut:
    """For the file's Drafts panel: the follow-up prepared for you that names it, and when
    a follow-up to its contact was last copied."""
    no_store(response)
    submission = get_submission_or_404(db, user, submission_id)
    found = contacts.of(submission)
    if found is None:
        return FileFollowUpOut(contact=None, follow_up=None, last_copied_at=None)
    ready = db.scalar(
        select(FollowUp)
        .join(FollowUpFile, FollowUpFile.follow_up_id == FollowUp.id)
        .where(
            FollowUp.organisation_id == user.organisation_id,
            FollowUp.user_id == user.id,
            FollowUp.copied_at.is_(None),
            FollowUp.removed_at.is_(None),
            FollowUpFile.submission_id == submission.id,
            records.readable(user.organisation_id),
        )
    )
    return FileFollowUpOut(
        contact=contacts.words(db, found),
        follow_up=follow_up_out(db, ready) if ready is not None else None,
        last_copied_at=steps.last_copied_at(db, user.organisation_id, found),
    )


@router.get("/tick/settings")
def get_tick_settings(db: DbSession, user: ConfigReader) -> TickSettingsOut:
    """The tick's numbers: when follow-ups are prepared and how often, when a file says
    nothing has moved or is effective soon, quotes with no outcome, the brief's hour."""
    return settings_out(db, user, has_permission(user.role_keys, Permission.CONFIG_EDIT))


@router.put("/tick/settings")
def put_tick_settings(db: DbSession, user: ConfigEditor, body: TickSettingsIn) -> TickSettingsOut:
    """Change the tick's numbers; logged, without approval. The next tick reads them."""
    try:
        numbers.change(db, user, body.model_dump(exclude_none=True))
    except numbers.Refused as exc:  # as the clearance settings refuse theirs
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    db.flush()
    return settings_out(db, user, True)


@router.get("/tick/switch")
def get_switch(db: DbSession, user: CurrentUser, response: Response) -> SwitchOut:
    """Whether file status and follow-ups are on for the organisation, and whether this
    person may change it."""
    no_store(response)
    return switch_out(
        db,
        user,
        get_settings().auth_mode != "databricks"
        and has_permission(user.role_keys, Permission.CONFIG_EDIT),
    )


@router.put("/tick/switch")
def put_switch(db: DbSession, user: ConfigEditor, body: SwitchIn) -> SwitchOut:
    """Switch file status and follow-ups on or off for everyone in the organisation;
    logged, without approval. It acts at once: off withdraws the follow-ups not yet
    copied and takes the standing picture out of today's briefs; on prepares what is due
    and writes today's standing picture. To what it already is, it changes nothing."""
    if get_settings().auth_mode == "databricks":
        raise HTTPException(
            409, "Only the scheduled daily brief is supported for this installation."
        )
    switch.change(db, user, body.on)
    db.flush()
    return switch_out(db, user, True)
