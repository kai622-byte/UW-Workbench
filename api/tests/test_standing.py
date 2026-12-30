"""Where the files stand (depth contract 15, F2 to F6 and F9): the
standing picture written with each brief, its three groups, nothing having moved, a wait
past its date, an effective date coming close, the team's files, and the brief saying
each new thing once."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import pytest
from app import activity, events, tick, waiting
from app.enums import ActorType, DraftTemplate, RoleKey, Stage, WaitingParty
from app.followups import contact as contacts
from app.followups import numbers, records
from app.followups.job import follow_up_job
from app.models import (
    AskItem,
    Brief,
    Broker,
    BrokerOffice,
    FollowUp,
    Insured,
    Organisation,
    Producer,
    Submission,
    TickSettings,
    User,
)
from app.risk import ask, drafts
from app.tick import brief as briefs
from app.tick import standing
from sqlalchemy import select
from sqlalchemy.orm import Session

# -- building files (as test_followups.py builds them; tests share no module) ----


@dataclass
class Place:
    """A broker of its own, with one office and one producer, so no seeded file shares it."""

    broker: Broker
    office: BrokerOffice
    producer: Producer


def organisation_of(db: Session) -> Organisation:
    return db.scalars(select(Organisation)).one()


def place(db: Session) -> Place:
    org = organisation_of(db)
    tag = uuid.uuid4().hex[:6]
    broker = Broker(
        organisation_id=org.id,
        name=f"Follow-up Brokers {tag}",
        appointed=True,
        street="1 Test Street",
        city="Austin",
        state="TX",
        postal_code="78701",
    )
    db.add(broker)
    db.flush()
    office = BrokerOffice(organisation_id=org.id, broker_id=broker.id, name="Austin", city="Austin")
    db.add(office)
    db.flush()
    producer = Producer(
        organisation_id=org.id,
        broker_id=broker.id,
        name=f"Dana Reyes {tag}",
        email=f"dana.{tag}@followup.example",
        office_id=office.id,
    )
    db.add(producer)
    db.flush()
    return Place(broker, office, producer)


FAR_OFF = date(2100, 1, 1)


def file_at(
    db: Session,
    where: Place,
    underwriter: User | None,
    *,
    level: str = "producer",
    stage: Stage = Stage.IN_REVIEW,
    effective: date | None = FAR_OFF,
) -> Submission:
    """An open file at the place's producer (or office, or broker alone), assigned to
    `underwriter`, with general liability and no governing state: something is missing."""
    org = organisation_of(db)
    insured = Insured(
        organisation_id=org.id,
        legal_name=f"Follow-up test {uuid.uuid4().hex[:6]} LLC",
        sic_code="1711",
        state="TX",
    )
    db.add(insured)
    db.flush()
    s = Submission(
        organisation_id=org.id,
        reference=f"T-{uuid.uuid4().hex[:8]}",
        insured_id=insured.id,
        broker_id=where.broker.id,
        producer_id=where.producer.id if level == "producer" else None,
        office_id=where.office.id if level in ("producer", "office") else None,
        lines=["general_liability"],
        effective_date=effective,
        stage=stage,
        received_at=datetime(2026, 11, 1, tzinfo=UTC),
        requested_coverage={},
        assigned_underwriter_id=underwriter.id if underwriter else None,
    )
    db.add(s)
    db.flush()
    db.refresh(s)
    return s


def asked(db: Session, s: Submission, user: User, on: date) -> list[AskItem]:
    """A missing-information draft on the file, its items asked on `on`."""
    drafts.write(db, s, DraftTemplate.MISSING_INFORMATION, user)
    items = ask.open_items(db, s)
    assert items, "the file should have something missing"
    for item in items:
        item.asked_on = on
    db.flush()
    return items


def underwriters(db: Session) -> list[User]:
    return sorted(
        (u for u in db.scalars(select(User)) if RoleKey.UNDERWRITER in u.role_keys),
        key=lambda u: u.name,
    )


def settings_of(db: Session) -> TickSettings:
    org = organisation_of(db)
    found = db.scalar(select(TickSettings).where(TickSettings.organisation_id == org.id))
    if found is None:
        found = TickSettings(organisation_id=org.id, **numbers.DEFAULTS)
        db.add(found)
        db.flush()
    return found


def ready(db: Session, user: User, where: Place, level: str = "producer") -> list[FollowUp]:
    contact = contacts.Contact(
        where.broker.id,
        office_id=where.office.id if level == "office" else None,
        producer_id=where.producer.id if level == "producer" else None,
    )
    return list(
        db.scalars(
            select(FollowUp).where(
                FollowUp.user_id == user.id,
                FollowUp.copied_at.is_(None),
                FollowUp.removed_at.is_(None),
                contacts.follow_ups_at(contact),
            )
        )
    )


def run(db: Session, day: date) -> dict[str, int]:
    return follow_up_job(db, organisation_of(db), day)


def at_noon(day: date) -> datetime:
    return datetime.combine(day, time(12), tzinfo=UTC)


def copy_on(db: Session, follow_up: FollowUp, user: User, day: date) -> None:
    """Mark copied on `day`, as copying does but at a chosen day."""
    records.mark_copied(db, follow_up, user.id, at_noon(day))


@pytest.fixture
def uw(db: Session) -> User:
    return underwriters(db)[0]


@pytest.fixture
def where(db: Session) -> Place:
    return place(db)


def stand(db: Session, user: User, day: date) -> Brief:
    """The person's brief for `day` with its standing picture, as the tick writes them."""
    org = organisation_of(db)
    brief = briefs.write_brief(db, org, user, day)
    standing.standing_job(db, org, day)
    db.refresh(brief)
    return brief


