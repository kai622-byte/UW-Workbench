"""File status and follow-ups (depth contract 18, S1 to S8): one switch for the
organisation. Off, the tick prepares no follow-up, withdraws what is ready and not
copied, writes no standing picture and none of the five said-once items, and leaves
every other item; the change acts at once on today and never on an earlier day; on
again, the follow-up job and the standing job run for today. Counting is not paused."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import pytest
from alembic import command
from app import clock, tick
from app.enums import DraftTemplate, RoleKey, Stage
from app.followups import contact as contacts
from app.followups import numbers, records, steps, switch
from app.followups.job import follow_up_job
from app.models import (
    ActivityEvent,
    AskItem,
    Brief,
    Broker,
    BrokerOffice,
    FollowUp,
    Insured,
    Organisation,
    Producer,
    Submission,
    TickRun,
    TickSettings,
    User,
)
from app.risk import ask, drafts
from app.seed import _alembic_config
from app.tick import brief as briefs
from app.tick import standing
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, func, select, text, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

# -- building files (as test_standing.py builds them; tests share no module) ------------


@dataclass
class Place:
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
        name=f"Switch Brokers {tag}",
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
        name=f"Sam Ortiz {tag}",
        email=f"sam.{tag}@switch.example",
        office_id=office.id,
    )
    db.add(producer)
    db.flush()
    return Place(broker, office, producer)


FAR_OFF = date(2100, 1, 1)


def file_at(
    db: Session, where: Place, underwriter: User, effective: date | None = None
) -> Submission:
    """An open file in review at the place's producer, assigned to `underwriter`, with
    general liability and no governing state: something is missing."""
    org = organisation_of(db)
    insured = Insured(
        organisation_id=org.id,
        legal_name=f"Switch test {uuid.uuid4().hex[:6]} LLC",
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
        producer_id=where.producer.id,
        office_id=where.office.id,
        lines=["general_liability"],
        effective_date=effective or FAR_OFF,
        stage=Stage.IN_REVIEW,
        received_at=datetime(2026, 11, 1, tzinfo=UTC),
        requested_coverage={},
        assigned_underwriter_id=underwriter.id,
    )
    db.add(s)
    db.flush()
    db.refresh(s)
    return s


def asked(db: Session, s: Submission, user: User, on: date) -> list[AskItem]:
    drafts.write(db, s, DraftTemplate.MISSING_INFORMATION, user)
    items = ask.open_items(db, s)
    assert items, "the file should have something missing"
    for item in items:
        item.asked_on = on
    db.flush()
    return items


def ready(db: Session, user: User, where: Place) -> list[FollowUp]:
    contact = contacts.Contact(where.broker.id, producer_id=where.producer.id)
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


def at_noon(day: date) -> datetime:
    return datetime.combine(day, time(12), tzinfo=UTC)


def brief_of(db: Session, user: User, day: date) -> Brief:
    found = db.scalars(select(Brief).where(Brief.user_id == user.id, Brief.for_date == day)).one()
    db.refresh(found)
    return found


def kinds(brief: Brief) -> set[str]:
    return {i["kind"] for i in brief.items}


def logged(db: Session, action: str) -> list[ActivityEvent]:
    return list(
        db.scalars(
            select(ActivityEvent)
            .where(ActivityEvent.action == action)
            .order_by(ActivityEvent.occurred_at)
        )
    )


# Another job's item in today's brief (clearance's, a quote with no outcome): kept.
OTHER_JOBS_ITEM: dict[str, Any] = {"kind": "no_outcome", "text": "A quote has no outcome"}


@pytest.fixture
def uw(db: Session) -> User:
    return sorted(
        (u for u in db.scalars(select(User)) if RoleKey.UNDERWRITER in u.role_keys),
        key=lambda u: u.name,
    )[0]


@pytest.fixture
def owner(db: Session) -> User:
    return next(u for u in db.scalars(select(User)) if RoleKey.CONFIGURATION_OWNER in u.role_keys)


@pytest.fixture
def where(db: Session) -> Place:
    return place(db)


@pytest.fixture
def today_is(monkeypatch: pytest.MonkeyPatch) -> Callable[[date], None]:
    """Set the organisation's today, as the switch reads it."""

    def _set(day: date) -> None:
        monkeypatch.setattr(clock, "today", lambda db, organisation: day)

    return _set


