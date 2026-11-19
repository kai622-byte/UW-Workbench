"""The version guard (depth contract DP18).

A submission's `version` rises with every change to it or its records
(`app.activity.record`). A request that changes something sends the version its screen
was drawn from in the header `X-Submission-Version`; `workflow.ensure_allowed` compares
it with the submission's and refuses with 409 `file_changed` when it has moved. Reading
is never refused, and work that is not a person's request (background jobs, the tick)
is not compared.

What a listener writes after a committed change (the rules and endorsements on entering
review, triage after clearance) does not raise the version: it follows from a change the
version already counts (`app.activity.record`).

The header is read once per request by `read_expected_version`, a dependency of the
whole API, into a context variable, so no route has to pass it along.

A changing request that sends no header is let through for now: the web client sends it
from every screen that shows a submission file, but screens that act on a submission
without showing its file (the email screen's documents) do not yet hold its version.
"""

from __future__ import annotations

import uuid
from contextvars import ContextVar
from dataclasses import dataclass, field

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import object_session

from app.models import Submission

VERSION_HEADER = "X-Submission-Version"
FILE_CHANGED = "file_changed"
FILE_CHANGED_MESSAGE = (
    "This file has changed since you opened it. It has been reloaded: check it and try again."
)
_CHANGING = frozenset({"POST", "PUT", "PATCH", "DELETE"})


@dataclass(frozen=True)
class Expected:
    """What the request said about the version: nothing (`None`), or a number."""

    version: int | None
    # Submissions already compared in this request: its own changes raise the version,
    # and a second check in the same request must not refuse them.
    passed: set[uuid.UUID] = field(default_factory=set)


_expected: ContextVar[Expected | None] = ContextVar("expected_submission_version", default=None)


class FileChanged(Exception):
    """The submission has changed since the screen was drawn."""

    def __init__(self, submission: Submission, expected: int, current: int | None = None) -> None:
        super().__init__(FILE_CHANGED_MESSAGE)
        self.submission_id = submission.id
        self.expected = expected
        self.current = submission.version if current is None else current


async def read_expected_version(request: Request) -> None:
    """A dependency of every route: remember the version a changing request sent."""
    if request.method not in _CHANGING:
        _expected.set(None)
        return
    raw = request.headers.get(VERSION_HEADER)
    try:
        version = int(raw) if raw not in (None, "") else None
    except ValueError:
        version = -1  # never a submission's version, so it is refused as changed
    _expected.set(Expected(version))


def check(submission: Submission) -> None:
    """Refuse with `FileChanged` when this request expected another version."""
    expected = _expected.get()
    if expected is None or expected.version is None or submission.id in expected.passed:
        return
    # Compared under a row lock held to the end of the request's transaction, so two
    # requests drawn from the same version cannot both pass: the second waits, then sees
    # the version the first raised.
    db = object_session(submission)
    current = submission.version
    if db is not None:
        current = db.execute(
            select(Submission.version).where(Submission.id == submission.id).with_for_update()
        ).scalar_one()
    if expected.version != current:
        raise FileChanged(submission, expected.version, current)
    expected.passed.add(submission.id)


def expecting(version: int | None) -> object:
    """Set what the current context expects (for code and tests outside a request).
    Returns a token for `ContextVar.reset`."""
    return _expected.set(Expected(version))
