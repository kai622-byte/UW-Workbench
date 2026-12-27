"""Work one lane does when another lane's change has been committed.

Two kinds: a submission moved stage (`app.workflow.moves`), and a fact a decision may
rest on changed (`app.decisions`). The change is noted on the session; once the session
commits, each listener runs for it in a session of its own, the way intake's background
work runs. A listener must be safe to run again and do only what is missing. One that
fails is logged and leaves an attention item on the submission; it undoes nothing.

`mode` decides how listeners run: "background" (the API: a worker thread after the
response), "inline" (straight after the commit, in the caller's thread) or "off" (the
seed, which runs each stage's step itself, and most tests).

A program that ends by itself first waits until `unfinished` is empty, as `app.intake.poll`
does: one listener's change asks for the next, and Python takes on no new background work
once the main program is over.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from importlib import import_module
from typing import Any, Literal

from sqlalchemy import event
from sqlalchemy.orm import Session

from app.config import LISTENER_THREADS
from app.db import get_sessionmaker

log = logging.getLogger(__name__)

Mode = Literal["background", "inline", "off"]
mode: Mode = "background"

_executor = ThreadPoolExecutor(max_workers=LISTENER_THREADS, thread_name_prefix="listener")
_PENDING = "pending_listeners"
# Set on a listener's session: what it writes follows from a change already counted in the
# submission's version, so it does not raise the version again (`app.activity.record`).
FOLLOW_UP = "follow_up"


@dataclass(frozen=True)
class Pending:
    """One listener to run for one submission, with what to tell it."""

    target: str  # "package.module:function"
    submission_id: uuid.UUID
    organisation_id: uuid.UUID
    payload: Any


# Queued or running in the background. What a listener asks for is in here before that
# listener is out, so once this is empty nothing is still to come.
unfinished: dict[Future[None], Pending] = {}


def resolve(target: str) -> Callable[..., None]:
    module, _, name = target.partition(":")
    function: Callable[..., None] = getattr(import_module(module), name)
    return function


def queue(db: Session, items: list[Pending]) -> None:
    """Run these listeners once `db` has committed (or never, if it rolls back)."""
    if mode == "off" or not items:
        return
    db.info.setdefault(_PENDING, []).extend(items)


@contextmanager
def off() -> Iterator[None]:
    """No listener runs inside this block (the seed runs each stage's step itself)."""
    global mode
    previous, mode = mode, "off"
    try:
        yield
    finally:
        mode = previous


@event.listens_for(Session, "after_commit")
def _after_commit(session: Session) -> None:
    # A savepoint's commit is not the transaction's: wait for the outermost one.
    if session.in_nested_transaction():
        return
    items: list[Pending] = session.info.pop(_PENDING, [])
    for item in items:
        if mode == "inline":
            run(item)
        elif mode == "background":
            future = _executor.submit(run, item)
            unfinished[future] = item
            future.add_done_callback(unfinished.pop)


@event.listens_for(Session, "after_rollback")
def _after_rollback(session: Session) -> None:
    # A savepoint rolling back keeps what is queued: a listener run for a change that did
    # not happen finds nothing missing and does nothing; one never run is worse.
    if session.in_nested_transaction():
        return
    session.info.pop(_PENDING, None)


def run(item: Pending) -> None:
    """Run one listener in a session of its own; on failure, say so on the submission."""
    from app import activity
    from app.enums import ActorType
    from app.models import Submission

    with get_sessionmaker()() as db:
        db.info[FOLLOW_UP] = True
        try:
            submission = db.get(Submission, item.submission_id)
            if submission is None:
                return  # deleted since
            resolve(item.target)(db, submission, item.payload)
            db.commit()
        except Exception as exc:
            log.exception("listener %s failed for submission %s", item.target, item.submission_id)
            # Not `rollback`, which a session refuses when the failure came just after its
            # commit. Closing keeps what the undone work asked for, so that is dropped here.
            db.close()
            db.info.pop(_PENDING, None)
            # A failure is news to whoever has the file open: it raises the version.
            db.info[FOLLOW_UP] = False
            submission = db.get(Submission, item.submission_id)
            if submission is None:
                return
            message = (
                f"Work that should have followed did not finish ({type(exc).__name__});"
                " a person may need to retry it"
            )
            note = {
                "code": "listener_failed",
                "severity": "error",
                "message": message,
                "fields": [],
            }
            submission.attention = [*submission.attention, note]
            activity.record(
                db,
                organisation_id=item.organisation_id,
                action="submission.follow_up_failed",
                subject_type="submission",
                subject_id=submission.id,
                submission_id=submission.id,
                summary=message,
                actor_type=ActorType.SYSTEM,
                actor_label="listeners",
                details={"listener": item.target, "error": type(exc).__name__},
            )
            db.commit()
