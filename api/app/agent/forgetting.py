"""Deleting an email that takes a submission with it takes its agents' runs too (depth
contract 17, A19): their rows go with the submission by cascade, their stored records
are given back to be deleted once the deletion has committed, and the platform is asked
to delete each session. If the platform does not answer, or no model is configured, the
deletion still completes and the failure is logged, never raised."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Iterable

from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.models import AgentRun

log = logging.getLogger(__name__)


def forget(
    db: Session, organisation_id: uuid.UUID, submission_ids: Iterable[uuid.UUID]
) -> list[str]:
    """The stored records' keys of the runs on these submissions, to delete after commit."""
    ids = list(submission_ids)
    if not ids:
        return []
    runs = db.execute(
        select(AgentRun.record_key, AgentRun.remote_session_id).where(
            AgentRun.organisation_id == organisation_id, AgentRun.submission_id.in_(ids)
        )
    ).all()
    sessions = [session for _, session in runs if session]
    if sessions:
        # After the commit, holding no transaction: a rolled-back deletion deletes no
        # session, and no lock waits on the platform.
        event.listen(db, "after_commit", lambda _db: _delete_sessions(sessions), once=True)
    return [key for key, _ in runs if key]


def _delete_sessions(sessions: list[str]) -> None:
    from app.agent import work  # the runner, found as a run finds it

    try:
        runner = work.get_runner()
    except Exception as exc:
        log.warning("the platform's %d session(s) were not deleted: %s", len(sessions), exc)
        return
    for session_id in sessions:
        try:
            runner.forget(session_id)
        except Exception as exc:
            log.warning("the platform did not delete session %s: %s", session_id, exc)
