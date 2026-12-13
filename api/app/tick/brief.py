"""Each person's brief for the day (depth contract DP16): the only notification channel.

Written by the tick from what the workbench already knows, worded by code. For each
active person: the submissions assigned to them that entered a stage, were answered by
the broker or had a flag spotted; and the versions waiting for their approval. An empty
day writes a brief that says so.

What happened is read from the event record since the person's previous brief was
written (or the day before, for a first brief). Writing the brief again for the same
day replaces its items and keeps when it was opened.

What stands (attention items, a wait on the broker, triaged work nobody has) is no
longer an item: it is in the standing picture (`app.tick.standing`, depth contract 15,
F2 to F4). What is new about it is said once (F9, `say_once`): a follow-up ready to copy,
follow-ups unanswered, a file nothing has moved on (once for each quiet spell), a wait
past its date, an effective date coming close. An item is found in the person's earlier
briefs by its kind and key, as `app.handoff.no_outcome` finds its own. None of them is
said while file status and follow-ups are switched off (depth contract 18).
"""

from __future__ import annotations

import uuid
from collections.abc import Collection
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import Text, and_, cast, func, or_, select, text
from sqlalchemy.orm import Session

from app.auth.permissions import Permission, has_permission
from app.enums import (
    ApprovalDecision,
    ConfigKind,
    EventKind,
    VersionStatus,
)
from app.followups import contact as contacts
from app.followups import switch
from app.followups.job import ordinal
from app.followups.records import files_of
from app.models import (
    ActivityEvent,
    Approval,
    Brief,
    ConfigVersion,
    Event,
    FollowUp,
    Organisation,
    Submission,
    User,
)

# The stages whose entry a person is told of, in words.
# Each item's line shows its submission's reference and insured; the sentence says the rest.
ENTERED: dict[EventKind, str] = {
    EventKind.EXTRACTED: "Read, and ready for clearance",
    EventKind.CLEARED: "Cleared",
    EventKind.TRIAGED: "Triaged",
    EventKind.MOVED_TO_REVIEW: "Moved to review",
    EventKind.COMPLETED: "Handed off ready for rating",
    EventKind.DECLINED: "Declined",
    EventKind.WITHDRAWN: "Withdrawn",
    EventKind.BLOCKED: "Blocked at clearance",
    EventKind.BOUND: "Bound",
    EventKind.LOST: "Lost",
}
KIND_WORDS = {
    ConfigKind.APPETITE_RULES: "appetite rules",
    ConfigKind.ENDORSEMENT_RULES: "endorsement rules",
    ConfigKind.SCORE_SETTINGS: "score settings",
}
MOST_UNASSIGNED = 20


def _item(
    kind: str, text: str, submission: Submission | None = None, **more: Any
) -> dict[str, Any]:
    item: dict[str, Any] = {"kind": kind, "text": text, **more}
    if submission is not None:
        item.update(
            submission_id=str(submission.id),
            reference=submission.reference,
            insured=submission.insured.legal_name,
        )
    return item