def row(brief: Brief, s: Submission) -> dict[str, Any]:
    found: list[dict[str, Any]] = [
        f for f in brief.standing["files"] if f["submission_id"] == str(s.id)
    ]
    (entry,) = found
    return entry


def kinds(entry: dict[str, Any]) -> set[str]:
    return {m["kind"] for m in entry["marks"]}


def moved(db: Session, s: Submission, user: User, day: date) -> None:
    """A person did something on the file on `day`: movement (F5)."""
    activity.record(
        db,
        organisation_id=s.organisation_id,
        action="submission.assigned",
        subject_type="submission",
        subject_id=s.id,
        submission_id=s.id,
        summary="Assigned",
        user=user,
        details={"to_user_id": str(user.id)},
        occurred_at=at_noon(day),
    )
    db.flush()


def items_of(
    brief: Brief, s: Submission | None = None, kind: str | None = None
) -> list[dict[str, Any]]:
    return [
        i
        for i in brief.items
        if (s is None or i.get("submission_id") == str(s.id))
        and (kind is None or i["kind"] == kind)
    ]


# -- the picture -------------------------------------------------------------------------


def test_the_three_groups_and_their_order(
    db: Session, uw: User, where: Place, monday: date
) -> None:
    needs = file_at(db, where, uw, effective=monday + timedelta(days=180))
    needs.attention = [{"code": "x", "message": "Check this"}]
    waits = file_at(db, where, uw, effective=monday + timedelta(days=150))
    due = monday + timedelta(days=10)
    waiting.set_waiting(db, waits, WaitingParty.BROKER, "loss runs", due, uw, summary="w")
    moving_late = file_at(db, where, uw, effective=monday + timedelta(days=120))
    moving_soon = file_at(db, where, uw, effective=monday + timedelta(days=60))
    moving_unknown = file_at(db, where, uw, effective=None)
    for s in (needs, waits, moving_late, moving_soon, moving_unknown):
        moved(db, s, uw, monday)
    brief = stand(db, uw, monday)
    picture = brief.standing
    assert row(brief, needs)["group"] == "needs_you"
    assert "1 item needs attention" in {m["text"] for m in row(brief, needs)["marks"]}
    assert row(brief, waits)["group"] == "waiting" and row(brief, waits)["marks"] == []
    for s in (moving_late, moving_soon, moving_unknown):
        assert row(brief, s)["group"] == "moving"
    mine = [f["submission_id"] for f in picture["files"] if f["group"] == "moving"]
    ours = [str(s.id) for s in (moving_soon, moving_late, moving_unknown)]
    assert [m for m in mine if m in ours] == ours  # soonest first, unknown last
    groups = [f["group"] for f in picture["files"]]
    assert groups == sorted(groups, key=standing.GROUPS.index)
    assert picture["counts"] == {g: groups.count(g) for g in standing.GROUPS}
    assert picture["written_at"]
    line = row(brief, waits)["line"]
    assert line.startswith("In review, ") and "waiting on the broker for loss runs, " in line
    assert f"due {due.day} {due.strftime('%B')}" in line


