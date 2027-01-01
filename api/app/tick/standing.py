"""Where the files stand (depth contract 15, F2 to F6): the tick's last job.

For each active person with a brief that day, `brief.standing.files`: one entry for each
open submission assigned to them, from received to ready for rating, with the stage and
its working days, the open wait, the effective date and the days to it, the ask items
still open, the follow-up step, the attention items, its marks and its group (F3). For a
person who holds `submission:assign`, `brief.standing.team`: the counts of F4 for each
underwriter with open files, and the triaged submissions assigned to nobody.

Every line is worded here by code from `waiting_on`, `ask_item`, `follow_up`, `draft`
and `event`; no model is asked. A value the file does not hold is "unknown" and counted.
Written with the brief and kept with it, so an earlier brief shows what stood that day;
the work queue stays the live view. Then the brief says once what is new about them
(`app.tick.brief.say_once`). Safe to run again for the same day.

While file status and follow-ups are switched off (depth contract 18, S3 and S8) it
writes an empty picture, marked switched off, and the brief says none of it.

The work queue asks the same rule at any moment of the day (`of_person`). So a mark says
what is true when it is asked, never what a job left behind: a follow-up prepared at night
is ready only while a step is still due and the contact is not held. A new reason also
takes a place in `_ORDER` and its words in `_reason` (`app/queue/needs_you.py`), with a
test that settles it through the app's own route and sees it go, and one against each
neighbour in `_ORDER`.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app import clock, events, workflow
from app.auth import cases
from app.auth.permissions import Permission, has_permission
from app.clearance import business_days, holds
from app.clearance.sanctions import ATTENTION as SANCTIONS
from app.clearance.sanctions import match_open
from app.enums import ActorType, DecisionKind, EventActor, EventKind, RoleKey, Stage, WaitingParty
from app.followups import contact as contacts
from app.followups import numbers, records, steps, switch
from app.followups.job import blocked_until, ordinal
from app.guide.flags import red_to_confirm
from app.intake import notes
from app.key_figures import days_to_effective  # K3a
from app.models import (
    ActivityEvent,
    Brief,
    ClearanceFinding,
    Event,
    FollowUp,
    FollowUpFile,
    Organisation,
    Role,
    Submission,
    TickSettings,
    User,
)
from app.tick import brief as briefs
from app.tick.returned import FIRST_LOOK, Returned, returned, when

# Something arriving for a file is movement, whoever brought it (F5).
ARRIVING = (
    EventKind.EMAIL_RECEIVED,
    EventKind.DOCUMENT_RECEIVED,
    EventKind.DELIVERY_RECEIVED,
    EventKind.ASK_ITEM_RECEIVED,
)
# A person's events that are no work on the file: it was opened, came to "To work", was given
# to somebody, or was scored again, as every file is at once. All but the first are movement.
NO_WORK = (EventKind.FILE_OPENED, EventKind.TRIAGED, EventKind.ASSIGNED, EventKind.SCORED)
# A file nothing moves on says so only before ready for rating (F5).
QUIET_STAGES = (Stage.EXTRACTED, Stage.CLEARED, Stage.TRIAGED, Stage.IN_REVIEW)
GROUPS = ("needs_you", "waiting", "moving")
MOST_UNASSIGNED = briefs.MOST_UNASSIGNED
_NUMBERS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven",
            8: "eight", 9: "nine", 10: "ten"}  # fmt: skip


def in_words(n: int) -> str:
    return _NUMBERS.get(n, str(n))


def _days(n: int, what: str = "day") -> str:
    return f"{n} {what}" if n == 1 else f"{n} {what}s"


def unanswered_words(limit: int) -> str:
    """ "two follow-ups copied, no reply: call the broker or close the file", the number
    in words from the setting (F7)."""
    copied = "one follow-up" if limit == 1 else f"{in_words(limit)} follow-ups"
    return f"{copied} copied, no reply: call the broker or close the file"


def _role_words(name: str) -> str:
    """A role's own name, as it reads after "the": "the underwriting manager", "the CUO"."""
    if len(name) > 1 and name[:2].isupper():
        return f"the {name}"
    return f"the {name[:1].lower()}{name[1:]}"