def items_for(
    db: Session,
    organisation: Organisation,
    user: User,
    as_of: date,
    since: datetime,
    *,
    until: datetime | None = None,
) -> list[dict[str, Any]]:
    """What the person's brief for `as_of` says, in order: their files, then approvals.
    The standing picture's items are added after it (`say_once`)."""
    found: list[dict[str, Any]] = []
    mine = {
        s.id: s
        for s in db.scalars(
            select(Submission).where(
                Submission.organisation_id == organisation.id,
                Submission.assigned_underwriter_id == user.id,
            )
        )
    }
    if mine:
        # An outcome may have happened days before it was entered. Keep its business
        # date on the item, but use the activity log to decide which brief first knew it.
        recorded = func.coalesce(ActivityEvent.occurred_at, Event.occurred_at)
        happened = db.scalars(
            select(Event)
            .outerjoin(
                ActivityEvent,
                and_(
                    ActivityEvent.id == Event.activity_event_id,
                    ActivityEvent.organisation_id == organisation.id,
                    ActivityEvent.action == "outcome.recorded",
                ),
            )
            .where(
                Event.organisation_id == organisation.id,
                Event.submission_id.in_(mine),
                recorded >= since,
                recorded < (until or datetime.now(UTC)),
                Event.kind.in_([*ENTERED, EventKind.WAITING_ENDED, EventKind.FLAG_SPOTTED]),
            )
            .order_by(Event.occurred_at)
        ).all()
        for event in happened:
            submission = mine[event.submission_id]  # type: ignore[index]
            if event.kind == EventKind.WAITING_ENDED:
                if event.measures.get("ended_by") != "reply":
                    continue
                text = "The broker replied"
                kind = "broker_replied"
            elif event.kind == EventKind.FLAG_SPOTTED:
                text = "A flag was spotted for the playbook, not yet confirmed"
                kind = "flag_spotted"
            else:
                text = ENTERED[event.kind]
                kind = "stage"
            found.append(
                _item(kind, text, submission, source="event", at=event.occurred_at.isoformat())
            )
    if has_permission(user.role_keys, Permission.CONFIG_APPROVE):
        pending = db.execute(
            select(ConfigVersion, Approval)
            .join(Approval, Approval.version_id == ConfigVersion.id)
            .where(
                ConfigVersion.organisation_id == organisation.id,
                ConfigVersion.status == VersionStatus.SUBMITTED,
                Approval.decision == ApprovalDecision.PENDING,
                Approval.submitted_by_user_id != user.id,
            )
            .order_by(Approval.submitted_at)
        ).all()
        for version, _approval in pending:
            words = KIND_WORDS.get(ConfigKind(version.kind), str(version.kind).replace("_", " "))
            found.append(
                _item(
                    "approval",
                    f"Version {version.number} of the {words} waits for your approval",
                    None,
                    source="approval",
                    version_id=str(version.id),
                )
            )
    return found


def write_brief(db: Session, organisation: Organisation, user: User, as_of: date) -> Brief:
    """The person's brief for `as_of`, written again if it exists (opened_at kept)."""
    previous = db.scalar(
        select(Brief)
        .where(Brief.user_id == user.id, Brief.for_date < as_of)
        .order_by(Brief.for_date.desc())
        .limit(1)
    )
    since = previous.written_at if previous else datetime.now(UTC) - timedelta(days=1)
    written_at = datetime.now(UTC)
    items = items_for(db, organisation, user, as_of, since, until=written_at)
    brief = db.scalar(select(Brief).where(Brief.user_id == user.id, Brief.for_date == as_of))
    if brief is None:
        brief = Brief(organisation_id=organisation.id, user_id=user.id, for_date=as_of)
        db.add(brief)
    brief.items = items
    brief.written_at = written_at
    db.flush()
    return brief


def write_briefs(db: Session, organisation: Organisation, as_of: date) -> dict[str, int]:
    """The tick's job: a brief for every active person, on a working day (DP16: Monday to
    Friday, no holiday calendar). A Saturday or Sunday writes none; Monday's brief takes
    in what happened since Friday's."""
    if as_of.weekday() >= 5:
        return {"briefs": 0, "items": 0, "not_a_working_day": 1}
    people = db.scalars(
        select(User).where(User.organisation_id == organisation.id, User.is_active)
    ).all()
    items = 0
    for user in people:
        items += len(write_brief(db, organisation, user, as_of).items)
    return {"briefs": len(people), "items": items}


def latest_for(db: Session, user_id: uuid.UUID, on_or_before: date) -> Brief | None:
    return db.scalar(
        select(Brief)
        .where(Brief.user_id == user_id, Brief.for_date <= on_or_before)
        .order_by(Brief.for_date.desc())
        .limit(1)
    )


# -- said once (depth contract 15, F9) ----------------------------------------------------

SAID_ONCE = (
    "follow_up_ready",
    "follow_ups_unanswered",
    "nothing_moved",
    "past_due",
    "effective_soon",
)


