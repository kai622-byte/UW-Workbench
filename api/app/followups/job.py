"""The tick's follow-up job (depth contract 15, F7 and F8): for each underwriter and
broker contact, at most one follow-up not yet copied, naming every open file of theirs at
that contact with ask items due, under one greeting and one sign-off. Written by code; no
model is asked and nothing is sent.

None is prepared within `broker_contact_days` of the last follow-up that underwriter
copied to that contact; what falls due meanwhile joins the next. One not yet copied is
written again when its text would differ, and withdrawn when nothing is due any more.
Every uncopied follow-up is visited as well as every underwriter and contact with items
due, so one whose files moved to another underwriter or were answered is written again
or withdrawn the same day. Safe to run again for the same day.

While file status and follow-ups are switched off (depth contract 18, S3 and S8) it
prepares none and withdraws every follow-up not yet copied; what arrived is still ticked
off, and the copies still count (S7).
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app import activity, clock
from app.enums import ActorType, Stage
from app.followups import contact as contacts
from app.followups import numbers, records, steps, switch
from app.followups.contact import Contact
from app.followups.records import Planned
from app.models import AskItem, FollowUp, Organisation, Submission, TickSettings, User
from app.risk import ask

ACTOR = "follow-ups"
# A file has follow-ups from extracted to ready for rating (F2, F8).
STAGES = (
    Stage.EXTRACTED,
    Stage.CLEARED,
    Stage.TRIAGED,
    Stage.IN_REVIEW,
    Stage.READY_FOR_RATING,
)
_ORDINALS = {1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth"}


def ordinal(n: int) -> str:
    return _ORDINALS.get(n, f"{n}th")


def _asked(item: AskItem) -> str:
    day = item.asked_on
    return f" (asked {day.day} {day.strftime('%B')})" if day else ""


def body(db: Session, user: User | None, contact: Contact, planned: list[Planned]) -> str:
    """One text to one contact: one greeting, each file by insured and reference with
    each item and the date it was asked, one sign-off."""
    names = "; ".join(
        f"{p.submission.insured.legal_name} ({p.submission.reference})" for p in planned
    )
    again = any(p.step > 1 for p in planned)
    lead = (
        "Following up again on our earlier requests: we are still missing the following."
        if again
        else "Following up on our earlier requests: we are still missing the following."
    )
    blocks = [
        "\n".join(
            [f"{p.submission.insured.legal_name} ({p.submission.reference})"]
            + [f"- {ask.words(p.submission, item)}{_asked(item)}" for item in p.items]
        )
        for p in planned
    ]
    sign = f"Kind regards,\n{user.name}" if user else "Kind regards,"
    return "\n\n".join(
        [
            f"Subject: Following up: {names}",
            contacts.greeting(db, contact),
            lead,
            *blocks,
            "Thank you for your help.",
            sign,
        ]
    )


def blocked_until(
    db: Session,
    organisation_id: uuid.UUID,
    user_id: uuid.UUID,
    contact: Contact,
    settings: TickSettings,
    zone: ZoneInfo,
) -> date | None:
    """The first day a follow-up to the contact may be prepared again, when that
    underwriter copied one within `broker_contact_days`; else None."""
    last = steps.last_copy_to(db, organisation_id, user_id, contact, zone)
    if last is None:
        return None
    return last + timedelta(days=settings.broker_contact_days)


def files_at(
    db: Session, organisation_id: uuid.UUID, user_id: uuid.UUID, contact: Contact
) -> list[Submission]:
    """The underwriter's open files at the contact, by reference."""
    return list(
        db.scalars(
            select(Submission)
            .where(
                Submission.organisation_id == organisation_id,
                Submission.assigned_underwriter_id == user_id,
                Submission.stage.in_(STAGES),
                contacts.submissions_at(contact),
            )
            .order_by(Submission.reference)
        )
    )


def plan(
    db: Session,
    organisation_id: uuid.UUID,
    user_id: uuid.UUID,
    contact: Contact,
    as_of: date,
    settings: TickSettings,
    zone: ZoneInfo,
) -> list[Planned]:
    """What a follow-up from the underwriter to the contact names on `as_of`: nothing
    within the week of the last copy, else each open file with items due."""
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        return []
    until = blocked_until(db, organisation_id, user_id, contact, settings, zone)
    if until is not None and as_of < until:
        return []
    found = files_at(db, organisation_id, user_id, contact)
    by_file = steps.file_steps(db, found, as_of, settings, zone)
    planned: list[Planned] = []
    for submission in found:
        state = by_file[submission.id]
        step = state.step
        if step is not None:
            planned.append(Planned(submission, step, [i.item for i in state.due]))
    return planned


