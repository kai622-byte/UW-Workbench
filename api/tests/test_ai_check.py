"""The AI check (depth contract section 24): what one click starts, what a second does, why
a score is preliminary, and that nothing else in the review calls a model.

The agents run on a recording, the check against the playbook and the summary on stand-ins.
No test reaches a model.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
import time_machine
from app import approval, decisions, listeners, llm, tick, workflow
from app.agent import work
from app.ai_check import check, coverage
from app.enums import (
    ActorType,
    AgentRunStatus,
    ConfigKind,
    Decision,
    OutsideSource,
    RoleKey,
    Stage,
    VersionStatus,
)
from app.guide import playbook, spotting, upload
from app.models import (
    ActivityEvent,
    AgentRun,
    AiCheck,
    ConfigVersion,
    Document,
    DocumentPage,
    Event,
    Insured,
    Loss,
    Organisation,
    OutsideDataResult,
    OutsideFinding,
    Submission,
    User,
)
from app.risk import prompts
from app.risk import summary as summaries
from app.rules import versions
from app.triage import memo
from app.triage import run as triage
from app.triage import score as scoring
from app.workflow import moves
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session
from uw_evals.agent_replay import skill_files
from uw_evals.playbook import PlaybookAnswerKey
from uw_synth.inputs import PLAYBOOK, PLAYBOOK_FLAGS

SignIn = Callable[[str], dict[str, str]]
Person = Callable[[RoleKey], User]
PLAYBOOK_TASK, SUMMARY_TASK = "playbook.spot", prompts.TASK


class Model:
    """Spots the planted claim, and writes a summary of one sentence. `fails` names the
    tasks it answers with an error."""

    model = "stand-in"

    def __init__(self) -> None:
        self.asked: list[str] = []
        self.fails: set[str] = set()
        self.cites = ""  # what the line has in it that the summary cites
        self.spots: dict[str, Any] | None = None  # in place of what the answer key spots
        self._spots = PlaybookAnswerKey(lambda _, spotted: self.spots or spotted)

    def structured(self, *, task: str, **request: Any) -> llm.Reply:
        self.asked.append(task)
        if task in self.fails:
            raise llm.ModelError("the answer was cut off")
        if task == PLAYBOOK_TASK:
            return self._spots.structured(task=task, **request)
        assert task == SUMMARY_TASK, f"the AI check asked for {task}"
        lines = request["parts"][0].text.splitlines()
        first = next(x for x in lines if x.startswith("[") and self.cites in x)
        cite = first[1 : first.index("]")]
        data = {"opening": [{"text": "A file.", "cites": [cite]}], "lines": [], "missing": []}
        return llm.Reply(data=data, model=self.model)


@pytest.fixture
def ai(monkeypatch: pytest.MonkeyPatch) -> Model:
    model = Model()
    monkeypatch.setattr(llm, "get_client", lambda: model)
    monkeypatch.setattr(llm, "status", lambda: "configured")
    return model


@pytest.fixture
def file(db: Session, agent_replay: Callable[..., Any]) -> Submission:
    """The seeded file whose loss run tells of an assault, in review and never checked."""
    found = db.scalars(
        select(Submission)
        .join(Loss, Loss.submission_id == Submission.id)
        .where(Loss.description.ilike("%assault%"))
    ).first()
    assert found is not None
    found.stage = Stage.IN_REVIEW
    skill_files(db)
    agent_replay("main.json")
    db.flush()
    assert spotting.last_reading(db, found) is None and summaries.current(db, found) is None
    return found


class Page:
    """The page "AI check" of one file, as one person's browser asks for it."""

    def __init__(self, client: TestClient, headers: dict[str, str], file: Submission) -> None:
        self.client, self.headers, self.file = client, headers, file
        self.url = f"/api/submissions/{file.id}/ai-check"

    def view(self) -> dict[str, Any]:
        response = self.client.get(self.url, headers=self.headers)
        assert response.status_code == 200, response.text
        shown: dict[str, Any] = response.json()
        return shown

    def missing(self) -> list[str]:
        return [p["part"] for p in self.view()["parts"] if p["state"] in ("missing", "failed")]

    def press(self, parts: list[str] | None = None, again: bool = False, **shown: Any) -> Any:
        """`shown`: `seen`, where the page still shows an earlier check than the latest."""
        body = {"parts": self.missing() if parts is None else parts, "again": again}
        body["seen"] = shown.get("seen", self.view()["id"])
        return self.client.post(self.url, headers=self.headers, json=body)

    def states(self) -> dict[str, str]:
        return {p["part"]: p["state"] for p in self.view()["parts"]}

    def label(self) -> str | None:
        shown = self.client.get(f"/api/submissions/{self.file.id}", headers=self.headers).json()
        label: str | None = shown["score_label"]
        return label


@pytest.fixture
def page(client: TestClient, sign_in: SignIn, file: Submission) -> Page:
    return Page(client, sign_in("priya"), file)


def _score(db: Session, file: Submission) -> Decimal:
    score = scoring.current_score(db, file)
    assert score is not None and score.value is not None
    return score.value


def _scorings(db: Session, file: Submission) -> int:
    asked = select(ActivityEvent.id).where(
        ActivityEvent.submission_id == file.id, ActivityEvent.action == "triage.scored"
    )
    return len(db.scalars(asked).all())


def _runs(db: Session, file: Submission) -> list[AgentRun]:
    return list(db.scalars(select(AgentRun).where(AgentRun.submission_id == file.id)))


# -- one click ---------------------------------------------------------------------------------


def test_one_click_starts_every_part_once_and_the_score_follows(
    db: Session, ai: Model, page: Page, file: Submission
) -> None:
    before = page.view()
    assert before["gap"] == "not_run" and before["gap_words"] is None and before["ai_on"]
    assert before["id"] is None and set(page.states().values()) == {"missing"}
    assert page.label() == "preliminary"
    old, version, parts = _score(db, file), file.version, page.missing()
    scorings = _scorings(db, file)

    pressed = page.press()
    assert pressed.status_code == 202, pressed.text
    assert pressed.json()["running"] and pressed.json()["started_by"]["name"]
    # The documents once and after the agents, then the summary; each agent once.
    assert ai.asked == [PLAYBOOK_TASK, SUMMARY_TASK]
    assert sorted(run.agent for run in _runs(db, file)) == [
        p for p in parts if p in ("casualty", "property")
    ]
    after = page.view()
    assert not after["running"] and after["gap"] is None
    found = {p["part"]: p["findings"] for p in after["parts"]}
    assert found["casualty"] and found["playbook"] is None
    assert set(page.states().values()) == {"done"}
    assert (after["red"], after["undecided"]) == (1, 1)
    assert (after["red_moved"], after["green_moved"], before["red_moved"]) == (1, 0, 0)
    assert Decimal(after["before"]) == Decimal(after["before_first"]) == old
    assert Decimal(after["after"]) == _score(db, file) < old
    assert _scorings(db, file) == scorings + 1  # once, for all the parts together
    assert page.label() == "recalculated"
    # A decision drawn from the score before is drawn from another version of the file.
    assert after["version"] == file.version > version

    # Nothing is left to do, and pressing an old page starts nothing.
    asked = list(ai.asked)
    assert page.missing() == []
    for stale in ([], parts):
        refused = page.press(stale)
        assert refused.status_code == 409 and refused.json()["detail"] == check.CHANGED
    assert ai.asked == asked and len(_runs(db, file)) == len(parts) - 2


def test_only_the_click_is_logged_in_the_name_of_the_person(
    db: Session, ai: Model, page: Page, file: Submission
) -> None:
    """In the minutes a check works the same person goes on. Whether another click of theirs
    was saved is read from the last entry in their name, so the check writes none."""
    entries = select(ActivityEvent).where(ActivityEvent.submission_id == file.id)
    before = {entry.id for entry in db.scalars(entries)}
    page.press()
    log = [e for e in db.scalars(entries.order_by(ActivityEvent.occurred_at)) if e.id not in before]
    assert [e.action for e in log if e.actor_type == ActorType.USER] == [
        *["agent.run_started"] * len(_runs(db, file)),
        "ai_check.started",
    ]
    # Two evaluations before a score: the appetite guide's rules and the playbook's.
    assert [e.action for e in log if e.actor_type != ActorType.USER][-7:] == [
        "flag.spotted",
        "playbook.read",
        "rules.evaluated",
        "rules.evaluated",
        "triage.scored",
        "summary.written",
        "ai_check.finished",
    ]


