"""A draft changes only while it is still a draft, and a submission never carries numbers
its sender could not see: a change reads the version's status again under a lock, and the
score settings wait while the assistant that made them is replying."""

from __future__ import annotations

import sys
import time
import uuid
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from threading import Event
from typing import Any

import pytest
from app import approval, llm
from app.auth.deps import SESSION_HEADER
from app.db import get_sessionmaker
from app.enums import ConfigKind, Decision, GuideNoteKind, RuleOrigin, VersionStatus
from app.main import app
from app.models import ActivityEvent, Approval, ConfigVersion, GuideNote, Rule, User
from app.rules import versions
from app.rules.check import RuleSpec
from app.triage import assistant, replay
from app.triage import settings as score_settings
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).parent))
from test_approval import _load

Headers = dict[str, str]
SignIn = Callable[[str], Headers]
STILL_REPLYING = "the assistant is still replying to your last message"


# -- every change reads the status again --------------------------------------------------

CHANGES = (
    "add a rule",
    "edit a rule",
    "remove a rule",
    "decide a rule",
    "decide a note",
    "decide all",
    "discard",
    "edit the score settings",
)


def _spec(rule: Rule, name: str) -> RuleSpec:
    return RuleSpec(
        name=name,
        rule_set=rule.rule_set,
        applies_to=str(rule.applies_to),
        line=str(rule.line) if rule.line else None,
        conditions=[(c["field"], c["is"], c["value"]) for c in rule.conditions],
        outcome=str(rule.outcome),
        message=rule.message,
    )


def _change(
    what: str, client: TestClient, sign_in: SignIn, db: Session
) -> tuple[ConfigVersion, Callable[[], object]]:
    """A draft already read into the session, and one change to it."""
    owner = db.scalars(select(User).where(User.name.startswith("Margarethe"))).one()
    if what == "edit the score settings":
        version = score_settings.create_draft(db, owner)
        held = score_settings.settings_of(db, version)
        assert held is not None
        values = {**held.values(), "points_prefer": "7"}
        return version, lambda: score_settings.edit_draft(db, owner, version, values)
    version = db.get_one(ConfigVersion, uuid.UUID(_load(client, sign_in("margarethe"))["id"]))
    rule = db.scalars(
        select(Rule).where(Rule.version_id == version.id).order_by(Rule.ordinal).limit(1)
    ).one()
    note = GuideNote(
        organisation_id=version.organisation_id,
        version_id=version.id,
        text="Ask what the premises are used for",
        kind=GuideNoteKind.NOTE,
        origin=RuleOrigin.MANUAL,
        decision=Decision.UNDECIDED,
    )
    db.add(note)
    db.flush()
    changes: dict[str, Callable[[], object]] = {
        "add a rule": lambda: versions.add_rule(db, owner, version, _spec(rule, "One more")),
        "edit a rule": lambda: versions.edit_rule(db, owner, rule, _spec(rule, "Renamed")),
        "remove a rule": lambda: versions.remove_rule(db, owner, rule),
        "decide a rule": lambda: versions.decide_rule(db, owner, rule, Decision.REJECTED),
        "decide a note": lambda: versions.decide_note(db, owner, note, Decision.REJECTED),
        "decide all": lambda: versions.decide_all(db, owner, version, Decision.REJECTED),
        "discard": lambda: versions.discard(db, owner, version),
    }
    return version, changes[what]


@pytest.mark.parametrize("what", CHANGES)
def test_a_change_reads_the_status_again(
    what: str, client: TestClient, sign_in: SignIn, db: Session
) -> None:
    version, change = _change(what, client, sign_in, db)
    assert version.status == VersionStatus.DRAFT
    # Another request sends it for approval: the row changes, what was read does not.
    db.execute(
        update(ConfigVersion)
        .where(ConfigVersion.id == version.id)
        .values(status=VersionStatus.SUBMITTED)
        .execution_options(synchronize_session=False)
    )
    logged = db.scalar(select(func.count()).select_from(ActivityEvent))
    with pytest.raises(versions.NotADraft):
        change()
    db.flush()
    assert db.scalar(select(func.count()).select_from(ActivityEvent)) == logged


