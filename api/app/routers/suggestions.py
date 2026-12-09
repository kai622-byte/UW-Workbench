"""Suggestions about the workbench (depth contract DP21 and section 22): send one, which
keeps it as typed and emails it; withdraw or list your own; the roles with
`suggestion:read` list every kept one. Each row carries its email state. Nothing acts on
a suggestion."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import select

from app import suggestions
from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.enums import SuggestionStatus
from app.models import Suggestion, User
from app.routers.common import conflict
from app.schemas import UserSummary

router = APIRouter(prefix="/suggestions", tags=["suggestions"])

Giver = Annotated[User, Depends(require(Permission.SUGGESTION_GIVE))]
Reader = Annotated[User, Depends(require(Permission.SUGGESTION_READ))]


class EmailOut(BaseModel):
    """What happened to the suggestion's email: `none` when no outcome is on record."""

    state: suggestions.EmailState
    reason: str | None


class SuggestionOut(BaseModel):
    id: uuid.UUID
    user: UserSummary
    screen: str
    said: str
    # `said`, unless a model restated it before suggestions were sent as written.
    restated: str
    model: str | None
    status: SuggestionStatus
    created_at: datetime
    kept_at: datetime | None
    email: EmailOut


def _out(db: DbSession, rows: Sequence[Suggestion]) -> list[SuggestionOut]:
    emails = suggestions.emails(db, rows)
    writers = {
        user.id: user
        for user in db.scalars(select(User).where(User.id.in_({s.user_id for s in rows})))
    }
    return [
        SuggestionOut(
            id=s.id,
            user=UserSummary.model_validate(writers[s.user_id]),
            screen=s.screen,
            said=s.said,
            restated=s.restated,
            model=s.model,
            status=s.status,
            created_at=s.created_at,
            kept_at=s.kept_at,
            email=EmailOut(state=emails[s.id].state, reason=emails[s.id].reason),
        )
        for s in rows
    ]


def _own(db: DbSession, user: User, suggestion_id: uuid.UUID) -> Suggestion:
    suggestion = db.scalar(
        select(Suggestion).where(
            Suggestion.id == suggestion_id,
            Suggestion.organisation_id == user.organisation_id,
            Suggestion.user_id == user.id,
        )
    )
    if suggestion is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Suggestion not found")
    return suggestion


@router.post("", status_code=status.HTTP_201_CREATED)
def send_suggestion(
    db: DbSession,
    user: Giver,
    said: Annotated[str, Form()],
    screen: Annotated[str, Form(max_length=300)] = "/",
    screenshots: Annotated[list[UploadFile] | None, File()] = None,
) -> SuggestionOut:
    """Send a suggestion with up to four pasted screenshots: it is kept exactly as typed,
    then emailed. The answer is 201 whatever the mail server did, with the email's state."""
    try:
        said = suggestions.as_typed(said)
        shots = suggestions.screenshots([file.file for file in screenshots or []])
    except suggestions.Refused as error:
        raise conflict(error) from None
    suggestion = suggestions.write(db, user, said, screen)
    db.commit()  # before the send, so the row is listed whatever the send does
    suggestions.email(db, user, suggestion, shots)
    db.flush()
    db.refresh(suggestion)
    return _out(db, [suggestion])[0]


@router.post("/{suggestion_id}/withdraw")
def withdraw_suggestion(db: DbSession, user: Giver, suggestion_id: uuid.UUID) -> SuggestionOut:
    """Withdraw your own suggestion: it leaves the readers' list. An email already sent
    stays sent."""
    suggestion = _own(db, user, suggestion_id)
    try:
        suggestions.withdraw(db, user, suggestion)
    except suggestions.Refused as error:
        raise conflict(error) from None
    db.flush()
    return _out(db, [suggestion])[0]


@router.get("/mine")
def my_suggestions(db: DbSession, user: Giver) -> list[SuggestionOut]:
    """Your own suggestions of every status, newest first."""
    rows = db.scalars(
        select(Suggestion)
        .where(Suggestion.organisation_id == user.organisation_id, Suggestion.user_id == user.id)
        .order_by(Suggestion.created_at.desc())
    ).all()
    return _out(db, rows)


@router.get("")
def all_suggestions(db: DbSession, user: Reader) -> list[SuggestionOut]:
    """Every kept suggestion, newest first. A drafted or withdrawn one is its writer's."""
    rows = db.scalars(
        select(Suggestion)
        .where(
            Suggestion.organisation_id == user.organisation_id,
            Suggestion.status == SuggestionStatus.KEPT,
        )
        .order_by(Suggestion.kept_at.desc())
    ).all()
    return _out(db, rows)
