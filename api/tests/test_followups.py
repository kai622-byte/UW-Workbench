"""Paced follow-ups to a broker's contact (depth contract 15, F7, F8,
F10): which items are due and at which step, the contact, one follow-up per underwriter
and contact, the week, copying, and a deleted email. Nothing is ever sent."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import pytest
from app import clock, waiting
from app.config import get_settings
from app.enums import DraftTemplate, EventKind, RoleKey, Stage, WaitingParty
from app.followups import contact as contacts
from app.followups import copying, forgetting, numbers, records, steps
from app.followups.job import follow_up_job, prepare
from app.models import (
    ActivityEvent,
    AskItem,
    Brief,
    Broker,
    BrokerOffice,
    Draft,
    Event,
    FollowUp,
    FollowUpFile,
    Insured,
    Organisation,
    Producer,
    Submission,
    TickSettings,
    User,
)
from app.risk import ask, drafts
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

SignIn = Callable[[str], dict[str, str]]
FAR_OFF = date(2100, 1, 1)


# -- building files ----------------------------------------------------------------------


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


def named(db: Session, follow_up: FollowUp) -> dict[uuid.UUID, FollowUpFile]:
    return {f.submission_id: f for f in records.files_of(db, follow_up)}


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


# -- steps, from a table of cases ---------------------------------------------------------


def _steps(db: Session, s: Submission, day: date) -> steps.FileSteps:
    org = organisation_of(db)
    return steps.file_steps(db, [s], day, settings_of(db), clock.zone(db, org))[s.id]


@pytest.mark.parametrize(
    ("days_after_asking", "due"),
    [(0, False), (6, False), (7, True), (8, True)],
)
def test_a_first_follow_up_falls_due_the_follow_up_days_after_asking(
    db: Session, uw: User, where: Place, days_after_asking: int, due: bool, monday: date
) -> None:
    s = file_at(db, where, uw)
    asked(db, s, uw, monday)
    state = _steps(db, s, monday + timedelta(days=days_after_asking))
    assert (state.step == 1) is due
    assert state.copied == 0


@pytest.mark.parametrize(("days_after_the_date", "due"), [(-1, False), (0, False), (1, True)])
def test_not_before_the_day_after_the_date_the_broker_was_given(
    db: Session, uw: User, where: Place, days_after_the_date: int, due: bool, monday: date
) -> None:
    s = file_at(db, where, uw)
    asked(db, s, uw, monday)
    given = monday + timedelta(days=12)
    waiting.set_waiting(db, s, WaitingParty.BROKER, "loss runs", given, uw, summary="w")
    db.flush()
    state = _steps(db, s, given + timedelta(days=days_after_the_date))
    assert (state.step is not None) is due


def test_the_next_step_counts_from_the_copy(
    db: Session, uw: User, where: Place, monday: date
) -> None:
    s = file_at(db, where, uw)
    asked(db, s, uw, monday)
    first_day = monday + timedelta(days=8)
    run(db, first_day)
    (made,) = ready(db, uw, where)
    assert named(db, made)[s.id].step == 1
    copied = first_day + timedelta(days=2)
    copy_on(db, made, uw, copied)
    assert _steps(db, s, copied + timedelta(days=6)).step is None
    state = _steps(db, s, copied + timedelta(days=7))
    assert state.step == 2 and state.copied == 1 and state.last_copy == copied


def test_a_follow_up_not_copied_brings_no_second(
    db: Session, uw: User, where: Place, monday: date
) -> None:
    s = file_at(db, where, uw)
    asked(db, s, uw, monday)
    run(db, monday + timedelta(days=7))
    (first,) = ready(db, uw, where)
    run(db, monday + timedelta(days=30))
    assert [f.id for f in ready(db, uw, where)] == [first.id]
    assert named(db, first)[s.id].step == 1
    assert _steps(db, s, monday + timedelta(days=30)).copied == 0


def test_after_the_limit_none_is_prepared_and_the_file_is_unanswered(
    db: Session, uw: User, where: Place, monday: date
) -> None:
    s = file_at(db, where, uw)
    asked(db, s, uw, monday)
    day = monday + timedelta(days=7)
    for step in (1, 2):
        run(db, day)
        (made,) = ready(db, uw, where)
        assert named(db, made)[s.id].step == step
        copy_on(db, made, uw, day)
        day += timedelta(days=7)
    assert _steps(db, s, day - timedelta(days=1)).unanswered is False
    run(db, day)
    assert ready(db, uw, where) == []
    state = _steps(db, s, day)
    assert state.unanswered is True and state.step is None and state.copied == 2


def test_a_persons_own_copied_follow_up_draft_counts_as_a_step(
    db: Session, uw: User, where: Place, monday: date
) -> None:
    s = file_at(db, where, uw)
    asked(db, s, uw, monday)
    own = drafts.write(db, s, DraftTemplate.FOLLOW_UP, uw)
    drafts.copy(db, s, own, uw)
    own.copied_at = at_noon(monday + timedelta(days=2))
    db.flush()
    state = _steps(db, s, monday + timedelta(days=8))
    assert state.copied == 1 and state.step is None  # counted from the draft's copy
    assert _steps(db, s, monday + timedelta(days=9)).step == 2
    # It is also that underwriter's last copy to the contact, for the week.
    org = organisation_of(db)
    contact = contacts.of(s)
    assert contact is not None
    assert steps.last_copy_to(db, org.id, uw.id, contact, clock.zone(db, org)) == monday + (
        timedelta(days=2)
    )


def test_a_persons_own_follow_up_draft_counts_from_the_organisations_moved_day(
    db: Session, uw: User, where: Place, monkeypatch: pytest.MonkeyPatch
) -> None:
    """On a review link whose today was moved forward, copying a person's own follow-up
    draft is a step on the moved day, as copying a prepared follow-up is (F10)."""
    monkeypatch.setattr(get_settings(), "allow_set_date", True)
    org = organisation_of(db)
    moved = clock.real_today(db, org) + timedelta(days=40)
    org.today_override = moved
    db.flush()
    s = file_at(db, where, uw)
    asked(db, s, uw, moved - timedelta(days=10))
    own = drafts.write(db, s, DraftTemplate.FOLLOW_UP, uw)
    drafts.copy(db, s, own, uw)
    db.flush()
    days = timedelta(days=settings_of(db).follow_up_days)
    before = _steps(db, s, moved + days - timedelta(days=1))
    assert before.copied == 1 and before.last_copy == moved and before.step is None
    assert _steps(db, s, moved + days).step == 2
    # The contact's week counts from the same day.
    contact = contacts.of(s)
    assert contact is not None
    assert steps.last_copy_to(db, org.id, uw.id, contact, clock.zone(db, org)) == moved


def test_copying_a_draft_again_keeps_the_first_copy(
    db: Session, uw: User, where: Place, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A draft is copied once (F10): copying it again, days later, moves neither the step
    nor the contact's week. Each person's first copy is logged, and only that."""
    monkeypatch.setattr(get_settings(), "allow_set_date", True)
    org = organisation_of(db)
    first = clock.real_today(db, org) + timedelta(days=40)
    org.today_override = first
    db.flush()
    s = file_at(db, where, uw)
    asked(db, s, uw, first - timedelta(days=10))
    own = drafts.write(db, s, DraftTemplate.FOLLOW_UP, uw)
    drafts.copy(db, s, own, uw)
    db.flush()
    copied_at = own.copied_at
    org.today_override = first + timedelta(days=5)
    db.flush()
    drafts.copy(db, s, own, uw)
    db.flush()
    assert own.copied_at == copied_at
    days = timedelta(days=settings_of(db).follow_up_days)
    assert _steps(db, s, first + days).step == 2  # still counted from the first copy
    contact = contacts.of(s)
    assert contact is not None
    assert steps.last_copy_to(db, org.id, uw.id, contact, clock.zone(db, org)) == first

    def logged() -> list[ActivityEvent]:
        return list(
            db.scalars(
                select(ActivityEvent).where(
                    ActivityEvent.subject_id == own.id, ActivityEvent.action == "draft.copied"
                )
            )
        )

    assert len(logged()) == 1
    # Another person's copy keeps the first copy too, and is logged once as theirs.
    other = next(u for u in underwriters(db) if u.id != uw.id)
    drafts.copy(db, s, own, other)
    drafts.copy(db, s, own, other)
    db.flush()
    assert own.copied_at == copied_at
    assert [e.actor_user_id for e in logged()].count(other.id) == 1
    assert steps.last_copy_to(db, org.id, other.id, contact, clock.zone(db, org)) == first


