"""The guide's work after a response, run as the product runs it: drafting, the assistant's
questions and its replies, each on a session of its own (`app.guide.upload`). What each
saves, and what is left when it breaks. The other guide tests do the same work on their own
session, where nothing tells a save from work that was never saved.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from app import llm
from app.guide import chat, drafting, upload
from app.models import ActivityEvent, ConfigMessage
from fastapi.testclient import TestClient
from sqlalchemy import event, func, select
from sqlalchemy.orm import Session
from uw_evals.drafting import DraftingAnswerKey
from uw_evals.playbook import PlaybookAnswerKey
from uw_synth.inputs import APPETITE_GUIDE, PLAYBOOK

SignIn = Callable[[str], dict[str, str]]

RULES = 90  # one for each cell of the guide's grid
QUESTIONS = 2  # one for each sentence beside the grid that is not a disclaimer


class Jobs:
    """The sessions the jobs open, on the test's own connection: what a job has not saved is
    gone when its session closes."""

    def __init__(self, db: Session) -> None:
        self.open = self.most = self.failing_saves = 0
        jobs = self

        class JobSession(Session):
            def __init__(self) -> None:
                super().__init__(
                    bind=db.get_bind(),
                    join_transaction_mode="create_savepoint",
                    expire_on_commit=False,
                )
                jobs.open += 1
                jobs.most = max(jobs.most, jobs.open)

            def commit(self) -> None:
                if jobs.failing_saves:
                    jobs.failing_saves -= 1
                    raise RuntimeError("it broke")
                super().commit()

            def close(self) -> None:
                super().close()
                jobs.open -= 1

        self.session = JobSession


@pytest.fixture
def jobs(db: Session, monkeypatch: pytest.MonkeyPatch) -> Jobs:
    made = Jobs(db)
    monkeypatch.setattr(upload, "get_sessionmaker", lambda: made.session)
    return made


@pytest.fixture
def model(monkeypatch: pytest.MonkeyPatch) -> DraftingAnswerKey:
    made = DraftingAnswerKey()
    monkeypatch.setattr(llm, "get_client", lambda: made)
    return made


@pytest.fixture(params=["with its work half stored", "during a flush", "at the save"])
def break_once(
    request: pytest.FixtureRequest, jobs: Jobs, monkeypatch: pytest.MonkeyPatch
) -> Callable[[Any, str], None]:
    """Break the next job that calls `name` of `module`: right after that call, while the call
    writes its first rows, or when the job saves. A failed write is the hardest on the job:
    until the work is undone, its session can read nothing, not even the version's id."""

    def refuse(*_: Any) -> None:
        raise RuntimeError("it broke")

    def install(module: Any, name: str) -> None:
        real = getattr(module, name)

        def once(db: Session, *args: Any, **more: Any) -> Any:
            monkeypatch.setattr(module, name, real)
            if request.param == "during a flush":
                event.listen(db, "after_flush_postexec", refuse, once=True)
                return real(db, *args, **more)
            done = real(db, *args, **more)
            if request.param == "at the save":
                jobs.failing_saves = 1
                return done
            raise RuntimeError("it broke")

        monkeypatch.setattr(module, name, once)

    return install


class Draft:
    """One uploaded guide, as its owner works on it through the API."""

    def __init__(self, client: TestClient, headers: dict[str, str], db: Session, kind: str) -> None:
        self._client, self._headers, self._db = client, headers, db
        path = PLAYBOOK if kind == "playbook" else APPETITE_GUIDE
        file = {"file": (path.name, path.read_bytes())}
        answer = self._send("POST", f"/api/guide/upload?kind={kind}", files=file)
        self.id = uuid.UUID(answer["version_id"])

    def _send(self, method: str, url: str, **more: Any) -> dict[str, Any]:
        response = self._client.request(method, url, headers=self._headers, **more)
        assert response.is_success, response.text
        self._db.expire_all()  # the jobs save on sessions of their own
        return response.json()  # type: ignore[no-any-return]

    def post(self, action: str, **body: Any) -> None:
        self._send("POST", f"/api/guide/versions/{self.id}/{action}", json=body)

    def again(self, action: str) -> int:
        """The same request once more, as a second press sends it: the answer's status."""
        url = f"/api/guide/versions/{self.id}/{action}"
        answer = self._client.post(url, headers=self._headers, json={})
        self._db.expire_all()
        return answer.status_code

    def discard(self) -> None:
        self._send("POST", f"/api/config/versions/{self.id}/discard")

    def drafted(self) -> tuple[str, str, int]:
        guide = self._send("GET", f"/api/guide/versions/{self.id}")
        return guide["drafting"]["state"], guide["drafting"]["message"], guide["counts"]["rules"]

    def chat(self) -> tuple[str, str | None, str | None, int]:
        now = self._send("GET", f"/api/guide/versions/{self.id}/thread")
        return now["state"], now["failed"], now["failure"], len(now["messages"])

    def failures(self) -> list[tuple[str, str]]:
        """Every failure in the draft's activity log, in the words kept there."""
        found = select(ActivityEvent).where(
            ActivityEvent.subject_id == self.id, ActivityEvent.action.endswith("failed")
        )
        return [(e.action, e.summary) for e in self._db.scalars(found)]


@pytest.fixture
def upload_guide(client: TestClient, sign_in: SignIn, db: Session) -> Callable[..., Draft]:
    return lambda kind="appetite_rules": Draft(client, sign_in("margarethe"), db, kind)