def test_a_reply_says_so_when_the_numbers_were_sent_while_it_was_written(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = db.scalars(select(User).where(User.name.startswith("Margarethe"))).one()
    draft = score_settings.create_draft(db, owner)
    conversation = assistant.start(db, owner)
    monkeypatch.setattr(assistant, "_own_settings", lambda *args: {str(draft.id)})
    db.execute(
        update(ConfigVersion)
        .where(ConfigVersion.id == draft.id)
        .values(status=VersionStatus.SUBMITTED)
        .execution_options(synchronize_session=False)
    )
    # The reply keeps its rules and says why it left the numbers, rather than failing.
    kept = assistant._settings(db, owner, conversation, {"points_prefer": 5})
    assert "only a draft changes" in kept["settings_problem"]


def test_locking_a_draft_keeps_what_was_not_saved_yet(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    version = db.get_one(ConfigVersion, uuid.UUID(_load(client, sign_in("margarethe"))["id"]))
    version.based_on_version_id = None
    versions.lock_draft(db, version)
    assert version.based_on_version_id is None


# -- two requests at once -----------------------------------------------------------------


def _login(client: TestClient, name: str) -> Headers:
    with get_sessionmaker()() as db:
        email = db.scalars(select(User.email).where(User.email.startswith(name))).one()
    response = client.post("/api/auth/dev-login", json={"email": email})
    assert response.status_code == 200, response.text
    return {SESSION_HEADER: response.json()["access_token"]}


def _form(settings: dict[str, Any], **changes: Any) -> dict[str, Any]:
    """What the score page sends when it saves the numbers it is showing."""
    return {
        "components": [
            {"key": c["key"], "on": c["on"], "weight": c["weight"] or "0"}
            for c in settings["components"]
        ],
        "tier_values": settings["tier_values"],
        "points_prefer": settings["points_prefer"],
        "points_flag": settings["points_flag"],
        "hit_ratio_k": settings["hit_ratio_k"],
        "hit_ratio_min_quotes": settings["hit_ratio_min_quotes"],
        **changes,
    }


def _waiting(client: TestClient, headers: Headers) -> dict[str, Any]:
    response = client.get("/api/triage/settings", headers=headers)
    assert response.status_code == 200, response.text
    found: dict[str, Any] = response.json()["waiting"]
    return found


def _waits_for_a_lock(request: Future[Any]) -> bool:
    """Whether the request is held by the database, rather than answered."""
    deadline = time.monotonic() + 15
    with get_sessionmaker()() as db:
        while time.monotonic() < deadline:
            if request.done():
                return False
            db.execute(text("select pg_stat_clear_snapshot()"))
            if db.scalar(
                text(
                    "select count(*) from pg_stat_activity "
                    "where datname=current_database() and wait_event_type='Lock'"
                )
            ):
                return True
            time.sleep(0.01)
    raise AssertionError("the second request neither finished nor waited")


@pytest.mark.parametrize("first", ["edit", "submit"])
def test_an_edit_and_a_submission_at_once_never_change_a_submitted_version(
    first: str, committed_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = committed_client
    with get_sessionmaker().begin() as db:
        # With no approved settings there is nothing to replay against, so only the order
        # of the two requests decides what is sent.
        db.scalars(
            select(ConfigVersion).where(
                ConfigVersion.kind == ConfigKind.SCORE_SETTINGS,
                ConfigVersion.status == VersionStatus.APPROVED,
            )
        ).one().status = VersionStatus.SUPERSEDED
    owner = _login(client, "margarethe")
    assert client.post("/api/triage/settings", headers=owner).status_code == 201
    shown = _waiting(client, owner)
    draft = shown["version"]["id"]
    before = shown["settings"]["points_prefer"]
    edited = _form(shown["settings"], points_prefer="7")

    # Hold the first request after it has the version, until the second has arrived.
    inside, go_on = Event(), Event()
    held: list[bool] = []

    def pause(real: Callable[..., Any]) -> Callable[..., Any]:
        def run(*args: Any) -> Any:
            if not held:
                held.append(True)
                inside.set()
                assert go_on.wait(30)
            return real(*args)

        return run

    if first == "edit":
        monkeypatch.setattr(score_settings, "check", pause(score_settings.check))
    else:
        kind = ConfigKind.SCORE_SETTINGS
        monkeypatch.setitem(approval.READY, kind, pause(approval.READY[kind]))
    requests: dict[str, Callable[[], Any]] = {
        "edit": lambda: client.put(f"/api/triage/settings/{draft}", headers=owner, json=edited),
        "submit": lambda: client.post(
            f"/api/config/versions/{draft}/submit", headers=owner, json={}
        ),
    }
    second = "submit" if first == "edit" else "edit"
    with ThreadPoolExecutor(max_workers=2) as pool:
        try:
            one = pool.submit(requests[first])
            assert inside.wait(15)
            two = pool.submit(requests[second])
            waited = _waits_for_a_lock(two)
        finally:
            go_on.set()
        answers = {first: one.result(timeout=30), second: two.result(timeout=30)}

    assert waited
    assert answers["submit"].status_code == 200, answers["submit"].text
    if first == "edit":
        assert answers["edit"].status_code == 200, answers["edit"].text
    else:
        assert answers["edit"].status_code == 409, answers["edit"].text
        assert "only a draft changes" in answers["edit"].json()["detail"]
    sent = _waiting(client, owner)
    assert sent["version"]["status"] == "submitted"
    assert sent["settings"]["points_prefer"] == ("7.00" if first == "edit" else before)
    with get_sessionmaker()() as db:
        done = db.scalars(
            select(ActivityEvent.action)
            .where(ActivityEvent.subject_id == uuid.UUID(draft))
            .order_by(ActivityEvent.occurred_at)
        ).all()
    assert "config.edited" not in done[done.index("config.submitted") :]


class _Proposes:
    """A stand-in for the assistant's model that proposes a number of points."""

    model = "answer-key-stand-in"
    points = 0

    def structured(self, **kwargs: Any) -> llm.Reply:
        assert kwargs["task"] == assistant.TASK
        unchanged = ("points_flag", "hit_ratio_k", "hit_ratio_min_quotes")
        return llm.Reply(
            data={
                "reply": "Try this.",
                "rules": [],
                "notes": [],
                "settings": {
                    **dict.fromkeys(unchanged),
                    "points_prefer": self.points,
                    "components": None,
                    "tier_values": None,
                },
            },
            model=self.model,
        )


def test_the_score_settings_wait_for_the_assistants_reply(
    committed_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = committed_client
    model = _Proposes()
    monkeypatch.setattr(llm, "get_client", lambda: model)
    asked: list[tuple[uuid.UUID, uuid.UUID]] = []

    class Later:
        def reply(self, version_id: uuid.UUID, message_id: uuid.UUID) -> None:
            asked.append((version_id, message_id))

    monkeypatch.setitem(app.dependency_overrides, assistant.get_scheduler, lambda: Later())
    owner, approver = _login(client, "margarethe"), _login(client, "silas")
    assert client.post("/api/triage/assistant", headers=owner).status_code == 201

    def say(points: int) -> tuple[uuid.UUID, uuid.UUID]:
        model.points = points
        response = client.post(
            "/api/triage/assistant/messages", headers=owner, data={"text": f"Try {points}"}
        )
        assert response.status_code == 201, response.text
        return asked[-1]

    assistant.reply_in_new_session(*say(11))
    draft = _waiting(client, owner)["version"]["id"]

    # A second reply, held where it replays: it has written its numbers and not saved them.
    inside, go_on = Event(), Event()
    real = replay.execute

    def held(db: Session, run: Any) -> Any:
        db.flush()
        inside.set()
        assert go_on.wait(60)
        return real(db, run)

    monkeypatch.setattr(replay, "execute", held)
    message = say(37)
    path = f"/api/config/versions/{draft}"
    with ThreadPoolExecutor(max_workers=2) as pool:
        reply = pool.submit(assistant.reply_in_new_session, *message)
        try:
            assert inside.wait(60)
            shown = _waiting(client, owner)
            assert shown["settings"]["points_prefer"] == "11.00"
            attempts = [
                lambda: client.post(path + "/submit", headers=owner, json={}),
                lambda: client.put(
                    f"/api/triage/settings/{draft}",
                    headers=owner,
                    json=_form(shown["settings"]),
                ),
            ]
            for attempt in attempts:
                # Refused at once, not after waiting for the reply to finish.
                answer = pool.submit(attempt).result(timeout=20)
                assert answer.status_code == 409, answer.text
                assert STILL_REPLYING in answer.json()["detail"]
            assert STILL_REPLYING in _waiting(client, owner)["blockers"]
        finally:
            go_on.set()
        reply.result(timeout=90)

    with get_sessionmaker()() as db:
        assert db.get_one(ConfigVersion, uuid.UUID(draft)).status == VersionStatus.DRAFT
        assert (
            db.scalars(select(Approval).where(Approval.version_id == uuid.UUID(draft))).all() == []
        )

    # The page saves what it shows and then submits; the approver sees and approves that.
    shown = _waiting(client, owner)
    assert shown["settings"]["points_prefer"] == "37.00"
    saved = client.put(
        f"/api/triage/settings/{draft}", headers=owner, json=_form(shown["settings"])
    )
    assert saved.status_code == 200, saved.text
    submitted = client.post(path + "/submit", headers=owner, json={})
    assert submitted.status_code == 200, submitted.text
    seen = _waiting(client, approver)
    approved = client.post(
        path + "/approve",
        headers=approver,
        json={"round": seen["version"]["approvals"][-1]["round"]},
    )
    assert approved.status_code == 200, approved.text
    current = client.get("/api/triage/settings", headers=approver).json()["current"]
    assert current["settings"] == seen["settings"]
    assert current["settings"]["points_prefer"] == "37.00"
