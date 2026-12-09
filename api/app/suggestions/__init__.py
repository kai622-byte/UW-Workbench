"""Suggestions about the workbench (depth contract DP21 and section 22, `docs/screens.md` 12).

A person writes a suggestion in their own words on any screen and presses Send once. The
words are kept exactly as typed and emailed, with the screenshots pasted, to the one inbox
the settings name (`app.suggestions.mail`). No model reads, restates or sorts a suggestion.
Each send ends in one outcome entry in the activity log, and a row's email state is read
from its latest one. Nothing acts on a suggestion: it is read by the roles with
`suggestion:read` and by its writer.

A row a model restated before suggestions were sent as written keeps that wording and its
model; a row left drafted then is never listed for readers and can still be withdrawn by
its writer.
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import BinaryIO, Literal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from app import activity
from app.enums import SuggestionStatus, SuggestionSubject
from app.models import ActivityEvent, Suggestion, User
from app.suggestions import mail

log = logging.getLogger(__name__)

MAX_SAID = 4000
MAX_SCREENSHOTS = 4
MAX_SCREENSHOT_BYTES = 10 * 1024 * 1024  # all of a suggestion's screenshots together

# The PNG signature and the JPEG start-of-image marker.
KINDS = {b"\x89PNG\r\n\x1a\n": mail.ImageKind.PNG, b"\xff\xd8": mail.ImageKind.JPEG}

EmailState = Literal["sent", "failed", "not_set_up", "none"]

OUTCOMES = {
    mail.State.SENT: "suggestion.emailed",
    mail.State.FAILED: "suggestion.email_failed",
    mail.State.NOT_SET_UP: "suggestion.email_not_set_up",
}
STATES: dict[str, EmailState] = {
    OUTCOMES[mail.State.SENT]: "sent",
    OUTCOMES[mail.State.FAILED]: "failed",
    OUTCOMES[mail.State.NOT_SET_UP]: "not_set_up",
}
SUMMARIES = {
    mail.State.SENT: "Emailed a suggestion",
    mail.State.FAILED: "A suggestion was not emailed: {reason}",
    mail.State.NOT_SET_UP: "A suggestion was not emailed: no mail is set up",
}


class Refused(ValueError):
    """Why the suggestion cannot be sent or changed, in words for the person."""


@dataclass(frozen=True)
class Email:
    state: EmailState
    reason: str | None = None


def as_typed(said: str) -> str:
    """The words as the person typed them. A browser's form sends each line break as CR LF;
    it is turned back before the words are counted. Nothing is trimmed."""
    words = said.replace("\r\n", "\n")
    if not words.strip():
        raise Refused("Write the suggestion first")
    if len(words) > MAX_SAID:
        raise Refused(f"Keep it under {MAX_SAID} characters")
    return words


def screenshots(files: Sequence[BinaryIO]) -> list[mail.Screenshot]:
    """The pasted images, in order, each known by its first bytes and never by its name
    or declared type. Each is read no further than one byte past what is left."""
    if len(files) > MAX_SCREENSHOTS:
        raise Refused(f"At most {MAX_SCREENSHOTS} screenshots")
    shots = []
    total = 0
    for file in files:
        data = file.read(MAX_SCREENSHOT_BYTES - total + 1)
        total += len(data)
        if total > MAX_SCREENSHOT_BYTES:
            raise Refused(
                f"Screenshots can be {MAX_SCREENSHOT_BYTES // (1024 * 1024)} MB together at most"
            )
        kind = next((k for start, k in KINDS.items() if data.startswith(start)), None)
        if kind is None:
            raise Refused("Only PNG and JPEG screenshots can be sent")
        shots.append(mail.Screenshot(data, kind))
    return shots


def write(db: Session, user: User, said: str, screen: str) -> Suggestion:
    """The suggestion, kept at once: `said` as `as_typed` gave it."""
    suggestion = Suggestion(
        organisation_id=user.organisation_id,
        user_id=user.id,
        screen=screen.strip() or "/",
        said=said,
        restated=said,
        subject=SuggestionSubject.OTHER,
        status=SuggestionStatus.KEPT,
        kept_at=datetime.now(UTC),
    )
    db.add(suggestion)
    db.flush()
    activity.record(
        db,
        organisation_id=user.organisation_id,
        action="suggestion.kept",
        subject_type="suggestion",
        subject_id=suggestion.id,
        summary="Kept a suggestion",
        user=user,
    )
    return suggestion


def email(
    db: Session, user: User, suggestion: Suggestion, shots: Sequence[mail.Screenshot]
) -> None:
    """Send it and log the outcome. Whatever the send raises is a failed send: the log line
    names the error's kind and not its words, which can carry an address."""
    assert suggestion.kept_at is not None
    try:
        outcome = mail.send(
            suggestion.said,
            name=user.name,
            role=", ".join(sorted(role.name for role in user.roles)),
            screen=suggestion.screen,
            at=suggestion.kept_at,
            screenshots=shots,
        )
    except Exception as error:
        log.warning("suggestion mail raised %s", type(error).__name__)
        outcome = mail.Outcome(mail.State.FAILED, mail.WENT_WRONG)
    details: dict[str, object] = {
        "connector": mail.NAME,
        "screenshot_count": len(shots),
        "screenshots": [
            {"bytes": len(shot.data), "sha256": hashlib.sha256(shot.data).hexdigest()}
            for shot in shots
        ],
    }
    if outcome.reason:
        details["reason"] = outcome.reason
    activity.record(
        db,
        organisation_id=user.organisation_id,
        action=OUTCOMES[outcome.state],
        subject_type="suggestion",
        subject_id=suggestion.id,
        summary=SUMMARIES[outcome.state].format(reason=outcome.reason),
        user=user,
        details=details,
    )


def emails(db: Session, suggestions: Sequence[Suggestion]) -> dict[uuid.UUID, Email]:
    """Each suggestion's email state from its latest outcome entry, in one query; `none`
    for a row with no outcome entry (kept before suggestions were emailed, or a process that
    stopped mid-send)."""
    ids = [s.id for s in suggestions]
    latest = db.execute(
        select(ActivityEvent.subject_id, ActivityEvent.action, ActivityEvent.details)
        .where(
            ActivityEvent.subject_type == "suggestion",
            ActivityEvent.subject_id.in_(ids),
            ActivityEvent.action.in_(STATES),
        )
        .order_by(ActivityEvent.subject_id, ActivityEvent.occurred_at.desc())
        .ext(distinct_on(ActivityEvent.subject_id))
    ).all()
    found = {
        subject_id: Email(STATES[action], details.get("reason"))
        for subject_id, action, details in latest
    }
    return {i: found.get(i, Email("none")) for i in ids}


def withdraw(db: Session, user: User, suggestion: Suggestion) -> Suggestion:
    if suggestion.user_id != user.id:
        raise Refused("Only the person who wrote it can withdraw it")
    if suggestion.status == SuggestionStatus.WITHDRAWN:
        raise Refused("This suggestion is already withdrawn")
    suggestion.status = SuggestionStatus.WITHDRAWN
    activity.record(
        db,
        organisation_id=user.organisation_id,
        action="suggestion.withdrawn",
        subject_type="suggestion",
        subject_id=suggestion.id,
        summary="Withdrew a suggestion",
        user=user,
    )
    return suggestion
