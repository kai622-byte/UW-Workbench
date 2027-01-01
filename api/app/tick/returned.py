"""What has come back to a file's underwriter (depth contract 15, F3).

News lasts until they open the file: the broker's answer to a wait, an email nobody waited
for, an AI check that ended, their own file triaged, a file given to them. It counts from the
later of their last opening and the last assignment, so nobody gets the news of a time before
the file was theirs. An AI check that lacks a part is work too: it stays after the opening,
until another check starts or the review ends.

A hand-off settles all that stood before it, as an opening does. After it a value that
somebody else changed is news as well, by the time of its own change.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import String, case, cast, func, or_, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from app.agent import kinds
from app.auth import cases
from app.clearance.wording import RESOLUTION_LABELS
from app.enums import (
    AgentRunStatus,
    AiCheckPart,
    ClearanceResolution,
    EmailLinkRole,
    EventKind,
    ScoreState,
    Stage,
)
from app.intake import notes
from app.models import (
    ActivityEvent,
    AgentRun,
    AiCheck,
    Document,
    EmailSubmission,
    Event,
    InboundEmail,
    Score,
    Submission,
    User,
)

Mark = dict[str, Any]
# Said of a file its underwriter has not looked at yet, until "nothing has moved" says more.
FIRST_LOOK = ("assigned", "ready", "missing")
# Work as well as news: it stays after the opening.
UNFINISHED = ("check_failed", "check_incomplete")


@dataclass
class Returned:
    # Marks as the picture keeps them, the newest first; `new` until the file is opened.
    marks: list[Mark] = field(default_factory=list)
    # The AI check at work: since when, and who started it if not the file's underwriter.
    running: dict[str, Any] | None = None
    assigned_at: datetime | None = None
    # Their last look at it: an opening, or the hand-off.
    looked: datetime | None = None


def _mark(kind: str, text: str, at: datetime, **more: Any) -> Mark:
    return {"kind": kind, "text": text, "new": True, "at": at.isoformat(), **more}


def when(mark: Mark) -> datetime:
    return datetime.fromisoformat(mark["at"])


def _failure(part: dict[str, Any], runs: dict[str, Any]) -> str | None:
    """How a part of a check ended, if it did not finish."""
    run = runs.get(part.get("run_id", ""))
    if run and run.status == AgentRunStatus.STOPPED_AT_CAP:
        return f"reached its limit of ${run.run_cap:.2f}"
    failed = run.status == AgentRunStatus.FAILED if run else part.get("state") == "failed"
    return "failed" if failed else None


def _ended(file: Submission, checks: list[AiCheck], runs: dict[str, Any], at: datetime) -> Mark:
    """How the AI check stands, as the file itself says it: each part as the last check that
    ran it left it. One that failed is missed only while something is, for an earlier result
    can stand."""
    from app.ai_check.check import WORDS  # it loads the queue, which loads this

    parts = {name: part for check in reversed(checks) for name, part in check.parts.items()}
    agents = kinds.agents_for(set(file.lines) - file.dropped)
    ways = {name: _failure(parts.get(name, {}), runs) for name in (*agents, AiCheckPart.PLAYBOOK)}
    failed = [f"{WORDS[name]} {way}" for name, way in ways.items() if way]
    unwritten = _failure(parts.get(AiCheckPart.SUMMARY, {}), runs) is not None
    if checks[0].gap and failed:
        if all(_failure(part, runs) for check in checks for part in check.parts.values()):
            return _mark("check_failed", "the AI check failed", at)
        words = _and([*failed, f"{WORDS['summary']} failed"] if unwritten else failed)
        return _mark("check_incomplete", "the AI check is not complete", at, parts=words)
    before = None if checks[0].score_before is None else str(checks[0].score_before)
    return _mark("check_done", "the AI check is done", at, before=before, unwritten=unwritten)


def _and(words: list[str]) -> str:
    *others, last = words
    return f"{', '.join(others)} and {last}" if others else last


def _reply(ended: list[Any], emails: dict[str, Any], seen: datetime) -> list[Mark]:
    """The broker's answers since `seen`, as one piece of news. An answer is there for them once
    its documents are read, which can be minutes after the wait ended; what it brought is not
    known once it is deleted."""
    came = []
    for row in sorted(ended, key=lambda row: row.Event.occurred_at):
        # Taken out, seen or not: an email that ended a wait is not said a second time.
        email = emails.pop(row.details.get("inbound_email_id", ""), None)
        at = max(row.Event.occurred_at, email.at) if email else row.Event.occurred_at
        if at > seen:
            came.append((at, row.details.get("asked"), email))
    if not came:
        return []
    things = list(dict.fromkeys(thing for _, thing, _ in came if thing))
    known = [email.documents for *_, email in came if email]
    # No number where a deleted one may have brought what the others did not.
    count = sum(known) if any(known) or len(known) == len(came) else None
    said = {"thing": _and(things) if things else None, "documents": count}
    return [_mark("reply", "the broker replied", max(at for at, *_ in came), **said)]


def _decided(
    db: Session, organisation_id: uuid.UUID, files: list[Submission], last: dict[Any, Any]
) -> dict[uuid.UUID, Mark]:
    """The last flag on each file that somebody else decided. About a file its underwriter may
    not open it says neither how nor by whom, as the log does."""
    from app.clearance import queries  # it loads the workflow, which loads this

    by_reader: dict[Any, dict[uuid.UUID, Any]] = defaultdict(dict)
    for file in files:
        if row := last.get((file.id, EventKind.CLEARANCE_FLAG_RESOLVED)):
            by_reader[file.assigned_underwriter_id][file.id] = row
    marks = {}
    for user_id, rows in by_reader.items():
        with cases.reader(db, db.get_one(User, user_id)) as reader:
            answers = {key: row.details for key, row in rows.items()}
            shown = queries.visible_answers(reader, organisation_id, answers)
        for key, row in rows.items():
            label = RESOLUTION_LABELS[ClearanceResolution(row.details["resolution"])]
            said = {"label": label, "by": row.name} if key in shown else {"label": None, "by": None}
            at = row.Event.occurred_at
            marks[key] = _mark("flag_decided", "a clearance flag was decided", at, **said)
    return marks


def _emails(came: list[Any]) -> Mark:
    """The emails nobody waited for, as one piece of news."""
    text = "an email arrived" if len(came) == 1 else f"{len(came)} emails arrived"
    documents = sum(email.documents for email in came)
    at = max(email.at for email in came)
    return _mark("email", text, at, emails=len(came), documents=documents)


def changed_since(
    file: Submission, after: datetime, *, others: bool = False
) -> list[dict[str, Any]]:
    """The last change since then of each value a decision read, the newest first. For
    `others`, only those that its underwriter did not make themselves."""
    values: dict[str, dict[str, Any]] = {}
    for change in sorted(notes.changes(file), key=when, reverse=True):
        theirs = change["user_id"] == str(file.assigned_underwriter_id)
        if when(change) > after and not (others and theirs):
            values.setdefault(change["field"], change)
    return list(values.values())


def _changed(file: Submission, after: datetime) -> list[Mark]:
    late = changed_since(file, after, others=True)
    at = late and when(late[0])
    return [_mark("changed", "changed since the hand-off", at, values=late)] if at else []


def _last_events(
    db: Session, organisation_id: uuid.UUID, ids: list[uuid.UUID]
) -> tuple[dict[tuple[uuid.UUID, EventKind], Any], dict[uuid.UUID, list[Any]]]:
    """The last of each kind on each file, with who did it and, for the coming to triage, what
    the score is and lacks. Beside it every answer of the broker that ended a wait, with what
    the log keeps of it."""
    theirs = Event.actor_user_id == Submission.assigned_underwriter_id
    triaged = (Event.kind == EventKind.TRIAGED) & (Submission.stage == Stage.TRIAGED)
    decided = (Event.kind == EventKind.CLEARANCE_FLAG_RESOLVED) & (
        Submission.stage == Stage.IN_REVIEW
    )
    lacks = Score.factors["missing"].label("lacks")
    answered = Event.measures.contains({"party": "broker", "ended_by": "reply"})
    each = case((Event.kind == EventKind.WAITING_ENDED, Event.id))
    last, answers = {}, defaultdict(list)
    for row in db.execute(
        select(Event, User.name, ActivityEvent.details, Score.state, lacks)
        .join(Submission, Submission.id == Event.submission_id)
        .outerjoin(User, User.id == Event.actor_user_id)
        .outerjoin(ActivityEvent, ActivityEvent.id == Event.activity_event_id)
        .outerjoin(Score, triaged & (Score.submission_id == Submission.id) & Score.is_current)
        .where(
            Event.organisation_id == organisation_id,
            Event.submission_id.in_(ids),
            (Event.kind == EventKind.ASSIGNED)
            | (Event.kind == EventKind.WAITING_ENDED) & answered
            | (Event.kind == EventKind.FILE_OPENED) & theirs
            | decided & (Event.actor_user_id != Submission.assigned_underwriter_id)
            | triaged,
        )
        .ext(distinct_on(Event.submission_id, Event.kind, each))
        .order_by(Event.submission_id, Event.kind, each, Event.occurred_at.desc(), Event.id.desc())
    ):
        if row.Event.kind == EventKind.WAITING_ENDED:
            answers[row.Event.submission_id].append(row)
        last[row.Event.submission_id, row.Event.kind] = row
    return last, answers


def _later_emails(
    db: Session, organisation_id: uuid.UUID, ids: list[uuid.UUID]
) -> dict[uuid.UUID, dict[str, Any]]:
    """The emails added to each file after the one that started it: when each was there to be
    seen, how many documents it brought for this file, and whether its underwriter knows of it."""
    # Read as columns: a restricted session hides an email somebody else uploaded
    # (`app.auth.cases`). Nothing of it is read but its times and who brought it.
    mail = InboundEmail.__table__.alias()
    # When a person placed it here, its papers were added or its answer ended a wait.
    placing = ("email.resolved", "submission.document_added", "submission.broker_replied")
    placed = select(func.max(ActivityEvent.occurred_at)).where(
        ActivityEvent.submission_id == Submission.id,
        ActivityEvent.action.in_(placing),
        (ActivityEvent.subject_id == mail.c.id)
        | (ActivityEvent.details["inbound_email_id"].astext == cast(mail.c.id, String)),
    )
    # When it was first read, to the last look at its values: a second reading is no news.
    read = select(func.min(ActivityEvent.occurred_at)).where(
        ActivityEvent.submission_id == Submission.id,
        ActivityEvent.subject_id == Document.id,
        ActivityEvent.action.in_(("document.extracted", "document.extraction_failed")),
    )
    at = func.coalesce(placed.scalar_subquery(), mail.c.created_at)
    # Whoever uploaded, forwarded or sorted it.
    knows = or_(
        mail.c.uploaded_by_user_id == User.id,
        mail.c.forwarded_by == func.lower(User.email),
        mail.c.reading["user_id"].astext == cast(User.id, String),
    )
    found: dict[uuid.UUID, dict[str, Any]] = defaultdict(dict)
    for row in db.execute(
        select(
            EmailSubmission.submission_id,
            mail.c.id,
            func.greatest(at, func.max(read.scalar_subquery())).label("at"),
            func.count(Document.id).label("documents"),
            func.coalesce(knows, False).label("known"),
        )
        .join(Submission, Submission.id == EmailSubmission.submission_id)
        .join(mail, mail.c.id == EmailSubmission.inbound_email_id)
        .join(User, User.id == Submission.assigned_underwriter_id)
        .outerjoin(
            Document,
            (Document.inbound_email_id == mail.c.id) & (Document.submission_id == Submission.id),
        )
        .where(
            Submission.organisation_id == organisation_id,
            Submission.id.in_(ids),
            mail.c.organisation_id == organisation_id,
            EmailSubmission.role == EmailLinkRole.FOLLOW_UP,
        )
        .group_by(EmailSubmission.submission_id, Submission.id, mail.c.id, User.id)
    ):
        found[row.submission_id][str(row.id)] = row
    return found


def returned(
    db: Session, organisation_id: uuid.UUID, files: list[Submission]
) -> dict[uuid.UUID, Returned]:
    """What has come back on each of these files to the underwriter it is assigned to."""
    ids = [s.id for s in files]
    last, answers = _last_events(db, organisation_id, ids)
    emails = _later_emails(db, organisation_id, ids)
    decided = _decided(db, organisation_id, files, last)
    checks: dict[uuid.UUID, list[AiCheck]] = defaultdict(list)
    names: dict[uuid.UUID, str] = {}
    for check, name in db.execute(
        select(AiCheck, User.name)
        .join(User, User.id == AiCheck.started_by_user_id)
        .where(
            AiCheck.organisation_id == organisation_id,
            AiCheck.submission_id.in_([s.id for s in files if s.stage == Stage.IN_REVIEW]),
        )
        .order_by(AiCheck.started_at.desc())
    ):
        checks[check.submission_id].append(check)
        names[check.id] = name
    of_checks = select(AgentRun.id, AgentRun.status, AgentRun.run_cap).where(
        AgentRun.organisation_id == organisation_id, AgentRun.submission_id.in_(list(checks))
    )
    runs = {str(run.id): run for run in db.execute(of_checks)}

    found = {}
    for file in files:
        out = found[file.id] = Returned()
        handed = file.stage == Stage.READY_FOR_RATING
        looks = [file.stage_entered_at] if handed else []
        if opened := last.get((file.id, EventKind.FILE_OPENED)):
            looks.append(opened.Event.occurred_at)
        out.looked = max(looks, default=None)
        first = []
        if given := last.get((file.id, EventKind.ASSIGNED)):
            at, giver = given.Event.occurred_at, given.Event.actor_user_id
            out.assigned_at = at
            if giver != file.assigned_underwriter_id and all(look < at for look in looks):
                by = given.name or "the assignment rule"
                first = [_mark("assigned", "assigned to you", at, by=by)]
            looks.append(at)
            # A rule gives a file only once it is triaged.
            came = last.get((file.id, EventKind.TRIAGED))
            if came and (at := came.Event.occurred_at) > max(looks):
                first = [_mark("ready", "ready for your decision", at)]
                if came.state == ScoreState.NEEDS_INFORMATION:
                    lacks = [v["label"] for v in came.lacks or [] if v["blocks_decline"]]
                    first = [_mark("missing", "information is missing", at, names=lacks)]
        # Without any of the three nothing is new: nobody knows since when it is theirs.
        seen = max(looks, default=datetime.max.replace(tzinfo=UTC))
        news = _reply(answers[file.id], emails[file.id], seen)
        news += [decided[file.id]] if file.id in decided else []
        if theirs := checks.get(file.id):
            check = theirs[0]
            by_other = check.started_by_user_id != file.assigned_underwriter_id
            starter = {"by": names[check.id]} if by_other else {}
            if check.finished_at is None:
                out.running = {"at": check.started_at.isoformat(), **starter}
            else:
                news.append(_ended(file, theirs, runs, check.finished_at) | starter)
        for mark in news:
            mark["new"] = when(mark) > seen
        news = [mark for mark in news if mark["new"] or mark["kind"] in UNFINISHED]
        news.sort(key=when, reverse=True)
        late = [email for email in emails[file.id].values() if email.at > seen and not email.known]
        marks = [*(_changed(file, seen) if handed else []), *news, *first]
        marks += [_emails(late)] if late else []
        out.marks = sorted(marks, key=lambda mark: not mark["new"])
    return found