def test_a_click_sent_a_second_time_starts_nothing(
    db: Session, ai: Model, page: Page, file: Submission
) -> None:
    """Its answer was lost, the check has ended since, and the page still shows the one before."""
    parts = page.missing()
    assert page.press(parts, seen=None).status_code == 202
    runs, first = len(_runs(db, file)), page.view()["id"]
    assert ai.asked == [PLAYBOOK_TASK, SUMMARY_TASK]
    assert page.press(["playbook"], again=True).status_code == 202
    assert ai.asked == [PLAYBOOK_TASK, SUMMARY_TASK, PLAYBOOK_TASK]
    latest = page.view()
    # The flag counted already: this one moved nothing.
    assert (latest["red"], latest["red_moved"]) == (1, 0)
    for part in ("playbook", "summary", "casualty"):
        for seen in (first, None, str(uuid.uuid4())):
            refused = page.press([part], again=True, seen=seen)
            assert refused.status_code == 409 and refused.json()["detail"] == check.CHANGED
    assert len(ai.asked) == 3 and len(_runs(db, file)) == runs
    assert page.view()["id"] == latest["id"] != first


def test_starting_the_review_new_facts_and_the_night_call_no_model(
    db: Session, ai: Model, file: Submission, monday: date
) -> None:
    skill_files(db)
    move = moves.Move(Stage.TRIAGED, Stage.IN_REVIEW)
    for target in workflow.STAGE_LISTENERS:
        listeners.resolve(target)(db, file, move)
    changed = decisions.FactChange("submission", file.id, "effective_date", 1, 2, "confirmed", True)
    for target in decisions.FACT_LISTENERS:
        listeners.resolve(target)(db, file, [changed])
    organisation = db.get_one(Organisation, file.organisation_id)
    for target in tick.JOBS:
        tick._job(target)(db, organisation, monday)
    assert ai.asked == [] and _runs(db, file) == []
    assert not db.scalars(select(AiCheck).where(AiCheck.submission_id == file.id)).all()


# -- a part that fails, and a part once more -----------------------------------------------------


@pytest.mark.parametrize(
    ("fails", "label", "words"),
    [
        (SUMMARY_TASK, "recalculated", "The AI check is not complete: the summary did not finish"),
        (
            PLAYBOOK_TASK,
            "preliminary",
            "The AI check is not complete: the check against the playbook did not finish",
        ),
    ],
)
def test_a_part_that_fails_leaves_the_others_and_the_next_click_does_only_that(
    db: Session, ai: Model, page: Page, file: Submission, fails: str, label: str, words: str
) -> None:
    part = "summary" if fails == SUMMARY_TASK else "playbook"
    ai.fails = {fails}
    assert page.press().status_code == 202
    failed = next(p for p in page.view()["parts"] if p["part"] == part)
    assert (failed["state"], failed["reason"]) == ("failed", "the answer was cut off")
    assert not failed["stands"]
    assert page.missing() == [part] and page.label() == label
    assert words in set(
        db.scalars(select(ActivityEvent.summary).where(ActivityEvent.submission_id == file.id))
    )
    runs, ai.asked, ai.fails = len(_runs(db, file)), [], set()
    assert page.press().status_code == 202
    # A summary written of the score as it was is written again: its citations no longer hold.
    assert ai.asked[0] == fails and set(ai.asked) <= {fails, SUMMARY_TASK}
    assert len(_runs(db, file)) == runs
    assert page.missing() == [] and page.label() == "recalculated"
    # The score before the first of the two checks is still told.
    assert page.view()["before_first"] is not None


def test_the_queue_says_how_a_check_ended_as_the_file_does(
    db: Session, ai: Model, page: Page, file: Submission, sign_in: SignIn
) -> None:
    client, headers = page.client, page.headers
    me = client.get("/api/me", headers=headers).json()["id"]
    url, given = f"/api/submissions/{file.id}", {"underwriter_id": me}

    def said() -> tuple[str, str]:
        listed = client.get("/api/submissions/needs-you", headers=headers).json()
        row = next(f for f in listed["files"] if f["id"] == str(file.id))
        assert row["new"]
        return row["title"], row["text"]

    # After all that the seed did on the file: it can have run on a later day than this one.
    last = db.scalar(select(func.max(Event.occurred_at)).where(Event.submission_id == file.id))
    assert last
    with time_machine.travel(max(last, datetime.now(UTC)) + timedelta(seconds=1)):
        assert client.post(f"{url}/assign", headers=sign_in("constance"), json=given).is_success
        assert client.post(f"{url}/opened", headers=headers).is_success
        assert page.view()["comes_back_to"]["id"] == me
        old = _score(db, file)
        ai.fails = {PLAYBOOK_TASK}
        page.press()
        assert page.view()["gap"] == "incomplete"
        stays = f"the score of {old:.0f} stays preliminary"
        failed = f"The check against the playbook failed · {stays}"
        assert said() == ("AI check not complete", failed)
        ai.fails = set()
        page.press()
        assert page.view()["gap"] is None
        assert said() == ("AI check done", f"Score {old:.0f}, now {_score(db, file):.0f}")
        # Once more, and it fails: what was found before stands, so nothing is missing.
        ai.fails = {PLAYBOOK_TASK}
        page.press(["playbook"], again=True)
        assert page.view()["gap"] is None
        assert said() == ("AI check done", f"Score still {_score(db, file):.0f}")


def test_a_part_that_breaks_undoes_its_own_work_and_leaves_the_others(
    db: Session, ai: Model, page: Page, file: Submission, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: Any) -> None:
        raise RuntimeError("no such score")

    with monkeypatch.context() as patch:
        patch.setattr(spotting, "rescore", broken)
        assert page.press().status_code == 202
    parts = {p["part"]: p for p in page.view()["parts"]}
    assert parts["playbook"]["state"] == "failed"
    assert parts["playbook"]["reason"] == "It stopped unexpectedly"
    assert page.missing() == ["playbook"] and parts["summary"]["state"] == "done"
    assert not page.view()["running"] and page.view()["red"] == 0
    assert spotting.last_reading(db, file) is None
    page.press()
    assert page.view()["red"] == 1 and page.label() == "recalculated"


def test_a_summary_of_the_score_as_it_was_is_written_again(ai: Model, page: Page) -> None:
    ai.cites, ai.fails = "score 50", {PLAYBOOK_TASK}
    page.press()
    assert page.missing() == ["playbook"] and page.states()["summary"] == "done"
    ai.cites, ai.fails, ai.asked = "score 35", set(), []
    assert page.press().status_code == 202
    assert ai.asked == [PLAYBOOK_TASK, SUMMARY_TASK] and page.missing() == []
    # The documents once more bring nothing new, so the summary stands.
    ai.asked = []
    page.press(["playbook"], again=True)
    assert ai.asked == [PLAYBOOK_TASK]


def test_the_label_changes_once_when_the_whole_check_has_ended(
    ai: Model, page: Page, monkeypatch: pytest.MonkeyPatch
) -> None:
    read, write, seen = spotting.read, summaries.write, []
    versions_seen = []

    def reading(*given: Any, **more: Any) -> Any:
        versions_seen.append(page.view()["version"])
        return read(*given, **more)

    def watched(*given: Any, **more: Any) -> Any:
        shown = page.view()
        seen.append((page.label(), shown["gap"], shown["running"], shown["red"]))
        versions_seen.append(shown["version"])
        return write(*given, **more)

    monkeypatch.setattr(spotting, "read", reading)
    monkeypatch.setattr(summaries, "write", watched)
    page.press()
    # The agents are done and the flag counts already; the last part still works.
    assert seen == [("preliminary", "incomplete", True, 1)]
    # A decision drawn from the score before is refused from this moment on, not from the end.
    assert versions_seen[1] > versions_seen[0]
    assert page.label() == "recalculated"


def test_an_agent_at_its_limit_keeps_the_score_preliminary(
    db: Session, ai: Model, page: Page, file: Submission, agent_replay: Callable[..., Any]
) -> None:
    agent_replay("cap.json")
    page.press()
    states = page.states()
    agents = [p for p in states if p in ("casualty", "property")]
    assert {states[a] for a in agents} == {"limit"} and states["playbook"] == "done"
    assert page.label() == "preliminary" and page.view()["gap"] == "incomplete"


