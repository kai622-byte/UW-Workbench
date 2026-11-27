"""The playbook (depth contract D4, plan design decision 19): a document of its own in
versions, beside the appetite guide, uploaded, drafted, walked through, submitted and
approved through the same code (`app.guide.upload`, `walkthrough`, `chat`,
`app.approval`), with the kind `playbook`.

A playbook passage becomes one of three things: a rule that returns a red flag, a green
flag or a comment (the evaluator runs it at triage), a "look for" (`guide_note` of kind
`look_for`, with the colour the configuration owner gives it) that a model reads a
submission's documents for (`app.guide.spotting`), or a note. This module says which
industry type and line a "look for" is about, and which "look for" passages a submission is
read against.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import activity
from app.enums import (
    ConfigKind,
    Decision,
    FlagColour,
    GuideNoteKind,
    Line,
    RuleOrigin,
    VersionStatus,
)
from app.guide import passages, upload
from app.models import ConfigVersion, GuideNote, GuidePassage, Rule, Submission, User
from app.rules.industry import Industry, industry_of
from app.rules.loader import industry_key, parse

ALL_INDUSTRIES = "all_industries"

# A column heading of the playbook's grid, as the line it is about (keys as
# `industry_key` writes them).
_LINE_HEADINGS: dict[str, Line] = {
    "general_liability": Line.GENERAL_LIABILITY,
    "auto": Line.COMMERCIAL_AUTO,
    "commercial_auto": Line.COMMERCIAL_AUTO,
    "workers_compensation": Line.WORKERS_COMPENSATION,
    "workers_comp": Line.WORKERS_COMPENSATION,
    "umbrella_excess": Line.EXCESS,
    "umbrella": Line.EXCESS,
    "excess": Line.EXCESS,
    "property": Line.PROPERTY,
}


@dataclass(frozen=True)
class Scope:
    """Which submissions a "look for" is read on. None means any."""

    industry_key: str | None
    line: Line | None


class _Passage(Protocol):
    @property
    def kind(self) -> Any: ...
    @property
    def context(self) -> str | None: ...


def scope_of(passage: _Passage | None) -> Scope:
    """The industry type and line a passage is about, from its cell's row and column
    headings (segment, industry type, line). A passage with no such
    headings (a sentence, or one named only in a rules file) is about every industry and
    line, so nothing it asks for goes unread."""
    if passage is None or not passage.context:
        return Scope(None, None)
    group = passages.group_of(passage.kind, passage.context)
    row = group.rsplit(passages.SEPARATOR, 1)[-1].strip() if group else ""
    key = industry_key(row) if row else ""
    column = passages.column_of(passage.kind, passage.context)
    line = _LINE_HEADINGS.get(industry_key(column)) if column else None
    return Scope(None if key in ("", ALL_INDUSTRIES) else key, line)


def current(db: Session, organisation_id: uuid.UUID) -> ConfigVersion | None:
    """The approved playbook version, if there is one."""
    found: ConfigVersion | None = db.scalar(
        select(ConfigVersion).where(
            ConfigVersion.organisation_id == organisation_id,
            ConfigVersion.kind == ConfigKind.PLAYBOOK,
            ConfigVersion.status == VersionStatus.APPROVED,
        )
    )
    return found


@dataclass(frozen=True)
class LookFor:
    note: GuideNote
    passage: GuidePassage | None
    scope: Scope


def look_fors(db: Session, version: ConfigVersion) -> list[LookFor]:
    """The confirmed "look for" passages of a version, in the playbook's order."""
    notes = db.scalars(
        select(GuideNote).where(
            GuideNote.organisation_id == version.organisation_id,
            GuideNote.version_id == version.id,
            GuideNote.kind == GuideNoteKind.LOOK_FOR,
            GuideNote.decision == Decision.CONFIRMED,
        )
    ).all()
    found = {
        p.id: p
        for p in db.scalars(
            select(GuidePassage).where(
                GuidePassage.id.in_({n.passage_id for n in notes if n.passage_id})
            )
        )
    }
    out = []
    for note in notes:
        passage = found.get(note.passage_id) if note.passage_id else None
        out.append(LookFor(note, passage, scope_of(passage)))
    return sorted(out, key=lambda x: (x.passage.ordinal if x.passage else 1 << 30, x.note.text))


