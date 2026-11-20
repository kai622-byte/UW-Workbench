"""Each person's brief for the day (depth contract DP16): the only notification channel.

Written by the tick from what the workbench already knows, worded by code. For each
active person: the submissions assigned to them that entered a stage, need attention,
were answered by the broker, or have waited on the broker longer than the follow-up
days; the versions waiting for their approval; and, for a person who assigns work, the
triaged submissions nobody has. An empty day writes a brief that says so.

What happened is read from the event record since the person's previous brief was
written (or the day before, for a first brief). Writing the brief again for the same
day replaces its items and keeps when it was opened.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock
from app.auth.permissions import Permission, has_permission
from app.enums import (
    ApprovalDecision,
    ConfigKind,
    EventKind,
    Stage,
    VersionStatus,
    WaitingParty,
)
from app.models import (
    Approval,
    Brief,
    ConfigVersion,
    Event,
    Organisation,
    Submission,
    TickSettings,
    User,
    WaitingOn,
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


def _settings(db: Session, organisation: Organisation) -> TickSettings:
    settings = db.scalar(
        select(TickSettings).where(TickSettings.organisation_id == organisation.id)
    )
    if settings is None:
        settings = TickSettings(organisation_id=organisation.id)
        db.add(settings)
        db.flush()
    return settings


def _days(n: int) -> str:
    return "1 day" if n == 1 else f"{n} days"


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
    db: Session, organisation: Organisation, user: User, as_of: date, since: datetime
) -> list[dict[str, Any]]:
    """What the person's brief for `as_of` says, in order: their files, then approvals,
    then unassigned work."""
    settings = _settings(db, organisation)
    # The day being written, at the present time of day: when today moves several days at
    # once, each day's brief counts its waits from its own day.
    present = datetime.now(clock.zone(db, organisation))
    now = present.replace(year=as_of.year, month=as_of.month, day=as_of.day).astimezone(UTC)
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
        happened = db.scalars(
            select(Event)
            .where(
                Event.organisation_id == organisation.id,
                Event.submission_id.in_(mine),
                Event.occurred_at >= since,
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
            elif event.kind == EventKind.FLAG_SPOTTED:  # m5h-playbook
                text = "A flag was spotted for the playbook, not yet confirmed"
                kind = "flag_spotted"
            else:
                text = ENTERED[event.kind]
                kind = "stage"
            found.append(
                _item(kind, text, submission, source="event", at=event.occurred_at.isoformat())
            )
        for submission in sorted(mine.values(), key=lambda s: s.reference):
            if submission.attention and submission.stage not in (
                Stage.BOUND, Stage.LOST, Stage.DECLINED, Stage.WITHDRAWN, Stage.BLOCKED,
            ):  # fmt: skip
                count = len(submission.attention)
                found.append(
                    _item(
                        "attention",
                        f"{count} {'item needs' if count == 1 else 'items need'} attention",
                        submission,
                        source="attention",
                    )
                )
        overdue = now - timedelta(days=settings.follow_up_days)
        waits = db.scalars(
            select(WaitingOn).where(
                WaitingOn.submission_id.in_(mine),
                WaitingOn.ended_at.is_(None),
                WaitingOn.party == WaitingParty.BROKER,
                WaitingOn.since <= overdue,
            )
        ).all()
        for wait in sorted(waits, key=lambda w: w.since):
            submission = mine[wait.submission_id]
            days = (now - wait.since).days
            asked = f" for {wait.thing}" if wait.thing else ""
            found.append(
                _item(
                    "waiting",
                    f"Waited on the broker{asked} for {_days(days)}",
                    submission,
                    source="waiting",
                )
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
    if has_permission(user.role_keys, Permission.SUBMISSION_ASSIGN):
        unassigned = db.scalars(
            select(Submission)
            .where(
                Submission.organisation_id == organisation.id,
                Submission.stage == Stage.TRIAGED,
                Submission.assigned_underwriter_id.is_(None),
            )
            .order_by(Submission.reference)
        ).all()
        for submission in unassigned[:MOST_UNASSIGNED]:
            found.append(
                _item(
                    "unassigned",
                    "Triaged and assigned to nobody",
                    submission,
                    source="assignment",
                )
            )
        if len(unassigned) > MOST_UNASSIGNED:
            found.append(
                _item(
                    "unassigned_more",
                    f"And {len(unassigned) - MOST_UNASSIGNED} more triaged and assigned to nobody",
                    None,
                    source="assignment",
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
    items = items_for(db, organisation, user, as_of, since)
    brief = db.scalar(select(Brief).where(Brief.user_id == user.id, Brief.for_date == as_of))
    if brief is None:
        brief = Brief(organisation_id=organisation.id, user_id=user.id, for_date=as_of)
        db.add(brief)
    brief.items = items
    brief.written_at = datetime.now(UTC)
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
