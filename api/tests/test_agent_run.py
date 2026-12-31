"""The underwriter agents' run (depth contract 17).

Every test runs on recordings (`evals/recordings/agent/`, through the replay stand-in) or
with no model. None reaches the platform. The helpers here are used by the other
`test_agent_*` files.
"""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from app.agent import kinds, work
from app.enums import (
    AgentDefinitionStatus,
    AgentKind,
    AgentRunStatus,
    ConfigKind,
    Evidence,
    OutsideSource,
    RoleKey,
    Stage,
    VersionStatus,
)
from app.models import (
    ActivityEvent,
    AgentDefinition,
    AgentFinding,
    AgentRun,
    ConfigVersion,
    OutsideDataResult,
    OutsideFinding,
    Submission,
    User,
)
from app.storage import get_store
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from uw_evals.agent_replay import replay_submission, skill_files


def person(db: Session, role: RoleKey) -> User:
    return next(u for u in db.scalars(select(User)) if role in u.role_keys)


def start(
    client: TestClient,
    sign_in: Callable[[str], dict[str, str]],
    submission: Submission,
    who: str = "priya",
    agent: str | None = None,
) -> Any:
    """Start only the agents of the AI check: what follows them is in `test_ai_check.py`."""
    parts = [agent] if agent else [str(kind) for kind in kinds.agents_for(submission.lines)]
    url, headers = f"/api/submissions/{submission.id}/ai-check", sign_in(who)
    seen = client.get(url, headers=headers).json().get("id")
    return client.post(url, headers=headers, json={"parts": parts, "seen": seen, "again": True})


def runs(db: Session, submission: Submission) -> list[AgentRun]:
    return list(
        db.scalars(
            select(AgentRun)
            .where(AgentRun.submission_id == submission.id)
            .order_by(AgentRun.requested_at)
        )
    )


# -- a whole run ---------------------------------------------------------------------------