def due_file(db: Session, uw: User, where: Place, day: date) -> Submission:
    """A file with things asked long enough ago that a first follow-up is due on `day`,
    and an effective date close enough to be said."""
    s = file_at(db, where, uw, day + timedelta(days=5))
    asked(db, s, uw, day - timedelta(days=8))
    return s


def with_other_item(db: Session, user: User, day: date) -> None:
    brief = brief_of(db, user, day)
    brief.items = [*brief.items, dict(OTHER_JOBS_ITEM)]
    db.flush()


# -- the switch ---------------------------------------------------------------------------


def test_the_migration_goes_up_and_down_and_the_default_is_on(
    engine: Engine, restore_seeded_book: Callable[[], None]
) -> None:
    config = _alembic_config()

    def columns() -> set[str]:
        with engine.connect() as connection:
            return set(
                connection.execute(
                    text(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_name = 'tick_settings'"
                    )
                ).scalars()
            )

    try:
        command.downgrade(config, "0029")
        assert "standing_and_follow_ups" not in columns()
        command.upgrade(config, "head")
        assert "standing_and_follow_ups" in columns()
    finally:
        restore_seeded_book()
    with engine.connect() as connection:
        default = connection.execute(
            text(
                "SELECT column_default, is_nullable FROM information_schema.columns "
                "WHERE table_name = 'tick_settings' AND column_name = 'standing_and_follow_ups'"
            )
        ).one()
    assert default == ("true", "NO")


def test_on_where_no_row_was_ever_written(db: Session) -> None:
    org = organisation_of(db)
    db.execute(delete(TickSettings).where(TickSettings.organisation_id == org.id))
    assert switch.is_on(db, org.id) is True
    # Switching it on, as it is, writes no row and logs nothing.
    owner = next(u for u in db.scalars(select(User)) if RoleKey.CONFIGURATION_OWNER in u.role_keys)
    assert switch.change(db, owner, True) is False
    assert db.scalar(select(TickSettings).where(TickSettings.organisation_id == org.id)) is None
    assert logged(db, "tick.switch_changed") == []
    db.add(TickSettings(organisation_id=org.id))
    db.flush()
    assert switch.is_on(db, org.id) is True


def test_a_change_is_logged_with_who_and_to_what_it_already_is_logs_nothing(
    db: Session, owner: User, today_is: Callable[[date], None], monday: date
) -> None:
    today_is(monday)
    org = organisation_of(db)
    assert switch.change(db, owner, True) is False
    assert logged(db, "tick.switch_changed") == []
    assert switch.change(db, owner, False) is True
    assert switch.is_on(db, org.id) is False
    assert switch.change(db, owner, False) is False
    (entry,) = logged(db, "tick.switch_changed")
    assert entry.actor_user_id == owner.id
    assert entry.details["before"] is True and entry.details["after"] is False
    assert entry.summary == f"File status and follow-ups switched off for {org.name}"
    assert switch.change(db, owner, True) is True
    assert [e.details["after"] for e in logged(db, "tick.switch_changed")] == [False, True]


def test_who_reads_it_and_who_changes_it(
    client: TestClient,
    sign_in: Callable[[str], dict[str, str]],
    today_is: Callable[[date], None],
    monday: date,
) -> None:
    today_is(monday)
    # An underwriter reads it and may not change it.
    underwriter = sign_in("priya")
    read = client.get("/api/tick/switch", headers=underwriter)
    assert read.status_code == 200
    assert read.json()["on"] is True and read.json()["can_change"] is False
    assert read.json()["label"] == "File status and follow-ups"
    refused = client.put("/api/tick/switch", headers=underwriter, json={"on": False})
    assert refused.status_code == 403
    # The configuration owner changes it.
    header = sign_in("margarethe")  # the configuration owner
    assert client.get("/api/tick/switch", headers=header).json()["can_change"] is True
    changed = client.put("/api/tick/switch", headers=header, json={"on": False})
    assert changed.status_code == 200 and changed.json()["on"] is False
    assert client.get("/api/tick/switch", headers=underwriter).json()["on"] is False
    numbers = client.get("/api/tick/settings", headers=header).json()
    assert numbers["standing_and_follow_ups"] is False
    assert {s["key"] for s in numbers["settings"] if s["switched"]} == set(
        switch.NUMBERS_IT_SWITCHES
    )
    assert client.put("/api/tick/switch", headers=header, json={"on": True}).json()["on"] is True


