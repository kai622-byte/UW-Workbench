"""Drive the real Responses client with a local HTTP transport."""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx2
import pytest
from app import llm
from app.agent import checks, foundry, intelligence, settings, tools, work
from app.agent.runner import Ending, Event, ToolAnswer, ToolCall
from app.agent.tools.base import ToolContext
from app.ai_check import check as ai_check
from app.config import get_settings
from app.enums import AgentKind, AgentRunStatus, Evidence, Line, RoleKey, Stage
from app.main import app
from app.models import (
    ActivityEvent,
    AgentDefinition,
    AgentFinding,
    AgentRun,
    Fact,
    Submission,
    User,
)
from app.storage import get_store
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from uw_evals.agent_replay import (
    InlineCheck,
    ReplayRunner,
    Sessions,
    replay_submission,
    skill_files,
)

HOST = "test.openai.azure.com"
URL = f"https://{HOST}/openai/v1/"
DEPLOYMENT = "local-review"


def call(name: str, number: int, **args: Any) -> dict[str, Any]:
    return {
        "type": "function_call",
        "call_id": f"c{number}",
        "name": name,
        "arguments": json.dumps(args),
        "id": f"fc_{number}",
        "status": "completed",
    }


def response(*items: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": "resp_local",
        "status": "completed",
        "output": list(items),
        "usage": {"input_tokens": 1000, "output_tokens": 100, "total_tokens": 1100},
    }


DONE = {
    "type": "message",
    "role": "assistant",
    "status": "completed",
    "content": [{"type": "output_text", "text": "Finished.", "annotations": []}],
}
FIRST = response(
    {"type": "reasoning", "id": "rs_1", "summary": [], "encrypted_content": "opaque"},
    call("list_skills", 1),
    call("get_standing", 2),
)
SECOND = response(call("list_documents", 3), call("start_playbook_reading", 4))


class LocalAzure:
    def __init__(self, *turns: Any):
        self.turns = iter(turns)
        self.sent: list[dict[str, Any]] = []
        self.calls: list[ToolCall] = []
        self.events: list[Event] = []

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.sent.append(json.loads(request.content))
        assert str(request.url) == URL + "responses"
        assert request.headers["authorization"] == "Bearer synthetic"
        turn = next(self.turns)
        if callable(turn):
            turn = turn()
        return turn if isinstance(turn, httpx2.Response) else httpx2.Response(200, json=turn)

    def answer(self, item: ToolCall) -> ToolAnswer:
        self.calls.append(item)
        return ToolAnswer("result " + item.id)

    def run(self, cap: str = "3", seconds: int = 60) -> Ending:
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(httpx2.HTTPTransport, "handle_request", lambda _, req: self.handle(req))
            client = llm.FoundryGptClient("synthetic", URL, DEPLOYMENT, "high")
            runner = foundry.FoundryRunner(client, HOST, "high", Decimal("2"), Decimal("5"))
            definition = runner.definition(AgentKind.PROPERTY)
            return runner.run(
                definition=definition,
                remote=runner.define(definition, None),
                title="private title",
                first_message="Submission X. Your lines: property.",
                cap=Decimal(cap),
                answer=self.answer,
                take=self.events.append,
                deadline=time.monotonic() + seconds,
            )


def test_stateless_tool_round_trip() -> None:
    azure = LocalAzure(FIRST, SECOND, response(DONE))
    assert azure.run() == Ending("finished", cost=Decimal("0.01"))
    first, second, last = azure.sent
    for request in azure.sent:
        assert request["model"] == DEPLOYMENT and request["store"] is False
        assert request["include"] == ["reasoning.encrypted_content"]
        assert "previous_response_id" not in request and "private title" not in str(request)
        assert request["reasoning"] == {"effort": "high"}
        assert "property underwriter" in request["instructions"]
        assert all(t["type"] == "function" and t["strict"] is False for t in request["tools"])
        assert {t["name"] for t in request["tools"]} == {t.name for t in tools.given(False)}
    assert second["input"] == [
        *first["input"],
        *FIRST["output"],
        {"type": "function_call_output", "call_id": "c1", "output": "result c1"},
        {"type": "function_call_output", "call_id": "c2", "output": "result c2"},
    ]
    assert last["input"][-1]["output"] == "result c4"


@pytest.mark.parametrize(
    "bad",
    [
        response(call("get_standing", 1)),
        response(call("decline", 3)),
        response(call("record_web_finding", 3)),
        response(call("get_standing", 3, page=True)),
        response(call("read_page", 3)),
        response(call("get_standing", 3, tenant="other")),
        response(call("get_standing", 3) | {"arguments": "["}),
        response(call("get_standing", 3) | {"arguments": '{"page":1,"page":2}'}),
        response(call("get_standing", 3), call("get_standing", 3)),
        response({"type": "web_search_call"}),
        response(DONE),
        response(DONE) | {"status": "incomplete"},
        response(),
    ],
)
def test_rejects_invalid_turns_before_dispatch(bad: dict[str, Any]) -> None:
    azure = LocalAzure(FIRST, bad)
    ending = azure.run()
    assert ending.status == "failed" and ending.failure
    assert [c.id for c in azure.calls] == ["c1", "c2"]