def test_a_missing_effective_date_is_unknown_and_never_soon(
    db: Session, uw: User, where: Place, monday: date
) -> None:
    s = file_at(db, where, uw, effective=None)
    moved(db, s, uw, monday)
    brief = stand(db, uw, monday)
    entry = row(brief, s)
    assert "effective date unknown" in entry["detail"]
    assert entry["days_to_effective"] is None and "effective_soon" not in kinds(entry)
    assert entry["unknown"] == ["effective_date"]
    assert brief.standing["unknown"]["effective_date"] >= 1


@pytest.mark.parametrize(
    ("days", "words"),
    [
        (14, "effective in 14 days"),
        (0, "effective today"),
        (-3, "the effective date passed 3 days ago"),
    ],
)
def test_effective_soon_and_passed(
    db: Session, uw: User, where: Place, days: int, words: str, monday: date
) -> None:
    s = file_at(db, where, uw, effective=monday + timedelta(days=days))
    moved(db, s, uw, monday)
    entry = row(stand(db, uw, monday), s)
    assert {"kind": "effective_soon", "text": words} in entry["marks"]
    assert entry["group"] == "needs_you"


def test_not_soon_past_the_setting_nor_once_ready_for_rating(
    db: Session, uw: User, where: Place, monday: date
) -> None:
    far = file_at(db, where, uw, effective=monday + timedelta(days=15))
    rated = file_at(
        db, where, uw, stage=Stage.READY_FOR_RATING, effective=monday + timedelta(days=3)
    )
    for s in (far, rated):
        moved(db, s, uw, monday)
    brief = stand(db, uw, monday)
    assert "effective_soon" not in kinds(row(brief, far))
    assert "effective_soon" not in kinds(row(brief, rated))
    assert "effective in 3 days" in row(brief, rated)["detail"]


def test_a_wait_past_its_date_says_so_whoever_it_waits_on(
    db: Session, uw: User, where: Place, monday: date
) -> None:
    s = file_at(db, where, uw)
    waiting.set_waiting(
        db,
        s,
        WaitingParty.MANAGER,
        "an answer on the roof",
        monday - timedelta(days=2),
        uw,
        summary="w",
    )
    moved(db, s, uw, monday)
    entry = row(stand(db, uw, monday), s)
    assert {"kind": "past_due", "text": "due 2 days ago"} in entry["marks"]
    # A role's title is its record's name, never written into the code.
    assert entry["wait"]["party_words"].startswith("the ")
    assert entry["wait"]["party_words"] != "the manager"


# -- nothing has moved ---------------------------------------------------------------------


def test_nothing_has_moved_after_the_quiet_days_across_a_weekend(
    db: Session, uw: User, where: Place, monday: date
) -> None:
    friday = monday - timedelta(days=3)
    s = file_at(db, where, uw)
    moved(db, s, uw, friday)
    assert "nothing_moved" not in kinds(row(stand(db, uw, friday + timedelta(days=4)), s))
    entry = row(stand(db, uw, friday + timedelta(days=5)), s)
    assert {"kind": "nothing_moved", "text": "nothing has moved for 5 calendar days"} in entry[
        "marks"
    ]
    assert entry["group"] == "needs_you"