# -- off, in the tick ---------------------------------------------------------------------


def test_off_the_tick_prepares_nothing_writes_no_picture_and_keeps_other_items(
    db: Session, uw: User, owner: User, where: Place, today_is: Callable[[date], None], monday: date
) -> None:
    tuesday = monday + timedelta(days=1)
    org = organisation_of(db)
    today_is(monday)
    due_file(db, uw, where, monday - timedelta(days=14))
    tick.run(db, org, monday - timedelta(days=7))
    (copied,) = ready(db, uw, where)
    records.mark_copied(db, copied, uw.id, at_noon(monday - timedelta(days=7)))
    copied_body = copied.body
    due_file(db, uw, where, monday)
    tick.run(db, org, monday)
    assert ready(db, uw, where), "a follow-up is ready while it is on"
    assert switch.change(db, owner, False)
    assert ready(db, uw, where) == []
    monday_brief = brief_of(db, uw, monday)
    monday_items, monday_standing = list(monday_brief.items), dict(monday_brief.standing)
    # The tick, the next day, off.
    run = tick.run(db, org, tuesday)
    assert run.jobs["follow_up_job"]["written"] == 0
    assert run.jobs["standing_job"]["switched_off"] == 1
    assert ready(db, uw, where) == []
    db.refresh(copied)
    assert copied.copied_at is not None and copied.body == copied_body
    assert records.files_of(db, copied)
    monday_brief = brief_of(db, uw, monday)  # an earlier day keeps what it said
    assert monday_brief.items == monday_items and monday_brief.standing == monday_standing
    brief = brief_of(db, uw, tuesday)
    assert brief.standing == switch.OFF_PICTURE
    assert not kinds(brief) & set(briefs.SAID_ONCE)
    # The daily lines section 15 retired are not brought back (S4).
    assert not kinds(brief) & {"attention", "waiting", "unassigned"}
    # Another job's item, added after the brief is written, stays through the standing job.
    with_other_item(db, uw, tuesday)
    standing.standing_job(db, org, tuesday)
    assert OTHER_JOBS_ITEM in brief_of(db, uw, tuesday).items
    # A person who assigns gets no team picture either.
    for b in db.scalars(select(Brief).where(Brief.for_date == tuesday)):
        assert "team" not in (b.standing or {}) and "files" not in (b.standing or {})


def test_switching_off_acts_on_todays_briefs_and_leaves_earlier_ones(
    db: Session, uw: User, owner: User, where: Place, today_is: Callable[[date], None], monday: date
) -> None:
    tuesday = monday + timedelta(days=1)
    org = organisation_of(db)
    due_file(db, uw, where, monday)
    tick.run(db, org, monday)
    tick.run(db, org, tuesday)
    with_other_item(db, uw, tuesday)
    monday_brief = brief_of(db, uw, monday)
    monday_items, monday_standing = list(monday_brief.items), dict(monday_brief.standing)
    assert "follow_up_ready" in kinds(monday_brief) and monday_standing["files"]
    today = brief_of(db, uw, tuesday)
    assert today.standing["files"]
    today_is(tuesday)
    runs = db.scalar(select(func.count()).select_from(TickRun))
    assert switch.change(db, owner, False)
    assert db.scalar(select(func.count()).select_from(TickRun)) == runs  # no tick ran
    today = brief_of(db, uw, tuesday)
    assert today.standing == switch.OFF_PICTURE
    assert not kinds(today) & set(briefs.SAID_ONCE)
    assert OTHER_JOBS_ITEM in today.items
    monday_brief = brief_of(db, uw, monday)
    assert monday_brief.items == monday_items and monday_brief.standing == monday_standing
    # Withdrawn and logged as the person who switched it off.
    withdrawn = [e for e in logged(db, "follow_up.prepared") if "switched off" in e.summary]
    assert withdrawn and all(e.actor_user_id == owner.id for e in withdrawn)
    assert ready(db, uw, where) == []
    # On again: today is written again, and the earlier day still keeps what it said.
    assert switch.change(db, owner, True)
    monday_brief = brief_of(db, uw, monday)
    assert monday_brief.items == monday_items and monday_brief.standing == monday_standing
    assert brief_of(db, uw, tuesday).standing.get("files") is not None