# -- the contact -------------------------------------------------------------------------


def test_the_contact_is_the_producer_then_the_office_then_the_broker() -> None:
    broker, office, producer = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()

    def of(**ids: uuid.UUID | None) -> contacts.Contact | None:
        return contacts.of(Submission(broker_id=broker, **ids))

    assert of(producer_id=producer, office_id=office) == contacts.Contact(broker, None, producer)
    assert of(office_id=office) == contacts.Contact(broker, office, None)
    assert of() == contacts.Contact(broker, None, None)


def test_two_files_of_one_underwriter_at_one_contact_give_one_follow_up(
    db: Session, uw: User, where: Place, monday: date
) -> None:
    a, b = file_at(db, where, uw), file_at(db, where, uw)
    asked(db, a, uw, monday)
    asked(db, b, uw, monday)
    run(db, monday + timedelta(days=7))
    (made,) = ready(db, uw, where)
    assert set(named(db, made)) == {a.id, b.id}
    assert made.body.count("Hello ") == 1 and made.body.count("Kind regards") == 1
    for s in (a, b):
        assert f"{s.insured.legal_name} ({s.reference})" in made.body
    assert f"(asked {monday.day} {monday.strftime('%B')})" in made.body
    assert made.producer_id == where.producer.id and made.office_id is None