def test_a_whole_run_on_the_recording(
    db: Session,
    client: TestClient,
    sign_in: Callable[[str], dict[str, str]],
    agent_replay: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app import llm
    from uw_evals.playbook import PlaybookAnswerKey

    # The playbook reading's own model call is the workbench's: its stand-in answers it.
    monkeypatch.setattr(llm, "get_client", lambda: PlaybookAnswerKey(None))
    skill_files(db)
    submission = replay_submission(db, lines=("commercial_auto",))
    runner = agent_replay("main.json")
    response = start(client, sign_in, submission)
    assert response.status_code == 202, response.text

    [run] = runs(db, submission)
    assert run.status == AgentRunStatus.FINISHED, run.failure
    assert run.list_cost == Decimal("0.14")
    assert run.run_cap == Decimal("3.00")
    assert run.remote_session_id and run.record_key
    assert [run.steps[str(n)]["state"] for n in range(1, 7)] == [
        "done",
        "done",
        "not_available",
        "done",
        "not_available",
        "not_available",
    ]

    # The platform's agent was defined once, and the run names that definition.
    definition = db.get_one(AgentDefinition, run.definition_id)
    assert definition.status == AgentDefinitionStatus.CURRENT
    assert len(runner.defined) == 1

    found = list(
        db.scalars(
            select(AgentFinding)
            .where(AgentFinding.run_id == run.id)
            .order_by(AgentFinding.created_at)
        )
    )
    assert [f.evidence for f in found] == [Evidence.VERIFIED, Evidence.NOT_FOUND, Evidence.VERIFIED]
    assert [side["value"] for side in found[0].sides] == [14, 19]
    assert "not on page 1" in found[1].sides[1]["why"]

    result = db.get_one(OutsideDataResult, run.web_result_id)
    assert result.source == OutsideSource.WEB and not result.synthetic
    [web_finding] = db.scalars(select(OutsideFinding).where(OutsideFinding.result_id == result.id))
    assert web_finding.kind == "web" and web_finding.details["evidence"] == "verified"
    assert web_finding.details["title"] == "Harbor Line Freight LLC - Carrier registry"
    assert result.payload is not None
    assert [a["outcome"] for a in result.payload["answers"]] == ["nothing_found"]
    # The third finding's web side holds the words checked on the page, read from the
    # record, never the model's sentence.
    assert found[2].sides[0]["value"] == web_finding.details["quote"] == "Power units: 19"

    # Three calls at once were answered in one request.
    assert sorted(len(batch) for batch in runner.sent)[-2:] == [3, 4]
    assert run.steps["2"]["counts"] == {"findings": 3, "web": 1, "source_not_found": 1}

    stored = get_store().get(run.record_key)
    assert b"agent.custom_tool_use" in stored and b"Power units: 19" in stored

    actions = set(
        db.scalars(select(ActivityEvent.action).where(ActivityEvent.submission_id == submission.id))
    )
    assert {"agent.run_started", "agent.finding_recorded", "agent.run_finished"} <= actions


# -- A2: who starts what, and the refusals ---------------------------------------------------


def _no_approved_skills(db: Session) -> None:
    for version in db.scalars(
        select(ConfigVersion).where(
            ConfigVersion.kind == ConfigKind.SKILL_FILES,
            ConfigVersion.status == VersionStatus.APPROVED,
        )
    ):
        version.status = VersionStatus.SUPERSEDED
    db.flush()


def test_a_run_is_refused_without_approved_skill_files(
    db: Session, client: TestClient, sign_in: Callable[[str], dict[str, str]], agent_replay: Any
) -> None:
    _no_approved_skills(db)
    agent_replay("main.json")
    submission = replay_submission(db)
    response = start(client, sign_in, submission)
    assert response.status_code == 409
    assert response.json()["detail"] == f"The casualty agent: {work.NO_SKILLS_WORDS}"
    assert runs(db, submission) == []


def test_a_run_is_refused_without_a_model(
    db: Session, client: TestClient, sign_in: Callable[[str], dict[str, str]]
) -> None:
    skill_files(db)
    submission = replay_submission(db)
    response = start(client, sign_in, submission)
    assert response.status_code == 409
    assert response.json()["detail"] == "The casualty agent: not available here"
    assert runs(db, submission) == []


def test_a_second_run_of_a_working_agent_is_refused(
    db: Session, client: TestClient, sign_in: Callable[[str], dict[str, str]], agent_replay: Any
) -> None:
    skill_files(db)
    agent_replay("main.json")
    submission = replay_submission(db, lines=("commercial_auto",))
    db.add(
        AgentRun(
            organisation_id=submission.organisation_id,
            submission_id=submission.id,
            agent=AgentKind.CASUALTY,
            skill_version_id=skill_files(db).id,
            requested_by_user_id=person(db, RoleKey.UNDERWRITER).id,
            run_cap=Decimal("3.00"),
            steps={},
        )
    )
    db.flush()
    response = start(client, sign_in, submission)
    assert response.status_code == 409
    assert "already working" in response.json()["detail"]


def test_a_named_agent_with_no_line_of_its_kind_is_refused(
    db: Session, client: TestClient, sign_in: Callable[[str], dict[str, str]], agent_replay: Any
) -> None:
    skill_files(db)
    agent_replay("main.json")
    submission = replay_submission(db, lines=("commercial_auto",))
    response = start(client, sign_in, submission, agent="property")
    assert response.status_code == 409
    assert response.json()["detail"] == "What this file needs has changed since you opened it"


def test_both_agents_start_each_on_its_own_lines(
    db: Session, client: TestClient, sign_in: Callable[[str], dict[str, str]], agent_replay: Any
) -> None:
    skill_files(db)
    agent_replay("cap.json")
    submission = replay_submission(db, lines=("property", "commercial_auto"))
    response = start(client, sign_in, submission)
    assert response.status_code == 202, response.text
    found = runs(db, submission)
    assert sorted(str(r.agent) for r in found) == ["casualty", "property"]
    assert work.first_message(submission, AgentKind.PROPERTY).endswith(
        "Your lines: property. Begin with list_skills."
    )
    assert "commercial_auto" in work.first_message(submission, AgentKind.CASUALTY)


def test_where_one_agent_works_the_other_starts_and_the_answer_says_why(
    db: Session, client: TestClient, sign_in: Callable[[str], dict[str, str]], agent_replay: Any
) -> None:
    skill_files(db)
    agent_replay("cap.json")
    submission = replay_submission(db, lines=("property", "commercial_auto"))
    db.add(
        AgentRun(
            organisation_id=submission.organisation_id,
            submission_id=submission.id,
            agent=AgentKind.PROPERTY,
            skill_version_id=skill_files(db).id,
            requested_by_user_id=person(db, RoleKey.UNDERWRITER).id,
            run_cap=Decimal("3.00"),
            steps={},
        )
    )
    db.flush()
    response = start(client, sign_in, submission)
    assert response.status_code == 202
    parts = {p["part"]: p for p in response.json()["parts"]}
    assert parts["property"]["state"] == "failed"
    assert parts["property"]["reason"] == "The property agent is already working on this submission"
    assert parts["casualty"]["state"] == "waiting" or parts["casualty"]["state"] == "working"


def test_the_check_is_offered_in_review_alone_and_a_finding_is_hidden_while_triaged_too(
    db: Session, client: TestClient, sign_in: Callable[[str], dict[str, str]]
) -> None:
    for stage, run, hide in (
        (Stage.CLEARED, False, False),
        (Stage.TRIAGED, False, True),
        (Stage.IN_REVIEW, True, True),
        (Stage.READY_FOR_RATING, False, False),
    ):
        submission = replay_submission(db, stage=stage)
        detail = client.get(f"/api/submissions/{submission.id}", headers=sign_in("priya")).json()
        names = {a["name"] for a in detail["allowed_actions"] if a["allowed"]}
        assert (("run_agent" in names), ("hide_agent_finding" in names)) == (run, hide)


# -- A11: the endings ------------------------------------------------------------------------


def test_the_stop_at_a_cap_keeps_what_was_written(
    db: Session, client: TestClient, sign_in: Callable[[str], dict[str, str]], agent_replay: Any
) -> None:
    skill_files(db)
    agent_replay("cap.json")
    submission = replay_submission(db, lines=("commercial_auto",))
    start(client, sign_in, submission)
    [run] = runs(db, submission)
    assert run.status == AgentRunStatus.STOPPED_AT_CAP
    assert run.list_cost == Decimal("0.11")
    assert "cap" in (run.failure or "")
    kept = db.scalars(select(AgentFinding).where(AgentFinding.run_id == run.id)).all()
    assert len(kept) == 1 and kept[0].evidence == Evidence.VERIFIED
    assert run.steps["4"]["state"] == "not_done"
    assert run.steps["2"]["state"] == "not_done"  # it was at step 2 when the cap came
    actions = set(
        db.scalars(select(ActivityEvent.action).where(ActivityEvent.subject_id == run.id))
    )
    assert "agent.run_stopped_at_cap" in actions


def test_an_error_ends_the_run_failed_in_words(
    db: Session, client: TestClient, sign_in: Callable[[str], dict[str, str]], agent_replay: Any
) -> None:
    skill_files(db)
    agent_replay("error.json")
    submission = replay_submission(db, lines=("commercial_auto",))
    start(client, sign_in, submission)
    [run] = runs(db, submission)
    assert run.status == AgentRunStatus.FAILED
    assert run.failure == "The session stopped (retries_exhausted): The model is overloaded"
    assert run.steps["1"]["state"] == "done"
    assert run.steps["2"]["state"] == "not_done"


def test_a_tool_call_is_run_once_though_its_send_is_tried_twice(
    db: Session, client: TestClient, sign_in: Callable[[str], dict[str, str]], agent_replay: Any
) -> None:
    skill_files(db)
    runner = agent_replay("cap.json", send_failures=2)
    submission = replay_submission(db, lines=("commercial_auto",))
    start(client, sign_in, submission)
    assert len(runner.calls_run) == len(set(runner.calls_run))
    [run] = runs(db, submission)
    assert len(db.scalars(select(AgentFinding).where(AgentFinding.run_id == run.id)).all()) == 1


def test_a_run_left_working_is_failed_and_not_resumed(
    db: Session, client: TestClient, sign_in: Callable[[str], dict[str, str]], agent_replay: Any
) -> None:
    skill_files(db)
    runner = agent_replay("main.json")
    submission = replay_submission(db, lines=("commercial_auto",))
    left = AgentRun(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        agent=AgentKind.CASUALTY,
        skill_version_id=skill_files(db).id,
        requested_by_user_id=person(db, RoleKey.UNDERWRITER).id,
        run_cap=Decimal("3.00"),
        steps={},
        requested_at=datetime.now(UTC) - work.REAP_AFTER - timedelta(minutes=1),
    )
    db.add(left)
    db.flush()
    assert start(client, sign_in, submission).status_code == 202
    db.refresh(left)
    assert left.status == AgentRunStatus.FAILED
    assert left.failure == work.LEFT_WORKING
    assert len(runs(db, submission)) == 2  # a new run, not the old one resumed
    assert len(runner.defined) <= 1


# -- A10: the definition at the platform -------------------------------------------------------


def test_a_changed_definition_is_given_to_the_platform_and_an_unchanged_one_is_not(
    db: Session,
    client: TestClient,
    sign_in: Callable[[str], dict[str, str]],
    agent_replay: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.agent import definition

    skill_files(db)
    runner = agent_replay("cap.json")
    first = replay_submission(db, lines=("commercial_auto",))
    start(client, sign_in, first)
    second = replay_submission(db, lines=("commercial_auto",))
    start(client, sign_in, second)
    assert len(runner.defined) == 1  # unchanged: the platform is not asked again
    [one] = runs(db, first)
    [two] = runs(db, second)
    assert one.definition_id == two.definition_id

    monkeypatch.setattr(definition, "DEFINITION_VERSION", "agent-definition-test")
    third = replay_submission(db, lines=("commercial_auto",))
    start(client, sign_in, third)
    assert len(runner.defined) == 2
    assert runner.defined[1][1] is not None  # updated, not made again
    [three] = runs(db, third)
    rows = {
        r.id: r.status
        for r in db.scalars(
            select(AgentDefinition).where(
                AgentDefinition.id.in_([one.definition_id, three.definition_id])
            )
        )
    }
    assert one.definition_id is not None and three.definition_id is not None
    assert rows[one.definition_id] == AgentDefinitionStatus.SUPERSEDED
    assert rows[three.definition_id] == AgentDefinitionStatus.CURRENT


def test_a_failure_to_define_fails_the_run(
    db: Session, client: TestClient, sign_in: Callable[[str], dict[str, str]], agent_replay: Any
) -> None:
    skill_files(db)
    agent_replay("main.json", define_fails="The platform could not be given the agent: refused")
    submission = replay_submission(db, lines=("commercial_auto",))
    start(client, sign_in, submission)
    [run] = runs(db, submission)
    assert run.status == AgentRunStatus.FAILED
    assert run.definition_id is None
    assert "could not be given the agent" in (run.failure or "")


# -- A9: the skill files a run started under ------------------------------------------------


def test_a_version_approved_while_a_run_works_applies_from_the_next_run(
    db: Session, client: TestClient, sign_in: Callable[[str], dict[str, str]], agent_replay: Any
) -> None:
    first_version = skill_files(db)
    agent_replay("cap.json")
    submission = replay_submission(db, lines=("commercial_auto",))
    start(client, sign_in, submission)
    second_version = skill_files(db, number=1)
    start(client, sign_in, submission)
    first, second = runs(db, submission)
    assert first.skill_version_id == first_version.id
    assert second.skill_version_id == second_version.id


# -- A16, A17: current findings, out of date, hidden, feedback ------------------------------------


def test_a_later_finished_run_retires_the_earlier_runs_findings(
    db: Session, client: TestClient, sign_in: Callable[[str], dict[str, str]], agent_replay: Any
) -> None:
    from app.outside import web

    skill_files(db)
    agent_replay("main.json")
    submission = replay_submission(db, lines=("commercial_auto",))
    start(client, sign_in, submission)
    [first] = runs(db, submission)
    agent_replay("cap.json")
    start(client, sign_in, submission)  # stopped at its cap: retires nothing
    first_findings = db.scalars(select(AgentFinding).where(AgentFinding.run_id == first.id)).all()
    assert all(f.is_current for f in first_findings)
    assert first.web_result_id in web.current_result_ids(db, submission.id)
    agent_replay("main.json")
    start(client, sign_in, submission)  # finished: retires both earlier runs'
    db.expire_all()
    assert not any(f.is_current for f in first_findings)
    assert first.web_result_id not in web.current_result_ids(db, submission.id)
    assert len(first_findings) == 3  # kept


def test_a_changed_fact_marks_a_finding_out_of_date(db: Session) -> None:
    from app.agent import findings
    from app.decisions import FactChange
    from app.models import Fact

    submission = replay_submission(db, lines=("commercial_auto",))
    fact = db.scalars(select(Fact).limit(1)).one()
    run = AgentRun(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        agent=AgentKind.CASUALTY,
        skill_version_id=skill_files(db).id,
        requested_by_user_id=person(db, RoleKey.UNDERWRITER).id,
        run_cap=Decimal("3.00"),
        steps={},
    )
    db.add(run)
    db.flush()
    finding = AgentFinding(
        organisation_id=submission.organisation_id,
        run_id=run.id,
        submission_id=submission.id,
        kind="disagreement",
        sides=[
            {"label": "Held", "value": 1, "source": {"kind": "fact", "record_id": str(fact.id)}}
        ],
        statement="x",
        evidence=Evidence.VERIFIED,
    )
    db.add(finding)
    fact.submission_id = submission.id
    db.flush()
    findings.on_facts(
        db,
        submission,
        [FactChange(fact.subject_type, fact.subject_id, fact.field, None, 2, fact.status, True)],
    )
    assert finding.stale_since is not None


def test_a_finding_is_hidden_and_shown_with_a_reason_and_takes_feedback(
    db: Session, client: TestClient, sign_in: Callable[[str], dict[str, str]], agent_replay: Any
) -> None:
    skill_files(db)
    agent_replay("cap.json")
    submission = replay_submission(db, lines=("commercial_auto",))
    start(client, sign_in, submission)
    [run] = runs(db, submission)
    [finding] = db.scalars(select(AgentFinding).where(AgentFinding.run_id == run.id))
    url = f"/api/submissions/{submission.id}/agent/findings/{finding.id}/hide"
    headers = sign_in("priya")
    assert client.post(url, headers=headers, json={"hidden": True, "reason": ""}).status_code == 409
    shown = client.post(url, headers=headers, json={"hidden": True, "reason": "Another entity"})
    assert shown.status_code == 200
    assert shown.json()["agents"][0]["runs"][0]["findings"][0]["hidden_reason"] == "Another entity"
    assert (
        client.post(url, headers=headers, json={"hidden": False, "reason": ""}).status_code == 200
    )
    actions = list(
        db.scalars(select(ActivityEvent.action).where(ActivityEvent.subject_id == finding.id))
    )
    assert "agent.finding_hidden" in actions and "agent.finding_shown" in actions
    given = client.put(
        "/api/feedback",
        headers=headers,
        json={"subject_type": "agent_finding", "subject_id": str(finding.id), "verdict": "down"},
    )
    assert given.status_code == 200, given.text
    view = client.get(f"/api/submissions/{submission.id}/agent", headers=headers).json()
    assert view["agents"][0]["runs"][0]["findings"][0]["my_feedback"] == "down"


def test_a_web_finding_is_hidden_while_triaged_and_no_other_is(
    db: Session, client: TestClient, sign_in: Callable[[str], dict[str, str]], agent_replay: Any
) -> None:
    skill_files(db)
    agent_replay("main.json")
    submission = replay_submission(db, lines=("commercial_auto",))
    start(client, sign_in, submission)
    submission.stage = Stage.TRIAGED  # an agent ran before the review until section 24
    db.flush()
    [run] = runs(db, submission)
    [web_finding] = db.scalars(
        select(OutsideFinding).where(OutsideFinding.result_id == run.web_result_id)
    )
    other_result = OutsideDataResult(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        insured_id=submission.insured_id,
        source=OutsideSource.WORKPLACE_SAFETY,
        connector="workplace-safety-stand-in",
        status="returned",
        payload={},
        synthetic=True,
    )
    db.add(other_result)
    db.flush()
    other = OutsideFinding(
        organisation_id=submission.organisation_id,
        result_id=other_result.id,
        kind="inspection",
        summary="An inspection",
        details={},
    )
    db.add(other)
    db.flush()
    headers = sign_in("priya")
    base = f"/api/submissions/{submission.id}/outside/findings"
    hidden = client.post(
        f"{base}/{web_finding.id}/hide",
        headers=headers,
        json={"hidden": True, "reason": "Not this insured"},
    )
    assert hidden.status_code == 200, hidden.text
    refused = client.post(
        f"{base}/{other.id}/hide", headers=headers, json={"hidden": True, "reason": "x"}
    )
    assert refused.status_code == 409


# -- A19: deleting the email ---------------------------------------------------------------------


@pytest.mark.parametrize("role", ["origin", "follow_up"])
@pytest.mark.parametrize("platform_answers", [True, False])
def test_deleting_the_email_takes_the_runs_and_asks_the_platform(
    db: Session,
    client: TestClient,
    sign_in: Callable[[str], dict[str, str]],
    agent_replay: Any,
    platform_answers: bool,
    role: str,
) -> None:
    """The submission a follow-up added to stays. Its runs may quote the follow-up's
    documents, so they go as they do with a submission the email opened."""
    from app.intake.deletion import delete_email
    from app.models import EmailSubmission, InboundEmail

    skill_files(db)
    runner = agent_replay("main.json", forget_fails=not platform_answers)
    submission = replay_submission(db, lines=("commercial_auto",))
    email = InboundEmail(
        organisation_id=submission.organisation_id,
        source="upload",
        sender="broker@broker.example",
        subject="Harbor Line Freight",
        body="Please quote.",
        received_at=datetime(2026, 11, 1, tzinfo=UTC),
        storage_key=f"{submission.organisation_id}/emails/{uuid.uuid4()}/message.eml",
        size_bytes=10,
        sha256="0" * 64,
        status="processed",
    )
    db.add(email)
    db.flush()
    db.add(
        EmailSubmission(
            organisation_id=submission.organisation_id,
            inbound_email_id=email.id,
            submission_id=submission.id,
            role=role,
        )
    )
    db.flush()
    if role == "follow_up":
        schedule = next(d for d in submission.documents if d.filename == "vehicle-schedule.pdf")
        schedule.inbound_email_id = email.id
        db.flush()
    start(client, sign_in, submission)
    [run] = runs(db, submission)
    key, session_id, result_id, run_id = (
        run.record_key,
        run.remote_session_id,
        run.web_result_id,
        run.id,
    )
    submission_id = submission.id
    assert key is not None and result_id is not None
    recorded = hashlib.sha256(get_store().get(key)).hexdigest()
    proof: dict[str, str | None] = {}
    keys = delete_email(
        db, email, person(db, RoleKey.UNDERWRITER), "sent to us by mistake", proof=proof
    )
    assert runner.forgotten == []  # the platform is asked only once the deletion committed
    db.commit()
    assert key in keys
    from app.intake.erasure import drain, fingerprint

    assert proof[fingerprint(key)] == recorded  # what a recovery checks names the record too
    drain(db, submission.organisation_id)
    assert runner.forgotten == [session_id]
    with pytest.raises(FileNotFoundError):
        get_store().get(key)
    left = db.scalars(select(Submission.id).where(Submission.id == submission_id)).all()
    assert left == ([submission_id] if role == "follow_up" else [])
    assert db.get(AgentRun, run_id) is None
    assert db.get(OutsideDataResult, result_id) is None
    assert not db.scalars(
        select(AgentFinding).where(AgentFinding.submission_id == submission_id)
    ).all()


# -- the steps -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("calls", "working", "finished", "states"),
    [
        ([], True, False, ["not_started", "not_started", "not_started"]),
        ([("get_standing", 1)], True, False, ["working", "not_started", "not_started"]),
        ([("get_standing", 1), ("read_page", 2)], True, False, ["done", "working", "not_started"]),
        (
            [("get_standing", 1), ("read_page", 2), ("get_playbook_flags", 4)],
            False,
            True,
            ["done", "done", "done"],
        ),
        ([("get_standing", 1)], False, True, ["done", "not_done", "not_done"]),
        ([("get_standing", 1), ("read_page", 2)], False, False, ["done", "not_done", "not_done"]),
        ([("list_skills", None)], False, True, ["not_done", "not_done", "not_done"]),
    ],
)
def test_the_steps_follow_the_tools_called(
    calls: list[tuple[str, int | None]], working: bool, finished: bool, states: list[str]
) -> None:
    from app.agent import steps
    from app.agent.ledger import Call

    now = datetime.now(UTC)
    out = steps.steps([Call(n, s, None, now) for n, s in calls], working=working, finished=finished)
    assert [out[k]["state"] for k in ("1", "2", "4")] == states


def test_a_refused_tool_leaves_its_step_not_done() -> None:
    from app.agent import steps
    from app.agent.ledger import Call

    now = datetime.now(UTC)
    out = steps.steps([Call("get_standing", 1, "Not available", now)], working=False, finished=True)
    assert out["1"] == {
        "title": steps.TITLES[1],
        "state": "not_done",
        "reason": "A tool was refused: Not available",
    }


def test_a_refused_search_and_an_unreached_page_are_kept_as_such(
    db: Session, client: TestClient, sign_in: Callable[[str], dict[str, str]], agent_replay: Any
) -> None:
    skill_files(db)
    runner = agent_replay("limited.json")
    submission = replay_submission(db, lines=("commercial_auto",))
    start(client, sign_in, submission)
    [run] = runs(db, submission)
    assert run.status == AgentRunStatus.FINISHED
    result = db.get_one(OutsideDataResult, run.web_result_id)
    assert result.payload is not None
    # "Nothing found" was refused: the only search did not answer. "Not reached" is kept.
    assert [a["outcome"] for a in result.payload["answers"]] == ["not_reached"]
    assert result.payload["answers"][0]["error"] == "url_not_allowed"
    assert result.payload["searches"][0]["error"]
    sent = [e for batch in runner.sent for e in batch]
    assert any("none did" in e["content"][0]["text"] for e in sent)


def _replay_with_pdf(
    monkeypatch: pytest.MonkeyPatch, agent_replay: Any, recording: str, pdf: bytes
) -> Any:
    """`recording` played with its page readings answered by the platform as a PDF."""
    from uw_evals import agent_replay as replay

    played = replay.as_pdf_reading(replay.load(recording), pdf)
    loaded = replay.load
    monkeypatch.setattr(replay, "load", lambda name: played if name == recording else loaded(name))
    return agent_replay(recording)


def test_a_quote_from_a_pdf_the_page_reading_returned_checks(
    db: Session,
    client: TestClient,
    sign_in: Callable[[str], dict[str, str]],
    agent_replay: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from uw_evals.agent_replay import pdf_of

    skill_files(db)
    registry = pdf_of(
        ["Carrier registry (invented, for tests)", "Harbor Line Freight LLC"],
        ["Address: 400 Pier Road, Galveston, TX", "Power units: 19", "Drivers: 22"],
    )
    _replay_with_pdf(monkeypatch, agent_replay, "main.json", registry)
    submission = replay_submission(db, lines=("commercial_auto",))
    start(client, sign_in, submission)
    [run] = runs(db, submission)
    assert run.status == AgentRunStatus.FINISHED, run.failure
    [web_finding] = db.scalars(
        select(OutsideFinding).where(OutsideFinding.result_id == run.web_result_id)
    )
    assert web_finding.details["quote"] == "Power units: 19"
    assert web_finding.details["evidence"] == "verified"
    result = db.get_one(OutsideDataResult, run.web_result_id)
    assert result.payload is not None
    assert [p["read"] for p in result.payload["pages"]] == [True]


def test_a_pdf_with_no_text_that_can_be_read_is_a_page_not_reached(
    db: Session,
    client: TestClient,
    sign_in: Callable[[str], dict[str, str]],
    agent_replay: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.agent.pdf import PDF_UNREAD
    from uw_evals.agent_replay import pdf_of

    skill_files(db)
    _replay_with_pdf(monkeypatch, agent_replay, "limited.json", pdf_of([]))
    submission = replay_submission(db, lines=("commercial_auto",))
    start(client, sign_in, submission)
    [run] = runs(db, submission)
    assert run.status == AgentRunStatus.FINISHED, run.failure
    result = db.get_one(OutsideDataResult, run.web_result_id)
    assert result.payload is not None
    assert [a["outcome"] for a in result.payload["answers"]] == ["not_reached"]
    assert result.payload["answers"][0]["error"] == PDF_UNREAD


def test_the_playbook_reading_reads_the_web_findings_that_count(
    db: Session, client: TestClient, sign_in: Callable[[str], dict[str, str]], agent_replay: Any
) -> None:
    from app.guide import spotting

    skill_files(db)
    agent_replay("main.json")
    submission = replay_submission(db, lines=("commercial_auto",))
    start(client, sign_in, submission)
    [run] = runs(db, submission)
    [verified] = db.scalars(
        select(OutsideFinding).where(OutsideFinding.result_id == run.web_result_id)
    )
    unchecked = OutsideFinding(
        organisation_id=submission.organisation_id,
        result_id=run.web_result_id,
        kind="web",
        summary="A sentence whose words were not on the page.",
        details={"evidence": "not_found", "quote": "Power units: 40"},
    )
    db.add(unchecked)
    db.flush()
    read = {f.id for f in spotting.findings(db, submission)}
    assert verified.id in read and unchecked.id not in read
    # What the reading is given of a web finding is its checked words, not the sentence.
    assert spotting._words_of(verified) == "Power units: 19"
    agent_replay("main.json")
    start(client, sign_in, submission)  # a later finished run: the first run's are retired
    db.expire_all()
    assert verified.id not in {f.id for f in spotting.findings(db, submission)}


@pytest.mark.parametrize("hidden", [True, False])
def test_hiding_twice_or_showing_what_is_shown_is_refused(
    db: Session,
    client: TestClient,
    sign_in: Callable[[str], dict[str, str]],
    agent_replay: Any,
    hidden: bool,
) -> None:
    skill_files(db)
    agent_replay("cap.json")
    submission = replay_submission(db, lines=("commercial_auto",))
    start(client, sign_in, submission)
    [run] = runs(db, submission)
    [finding] = db.scalars(select(AgentFinding).where(AgentFinding.run_id == run.id))
    url = f"/api/submissions/{submission.id}/agent/findings/{finding.id}/hide"
    headers = sign_in("priya")
    if hidden:
        assert (
            client.post(url, headers=headers, json={"hidden": True, "reason": "First"}).status_code
            == 200
        )
    again = client.post(url, headers=headers, json={"hidden": hidden, "reason": "Second"})
    assert again.status_code == 409
    db.refresh(finding)
    assert finding.hidden is hidden
    assert finding.hidden_reason == ("First" if hidden else None)


def test_both_agents_share_the_one_environment(
    db: Session, client: TestClient, sign_in: Callable[[str], dict[str, str]], agent_replay: Any
) -> None:
    skill_files(db)
    runner = agent_replay("cap.json")
    submission = replay_submission(db, lines=("property", "commercial_auto"))
    start(client, sign_in, submission)
    rows = list(
        db.scalars(
            select(AgentDefinition).where(
                AgentDefinition.status == AgentDefinitionStatus.CURRENT,
                AgentDefinition.organisation_id == submission.organisation_id,
            )
        )
    )
    assert {str(r.agent) for r in rows} == {"casualty", "property"}
    assert len({r.remote_environment_id for r in rows}) == 1
    assert runner.defined[1][1] is None  # a new agent, with the environment there is


def test_a_fact_changed_after_the_run_read_it_is_cited_as_read_and_out_of_date(
    db: Session,
) -> None:
    from app.agent import findings
    from app.agent.ledger import Ledger
    from app.models import Fact

    submission = replay_submission(db, lines=("commercial_auto",))
    fact = db.scalars(select(Fact).where(Fact.value.is_not(None)).limit(1)).one()
    run = AgentRun(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        agent=AgentKind.CASUALTY,
        skill_version_id=skill_files(db).id,
        requested_by_user_id=person(db, RoleKey.UNDERWRITER).id,
        run_cap=Decimal("3.00"),
        steps={},
    )
    db.add(run)
    db.flush()
    ledger = Ledger()
    ref = ledger.issue("fact", str(fact.id), "A fact", record_id=fact.id, value="as it was read")
    finding, sides = findings.record(
        db,
        run,
        ledger,
        {
            "kind": "other",
            "sides": [{"label": "Held", "reference": ref}, {"label": "Other", "reference": ref}],
            "statement": "x",
        },
        "claude-opus-5-5",
    )
    assert sides[0].value == "as it was read"
    assert sides[0].source["changed_since_read"] is True
    assert finding.stale_since is not None


def test_a_renewal_value_that_changes_on_the_earlier_submission_marks_the_finding(
    db: Session,
) -> None:
    from app.agent import findings
    from app.decisions import FactChange

    submission = replay_submission(db, lines=("commercial_auto",))
    earlier = replay_submission(db, lines=("commercial_auto",))
    run = AgentRun(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        agent=AgentKind.CASUALTY,
        skill_version_id=skill_files(db).id,
        requested_by_user_id=person(db, RoleKey.UNDERWRITER).id,
        run_cap=Decimal("3.00"),
        steps={},
    )
    db.add(run)
    db.flush()
    side = {
        "label": "Earlier",
        "value": 10,
        "source": {
            "kind": "earlier",
            "field": "submission.revenue",
            "earlier_submission_id": str(earlier.id),
        },
    }
    finding = AgentFinding(
        organisation_id=submission.organisation_id,
        run_id=run.id,
        submission_id=submission.id,
        kind="term_change",
        sides=[side, side],
        statement="x",
        evidence=Evidence.VERIFIED,
    )
    db.add(finding)
    db.flush()
    findings.on_facts(
        db,
        earlier,
        [FactChange("submission", earlier.id, "revenue", 10, 12, "confirmed", True)],
    )
    assert finding.stale_since is not None


def test_reading_the_topic_fails_a_run_left_working(
    db: Session, client: TestClient, sign_in: Callable[[str], dict[str, str]]
) -> None:
    submission = replay_submission(db, lines=("commercial_auto",))
    left = AgentRun(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        agent=AgentKind.CASUALTY,
        skill_version_id=skill_files(db).id,
        requested_by_user_id=person(db, RoleKey.UNDERWRITER).id,
        run_cap=Decimal("3.00"),
        steps={},
        requested_at=datetime.now(UTC) - work.REAP_AFTER - timedelta(minutes=2),
    )
    db.add(left)
    db.flush()
    before = submission.version
    view = client.get(f"/api/submissions/{submission.id}/agent", headers=sign_in("priya"))
    assert view.status_code == 200
    assert view.json()["agents"][0]["runs"][0]["status"] == "failed"
    assert submission.version == before


def test_a_record_storage_cannot_keep_is_said_on_the_run(
    db: Session,
    client: TestClient,
    sign_in: Callable[[str], dict[str, str]],
    agent_replay: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Broken:
        def put(self, *_: Any) -> None:
            raise OSError("storage is down")

    monkeypatch.setattr(work, "get_store", lambda: Broken())
    monkeypatch.setattr("app.agent.work.time.sleep", lambda _: None)
    skill_files(db)
    agent_replay("cap.json")
    submission = replay_submission(db, lines=("commercial_auto",))
    start(client, sign_in, submission)
    [run] = runs(db, submission)
    assert run.status == AgentRunStatus.STOPPED_AT_CAP
    assert run.record_key is None
    assert run.failure == "The run reached its cap. Its record of events could not be stored."


def test_a_run_on_a_casualty_case_checks_its_public_record(
    db: Session, client: TestClient, sign_in: Callable[[str], dict[str, str]], agent_replay: Any
) -> None:
    """Case SUB-2026-09102: the stand-in plays the case's invented public record as what
    the search returned (amendment point 8); the web finding and the finding set against
    the broker's email are checked on that material."""
    from uw_synth.cases import load_agent_cases

    cases = load_agent_cases()
    case = next(s for s in cases.submissions if s.reference == "SUB-2026-09102")
    legal_name = next(i for i in cases.insureds if i.id == case.insured_id).legal_name
    skill_files(db)
    agent_replay("case.json")
    submission = replay_submission(db, lines=("general_liability", "commercial_auto"))
    submission.originating_email = case.email.model_dump(mode="json")
    submission.insured.legal_name = legal_name
    for document in list(submission.documents):
        document.submission_id = None  # the case run reads the broker's email alone (D1)
    db.flush()
    db.expire(submission)
    start(client, sign_in, submission)
    [run] = runs(db, submission)
    assert run.status == AgentRunStatus.FINISHED, run.failure
    [web_finding] = db.scalars(
        select(OutsideFinding).where(OutsideFinding.result_id == run.web_result_id)
    )
    assert web_finding.details["evidence"] == "verified"
    assert web_finding.matched_name == legal_name and web_finding.matched_is_insured
    [finding] = db.scalars(select(AgentFinding).where(AgentFinding.run_id == run.id))
    assert finding.kind == "outside_discrepancy" and finding.evidence == Evidence.VERIFIED
    assert [side["value"] for side in finding.sides] == ["Power units: 84. Drivers: 97.", 71]
    assert finding.sides[1]["source"]["email"] is True


# -- a run that may write no more (second review) ------------------------------------------


def _at_first_event(runner: Any, then: Callable[[], None]) -> None:
    """Calls `then` once, at the first point the run awaits the platform after it starts
    (before the session is opened)."""
    done: list[bool] = []

    def hook() -> None:
        if runner.caps and not done:
            done.append(True)
            then()

    runner.on_platform = hook


def test_a_session_opened_as_the_email_is_deleted_is_deleted_too(
    db: Session, client: TestClient, sign_in: Callable[[str], dict[str, str]], agent_replay: Any
) -> None:
    """A19: the run's row went with its submission before the session id was written to
    it; the run itself asks the platform to delete the session."""
    from sqlalchemy import delete
    from uw_evals.agent_replay import load

    skill_files(db)
    runner = agent_replay("main.json")
    submission = replay_submission(db, lines=("commercial_auto",))
    submission_id = submission.id

    # What the deletion's cascade does to the run, committed as the deletion is, at the
    # moment the session is opened.
    def deleted() -> None:
        db.execute(delete(AgentRun).where(AgentRun.submission_id == submission_id))
        db.commit()

    _at_first_event(runner, deleted)
    start(client, sign_in, submission)
    assert db.scalars(select(AgentRun).where(AgentRun.submission_id == submission_id)).all() == []
    assert runner.forgotten == [load("main.json")["platform"]["session_id"]]
    assert runner.calls_run == []  # no tool ran for a submission that is gone


def test_a_run_failed_while_it_worked_writes_nothing_more(
    db: Session, client: TestClient, sign_in: Callable[[str], dict[str, str]], agent_replay: Any
) -> None:
    """The reaper failed it: its later tool calls are refused and the reaper's words stay.
    (The live runner then interrupts the session; the replay stand-in has none to.)"""
    skill_files(db)
    runner = agent_replay("main.json")
    submission = replay_submission(db, lines=("commercial_auto",))

    def reaped() -> None:
        [run] = runs(db, submission)
        run.status = AgentRunStatus.FAILED
        run.failure = work.LEFT_WORKING
        run.finished_at = datetime.now(UTC)
        db.flush()

    _at_first_event(runner, reaped)
    start(client, sign_in, submission)
    [run] = runs(db, submission)
    assert run.status == AgentRunStatus.FAILED and run.failure == work.LEFT_WORKING
    assert not db.scalars(select(AgentFinding).where(AgentFinding.run_id == run.id)).all()
    assert run.record_key  # what it had is kept all the same
    assert runner.forgotten == []  # its row is there: the session is the email's to delete


def test_a_run_whose_submission_left_review_while_it_worked_writes_nothing_more(
    db: Session, client: TestClient, sign_in: Callable[[str], dict[str, str]], agent_replay: Any
) -> None:
    skill_files(db)
    runner = agent_replay("main.json")
    submission = replay_submission(db, lines=("commercial_auto",))

    def declined() -> None:
        submission.stage = Stage.DECLINED
        db.flush()

    _at_first_event(runner, declined)
    start(client, sign_in, submission)
    [run] = runs(db, submission)
    assert run.status == AgentRunStatus.FAILED
    assert run.failure == work.LEFT_STAGES
    assert not db.scalars(select(AgentFinding).where(AgentFinding.run_id == run.id)).all()


def test_a_deletion_finds_a_runs_record_by_its_fixed_key(db: Session) -> None:
    """A run whose record was stored but whose key was never committed (its close failed,
    or the deletion overlapped it) is found by the key its run fixes."""
    from app.agent import forgetting

    submission = replay_submission(db, lines=("commercial_auto",))
    run = AgentRun(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        agent=AgentKind.CASUALTY,
        skill_version_id=skill_files(db).id,
        requested_by_user_id=person(db, RoleKey.UNDERWRITER).id,
        status=AgentRunStatus.FAILED,
        failure=work.CLOSE_FAILED,
        finished_at=datetime.now(UTC),
        run_cap=Decimal("3.00"),
        steps={},
        requested_at=datetime.now(UTC),
    )
    db.add(run)
    db.flush()
    assert run.record_key is None
    keys = forgetting.forget(db, submission.organisation_id, [submission.id])
    assert keys == [work.record_key_for(submission.organisation_id, run.id)]


def test_an_agent_reads_nothing_for_the_playbook_itself(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A reading is a model call outside the run's cap: the AI check makes it, once."""
    import json

    from app.agent import tools
    from app.agent.ledger import Ledger
    from app.agent.tools.base import ToolContext
    from app.guide import playbook, spotting

    submission = replay_submission(db, lines=("commercial_auto",))
    if playbook.current(db, submission.organisation_id) is None:
        pytest.skip("the seed holds no approved playbook")
    underwriter = person(db, RoleKey.UNDERWRITER)
    run = AgentRun(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        agent=AgentKind.CASUALTY,
        skill_version_id=skill_files(db).id,
        requested_by_user_id=underwriter.id,
        status=AgentRunStatus.WORKING,
        run_cap=Decimal("3.00"),
        steps={},
        requested_at=datetime.now(UTC),
    )
    db.add(run)
    db.flush()
    ledger = Ledger()
    ctx = ToolContext(
        db=db,
        run_id=run.id,
        organisation_id=run.organisation_id,
        submission_id=submission.id,
        user_id=underwriter.id,
        agent=run.agent,
        skill_version_id=run.skill_version_id,
        web_enabled=True,
        ledger=ledger,
        model="claude-opus-5-5",
    )

    def no_reading(*_: Any, **__: Any) -> None:
        raise AssertionError("an agent started a reading")

    monkeypatch.setattr(spotting, "read", no_reading)
    answer = tools.call(ctx, "start_playbook_reading", {})
    assert not answer.is_error, answer.text
    assert json.loads(answer.text)["reading"] == (
        "not started: the workbench reads the file once every agent has finished"
    )


# -- the owner's rulings of 24 November 2026 ------------------------------------------------


def _flag_on(db: Session, submission: Submission, finding: OutsideFinding) -> Any:
    """A current playbook flag that rests on `finding`, as a reading would store it."""
    from app.guide import playbook
    from app.models import GuidePassage, SpottedFlag

    version = playbook.current(db, submission.organisation_id)
    if version is None:
        pytest.skip("the seed holds no approved playbook")
    passage = db.scalars(select(GuidePassage).where(GuidePassage.version_id == version.id)).first()
    assert passage is not None
    flag = SpottedFlag(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        version_id=version.id,
        passage_id=passage.id,
        outside_finding_id=finding.id,
        quote="Power units: 19",
        evidence=Evidence.VERIFIED,
        statement="Something the playbook says to look for",
        model="stand-in",
        prompt_version="playbook-spot-1",
        is_current=True,
    )
    db.add(flag)
    db.flush()
    return flag


def _no_model(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """Any model call fails the test; the rescores are counted."""
    from app import llm
    from app.guide import spotting

    def no_call(*_: Any, **__: Any) -> None:
        raise AssertionError("a flag was reconciled with a model call")

    monkeypatch.setattr(llm, "get_client", no_call)
    rescored: list[int] = []
    monkeypatch.setattr(spotting, "rescore", lambda *_a, **_k: rescored.append(1))
    return rescored


def test_hiding_a_web_finding_retires_its_flag_and_scores_again_by_code(
    db: Session,
    client: TestClient,
    sign_in: Callable[[str], dict[str, str]],
    agent_replay: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.guide import spotting

    skill_files(db)
    agent_replay("main.json")
    submission = replay_submission(db, lines=("commercial_auto",))
    start(client, sign_in, submission)
    [run] = runs(db, submission)
    [web_finding] = db.scalars(
        select(OutsideFinding).where(OutsideFinding.result_id == run.web_result_id)
    )
    flag = _flag_on(db, submission, web_finding)
    rescored = _no_model(monkeypatch)
    hidden = client.post(
        f"/api/submissions/{submission.id}/outside/findings/{web_finding.id}/hide",
        headers=sign_in("priya"),
        json={"hidden": True, "reason": "Not this insured"},
    )
    assert hidden.status_code == 200, hidden.text
    db.refresh(flag)
    assert flag.is_current is False
    assert rescored == [1]
    retired = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.action == spotting.RETIRED, ActivityEvent.subject_id == flag.id
        )
    ).one()
    assert retired.details["reason"] == spotting.SOURCE_GONE


def test_a_later_finished_run_retires_the_flags_on_the_earlier_runs_web_findings(
    db: Session,
    client: TestClient,
    sign_in: Callable[[str], dict[str, str]],
    agent_replay: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    skill_files(db)
    agent_replay("main.json")
    submission = replay_submission(db, lines=("commercial_auto",))
    start(client, sign_in, submission)
    [first] = runs(db, submission)
    [web_finding] = db.scalars(
        select(OutsideFinding).where(OutsideFinding.result_id == first.web_result_id)
    )
    flag = _flag_on(db, submission, web_finding)
    rescored = _no_model(monkeypatch)
    agent_replay("main.json")
    start(client, sign_in, submission)
    second = runs(db, submission)[-1]
    assert second.status == AgentRunStatus.FINISHED, second.failure
    db.refresh(flag)
    assert flag.is_current is False
    assert rescored  # scored again, by code


def test_a_run_past_its_ten_minutes_is_left_working_by_the_reaper(db: Session) -> None:
    """A platform call begun before the ten minutes may run three more: the reaper waits
    five minutes past the limit (amendment points 12 and 18)."""
    submission = replay_submission(db, lines=("commercial_auto",))
    inside = AgentRun(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        agent=AgentKind.CASUALTY,
        skill_version_id=skill_files(db).id,
        requested_by_user_id=person(db, RoleKey.UNDERWRITER).id,
        run_cap=Decimal("3.00"),
        steps={},
        requested_at=datetime.now(UTC) - timedelta(minutes=13),
    )
    db.add(inside)
    db.flush()
    assert timedelta(minutes=10) == work.RUN_LIMIT
    assert work.RUN_LIMIT + timedelta(minutes=5) == work.REAP_AFTER
    assert work.reap(db, submission.organisation_id) == 0
    assert inside.status == AgentRunStatus.WORKING