@pytest.mark.parametrize("friday", [date(2027, 3, 12), date(2027, 11, 5)])
def test_stage_and_quiet_days_cross_local_midnights_over_dst(
    db: Session, uw: User, where: Place, friday: date
) -> None:
    from zoneinfo import ZoneInfo

    zone = ZoneInfo("America/New_York")
    s = file_at(db, where, uw)
    # Friday evening here is already Saturday in UTC.
    s.stage_entered_at = datetime.combine(friday, time(23, 30), zone).astimezone(UTC)
    s.received_at = s.stage_entered_at
    settings_of(db).quiet_days = 2
    db.flush()
    for days in range(4):
        brief = stand(db, uw, friday + timedelta(days=days))
        entry = row(brief, s)
        assert entry["stage_days"] == entry["quiet_days"] == days
        unit = "calendar day" if days == 1 else "calendar days"
        assert f"{days} {unit}" in entry["line"]
        assert ("nothing_moved" in kinds(entry)) == (days >= 2)
        assert len(items_of(brief, s, "nothing_moved")) == int(days == 2)


def test_opening_a_file_and_what_the_system_did_are_not_movement(
    db: Session, uw: User, where: Place, monday: date
) -> None:
    friday = monday - timedelta(days=3)
    s = file_at(db, where, uw)
    moved(db, s, uw, friday)
    day = friday + timedelta(days=7)
    events.file_opened(db, organisation_id=s.organisation_id, submission_id=s.id, user_id=uw.id)
    for action, details in (("triage.scored", {"state": "scored"}), ("summary.written", {})):
        activity.record(
            db,
            organisation_id=s.organisation_id,
            action=action,
            subject_type="submission",
            subject_id=s.id,
            submission_id=s.id,
            summary=action,
            actor_type=ActorType.SYSTEM,
            actor_label="test",
            details=details,
            occurred_at=at_noon(day),
        )
    db.flush()
    assert "nothing_moved" in kinds(row(stand(db, uw, day), s))
    activity.record(
        db,
        organisation_id=s.organisation_id,
        action="submission.document_added",
        subject_type="submission",
        subject_id=s.id,
        submission_id=s.id,
        summary="A document arrived",
        actor_type=ActorType.SYSTEM,
        actor_label="intake",
        occurred_at=at_noon(day),
    )
    db.flush()
    assert "nothing_moved" not in kinds(row(stand(db, uw, day + timedelta(days=3)), s))


def test_nothing_moved_is_not_said_for_a_wait_on_the_broker_a_date_or_ready_for_rating(
    db: Session, uw: User, where: Place, monday: date
) -> None:
    friday = monday - timedelta(days=3)
    on_broker = file_at(db, where, uw)
    waiting.set_waiting(db, on_broker, WaitingParty.BROKER, "loss runs", None, uw, summary="w")
    with_date = file_at(db, where, uw)
    waiting.set_waiting(
        db, with_date, WaitingParty.MANAGER, "a view", friday + timedelta(days=30), uw, summary="w"
    )
    rated = file_at(db, where, uw, stage=Stage.READY_FOR_RATING)
    undated = file_at(db, where, uw)
    waiting.set_waiting(db, undated, WaitingParty.OUTSIDE_SOURCE, "a report", None, uw, summary="w")
    for s in (on_broker, with_date, rated, undated):
        moved(db, s, uw, friday)
    brief = stand(db, uw, friday + timedelta(days=10))
    for s in (on_broker, with_date, rated):
        assert "nothing_moved" not in kinds(row(brief, s)), s.reference
    assert "nothing_moved" in kinds(row(brief, undated))


