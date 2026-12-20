"""The depth contract's machinery (Part 1): the event record, the version guard, the
clock, the tick and the brief, the technical lead and the display setting. Suggestions are
in `test_suggestions.py`."""

from __future__ import annotations

import ast
import re
import sys
from collections.abc import Callable, Iterator
from contextlib import nullcontext
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from app import activity, clock, events, listeners, tick, waiting
from app.config import get_settings
from app.enums import (
    ActorType,
    EventActor,
    EventKind,
    OutcomeKind,
    RoleKey,
    Stage,
    TickStatus,
    WaitingEndedBy,
    WaitingParty,
)
from app.handoff import outcomes
from app.models import (
    ActivityEvent,
    Brief,
    Event,
    Organisation,
    Submission,
    TickRun,
    TickSettings,
    User,
    WaitingOn,
)
from app.seed import _alembic_config
from app.tick import brief as briefs
from app.tick import standing
from app.workflow.moves import move_stage
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

SignIn = Callable[[str], dict[str, str]]
APP = Path(__file__).resolve().parents[1] / "app"


def _person(db: Session, key: RoleKey, index: int = 0) -> User:
    people = sorted(
        (u for u in db.scalars(select(User)) if key in u.role_keys), key=lambda u: u.name
    )
    return people[index]


def _organisation(db: Session) -> Organisation:
    return db.scalars(select(Organisation)).one()


def _extracted(db: Session, index: int = 0) -> Submission:
    return db.scalars(
        select(Submission)
        .where(Submission.reference.startswith("SUB-"), Submission.stage == Stage.EXTRACTED)
        .order_by(Submission.reference)
        .offset(index)
        .limit(1)
    ).one()


def _open(db: Session, index: int = 0) -> Submission:
    """One of the seeded book's open submissions past extraction."""
    return db.scalars(
        select(Submission)
        .where(
            Submission.reference.startswith("SUB-"),
            Submission.stage.in_([Stage.TRIAGED, Stage.IN_REVIEW]),
        )
        .order_by(Submission.reference)
        .offset(index)
        .limit(1)
    ).one()


def _events(db: Session, submission: Submission) -> list[Event]:
    return list(
        db.scalars(
            select(Event).where(Event.submission_id == submission.id).order_by(Event.occurred_at)
        )
    )


@pytest.fixture
def settable(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """A review link: "today" may be set."""
    monkeypatch.setattr(get_settings(), "allow_set_date", True)
    yield


# -- the event record ---------------------------------------------------------------


def test_the_event_record_rejects_update_delete_and_truncate(db: Session) -> None:
    event_id = db.scalars(select(Event.id).limit(1)).one()
    for statement in [
        "UPDATE event SET kind = 'scored' WHERE id = :id",
        "DELETE FROM event WHERE id = :id",
        "TRUNCATE event",
    ]:
        with pytest.raises(DBAPIError, match="append-only"), db.begin_nested():
            db.execute(text(statement), {"id": event_id})
    assert db.get(Event, event_id) is not None


# Dotted strings in the code that look like actions and are not: field paths, file
# names, model task names.
NOT_ACTIONS = {
    "document.classify", "document.id", "endorsement.id", "guide.ask", "guide.draft",
    "guide.reply", "outcome.id", "outside_finding.id", "profitability.csv", "rule.id",
    "rules.xlsx", "submission.effective_date",
    "installation.id", "installation.complete",  # paired store marker filenames
    "submission.id", "submission.lines", "submission.prior_carrier",
    "playbook.draft", "playbook.spot",  # model tasks
    "triage.assistant",
    "draft.follow_up", "factors.csv",  # a model task, a default filename
    "class_table.id",  # a foreign key's target
    "outcome_import.id",  # a foreign key's target
    "follow_up.id",  # a foreign key's target
    "broker.id", "broker.office", "broker.retailer",  # a foreign key's target, field paths
    "agent.custom_tool_use", "agent.tool_use", "agent.tool_result",  # the platform's events
}  # fmt: skip


def _action_literals() -> set[str]:
    """Every dotted string in the code whose first part names something the activity log
    records actions about."""
    prefixes = {key.split(".")[0] for key in (*events.MAPPED, *events.NOT_EVENTS)}
    found = set()
    for path in APP.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and re.fullmatch(r"[a-z_]+\.[a-z_]+", node.value)
                and node.value.split(".")[0] in prefixes
            ):
                found.add(node.value)
    return found - NOT_ACTIONS