def due_now(db: Session, follow_up: FollowUp) -> list[Planned]:
    org = follow_up.organisation_id
    return plan(
        db,
        org,
        follow_up.user_id,
        contacts.of_follow_up(follow_up),
        clock.today(db, org),
        numbers.current(db, org),
        clock.zone(db, org),
    )


def ready_for(
    db: Session, organisation_id: uuid.UUID, user_id: uuid.UUID, contact: Contact
) -> FollowUp | None:
    """The follow-up not yet copied for the underwriter and contact, locked."""
    return db.scalar(
        select(FollowUp)
        .where(
            FollowUp.organisation_id == organisation_id,
            FollowUp.user_id == user_id,
            FollowUp.copied_at.is_(None),
            FollowUp.removed_at.is_(None),
            contacts.follow_ups_at(contact),
        )
        .with_for_update()
    )


def record_change(db: Session, follow_up: FollowUp, change: str, files: int, summary: str) -> None:
    """Log a change to a follow-up not yet copied, by the tick or a deleted email."""
    activity.record(
        db,
        organisation_id=follow_up.organisation_id,
        action="follow_up.prepared",
        subject_type="follow_up",
        subject_id=follow_up.id,
        summary=summary,
        actor_type=ActorType.SYSTEM,
        actor_label=ACTOR,
        details={"change": change, "files": files, "user_id": str(follow_up.user_id)},
    )


def prepare(
    db: Session,
    organisation_id: uuid.UUID,
    user_id: uuid.UUID,
    contact: Contact,
    as_of: date,
    settings: TickSettings,
    zone: ZoneInfo,
) -> tuple[str, FollowUp | None]:
    """Bring the underwriter's follow-up to the contact up to date for `as_of`: written,
    rewritten, withdrawn, unchanged or none. The caller holds the follow-up lock."""
    ready = ready_for(db, organisation_id, user_id, contact)
    planned = plan(db, organisation_id, user_id, contact, as_of, settings, zone)
    words = contacts.words(db, contact)
    if not planned:
        if ready is None:
            return "none", None
        record_change(db, ready, "withdrawn", 0, f"Follow-up to {words} withdrawn: nothing is due")
        records.withdraw(db, ready)
        return "withdrawn", None
    text = body(db, db.get(User, user_id), contact, planned)
    files = len(planned)
    if ready is None:
        made = records.write(db, organisation_id, user_id, contact, planned, text)
        record_change(
            db, made, "written", files, f"Follow-up to {words} prepared, covering {files} files"
        )
        return "written", made
    if records.signature_of(db, ready) == records.signature(planned) and ready.body == text:
        return "unchanged", ready
    records.rewrite(db, ready, planned, text)
    record_change(
        db, ready, "rewritten", files, f"Follow-up to {words} written again, covering {files} files"
    )
    return "rewritten", ready


def follow_up_job(db: Session, organisation: Organisation, as_of: date) -> dict[str, int]:
    """Tick job (`JOBS`): what arrived is ticked off first, then each underwriter's
    follow-up to each contact is brought up to date; while switched off, every one not
    yet copied is withdrawn and none is prepared."""
    records.lock(db, organisation.id)
    settings = numbers.current(db, organisation.id)
    zone = clock.zone(db, organisation)
    asked = db.scalars(
        select(Submission)
        .where(
            Submission.organisation_id == organisation.id,
            Submission.stage.in_(STAGES),
            exists().where(AskItem.submission_id == Submission.id, AskItem.received_on.is_(None)),
        )
        .order_by(Submission.reference)
    ).all()
    keys: set[tuple[uuid.UUID, Contact]] = set()
    for submission in asked:
        ask.tick_off(db, submission)  # what arrived since is not asked for again
        found = contacts.of(submission)
        if submission.assigned_underwriter_id is not None and found is not None:
            keys.add((submission.assigned_underwriter_id, found))
    if not switch.is_on(db, organisation.id):
        withdrawn = switch.withdraw_all(db, organisation.id)
        db.flush()
        return {"written": 0, "rewritten": 0, "withdrawn": withdrawn, "switched_off": 1}
    for follow_up in db.scalars(
        select(FollowUp).where(
            FollowUp.organisation_id == organisation.id,
            FollowUp.copied_at.is_(None),
            FollowUp.removed_at.is_(None),
        )
    ):
        keys.add((follow_up.user_id, contacts.of_follow_up(follow_up)))
    counts = {"written": 0, "rewritten": 0, "withdrawn": 0, "unchanged": 0}
    for user_id, contact in sorted(keys, key=lambda k: (str(k[0]), str(k[1]))):
        outcome, _ = prepare(db, organisation.id, user_id, contact, as_of, settings, zone)
        if outcome in counts:
            counts[outcome] += 1
    db.flush()
    return counts
