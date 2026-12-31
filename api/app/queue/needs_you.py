"""The first view of the work queue, from the same marks as the brief (F2 to F6)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import clock
from app.enums import EventKind, QueueTab, ScoreState, Stage, Tier
from app.followups import numbers, switch
from app.followups.job import ordinal
from app.models import Event, Organisation, Submission, User
from app.queue import shapes, tabs
from app.schemas import QueueTabCount, SubmissionListItem
from app.tick import standing


class NeedsYouFile(BaseModel):
    id: uuid.UUID
    reference: str
    insured: str | None
    stage: Stage
    group: str
    title: str
    text: str
    also: list[str]
    effective_date: date | None
    score: Decimal | None
    score_state: ScoreState | None
    score_label: str | None
    structure: int | None
    tier: Tier | None


class NeedsYou(BaseModel):
    on: bool
    files: list[NeedsYouFile] = []
    tabs: list[QueueTabCount] = []
    unassigned: int = 0
    quiet_days: int = 0


_ORDER = (
    "waits_on_you",
    "past_due",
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


def _reason(
    entry: dict[str, Any],
    file: SubmissionListItem,
    attention: str,
    assigned: datetime | None,
    zone: ZoneInfo,
) -> tuple[str, str, list[str]]:
    wait = entry["wait"]
    marks = {m["kind"]: m for m in entry["marks"]}
    if not marks:
        if wait:
            return f"Waiting on {wait['party_words']}", _wait(wait)[1], []
        if file.stage == Stage.TRIAGED:
            when = f" on {_day(assigned.astimezone(zone).date())}" if assigned else ""
            return "Not started yet", f"Assigned to you{when}", []
        if file.stage == Stage.IN_REVIEW:
            moved = datetime.fromisoformat(entry["last_moved"])
            return "In review", f"Last change on {_day(moved.astimezone(zone).date())}", []
        title = "Ready for rating" if file.stage == Stage.READY_FOR_RATING else "Arriving"
        return title, f"Since {_day(file.stage_entered_at.astimezone(zone).date())}", []

    first, *rest = [marks[k] for k in _ORDER if k in marks]
    also = [str(mark["text"]) for mark in rest]
    if wait and not ("waits_on_you" in marks or "past_due" in marks):
        also.append(_wait(wait)[2])
    words = str(first["text"])
    match first["kind"]:
        case "waits_on_you":
            return "Waiting on you", _wait(wait)[1], also
        case "past_due":
            who = _wait(wait)[0]
            return "Past its date", f"Waiting on {who} · {words}", also
        case "red_flags":
            return words, f"Found by the AI check on {_day(date.fromisoformat(first['day']))}", also
        case "attention":
            return words, attention, also
        case "follow_up_ready":
            step = ordinal(entry["follow_up"]["step"])
            count = entry["follow_up"]["due"]
            asked = "1 thing" if count == 1 else f"{count} things"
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
        case _:
            return "Nothing has moved", words.removeprefix("nothing has moved ").capitalize(), also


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
    entries = standing.of_person(db, context, user.id)
    mine = [Submission.organisation_id == org, Submission.assigned_underwriter_id == user.id]
    ids = [uuid.UUID(e["submission_id"]) for e in entries]
    conditions = [*mine, Submission.id.in_(ids)]
    page = shapes.submission_page(
        db, user, conditions, None, "reference", "asc", 1, max(1, len(ids)), total=len(ids)
    )
    files = {file.id: file for file in page.items}
    attention: dict[uuid.UUID, str | None] = dict(
        db.execute(
            select(Submission.id, Submission.attention[0]["message"].astext).where(*conditions)
        ).all()
    )
    assigned = dict(
        db.execute(
            select(Event.submission_id, func.max(Event.occurred_at))
            .where(
                Event.organisation_id == org,
                Event.submission_id.in_(ids),
                Event.kind == EventKind.ASSIGNED,
                Event.measures["to_user_id"].astext == str(user.id),
            )
            .group_by(Event.submission_id)
        ).all()
    )
    result = []
    for sid, entry in zip(ids, entries, strict=True):
        if sid not in files:
            continue
        file = files[sid]
        title, text, also = _reason(
            entry, file, attention.get(sid) or "unknown", assigned.get(sid), context.zone
        )
        result.append(
            NeedsYouFile(
                id=sid,
                reference=file.reference,
                insured=entry["insured"],
                stage=file.stage,
                group=entry["group"],
                title=title,
                text=text,
                also=also,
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
        files=result,
        tabs=shapes.tab_counts(db, mine),
        unassigned=unassigned or 0,
        quiet_days=context.settings.quiet_days,
    )
