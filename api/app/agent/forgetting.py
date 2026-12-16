"""Collect session and transcript targets under the same locks as email deletion."""

from __future__ import annotations

import uuid
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AgentRun


def forget(
    db: Session,
    organisation_id: uuid.UUID,
    submission_ids: Iterable[uuid.UUID],
    *,
    email_id: uuid.UUID | None = None,
    digests: dict[str, str | None] | None = None,
) -> list[str]:
    """The stored records' keys of the runs on these submissions, to delete after commit.

    The rows are locked first: a run that is closing (its record stored, its key not yet
    committed) ends before they are read. Each run's record is also looked for under its
    fixed key, so a record whose key was never written goes too. A run still working
    deletes its own session when it finds its row gone (`work.execute`)."""
    from app.agent.work import record_key_for  # work imports what imports this module

    ids = list(submission_ids)
    if not ids:
        return []
    runs = db.execute(
        select(AgentRun.id, AgentRun.record_key, AgentRun.remote_session_id, AgentRun.record_digest)
        .where(AgentRun.organisation_id == organisation_id, AgentRun.submission_id.in_(ids))
        .with_for_update()
    ).all()
    if email_id:
        from app.intake.erasure import enqueue

        for _, _, session, _ in runs:
            if session:
                enqueue(db, organisation_id, email_id, "session", session)
    keys: dict[str, str | None] = {}
    for run_id, key, _, digest in runs:
        keys[record_key_for(organisation_id, run_id)] = None
        if key:
            keys[key] = digest
    if digests is not None:
        digests.update(keys)
    return sorted(keys)