def test_switching_on_writes_the_picture_and_prepares_what_is_due_at_once(
    db: Session, uw: User, owner: User, where: Place, today_is: Callable[[date], None], monday: date
) -> None:
    org = organisation_of(db)
    today_is(monday)
    assert switch.change(db, owner, False)
    s = due_file(db, uw, where, monday)
    tick.run(db, org, monday)
    with_other_item(db, uw, monday)
    assert ready(db, uw, where) == []
    assert brief_of(db, uw, monday).standing == switch.OFF_PICTURE
    runs = db.scalar(select(func.count()).select_from(TickRun))
    assert switch.change(db, owner, True)
    # No tick ran: only the two jobs, inside the change.
    assert db.scalar(select(func.count()).select_from(TickRun)) == runs
    (made,) = ready(db, uw, where)
    assert {str(f.submission_id) for f in records.files_of(db, made)} == {str(s.id)}
    brief = brief_of(db, uw, monday)
    assert str(s.id) in {f["submission_id"] for f in brief.standing["files"]}
    assert "follow_up_ready" in kinds(brief) and "effective_soon" in kinds(brief)
    assert OTHER_JOBS_ITEM in brief.items


def test_while_off_a_persons_own_follow_up_is_written_copied_and_counts_when_on_again(
    db: Session, uw: User, owner: User, where: Place, today_is: Callable[[date], None], monday: date
) -> None:
    org = organisation_of(db)
    today_is(monday)
    assert switch.change(db, owner, False)
    s = file_at(db, where, uw)
    asked(db, s, uw, monday - timedelta(days=20))
    own = drafts.write(db, s, DraftTemplate.FOLLOW_UP, uw)
    drafts.copy(db, s, own, uw)
    own.copied_at = at_noon(monday - timedelta(days=1))
    db.flush()
    assert own.copied_at is not None
    contact = contacts.of(s)
    assert contact is not None
    # It counts while off: the first step is taken and the contact's week runs.
    settings = numbers.current(db, org.id)
    state = steps.file_steps(db, [s], monday + timedelta(days=5), settings, clock.zone(db, org))[
        s.id
    ]
    assert state.copied == 1 and state.step is None
    assert switch.change(db, owner, True)
    assert ready(db, uw, where) == []  # within the contact's week of the person's own copy
    later = monday + timedelta(days=6)
    today_is(later)
    follow_up_job(db, org, later)
    (made,) = ready(db, uw, where)
    (row,) = records.files_of(db, made)
    assert row.step == 2  # the person's own copy was the first step


# -- the organisation's lock ------------------------------------------------------------


@pytest.fixture
def held_lock(engine: Engine, db: Session) -> Iterator[None]:
    """Another transaction holds the organisation's follow-up lock (a tick or a change
    under way); this test's transaction gives up after a moment instead of waiting."""
    org = organisation_of(db)
    db.execute(text("SET LOCAL lock_timeout = '300ms'"))
    with engine.connect() as other:
        held = other.begin()
        other.execute(select(func.pg_advisory_xact_lock(func.hashtext(f"follow-ups:{org.id}"))))
        try:
            yield
        finally:
            held.rollback()