def test_two_underwriters_at_one_contact_get_one_each(
    db: Session, where: Place, monday: date
) -> None:
    first, second = underwriters(db)[:2]
    a, b = file_at(db, where, first), file_at(db, where, second)
    asked(db, a, first, monday)
    asked(db, b, second, monday)
    run(db, monday + timedelta(days=7))
    (mine,) = ready(db, first, where)
    (theirs,) = ready(db, second, where)
    assert set(named(db, mine)) == {a.id} and set(named(db, theirs)) == {b.id}


def test_an_office_and_a_broker_are_contacts_of_their_own(
    db: Session, uw: User, where: Place, monday: date
) -> None:
    by_office = file_at(db, where, uw, level="office")
    by_broker = file_at(db, where, uw, level="broker")
    asked(db, by_office, uw, monday)
    asked(db, by_broker, uw, monday)
    run(db, monday + timedelta(days=7))
    (office,) = ready(db, uw, where, "office")
    (broker,) = ready(db, uw, where, "broker")
    assert office.office_id == where.office.id and office.producer_id is None
    assert broker.office_id is None and broker.producer_id is None
    assert office.body.startswith("Subject:") and "\n\nHello,\n\n" in office.body


# -- the week ------------------------------------------------------------------------------


def test_nothing_within_the_contact_days_and_what_falls_due_joins_the_next(
    db: Session, uw: User, where: Place, monday: date
) -> None:
    a, b = file_at(db, where, uw), file_at(db, where, uw)
    asked(db, a, uw, monday)
    day = monday + timedelta(days=7)
    run(db, day)
    (made,) = ready(db, uw, where)
    copy_on(db, made, uw, day)
    asked(db, b, uw, monday + timedelta(days=1))  # due the day after the copy
    for later in range(1, 7):
        run(db, day + timedelta(days=later))
        assert ready(db, uw, where) == [], f"prepared {later} days after the last copy"
    run(db, day + timedelta(days=7))
    (next_one,) = ready(db, uw, where)
    files = named(db, next_one)
    assert set(files) == {a.id, b.id}
    assert files[a.id].step == 2 and files[b.id].step == 1
    assert "Following up again" in next_one.body


# -- written again, withdrawn, never changed once copied ---------------------------------