def _logged(caplog: pytest.LogCaptureFixture) -> list[tuple[str, str, str]]:
    """The level, the text and the error of each line the jobs wrote for the operator."""
    return [
        (r.levelname, r.getMessage(), repr(r.exc_info[1] if r.exc_info else None))
        for r in caplog.records
        if r.name == "app.guide.upload"
    ]


def test_drafting_that_breaks_leaves_a_note_and_no_rule(
    upload_guide: Callable[[], Draft],
    jobs: Jobs,
    model: DraftingAnswerKey,
    break_once: Callable[[Any, str], None],
    caplog: pytest.LogCaptureFixture,
) -> None:
    break_once(drafting, "store")
    draft = upload_guide()
    reason = "Drafting stopped unexpectedly: RuntimeError"
    assert draft.drafted() == ("failed", reason, 0)
    assert draft.failures() == [
        ("guide.drafting_failed", f"The rules could not be drafted: {reason}")
    ]
    assert _logged(caplog) == [
        ("ERROR", f"drafting failed for version {draft.id}", "RuntimeError('it broke')")
    ]
    # The assistant asks about a drafted version only.
    upload.ask_in_new_session(draft.id)
    assert model.calls == ["guide.draft"]

    draft.post("draft")
    state, _, rules = draft.drafted()
    assert (state, rules) == ("drafted", RULES)
    assert draft.chat() == ("idle", None, None, QUESTIONS)
    assert model.calls == ["guide.draft", "guide.draft", "guide.ask"]
    assert (jobs.most, jobs.open) == (1, 0)
    # Pressed once more after the second try: the rules are there, and nothing is drafted again.
    assert draft.again("draft") == 409


def test_asking_that_breaks_leaves_a_note_and_the_drafted_rules(
    upload_guide: Callable[[], Draft],
    jobs: Jobs,
    model: DraftingAnswerKey,
    break_once: Callable[[Any, str], None],
    caplog: pytest.LogCaptureFixture,
) -> None:
    break_once(chat, "_add")  # at the first question
    draft = upload_guide()
    state, _, rules = draft.drafted()
    assert (state, rules) == ("drafted", RULES)  # saved before the assistant was asked
    assert draft.chat() == ("failed", "ask", "Asking stopped unexpectedly: RuntimeError", 0)
    assert draft.failures() == [
        ("guide.asking_failed", "The assistant could not ask its questions")
    ]
    assert _logged(caplog) == [
        ("ERROR", f"asking failed for version {draft.id}", "RuntimeError('it broke')")
    ]

    draft.post("ask")
    assert draft.chat() == ("idle", None, None, QUESTIONS)
    assert (jobs.most, jobs.open) == (1, 0)


def test_a_playbook_without_questions_does_not_wait_for_the_assistant(
    upload_guide: Callable[..., Draft],
    jobs: Jobs,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With no question to store, only the saved entry says that the assistant is done."""
    monkeypatch.setattr(llm, "get_client", PlaybookAnswerKey)
    draft = upload_guide("playbook")
    assert jobs.open == 0
    asked = select(ActivityEvent).where(
        ActivityEvent.subject_id == draft.id, ActivityEvent.action == "guide.asked"
    )
    assert [e.details["questions"] for e in db.scalars(asked)] == [0]
    assert draft.chat() == ("idle", None, None, 0)


def test_a_reply_that_breaks_leaves_a_note_and_nothing_it_proposed(
    upload_guide: Callable[[], Draft],
    jobs: Jobs,
    model: DraftingAnswerKey,
    break_once: Callable[[Any, str], None],
    caplog: pytest.LogCaptureFixture,
) -> None:
    draft = upload_guide()
    break_once(chat, "store_reply")
    draft.post("messages", body="Flag restaurants with liquor")
    assert draft.chat() == (
        "failed",
        "reply",
        "Replying stopped unexpectedly: RuntimeError",
        QUESTIONS + 1,  # the owner's own message stays
    )
    assert draft.drafted()[2] == RULES  # not the rule the reply proposed
    assert draft.failures() == [("guide.reply_failed", "The assistant could not reply")]
    assert _logged(caplog) == [
        ("ERROR", f"replying failed for version {draft.id}", "RuntimeError('it broke')")
    ]

    draft.post("messages", body="Flag restaurants with liquor")
    assert draft.chat() == ("idle", None, None, QUESTIONS + 3)
    assert draft.drafted()[2] == RULES + 1
    assert (jobs.most, jobs.open) == (1, 0)


def test_a_job_whose_version_is_no_longer_a_draft_does_nothing(
    upload_guide: Callable[[], Draft],
    jobs: Jobs,
    model: DraftingAnswerKey,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A job waits for a thread, so its version may be discarded before it starts."""
    with monkeypatch.context() as waiting:
        waiting.setattr(upload, "ask_in_session", lambda *_: None)
        waiting.setattr(upload, "reply_in_new_session", lambda *_: None)
        draft = upload_guide()
        draft.post("messages", body="Flag restaurants with liquor")
    draft.discard()
    message_id = db.scalars(select(ConfigMessage.id)).one()
    model.calls.clear()
    events = select(func.count()).select_from(ActivityEvent)
    before = db.scalar(events)
    for version_id in (draft.id, uuid.uuid4()):
        upload.draft_in_new_session(version_id)
        upload.ask_in_new_session(version_id)
        upload.reply_in_new_session(version_id, message_id)
    assert model.calls == [] and db.scalar(events) == before
    assert _logged(caplog) == []
    assert jobs.open == 0