@pytest.mark.usefixtures("held_lock")
def test_a_change_waits_for_a_tick_or_another_change(
    db: Session, owner: User, today_is: Callable[[date], None], monday: date
) -> None:
    today_is(monday)
    with pytest.raises(OperationalError, match="lock timeout"):
        switch.change(db, owner, False)


@pytest.mark.usefixtures("held_lock")
def test_the_standing_job_waits_for_a_change(db: Session, uw: User, monday: date) -> None:
    org = organisation_of(db)
    db.add(Brief(organisation_id=org.id, user_id=uw.id, for_date=monday, items=[]))
    db.flush()
    with pytest.raises(OperationalError, match="lock timeout"):
        standing.standing_job(db, org, monday)


def test_a_second_change_reads_what_the_first_made(
    db: Session, owner: User, today_is: Callable[[date], None], monday: date
) -> None:
    """Two changes to off one after the other: the second, holding a stale record, still
    reads the row afresh under the lock and changes nothing."""
    today_is(monday)
    org = organisation_of(db)
    switch.change(db, owner, True)  # the row exists
    stale = db.scalars(select(TickSettings).where(TickSettings.organisation_id == org.id)).one()
    db.execute(
        update(TickSettings)
        .where(TickSettings.organisation_id == org.id)
        .values(standing_and_follow_ups=False)
        .execution_options(synchronize_session=False)
    )
    assert stale.standing_and_follow_ups is True  # the session's record is stale
    assert switch.is_on(db, org.id) is False
    assert switch.change(db, owner, False) is False
    assert logged(db, "tick.switch_changed") == []


# -- the states a follow-up may be in -----------------------------------------------------


def test_a_removed_follow_up_is_never_changed_and_one_prepared_while_off_is_withdrawn(
    db: Session, uw: User, owner: User, where: Place, today_is: Callable[[date], None], monday: date
) -> None:
    """A copied follow-up a deleted email blanked stays as it is through a switch off, a
    tick while off and a switch on; one found prepared while off goes at the next tick."""
    tuesday = monday + timedelta(days=1)
    org = organisation_of(db)
    today_is(monday)
    due_file(db, uw, where, monday - timedelta(days=14))
    tick.run(db, org, monday - timedelta(days=7))
    (made,) = ready(db, uw, where)
    records.mark_copied(db, made, uw.id, at_noon(monday - timedelta(days=7)))
    records.blank(db, made)
    kept = (made.body, made.removed_at, made.copied_at, len(records.files_of(db, made)))
    assert switch.change(db, owner, False)
    # One prepared while off, as no code path should make it: the tick withdraws it.
    s = due_file(db, uw, where, monday)
    contact = contacts.of(s)
    assert contact is not None
    stray = records.write(db, org.id, uw.id, contact, [], "Stray")
    run = tick.run(db, org, tuesday)
    assert run.jobs["follow_up_job"]["withdrawn"] == 1
    assert db.get(FollowUp, stray.id) is None
    assert switch.change(db, owner, True)
    db.refresh(made)
    assert (made.body, made.removed_at, made.copied_at, len(records.files_of(db, made))) == kept


def test_a_failing_job_fails_switching_on_and_it_stays_off(
    db: Session,
    owner: User,
    today_is: Callable[[date], None],
    monkeypatch: pytest.MonkeyPatch,
    monday: date,
) -> None:
    """S6 runs the two jobs in the same action: one that fails fails the change, which
    the person sees refused; the switch stays off and no change is logged."""
    today_is(monday)
    org = organisation_of(db)
    assert switch.change(db, owner, False)

    def broken(*_: object) -> dict[str, int]:
        raise RuntimeError("a file the job cannot read")

    monkeypatch.setattr(standing, "standing_job", broken)
    with pytest.raises(RuntimeError, match="cannot read"), db.begin_nested():
        switch.change(db, owner, True)
    assert switch.is_on(db, org.id) is False
    assert [e.details["after"] for e in logged(db, "tick.switch_changed")] == [False]


@pytest.fixture
def own(engine: Engine, restore_seeded_book: Callable[[], None]) -> Iterator[Session]:
    """A session as a request has it, without the savepoint of `db` around it: what it commits
    is there for others at once, and stays when the rest is taken back."""
    try:
        with Session(engine) as session:
            yield session
    finally:
        restore_seeded_book()