def test_an_uncopied_follow_up_is_written_again_when_an_item_arrives(
    db: Session, uw: User, where: Place, monday: date
) -> None:
    a, b = file_at(db, where, uw), file_at(db, where, uw)
    items_a = asked(db, a, uw, monday)
    asked(db, b, uw, monday)
    day = monday + timedelta(days=7)
    run(db, day)
    (made,) = ready(db, uw, where)
    for item in items_a:
        ask.mark_received(db, a, item, uw)
    counts = run(db, day)
    assert counts["rewritten"] >= 1
    (again,) = ready(db, uw, where)
    assert again.id == made.id and set(named(db, again)) == {b.id}
    assert a.reference not in again.body


def test_an_uncopied_follow_up_is_withdrawn_when_nothing_is_due(
    db: Session, uw: User, where: Place, monday: date
) -> None:
    s = file_at(db, where, uw)
    items = asked(db, s, uw, monday)
    run(db, monday + timedelta(days=7))
    assert len(ready(db, uw, where)) == 1
    for item in items:
        ask.mark_received(db, s, item, uw)
    assert run(db, monday + timedelta(days=7))["withdrawn"] >= 1
    assert ready(db, uw, where) == []


def test_a_file_moved_to_another_underwriter_leaves_the_old_follow_up(
    db: Session, where: Place, monday: date
) -> None:
    first, second = underwriters(db)[:2]
    a, b = file_at(db, where, first), file_at(db, where, first)
    asked(db, a, first, monday)
    asked(db, b, first, monday)
    day = monday + timedelta(days=7)
    run(db, day)
    b.assigned_underwriter_id = second.id
    db.flush()
    run(db, day)
    (old,) = ready(db, first, where)
    assert set(named(db, old)) == {a.id}
    (new,) = ready(db, second, where)
    assert set(named(db, new)) == {b.id}


def test_a_copied_follow_up_never_changes(
    db: Session, uw: User, where: Place, monday: date
) -> None:
    s = file_at(db, where, uw)
    items = asked(db, s, uw, monday)
    day = monday + timedelta(days=7)
    run(db, day)
    (made,) = ready(db, uw, where)
    copy_on(db, made, uw, day)
    text_before, files_before = made.body, records.signature_of(db, made)
    for item in items:
        ask.mark_received(db, s, item, uw)
    run(db, day + timedelta(days=8))
    db.refresh(made)
    assert made.body == text_before and records.signature_of(db, made) == files_before
    # The one writer refuses to change it, and to withdraw it.
    with pytest.raises(records.Frozen):
        records.rewrite(db, made, [], "changed")
    with pytest.raises(records.Frozen):
        records.withdraw(db, made)
    with pytest.raises(records.Frozen):
        records.mark_copied(db, made, uw.id, at_noon(day))


# -- copying -------------------------------------------------------------------------------


def _today(db: Session) -> date:
    return clock.today(db, organisation_of(db))


def test_copying_logs_draft_copied_on_every_file_and_nothing_is_sent(
    db: Session, uw: User, where: Place
) -> None:
    a, b = file_at(db, where, uw), file_at(db, where, uw)
    today = _today(db)
    asked(db, a, uw, today - timedelta(days=10))
    asked(db, b, uw, today - timedelta(days=10))
    run(db, today)
    (made,) = ready(db, uw, where)
    done = copying.copy(db, uw, made.id)
    assert done.copied_at is not None and done.copied_by_user_id == uw.id
    for s in (a, b):
        (event,) = db.scalars(
            select(Event).where(Event.submission_id == s.id, Event.kind == EventKind.DRAFT_COPIED)
        ).all()
        assert event.measures == {"follow_up_id": str(made.id), "step": 1}
        assert event.subject_type == "follow_up" and event.subject_id == made.id
        assert event.actor_user_id == uw.id
    # No sent time anywhere: the workbench only knows a text was copied.
    for model in (FollowUp, FollowUpFile, Draft):
        columns = model.__table__.columns
        assert not [c.key for c in columns if "sent" in c.key]
    # Copying again changes nothing and logs nothing more.
    copying.copy(db, uw, made.id)
    assert (
        db.scalar(
            select(text("count(*)"))
            .select_from(Event)
            .where(Event.submission_id == a.id, Event.kind == EventKind.DRAFT_COPIED)
        )
        == 1
    )


