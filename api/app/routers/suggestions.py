"""Suggestions about the workbench (depth contract DP21): write one, confirm or withdraw
your own, list your own; the roles with `suggestion:read` list them all. Nothing acts on
a suggestion."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app import suggestions
from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.enums import SuggestionStatus, SuggestionSubject
from app.models import Suggestion, User
from app.schemas import UserSummary

router = APIRouter(prefix="/suggestions", tags=["suggestions"])

Giver = Annotated[User, Depends(require(Permission.SUGGESTION_GIVE))]
Reader = Annotated[User, Depends(require(Permission.SUGGESTION_READ))]


class SuggestionIn(BaseModel):
    said: str = Field(max_length=suggestions.MAX_SAID)
    screen: str = Field(default="/", max_length=300)


class SuggestionKeep(BaseModel):
    """The wording the person confirms, edited or not, and the subject if they change it."""

    restated: str | None = Field(default=None, max_length=suggestions.MAX_SAID)
    subject: SuggestionSubject | None = None


class SuggestionOut(BaseModel):
    id: uuid.UUID
    user: UserSummary
    screen: str
    said: str
    restated: str
    subject: SuggestionSubject
    # Empty when no model restated it: the person's words were kept as written.
    model: str | None
    prompt_version: str | None
    status: SuggestionStatus
    created_at: datetime
    kept_at: datetime | None


def _out(db: DbSession, suggestion: Suggestion) -> SuggestionOut:
    writer = db.get_one(User, suggestion.user_id)
    return SuggestionOut(
        id=suggestion.id,
        user=UserSummary.model_validate(writer),
        screen=suggestion.screen,
        said=suggestion.said,
        restated=suggestion.restated,
        subject=suggestion.subject,
        model=suggestion.model,
        prompt_version=suggestion.prompt_version,
        status=suggestion.status,
        created_at=suggestion.created_at,
        kept_at=suggestion.kept_at,
    )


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


def _refused(error: suggestions.Refused) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, str(error))


@router.post("", status_code=status.HTTP_201_CREATED)
def write_suggestion(db: DbSession, user: Giver, body: SuggestionIn) -> SuggestionOut:
    """Write a suggestion. A model restates it for you to confirm; it is kept only then."""
    try:
        suggestion = suggestions.write(db, user, body.said, body.screen)
    except suggestions.Refused as error:
        raise _refused(error) from None
    db.flush()
    db.refresh(suggestion)
    return _out(db, suggestion)


@router.post("/{suggestion_id}/keep")
def keep_suggestion(
    db: DbSession, user: Giver, suggestion_id: uuid.UUID, body: SuggestionKeep
) -> SuggestionOut:
    """Confirm the wording of your own suggestion, edited or not."""
    suggestion = _own(db, user, suggestion_id)
    try:
        suggestions.keep(db, user, suggestion, body.restated, body.subject)
    except suggestions.Refused as error:
        raise _refused(error) from None
    db.flush()
    return _out(db, suggestion)


@router.post("/{suggestion_id}/withdraw")
def withdraw_suggestion(db: DbSession, user: Giver, suggestion_id: uuid.UUID) -> SuggestionOut:
    suggestion = _own(db, user, suggestion_id)
    try:
        suggestions.withdraw(db, user, suggestion)
    except suggestions.Refused as error:
        raise _refused(error) from None
    db.flush()
    return _out(db, suggestion)


@router.get("/mine")
def my_suggestions(db: DbSession, user: Giver) -> list[SuggestionOut]:
    """Your own suggestions, newest first, drafted ones included."""
    rows = db.scalars(
        select(Suggestion)
        .where(Suggestion.organisation_id == user.organisation_id, Suggestion.user_id == user.id)
        .order_by(Suggestion.created_at.desc())
    ).all()
    return [_out(db, s) for s in rows]


@router.get("")
def all_suggestions(
    db: DbSession,
    user: Reader,
    subject: Annotated[SuggestionSubject | None, Query()] = None,
) -> list[SuggestionOut]:
    """Every kept suggestion, newest first. Drafts stay their writer's until confirmed."""
    query = select(Suggestion).where(
        Suggestion.organisation_id == user.organisation_id,
        Suggestion.status == SuggestionStatus.KEPT,
    )
    if subject is not None:
        query = query.where(Suggestion.subject == subject)
    rows = db.scalars(query.order_by(Suggestion.kept_at.desc())).all()
    return [_out(db, s) for s in rows]