def test_a_changed_number_is_followed_by_the_next_brief(
    db: Session, uw: User, where: Place, monday: date
) -> None:
    friday = monday - timedelta(days=3)
    s = file_at(db, where, uw)
    moved(db, s, uw, friday)
    day = monday
    assert "nothing_moved" not in kinds(row(stand(db, uw, day), s))
    settings_of(db).quiet_days = 3
    db.flush()
    assert "nothing_moved" in kinds(row(stand(db, uw, day), s))


# -- said once -------------------------------------------------------------------------------


def test_each_new_thing_is_said_in_one_brief_only(
    db: Session, uw: User, where: Place, monday: date
) -> None:
    quiet = file_at(db, where, uw)
    soon = file_at(db, where, uw, effective=monday + timedelta(days=10))
    late = file_at(db, where, uw)
    waiting.set_waiting(
        db, late, WaitingParty.MANAGER, "a view", monday - timedelta(days=1), uw, summary="w"
    )
    for s in (soon, late):
        moved(db, s, uw, monday)
    moved(db, quiet, uw, monday - timedelta(days=10))
    first = stand(db, uw, monday)
    assert len(items_of(first, quiet, "nothing_moved")) == 1
    assert items_of(first, quiet, "nothing_moved")[0]["text"].startswith("Nothing has moved for ")
    assert len(items_of(first, soon, "effective_soon")) == 1
    assert items_of(first, soon, "effective_soon")[0]["text"] == "Effective in 10 days"
    (past,) = items_of(first, late, "past_due")
    assert past["text"].endswith(": due 1 day ago")
    second = stand(db, uw, monday + timedelta(days=1))
    for s in (quiet, soon, late):
        assert [i for i in items_of(second, s) if i["kind"] in briefs.SAID_ONCE] == []
    # On the file's row it is said every day.
    assert "nothing_moved" in kinds(row(second, quiet))


def test_nothing_moved_is_said_again_after_movement_and_a_second_quiet_spell(
    db: Session, uw: User, where: Place, monday: date
) -> None:
    s = file_at(db, where, uw)
    moved(db, s, uw, monday - timedelta(days=10))
    assert items_of(stand(db, uw, monday), s, "nothing_moved")
    moved(db, s, uw, monday + timedelta(days=1))
    assert not items_of(stand(db, uw, monday + timedelta(days=2)), s, "nothing_moved")
    again = stand(db, uw, monday + timedelta(days=8))
    assert len(items_of(again, s, "nothing_moved")) == 1


def test_a_follow_up_ready_and_follow_ups_unanswered_are_said_once(
    db: Session, uw: User, where: Place, monday: date
) -> None:
    a, b = file_at(db, where, uw), file_at(db, where, uw)
    asked(db, a, uw, monday - timedelta(days=8))
    asked(db, b, uw, monday - timedelta(days=8))
    for s in (a, b):
        moved(db, s, uw, monday)
    run(db, monday)
    first = stand(db, uw, monday)
    (said,) = [i for i in first.items if i["kind"] == "follow_up_ready"]
    (made,) = ready(db, uw, where)
    assert said["follow_up_id"] == str(made.id) and said["step"] == 1
    assert said["text"] == (
        f"A follow-up to {where.producer.name} at {where.broker.name} is ready to copy: "
        f"2 files, {sum(len(f.items) for f in records.files_of(db, made))} things asked"
    )
    assert row(first, a)["follow_up"]["state"] == "ready"
    assert "the first follow-up is ready, not copied" in row(first, a)["detail"]
    assert not [
        i for i in stand(db, uw, monday + timedelta(days=1)).items if i["kind"] == "follow_up_ready"
    ]

    copy_on(db, made, uw, monday + timedelta(days=1))
    day = monday + timedelta(days=8)
    run(db, day)
    second = stand(db, uw, day)
    (later,) = [i for i in second.items if i["kind"] == "follow_up_ready"]
    assert later["step"] == 2 and later["text"].startswith("A second follow-up to ")
    (again,) = ready(db, uw, where)
    copy_on(db, again, uw, day)
    end = day + timedelta(days=7)
    run(db, end)
    assert ready(db, uw, where) == []
    last = stand(db, uw, end)
    words = "Two follow-ups copied, no reply: call the broker or close the file"
    assert [i["text"] for i in items_of(last, a, "follow_ups_unanswered")] == [words]
    assert row(last, a)["follow_up"]["state"] == "unanswered"
    assert row(last, a)["group"] == "needs_you"
    after = stand(db, uw, end + timedelta(days=1))
    assert not items_of(after, a, "follow_ups_unanswered")
    assert "follow_ups_unanswered" in kinds(row(after, a))