def party_words(db: Session, organisation_id: uuid.UUID, party: WaitingParty) -> str:
    """Who a file waits on, in words; a role's title is its record's name (AGENTS.md)."""
    role_for = {
        WaitingParty.MANAGER: RoleKey.UNDERWRITING_MANAGER,
        WaitingParty.CONFIGURATION_OWNER: RoleKey.CONFIGURATION_OWNER,
    }
    if party == WaitingParty.BROKER:
        return "the broker"
    if party == WaitingParty.UNDERWRITER:
        return "the underwriter"
    if party == WaitingParty.OUTSIDE_SOURCE:
        return "an outside source"
    role = db.scalar(
        select(Role).where(Role.organisation_id == organisation_id, Role.key == role_for[party])
    )
    return _role_words(role.name) if role else "unknown"


def last_movements(
    db: Session, submissions: list[Submission]
) -> tuple[dict[uuid.UUID, datetime], dict[uuid.UUID, datetime]]:
    """When something last moved on each file (F5): a person working on the file,
    something arriving, a reply or delivery ending a wait, or an import. Beside it, when a
    person last worked on it, for the files somebody has worked on."""
    ids = [s.id for s in submissions]
    if not ids:
        return {}, {}
    by_hand = and_(Event.actor_type == EventActor.PERSON, Event.kind.not_in(NO_WORK))
    rows = db.execute(
        select(
            Event.submission_id,
            func.max(Event.occurred_at),
            func.max(Event.occurred_at).filter(by_hand),
        )
        .where(
            Event.organisation_id == submissions[0].organisation_id,
            Event.submission_id.in_(ids),
            or_(
                and_(Event.actor_type == EventActor.PERSON, Event.kind != EventKind.FILE_OPENED),
                Event.actor_type == EventActor.IMPORT,
                Event.kind.in_(ARRIVING),
                and_(
                    Event.kind == EventKind.WAITING_ENDED,
                    Event.measures["ended_by"].astext.in_(("reply", "delivery")),
                ),
            ),
        )
        .group_by(Event.submission_id)
    ).all()
    found: dict[uuid.UUID, datetime] = {sid: at for sid, at, _ in rows if sid is not None}
    worked: dict[uuid.UUID, datetime] = {sid: at for sid, _, at in rows if sid and at}
    not_taken_away = ActivityEvent.action != "submission.unassigned"
    for sid, at, by in db.execute(
        select(
            ActivityEvent.submission_id,
            func.max(ActivityEvent.occurred_at),
            func.max(ActivityEvent.occurred_at).filter(not_taken_away),
        )
        .where(
            ActivityEvent.organisation_id == submissions[0].organisation_id,
            ActivityEvent.submission_id.in_(ids),
            ActivityEvent.actor_type == ActorType.USER,
            ActivityEvent.action.in_(events.FILE_WORK),
        )
        .group_by(ActivityEvent.submission_id)
    ):
        if sid is not None:
            found[sid] = max(at, found.get(sid, at))
            if by:
                worked[sid] = max(by, worked.get(sid, by))
    for submission in submissions:
        found.setdefault(submission.id, submission.received_at)
    return found, worked


def _ready_by_file(db: Session, org: uuid.UUID, ids: list[uuid.UUID]) -> dict[uuid.UUID, FollowUp]:
    """For each file, its underwriter's follow-up not yet copied that names it."""
    if not ids:
        return {}
    rows = db.execute(
        select(FollowUpFile.submission_id, FollowUp)
        .join(FollowUp, FollowUp.id == FollowUpFile.follow_up_id)
        .join(Submission, Submission.id == FollowUpFile.submission_id)
        .where(
            FollowUpFile.organisation_id == org,
            Submission.organisation_id == org,
            FollowUpFile.submission_id.in_(ids),
            FollowUp.organisation_id == org,
            records.readable(org),
            # Only the follow-up of the underwriter the file is assigned to now.
            FollowUp.user_id == Submission.assigned_underwriter_id,
            FollowUp.copied_at.is_(None),
            FollowUp.removed_at.is_(None),
        )
    ).all()
    return dict(rows)