def test_copying_one_whose_items_changed_is_refused_and_returns_the_new_text(
    db: Session, uw: User, where: Place
) -> None:
    a, b = file_at(db, where, uw), file_at(db, where, uw)
    today = _today(db)
    items_a = asked(db, a, uw, today - timedelta(days=10))
    asked(db, b, uw, today - timedelta(days=10))
    run(db, today)
    (made,) = ready(db, uw, where)
    for item in items_a:
        ask.mark_received(db, a, item, uw)
    with pytest.raises(copying.Changed) as refused:
        copying.copy(db, uw, made.id)
    again = refused.value.follow_up
    assert again is not None and again.id == made.id and again.copied_at is None
    assert set(named(db, again)) == {b.id} and a.reference not in again.body
    # Read again, it goes through.
    assert copying.copy(db, uw, made.id).copied_at is not None


def test_a_follow_up_is_read_and_copied_only_by_the_person_it_was_written_for(
    client: TestClient, sign_in: SignIn, db: Session, where: Place
) -> None:
    priya = next(u for u in db.scalars(select(User)) if u.name.startswith("Priya"))
    s = file_at(db, where, priya)
    today = _today(db)
    asked(db, s, priya, today - timedelta(days=10))
    run(db, today)
    (made,) = ready(db, priya, where)
    other = sign_in("halima")
    assert client.get(f"/api/follow-ups/{made.id}", headers=other).status_code == 404
    assert client.post(f"/api/follow-ups/{made.id}/copied", headers=other).status_code == 404
    assert str(made.id) not in {
        f["id"] for f in client.get("/api/follow-ups", headers=other).json()["ready"]
    }
    mine = sign_in("priya")
    listed = client.get("/api/follow-ups", headers=mine).json()
    assert str(made.id) in {f["id"] for f in listed["ready"]}
    panel = client.get(f"/api/submissions/{s.id}/follow-up", headers=mine).json()
    assert panel["follow_up"]["id"] == str(made.id) and panel["last_copied_at"] is None
    assert panel["contact"] == f"{where.producer.name} at {where.broker.name}"
    assert (
        client.get(f"/api/submissions/{s.id}/follow-up", headers=other).json()["follow_up"] is None
    )
    copied = client.post(f"/api/follow-ups/{made.id}/copied", headers=mine)
    assert copied.status_code == 200, copied.text
    assert copied.json()["copied_at"] is not None
    after = client.get(f"/api/submissions/{s.id}/follow-up", headers=mine).json()
    assert after["follow_up"] is None and after["last_copied_at"] is not None


def test_the_route_refuses_a_changed_follow_up_with_the_new_one(
    client: TestClient, sign_in: SignIn, db: Session, where: Place
) -> None:
    priya = next(u for u in db.scalars(select(User)) if u.name.startswith("Priya"))
    s = file_at(db, where, priya)
    today = _today(db)
    items = asked(db, s, priya, today - timedelta(days=10))
    run(db, today)
    (made,) = ready(db, priya, where)
    for item in items:
        ask.mark_received(db, s, item, priya)
    answer = client.post(f"/api/follow-ups/{made.id}/copied", headers=sign_in("priya"))
    assert answer.status_code == 409
    body = answer.json()
    assert body["code"] == "follow_up_changed"
    assert body["detail"] == "This follow-up has changed since it was written"
    assert body["follow_up"] is None  # nothing is due any more: withdrawn
    assert ready(db, priya, where) == []


# -- two ticks at once, and the same day twice -------------------------------------------


def test_the_job_waits_for_the_follow_up_lock(engine: Engine, db: Session, monday: date) -> None:
    org = organisation_of(db)
    with engine.connect() as other:
        other.execute(
            text("SELECT pg_advisory_lock(hashtext(:key))"), {"key": f"follow-ups:{org.id}"}
        )
        try:
            db.execute(text("SET LOCAL lock_timeout = '300ms'"))
            with pytest.raises(DBAPIError, match="lock timeout"):
                run(db, monday)
        finally:
            other.execute(
                text("SELECT pg_advisory_unlock(hashtext(:key))"), {"key": f"follow-ups:{org.id}"}
            )


