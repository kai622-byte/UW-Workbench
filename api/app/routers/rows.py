"""Rows added, removed and restored by hand (depth contract DP12): one set of routes for
every kind, `app.rows` behind them. The lanes draw the rows (`m5d-risk`, `m5i-property`)
and read them back through their own topics."""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status

from app import rows
from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.models import User
from app.routers.common import conflict, submission_for
from app.schemas import RowIn, RowOut, RowRemoveIn
from app.workflow import rows as actions

router = APIRouter(tags=["rows"])

Reviewer = Annotated[User, Depends(require(Permission.FACT_REVIEW))]
RowKind = Literal[
    "locations", "buildings", "exposures", "exposure_periods", "underlying", "vehicles",
    "vehicle_list", "named_insureds",
]  # fmt: skip
ROWS = "/submissions/{submission_id}/rows/{kind}"


def _out(kind: str, record: object) -> RowOut:
    return RowOut(
        kind=kind,
        id=record.id,  # type: ignore[attr-defined]
        removed_at=record.removed_at,  # type: ignore[attr-defined]
        removed_reason=record.removed_reason,  # type: ignore[attr-defined]
    )


@router.post(ROWS, status_code=status.HTTP_201_CREATED)
def add_row(
    db: DbSession, user: Reviewer, submission_id: uuid.UUID, kind: RowKind, body: RowIn
) -> RowOut:
    """Add a row by hand. Each value given is a fact naming the person."""
    submission = submission_for(db, user, submission_id, actions.ADD_ROW)
    try:
        record = rows.add(db, submission, kind, body.values, user)
    except rows.Refused as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    db.flush()
    return _out(kind, record)


@router.post(f"{ROWS}/{{row_id}}/remove")
def remove_row(
    db: DbSession,
    user: Reviewer,
    submission_id: uuid.UUID,
    kind: RowKind,
    row_id: uuid.UUID,
    body: RowRemoveIn,
) -> RowOut:
    """Remove a row, with a reason. It stays, struck through, and leaves every total."""
    submission = submission_for(db, user, submission_id, actions.REMOVE_ROW)
    record = rows.row_of(db, submission, kind, row_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Row not found")
    try:
        rows.remove(db, submission, kind, record, user, body.reason)
    except rows.Refused as exc:
        raise conflict(exc) from None
    db.flush()
    return _out(kind, record)


@router.post(f"{ROWS}/{{row_id}}/restore")
def restore_row(
    db: DbSession, user: Reviewer, submission_id: uuid.UUID, kind: RowKind, row_id: uuid.UUID
) -> RowOut:
    """Restore a removed row: it counts again."""
    submission = submission_for(db, user, submission_id, actions.RESTORE_ROW)
    record = rows.row_of(db, submission, kind, row_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Row not found")
    try:
        rows.restore(db, submission, kind, record, user)
    except rows.Refused as exc:
        raise conflict(exc) from None
    db.flush()
    return _out(kind, record)
