"""What still holds of the checks on the papers. Keep the original readings on file."""

from __future__ import annotations

import uuid
from collections import defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import LossPeriod, Submission

Note = dict[str, Any]
BY_LINE = "loss_run_not_by_line"


def uncovered(file: Submission, covered: set[str]) -> list[str]:
    return [line for line in file.lines if line not in file.dropped and line not in covered]


def counted(db: Session, files: list[Submission]) -> dict[uuid.UUID, list[Note]]:
    """The notes that call for attention, in review order, for one organisation."""
    result = {s.id: s.attention or [] for s in files}
    ids = {sid for sid, notes in result.items() if any(n.get("code") == BY_LINE for n in notes)}
    if not ids:
        return result
    covered: dict[uuid.UUID, set[str]] = defaultdict(set)
    for sid, line in db.execute(
        select(LossPeriod.submission_id, LossPeriod.line).where(
            LossPeriod.organisation_id == files[0].organisation_id,
            LossPeriod.submission_id.in_(ids),
        )
    ):
        covered[sid].add(line)
    for file in files:
        if file.id in ids and not uncovered(file, covered[file.id]):
            result[file.id] = [n for n in result[file.id] if n.get("code") != BY_LINE]
    return result


def of(db: Session, submission: Submission) -> list[Note]:
    return counted(db, [submission])[submission.id]