def applies(look_for: LookFor, submission: Submission, industry: Industry | str) -> bool:
    """Whether a submission is read for this "look for": its industry type (when the
    passage names one, and the submission's is known) and a line it requests that a
    person has not dropped."""
    scope = look_for.scope
    if scope.line is not None:
        requested = set(submission.lines) - submission.dropped
        if scope.line.value not in requested:
            return False
    if scope.industry_key is not None:
        # With the industry type unknown, read for it: nothing is skipped by a guess.
        return not isinstance(industry, Industry) or industry.key == scope.industry_key
    return True


def for_submission(db: Session, submission: Submission, version: ConfigVersion) -> list[LookFor]:
    """The "look for" passages of `version` a submission is read against."""
    industry = industry_of(db, submission)
    return [x for x in look_fors(db, version) if applies(x, submission, industry)]


# -- the expected playbook, for the seed -------------------------------------------------------


def load_expected(
    db: Session, user: User, version: ConfigVersion, content: bytes, filename: str
) -> dict[str, int]:
    """Put the expected flags file's rules, look fors and notes on an uploaded playbook's
    passages, matched by cell, in place of drafting: the seed's playbook, as a person
    would load it. Everything arrives undecided, marked loaded, never as a model's.
    Raises `loader.LoadRefused` if the file is wrong, or `ValueError` when it names a cell
    the upload does not have."""
    if version.kind != ConfigKind.PLAYBOOK or version.status != VersionStatus.DRAFT:
        raise ValueError("Only a draft playbook takes the expected flags")
    parsed = parse(db, version.organisation_id, ConfigKind.PLAYBOOK, content)
    by_cell = {
        p.locator: p
        for p in db.scalars(select(GuidePassage).where(GuidePassage.version_id == version.id))
        if p.locator
    }

    def passage_id(reference: str | None) -> uuid.UUID | None:
        if reference is None:
            return None
        found = by_cell.get(reference)
        if found is None:
            raise ValueError(f"The playbook has no passage at {reference}")
        return found.id

    for ordinal, (rule, reference) in enumerate(parsed.rules, start=1):
        db.add(
            Rule(
                organisation_id=version.organisation_id,
                version_id=version.id,
                passage_id=passage_id(reference),
                ordinal=ordinal,
                name=rule.name,
                rule_set=rule.rule_set,
                applies_to=rule.applies_to,
                line=rule.line,
                conditions=rule.conditions,
                outcome=rule.outcome,
                message=rule.message,
                origin=RuleOrigin.LOADED,
                decision=Decision.UNDECIDED,
            )
        )
    notes: list[tuple[str | None, str, GuideNoteKind, FlagColour | None]] = [
        (r, t, GuideNoteKind.NOTE, None) for r, t in parsed.notes
    ] + [(r, t, GuideNoteKind.LOOK_FOR, c) for r, t, c in parsed.look_fors]
    for reference, text, kind, colour in notes:
        db.add(
            GuideNote(
                organisation_id=version.organisation_id,
                version_id=version.id,
                passage_id=passage_id(reference),
                text=text,
                kind=kind,
                colour=colour,
                origin=RuleOrigin.LOADED,
                decision=Decision.UNDECIDED,
            )
        )
    db.flush()
    counts = {
        "rules": len(parsed.rules),
        "notes": len(parsed.notes),
        "look_fors": len(parsed.look_fors),
    }
    # Drafting is done: what it would have written was loaded from the file instead.
    activity.record(
        db,
        organisation_id=version.organisation_id,
        action=upload.DRAFTED,
        subject_type="config_version",
        subject_id=version.id,
        summary=(
            f"Loaded {counts['rules']} rules, {counts['look_fors']} to look for and "
            f"{counts['notes']} notes from {filename} in place of drafting"
        ),
        user=user,
        details={
            "model": None,
            "prompt_version": None,
            "counts": counts,
            "file": filename,
            "loaded": True,
        },
        occurred_at=datetime.now(UTC),
    )
    return counts