def test_rejects_refusal_after_work() -> None:
    refused = DONE | {"content": [{"type": "refusal", "refusal": "cannot comply"}]}
    assert LocalAzure(FIRST, SECOND, response(refused)).run().status == "failed"


@pytest.mark.parametrize(
    "bad",
    [
        httpx2.Response(307, headers={"Location": "https://other.example"}),
        httpx2.Response(401, json={"error": {"message": "private data"}}),
        httpx2.Response(429, json={"error": {"message": "private data"}}),
        httpx2.Response(500, json={"error": {"message": "private data"}}),
        SECOND | {"usage": None},
        SECOND | {"usage": {"input_tokens": -1, "output_tokens": 0}},
    ],
)
def test_no_retry_or_partial_bill(bad: Any) -> None:
    azure = LocalAzure(FIRST, bad)
    ending = azure.run()
    assert ending.status == "failed" and ending.cost is None
    assert ending.failure and "private data" not in ending.failure
    assert len(azure.sent) == 2 and len(azure.calls) == 2


def test_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    azure = LocalAzure()
    assert azure.run(seconds=-1).status == "failed"
    assert not azure.sent
    azure = LocalAzure(FIRST, SECOND, response(DONE))
    assert azure.run(cap="0.005") == Ending("stopped_at_cap", cost=Decimal("0.01"))
    assert len(azure.sent) == 2 and len(azure.calls) == 2
    monkeypatch.setattr(foundry, "MAX_TURNS", 1)
    assert LocalAzure(FIRST).run().status == "failed"


@pytest.fixture
def azure(db: Session, monkeypatch: pytest.MonkeyPatch) -> Iterator[LocalAzure]:
    for name, value in {
        "AGENT_RUNNER": "foundry-gpt",
        "MODEL_ROUTE": "foundry-gpt",
        "MODEL_NAME": DEPLOYMENT,
        "FOUNDRY_OPENAI_BASE_URL": URL,
        "FOUNDRY_API_KEY": "synthetic",
        "AGENT_INPUT_USD_PER_MILLION": "2",
        "AGENT_OUTPUT_USD_PER_MILLION": "5",
    }.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    sessions = Sessions(db)
    local = LocalAzure()

    def handle(_: Any, request: httpx2.Request) -> httpx2.Response:
        sessions.closed()
        return local.handle(request)

    monkeypatch.setattr(httpx2.HTTPTransport, "handle_request", handle)
    # This installation has a runner for the two agents alone.
    monkeypatch.setattr(llm, "status", lambda: "not_configured")
    app.dependency_overrides[ai_check.get_scheduler] = lambda: InlineCheck(sessions)
    yield local
    app.dependency_overrides.pop(ai_check.get_scheduler, None)
    get_settings.cache_clear()


@pytest.fixture
def mixed(db: Session, person: Callable[[RoleKey], User]) -> Submission:
    settings.change(db, person(RoleKey.CONFIGURATION_OWNER), web_enabled=False)
    skill_files(db, number=2)
    return replay_submission(db, lines=("property", "commercial_auto"))


def check(number: int, count: int) -> dict[str, Any]:
    return call(
        "record_finding",
        number,
        kind="disagreement",
        sides=[
            {
                "label": "Application",
                "value": 14,
                "document": "D1",
                "page": 1,
                "quote": "Number of power units: 14",
            },
            {
                "label": "Schedule",
                "value": count,
                "document": "D2",
                "page": 1,
                "quote": f"Total vehicles scheduled: {count}",
            },
        ],
        statement="The two documents give different counts.",
    )


def supported(line: str) -> dict[str, Any]:
    finding = check(6, 19)
    finding["arguments"] = json.dumps(json.loads(finding["arguments"]) | {"line": line})
    return finding


REVIEW = [
    response(*FIRST["output"], call("list_documents", 9)),
    response(
        call("read_skill", 3, skill="recording-findings"),
        call("read_page", 4, document="D1", page=1),
        call("read_page", 5, document="D2", page=1),
    ),
    response(check(6, 19), check(7, 45), call("start_playbook_reading", 8)),
    response(DONE),
]