def test_the_job_run_twice_for_one_day_changes_nothing(
    db: Session, uw: User, where: Place, monday: date
) -> None:
    s = file_at(db, where, uw)
    asked(db, s, uw, monday)
    day = monday + timedelta(days=7)
    run(db, day)
    (made,) = ready(db, uw, where)
    body, written = made.body, made.written_at
    again = run(db, day)
    assert again["written"] == 0 and again["rewritten"] == 0 and again["withdrawn"] == 0
    (same,) = ready(db, uw, where)
    assert same.id == made.id and same.body == body and same.written_at == written
    # Preparing the same contact twice in one transaction finds the one there is.
    org = organisation_of(db)
    contact = contacts.of(s)
    assert contact is not None
    outcome, found = prepare(db, org.id, uw.id, contact, day, settings_of(db), clock.zone(db, org))
    assert outcome == "unchanged" and found is not None and found.id == made.id


# -- a deleted email ---------------------------------------------------------------------


def test_deleting_a_file_takes_it_out_of_its_follow_ups(
    db: Session, uw: User, where: Place, monday: date
) -> None:
    a, b, c = (file_at(db, where, uw) for _ in range(3))
    for s in (a, b):
        asked(db, s, uw, monday)
    day = monday + timedelta(days=7)
    run(db, day)
    (copied,) = ready(db, uw, where)
    copy_on(db, copied, uw, day)
    asked(db, c, uw, monday)
    run(db, day + timedelta(days=7))
    (uncopied,) = ready(db, uw, where)
    assert set(named(db, uncopied)) == {a.id, b.id, c.id}

    counts = forgetting.forget(db, organisation_of(db).id, [a.id])
    db.expire_all()
    assert counts == {"rewritten": 1, "withdrawn": 0, "blanked": 1, "briefs": 0}
    # The uncopied one is written again without the file.
    assert set(named(db, uncopied)) == {b.id, c.id}
    assert a.reference not in uncopied.body and b.reference in uncopied.body
    # The copied one is blanked and removed; the other file keeps its step.
    db.refresh(copied)
    assert copied.body == "" and copied.removed_at is not None
    assert set(named(db, copied)) == {b.id}
    assert _steps(db, b, day + timedelta(days=7)).copied == 1


def test_the_email_deletion_calls_forget() -> None:
    from pathlib import Path

    source = (Path(__file__).resolve().parents[1] / "app/intake/deletion.py").read_text()
    call = source.index("forgetting.forget(db, org, affected)")
    assert call < source.index("delete(Submission).where(")


# -- the tick's numbers --------------------------------------------------------------------