def test_every_action_in_the_code_makes_an_event_or_is_listed_as_none() -> None:
    known = set(events.MAPPED) | events.NOT_EVENTS
    assert not set(events.MAPPED) & events.NOT_EVENTS, "an action both mapped and not"
    missing = _action_literals() - known
    assert missing == set(), (
        "actions in neither events.MAPPED nor events.NOT_EVENTS: add each to one of them"
    )


def test_every_action_logged_by_the_seed_is_known(db: Session) -> None:
    logged = set(db.scalars(select(ActivityEvent.action).distinct()))
    assert logged - (set(events.MAPPED) | events.NOT_EVENTS) == set()


def test_an_event_holds_only_its_kinds_measures(db: Session) -> None:
    for event in db.scalars(select(Event)).all():
        assert set(event.measures) <= set(events.MEASURES.get(event.kind, ())), event.kind


def test_moves_set_completed_and_closed_and_write_their_events(db: Session) -> None:
    submission = _extracted(db)
    person = _person(db, RoleKey.UNDERWRITER)
    for stage in (Stage.CLEARED, Stage.TRIAGED, Stage.IN_REVIEW, Stage.READY_FOR_RATING):
        move_stage(db, submission, stage, user=person)
    db.flush()
    assert submission.completed_at is not None
    assert submission.closed_at is None
    # An ending from ready for rating is a recorded outcome: its event takes the date the
    # outcome happened, not the moment it was entered.
    happened = clock.today(db, submission.organisation_id) - timedelta(days=2)
    outcomes.record(db, submission, person, kind=OutcomeKind.WITHDRAWN, occurred_on=happened)
    db.flush()
    assert submission.closed_at is not None
    kinds = [e.kind for e in _events(db, submission) if e.kind != EventKind.WITHDRAWN] + [
        EventKind.WITHDRAWN
    ]
    tail = kinds[-5:]
    assert tail == [
        EventKind.CLEARED,
        EventKind.TRIAGED,
        EventKind.MOVED_TO_REVIEW,
        EventKind.COMPLETED,
        EventKind.WITHDRAWN,
    ]
    withdrawn = next(e for e in _events(db, submission) if e.kind == EventKind.WITHDRAWN)
    assert withdrawn.occurred_at.date() == happened
    assert withdrawn.stage_to == Stage.WITHDRAWN
    assert kinds.count(EventKind.WITHDRAWN) == 1
    completed = next(e for e in _events(db, submission) if e.kind == EventKind.COMPLETED)
    assert completed.stage_from == Stage.IN_REVIEW
    assert completed.stage_to == Stage.READY_FOR_RATING
    assert completed.actor_type == EventActor.PERSON
    assert completed.actor_user_id == person.id
    assert completed.activity_event_id is not None


def test_an_action_that_makes_no_event_writes_none(db: Session) -> None:
    submission = _extracted(db)
    before = len(_events(db, submission))
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="submission.note_added",
        subject_type="submission",
        subject_id=submission.id,
        submission_id=submission.id,
        summary="A note",
        user=_person(db, RoleKey.UNDERWRITER),
    )
    db.flush()
    assert len(_events(db, submission)) == before


def test_the_seeded_history_has_its_opening_quote_and_ending(db: Session) -> None:
    closed = db.scalars(
        select(Submission)
        .where(Submission.stage == Stage.BOUND, Submission.closed_at.is_not(None))
        .limit(1)
    ).one()
    found = {e.kind: e for e in _events(db, closed)}
    assert {EventKind.SUBMISSION_OPENED, EventKind.QUOTED, EventKind.BOUND} <= set(found)
    assert all(e.actor_type == EventActor.IMPORT for e in found.values())
    opened = found[EventKind.SUBMISSION_OPENED].occurred_at
    assert opened.date() == closed.received_at.date()
    assert found[EventKind.BOUND].occurred_at == closed.closed_at