def test_run_action_both_agents(
    azure: LocalAzure,
    mixed: Submission,
    db: Session,
    client: TestClient,
    sign_in: Callable[[str], dict[str, str]],
) -> None:
    azure.turns = iter(REVIEW * 2)
    offered = client.get(f"/api/submissions/{mixed.id}/ai-check", headers=sign_in("priya")).json()
    assert [p["part"] for p in offered["parts"] if p["state"] == "missing"] == list(AgentKind)
    reply = client.post(
        f"/api/submissions/{mixed.id}/ai-check",
        headers=sign_in("priya"),
        json={"parts": [str(kind) for kind in AgentKind], "seen": None},
    )
    assert reply.status_code == 202, reply.text
    runs = list(
        db.scalars(
            select(AgentRun)
            .where(AgentRun.submission_id == mixed.id)
            .order_by(AgentRun.requested_at)
        )
    )
    assert {r.agent for r in runs} == set(AgentKind)
    assert len(azure.sent) == 8
    approved = work.approved_skills(db, mixed.organisation_id)
    assert approved is not None
    for i, run in enumerate(runs):
        assert run.input_digest is None and not run.accepted_at
        assert run.status == AgentRunStatus.FINISHED, run.failure
        assert run.list_cost == Decimal("0.01") and not run.remote_session_id
        definition = db.get_one(AgentDefinition, run.definition_id)
        assert (
            definition.model,
            definition.remote_environment_id,
            definition.definition_version,
        ) == (DEPLOYMENT, HOST, foundry.VERSION)
        first, second, third, last = azure.sent[i * 4 : i * 4 + 4]
        assert f"{run.agent} underwriter" in first["instructions"]
        assert run.skill_version_id == approved.id
        assert json.loads(second["input"][-3]["output"])["skill_files_version"] == approved.number
        assert "Set two sources side by side" in third["input"][-3]["output"]
        assert "Number of power units: 14" in third["input"][-2]["output"]
        assert "not_found" in last["input"][-2]["output"]
        findings = list(db.scalars(select(AgentFinding).where(AgentFinding.run_id == run.id)))
        assert {f.evidence for f in findings} == {Evidence.VERIFIED, Evidence.NOT_FOUND}
        assert run.record_key
        audit = json.loads(get_store().get(run.record_key))
        assert audit["events"][0]["output_usd_per_million"] == "5"
        assert audit["events"][1:] == REVIEW and len(audit["answers"]) == 9
        assert db.scalar(
            select(ActivityEvent).where(
                ActivityEvent.subject_id == run.id, ActivityEvent.action == "agent.run_finished"
            )
        )
    assert not db.scalar(
        select(func.count()).select_from(Fact).where(Fact.submission_id == mixed.id)
    )
    assert mixed.stage == Stage.IN_REVIEW


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("AGENT_RUNNER", "managed"),
        ("MODEL_ROUTE", "foundry-claude"),
        ("MODEL_MODE", "record"),
        ("MODEL_MODE", "replay"),
        ("MODEL_NAME", ""),
        ("FOUNDRY_API_KEY", ""),
        ("FOUNDRY_OPENAI_BASE_URL", "http://test.openai.azure.com/openai/v1"),
        ("FOUNDRY_OPENAI_BASE_URL", URL + "?key=secret"),
        ("FOUNDRY_OPENAI_BASE_URL", "https://test.example/openai/v1"),
        ("AGENT_INPUT_USD_PER_MILLION", "0"),
        ("AGENT_OUTPUT_USD_PER_MILLION", ""),
        ("AGENT_INPUT_USD_PER_MILLION", "NaN"),
        ("AGENT_INPUT_USD_PER_MILLION", "1e12"),
        ("MODEL_EFFORT", "max"),
    ],
)
def test_incompatible_configuration(
    azure: LocalAzure, monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    with pytest.raises(llm.ModelUnavailable) as exc:
        work.get_runner()
    assert "secret" not in str(exc.value) and not azure.sent


def test_no_web(azure: LocalAzure, db: Session, person: Callable[[RoleKey], User]) -> None:
    skill_files(db)
    with pytest.raises(work.Refused, match="web"):
        work.start(db, replay_submission(db), person(RoleKey.UNDERWRITER))
    assert not azure.sent


def test_reuse_failure_and_switch(
    azure: LocalAzure,
    db: Session,
    mixed: Submission,
    person: Callable[[RoleKey], User],
) -> None:
    sessions = Sessions(db)
    user = person(RoleKey.UNDERWRITER)

    def execute(runner: Any) -> AgentRun:
        [run] = work.start(db, mixed, user, [AgentKind.CASUALTY]).runs
        db.commit()
        work.execute(run.id, runner, sessions)
        return run

    confirmed = [
        *REVIEW[:2],
        response(supported("commercial_auto"), call("start_playbook_reading", 8)),
        response(DONE),
    ]
    azure.turns = iter([*confirmed, *REVIEW, FIRST, SECOND | {"usage": None}, response(DONE)])
    accepted = execute(work.get_runner())
    assert not accepted.input_digest and not accepted.accepted_at
    assert db.scalar(
        select(AgentFinding).where(AgentFinding.run_id == accepted.id, AgentFinding.is_current)
    )
    with pytest.raises(work.Refused, match="not available"):
        work.review_result(db, mixed, user, accepted.id, cancel=False)
    finished = execute(work.get_runner())
    assert not finished.input_digest
    assert finished.status == AgentRunStatus.FINISHED, finished.failure
    failed = execute(work.get_runner())
    assert failed.status == AgentRunStatus.FAILED and failed.list_cost is None
    assert failed.definition_id == finished.definition_id
    assert execute(work.get_runner()).status == AgentRunStatus.FAILED
    assert not db.scalar(
        select(AgentFinding).where(AgentFinding.run_id == accepted.id, AgentFinding.is_current)
    )
    assert db.scalar(
        select(AgentFinding).where(AgentFinding.run_id == finished.id, AgentFinding.is_current)
    )
    assert (
        db.scalar(
            select(func.count()).select_from(AgentFinding).where(AgentFinding.run_id == finished.id)
        )
        == 2
    )
    replay = ReplayRunner("main.json")
    switched = execute(replay)
    assert replay.defined[0][1] is None
    assert db.get_one(AgentDefinition, switched.definition_id).remote_environment_id != HOST


@pytest.mark.parametrize(
    "change", ["inactive", "stage", "lines", "ended", "document", "skill", "page"]
)
def test_lost_access_between_turns(
    azure: LocalAzure,
    db: Session,
    mixed: Submission,
    person: Callable[[RoleKey], User],
    change: str,
) -> None:
    user = person(RoleKey.UNDERWRITER)
    [run] = work.start(db, mixed, user, [AgentKind.CASUALTY]).runs
    db.commit()

    def revoke() -> dict[str, Any]:
        if change == "inactive":
            user.is_active = False
        elif change == "document":
            mixed.documents[0].sha256 = "0" * 64
        elif change == "page":
            mixed.documents[0].pages[0].text = "Replacement"
        elif change == "skill":
            skill_files(db, number=9)
        elif change == "stage":
            mixed.stage = Stage.DECLINED
        elif change == "lines":
            mixed.lines = ["property"]
        else:
            run.status = AgentRunStatus.FAILED
            run.failure = "Interrupted"
            run.finished_at = datetime.now(UTC)
        db.commit()
        return FIRST

    azure.turns = iter([revoke, SECOND, response(DONE)])
    work.execute(run.id, work.get_runner(), Sessions(db))
    assert run.status == AgentRunStatus.FAILED and len(azure.sent) == 1
    assert run.record_key and not json.loads(get_store().get(run.record_key))["answers"]


@pytest.mark.parametrize("available", [True, False])
def test_offline_rehearsal_beside_both_agents(
    azure: LocalAzure,
    mixed: Submission,
    db: Session,
    client: TestClient,
    sign_in: Callable[[str], dict[str, str]],
    monkeypatch: pytest.MonkeyPatch,
    available: bool,
    tmp_path: Path,
) -> None:
    # Only the test harness binds a reference. Both product entry points run unchanged.
    package = Path(__file__).parent / "fixtures" / "intelligence-demo.json"
    monkeypatch.setenv("INTELLIGENCE_DEMO_ENABLED", "true")
    monkeypatch.setenv("INTELLIGENCE_DEMO_ORGANISATION_ID", str(mixed.organisation_id))
    monkeypatch.setenv(
        "INTELLIGENCE_DEMO_BUNDLE", str(package if available else tmp_path / "absent")
    )
    monkeypatch.setenv(
        "INTELLIGENCE_DEMO_BUNDLE_SHA256",
        "a037d70162317796cc821cd75c0cf219d858fc681878f49ec819cc1139de4c63",
    )
    get_settings.cache_clear()
    topics = {
        AgentKind.CASUALTY: (Line.COMMERCIAL_AUTO, "fleet"),
        AgentKind.PROPERTY: (Line.PROPERTY, "repairs"),
    }
    library = intelligence.Rehearsal()
    pins: dict[UUID, intelligence.Pin] = {}
    seen: dict[AgentKind, intelligence.Lookup] = {}
    prepare, dispatch = work._prepare, tools.call

    def prepare_run(*args: Any, **kwargs: Any) -> tuple[Any, ...]:
        prepared = prepare(*args, **kwargs)
        state = prepared[0]
        pins[state.id] = library.prepare(work._context(db, state))
        return prepared

    def observe(ctx: ToolContext, name: str, args: dict[str, Any]) -> tools.Answer:
        if name == "list_skills":
            result = intelligence.lookup(ctx, *topics[ctx.agent], pin=pins[ctx.run_id])
            if result.citation:
                ref = result.citation.reference
                side = checks.check_side(
                    ctx.db,
                    ctx.organisation_id,
                    ctx.ledger,
                    {"document": ref.locator, "page": 1, "quote": ref.note},
                )
                assert side.evidence == Evidence.NOT_FOUND
            assert not ctx.ledger.refs and not ctx.ledger.calls and not ctx.ledger.pages
            seen[ctx.agent] = result
        return dispatch(ctx, name, args)

    monkeypatch.setattr(work, "_prepare", prepare_run)
    monkeypatch.setattr(tools, "call", observe)
    azure.turns = iter([FIRST, SECOND, response(DONE)] * 2)
    reply = client.post(
        f"/api/submissions/{mixed.id}/ai-check",
        headers=sign_in("priya"),
        json={"parts": [str(kind) for kind in AgentKind], "seen": None},
    )
    assert reply.status_code == 202
    assert seen.keys() == set(AgentKind) and len(pins) == 2
    assert "lookup_intelligence" not in tools.REGISTRY
    assert len(azure.sent) == 6
    sent = json.dumps(azure.sent)
    for run_id in pins:
        run = db.get_one(AgentRun, run_id)
        assert run.status == AgentRunStatus.FINISHED and run.record_key
        record = get_store().get(run.record_key).decode()
        result = seen[run.agent]
        if available:
            assert result.status == "found" and result.citation
            ref = result.citation.reference
            assert ref.topic == topics[run.agent][1]
            for private in (
                ref.note,
                ref.locator,
                result.citation.release,
                result.citation.release_sha256,
            ):
                assert private not in sent and private not in record
        else:
            assert result.status == "unavailable" and not result.citation


def test_finding_schema_declares_the_scalar_value_types_and_rejects_non_finite_values() -> None:
    invalid = check(3, 19)
    invalid["arguments"] = invalid["arguments"].replace('"value": 14', '"value": NaN')
    azure = LocalAzure(FIRST, response(invalid))
    assert azure.run().status == "failed"
    assert [c.id for c in azure.calls] == ["c1", "c2"]
    schema = next(t["parameters"] for t in azure.sent[0]["tools"] if t["name"] == "record_finding")
    value = schema["properties"]["sides"]["items"]["properties"]["value"]
    assert {item["type"] for item in value["anyOf"]} == {"string", "number", "boolean", "null"}


def test_finding_must_name_a_line_in_this_agents_review(
    azure: LocalAzure,
    db: Session,
    mixed: Submission,
    person: Callable[[RoleKey], User],
) -> None:
    [run] = work.start(db, mixed, person(RoleKey.UNDERWRITER), [AgentKind.PROPERTY]).runs
    db.commit()
    wrong = check(6, 19)
    wrong["arguments"] = json.dumps(json.loads(wrong["arguments"]) | {"line": "commercial_auto"})
    azure.turns = iter(
        [*REVIEW[:2], response(wrong, call("start_playbook_reading", 8)), response(DONE)]
    )
    work.execute(run.id, work.get_runner(), Sessions(db))
    assert run.status == AgentRunStatus.FAILED
    assert not db.scalar(select(AgentFinding).where(AgentFinding.run_id == run.id))
    assert len(azure.sent) == 3


@pytest.mark.parametrize("line", ["property", "commercial_auto"])
def test_workspace_file_review(
    db: Session,
    person: Callable[[RoleKey], User],
    monkeypatch: pytest.MonkeyPatch,
    line: str,
    tmp_path: Path,
) -> None:
    from uuid import uuid4

    import httpx
    from app.databricks import workspace
    from app.databricks.config import Approval, Target
    from app.storage import LocalStore

    approved = Approval(
        name="review",
        endpoint_id="endpoint",
        config_version=1,
        model="gpt-5-2025-08-07",
        azure_host=HOST,
        deployment=DEPLOYMENT,
        effort="high",
        input_rate="2",
        output_rate="5",
    )
    item = replay_submission(db, lines=(line,))
    t = Target(
        organisation=item.organisation_id,
        workspace="123",
        host="https://adb-123.1.azuredatabricks.net",
        app="work",
        origin="https://work-123.1.azure.databricksapps.com",
        database="work",
        endpoint="projects/demo/branches/main/endpoints/primary",
        pg_host="ep-demo.database.azuredatabricks.net",
        volume_id=uuid4(),
        volume="/Volumes/main/demo/originals",
        runtime=uuid4(),
        migrator=uuid4(),
        ai=approved,
    )
    sessions = Sessions(db)
    owner = person(RoleKey.CONFIGURATION_OWNER)
    user = person(RoleKey.UNDERWRITER)
    settings.change(db, owner, web_enabled=False)
    skill_files(db, number=2)
    monkeypatch.setattr(get_settings(), "auth_mode", "databricks")
    store = LocalStore(tmp_path)
    monkeypatch.setattr(work, "get_store", lambda: store)
    requests = []
    turns: list[dict[str, Any]] = []
    configuration = {
        "config_version": 1,
        "served_entities": [
            {
                "external_model": {
                    "name": approved.model,
                    "provider": "openai",
                    "task": "llm/v1/chat",
                    "openai_config": {
                        "openai_api_type": "azure",
                        "openai_api_base": "https://" + HOST,
                        "openai_deployment_name": DEPLOYMENT,
                    },
                }
            }
        ],
    }
    interrupt = False

    def respond(req: httpx.Request) -> httpx.Response:
        sessions.closed()
        if req.url.path == "/oidc/v1/token":
            return httpx.Response(200, json={"access_token": "service", "expires_in": 3600})
        assert req.headers["authorization"] == "Bearer service"
        if req.method == "GET":
            assert req.url.path == "/api/2.0/serving-endpoints/review"
            return httpx.Response(
                200,
                json={
                    "name": "review",
                    "id": "endpoint",
                    "config": configuration,
                    "state": {"ready": "READY", "config_update": "NOT_UPDATING"},
                },
            )
        assert req.url.path == "/ai-gateway/openai/v1/responses"
        requests.append(json.loads(req.content))
        if interrupt:
            user.is_active = False
            db.commit()
        return httpx.Response(200, json={"model": approved.model, **turns.pop(0)})

    ws = workspace.Workspace(t, t.runtime, "fake", httpx.MockTransport(respond))
    monkeypatch.setattr(workspace, "_workspace", ws)

    def run(*responses: dict[str, Any]) -> AgentRun:
        requests.clear()
        turns[:] = responses
        [review] = work.start(db, item, user).runs
        db.commit()
        work.execute(review.id, work.get_runner(), sessions)
        return review

    good = [
        REVIEW[0],
        response(*REVIEW[1]["output"], *comparisons()),
        response(check(6, 19), check(7, 45), call("get_playbook_flags", 8)),
        response(DONE),
    ]
    finished = run(*good)
    assert finished.status == AgentRunStatus.FINISHED, finished.failure
    assert finished.list_cost == Decimal("0.01") and finished.record_key
    assert finished.steps["4"]["title"] == "Read existing playbook flags"
    assert len(requests) == 4 and not turns
    assert requests[1]["input"][1]["encrypted_content"] == "opaque"
    for sent in requests:
        assert sent["store"] is False and sent["model"] == "review"
        assert sent["include"] == ["reasoning.encrypted_content"]
        assert all(tool["type"] == "function" for tool in sent["tools"])
        assert not {"start_playbook_reading", "record_web_finding", "get_earlier_submissions"} & {
            tool["name"] for tool in sent["tools"]
        }
    audit = json.loads(store.get(finished.record_key))
    assert "not_found" in audit["answers"]["c7"]["text"]
    assert "verified" in audit["answers"]["c6"]["text"]
    assert audit["events"][0]["snapshot"] == approved.model
    with pytest.raises(work.Refused, match="verified"):
        work.review_result(db, item, user, finished.id, cancel=False)
    assert not db.scalar(
        select(AgentFinding).where(AgentFinding.run_id == finished.id, AgentFinding.is_current)
    )
    clean = [*good[:2], response(supported(line), call("get_playbook_flags", 8)), response(DONE)]
    clean_run = run(*clean)
    assert not clean_run.accepted_at and clean_run.record_key
    with monkeypatch.context() as patch:
        patch.setattr(store, "get", lambda _: b"altered")
        with pytest.raises(work.Refused, match="verified"):
            work.review_result(db, item, user, clean_run.id, cancel=False)
    work.review_result(db, item, user, clean_run.id, cancel=False)
    assert clean_run.accepted_at and clean_run.accepted_by == user.id
    empty = run(*good[:2], response(call("get_playbook_flags", 8)), response(DONE))
    assert empty.status == AgentRunStatus.FINISHED and empty.record_key
    assert not empty.accepted_at
    assert not db.scalar(select(AgentFinding).where(AgentFinding.run_id == empty.id))
    current = select(AgentFinding).where(
        AgentFinding.run_id == clean_run.id, AgentFinding.is_current
    )
    assert db.scalar(current)
    for omitted in ("get_facts", "get_losses", "get_conflicts"):
        partial = response(
            *REVIEW[1]["output"], *(c for c in comparisons() if c["name"] != omitted)
        )
        refused_run = run(good[0], partial, *clean[2:])
        assert refused_run.status == AgentRunStatus.FAILED and refused_run.record_key
        assert not json.loads(store.get(refused_run.record_key))["events"]
        assert db.scalar(current)
    with pytest.raises(work.Refused):
        work.review_result(db, item, owner, empty.id, cancel=False)
    assert db.scalar(current)

    [stopped] = work.start(db, item, user).runs
    work.review_result(db, item, user, stopped.id, cancel=True)
    requests.clear()
    work.execute(stopped.id, work.get_runner(), sessions)
    assert stopped.status == AgentRunStatus.FAILED and not requests
    incomplete = run(
        good[0],
        response(*good[1]["output"][:2], *comparisons()),
        response(call("get_playbook_flags", 8)),
        response(DONE),
    )
    assert incomplete.status == AgentRunStatus.FAILED and "page" in str(incomplete.failure)
    configuration["config_version"] = 2
    assert run(*good).status == AgentRunStatus.FAILED and not requests
    configuration["config_version"] = 1
    assert run(FIRST | {"usage": None}).list_cost is None and len(requests) == 1
    for broken in (
        SECOND,
        response(call("not_a_tool", 4)),
        response(DONE),
        response(call("read_skill", 3, skill="unapproved")),
    ):
        failed = run(FIRST, broken)
        assert failed.status == AgentRunStatus.FAILED and len(requests) == 2 and failed.record_key
        if broken is SECOND:
            assert "c3" not in json.loads(store.get(failed.record_key))["answers"]
    settings.change(db, owner, run_cap="0.10")
    assert run(*good).status == AgentRunStatus.STOPPED_AT_CAP and not requests
    settings.change(db, owner, run_cap="3.00")
    item.dropped_lines = [{"line": line}]
    with pytest.raises(work.Refused):
        work.start(db, item, user)
    item.dropped_lines = []
    interrupt = True
    assert run(*good).status == AgentRunStatus.FAILED and len(requests) == 1
    user.is_active = True
    interrupt = False
    monkeypatch.setattr(work, "STORE_ATTEMPTS", 1)

    def refused(*args: Any) -> None:
        raise OSError()

    monkeypatch.setattr(store, "put", refused)
    failure = run(*good)
    assert failure.status == AgentRunStatus.FAILED and failure.record_key is None
    assert (
        db.scalar(
            select(func.count()).select_from(AgentFinding).where(AgentFinding.run_id == finished.id)
        )
        == 2
    )
    assert db.scalar(
        select(AgentFinding).where(AgentFinding.run_id == clean_run.id, AgentFinding.is_current)
    )
    work.review_result(db, item, user, empty.id, cancel=False)
    assert empty.accepted_by == user.id and not db.scalar(current)
    with pytest.raises(work.Refused):
        work.review_result(db, item, user, empty.id, cancel=False)
    mixed = replay_submission(db, lines=("property", "commercial_auto"))
    with pytest.raises(work.Refused):
        work.start(db, mixed, user)


def test_delegation_and_daily_reservation(
    azure: LocalAzure,
    db: Session,
    mixed: Submission,
    person: Callable[[RoleKey], User],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app import assurance
    from app.agent import review
    from app.auth import tokens
    from app.installation.base import Refused
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    user = person(RoleKey.UNDERWRITER)
    user.external_subject = "test:actor"
    started = work.start(db, mixed, user)
    first, second = started.runs
    # This fixture starts two ordinary runs to exercise the shared allowance.
    assert not first.input_digest and not second.input_digest
    for run in (first, second):
        run.input_digest = review.generation(db, mixed, run.skill_version_id)
    with pytest.raises(Refused):
        review.reserve(db, user.organisation_id, Decimal("1"))
    work.review_result(db, mixed, user, second.id, cancel=True)
    second.list_cost = None
    db.flush()
    review.reserve(db, user.organisation_id, Decimal("1"))
    with pytest.raises(Refused):
        review.reserve(db, user.organisation_id, review.DAILY - first.run_cap)
    cfg = get_settings()
    monkeypatch.setattr(cfg, "auth_mode", "databricks")
    monkeypatch.setattr(cfg, "installed_org", str(user.organisation_id))
    token, _ = tokens.issue_token(user.id, user.organisation_id)
    delegated = True
    db.info.update(caller_session=token, caller_check=lambda: delegated)
    with pytest.raises(Refused):
        review.bind(db, first, user, "local")
    keys = {owner: Ed25519PrivateKey.generate() for owner in ("custody", "data")}
    monkeypatch.setenv(
        "WORKBENCH_TRUST",
        json.dumps({k: key.public_key().public_bytes_raw().hex() for k, key in keys.items()}),
    )
    proof: dict[str, Any] = {
        "purpose": "uw-workbench-v1",
        "scope": review.scope(first, user, "local"),
        "expires": int(time.time()) + 60,
        "owners": list(keys),
    }
    proof["signatures"] = {k: key.sign(assurance.canonical(proof)).hex() for k, key in keys.items()}
    db.info["review_approval"] = json.dumps(proof)
    with pytest.raises(Refused):
        review.bind(db, first, user, "different")
    review.bind(db, first, user, "local")
    with pytest.raises(Refused, match="already used"):
        review.bind(db, first, user, "local")
    assert review.active(first, user)
    assert review.may_accept(db, first, user)
    delegated = False
    assert not review.active(first, user)
    assert not review.may_accept(db, first, user)
    delegated = True
    db.info["caller_session"] = tokens.issue_token(user.id, user.organisation_id)[0]
    assert not review.may_accept(db, first, user)
    db.info["caller_session"] = token
    review.release(first.id)
    assert not review.active(first, user)
    assert review.may_accept(db, first, user)
    tokens.revoke(token)
    assert not review.may_accept(db, first, user)
    db.delete(first)
    db.flush()
    with pytest.raises(Refused, match="exhausted"):
        review.reserve(db, user.organisation_id, review.DAILY - second.run_cap)
    assert not azure.sent


def comparisons() -> list[dict[str, Any]]:
    from app.agent.tools.reading import TOPICS

    return [
        *(call("get_facts", 100 + i, topic=name) for i, name in enumerate((*TOPICS, "other"))),
        call("get_losses", 111),
        call("get_conflicts", 112),
    ]


@pytest.mark.parametrize("pages", [2, 6])
def test_review_original_reads_are_bounded_by_turns(
    db: Session,
    azure: LocalAzure,
    mixed: Submission,
    person: Callable[[RoleKey], User],
    monkeypatch: pytest.MonkeyPatch,
    pages: int,
) -> None:
    import hashlib

    from app import storage
    from app.agent import review
    from app.models import DocumentPage

    mixed.lines = ["commercial_auto"]
    mixed.originating_email = {"body": "  \n" if pages == 2 else ""}
    user = person(RoleKey.UNDERWRITER)
    mixed.assigned_underwriter_id = user.id
    runner = work.get_runner()
    assert isinstance(runner, foundry.FoundryRunner)
    runner.restricted = True
    monkeypatch.setattr(work, "get_runner", lambda: runner)
    store = storage.get_store()
    monkeypatch.setattr(storage, "get_store", lambda: store)
    reads = []
    original = store.get

    def read(key: str) -> bytes:
        data = original(key)
        reads.append(len(data))
        return data

    monkeypatch.setattr(store, "get", read)
    calls: list[dict[str, Any]] = []
    for index, doc in enumerate(mixed.documents, 1):
        for n in range(2, pages + 1):
            doc.pages.append(
                DocumentPage(
                    organisation_id=mixed.organisation_id, page_number=n, text=f"Supplement {n}"
                )
            )
        doc.page_count = pages
        data = ("\n".join(p.text for p in doc.pages)).encode().ljust(65536)
        doc.sha256 = hashlib.sha256(data).hexdigest()
        doc.size_bytes = len(data)
        store.put(doc.storage_key, data, doc.content_type)
        calls.extend(
            call("read_page", index * 20 + n, document=f"D{index}", page=n)
            for n in range(1, pages + 1)
        )
    db.flush()
    [run] = work.start(db, mixed, user).runs
    db.commit()
    monkeypatch.setattr(get_settings(), "installed_org", str(mixed.organisation_id))
    monkeypatch.setattr(review, "active", lambda *_: True)
    azure.turns = iter(
        [
            REVIEW[0],
            response(call("read_skill", 3, skill="recording-findings"), *calls, *comparisons()),
            response(supported("commercial_auto"), call("get_playbook_flags", 8)),
            response(DONE),
        ]
    )
    work.execute(run.id, runner, Sessions(db))
    assert run.status == AgentRunStatus.FINISHED, run.failure
    assert len(azure.sent) == 4
    print(f"Original reads: pages={pages * 2} turns=4 reads={len(reads)} bytes={sum(reads)}")
    assert len(reads) == 10 and sum(reads) == 655360


@pytest.mark.parametrize("tool", ["get_losses", "get_facts", "get_conflicts"])
def test_comparison_requires_contiguous_successful_pages(tool: str) -> None:
    from app.agent.runner import RunnerError

    ledger = foundry.Comparisons()
    for raw in comparisons():
        name, args = raw["name"], json.loads(raw["arguments"])
        paginated = name == tool and (name != "get_facts" or args["topic"] == "insured")
        call1 = ToolCall("1", name, args)
        page = {**args, "items": [], "page": 1, "pages": 3 if paginated else 1}
        ledger.record(call1, ToolAnswer(json.dumps(page)))
        if paginated:
            missing = ToolCall("2", name, {**args, "page": 2})
            middle = {**page, "page": 2}
            last = ToolCall("3", name, {**args, "page": 3})
            ledger.record(last, ToolAnswer(json.dumps({**page, "page": 3})))
            ledger.record(call1, ToolAnswer(json.dumps(page)))
    assert not ledger.complete()
    for invalid in (
        ToolAnswer("refused", True),
        ToolAnswer("not json"),
        ToolAnswer(json.dumps({**middle, "pages": 2})),
        ToolAnswer(json.dumps({**middle, "page": 1})),
    ):
        with pytest.raises(RunnerError):
            ledger.record(missing, invalid)
    assert not ledger.complete()
    ledger.record(missing, ToolAnswer(json.dumps(middle)))
    assert ledger.complete()


@pytest.mark.parametrize("origin", [None, {}, {"subject": "Missing body"}, {"body": None}])
def test_file_review_refuses_missing_email_before_reservation(
    azure: LocalAzure,
    db: Session,
    mixed: Submission,
    person: Callable[[RoleKey], User],
    monkeypatch: pytest.MonkeyPatch,
    origin: dict[str, Any] | None,
) -> None:
    from app.clearance import engine

    user = person(RoleKey.UNDERWRITER)
    mixed.assigned_underwriter_id = user.id
    mixed.lines = ["commercial_auto"]
    mixed.originating_email = origin
    runner = work.get_runner()
    assert isinstance(runner, foundry.FoundryRunner)
    runner.restricted = True
    monkeypatch.setattr(work, "get_runner", lambda: runner)
    monkeypatch.setattr(get_settings(), "installed_org", str(mixed.organisation_id))
    monkeypatch.setattr(get_settings(), "auth_mode", "gateway")
    monkeypatch.setattr(engine, "missing_minimum", lambda *_: [])
    with pytest.raises(work.Refused, match="original email"):
        work.start(db, mixed, user)
    assert not azure.sent and not db.scalar(
        select(AgentRun).where(AgentRun.submission_id == mixed.id)
    )
