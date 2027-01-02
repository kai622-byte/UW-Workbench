"""The first view of the work queue, from the same marks as the brief (F2 to F6). Asking
marks nothing as seen; it only ends an AI check the workbench left when it stopped, as
opening the file does."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import clock
from app.ai_check import check
from app.clearance import holds
from app.enums import QueueTab, ScoreState, Stage, Tier, WaitingParty
from app.followups import numbers, switch
from app.followups.job import ordinal
from app.intake import notes
from app.models import Organisation, Submission, User
from app.queue import shapes, tabs
from app.rules.wording import _label
from app.schemas import QueueTabCount, SubmissionListItem
from app.tick import standing
from app.tick.brief import _capital
from app.tick.returned import UNFINISHED, when
from app.triage.score import whole


class NeedsYouFile(BaseModel):
    id: uuid.UUID
    reference: str
    insured: str | None
    stage: Stage
    group: str
    fresh: bool
    # On somebody else, and not past the day given: nothing for the reader to do but wait.
    waits: bool
    title: str
    text: str
    also: list[str]
    # What there is to do on it, by kind, and whether its underwriter has looked at it today:
    # "Next" leads to a file handed off for its work once a day.
    work: list[str]
    looked: bool
    # News stays until the file is opened; `at` is when it, or the running check, began.
    new: bool = False
    failed: bool = False
    running: bool = False
    at: datetime | None = None
    effective_date: date | None
    score: Decimal | None
    score_state: ScoreState | None
    score_label: str | None
    structure: int | None
    tier: Tier | None


class NeedsYou(BaseModel):
    on: bool
    today: date | None = None
    files: list[NeedsYouFile] = []
    tabs: list[QueueTabCount] = []
    unassigned: int = 0
    quiet_days: int = 0


# What is new comes before all of these.
_ORDER = (
    *UNFINISHED,
    "waits_on_you",
    "past_due",
    "clearance_flag",
    "red_flags",
    "attention",
    "follow_up_ready",
    "follow_ups_unanswered",
    "effective_soon",
    "nothing_moved",
)


def _day(day: date) -> str:
    return f"{day:%b} {day.day}"


def _wait(wait: dict[str, Any]) -> tuple[str, str, str]:
    thing = f" for {wait['thing']}" if wait["thing"] else ""
    since = _day(date.fromisoformat(wait["since"]))
    due = "due " + _day(date.fromisoformat(wait["due_on"])) if wait["due_on"] else "no date given"
    who = f"{wait['party_words']}{thing}"
    text = f"For {wait['thing']} · since {since}" if thing else f"Since {since}"
    return who, f"{text} · {due}", f"waiting on {who}, {due}"


def _count(n: int, what: str) -> str:
    return f"{n} {what}" if n == 1 else f"{n} {what}s"


def _score(file: SubmissionListItem, before: str | None) -> str:
    """The score after an AI check, beside the one before it."""
    if file.score_state == ScoreState.DECLINE_SUGGESTED:
        return "the guide still suggests declining"
    if file.score is None:
        return "no score yet: information is missing"
    now, was = whole(file.score), before and whole(Decimal(before))
    if was == now:
        return f"score still {now}"
    return f"score {was}, now {now}" if was else f"score now {now}"


def _news(file: SubmissionListItem, mark: dict[str, Any]) -> tuple[str, list[str]]:
    """What came back: the reason, and what came of it."""
    kept = file.score is not None
    stays = [f"the score of {whole(file.score)} stays preliminary"] if kept else []
    match mark["kind"]:
        case "changed":
            first, *more = mark["values"]
            words = f"{first['label']} {first['was']}, now {first['now']}"
            if more:
                words = f"{first['label']} and {_count(len(more), 'more value')}"
            return "Changed since the hand-off", [words, f"by {first['by'] or 'a document'}"]
        case "reply":
            said = [f"you waited for {mark['thing']}"] if mark["thing"] else []
            if count := mark["documents"]:
                said.append(f"{_count(count, 'document')} arrived")
            elif count == 0:
                said.append("an answer without a document")
            return "Broker replied", said
        case "email":
            count = mark["documents"]
            came = f"with {_count(count, 'document')}" if count else "no document for this file"
            return "Email arrived" if mark["emails"] == 1 else _capital(mark["text"]), [came]
        case "flag_decided":
            said = [mark["label"], f"by {mark['by']}"] if mark["label"] else []
            return "Clearance flag decided", said
        case "check_done":
            unwritten = ["the summary could not be written"] if mark["unwritten"] else []
            return "AI check done", [_score(file, mark["before"]), *unwritten]
        case "check_failed":
            return "AI check failed", stays
        case "check_incomplete":
            return "AI check not complete", [mark["parts"], *stays]
        case "ready":
            return "Ready for your decision", ["cleared and scored"]
        case "missing":
            names, more = mark["names"][:2], len(mark["names"]) - 2
            known = ", ".join(_label(name.split(" (")[0]) for name in names)
            known += f" and {more} more" if more > 0 else ""
            return "Information is missing", [f"not known yet: {known}"] if known else []
        case _:
            return "Assigned to you", [f"by {mark['by']}"]


def _reason(
    entry: dict[str, Any],
    file: SubmissionListItem,
    marks: list[dict[str, Any]],
    attention: str,
    decider: str,
    zone: ZoneInfo,
) -> tuple[str, str, list[str]]:
    wait = entry["wait"]
    also = [str(mark["text"]) for mark in marks[1:]]
    if wait and not {"waits_on_you", "past_due"} & {mark["kind"] for mark in marks}:
        also.append(_wait(wait)[2])
    if elsewhere := entry["flags_elsewhere"]:
        if not (marks or wait or entry["running"]):
            day = _day(datetime.fromisoformat(elsewhere).astimezone(zone).date())
            return "Waiting on a clearance decision", f"By {decider} · since {day}", []
        also.append("waiting on a clearance decision")
    if not marks:
        if running := entry["running"]:
            return "AI check running", f"Started by {running.get('by', 'you')}", also
        if entry["group"] == "waiting":
            return f"Waiting on {wait['party_words']}", _wait(wait)[1], also[1:]
        if entry["fresh"]:
            assigned = entry["assigned_at"] and datetime.fromisoformat(entry["assigned_at"])
            on = f" on {_day(assigned.astimezone(zone).date())}" if assigned else ""
            return "Not started yet", f"Assigned to you{on}", []
        if file.stage in (Stage.TRIAGED, Stage.IN_REVIEW):
            moved = datetime.fromisoformat(entry["last_moved"])
            title = "In review" if file.stage == Stage.IN_REVIEW else "To work"
            return title, f"Last change on {_day(moved.astimezone(zone).date())}", []
        title = "Ready for rating" if file.stage == Stage.READY_FOR_RATING else "Arriving"
        return title, f"Since {_day(file.stage_entered_at.astimezone(zone).date())}", []

    first = marks[0]
    words = str(first["text"])
    match first["kind"]:
        case "waits_on_you":
            return "Waiting on you", _wait(wait)[1], also
        case "past_due":
            who = _wait(wait)[0]
            return "Past its date", f"Waiting on {who} · {words}", also
        case "clearance_flag":
            return words, f"{_capital(entry['first_flag'])} · holds the hand-off", also
        case "red_flags":
            return words, f"Found by the AI check on {_day(date.fromisoformat(first['day']))}", also
        case "attention":
            return words, attention, also
        case "follow_up_ready":
            step = ordinal(entry["follow_up"]["step"])
            asked = _count(entry["follow_up"]["due"], "thing")
            text = f"The {step} follow-up to the broker · {asked} asked"
            return "Follow-up ready to copy", text, also
        case "follow_ups_unanswered":
            title, _, text = words.replace(" copied", "").partition(": ")
            return title.capitalize(), text.capitalize(), also
        case "effective_soon":
            if entry["days_to_effective"] < 0:
                return (
                    "Effective date passed",
                    words.removeprefix("the effective date passed "),
                    also,
                )
            return "Effective soon", words.capitalize(), also
        case "nothing_moved":
            text = words.removeprefix("nothing has moved ").capitalize()
            text += " · you have not opened it yet" if first.get("unopened") else ""
            return "Nothing has moved", text, also
        case kind:
            title, came = _news(file, first)
            by = first.get("by") if kind in ("check_done", *UNFINISHED) else None
            return title, _capital(" · ".join([*came, *([f"started by {by}"] if by else [])])), also


def needs_you(db: Session, user: User) -> NeedsYou:
    org = user.organisation_id
    if not switch.is_on(db, org):
        return NeedsYou(on=False)
    organisation = db.get_one(Organisation, org)
    context = standing.Context(
        organisation,
        clock.today(db, organisation),
        numbers.current(db, org),
        clock.zone(db, organisation),
    )
    mine = [Submission.organisation_id == org, Submission.assigned_underwriter_id == user.id]
    entries = standing.of_person(db, context, user.id)
    long_ago = datetime.now(UTC) - check.LEFT_AFTER
    old = any(e["running"] and when(e["running"]) < long_ago for e in entries)
    if old and check.reap_left(db, *mine):
        entries = standing.of_person(db, context, user.id)
    ids = [uuid.UUID(e["submission_id"]) for e in entries]
    conditions = [*mine, Submission.id.in_(ids)]
    page = shapes.submission_page(
        db, user, conditions, None, "reference", "asc", 1, max(1, len(ids)), total=len(ids)
    )
    files = {file.id: file for file in page.items}
    # The real day, for a look has the real time, also where an administrator has moved "today".
    today = clock.real_today(db, organisation)
    elsewhere = any(entry["flags_elsewhere"] for entry in entries)
    decider = holds.decider(db, org) if elsewhere else ""
    result = []
    for sid, entry in zip(ids, entries, strict=True):
        if sid not in files:
            continue
        file, wait = files[sid], entry["wait"]
        waits = bool(wait) and wait["party"] != WaitingParty.UNDERWRITER and not wait["late_days"]
        waits = waits or (bool(entry["flags_elsewhere"]) and not entry["decides_here"])
        marks = sorted(
            entry["marks"], key=lambda m: -1 if m.get("new") else _ORDER.index(m["kind"])
        )
        note = notes.on_screen(entry.get("first_note") or "unknown")
        title, text, also = _reason(entry, file, marks, note, decider, context.zone)
        if file.stage == Stage.READY_FOR_RATING and marks and not marks[0].get("new"):
            handed_on = file.stage_entered_at.astimezone(context.zone).date()
            also.append(f"handed off on {_day(handed_on)}")
        looked = entry["looked"] and datetime.fromisoformat(entry["looked"])
        result.append(
            NeedsYouFile(
                id=sid,
                reference=file.reference,
                insured=entry["insured"],
                stage=file.stage,
                group=entry["group"],
                fresh=entry["fresh"],
                waits=waits,
                title=title,
                text=text,
                also=also,
                work=[mark["kind"] for mark in marks if not mark.get("new")],
                looked=bool(looked) and looked.astimezone(context.zone).date() == today,
                new=bool(marks) and bool(marks[0].get("new")),
                failed=bool(marks) and marks[0]["kind"] in UNFINISHED,
                running=bool(entry["running"]),
                at=(marks[0] if marks else entry["running"] or {}).get("at"),
                effective_date=file.effective_date,
                score=file.score,
                score_state=file.score_state,
                score_label=file.score_label,
                structure=file.structure,
                tier=file.tier,
            )
        )
    unassigned = db.scalar(
        select(func.count())
        .select_from(Submission)
        .where(
            Submission.organisation_id == org,
            Submission.assigned_underwriter_id.is_(None),
            tabs.BY_KEY[QueueTab.TO_WORK].condition,
        )
    )
    return NeedsYou(
        on=True,
        today=today,
        files=result,
        tabs=shapes.tab_counts(db, mine),
        unassigned=unassigned or 0,
        quiet_days=context.settings.quiet_days,
    )
