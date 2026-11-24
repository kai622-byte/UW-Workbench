"""A submission's key figures (depth contract 19; lane `m5m-key-figures`): one reading
route for the card on the overview."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends

from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.key_figures import KeyFiguresOut, key_figures
from app.models import User
from app.routers.common import get_submission_or_404

router = APIRouter(tags=["key figures"])

Reader = Annotated[User, Depends(require(Permission.SUBMISSION_READ))]


@router.get("/submissions/{submission_id}/key-figures")
def submission_key_figures(db: DbSession, user: Reader, submission_id: uuid.UUID) -> KeyFiguresOut:
    """The submission's key figures: its own three, then each line's asked for, exposure
    and losses over five policy years, with what is unknown and what a rule marked."""
    return key_figures(db, get_submission_or_404(db, user, submission_id))