@dataclass
class Context:
    organisation: Organisation
    as_of: date
    settings: TickSettings
    zone: ZoneInfo


def _effective(db: Session, submission: Submission, as_of: date) -> tuple[int | None, str]:
    # Counted from the tick's day, as the overview's key figure counts from today: one
    # function for both (depth contract 19, K3a).
    days = days_to_effective(db, submission, as_of)
    if days is None:
        return None, "effective date unknown"
    if days > 0:
        return days, f"effective in {_days(days)}"
    if days == 0:
        return 0, "effective today"
    return days, f"the effective date passed {_days(-days)} ago"


def file_entry(
    db: Session,
    context: Context,
    submission: Submission,
    file_steps: steps.FileSteps,
    moved_at: datetime,
    worked_at: datetime | None,
    ready: FollowUp | None,
    held_until: date | None,
    parties: dict[WaitingParty, str],
    red: tuple[int, datetime] | None,
    attention: int,
    came: Returned,
    flags: holds.Flags,
) -> dict[str, Any]:
    """One row of the standing picture: the values of F2, the marks and the group. A hand-off
    settles what called before it: after it a date, a wait or a follow-up calls only if it
    began later (F3)."""
    as_of, settings, zone = context.as_of, context.settings, context.zone
    unknown: list[str] = []
    # A decided flag is no news while another waits for somebody else: nothing to do yet.
    marks = [m for m in came.marks if not (flags.hidden and m["kind"] == "flag_decided")]
    handed = submission.stage_entered_at if submission.stage == Stage.READY_FOR_RATING else None
    handed_on = handed.astimezone(zone).date() if handed else date.min
    stage_days = business_days.between(submission.stage_entered_at.astimezone(zone).date(), as_of)
    parts = [f"{workflow.STAGE_LABELS[submission.stage]}, {_days(stage_days, 'working day')}"]

    wait = submission.waiting
    wait_out: dict[str, Any] | None = None
    if wait is None:
        parts.append("waiting on a clearance decision" if flags.hidden else "no wait recorded")
    else:
        since = wait.since.astimezone(zone).date()
        waited = max((as_of - since).days, 0)
        who = parties[wait.party]
        words = f"waiting on {who}" + (f" for {wait.thing}" if wait.thing else "")
        words += f", {_days(waited)}"
        late = (as_of - wait.due_on).days if wait.due_on and wait.due_on < as_of else None
        if wait.due_on is None:
            words += ", no date given"
        elif late:
            words += f", due {_days(late)} ago"
            if wait.due_on >= handed_on:
                marks.append({"kind": "past_due", "text": f"due {_days(late)} ago"})
        else:
            words += f", due {wait.due_on.day} {wait.due_on.strftime('%B')}"
        parts.append(words)
        wait_out = {
            "id": str(wait.id),
            "party": wait.party.value,
            "party_words": who,
            "thing": wait.thing,
            "since": since.isoformat(),
            "days": waited,
            "due_on": wait.due_on.isoformat() if wait.due_on else None,
            "late_days": late,
        }
        if wait.party == WaitingParty.UNDERWRITER and not (handed and wait.since < handed):
            marks.append({"kind": "waits_on_you", "text": "waiting on you"})

    # Nothing has moved (F5): before ready for rating, with no wait, or a wait with no
    # date on someone other than the broker.
    moved_on = moved_at.astimezone(zone).date()
    quiet = business_days.between(moved_on, as_of)
    quiet_applies = submission.stage in QUIET_STAGES and (
        wait is None or (wait.due_on is None and wait.party != WaitingParty.BROKER)
    )
    nothing_moved = quiet_applies and quiet >= settings.quiet_days
    if nothing_moved:
        words = f"nothing has moved for {_days(quiet, 'working day')}"
        looked = [mark for mark in marks if mark["kind"] not in FIRST_LOOK]
        unopened = {"unopened": True} if len(looked) < len(marks) and not came.looked else {}
        marks = [*looked, {"kind": "nothing_moved", "text": words, **unopened}]

    detail: list[str] = []
    open_asks = len(file_steps.items)
    if open_asks:
        detail.append(f"{_days(open_asks, 'thing')} asked")
    # Without the steps the hand-off settled: neither the list nor the brief offers them.
    settled = [i for i in file_steps.items if i.since and i.since <= handed_on]
    live = steps.FileSteps(submission, [i for i in file_steps.items if i not in settled])
    follow_up: dict[str, Any] = {"state": "none", "step": None, "copied_on": None,
                                 "follow_up_id": None, "text": None}  # fmt: skip
    if ready and live.step and (step := file_steps.step) and held_until is None:
        follow_up.update(
            state="ready",
            step=step,
            follow_up_id=str(ready.id),
            due=len(file_steps.due),
            text=f"the {ordinal(step)} follow-up is ready, not copied",
        )
        marks.append({"kind": "follow_up_ready", "text": "a follow-up is ready to copy"})
    elif live.unanswered:
        follow_up.update(
            state="unanswered",
            step=file_steps.copied,
            copied_on=file_steps.last_copy.isoformat() if file_steps.last_copy else None,
            text=unanswered_words(settings.follow_up_limit),
        )
    elif live.items:
        if live.step is not None and held_until is not None:
            text = (
                f"follow-up due, held until {held_until.day} {held_until.strftime('%B')}: "
                f"{_days(settings.broker_contact_days)} after the last to this contact"
            )
            state = "held"
        elif file_steps.copied:
            last = file_steps.last_copy
            text = f"the {ordinal(file_steps.copied)} follow-up copied" + (
                f" {last.day} {last.strftime('%B')}" if last else ""
            )
            state = "copied"
        else:
            text, state = "first follow-up not yet due", "not_due"
        follow_up.update(
            state=state,
            step=file_steps.copied or None,
            copied_on=file_steps.last_copy.isoformat() if file_steps.last_copy else None,
            text=text,
        )
    if follow_up["text"]:
        detail.append(str(follow_up["text"]))
    # Said whatever else the file waits for: a follow-up ready for one item does not hold
    # back that the others are unanswered.
    if live.unanswered:
        words = unanswered_words(settings.follow_up_limit)
        marks.append({"kind": "follow_ups_unanswered", "text": words})

    days_to, effective_words = _effective(db, submission, as_of)
    if days_to is None:
        unknown.append("effective_date")
    elif submission.stage != Stage.READY_FOR_RATING and days_to <= settings.effective_soon_days:
        marks.append({"kind": "effective_soon", "text": effective_words})
    detail.append(effective_words)

    if flags.about:
        text = f"{_days(len(flags.about), 'clearance flag')} to decide"
        marks.append({"kind": "clearance_flag", "text": text})
    if red:
        count, spotted = red
        marks.append(
            {
                "kind": "red_flags",
                "text": f"{_days(count, 'red flag')} to confirm",
                "day": spotted.astimezone(zone).date().isoformat(),
            }
        )
    if attention:
        marks.append(
            {
                "kind": "attention",
                "text": f"{attention} {'item needs' if attention == 1 else 'items need'} attention",
            }
        )
    if submission.insured is None or not submission.insured.legal_name:
        unknown.append("insured")

    if marks:
        group = "needs_you"
    elif (
        came.running
        or flags.hidden
        or (wait is not None and wait.party != WaitingParty.UNDERWRITER)
    ):
        group = "waiting"
    else:
        group = "moving"
    return {
        "submission_id": str(submission.id),
        "reference": submission.reference,
        "insured": submission.insured.legal_name if submission.insured else None,
        "stage": submission.stage.value,
        "stage_label": workflow.STAGE_LABELS[submission.stage],
        "stage_days": stage_days,
        "wait": wait_out,
        "effective_date": submission.effective_date.isoformat()
        if submission.effective_date
        else None,
        "days_to_effective": days_to,
        "open_asks": open_asks,
        "follow_up": follow_up,
        "attention": attention,
        "last_copy": file_steps.last_copy.isoformat() if file_steps.last_copy else None,
        "last_moved": moved_at.isoformat(),
        # Under "To work", and nobody has worked on it since it came there.
        "fresh": submission.stage == Stage.TRIAGED
        and not (worked_at and worked_at > submission.stage_entered_at),
        "quiet_days": quiet if quiet_applies else None,
        "marks": marks,
        "running": came.running,
        # Somebody else decides these: since when the oldest waits.
        "flags_elsewhere": flags.since.isoformat() if flags.hidden and flags.since else None,
        "assigned_at": came.assigned_at.isoformat() if came.assigned_at else None,
        "looked": came.looked.isoformat() if came.looked else None,
        "group": group,
        "line": " · ".join(parts),
        "detail": " · ".join(detail),
        "unknown": unknown,
    }


