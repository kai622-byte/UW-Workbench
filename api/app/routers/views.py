"""Named views a person saves of a table: the screen's filters, sort and columns.

A view belongs to the person who saved it; nobody else sees it. Shared by every
screen that uses the shared table (contract decision P30).
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app import activity
from app.auth.deps import CurrentUser, DbSession
from app.enums import ViewScreen
from app.models import SavedView
from app.schemas import SavedViewIn, SavedViewOut

router = APIRouter(prefix="/views", tags=["views"])


@router.get("")
def list_views(db: DbSession, user: CurrentUser, screen: ViewScreen) -> list[SavedViewOut]:
    """Your saved views of one screen, by name."""
    views = db.scalars(
        select(SavedView)
        .where(
            SavedView.organisation_id == user.organisation_id,
            SavedView.user_id == user.id,
            SavedView.screen == screen,
        )
        .order_by(SavedView.name)
    ).all()
    return [SavedViewOut.model_validate(v) for v in views]


@router.post("", status_code=status.HTTP_201_CREATED)
def save_view(db: DbSession, user: CurrentUser, body: SavedViewIn) -> SavedViewOut:
    """Save a view under a name. Saving under a name you already use replaces that view."""
    name = body.name.strip()
    if not name:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "A view needs a name")
    view = db.scalar(
        select(SavedView).where(
            SavedView.organisation_id == user.organisation_id,
            SavedView.user_id == user.id,
            SavedView.screen == body.screen,
            SavedView.name == name,
        )
    )
    if view is None:
        view = SavedView(
            organisation_id=user.organisation_id, user_id=user.id, screen=body.screen, name=name
        )
        db.add(view)
    view.state = dict(body.state)
    db.flush()
    activity.record(
        db,
        organisation_id=user.organisation_id,
        action="view.saved",
        subject_type="saved_view",
        subject_id=view.id,
        summary=f'Saved the view "{name}" of the {body.screen.value.replace("_", " ")}',
        user=user,
        details={"screen": body.screen.value, "name": name, "state": view.state},
    )
    db.refresh(view)
    return SavedViewOut.model_validate(view)


@router.delete("/{view_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_view(db: DbSession, user: CurrentUser, view_id: uuid.UUID) -> None:
    view = db.scalar(
        select(SavedView).where(
            SavedView.id == view_id,
            SavedView.organisation_id == user.organisation_id,
            SavedView.user_id == user.id,
        )
    )
    if view is None:
        # Also the answer for someone else's view: do not reveal it exists.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "View not found")
    activity.record(
        db,
        organisation_id=user.organisation_id,
        action="view.deleted",
        subject_type="saved_view",
        subject_id=view.id,
        summary=f'Deleted the view "{view.name}"',
        user=user,
        details={"screen": view.screen.value, "name": view.name},
    )
    db.delete(view)
