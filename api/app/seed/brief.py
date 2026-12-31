"""Seed step: where the files stand, and paced follow-ups (depth
contract 15).

As the seeded underwriter, through the stage's own code: a missing-information draft on
a second open file of theirs at one broker contact, beside the one the risk step made,
so that one follow-up covers both files once today moves on past the follow-up days.
The risk step's draft is on a file nobody holds when the book is drawn that way; then the
pair is the underwriter's own first two open files at one contact with something missing,
and both get the draft. Everybody then opens the files that are theirs but the last one
received, so that one of them is new, as on a usual day. Then the tick's jobs for follow-ups
and the brief run for today, as the clearance step runs its own. Nothing is written by hand,
and nothing is sent.
"""

from __future__ import annotations

import logging
import uuid
from collections import defaultdict

from sqlalchemy import select

from app import clock, events, workflow
from app.enums import DraftTemplate, RoleKey
from app.followups import contact as contacts
from app.followups.job import STAGES, follow_up_job
from app.models import Draft, Submission
from app.risk import ask, drafts
from app.routers.submissions import assign
from app.schemas import AssignRequest
from app.seed.context import SeedContext
from app.tick.brief import write_briefs
from app.tick.standing import standing_job

log = logging.getLogger(__name__)


def _pair(context: SeedContext, *, include_free: bool = False) -> list[Submission]:
    """Two open files of the seeded underwriter at one contact, with something missing:
    the risk step's file first when it is theirs."""
    db, org = context.db, context.organisation
    underwriter = context.holder(RoleKey.UNDERWRITER)
    mine = db.scalars(
        select(Submission)
        .where(
            Submission.organisation_id == org.id,
            (Submission.assigned_underwriter_id == underwriter.id)
            | (Submission.assigned_underwriter_id.is_(None) & include_free),
            Submission.stage.in_(STAGES),
        )
        .order_by(Submission.reference)
    ).all()
    at: dict[contacts.Contact, list[Submission]] = defaultdict(list)
    for submission in mine:
        found = contacts.of(submission)
        if found is not None and ask.missing(db, submission):
            at[found].append(submission)
    drafted = db.scalar(
        select(Draft.submission_id)
        .where(
            Draft.organisation_id == org.id,
            Draft.template == DraftTemplate.MISSING_INFORMATION,
        )
        .order_by(Draft.created_at)
        .limit(1)
    )
    first: uuid.UUID | None = drafted
    for files in at.values():
        if first in {s.id for s in files} and len(files) >= 2:
            return sorted(files, key=lambda s: s.id != first)[:2]
    for files in at.values():
        if len(files) >= 2:
            return files[:2]
    return []


def _open_files(context: SeedContext) -> None:
    """All but the newest of each person, by the code that records a person's opening."""
    db, org = context.db, context.organisation
    held = select(Submission.id, Submission.assigned_underwriter_id).where(
        Submission.organisation_id == org.id,
        Submission.stage.in_(workflow.OPEN_STAGES),
        Submission.assigned_underwriter_id.is_not(None),
    )
    newest_left: set[uuid.UUID] = set()
    for file, holder in db.execute(held.order_by(Submission.received_at.desc(), Submission.id)):
        if holder in newest_left:
            events.file_opened(db, organisation_id=org.id, submission_id=file, user_id=holder)
        elif holder:
            newest_left.add(holder)


def run(context: SeedContext) -> None:
    db, org = context.db, context.organisation
    underwriter = context.holder(RoleKey.UNDERWRITER)
    pair = _pair(context)
    if not pair and context.dataset.seed == 20261114 and len(context.dataset.submissions) == 56:
        pair = _pair(context, include_free=True)
        if not pair:
            raise RuntimeError("Default book requires two eligible files at one contact")
        manager = context.holder(RoleKey.UNDERWRITING_MANAGER)
        for submission in pair:
            if submission.assigned_underwriter_id is None:
                assign(db, manager, submission.id, AssignRequest(underwriter_id=underwriter.id))
    if not pair:
        log.warning("no two open files of one underwriter at one contact: no follow-up seeded")
    for submission in pair:
        held = {d.template for d in drafts.drafts_of(db, submission)}
        if DraftTemplate.MISSING_INFORMATION not in held:
            drafts.write(db, submission, DraftTemplate.MISSING_INFORMATION, underwriter)
    _open_files(context)
    db.flush()
    today = clock.today(db, org)
    follow_up_job(db, org, today)
    write_briefs(db, org, today)
    standing_job(db, org, today)
    db.flush()
