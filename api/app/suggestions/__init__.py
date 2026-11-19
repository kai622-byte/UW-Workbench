"""Suggestions about the workbench (depth contract DP21, `docs/screens.md` 12).

A person writes a suggestion in their own words on any screen. A model restates it in
the workbench's own words and sorts it under one subject; it proposes nothing else and
decides nothing. The person confirms or edits the wording before it is kept. With no
model the person's own words are kept as written, and the list says so. Nothing acts on
a suggestion: it is read by the roles with `suggestion:read` and by its writer.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app import activity, llm
from app.enums import ActorType, SuggestionStatus, SuggestionSubject
from app.models import Suggestion, User
from app.suggestions import prompts

MAX_SAID = 4000


class Refused(ValueError):
    """Why the suggestion cannot be written or changed, in words for the person."""


@dataclass(frozen=True)
class Restated:
    text: str
    subject: SuggestionSubject
    model: str


def restate(said: str, screen: str) -> Restated | None:
    """The model's restatement, or None when no model answers usably."""
    try:
        reply = llm.get_client().structured(
            task=prompts.TASK,
            prompt_version=prompts.PROMPT_VERSION,
            system=prompts.SYSTEM,
            parts=[llm.Part.of_text(prompts.request_text(said, screen))],
            schema=prompts.SCHEMA,
            max_tokens=2000,
        )
    except (llm.ModelUnavailable, llm.ModelError):
        return None
    text = str(reply.data.get("restated") or "").strip()
    try:
        subject = SuggestionSubject(str(reply.data.get("subject")))
    except ValueError:
        subject = SuggestionSubject.OTHER
    if not text:
        return None
    return Restated(text, subject, reply.model)


def write(db: Session, user: User, said: str, screen: str) -> Suggestion:
    """A drafted suggestion, restated by the model when one answers."""
    words = said.strip()
    if not words:
        raise Refused("Write the suggestion first")
    if len(words) > MAX_SAID:
        raise Refused(f"Keep it under {MAX_SAID} characters")
    where = (screen or "").strip()[:300] or "/"
    restated = restate(words, where)
    suggestion = Suggestion(
        organisation_id=user.organisation_id,
        user_id=user.id,
        screen=where,
        said=words,
        restated=restated.text if restated else words,
        subject=restated.subject if restated else SuggestionSubject.OTHER,
        model=restated.model if restated else None,
        prompt_version=prompts.PROMPT_VERSION if restated else None,
        status=SuggestionStatus.DRAFTED,
    )
    db.add(suggestion)
    db.flush()
    if restated:
        activity.record(
            db,
            organisation_id=user.organisation_id,
            action="suggestion.written",
            subject_type="suggestion",
            subject_id=suggestion.id,
            summary="A suggestion was restated for its writer to confirm",
            actor_type=ActorType.MODEL,
            actor_label=restated.model,
            details={"prompt_version": prompts.PROMPT_VERSION, "subject": restated.subject},
        )
    return suggestion


def keep(
    db: Session,
    user: User,
    suggestion: Suggestion,
    wording: str | None,
    subject: SuggestionSubject | None,
) -> Suggestion:
    """The writer confirms the wording, edited or not: only then is it kept."""
    if suggestion.user_id != user.id:
        raise Refused("Only the person who wrote it can confirm it")
    if suggestion.status != SuggestionStatus.DRAFTED:
        raise Refused(f"This suggestion is already {suggestion.status.value}")
    if wording is not None:
        text = wording.strip()
        if not text:
            raise Refused("The wording cannot be empty")
        suggestion.restated = text[:MAX_SAID]
    if subject is not None:
        suggestion.subject = subject
    suggestion.status = SuggestionStatus.KEPT
    suggestion.kept_at = datetime.now(UTC)
    activity.record(
        db,
        organisation_id=user.organisation_id,
        action="suggestion.kept",
        subject_type="suggestion",
        subject_id=suggestion.id,
        summary="Kept a suggestion",
        user=user,
        details={"subject": suggestion.subject.value},
    )
    return suggestion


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