def without_said_once(items: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """A brief's items less the said-once ones: what stays while file status and
    follow-ups are switched off (depth contract 18, S4), the other jobs' items included."""
    return [i for i in items or [] if i.get("kind") not in SAID_ONCE]


def _said_before(db: Session, user: User, as_of: date) -> set[tuple[str, str]]:
    """The (kind, key) of every said-once item in the person's earlier briefs."""
    rows = db.execute(
        text(
            "SELECT DISTINCT item->>'kind', item->>'key' "
            "FROM brief, jsonb_array_elements(brief.items) AS item "
            "WHERE brief.user_id = :user_id AND brief.for_date < :as_of "
            "AND item->>'kind' = ANY(:kinds)"
        ),
        {"user_id": user.id, "as_of": as_of, "kinds": list(SAID_ONCE)},
    ).all()
    return {(kind, key) for kind, key in rows}


def _capital(words: str) -> str:
    return words[:1].upper() + words[1:]


def _from_standing(entry: dict[str, Any], kind: str, key: str, words: str) -> dict[str, Any]:
    return {
        "kind": kind,
        "text": words,
        "source": "standing",
        "key": key,
        "submission_id": entry["submission_id"],
        "reference": entry["reference"],
        "insured": entry["insured"],
    }


def say_once(
    db: Session,
    organisation: Organisation,
    user: User,
    brief: Brief,
    standing: dict[str, Any],
) -> int:
    """Add to `brief` what is new in the person's standing picture, each thing once: an
    item already in an earlier brief, by its kind and key, is not said again. Returns how
    many were added. Run again for the same day, it gives the same items. While file
    status and follow-ups are switched off it says none of them (depth contract 18, S3)."""
    if not switch.is_on(db, organisation.id):
        brief.items = without_said_once(brief.items)
        return 0
    said = _said_before(db, user, brief.for_date)
    found: list[dict[str, Any]] = []
    ready = db.scalars(
        select(FollowUp)
        .where(
            FollowUp.organisation_id == organisation.id,
            FollowUp.user_id == user.id,
            FollowUp.copied_at.is_(None),
            FollowUp.removed_at.is_(None),
        )
        .order_by(FollowUp.written_at)
    ).all()
    for follow_up in ready:
        files = files_of(db, follow_up)
        step = max((f.step for f in files), default=1)
        things = sum(len(f.items or []) for f in files)
        words = contacts.words(db, contacts.of_follow_up(follow_up))
        which = "A follow-up" if step == 1 else f"A {ordinal(step)} follow-up"
        found.append(
            {
                "kind": "follow_up_ready",
                "text": f"{which} to {words} is ready to copy: "
                f"{len(files)} {'file' if len(files) == 1 else 'files'}, "
                f"{things} {'thing' if things == 1 else 'things'} asked",
                "source": "follow-ups",
                "key": str(follow_up.id),
                "follow_up_id": str(follow_up.id),
                "step": step,
                # The files it covers, so a deleted email's file takes the line with it.
                "submission_ids": [str(f.submission_id) for f in files],
            }
        )
    for entry in standing.get("files", []):
        sid = entry["submission_id"]
        for mark in entry["marks"]:
            kind = mark["kind"]
            if kind == "follow_ups_unanswered":
                key = f"{sid}:{entry['last_copy']}"
                found.append(_from_standing(entry, kind, key, _capital(mark["text"])))
            elif kind == "nothing_moved":
                key = f"{sid}:{entry['last_moved']}"
                found.append(_from_standing(entry, kind, key, _capital(mark["text"])))
            elif kind == "past_due":
                wait = entry["wait"]
                asked = f" for {wait['thing']}" if wait["thing"] else ""
                words = f"Waiting on {wait['party_words']}{asked}: {mark['text']}"
                found.append(_from_standing(entry, kind, wait["id"], words))
            elif kind == "effective_soon":
                key = f"{sid}:{entry['effective_date']}"
                found.append(_from_standing(entry, kind, key, _capital(mark["text"])))
    new = [i for i in found if (i["kind"], i["key"]) not in said]
    kept = [i for i in (brief.items or []) if i.get("kind") not in SAID_ONCE]
    brief.items = [*kept, *new]
    return len(new)


# What one file adds to its underwriter's row of the team's files (F4); `to_copy`
# counts follow-ups, not files.
FILE_COUNTS = (
    "open",
    "needs_them",
    "on_the_broker",
    "nothing_moved",
    "past_a_date",
    "effective_soon",
    "unanswered",
)


def file_counts(entry: dict[str, Any]) -> dict[str, int]:
    """What one row of the standing picture adds to the team's counts."""
    kinds = {m["kind"] for m in entry["marks"]}
    return {
        "open": 1,
        "needs_them": int(entry["group"] == "needs_you"),
        "on_the_broker": int(bool(entry["wait"]) and entry["wait"]["party"] == "broker"),
        "nothing_moved": int("nothing_moved" in kinds),
        "past_a_date": int("past_due" in kinds),
        "effective_soon": int("effective_soon" in kinds),
        "unanswered": int("follow_ups_unanswered" in kinds),
    }


def forget_submissions(
    db: Session, organisation_id: uuid.UUID, submission_ids: Collection[uuid.UUID]
) -> int:
    """A deleted email took these submissions (`app.followups.forgetting`): every brief
    loses the items and the standing picture's rows that name them, and the team's files
    of the same days lose what those rows counted and the unassigned ones. Returns how
    many briefs changed."""
    gone = {str(i) for i in submission_ids}
    if not gone:
        return 0
    mentions = or_(
        *(
            or_(
                cast(Brief.items, Text).contains(sid),
                cast(Brief.standing, Text).contains(sid),
            )
            for sid in gone
        )
    )
    named = list(
        db.scalars(select(Brief).where(Brief.organisation_id == organisation_id, mentions))
    )
    # The rows taken out, by day and underwriter, to take off that day's team counts.
    taken: dict[tuple[date, str], list[dict[str, Any]]] = {}
    for brief in named:
        brief.items = [
            i
            for i in brief.items or []
            if i.get("submission_id") not in gone and not gone & set(i.get("submission_ids", []))
        ]
        standing = dict(brief.standing or {})
        if "files" in standing:
            files = [f for f in standing["files"] if f["submission_id"] not in gone]
            for f in standing["files"]:
                if f["submission_id"] in gone:
                    taken.setdefault((brief.for_date, str(brief.user_id)), []).append(f)
            standing["files"] = files
            standing["counts"] = {
                group: sum(1 for f in files if f["group"] == group)
                for group in (standing.get("counts") or {})
            }
            standing["unknown"] = {
                "effective_date": sum(1 for f in files if "effective_date" in f["unknown"])
            }
        brief.standing = standing
    days = {day for day, _ in taken} | {b.for_date for b in named}
    teams = (
        db.scalars(
            select(Brief).where(
                Brief.organisation_id == organisation_id,
                Brief.for_date.in_(days),
                Brief.standing.has_key("team"),
            )
        ).all()
        if days
        else []
    )
    changed = {b.id for b in named}
    for brief in teams:
        team = dict(brief.standing["team"])
        rows = []
        for row in team["underwriters"]:
            row = dict(row)
            for entry in taken.get((brief.for_date, row["user_id"]), []):
                for key, value in file_counts(entry).items():
                    row[key] -= value
            if row["open"] > 0:
                rows.append(row)
        ids = [i for i in team.get("unassigned_ids", []) if i not in gone]
        listed = [u for u in team["unassigned"] if u["submission_id"] not in gone]
        team.update(
            underwriters=rows,
            unassigned=listed,
            unassigned_ids=ids,
            unassigned_count=len(ids)
            if "unassigned_ids" in team
            else team["unassigned_count"] - (len(team["unassigned"]) - len(listed)),
        )
        brief.standing = {**brief.standing, "team": team}
        changed.add(brief.id)
    db.flush()
    return len(changed)
