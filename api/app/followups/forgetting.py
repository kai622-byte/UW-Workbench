"""A deleted email that takes submissions with it (`app/intake/deletion.py`; depth
contract 15, "What it changes elsewhere"). Called before the submissions are deleted,
while their `follow_up_file` rows still say which follow-ups name them.

A follow-up not yet copied is written again without the file (withdrawn when it named
nothing else); a copied one has its text blanked and is marked removed, and keeps its
rows for the other files, so their steps still count. Each change is logged.

The briefs forget the files too (`app.tick.brief.forget_submissions`): a deleted email
takes with it everything read from it, the standing picture's rows and the items that
name its files included (AGENTS.md, "Original files").
"""

from __future__ import annotations

import uuid
from collections.abc import Collection

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.followups import contact as contacts
from app.followups import records
from app.followups.job import body, record_change
from app.followups.records import Planned
from app.models import AskItem, FollowUp, FollowUpFile, Submission, User
from app.tick.brief import forget_submissions


def forget(
    db: Session, organisation_id: uuid.UUID, submission_ids: Collection[uuid.UUID]
) -> dict[str, int]:
    if not submission_ids:
        return {"rewritten": 0, "withdrawn": 0, "blanked": 0, "briefs": 0}
    records.lock(db, organisation_id)
    gone = set(submission_ids)
    follow_ups = db.scalars(
        select(FollowUp)
        .where(
            FollowUp.organisation_id == organisation_id,
            FollowUp.id.in_(
                select(FollowUpFile.follow_up_id).where(FollowUpFile.submission_id.in_(gone))
            ),
        )
        .with_for_update()
    ).all()
    counts = {"rewritten": 0, "withdrawn": 0, "blanked": 0, "briefs": 0}
    why = "a deleted email took a file it named"
    for follow_up in follow_ups:
        if follow_up.copied_at is not None or follow_up.removed_at is not None:
            records.blank(db, follow_up)
            record_change(db, follow_up, "blanked", 0, f"Copied follow-up blanked: {why}")
            counts["blanked"] += 1
            continue
        kept = [f for f in records.files_of(db, follow_up) if f.submission_id not in gone]
        if not kept:
            record_change(db, follow_up, "withdrawn", 0, f"Follow-up withdrawn: {why}")
            records.withdraw(db, follow_up)
            counts["withdrawn"] += 1
            continue
        planned = []
        for row in kept:
            submission = db.get_one(Submission, row.submission_id)
            items = list(
                db.scalars(
                    select(AskItem)
                    .where(AskItem.id.in_([uuid.UUID(str(i)) for i in row.items or []]))
                    .order_by(AskItem.created_at, AskItem.label)
                )
            )
            planned.append(Planned(submission, row.step, items))
        contact = contacts.of_follow_up(follow_up)
        text = body(db, db.get(User, follow_up.user_id), contact, planned)
        records.rewrite(db, follow_up, planned, text)
        record_change(db, follow_up, "rewritten", len(planned), f"Follow-up written again: {why}")
        counts["rewritten"] += 1
    # The deleted files' rows of copied follow-ups go with their submissions.
    db.execute(
        delete(FollowUpFile)
        .where(FollowUpFile.submission_id.in_(gone))
        .execution_options(synchronize_session=False)
    )
    counts["briefs"] = forget_submissions(db, organisation_id, gone)
    return counts