def test_opening_a_file_is_an_event_and_moves_nothing(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    submission = _extracted(db)
    version = submission.version
    logged = db.scalar(
        select(func.count())
        .select_from(ActivityEvent)
        .where(ActivityEvent.submission_id == submission.id)
    )
    response = client.post(f"/api/submissions/{submission.id}/opened", headers=sign_in("priya"))
    assert response.status_code == 204
    db.refresh(submission)
    assert submission.version == version
    assert [e.kind for e in _events(db, submission)][-1] == EventKind.FILE_OPENED
    assert (
        db.scalar(
            select(func.count())
            .select_from(ActivityEvent)
            .where(ActivityEvent.submission_id == submission.id)
        )
        == logged
    )
    listed = client.get(f"/api/submissions/{submission.id}/events", headers=sign_in("constance"))
    assert listed.status_code == 200
    assert listed.json()[-1]["kind"] == "file_opened"


def test_the_migration_backfills_events_times_and_waits(
    engine: Engine, restore_seeded_book: Callable[[], None]
) -> None:
    """Down to before the depth tables and up again: the activity log gives the events,
    the stage changes give completed and closed, and a waiting mark becomes a row."""
    config = _alembic_config()

    def scalar(sql: str) -> Any:
        with engine.connect() as connection:
            return connection.execute(text(sql)).scalar_one()

    stage_changes = scalar(
        "SELECT count(*) FROM activity_event WHERE action = 'submission.stage_changed'"
        " AND details->>'to_stage' <> 'received'"
        # An ending from ready for rating is counted from its outcome instead.
        " AND NOT (details->>'from_stage' = 'ready_for_rating'"
        " AND details->>'to_stage' IN ('bound', 'lost', 'withdrawn', 'declined', 'blocked'))"
    )
    waiting_before = scalar("SELECT count(*) FROM waiting_on WHERE ended_at IS NULL")
    assert waiting_before >= 1
    try:
        command.downgrade(config, "0012")
        command.upgrade(config, "head")
        assert (
            scalar(
                "SELECT count(*) FROM event e JOIN activity_event a ON a.id = e.activity_event_id"
                " WHERE a.action = 'submission.stage_changed'"
            )
            == stage_changes
        )
        assert scalar("SELECT count(*) FROM event WHERE kind = 'submission_opened'") > 0
        assert (
            scalar(
                "SELECT count(*) FROM submission WHERE stage = 'ready_for_rating'"
                " AND completed_at IS NULL"
            )
            == 0
        )
        assert (
            scalar(
                "SELECT count(*) FROM submission"
                " WHERE stage IN ('bound', 'lost', 'declined', 'withdrawn') AND closed_at IS NULL"
            )
            == 0
        )
        assert scalar("SELECT count(*) FROM waiting_on WHERE ended_at IS NULL") == waiting_before
        assert scalar("SELECT count(*) FROM tick_settings") == 1
    finally:
        restore_seeded_book()


# -- the version guard --------------------------------------------------------------


def _note(
    client: TestClient, headers: dict[str, str], submission: Submission, version: object
) -> Any:
    sent = {**headers, **({"X-Submission-Version": str(version)} if version is not None else {})}
    return client.post(
        f"/api/submissions/{submission.id}/notes", headers=sent, json={"text": "Checked"}
    )


def test_a_stale_action_is_refused_and_changes_nothing(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    submission = _extracted(db)
    headers = sign_in("priya")
    drawn = client.get(f"/api/submissions/{submission.id}", headers=headers).json()["version"]
    # Someone else changes the file after it was drawn.
    assert _note(client, sign_in("halima"), submission, drawn).status_code == 201
    logged = db.scalar(select(func.count()).select_from(ActivityEvent))
    refused = _note(client, headers, submission, drawn)
    assert refused.status_code == 409
    assert refused.json()["code"] == "file_changed"
    assert refused.json()["detail"].startswith("This file has changed since you opened it")
    assert db.scalar(select(func.count()).select_from(ActivityEvent)) == logged
    current = client.get(f"/api/submissions/{submission.id}", headers=headers).json()["version"]
    assert current == drawn + 1
    assert _note(client, headers, submission, current).status_code == 201


def test_a_guarded_write_requires_the_displayed_version(
    raw_client: TestClient, sign_in: SignIn, db: Session
) -> None:
    submission = _extracted(db)
    headers = sign_in("priya")
    read = raw_client.get(f"/api/submissions/{submission.id}", headers=headers)
    assert read.status_code == 200
    version = read.json()["version"]
    for invalid in (None, "", "invalid"):
        refused = _note(raw_client, headers, submission, invalid)
        assert refused.status_code == 409
        assert refused.json()["code"] == "file_changed"
        assert refused.json()["version"] == version
    assert _note(raw_client, headers, submission, version).status_code == 201


def test_every_entry_naming_the_submission_raises_its_version(db: Session) -> None:
    submission = _extracted(db)
    before = submission.version
    waiting.set_waiting(
        db, submission, WaitingParty.BROKER, "Loss runs", None, _person(db, RoleKey.UNDERWRITER),
        summary="Waiting on the broker: Loss runs",
    )  # fmt: skip
    db.flush()
    assert submission.version == before + 1


def test_work_a_listener_does_after_a_change_does_not_raise_the_version_again(
    db: Session,
) -> None:
    submission = _extracted(db)
    before = submission.version
    db.info[listeners.FOLLOW_UP] = True
    try:
        activity.record(
            db,
            organisation_id=submission.organisation_id,
            action="rules.evaluated",
            subject_type="submission",
            subject_id=submission.id,
            submission_id=submission.id,
            summary="Ran the appetite rules",
            actor_type=ActorType.SYSTEM,
            actor_label="rules",
        )
        db.flush()
    finally:
        db.info.pop(listeners.FOLLOW_UP)
    db.refresh(submission)
    assert submission.version == before


# -- waiting on ---------------------------------------------------------------------


def test_one_open_wait_per_submission(db: Session) -> None:
    submission = _extracted(db)
    person = _person(db, RoleKey.UNDERWRITER)
    waiting.set_waiting(db, submission, WaitingParty.BROKER, "Loss runs", None, person, summary="w")
    with pytest.raises(waiting.Refused):
        waiting.set_waiting(db, submission, WaitingParty.BROKER, "More", None, person, summary="w")
    with pytest.raises(DBAPIError), db.begin_nested():
        db.add(
            WaitingOn(
                organisation_id=submission.organisation_id,
                submission_id=submission.id,
                party=WaitingParty.UNDERWRITER,
                since=datetime.now(UTC),
            )
        )
        db.flush()
    waiting.end_waiting(db, submission, WaitingEndedBy.PERSON, person, summary="r")
    db.flush()
    assert submission.waiting is None
    kinds = [e.kind for e in _events(db, submission)][-2:]
    assert kinds == [EventKind.WAITING_STARTED, EventKind.WAITING_ENDED]


# -- the clock ----------------------------------------------------------------------


def test_with_the_setting_off_the_route_is_refused_and_an_override_ignored(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    organisation = _organisation(db)
    real = clock.real_today(db, organisation)
    organisation.today_override = real + timedelta(days=5)
    db.flush()
    assert clock.today(db, organisation) == real
    response = client.post(
        "/api/clock",
        headers=sign_in("rowan"),
        json={"today": (real + timedelta(days=6)).isoformat()},
    )
    assert response.status_code == 409
    assert client.get("/api/clock", headers=sign_in("priya")).json()["can_set"] is False


def test_a_set_date_the_real_date_has_passed_gives_way_to_the_real_date(
    client: TestClient, sign_in: SignIn, db: Session, settable: None
) -> None:
    organisation = _organisation(db)
    real = clock.real_today(db, organisation)
    organisation.today_override = real - timedelta(days=3)
    db.flush()
    assert clock.today(db, organisation) == real
    assert clock.now(db, organisation).astimezone(clock.zone(db, organisation)).date() == real
    # Moving forward counts from the real date, not from the day gone by.
    response = client.post(
        "/api/clock",
        headers=sign_in("rowan"),
        json={"today": real.isoformat()},
    )
    assert response.status_code == 409
    response = client.post(
        "/api/clock",
        headers=sign_in("rowan"),
        json={"today": (real + timedelta(days=1)).isoformat()},
    )
    assert response.status_code == 200, response.text
    assert response.json()["today"] == (real + timedelta(days=1)).isoformat()


def test_moving_today_moves_the_windows_and_runs_the_tick_for_each_day(
    client: TestClient, sign_in: SignIn, db: Session, settable: None
) -> None:
    organisation = _organisation(db)
    real = clock.real_today(db, organisation)
    # An outcome dated three days ahead is "in the future" today…
    assert outcome_allowed(db, real + timedelta(days=3)) is False
    response = client.post(
        "/api/clock",
        headers=sign_in("rowan"),
        json={"today": (real + timedelta(days=3)).isoformat()},
    )
    assert response.status_code == 200, response.text
    assert response.json()["today"] == (real + timedelta(days=3)).isoformat()
    # …and is not once today has moved.
    assert outcome_allowed(db, real + timedelta(days=3)) is True
    runs = db.scalars(
        select(TickRun.as_of)
        .where(TickRun.organisation_id == organisation.id)
        .order_by(TickRun.as_of)
    ).all()
    assert runs[-3:] == [real + timedelta(days=n) for n in (1, 2, 3)]
    back = client.post("/api/clock", headers=sign_in("rowan"), json={"today": real.isoformat()})
    assert back.status_code == 409


def outcome_allowed(db: Session, day: date) -> bool:
    """Whether the outcome date check lets `day` through, as the API asks it."""
    return day <= clock.today(db, _organisation(db)) + timedelta(days=1)


# -- the tick and the brief ---------------------------------------------------------


def test_the_tick_is_safe_to_run_twice(db: Session) -> None:
    organisation = _organisation(db)
    day = clock.today(db, organisation)
    tick.run(db, organisation, day)
    priya = _person(db, RoleKey.UNDERWRITER, 1)
    first = db.scalars(select(Brief).where(Brief.user_id == priya.id, Brief.for_date == day)).one()
    first.opened_at = datetime.now(UTC)
    db.flush()
    again = tick.run(db, organisation, day)
    assert again.status == TickStatus.DONE
    rows = db.scalars(select(Brief).where(Brief.user_id == priya.id, Brief.for_date == day)).all()
    assert len(rows) == 1
    assert rows[0].opened_at is not None
    people = db.scalar(select(func.count()).select_from(User).where(User.is_active))
    assert again.jobs["write_briefs"]["briefs"] == people


def boom(db: Session, organisation: Organisation, as_of: date) -> dict[str, int]:
    raise RuntimeError("a job that fails")


def test_a_failing_job_does_not_stop_the_brief(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tick, "JOBS", ("tests.test_depth_machinery:boom", *tick.JOBS))
    organisation = _organisation(db)
    day = clock.today(db, organisation) + timedelta(days=40)
    run = tick.run(db, organisation, day)
    assert run.status == TickStatus.FAILED
    assert "error" in run.jobs["boom"]
    assert run.jobs["write_briefs"]["briefs"] > 0
    written = db.scalar(select(func.count()).select_from(Brief).where(Brief.for_date == day))
    assert written is not None and written > 0


def test_a_brief_holds_only_its_own_persons_files(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    organisation = _organisation(db)
    priya = next(u for u in db.scalars(select(User)) if u.name.startswith("Priya"))
    submission = _open(db, 2)
    if submission.waiting is not None:
        submission = _open(db, 3)
    submission.assigned_underwriter_id = priya.id
    db.flush()
    waiting.set_waiting(db, submission, WaitingParty.BROKER, "Loss runs", None, priya, summary="w")
    wait = submission.waiting
    assert wait is not None
    day = clock.today(db, organisation)
    wait.since = datetime.combine(day - timedelta(days=10), time(12), clock.zone(db, organisation))
    db.flush()
    tick.run(db, organisation, day)
    mine = client.get(f"/api/brief/{day.isoformat()}", headers=sign_in("priya")).json()
    assert mine["written"] is True
    assigned = {
        str(s.id)
        for s in db.scalars(
            select(Submission).where(Submission.assigned_underwriter_id == priya.id)
        )
    }
    ids = {i["submission_id"] for i in mine["items"] if i.get("submission_id")}
    assert ids <= assigned
    # What stands is on the file's row, not repeated as an item (depth contract 15, F9).
    assert not [i for i in mine["items"] if i["kind"] in ("attention", "waiting", "unassigned")]
    rows = {f["submission_id"]: f for f in mine["standing"]["files"]}
    assert set(rows) <= assigned
    assert "waiting on the broker for Loss runs, 10 days" in rows[str(submission.id)]["line"]
    others = client.get(f"/api/brief/{day.isoformat()}", headers=sign_in("halima")).json()
    assert all(i.get("submission_id") != str(submission.id) for i in others["items"])
    assert all(f["submission_id"] != str(submission.id) for f in others["standing"]["files"])
    # Opening marks it read.
    opened = client.post(f"/api/brief/{day.isoformat()}/opened", headers=sign_in("priya")).json()
    assert opened["opened_at"] is not None


def test_an_empty_day_writes_a_brief_that_says_so(db: Session) -> None:
    organisation = _organisation(db)
    lead = _person(db, RoleKey.TECHNICAL_LEAD)
    brief = briefs.write_brief(db, organisation, lead, clock.today(db, organisation))
    assert brief.items == []


def test_a_manager_is_told_of_triaged_work_nobody_has(db: Session) -> None:
    """In the team's files of the standing picture now, not an item (depth contract 15,
    F4 and F9)."""
    organisation = _organisation(db)
    submission = _open(db, 4)
    submission.stage = Stage.TRIAGED
    submission.assigned_underwriter_id = None
    db.flush()
    day = clock.today(db, organisation)
    briefs.write_briefs(db, organisation, day)
    standing.standing_job(db, organisation, day)
    manager = _person(db, RoleKey.UNDERWRITING_MANAGER)
    brief = db.scalars(
        select(Brief).where(Brief.user_id == manager.id, Brief.for_date == day)
    ).one()
    team = brief.standing["team"]
    nobody = set(
        db.scalars(
            select(Submission.reference).where(
                Submission.organisation_id == organisation.id,
                Submission.stage == Stage.TRIAGED,
                Submission.assigned_underwriter_id.is_(None),
            )
        )
    )
    assert submission.reference in nobody and team["unassigned_count"] == len(nobody)
    listed = [u["reference"] for u in team["unassigned"]]
    assert listed == sorted(nobody)[: briefs.MOST_UNASSIGNED]
    assert not [i for i in brief.items if i["kind"] in ("unassigned", "unassigned_more")]


# -- the technical lead and the display setting --------------------------------------


def test_the_technical_lead_reads_suggestions_and_feedback_and_no_submission(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    headers = sign_in("wendeline")
    me = client.get("/api/me", headers=headers).json()
    assert [r["key"] for r in me["roles"]] == ["technical_lead"]
    assert client.get("/api/feedback", headers=headers).status_code == 200
    assert client.get("/api/suggestions", headers=headers).status_code == 200
    submission = _extracted(db)
    for path in ("/api/submissions", f"/api/submissions/{submission.id}", "/api/intake/emails"):
        assert client.get(path, headers=headers).status_code == 403, path


def test_the_account_holds_only_the_theme(client: TestClient, sign_in: SignIn) -> None:
    # One set of colours: no palette and no signal mode.
    priya = sign_in("priya")
    me = client.get("/api/me", headers=priya).json()
    assert "palette" not in me and "signals" not in me
    # A field the account does not have is ignored, as any unknown field is: the theme is
    # still saved, and nothing else appears.
    changed = client.patch(
        "/api/me", headers=priya, json={"theme": "dark", "palette": "ciel", "signals": "cvi"}
    )
    assert changed.status_code == 200
    body = changed.json()
    assert body["theme"] == "dark"
    assert "palette" not in body and "signals" not in body
    client.patch("/api/me", headers=priya, json={"theme": me["theme"]})


def test_each_days_brief_counts_from_its_own_day(db: Session) -> None:
    organisation = _organisation(db)
    priya = next(u for u in db.scalars(select(User)) if u.name.startswith("Priya"))
    submission = _open(db, 5)
    if submission.waiting is not None:
        submission = _open(db, 6)
    submission.assigned_underwriter_id = priya.id
    waiting.set_waiting(db, submission, WaitingParty.BROKER, "Loss runs", None, priya, summary="w")
    assert submission.waiting is not None
    today = clock.today(db, organisation)
    submission.waiting.since = datetime.combine(
        today - timedelta(days=5), time(12), clock.zone(db, organisation)
    )
    db.flush()

    def said(as_of: date) -> str:
        briefs.write_briefs(db, organisation, as_of)
        standing.standing_job(db, organisation, as_of)
        brief = db.scalars(
            select(Brief).where(Brief.user_id == priya.id, Brief.for_date == as_of)
        ).one()
        (row,) = [f for f in brief.standing["files"] if f["submission_id"] == str(submission.id)]
        return str(row["line"])

    assert "waiting on the broker for Loss runs, 5 days" in said(today)
    assert "waiting on the broker for Loss runs, 8 days" in said(today + timedelta(days=3))


def test_a_person_added_after_the_first_seed_is_added_to_an_existing_database(
    db: Session,
) -> None:
    from app.seed.organisation import add_missing_people

    lead = _person(db, RoleKey.TECHNICAL_LEAD)
    db.execute(text("DELETE FROM user_role WHERE user_id = :id"), {"id": lead.id})
    db.execute(text("DELETE FROM app_user WHERE id = :id"), {"id": lead.id})
    db.expunge_all()
    assert add_missing_people(db) == ["Wendeline Marchetti"]
    assert add_missing_people(db) == []
    assert RoleKey.TECHNICAL_LEAD in _person(db, RoleKey.TECHNICAL_LEAD).role_keys


def test_seed_writes_a_brief_with_the_assigned_files(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    day = db.scalars(select(Brief.for_date).distinct()).one()
    brief = client.get(f"/api/brief/{day}", headers=sign_in("priya")).json()
    assert brief["for_date"] == day.isoformat()
    assert brief["written"] and brief["standing"]["files"]


def test_scheduled_brief_every_local_day(
    client: TestClient, sign_in: SignIn, db: Session, monkeypatch: pytest.MonkeyPatch, monday: date
) -> None:
    from unittest.mock import Mock

    from app.tick import __main__ as schedule

    org = _organisation(db)
    priya = next(u for u in db.scalars(select(User)) if u.name.startswith("Priya"))
    case = _open(db)
    case.assigned_underwriter_id = priya.id
    settings = db.scalars(select(TickSettings).where(TickSettings.organisation_id == org.id)).one()
    settings.brief_hour = 8
    _person(db, RoleKey.TECHNICAL_LEAD).is_active = False
    db.flush()
    headers = sign_in("priya")
    people = set(db.scalars(select(User.id).where(User.is_active)))
    zone = clock.zone(db, org)
    friday = monday - timedelta(days=3)
    monkeypatch.setattr(sys, "argv", ["app.tick", "--if-due"])
    monkeypatch.setattr(schedule, "get_sessionmaker", lambda: lambda: nullcontext(db))

    at_check = Mock()
    monkeypatch.setattr(schedule, "datetime", at_check)
    monkeypatch.setattr(clock, "datetime", at_check)
    monkeypatch.setattr(briefs, "datetime", at_check)

    def check_at(day: date, hour: int) -> None:
        instant = datetime.combine(day, time(hour, 7), zone).astimezone(UTC)
        at_check.now.side_effect = instant.astimezone
        schedule.main()

    def today() -> dict[str, Any]:
        response = client.get("/api/brief", headers=headers)
        assert response.status_code == 200
        return dict(response.json())

    monkeypatch.setattr(get_settings(), "tick_on_schedule", False)
    check_at(friday, 8)
    assert not today()["written"]
    monkeypatch.setattr(get_settings(), "tick_on_schedule", True)
    expected_replies: list[datetime] = []
    for offset in range(7):
        day = friday + timedelta(days=offset)
        check_at(day, 7)
        pending = today()
        assert pending["for_date"] == day.isoformat()
        assert pending["working_day"] and not pending["written"]
        assert pending["items"] == [] and not pending["standing"]
        if offset:
            assert pending["earlier"][0] == (day - timedelta(days=1)).isoformat()
        check_at(day, 8)
        written = today()
        assert written["written"] and written["for_date"] == day.isoformat()
        assert datetime.fromisoformat(written["written_at"]) == datetime.combine(
            day, time(8, 7), zone
        )
        assert written["standing"]["files"] and "team" not in written["standing"]
        assert set(db.scalars(select(Brief.user_id).where(Brief.for_date == day))) == people
        assert client.get(f"/api/brief/{day}", headers=headers).json() == written
        replies = [
            item["at"]
            for item in written["items"]
            if item["kind"] == "broker_replied" and item["submission_id"] == str(case.id)
        ]
        assert [datetime.fromisoformat(at) for at in replies] == expected_replies

        # A reply after the cutoff belongs only to the next local day's brief.
        replied_at = datetime.combine(day, time(23), zone).astimezone(UTC)
        expected_replies = [replied_at]
        activity.record(
            db,
            organisation_id=org.id,
            action="submission.broker_replied",
            subject_type="submission",
            subject_id=case.id,
            submission_id=case.id,
            summary="The broker replied",
            actor_type=ActorType.SYSTEM,
            actor_label="intake",
            details={"ended_by": "reply"},
            occurred_at=replied_at,
        )
        db.flush()
        check_at(day, 23)  # Already tomorrow in UTC.
        assert today() == written
        receipt = db.scalars(select(TickRun).where(TickRun.as_of == day)).one()
        assert receipt.status == TickStatus.DONE
        assert receipt.jobs["write_briefs"]["briefs"] == len(people)
        assert receipt.jobs["standing_job"]["pictures"] == len(people)
        assert receipt.jobs["weekly_job"]["memo"] == int(day in (friday, monday))