def _order(entry: dict[str, Any]) -> tuple[Any, ...]:
    """The groups; what is new first, the newest on top, but a file just given to the person
    with the work; an AI check at work before the other waits; in hand, a file not started
    first and one handed off last; then the soonest day, unknown last: when the wait is due
    for a file waiting on others, else the effective date. A stored brief of an earlier
    version does not say of a file whether it was started."""
    group, day, place = entry["group"], entry["effective_date"], (1, 0.0)
    news = next((mark for mark in entry["marks"] if mark.get("new")), None)
    if news and news["kind"] != "assigned":
        place = (0, -when(news).timestamp())
    elif group == "waiting":
        place = (0 if entry.get("running") else 1, 0)
        day = (entry["wait"] or {}).get("due_on")
    elif group == "moving" and not entry.get("fresh", True):
        place = (3 if entry["stage"] == Stage.READY_FOR_RATING else 2, 0)
    return GROUPS.index(group), *place, day or date.max.isoformat(), entry["reference"]


def picture(entries: list[dict[str, Any]], written_at: datetime) -> dict[str, Any]:
    """A person's files in the order of the work queue (F3)."""
    files = sorted(entries, key=_order)
    for entry in files:
        # A brief stays as it was written, and the paper that gave a value can be deleted.
        entry["marks"] = [{k: m[k] for k in m if k != "values"} for m in entry["marks"]]
    return {
        "written_at": written_at.isoformat(),
        "files": files,
        "counts": {g: sum(1 for e in files if e["group"] == g) for g in GROUPS},
        "unknown": {"effective_date": sum(1 for e in files if "effective_date" in e["unknown"])},
    }