def test_the_standing_items_are_no_longer_written(
    db: Session, uw: User, where: Place, monday: date
) -> None:
    s = file_at(db, where, uw)
    s.attention = [{"code": "x", "message": "Check"}]
    waiting.set_waiting(db, s, WaitingParty.BROKER, "loss runs", None, uw, summary="w")
    s.waiting.since = at_noon(monday - timedelta(days=20))  # type: ignore[union-attr]
    db.flush()
    brief = stand(db, uw, monday)
    assert not [i for i in brief.items if i["kind"] in ("attention", "waiting", "unassigned")]


# -- the team's files ------------------------------------------------------------------------


def test_the_teams_files_only_for_a_person_who_assigns_and_counts_match_the_rows(
    db: Session,
    monday: date,
) -> None:
    org = organisation_of(db)
    briefs.write_briefs(db, org, monday)
    standing.standing_job(db, org, monday)
    written = {b.user_id: b for b in db.scalars(select(Brief).where(Brief.for_date == monday))}
    people = {u.id: u for u in db.scalars(select(User))}
    manager = next(u for u in people.values() if RoleKey.UNDERWRITING_MANAGER in u.role_keys)
    team = written[manager.id].standing["team"]
    for user_id, brief in written.items():
        assigns = RoleKey.UNDERWRITING_MANAGER in people[user_id].role_keys or (
            RoleKey.CONFIGURATION_OWNER in people[user_id].role_keys
        )
        assert ("team" in brief.standing) is assigns, people[user_id].name
    assert team["underwriters"], "the seeded book has assigned open files"
    for entry in team["underwriters"]:
        theirs = written[next(u for u in people if str(u) == entry["user_id"])].standing
        assert entry["open"] == len(theirs["files"])
        assert entry["needs_them"] == theirs["counts"]["needs_you"]
        assert entry["on_the_broker"] == sum(
            1 for f in theirs["files"] if f["wait"] and f["wait"]["party"] == "broker"
        )
        assert entry["nothing_moved"] == sum(
            1 for f in theirs["files"] if "nothing_moved" in kinds(f)
        )
    nobody = db.scalars(
        select(Submission).where(
            Submission.organisation_id == org.id,
            Submission.stage == Stage.TRIAGED,
            Submission.assigned_underwriter_id.is_(None),
        )
    ).all()
    assert team["unassigned_count"] == len(nobody)
    assert len(team["unassigned"]) == min(len(nobody), standing.MOST_UNASSIGNED)


# -- the tick twice --------------------------------------------------------------------------


def test_the_tick_run_twice_for_one_day_changes_nothing_the_second_time(
    db: Session, uw: User, where: Place, monday: date
) -> None:
    org = organisation_of(db)
    s = file_at(db, where, uw)
    asked(db, s, uw, monday - timedelta(days=8))
    tick.run(db, org, monday)
    (made,) = ready(db, uw, where)
    before = db.scalars(select(Brief).where(Brief.user_id == uw.id, Brief.for_date == monday)).one()
    items, files = list(before.items), list(before.standing["files"])
    body = made.body
    again = tick.run(db, org, monday)
    assert again.jobs["follow_up_job"]["written"] == 0
    assert again.jobs["follow_up_job"]["rewritten"] == 0
    db.refresh(before)
    assert before.items == items and before.standing["files"] == files
    (same,) = ready(db, uw, where)
    assert same.id == made.id and same.body == body