def test_one_part_once_more_only_when_asked_for_again(
    db: Session, ai: Model, page: Page, file: Submission, agent_replay: Callable[..., Any]
) -> None:
    page.press()
    ai.asked = []
    assert page.press(["summary"]).status_code == 409
    assert page.press(["summary"], again=True).status_code == 202
    assert ai.asked == [SUMMARY_TASK] and page.missing() == []
    written = page.client.get(f"/api/submissions/{file.id}/summary", headers=page.headers).json()
    assert written["earlier"] == 1 and written["requested_by"] == page.view()["started_by"]["name"]
    # An agent once more: what follows runs only where the agent left something new.
    ai.asked, runs = [], len(_runs(db, file))
    assert page.press(["casualty"], again=True).status_code == 202
    assert len(_runs(db, file)) == runs + 1
    assert page.missing() == [] and page.label() == "recalculated"
    agent_replay("limited.json")  # finds nothing on the web
    ai.asked = []
    assert page.press(["casualty"], again=True).status_code == 202
    assert PLAYBOOK_TASK not in ai.asked and page.missing() == []


@pytest.mark.parametrize("part", ["casualty", "playbook", "summary"])
def test_a_part_that_failed_when_run_again_leaves_the_score_and_the_next_click_can_start_it(
    ai: Model, page: Page, agent_replay: Callable[..., Any], part: str
) -> None:
    page.press()
    ai.fails = {PLAYBOOK_TASK, SUMMARY_TASK}
    agent_replay("cap.json")
    assert page.press([part], again=True).status_code == 202
    failed = next(p for p in page.view()["parts"] if p["part"] == part)
    assert failed["state"] in ("failed", "limit") and failed["stands"]
    assert page.label() == "recalculated"
    ai.fails = set()
    agent_replay("main.json")
    assert page.press([part]).status_code == 202
    assert page.states()[part] == "done" and page.label() == "recalculated"


# -- two people, a stopped workbench, a review that ends -----------------------------------------


class Later:
    """Schedules nothing: the check stays as the click left it."""

    def run(self, check_id: uuid.UUID, run_ids: list[uuid.UUID]) -> None:
        self.check_id = check_id


@pytest.fixture
def later(client: TestClient, file: Submission) -> Later:
    from app.main import app

    kept = Later()
    app.dependency_overrides[check.get_scheduler] = lambda: kept
    return kept