def team(
    db: Session,
    organisation: Organisation,
    by_user: dict[uuid.UUID, list[dict[str, Any]]],
    ready_counts: dict[uuid.UUID, int],
) -> dict[str, Any]:
    """F4: counts only, one row for each underwriter with open files; and the triaged
    submissions assigned to nobody. It ranks nobody and scores nobody."""
    names: dict[uuid.UUID, str] = (
        {u.id: u.name for u in db.scalars(select(User).where(User.id.in_(list(by_user))))}
        if by_user
        else {}
    )
    rows: list[dict[str, Any]] = []
    for user_id, entries in by_user.items():
        row: dict[str, Any] = {"user_id": str(user_id), "name": names.get(user_id, "unknown")}
        row.update(dict.fromkeys(briefs.FILE_COUNTS, 0))
        for entry in entries:
            for key, value in briefs.file_counts(entry).items():
                row[key] += value
        row["to_copy"] = ready_counts.get(user_id, 0)
        rows.append(row)
    rows.sort(key=lambda r: str(r["name"]))
    unassigned = db.scalars(
        select(Submission)
        .where(
            Submission.organisation_id == organisation.id,
            Submission.stage == Stage.TRIAGED,
            Submission.assigned_underwriter_id.is_(None),
        )
        .order_by(Submission.reference)
    ).all()
    return {
        "underwriters": rows,
        "unassigned": [
            {
                "submission_id": str(s.id),
                "reference": s.reference,
                "insured": s.insured.legal_name if s.insured else None,
            }
            for s in unassigned[:MOST_UNASSIGNED]
        ],
        "unassigned_count": len(unassigned),
        # Every one by id, so a deleted email's file can be taken off the count.
        "unassigned_ids": [str(s.id) for s in unassigned],
    }