def test_the_tick_numbers_are_changed_logged_and_bounded(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    owner = sign_in("margarethe")
    read = client.get("/api/tick/settings", headers=owner).json()
    assert {s["key"] for s in read["settings"]} == set(numbers.DEFAULTS)
    assert read["can_edit"] is True
    assert all(s["help"] for s in read["settings"])
    changed = client.put("/api/tick/settings", headers=owner, json={"quiet_days": 3})
    assert changed.status_code == 200, changed.text
    assert {s["key"]: s["value"] for s in changed.json()["settings"]}["quiet_days"] == 3
    assert settings_of(db).quiet_days == 3
    logged = db.scalar(
        select(text("count(*)"))
        .select_from(ActivityEvent)
        .where(ActivityEvent.action == "tick.settings_changed")
    )
    assert logged and logged >= 1
    assert (
        client.put("/api/tick/settings", headers=owner, json={"quiet_days": 0}).status_code == 422
    )
    assert (
        client.put("/api/tick/settings", headers=owner, json={"quiet_days": 3}).status_code == 422
    )
    manager = client.get("/api/tick/settings", headers=sign_in("constance")).json()
    assert manager["can_edit"] is False


def test_copying_a_text_written_again_since_it_was_read_is_refused(
    client: TestClient, sign_in: SignIn, db: Session, where: Place
) -> None:
    priya = next(u for u in db.scalars(select(User)) if u.name.startswith("Priya"))
    a, b = file_at(db, where, priya), file_at(db, where, priya)
    today = _today(db)
    asked(db, a, priya, today - timedelta(days=10))
    run(db, today)
    (made,) = ready(db, priya, where)
    read = made.written_at
    asked(db, b, priya, today - timedelta(days=10))  # the tick writes it again
    run(db, today)
    db.refresh(made)
    assert made.written_at != read and b.reference in made.body
    headers = sign_in("priya")
    stale = client.post(
        f"/api/follow-ups/{made.id}/copied", headers=headers, json={"written_at": read.isoformat()}
    )
    assert stale.status_code == 409 and stale.json()["code"] == "follow_up_changed"
    assert stale.json()["follow_up"]["body"] == made.body
    db.refresh(made)
    assert made.copied_at is None
    fresh = client.post(
        f"/api/follow-ups/{made.id}/copied",
        headers=headers,
        json={"written_at": made.written_at.isoformat()},
    )
    assert fresh.status_code == 200, fresh.text


def test_deleting_the_email_takes_its_file_out_of_follow_ups_and_briefs(
    upload: Callable[..., dict],  # type: ignore[type-arg]
    model: object,
    inbox: object,
    client: TestClient,
    sign_in: SignIn,
    db: Session,
    monday: date,
) -> None:
    """Through the deletion route: the email's file leaves the follow-ups that name it and
    every brief that names it (AGENTS.md: a deleted email takes what was read from it)."""
    from app.tick import brief as briefs
    from app.tick import standing

    priya = next(u for u in db.scalars(select(User)) if u.name.startswith("Priya"))
    email = upload(inbox.standard, who="priya")  # type: ignore[attr-defined]
    s = db.get_one(Submission, uuid.UUID(email["submissions"][0]["id"]))
    s.assigned_underwriter_id = priya.id
    s.stage = Stage.IN_REVIEW
    other = file_at(db, place(db), priya)
    other.broker_id, other.office_id, other.producer_id = s.broker_id, s.office_id, s.producer_id
    db.flush()
    contact = contacts.of(s)
    assert contact is not None and contacts.of(other) == contact
    org = organisation_of(db)
    day = monday
    item_s = AskItem(organisation_id=org.id, submission_id=s.id, kind="document",
                     label="Loss runs", field="loss_run", asked_on=day)  # fmt: skip
    db.add(item_s)
    other_items = asked(db, other, priya, day)
    db.flush()
    both = [
        records.Planned(s, 1, [item_s]),
        records.Planned(other, 1, other_items),
    ]
    copied = records.write(db, org.id, priya.id, contact, both, f"text naming {s.reference}")
    copy_on(db, copied, priya, day)
    uncopied = records.write(db, org.id, priya.id, contact, both, f"text naming {s.reference}")
    brief = briefs.write_brief(db, org, priya, day)
    # The brief says the uncopied follow-up is ready; the line names both files.
    brief.items = [
        *brief.items,
        {"kind": "follow_up_ready", "text": "A follow-up is ready to copy: 2 files",
         "key": str(uncopied.id), "follow_up_id": str(uncopied.id),
         "submission_ids": [str(s.id), str(other.id)]},
    ]  # fmt: skip
    manager = next(u for u in db.scalars(select(User)) if u.name.startswith("Constance"))
    managers = briefs.write_brief(db, org, manager, day)
    standing.standing_job(db, org, day)
    db.refresh(brief)
    db.refresh(managers)
    assert s.reference in str(brief.standing)

    def priyas_row() -> dict[str, int]:
        rows = managers.standing["team"]["underwriters"]
        return next(r for r in rows if r["user_id"] == str(priya.id))

    before = priyas_row()
    gone = briefs.file_counts(row_of(brief, s))
    name = s.insured.legal_name

    deleted = client.post(
        f"/api/intake/emails/{email['id']}/delete",
        headers=sign_in("constance"),
        json={"reason": "Real data"},
    )
    assert deleted.status_code == 200, deleted.text
    db.expire_all()
    assert db.get(Submission, s.id) is None
    db.refresh(uncopied)
    assert set(named(db, uncopied)) == {other.id} and s.reference not in uncopied.body
    db.refresh(copied)
    assert copied.body == "" and copied.removed_at is not None
    assert set(named(db, copied)) == {other.id}
    db.refresh(brief)
    assert s.reference not in str(brief.standing) and name not in str(brief.standing)
    assert s.reference not in str(brief.items)
    assert not [i for i in brief.items if i["kind"] == "follow_up_ready"]
    assert str(other.id) in {f["submission_id"] for f in brief.standing["files"]}
    # The manager's team counts of that day no longer count it.
    db.refresh(managers)
    after = priyas_row()
    for key, value in gone.items():
        assert after[key] == before[key] - value, key
    assert after["open"] == before["open"] - 1


def row_of(brief: Brief, s: Submission) -> dict[str, Any]:
    found: list[dict[str, Any]] = [
        f for f in brief.standing["files"] if f["submission_id"] == str(s.id)
    ]
    (entry,) = found
    return entry


@pytest.mark.parametrize("days", [None, 4, 5, 6], ids=["today", "friday", "saturday", "sunday"])
@pytest.mark.parametrize("copied", [False, True])
def test_reassignment_withholds_entire_follow_up(
    client: TestClient,
    sign_in: SignIn,
    db: Session,
    where: Place,
    copied: bool,
    days: int | None,
    monday: date,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.auth.cases import restrict
    from app.queue.shapes import activity_events
    from app.tick import brief as briefs
    from app.tick import standing
    from app.tick.shapes import brief_out, submission_events

    user = next(u for u in db.scalars(select(User)) if u.name.startswith("Priya"))
    first, second = file_at(db, where, user), file_at(db, where, user)
    org = organisation_of(db)
    if days is not None:
        monkeypatch.setattr(get_settings(), "allow_set_date", True)
        org.today_override = monday + timedelta(days=days)
    today = _today(db)
    for case in (first, second):
        asked(db, case, user, today - timedelta(days=10))
    run(db, today)
    (draft,) = ready(db, user, where)
    briefs.write_briefs(db, org, today)
    daily = db.scalars(select(Brief).where(Brief.user_id == user.id, Brief.for_date == today)).one()
    standing.standing_job(db, org, today)
    db.refresh(daily)
    for case in (first, second):
        assert row_of(daily, case)["follow_up"]["follow_up_id"] == str(draft.id)
    headers = sign_in("priya")
    url = f"/api/follow-ups/{draft.id}"
    panel = f"/api/submissions/{first.id}/follow-up"
    restrict(db, user)
    assert second.reference in client.get(url, headers=headers).json()["body"]
    assert str(draft.id) in client.get("/api/brief", headers=headers).text
    if copied:
        assert client.post(url + "/copied", headers=headers).status_code == 200
        assert client.get(panel, headers=headers).json()["last_copied_at"] is not None
        assert str(draft.id) in str(activity_events(db, user, first))
        assert str(draft.id) in str(submission_events(db, user, first))
    second.assigned_underwriter_id = None
    db.flush()
    assert client.get(url, headers=headers).status_code == 404
    assert client.post(url + "/copied", headers=headers).status_code == 404
    assert str(draft.id) not in client.get("/api/follow-ups", headers=headers).text
    after = client.get(panel, headers=headers).json()
    assert after["follow_up"] is None and after["last_copied_at"] is None
    assert str(draft.id) not in str(activity_events(db, user, first))
    assert str(draft.id) not in str(submission_events(db, user, first))
    response = brief_out(db, user, today, daily)
    brief = response.model_dump_json()
    assert str(draft.id) not in brief and second.reference not in brief
    assert first.reference in str(response.standing["files"])
    read = client.get("/api/brief", headers=headers)
    assert read.status_code == 200 and first.reference in read.text
    assert str(draft.id) not in read.text and second.reference not in read.text
    assert sum(response.standing["counts"].values()) == len(response.standing["files"])
    second.assigned_underwriter_id = user.id
    db.flush()
    assert str(draft.id) in brief_out(db, user, today, daily).model_dump_json()
    assert second.reference in client.get(url, headers=headers).json()["body"]