@pytest.mark.parametrize("fails", [True, False])
def test_switching_on_is_one_action_and_holds_the_lock_to_its_end(
    engine: Engine,
    own: Session,
    today_is: Callable[[date], None],
    monkeypatch: pytest.MonkeyPatch,
    monday: date,
    fails: bool,
) -> None:
    """The person's request commits, and nothing before it: a job that fails half way leaves
    no trace, and meanwhile nobody else sees the change or gets the follow-up lock."""
    today_is(monday)
    org = organisation_of(own)
    people = list(own.scalars(select(User).order_by(User.name)))
    uw = next(u for u in people if RoleKey.UNDERWRITER in u.role_keys)
    owner = next(u for u in people if RoleKey.CONFIGURATION_OWNER in u.role_keys)
    where = place(own)
    due_file(own, uw, where, monday)
    briefs.write_briefs(own, org, monday)
    assert switch.change(own, owner, False)
    own.commit()
    key = func.hashtext(f"follow-ups:{org.id}")
    seen: list[tuple[bool, bool]] = []

    def look() -> None:
        """As another request: whether the lock is free, and whether it is on."""
        with Session(engine) as other:
            free = other.scalar(select(func.pg_try_advisory_xact_lock(key)))
            seen.append((bool(free), switch.is_on(other, org.id)))

    real = standing._gather

    def gather(*args: Any) -> Any:
        assert ready(own, uw, where), "the follow-up job ran before"
        look()
        if fails:
            raise RuntimeError("a file the job cannot read")
        return real(*args)

    monkeypatch.setattr(standing, "_gather", gather)
    if fails:
        with pytest.raises(RuntimeError, match="cannot read"):
            switch.change(own, owner, True)
        own.rollback()
    else:
        assert switch.change(own, owner, True)
        look()
        own.commit()
    assert switch.is_on(own, org.id) is not fails
    assert len(ready(own, uw, where)) == (0 if fails else 1)
    changes = [False] if fails else [False, True]
    assert [e.details["after"] for e in logged(own, "tick.switch_changed")] == changes
    assert (brief_of(own, uw, monday).standing == switch.OFF_PICTURE) is fails
    assert seen == [(False, False)] * (1 if fails else 2)
    look()
    assert seen[-1] == (True, not fails)


def test_the_picture_is_gathered_again_when_the_switch_changed_meanwhile(
    db: Session, uw: User, owner: User, where: Place, monkeypatch: pytest.MonkeyPatch, monday: date
) -> None:
    """An off and an on while the standing job gathers: what it gathered before is not
    written; it gathers again under the lock."""
    org = organisation_of(db)
    due_file(db, uw, where, monday)
    tick.run(db, org, monday)
    gathered = 0
    real = standing._gather

    def counting(*args: Any) -> Any:
        nonlocal gathered
        gathered += 1
        if gathered == 1:  # a change lands while the first gathering runs
            db.execute(
                update(TickSettings)
                .where(TickSettings.organisation_id == org.id)
                .values(updated_at=func.clock_timestamp())
                .execution_options(synchronize_session=False)
            )
        return real(*args)

    monkeypatch.setattr(standing, "_gather", counting)
    standing.standing_job(db, org, monday)
    assert gathered == 2
    assert brief_of(db, uw, monday).standing["files"]


def test_switching_does_not_move_when_the_numbers_last_changed(
    client: TestClient,
    sign_in: Callable[[str], dict[str, str]],
    today_is: Callable[[date], None],
    monday: date,
) -> None:
    today_is(monday)
    header = sign_in("margarethe")
    saved = client.put("/api/tick/settings", headers=header, json={"quiet_days": 6}).json()
    assert saved["changed_at"] is not None
    assert client.put("/api/tick/switch", headers=header, json={"on": False}).status_code == 200
    after = client.get("/api/tick/settings", headers=header).json()
    assert after["changed_at"] == saved["changed_at"]
    assert after["changed_by"] == saved["changed_by"]