def _entries(
    db: Session, context: Context, person: uuid.UUID | None = None, only: uuid.UUID | None = None
) -> dict[uuid.UUID, list[dict[str, Any]]]:
    organisation, as_of = context.organisation, context.as_of
    query = select(Submission).where(
        Submission.organisation_id == organisation.id,
        Submission.stage.in_(workflow.OPEN_STAGES),
        Submission.assigned_underwriter_id.is_not(None),
    )
    if person is not None:
        query = query.where(Submission.assigned_underwriter_id == person)
    if only is not None:
        query = query.where(Submission.id == only)
    open_files = list(db.scalars(query.order_by(Submission.reference)))
    ids = [s.id for s in open_files]
    by_file = steps.file_steps(db, open_files, as_of, context.settings, context.zone)
    attention = notes.counted(db, open_files)
    moved, worked = last_movements(db, open_files)
    ready = _ready_by_file(db, organisation.id, ids)
    red = red_to_confirm(db, organisation.id, open_files)
    came = returned(db, organisation.id, open_files)
    in_review = [s for s in open_files if s.stage == Stage.IN_REVIEW]
    flags = holds.open_flags(db, in_review)
    by_reader: dict[uuid.UUID | None, list[ClearanceFinding]] = defaultdict(list)
    for file in in_review:
        by_reader[file.assigned_underwriter_id] += flags.get(file.id, [])
    known: dict[uuid.UUID, holds.Flags] = {}
    for user_id, theirs in by_reader.items():
        if theirs:
            underwriter = db.get_one(User, user_id)
            with cases.reader(db, underwriter) as reader:
                known |= holds.read(reader, underwriter, theirs)
    waits_on = {s.waiting.party for s in open_files if s.waiting}
    parties = {p: party_words(db, organisation.id, p) for p in waits_on}
    held: dict[tuple[uuid.UUID, contacts.Contact], date | None] = {}
    by_user: dict[uuid.UUID, list[dict[str, Any]]] = defaultdict(list)
    for submission in open_files:
        user_id = submission.assigned_underwriter_id
        assert user_id is not None
        notes_here, flagged = attention[submission.id], known.get(submission.id, holds.Flags())
        if submission.id in known:
            # The open flag says what the changed value may have undone.
            notes_here = [n for n in notes_here if n.get("decision") != DecisionKind.CLEARANCE]
        found = contacts.of(submission) if by_file[submission.id].step is not None else None
        until = None
        if found is not None:
            key = (user_id, found)
            if key not in held:
                day = blocked_until(
                    db, organisation.id, user_id, found, context.settings, context.zone
                )
                held[key] = day if day is not None and as_of < day else None
            until = held[key]
        by_user[user_id].append(
            file_entry(
                db,
                context,
                submission,
                by_file[submission.id],
                moved[submission.id],
                worked.get(submission.id),
                ready.get(submission.id),
                until,
                parties,
                red.get(submission.id),
                len(notes_here),
                came[submission.id],
                flagged,
            )
        )
        if only is not None:
            entry = by_user[user_id][-1]
            entry["held_until"] = until
            # The file's own page offers it after a hand-off too.
            if until is None and by_file[submission.id].step is not None:
                entry["prepared"] = ready.get(submission.id)
        if person is not None:
            # Not kept with the brief: they name a paper, or another insured.
            by_user[user_id][-1]["first_note"] = notes_here[0]["message"] if notes_here else None
            by_user[user_id][-1]["first_flag"] = next(iter(flagged.about), None)
            # Before a flag that waits on somebody else: a flag or a match of their own.
            by_user[user_id][-1]["decides_here"] = bool(flagged.about) or (
                flagged.hidden > 0
                and any(n.get("code") == SANCTIONS for n in notes_here)
                and match_open(submission)
            )
    return by_user