def test_a_second_person_starts_nothing_while_it_runs(
    db: Session,
    ai: Model,
    page: Page,
    file: Submission,
    later: Later,
    client: TestClient,
    sign_in: SignIn,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parts = page.missing()
    page.press()
    other = Page(client, sign_in("dexter"), file)
    assert other.view()["running"] and set(other.states().values()) == {"working", "waiting"}
    refused = other.press(parts)
    assert refused.status_code == 409 and refused.json()["detail"] == check.ALREADY
    # At the same moment: neither has seen the other's, and the database lets one in.
    monkeypatch.setattr(check, "reap", lambda db, submission: [])
    monkeypatch.setattr(coverage, "checks_of", lambda db, submission: [])
    refused = other.press(parts)
    assert refused.status_code == 409 and refused.json()["detail"] == check.ALREADY
    assert len(_runs(db, file)) == len(parts) - 2 and ai.asked == []


def test_a_check_a_stopped_workbench_left_is_closed_in_words(
    db: Session, ai: Model, page: Page, file: Submission, later: Later
) -> None:
    page.press()
    for run in _runs(db, file):
        run.status, run.finished_at = AgentRunStatus.FAILED, datetime.now(UTC)
        run.failure = work.LEFT_WORKING
    row = db.get_one(AiCheck, later.check_id)
    db.flush()
    assert page.view()["running"]  # the agents have only just ended
    long_ago = datetime.now(UTC) - check.LEFT_AFTER - timedelta(minutes=1)
    for run in _runs(db, file):
        run.finished_at = long_ago
    row.updated_at = long_ago
    db.flush()
    shown = page.view()
    assert not shown["running"]
    assert {p["reason"] for p in shown["parts"]} == {work.LEFT_WORKING, check.LEFT}
    assert set(page.states().values()) == {"failed"} and page.label() == "preliminary"


def test_a_review_that_ends_ends_the_check_and_the_label_stays(
    db: Session, ai: Model, page: Page, file: Submission, later: Later
) -> None:
    page.press()
    file.stage = Stage.READY_FOR_RATING
    coverage.on_stage(db, file, moves.Move(Stage.IN_REVIEW, Stage.READY_FOR_RATING))
    check.finish(later.check_id, _sessions(db))
    assert ai.asked == []
    shown = page.view()
    assert not shown["running"] and page.label() == "preliminary"
    assert {p["reason"] for p in shown["parts"] if p["part"] in ("playbook", "summary")} == {
        check.STOPPED
    }
    assert page.press(["playbook"]).status_code == 409


def _sessions(db: Session) -> Any:
    from uw_evals.agent_replay import Sessions

    return Sessions(db)


# -- why a score is preliminary again ------------------------------------------------------------


def _new_insured(db: Session, file: Submission, person: Person) -> None:
    file.insured = Insured(
        organisation_id=file.organisation_id,
        legal_name="Another Name LLC",
        state="TX",
        sic_code=file.insured.sic_code,
    )


def _new_document(db: Session, file: Submission, person: Any) -> None:
    document = Document(
        organisation_id=file.organisation_id,
        submission_id=file.id,
        type="loss_run",
        filename="late.pdf",
        content_type="application/pdf",
        storage_key=f"test/{uuid.uuid4()}",
        size_bytes=1,
        sha256=uuid.uuid4().hex * 2,
        page_count=1,
    )
    db.add(document)
    db.flush()
    db.add(
        DocumentPage(
            organisation_id=file.organisation_id,
            document_id=document.id,
            page_number=1,
            text="Nothing.",
        )
    )


def _new_line(db: Session, file: Submission, person: Person) -> None:
    line = next(x for x in ("commercial_auto", "property") if x not in file.lines)
    file.lines = [*file.lines, line]


def _new_playbook(db: Session, file: Submission, person: Person) -> ConfigVersion:
    owner, approver = person(RoleKey.CONFIGURATION_OWNER), person(RoleKey.CONFIGURATION_APPROVER)
    version = upload.upload(
        db, owner, PLAYBOOK.name, None, PLAYBOOK.read_bytes(), ConfigKind.PLAYBOOK
    )
    playbook.load_expected(db, owner, version, PLAYBOOK_FLAGS.read_bytes(), PLAYBOOK_FLAGS.name)
    versions.decide_all(db, owner, version, Decision.CONFIRMED)
    submitted = approval.submit(db, owner, version)
    approval.approve(db, approver, version, expected_round=submitted.round)
    db.flush()
    return version


def _new_finding(db: Session, file: Submission, person: Any, said: str = "An inspection") -> None:
    result = OutsideDataResult(
        organisation_id=file.organisation_id,
        submission_id=file.id,
        insured_id=file.insured_id,
        source=OutsideSource.WORKPLACE_SAFETY,
        connector="workplace-safety-stand-in",
        status="returned",
        payload={},
        synthetic=True,
    )
    db.add(result)
    db.flush()
    db.add(
        OutsideFinding(
            organisation_id=file.organisation_id,
            result_id=result.id,
            kind="inspection",
            summary=said,
            details={},
        )
    )


@pytest.mark.parametrize(
    ("change", "gap", "missing"),
    [
        (_new_insured, "insured", {"agents"}),
        (_new_document, "documents", {"agents", "playbook"}),
        (_new_line, "lines", {"agents", "playbook", "summary"}),
        (_new_playbook, "playbook", {"playbook"}),
        (_new_finding, "findings", {"playbook"}),
    ],
)
def test_what_changes_after_the_check_makes_the_score_preliminary_again(
    db: Session,
    ai: Model,
    page: Page,
    file: Submission,
    person: Person,
    change: Callable[..., Any],
    gap: str,
    missing: set[str],
) -> None:
    page.press()
    assert page.label() == "recalculated"
    ai.asked = []
    change(db, file, person)
    if change is not _new_playbook:
        file.version += 1  # every change a person or a source makes to the file raises it
    db.flush()
    _labels(page, gap)
    shown = page.view()
    assert (shown["gap"], shown["gap_words"]) == (gap, coverage.GAPS[gap])
    found = {"agents" if p in ("casualty", "property") else p for p in page.missing()}
    assert found == missing
    # Nothing was read by itself, and one click makes good what is missing and no more.
    assert ai.asked == []
    runs = len(_runs(db, file))
    assert page.press().status_code == 202
    assert ("agents" in missing) == (len(_runs(db, file)) > runs)
    assert page.view()["gap"] is None and page.label() == "recalculated"


def test_what_is_taken_away_leaves_the_score_recalculated(
    db: Session, ai: Model, page: Page, file: Submission, person: Person
) -> None:
    """A dropped line and a finding that has gone leave nothing the check has not seen."""
    _new_line(db, file, person)
    _new_finding(db, file, person)
    db.flush()
    page.press()
    assert page.label() == "recalculated"
    dropped = {"line": file.lines[-1], "reason": "Not ours", "at": file.created_at.isoformat()}
    file.dropped_lines = [dropped]
    mine = select(OutsideDataResult.id).where(OutsideDataResult.submission_id == file.id)
    for finding in db.scalars(select(OutsideFinding).where(OutsideFinding.result_id.in_(mine))):
        db.delete(finding)
    file.version += 1
    db.flush()
    _labels(page, None)


def test_a_review_that_ends_unread_since_a_change_ends_preliminary(
    db: Session, ai: Model, page: Page, file: Submission, person: Person
) -> None:
    page.press()
    assert page.label() == "recalculated"
    _new_document(db, file, person)
    file.version += 1
    file.stage = Stage.READY_FOR_RATING
    # The whole list, as the change of the stage calls it.
    for target in workflow.STAGE_LISTENERS:
        moved = moves.Move(Stage.IN_REVIEW, Stage.READY_FOR_RATING)
        listeners.resolve(target)(db, file, moved)
    db.flush()
    assert page.label() == "preliminary" and page.view()["gap"] == "documents"


def test_after_the_review_nothing_makes_it_preliminary_again(
    db: Session, ai: Model, page: Page, file: Submission, person: Person
) -> None:
    page.press()
    file.stage = Stage.READY_FOR_RATING
    coverage.on_stage(db, file, moves.Move(Stage.IN_REVIEW, Stage.READY_FOR_RATING))
    _new_playbook(db, file, person)
    file.version += 1
    db.flush()
    assert page.label() == "recalculated" and page.view()["gap"] is None


# -- what cannot run -----------------------------------------------------------------------------


def test_with_ai_off_nothing_can_be_started_and_nothing_is_said_to_be_found(
    db: Session, page: Page, file: Submission, monkeypatch: pytest.MonkeyPatch
) -> None:
    def off() -> None:
        raise llm.ModelUnavailable("no key")

    monkeypatch.setattr(work, "get_runner", off)
    shown = page.view()
    assert shown["ai_on"] is False and set(page.states().values()) == {"unavailable"}
    refused = page.press(["playbook"])
    assert refused.status_code == 409
    assert refused.json()["detail"] == "The check against the playbook: not available here"


def test_without_approved_instructions_the_rest_runs(
    db: Session, ai: Model, page: Page, file: Submission
) -> None:
    for version in db.scalars(
        select(ConfigVersion).where(ConfigVersion.kind == ConfigKind.SKILL_FILES)
    ):
        version.status = VersionStatus.SUPERSEDED
    db.flush()
    parts = {p["part"]: p for p in page.view()["parts"]}
    assert parts["casualty"]["state"] == "unavailable"
    assert parts["casualty"]["reason"] == work.NO_SKILLS_WORDS
    assert page.missing() == ["playbook", "summary"]
    assert page.press().status_code == 202
    assert ai.asked == [PLAYBOOK_TASK, SUMMARY_TASK] and _runs(db, file) == []
    assert page.label() == "preliminary"


def test_a_start_the_agents_refuse_leaves_nothing_running(
    db: Session, page: Page, ai: Model, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_: Any) -> None:
        raise work.Refused("The signed approvals are missing")

    with monkeypatch.context() as closed:
        closed.setattr(work, "start", refuse)
        response = page.press()
    assert response.status_code == 409
    assert response.json()["detail"] == "The signed approvals are missing"
    assert (page.view()["running"], page.view()["id"], ai.asked) == (False, None, [])
    assert db.scalars(select(AiCheck)).all() == []
    assert page.press().status_code == 202


def test_an_installation_with_agents_alone_offers_the_agents_and_stays_preliminary(
    db: Session, page: Page, file: Submission, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A private installation has the agents over its original files, and no other model."""
    monkeypatch.setattr(llm, "status", lambda: "not_configured")
    shown = page.view()
    assert shown["ai_on"]
    closed = {"playbook": "unavailable", "summary": "unavailable"}
    assert page.states() == {"casualty": "missing", **closed}
    assert page.press().status_code == 202
    assert page.states() == {"casualty": "done", **closed}
    assert (page.view()["gap"], page.label()) == ("incomplete", "preliminary")
    # What the agent found on the web is not tried on a model that is not there.
    assert _logged(db, file) == "The AI check is not complete"


def _empty(db: Session, file: Submission) -> None:
    """A file the playbook check has nothing to look at in: no document, nothing from outside."""
    db.execute(delete(Document).where(Document.submission_id == file.id))
    db.execute(delete(OutsideDataResult).where(OutsideDataResult.submission_id == file.id))
    db.expire_all()


def _logged(db: Session, file: Submission) -> str:
    return db.scalars(
        select(ActivityEvent.summary).where(
            ActivityEvent.submission_id == file.id, ActivityEvent.action == "ai_check.finished"
        )
    ).one()


def test_without_a_document_the_score_stays_preliminary_and_the_first_one_is_offered(
    db: Session, ai: Model, page: Page, file: Submission, agent_replay: Callable[..., Any]
) -> None:
    _empty(db, file)
    agent_replay("limited.json")
    shown = page.view()
    assert (shown["unchecked"], page.missing()) == ("no_documents", ["casualty", "summary"])
    assert page.states()["playbook"] == "empty"
    assert page.press().status_code == 202
    assert ai.asked == [SUMMARY_TASK] and page.missing() == []
    assert page.states()["playbook"] == "empty" and page.view()["gap"] == "incomplete"
    assert page.label() == "preliminary" and _logged(db, file) == "The AI check is not complete"
    # The first document is the ordinary case: nothing starts by itself, the button offers it.
    _new_document(db, file, None)
    file.version += 1
    db.flush()
    assert page.label() == "preliminary" and ai.asked == [SUMMARY_TASK]
    shown = page.view()
    assert (shown["gap"], shown["unchecked"]) == ("documents", None)
    assert page.missing() == ["casualty", "playbook"]
    assert page.press().status_code == 202
    assert PLAYBOOK_TASK in ai.asked and page.label() == "recalculated"


def test_what_was_found_outside_moves_the_score_of_a_file_without_a_document(
    db: Session, ai: Model, page: Page, file: Submission, agent_replay: Callable[..., Any]
) -> None:
    _empty(db, file)
    agent_replay("limited.json")
    _new_finding(db, file, None, "An assault in the car park")
    spot = {"look_for": "L1", "source": "F1", "page": 0, "statement": "An assault."}
    ai.spots = {"found": [{**spot, "quote": "An assault in the car park"}]}
    file.version += 1
    db.flush()
    assert page.view()["unchecked"] == "no_documents"
    assert page.missing() == ["casualty", "playbook", "summary"]
    before = _score(db, file)
    assert page.press().status_code == 202
    shown = page.view()
    assert (shown["red"], shown["red_moved"]) == (1, 1) and _score(db, file) < before
    assert (Decimal(shown["before"]), Decimal(shown["after"])) == (before, _score(db, file))
    # Everything there is has been looked at, and still nobody has seen a document.
    assert page.missing() == [] and page.states()["playbook"] == "done"
    assert (shown["gap"], page.label()) == ("incomplete", "preliminary")


def test_what_an_agent_finds_is_checked_where_there_was_nothing_to_check(
    db: Session, ai: Model, page: Page, file: Submission
) -> None:
    _empty(db, file)
    assert page.states()["playbook"] == "empty"
    assert page.press(["casualty", "summary"]).status_code == 202
    assert ai.asked == [PLAYBOOK_TASK, SUMMARY_TASK]
    assert page.states()["playbook"] == "done" and page.missing() == []
    assert (page.view()["unchecked"], page.label()) == ("no_documents", "preliminary")


def test_without_an_approved_playbook_the_score_stays_preliminary(
    db: Session, ai: Model, page: Page, file: Submission
) -> None:
    for version in db.scalars(select(ConfigVersion).where(ConfigVersion.kind == "playbook")):
        version.status = VersionStatus.SUPERSEDED
    db.flush()
    assert (page.view()["unchecked"], page.missing()) == ("no_playbook", ["casualty", "summary"])
    assert page.press().status_code == 202
    # What the agent found on the web is not checked either: there is nothing to check it for.
    assert ai.asked == [SUMMARY_TASK] and page.states()["playbook"] == "unavailable"
    assert (page.view()["gap"], page.label()) == ("incomplete", "preliminary")


def test_only_what_the_page_named_follows_a_part_run_again(
    db: Session, ai: Model, page: Page, file: Submission
) -> None:
    """The documents' check failed, and the person asks for the agent alone once more. Its
    new findings do not start what they were shown as missing and did not ask for."""
    ai.fails = {PLAYBOOK_TASK}
    page.press()
    assert page.missing() == ["playbook"]
    ai.asked, ai.fails = [], set()
    assert page.press(["casualty"], again=True).status_code == 202
    assert ai.asked == [] and page.missing() == ["playbook"]
    assert page.label() == "preliminary"


def test_what_comes_in_while_the_summary_is_written_again_is_not_checked_unasked(
    db: Session, ai: Model, page: Page, file: Submission, person: Person, later: Later
) -> None:
    """Only an agent of the same click leaves something behind that the click had named."""
    page.press()
    check.finish(later.check_id, _sessions(db))
    ai.asked = []
    page.press(["summary"], again=True)
    _new_finding(db, file, person)
    check.finish(later.check_id, _sessions(db))
    assert ai.asked == [SUMMARY_TASK] and page.states()["playbook"] == "missing"


# -- item 128 --------------------------------------------------------------------------------------


def test_a_flag_read_under_a_newer_playbook_counts_at_once(
    db: Session, ai: Model, page: Page, file: Submission, person: Person
) -> None:
    """The score stood on the playbook before, the documents are read under the new one: the
    score that follows reads the new one too, and says so."""
    old = _score(db, file)
    newer = _new_playbook(db, file, person)
    page.press()
    score = scoring.current_score(db, file)
    assert score is not None and score.playbook_version_id == newer.id
    assert score.value is not None and score.value < old
    assert page.view()["red"] == 1


def test_the_night_makes_good_a_score_that_missed_the_newer_playbook(
    db: Session, ai: Model, file: Submission, person: Person, monday: date
) -> None:
    old = _score(db, file)
    newer = _new_playbook(db, file, person)
    spotting.read(db, file)  # as before section 24: read, and scored under the one before
    db.flush()
    organisation = db.get_one(Organisation, file.organisation_id)
    assert _score(db, file) == old
    memo.refresh_stale(db, organisation, monday)
    score = scoring.current_score(db, file)
    assert score is not None and score.playbook_version_id == newer.id and score.value is not None
    assert score.value < old
    assert triage.read_since(db, file, newer) is None


@pytest.mark.parametrize("part", ["summary", "again", "playbook"])
def test_the_score_and_label_stop_at_handoff(
    db: Session, ai: Model, page: Page, file: Submission, monkeypatch: pytest.MonkeyPatch, part: str
) -> None:
    if part == "again":
        assert page.press().status_code == 202
        assert page.label() == "recalculated"
        ai.asked.clear()
    before = _score(db, file)
    at_handoff = []
    original = ai.structured

    def hand_off(*, task: str, **request: Any) -> llm.Reply:
        if task == (SUMMARY_TASK if part == "summary" else PLAYBOOK_TASK):
            at_handoff.append(_score(db, file))
            file.stage = Stage.READY_FOR_RATING
            coverage.on_stage(db, file, moves.Move(Stage.IN_REVIEW, Stage.READY_FOR_RATING))
            db.flush()
        return original(task=task, **request)

    monkeypatch.setattr(ai, "structured", hand_off)
    answer = page.press(["playbook"], again=True) if part == "again" else page.press()
    assert answer.status_code == 202
    assert not page.view()["running"]
    if part == "summary":
        assert ai.asked == [PLAYBOOK_TASK, SUMMARY_TASK]
        assert _score(db, file) < before
    else:
        assert ai.asked == [PLAYBOOK_TASK] and _score(db, file) == before
    assert at_handoff == [_score(db, file)]
    assert page.label() == ("preliminary" if part == "playbook" else "recalculated")


def test_a_flag_decision_catches_up_but_does_not_go_back_to_an_older_playbook(
    db: Session, ai: Model, file: Submission, person: Person
) -> None:
    from app.models import SpottedFlag

    previous = playbook.current(db, file.organisation_id)
    assert previous is not None
    old = _score(db, file)
    newer = _new_playbook(db, file, person)
    spotting.read(db, file)
    flag = db.scalars(
        select(SpottedFlag).where(
            SpottedFlag.submission_id == file.id, SpottedFlag.version_id == newer.id
        )
    ).one()
    spotting.decide(db, person(RoleKey.UNDERWRITER), flag, confirm=True)
    assert _score(db, file) < old
    newest = _new_playbook(db, file, person)
    assert triage.read_since(db, file, newest) is None
    assert triage.read_since(db, file, previous) == newer
    assert ai.asked == [PLAYBOOK_TASK]


def test_an_unchanged_page_reuses_the_label_of_the_same_file_and_playbook(
    db: Session, ai: Model, page: Page, file: Submission, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert page.press().status_code == 202
    assert page.view()["gap"] is None
    db.flush()
    held = coverage.checks_of(db, file)[0]
    assert held.seen_version == file.version and held.seen_playbook_id

    recalculations = []
    settle = coverage.settle

    def observed(*args: Any, **kwargs: Any) -> None:
        recalculations.append(True)
        settle(*args, **kwargs)

    monkeypatch.setattr(coverage, "settle", observed)
    assert page.view()["gap"] is None
    assert page.label() == "recalculated"
    assert not recalculations


def test_the_second_copy_of_a_part_starts_nothing(
    db: Session, ai: Model, page: Page, file: Submission
) -> None:
    parts = page.missing()
    assert page.press([*parts, parts[0]]).status_code == 409
    assert page.view()["id"] is None and ai.asked == [] and not _runs(db, file)


def test_the_check_left_by_a_stopped_workbench_waits_ten_minutes(
    db: Session, ai: Model, page: Page, file: Submission, later: Later
) -> None:
    assert page.press().status_code == 202
    row = db.get_one(AiCheck, later.check_id)
    for seconds, running in ((570, True), (630, False)):
        then = datetime.now(UTC) - timedelta(seconds=seconds)
        for run in _runs(db, file):
            run.status, run.finished_at = AgentRunStatus.FAILED, then
            run.failure = work.LEFT_WORKING
        row.updated_at = then
        db.flush()
        assert page.view()["running"] is running


def test_a_result_waiting_for_acceptance_can_be_run_again_only_by_request(
    db: Session, page: Page, file: Submission, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(llm, "status", lambda: "not_configured")
    assert page.press().status_code == 202
    (first,) = _runs(db, file)
    first.input_digest = "1" * 64
    db.flush()
    shown = page.view()
    assert page.states()["casualty"] == "review" and page.missing() == []
    assert page.press(["casualty"]).status_code == 409
    assert page.press(["casualty"], again=True, seen=None).status_code == 409
    assert page.press(["casualty"], again=True, seen=shown["id"]).status_code == 202
    runs = page.client.get(f"/api/submissions/{file.id}/agent", headers=page.headers).json()
    latest, earlier = runs["agents"][0]["runs"]
    assert earlier["id"] == str(first.id) and earlier["findings"]
    assert latest["id"] != earlier["id"]
    assert len(_runs(db, file)) == 2 and page.label() == "preliminary"


def test_a_repeat_names_only_its_own_work_and_keeps_its_flag_counts(
    db: Session, ai: Model, page: Page, file: Submission
) -> None:
    assert page.press().status_code == 202
    assert _logged(db, file) == "The AI check is done"
    assert page.press(["summary"], again=True).status_code == 202
    row = coverage.checks_of(db, file)[0]
    assert "summary" not in row.inputs["follow"]
    # The click's counts and the totals shown now can all differ.
    row.flags_before = {"red": 1, "green": 3}
    row.flags_after = {"red": 1, "green": 1}
    db.flush()
    shown = page.view()
    assert shown["started_at"] and shown["finished_at"]
    assert [p["part"] for p in shown["parts"] if p["latest"]] == ["summary"]
    assert (shown["green_moved"], shown["green"]) == (-2, 0)
    reading = playbook.current(db, file.organisation_id)
    assert reading and triage.read_since(db, file, None) == reading


def test_the_installed_run_counts_only_once_accepted(
    db: Session, ai: Model, page: Page, file: Submission, person: Person
) -> None:
    assert page.press().status_code == 202
    (run,) = _runs(db, file)
    run.input_digest = "1" * 64
    db.flush()
    assert page.states()["casualty"] == "review"
    assert not next(p for p in page.view()["parts"] if p["part"] == "casualty")["stands"]
    run.accepted_at, run.accepted_by = datetime.now(UTC), person(RoleKey.UNDERWRITER).id
    db.flush()
    assert page.states()["casualty"] == "done"


def test_a_summary_marked_stale_is_offered_by_itself(
    db: Session, ai: Model, page: Page, file: Submission
) -> None:
    assert page.press().status_code == 202
    saved = summaries.current(db, file)
    assert saved is not None
    saved.stale_since = datetime.now(UTC)
    db.flush()
    assert page.missing() == ["summary"]
    assert page.label() == "recalculated"


def test_a_review_that_ends_before_the_file_lock_refuses_the_click(
    db: Session, ai: Model, page: Page, file: Submission, person: Person
) -> None:
    body = check.Start.model_validate({"parts": page.missing(), "seen": None})
    file.stage = Stage.READY_FOR_RATING
    db.flush()
    with pytest.raises(work.Refused, match=check.CHANGED):
        check.start(db, file, person(RoleKey.UNDERWRITER), body)
    assert not _runs(db, file) and ai.asked == []


def test_a_repeat_that_failed_cannot_run_with_the_model_off(
    ai: Model, page: Page, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert page.press().status_code == 202
    ai.fails = {SUMMARY_TASK}
    assert page.press(["summary"], again=True).status_code == 202
    assert page.states()["summary"] == "failed"
    monkeypatch.setattr(llm, "status", lambda: "not_configured")
    assert page.states()["summary"] == "unavailable"
    assert page.press(["summary"], again=True).status_code == 409


def test_a_second_agent_that_the_file_does_not_need_cannot_be_requested(
    ai: Model, page: Page
) -> None:
    assert "property" not in page.states()
    answer = page.press(["property"], again=True)
    assert answer.status_code == 409 and answer.json()["detail"] == check.CHANGED
    assert page.view()["id"] is None and not ai.asked


def test_the_model_can_read_and_write_even_when_the_agents_are_off(
    ai: Model, page: Page, monkeypatch: pytest.MonkeyPatch
) -> None:
    def off() -> None:
        raise llm.ModelUnavailable("not configured")

    monkeypatch.setattr(work, "get_runner", off)
    assert page.view()["ai_on"] and page.missing() == ["playbook", "summary"]
    assert page.press().status_code == 202
    assert ai.asked == [PLAYBOOK_TASK, SUMMARY_TASK] and page.label() == "preliminary"


def test_the_limit_is_in_the_log_in_the_workbenchs_name(
    db: Session, ai: Model, page: Page, file: Submission, agent_replay: Callable[..., Any]
) -> None:
    agent_replay("cap.json")
    assert page.press().status_code == 202
    assert _logged(db, file) == "The AI check is not complete: the casualty agent did not finish"
    ended = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.submission_id == file.id, ActivityEvent.action == "ai_check.finished"
        )
    ).one()
    assert ended.actor_type == ActorType.SYSTEM and ended.actor_label == "workbench"


@pytest.mark.parametrize("stage", [Stage.READY_FOR_RATING, Stage.DECLINED, Stage.WITHDRAWN])
@pytest.mark.parametrize("part", ["playbook", "summary"])
@pytest.mark.parametrize("listener_first", [True, False])
def test_only_the_evidence_present_at_the_decision_stands(
    db: Session,
    ai: Model,
    page: Page,
    file: Submission,
    monkeypatch: pytest.MonkeyPatch,
    stage: Stage,
    part: str,
    listener_first: bool,
) -> None:
    from app.models import SpottedFlag, SubmissionSummary

    # Preserve an earlier summary even if this click meant to replace it.
    earlier = summaries.write(db, file)
    db.flush()
    original = ai.structured
    before = []
    move = moves.Move(Stage.IN_REVIEW, stage)

    def evidence() -> tuple[Any, ...]:
        return (
            _score(db, file),
            set(
                db.execute(
                    select(SpottedFlag.id, SpottedFlag.is_current).where(
                        SpottedFlag.submission_id == file.id
                    )
                )
            ),
            set(
                db.execute(
                    select(SubmissionSummary.id, SubmissionSummary.is_current).where(
                        SubmissionSummary.submission_id == file.id
                    )
                )
            ),
            set(
                db.scalars(
                    select(ActivityEvent.id).where(
                        ActivityEvent.submission_id == file.id,
                        ActivityEvent.action.in_(
                            [spotting.READ, spotting.SPOTTED, "summary.written"]
                        ),
                    )
                )
            ),
        )

    def decide(*, task: str, **request: Any) -> llm.Reply:
        if task == (SUMMARY_TASK if part == "summary" else PLAYBOOK_TASK):
            before.append(evidence())
            file.stage = stage
            db.flush()
            if listener_first:
                coverage.on_stage(db, file, move)
        return original(task=task, **request)

    monkeypatch.setattr(ai, "structured", decide)
    # A completed check supplies the agents and playbook reading for the summary repeat.
    assert page.press().status_code == 202
    if part == "summary" and not before:
        assert page.press(["summary"], again=True).status_code == 202
    if not listener_first:
        coverage.on_stage(db, file, move)
    db.flush()
    assert before == [evidence()]
    assert summaries.current(db, file) is earlier
    assert bool(spotting.last_reading(db, file)) == (part == "summary")
    assert page.label() == ("preliminary" if part == "playbook" else "recalculated")
    row = coverage.checks_of(db, file)[0]
    assert row.finished_at and row.parts[part] == {"state": "failed", "reason": check.STOPPED}


def test_a_decision_in_another_session_while_the_answer_is_outstanding(
    engine: Any, restore_seeded_book: Callable[[], None], ai: Model, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sqlalchemy import text

    try:
        with Session(engine) as db:
            file = db.scalars(
                select(Submission)
                .join(Loss, Loss.submission_id == Submission.id)
                .where(Loss.description.ilike("%assault%"))
            ).first()
            assert file is not None
            file.stage = Stage.IN_REVIEW
            user = next(u for u in db.scalars(select(User)) if RoleKey.UNDERWRITER in u.role_keys)
            db.flush()
            row, _ = check.start(
                db,
                file,
                user,
                check.Start.model_validate({"parts": ["playbook"], "again": True, "seen": None}),
            )
            case, key = file.id, row.id
            db.commit()
        answer = ai.structured
        decided = []

        def hand_off(**request: Any) -> llm.Reply:
            try:
                return decide(**request)
            except Exception as exc:
                pytest.fail(str(exc))

        def decide(**request: Any) -> llm.Reply:
            with Session(engine) as other:
                other.execute(text("SET LOCAL lock_timeout = '1s'"))
                current = other.get_one(Submission, case, with_for_update={"of": Submission})
                current.stage = Stage.READY_FOR_RATING
                other.commit()
                decided.append(True)
            return answer(**request)

        monkeypatch.setattr(ai, "structured", hand_off)
        check.finish(key)
        with Session(engine) as db:
            assert decided == [True], db.get_one(AiCheck, key).parts
            assert db.get_one(Submission, case).stage == Stage.READY_FOR_RATING
            assert db.get_one(AiCheck, key).parts["playbook"]["reason"] == check.STOPPED
    finally:
        restore_seeded_book()


def test_failed_reading_stays_in_activity(
    db: Session, ai: Model, page: Page, file: Submission
) -> None:
    ai.fails = {PLAYBOOK_TASK}
    assert page.press().status_code == 202
    assert page.states()["playbook"] == "failed" and spotting.last_reading(db, file) is None
    event = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.submission_id == file.id, ActivityEvent.action == spotting.READ_FAILED
        )
    ).one()
    assert (
        event.summary == "The documents could not be read for the playbook: the answer was cut off"
    )


def test_a_large_reading_remains_active_between_answers(
    db: Session, ai: Model, page: Page, file: Submission, monkeypatch: pytest.MonkeyPatch
) -> None:
    document = next(d for d in spotting.documents(db, file) if d.pages)
    for n in range(len(document.pages) + 1, 301):
        db.add(
            DocumentPage(
                organisation_id=file.organisation_id,
                document_id=document.id,
                page_number=n,
                text="Line of text. " * 280,
            )
        )
    document.page_count = 300
    db.flush()
    db.expire(document, ["pages"])
    original = ai.structured
    times: list[datetime] = []

    def observe(*, task: str, **request: Any) -> llm.Reply:
        if task == PLAYBOOK_TASK:
            row = coverage.checks_of(db, file)[0]
            if not times:
                row.updated_at = datetime.now(UTC) - timedelta(minutes=9)
                db.flush()
            times.append(row.updated_at)
        return original(task=task, **request)

    monkeypatch.setattr(ai, "structured", observe)
    assert page.press().status_code == 202
    assert len(times) > 1 and times[1] > times[0]
    assert page.states()["playbook"] == "done"


@pytest.mark.parametrize("part", ["playbook", "summary"])
def test_an_answer_to_a_closed_check_cannot_replace_a_newer_one(
    db: Session, page: Page, ai: Model, file: Submission, monkeypatch: pytest.MonkeyPatch, part: str
) -> None:
    original = ai.structured

    def close(**request: Any) -> llm.Reply:
        row = coverage.checks_of(db, file)[0]
        check._end(db, row, file, check.LEFT)
        return original(**request)

    monkeypatch.setattr(ai, "structured", close)
    assert page.press([part], again=True).status_code == 202
    assert ai.asked == [PLAYBOOK_TASK if part == "playbook" else SUMMARY_TASK]
    assert not spotting.last_reading(db, file) and not summaries.current(db, file)
    assert coverage.checks_of(db, file)[0].parts[part]["reason"] == check.LEFT


@pytest.mark.parametrize("when", ["follow_up", "first", "during"])
def test_deleting_an_email_during_a_check(
    db: Session,
    upload: Any,
    inbox: Any,
    model: Any,
    person: Person,
    when: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.intake import deletion
    from app.models import InboundEmail

    first, follow = inbox.late_pair
    opened = upload(first, who="dexter")
    late = upload(follow, who="dexter")
    case = uuid.UUID(opened["submissions"][0]["id"])
    file = db.get_one(Submission, case)
    file.stage = Stage.IN_REVIEW
    db.flush()
    ai = Model()
    monkeypatch.setattr(llm, "get_client", lambda: ai)
    monkeypatch.setattr(llm, "status", lambda: "configured")
    row, _ = check.start(
        db,
        file,
        person(RoleKey.UNDERWRITER),
        check.Start.model_validate({"parts": ["playbook", "summary"], "again": True, "seen": None}),
    )
    key = row.id
    db.commit()

    def remove() -> None:
        email = db.get_one(InboundEmail, uuid.UUID((opened if when == "first" else late)["id"]))
        assert email.uploaded_by
        deletion.delete_email(db, email, email.uploaded_by, "Testing")
        db.commit()

    answer = ai.structured

    def removing(**request: Any) -> llm.Reply:
        remove()
        return answer(**request)

    if when == "during":
        monkeypatch.setattr(ai, "structured", removing)
    else:
        remove()
        db.expire_all()
    check.finish(key, _sessions(db))
    assert ai.asked == ([PLAYBOOK_TASK] if when == "during" else [])
    assert db.get(AiCheck, key, populate_existing=True) is None
    if when != "first":
        assert not spotting.last_reading(db, file) and not summaries.current(db, file)


@pytest.mark.parametrize("earlier", [False, True])
def test_the_read_that_gives_an_agent_up_closes_its_check(
    db: Session, ai: Model, page: Page, file: Submission, later: Later, earlier: bool
) -> None:
    assert page.press().status_code == 202
    (run,) = _runs(db, file)
    row = db.get_one(AiCheck, later.check_id)
    assert str(run.status) == "working"
    run.requested_at = row.updated_at = datetime.now(UTC) - work.REAP_AFTER + timedelta(seconds=30)
    db.flush()
    assert page.view()["running"] and page.states()["casualty"] == "working"
    assert page.press(["playbook"], again=True).status_code == 409
    run.requested_at -= timedelta(minutes=1)
    db.flush()
    if earlier:
        assert work.reap(db, file.organisation_id) == 1
        db.flush()
    assert not page.view()["running"]
    assert run.status == AgentRunStatus.FAILED and run.failure == work.LEFT_WORKING
    assert row.finished_at and row.parts["playbook"]["reason"] == check.LEFT
    assert page.press().status_code == 202


def test_a_check_without_an_agent_is_closed_after_ten_minutes(
    db: Session, ai: Model, page: Page, later: Later
) -> None:
    assert page.press(["summary"], again=True).status_code == 202
    row = db.get_one(AiCheck, later.check_id)
    row.updated_at = datetime.now(UTC) - timedelta(minutes=10, seconds=1)
    db.flush()
    assert not page.view()["running"] and row.parts["summary"]["reason"] == check.LEFT


@pytest.mark.parametrize("topic", ["ai-check", "agent"])
def test_the_first_read_after_upgrade_ends_a_run_left_working(
    db: Session, ai: Model, page: Page, file: Submission, later: Later, topic: str
) -> None:
    assert page.press(["casualty"], again=True).status_code == 202
    (run,) = _runs(db, file)
    row = db.get_one(AiCheck, later.check_id)
    # 0036 links the original run to a closed record without flag counts.
    row.flags_before = None
    row.finished_at = datetime.now(UTC)
    db.flush()
    assert str(run.status) == "working"
    response = page.client.get(f"/api/submissions/{file.id}/{topic}", headers=page.headers)
    assert response.status_code == 200
    assert run.status == AgentRunStatus.FAILED and run.failure == work.LEFT_WORKING
    assert not page.view()["running"] and page.states()["casualty"] == "failed"
    assert page.press().status_code == 202


def test_a_summary_loses_its_place_before_the_overview_is_opened(
    db: Session, file: Submission, person: Person, page: Page, ai: Model
) -> None:
    from app.models import SpottedFlag

    ai.cites = "score 35"
    assert page.press().status_code == 202
    assert page.states()["summary"] == "done"
    flag = db.scalars(select(SpottedFlag).where(SpottedFlag.submission_id == file.id)).one()
    spotting.decide(db, person(RoleKey.UNDERWRITER), flag, False, "A different loss")
    saved = summaries.current(db, file)
    assert saved and not saved.stale_since and summaries.changed_sources(db, file, saved)
    assert page.missing() == ["summary"]
    summaries.mark_if_changed(db, file)
    assert page.missing() == ["summary"]


def test_no_passages_need_no_documents(
    db: Session, file: Submission, ai: Model, page: Page, monkeypatch: pytest.MonkeyPatch
) -> None:
    _empty(db, file)
    monkeypatch.setattr(playbook, "for_submission", lambda *args: [])
    assert page.states()["playbook"] == "unavailable"
    assert page.view()["unchecked"] is None
    assert page.press().status_code == 202
    assert page.label() == "recalculated" and page.view()["gap"] is None


def test_a_file_still_in_triage_keeps_up_with_the_next_document(
    db: Session, file: Submission, page: Page, ai: Model, person: Person
) -> None:
    assert page.press().status_code == 202
    file.stage = Stage.TRIAGED
    row = coverage.checks_of(db, file)[0]
    row.flags_before = row.seen_version = None
    db.flush()
    assert page.label() == "recalculated"
    _new_document(db, file, person)
    file.version += 1
    db.flush()
    assert page.label() == "preliminary" and page.view()["gap"] == "documents"


@pytest.mark.parametrize("agents", [True, False])
def test_unavailable_reading_and_summary_stand_but_cannot_cost_anything(
    db: Session,
    file: Submission,
    page: Page,
    ai: Model,
    monkeypatch: pytest.MonkeyPatch,
    agents: bool,
) -> None:
    assert page.press().status_code == 202
    saved = summaries.current(db, file)
    reading = spotting.last_reading(db, file)
    assert saved and reading
    ai.asked.clear()
    monkeypatch.setattr(llm, "status", lambda: "not_configured")
    if not agents:

        def off() -> None:
            raise llm.ModelUnavailable("not configured")

        monkeypatch.setattr(work, "get_runner", off)
    assert page.view()["ai_on"] is agents
    assert set(page.states().values()) == {"done"}
    for name in ["playbook", "summary"]:
        refused = page.press([name], again=True)
        assert refused.status_code == 409
        assert refused.json()["detail"] == f"{check.WORDS[name].capitalize()}: {check.HERE}"
    assert all(
        p["unavailable"] == check.HERE for p in page.view()["parts"] if p["part"] != "casualty"
    )
    if agents:
        assert page.press(["casualty"], again=True).status_code == 202
        assert not coverage.checks_of(db, file)[0].inputs["follow"]
    assert summaries.current(db, file) is saved and spotting.last_reading(db, file) is reading
    assert ai.asked == []


@pytest.mark.parametrize("skills", [True, False])
@pytest.mark.parametrize("waiting", [True, False])
def test_a_run_stays_readable_without_an_agent_to_run_it_again(
    db: Session,
    file: Submission,
    page: Page,
    ai: Model,
    monkeypatch: pytest.MonkeyPatch,
    skills: bool,
    waiting: bool,
) -> None:
    assert page.press().status_code == 202
    (run,) = _runs(db, file)
    if waiting:
        run.input_digest = "1" * 64
    if skills:

        def off() -> None:
            raise llm.ModelUnavailable("not configured")

        monkeypatch.setattr(work, "get_runner", off)
    else:
        for v in db.scalars(
            select(ConfigVersion).where(ConfigVersion.kind == ConfigKind.SKILL_FILES)
        ):
            v.status = VersionStatus.SUPERSEDED
    db.flush()
    agent = next(p for p in page.view()["parts"] if p["part"] == "casualty")
    assert agent["state"] == ("review" if waiting else "done") and agent["findings"]
    refused = page.press(["casualty"], again=True)
    assert refused.status_code == 409
    why = check.HERE if skills else work.NO_SKILLS_WORDS
    assert why in refused.json()["detail"] and agent["unavailable"] == why
    assert _runs(db, file) == [run]


def _labels(page: Page, gap: str | None) -> None:
    """Queue and export first. Triage takes the file label and the same check as its topic."""
    label = "preliminary" if gap else "recalculated"

    def read(path: str) -> Any:
        response = page.client.get("/api/submissions" + path, headers=page.headers)
        assert response.status_code == 200, response.text
        return response.json()

    q = f"?q={page.file.reference}"
    (queue,) = read("/queue" + q + "&tab=all&anyone=true")["results"]["items"]
    assert queue["score_label"] == label
    (export,) = read(q)["items"]
    assert export["score_label"] == label
    overview = read(f"/{page.file.id}/overview")
    assert overview["submission"]["score_label"] == page.label() == label
    assert overview["ai_check"]["gap"] == page.view()["gap"] == gap


@pytest.mark.parametrize("mapping", ["removed", "moved", "same"])
def test_an_approved_guide_changes_which_passages_need_reading(
    db: Session, file: Submission, page: Page, ai: Model, person: Person, mapping: str
) -> None:
    from app.models import SicMapping
    from app.rules.loader import load_rules_file
    from uw_synth.inputs import APPETITE_RULES

    file.insured.sic_code = "3976"
    db.flush()
    assert page.press().status_code == 202
    _labels(page, None)
    before = file.version
    owner = person(RoleKey.CONFIGURATION_OWNER)
    version = load_rules_file(
        db, owner, ConfigKind.APPETITE_RULES, APPETITE_RULES.read_bytes(), APPETITE_RULES.name
    )
    code = db.scalars(
        select(SicMapping).where(SicMapping.version_id == version.id, SicMapping.sic_code == "3976")
    ).one()
    if mapping == "removed":
        db.delete(code)
    elif mapping == "moved":
        book = playbook.current(db, file.organisation_id)
        assert book
        code.industry_type_key = next(
            x.scope.industry_key
            for x in playbook.look_fors(db, book)
            if x.scope.industry_key
            and x.scope.industry_key != code.industry_type_key
            and (not x.scope.line or x.scope.line in file.lines)
        )
    db.flush()
    versions.decide_all(db, owner, version, Decision.CONFIRMED)
    submitted = approval.submit(db, owner, version)
    approval.approve(
        db, person(RoleKey.CONFIGURATION_APPROVER), version, expected_round=submitted.round
    )
    db.flush()
    assert file.version == before
    gap = None if mapping == "same" else "passages"
    assert spotting.gap(db, file) == gap
    _labels(page, gap)
    assert page.view()["gap_words"] == coverage.GAPS.get(gap or "")


def test_the_same_evidence_has_one_label_everywhere(
    db: Session, file: Submission, ai: Model, page: Page, person: Person
) -> None:
    from app.models import Location

    assert page.press().status_code == 202
    _labels(page, None)

    def changed(gap: str | None) -> None:
        file.version += 1
        db.flush()
        _labels(page, gap)

    (run,) = _runs(db, file)
    run.input_digest = "1" * 64
    changed("incomplete")
    run.accepted_at, run.accepted_by = datetime.now(UTC), person(RoleKey.UNDERWRITER).id
    changed(None)
    _new_finding(db, file, person, "On the premises")
    changed("findings")
    found = next(x for x in spotting.findings(db, file) if x.summary == "On the premises")
    found.hidden, found.hidden_reason = True, "Another address"
    changed(None)
    db.add(
        Location(
            organisation_id=file.organisation_id,
            submission_id=file.id,
            number=999,
            street="1 Test Row",
            postal_code="78701",
            city="Austin",
            state="TX",
        )
    )
    changed(None)
    found.hidden, found.hidden_reason = False, None
    changed("findings")


def test_the_second_queue_reader_does_not_wait_for_the_first_after_approval(
    engine: Any, restore_seeded_book: Callable[[], None], ai: Model
) -> None:
    from app.rules.loader import load_rules_file
    from sqlalchemy import text
    from uw_synth.inputs import APPETITE_RULES

    try:
        with Session(engine) as db:
            file = db.scalars(
                select(Submission)
                .join(Loss, Loss.submission_id == Submission.id)
                .where(Loss.description.ilike("%assault%"))
            ).first()
            assert file
            case, org = file.id, file.organisation_id
            file.stage = Stage.IN_REVIEW
            users = list(db.scalars(select(User).where(User.organisation_id == org)))
            owner = next(u for u in users if RoleKey.CONFIGURATION_OWNER in u.role_keys)
            approver = next(u for u in users if RoleKey.CONFIGURATION_APPROVER in u.role_keys)
            db.flush()
            row, _ = check.start(
                db,
                file,
                owner,
                check.Start.model_validate({"parts": ["playbook"], "again": True, "seen": None}),
            )
            check._end(db, row, file, check.LEFT)
            db.commit()
            version = load_rules_file(
                db,
                owner,
                ConfigKind.APPETITE_RULES,
                APPETITE_RULES.read_bytes(),
                APPETITE_RULES.name,
            )
            versions.decide_all(db, owner, version, Decision.CONFIRMED)
            submitted = approval.submit(db, owner, version)
            approval.approve(db, approver, version, expected_round=submitted.round)
            db.commit()
        with Session(engine) as first, Session(engine) as second:
            for reader in (first, second):
                reader.execute(text("SET LOCAL lock_timeout = '500ms'"))
                file = reader.get_one(Submission, case)
                result = coverage.labels(reader, org, [(file, scoring.current_score(reader, file))])
                assert result[case] == "preliminary"
                reader.flush()
            second.commit()
            first.commit()
        with Session(engine) as db:
            latest = coverage.checks_of(db, db.get_one(Submission, case))[0]
            assert latest.seen_appetite_id == coverage.guides(db, org)[1]
    finally:
        restore_seeded_book()
