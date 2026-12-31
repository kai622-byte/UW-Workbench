"""What the routes on spotted flags answer with (`app.routers.playbook`): each flag a
model spotted for the playbook, with the passage it rests on, the page and the words,
whether the words were found there, and what a person decided.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.enums import Decision, Evidence, FlagColour, GuideNoteKind, SpottedFlagStatus
from app.guide import playbook, spotting
from app.models import (
    ConfigVersion,
    Document,
    GuideNote,
    GuidePassage,
    OutsideDataResult,
    OutsideFinding,
    SpottedFlag,
    Submission,
    User,
)
from app.people import summaries
from app.schemas import UserSummary
from app.workflow.playbook import STAGES


class FlagPassageOut(BaseModel):
    id: uuid.UUID
    locator: str | None
    text: str
    context: str | None
    # The one sentence the model read for.
    look_for: str | None


class FlagOut(BaseModel):
    id: uuid.UUID
    status: SpottedFlagStatus
    evidence: Evidence
    # Whether it moves the score: its words were found on its page and nobody dismissed it.
    counts: bool
    # Red counts against the submission, green for it: its passage's colour (T13).
    colour: FlagColour
    statement: str
    quote: str
    page: int | None
    document_id: uuid.UUID | None
    document_filename: str | None
    outside_finding_id: uuid.UUID | None
    outside_finding_summary: str | None
    # The outside source is a synthetic stand-in (AGENTS.md: labelled synthetic on screen).
    outside_finding_synthetic: bool | None = None
    passage: FlagPassageOut
    version_id: uuid.UUID
    version_number: int
    is_current: bool
    model: str
    prompt_version: str
    spotted_at: datetime
    decided_by: UserSummary | None
    decided_at: datetime | None
    reason: str | None


class ReadingOut(BaseModel):
    at: datetime
    summary: str
    version_number: int | None


class FlagsOut(BaseModel):
    flags: list[FlagOut]
    last_reading: ReadingOut | None
    # The approved playbook's number, if there is one.
    current_version_number: int | None


def counts(flag: SpottedFlag) -> bool:
    return (
        flag.is_current
        and flag.evidence == Evidence.VERIFIED
        and flag.status != SpottedFlagStatus.DISMISSED
    )


def red_to_confirm(
    db: Session, organisation_id: uuid.UUID, files: list[Submission]
) -> dict[uuid.UUID, tuple[int, datetime]]:
    """Count only the document flags a person can still decide, with the latest reading."""
    rows = db.execute(
        select(SpottedFlag.submission_id, func.count(), func.max(SpottedFlag.created_at))
        .where(
            SpottedFlag.organisation_id == organisation_id,
            SpottedFlag.submission_id.in_([s.id for s in files if s.stage in STAGES]),
            SpottedFlag.document_id.is_not(None),
            SpottedFlag.is_current,
            SpottedFlag.evidence == Evidence.VERIFIED,
            SpottedFlag.colour == FlagColour.RED,
            SpottedFlag.status == SpottedFlagStatus.RECORDED,
        )
        .group_by(SpottedFlag.submission_id)
    )
    return {sid: (count, at) for sid, count, at in rows}


def flags_out(db: Session, user: User, submission: Submission) -> FlagsOut:
    rows = db.scalars(
        select(SpottedFlag)
        .where(
            SpottedFlag.organisation_id == submission.organisation_id,
            SpottedFlag.submission_id == submission.id,
        )
        .order_by(SpottedFlag.is_current.desc(), SpottedFlag.created_at, SpottedFlag.id)
    ).all()
    passages = {
        p.id: p
        for p in db.scalars(
            select(GuidePassage).where(
                GuidePassage.organisation_id == submission.organisation_id,
                GuidePassage.id.in_({f.passage_id for f in rows}),
            )
        )
    }
    look_fors = {
        (n.version_id, n.passage_id): n.text
        for n in db.scalars(
            select(GuideNote).where(
                GuideNote.organisation_id == submission.organisation_id,
                GuideNote.kind == GuideNoteKind.LOOK_FOR,
                GuideNote.decision == Decision.CONFIRMED,
                GuideNote.passage_id.in_({f.passage_id for f in rows}),
            )
        )
    }
    versions = {
        v.id: v
        for v in db.scalars(
            select(ConfigVersion).where(
                ConfigVersion.organisation_id == submission.organisation_id,
                ConfigVersion.id.in_({f.version_id for f in rows}),
            )
        )
    }
    documents = {
        d.id: d
        for d in db.scalars(
            select(Document).where(
                Document.organisation_id == submission.organisation_id,
                Document.id.in_({f.document_id for f in rows if f.document_id}),
            )
        )
    }
    findings = {
        f.id: f
        for f in db.scalars(
            select(OutsideFinding).where(
                OutsideFinding.id.in_({f.outside_finding_id for f in rows if f.outside_finding_id})
            )
        )
    }
    synthetic = {
        r.id: r.synthetic
        for r in db.scalars(
            select(OutsideDataResult).where(
                OutsideDataResult.organisation_id == submission.organisation_id,
                OutsideDataResult.id.in_({f.result_id for f in findings.values()}),
            )
        )
    }
    people = summaries(db, (f.decided_by_user_id for f in rows), submission.organisation_id)
    out = []
    for flag in rows:
        passage = passages[flag.passage_id]
        document = documents.get(flag.document_id) if flag.document_id else None
        finding = findings.get(flag.outside_finding_id) if flag.outside_finding_id else None
        out.append(
            FlagOut(
                id=flag.id,
                status=flag.status,
                evidence=flag.evidence,
                counts=counts(flag),
                colour=flag.colour,
                statement=flag.statement,
                quote=flag.quote,
                page=flag.page,
                document_id=flag.document_id,
                document_filename=document.filename if document else None,
                outside_finding_id=flag.outside_finding_id,
                outside_finding_summary=finding.summary if finding else None,
                outside_finding_synthetic=synthetic.get(finding.result_id) if finding else None,
                passage=FlagPassageOut(
                    id=passage.id,
                    locator=passage.locator,
                    text=passage.text,
                    context=passage.context,
                    look_for=look_fors.get((flag.version_id, flag.passage_id)),
                ),
                version_id=flag.version_id,
                version_number=versions[flag.version_id].number,
                is_current=flag.is_current,
                model=flag.model,
                prompt_version=flag.prompt_version,
                spotted_at=flag.created_at,
                decided_by=people.get(flag.decided_by_user_id) if flag.decided_by_user_id else None,
                decided_at=flag.decided_at,
                reason=flag.reason,
            )
        )
    last = spotting.last_reading(db, submission)
    read_under = None
    if last is not None and (last.details or {}).get("version_id"):
        found = db.scalar(
            select(ConfigVersion).where(
                ConfigVersion.id == uuid.UUID(last.details["version_id"]),
                ConfigVersion.organisation_id == submission.organisation_id,
            )
        )
        read_under = found.number if found else None
    current = playbook.current(db, submission.organisation_id)
    return FlagsOut(
        flags=out,
        last_reading=ReadingOut(
            at=last.occurred_at, summary=last.summary, version_number=read_under
        )
        if last
        else None,
        current_version_number=current.number if current else None,
    )