def follow_up(
    db: Session, user: User, file: Submission
) -> tuple[FollowUp | None, date | None, int | None]:
    """Ask the live list for just this file, including a hold even if another step ran out."""
    org = user.organisation_id
    if file.assigned_underwriter_id != user.id or not switch.is_on(db, org):
        return None, None, None
    settings = numbers.current(db, org)
    context = Context(
        db.get_one(Organisation, org), clock.today(db, org), settings, clock.zone(db, org)
    )
    for entry in _entries(db, context, user.id, file.id).get(user.id, []):
        if day := entry["held_until"]:
            return None, day, settings.broker_contact_days
        return entry.get("prepared"), None, None
    return None, None, None


def follow_up_ready(db: Session, user: User, file: Submission) -> bool:
    if file.assigned_underwriter_id != user.id or not has_permission(
        user.role_keys, Permission.SUBMISSION_NOTE
    ):
        return False
    if not _ready_by_file(db, user.organisation_id, [file.id]):
        return False
    return follow_up(db, user, file)[0] is not None


def of_person(db: Session, context: Context, person: uuid.UUID) -> list[dict[str, Any]]:
    return sorted(_entries(db, context, person).get(person, []), key=_order)


def _gather(
    db: Session, organisation: Organisation, as_of: date
) -> tuple[dict[uuid.UUID, list[dict[str, Any]]], dict[uuid.UUID, int]]:
    context = Context(
        organisation, as_of, numbers.current(db, organisation.id), clock.zone(db, organisation)
    )
    by_user = _entries(db, context)
    ready_counts = {user: len(briefs.ready_files(entries)) for user, entries in by_user.items()}
    return by_user, ready_counts


def _switch_stamp(db: Session, organisation_id: uuid.UUID) -> tuple[Any, ...] | None:
    """When the tick's settings row last changed, and the switch: read as columns."""
    row = db.execute(
        select(TickSettings.updated_at, TickSettings.standing_and_follow_ups).where(
            TickSettings.organisation_id == organisation_id
        )
    ).one_or_none()
    return tuple(row) if row is not None else None


def standing_job(db: Session, organisation: Organisation, as_of: date) -> dict[str, int]:
    """Tick job (`JOBS`, the last): the standing picture in each brief written today,
    then what is new about it, said once. The picture is gathered first; it is written
    under the follow-up lock, with the switch read again there, so a change of the switch
    is never half seen (depth contract 18, S5 and S6) and copies wait only for the write."""
    if as_of.weekday() >= 5:
        return {"pictures": 0, "not_a_working_day": 1}
    if (
        db.scalar(
            select(Brief.id)
            .where(Brief.organisation_id == organisation.id, Brief.for_date == as_of)
            .limit(1)
        )
        is None
    ):
        return {"pictures": 0}
    # The switch's row as it stood before gathering: if it changed by the time the lock is
    # held (an off and an on meanwhile), the picture is gathered again under the lock.
    stamp = _switch_stamp(db, organisation.id)
    gathered = _gather(db, organisation, as_of) if switch.is_on(db, organisation.id) else None
    records.lock(db, organisation.id)
    if _switch_stamp(db, organisation.id) != stamp:
        gathered = None
    written = switch.todays_briefs(db, organisation.id, as_of)
    if not written:
        return {"pictures": 0}
    if not switch.is_on(db, organisation.id):
        for brief in written:
            switch.leave_out(brief)
        db.flush()
        return {"pictures": 0, "switched_off": 1}
    by_user, ready_counts = gathered or _gather(db, organisation, as_of)
    the_team: dict[str, Any] | None = None
    now = datetime.now(UTC)
    said = 0
    for brief in written:
        user = db.get(User, brief.user_id)
        if user is None or not user.is_active:
            continue
        standing = picture(by_user.get(user.id, []), now)
        if has_permission(user.role_keys, Permission.SUBMISSION_ASSIGN):
            if the_team is None:
                the_team = team(db, organisation, by_user, ready_counts)
            standing["team"] = the_team
        brief.standing = standing
        said += briefs.say_once(db, organisation, user, brief, standing)
    db.flush()
    return {"pictures": len(written), "said": said}
