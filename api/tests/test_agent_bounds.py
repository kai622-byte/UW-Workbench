"""The bounds of the underwriter agents (depth contract 17, A4 to A6, A12, A13, A18), by
the names the work order gives them. Every test runs on recordings or with no model."""

from __future__ import annotations

import ast
import json
import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from app import llm
from app.agent import kinds, steps, tools, work
from app.agent.definition import BUILT_IN, definition_for, platform_tools
from app.agent.ledger import Call, Ledger
from app.agent.managed import ManagedRunner
from app.agent.tools.base import ToolContext
from app.enums import (
    AgentKind,
    AgentRunStatus,
    FactSource,
    FactStatus,
    Line,
    LinkRelation,
    OutcomeKind,
    OutcomeSource,
    OutsideSource,
    OutsideStatus,
    RoleKey,
    UnderlyingLine,
)
from app.guide import spotting
from app.models import (
    AgentRun,
    Base,
    Fact,
    Loss,
    LossPeriod,
    Organisation,
    Outcome,
    OutcomeLinePremium,
    OutsideDataResult,
    OutsideFinding,
    Role,
    Score,
    Submission,
    SubmissionLink,
    UnderlyingPolicy,
    User,
    UserRole,
)
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from uw_evals.agent_replay import replay_submission, skill_files


def person(db: Session, role: RoleKey) -> User:
    return next(u for u in db.scalars(select(User)) if role in u.role_keys)


def start(
    client: TestClient, sign_in: Callable[[str], dict[str, str]], submission: Submission
) -> Any:
    parts = [str(kind) for kind in kinds.agents_for(submission.lines)]
    url, headers = f"/api/submissions/{submission.id}/ai-check", sign_in("priya")
    seen = client.get(url, headers=headers).json()["id"]
    return client.post(url, headers=headers, json={"parts": parts, "seen": seen, "again": True})


API = Path(__file__).resolve().parents[1] / "app"

SECTION_17 = {
    "list_skills",
    "read_skill",
    "get_standing",
    "list_documents",
    "read_page",
    "get_facts",
    "get_losses",
    "get_conflicts",
    "get_earlier_submissions",
    "get_outside_findings",
    "get_playbook_flags",
    "record_finding",
    "record_web_finding",
    "start_playbook_reading",
}
READING = (
    "list_skills",
    "get_standing",
    "list_documents",
    "get_facts",
    "get_losses",
    "get_conflicts",
    "get_earlier_submissions",
    "get_outside_findings",
    "get_playbook_flags",
)


def run_row(
    db: Session, submission: Submission, user: User, agent: AgentKind = AgentKind.CASUALTY
) -> AgentRun:
    run = AgentRun(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        agent=agent,
        skill_version_id=skill_files(db).id,
        requested_by_user_id=user.id,
        status=AgentRunStatus.WORKING,
        run_cap=Decimal("3.00"),
        steps={},
    )
    db.add(run)
    db.flush()
    return run


def context(
    db: Session,
    run: AgentRun,
    user: User | None = None,
    *,
    organisation_id: uuid.UUID | None = None,
    ledger: Ledger | None = None,
    web: bool = True,
) -> ToolContext:
    return ToolContext(
        db=db,
        run_id=run.id,
        organisation_id=organisation_id or run.organisation_id,
        submission_id=run.submission_id,
        user_id=(user.id if user else run.requested_by_user_id),
        agent=run.agent,
        skill_version_id=run.skill_version_id,
        web_enabled=web,
        ledger=ledger or Ledger(),
        model="claude-opus-5-5",
    )


def every_page(ctx: ToolContext, name: str, args: dict[str, Any] | None = None) -> list[str]:
    """Every page a reading tool gives, as text."""
    answers = []
    page = 1
    while True:
        answer = tools.call(
            ctx, name, {**(args or {}), "page": page} if name != "list_skills" else {}
        )
        answers.append(answer.text)
        if answer.is_error or name == "list_skills":
            return answers
        pages = json.loads(answer.text).get("pages", 1)
        if page >= pages:
            return answers
        page += 1


def test_the_tool_list_is_section_17s() -> None:
    assert set(tools.REGISTRY) == SECTION_17
    assert {t.name for t in tools.given(True)} == SECTION_17
    assert {t.name for t in tools.given(False)} == SECTION_17 - {"record_web_finding"}


class Platform:
    """Answers the platform's calls the definition needs, and keeps what it was sent."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def create_agent(self, **sent: Any) -> dict[str, Any]:
        self.calls.append(("create_agent", sent))
        return {"id": "agent_test", "version": 1}

    def update_agent(self, agent_id: str, **sent: Any) -> dict[str, Any]:
        self.calls.append(("update_agent", sent))
        return {"id": agent_id, "version": 2}

    def create_environment(self, **sent: Any) -> dict[str, Any]:
        self.calls.append(("create_environment", sent))
        return {"id": "env_test"}


@pytest.mark.parametrize("web", [True, False])
def test_the_platform_agent_has_no_file_tool_and_no_skill(web: bool) -> None:
    definition = definition_for(AgentKind.CASUALTY, web)
    platform = Platform()
    remote = ManagedRunner(platform).define(definition, None)  # type: ignore[arg-type]
    assert remote.agent_id == "agent_test"
    (_, sent), (_, environment) = platform.calls
    assert "skills" not in sent
    assert sent["model"] == "claude-opus-5-5" and sent["effort"] == "high"
    toolset, *custom = sent["tools"]
    assert toolset["type"] == "agent_toolset_20260401"
    assert toolset["default_config"] == {"enabled": False}
    enabled = {c["name"]: c["enabled"] for c in toolset["configs"]}
    assert set(enabled) == set(BUILT_IN)
    assert {name for name, on in enabled.items() if on} == (
        {"web_search", "web_fetch"} if web else set()
    )
    assert {c["name"] for c in custom} == {t.name for t in tools.given(web)}
    assert all(c["type"] == "custom" for c in custom)
    assert environment["name"]
    # An update says there is no skill at the platform, in so many words.
    ManagedRunner(platform).define(definition, remote)  # type: ignore[arg-type]
    assert "skills" not in platform.calls[-1][1] or platform.calls[-1][1]["skills"] == []


def _rows(db: Session, only: set[str] | None = None) -> dict[str, list[str]]:
    """Every table's rows as text, but the columns that only say when."""
    seen = {}
    for table in Base.metadata.sorted_tables:
        if only is not None and table.name not in only:
            continue
        columns = [c.name for c in table.columns if c.name not in ("updated_at", "version")]
        quoted = ", ".join(f'"{c}"' for c in columns)
        rows = db.execute(text(f'SELECT {quoted} FROM "{table.name}"')).all()
        seen[table.name] = sorted(repr(tuple(r)) for r in rows)
    return seen


# What a run may write: its own records, the web's, the log and the events it makes.
OWN = {
    # The check a run is part of. The reading and the summary that follow the agents are the
    # check's, not asked for here.
    "ai_check",
    "agent_run",
    "agent_definition",
    "agent_finding",
    "outside_data_result",
    "outside_finding",
    "activity_event",
    "event",
}


def work_answers(run: AgentRun) -> list[dict[str, Any]]:
    """What each tool answered in the run, from its stored record."""
    from app.storage import get_store

    assert run.record_key
    return list(json.loads(get_store().get(run.record_key))["answers"].values())


def test_a_run_changes_nothing_but_its_own_records(
    db: Session,
    client: TestClient,
    sign_in: Callable[[str], dict[str, str]],
    agent_replay: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from uw_evals.playbook import PlaybookAnswerKey

    monkeypatch.setattr(llm, "get_client", lambda: PlaybookAnswerKey(None))
    skill_files(db)
    submission = replay_submission(db, lines=("commercial_auto",))
    runner = agent_replay("main.json")
    before = _rows(db)
    assert start(client, sign_in, submission).status_code == 202
    db.expire_all()
    after = _rows(db)
    run = db.scalars(select(AgentRun).where(AgentRun.submission_id == submission.id)).one()
    called = {c["name"] for c in work_answers(run)}
    assert called == SECTION_17, f"not called: {sorted(SECTION_17 - called)}"
    assert len(runner.calls_run) == len(set(runner.calls_run))
    changed = {name for name in before if before[name] != after[name]}
    assert changed <= OWN, f"a run changed {sorted(changed - OWN)}"
    assert {"agent_run", "agent_finding"} <= changed


FORBIDDEN_MODULES = (
    "app.handoff",
    "app.risk.drafts",
    "app.followups",
    "app.tick",
    "app.approval",
    "app.workflow.moves",
    "app.triage.actions",
    "app.rows",
)
FORBIDDEN_NAMES = (
    "confirm",
    "override",
    "enter",
    "correct",
    "decline",
    "withdraw",
    "hand_off",
    "send",
    "copy",
)


def _imports(path: Path) -> list[tuple[str, list[str]]]:
    found = []
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.ImportFrom) and node.module:
            found.append((node.module, [a.name for a in node.names]))
        elif isinstance(node, ast.Import):
            found += [(a.name, []) for a in node.names]
    return found


AGENT_CODE = [*sorted((API / "agent").rglob("*.py")), API / "outside" / "web.py"]


def test_app_agent_imports_no_deciding_or_sending_code() -> None:
    for path in AGENT_CODE:
        for module, names in _imports(path):
            assert not module.startswith(FORBIDDEN_MODULES), f"{path.name} imports {module}"
            for name in names:
                assert not name.lower().startswith(FORBIDDEN_NAMES), f"{path.name} imports {name}"


def _outcomes(
    db: Session, submission: Submission, figures: list[Decimal], user: User
) -> list[uuid.UUID]:
    ids = []
    for kind, figure in zip(
        (OutcomeKind.INDICATED, OutcomeKind.QUOTED, OutcomeKind.BOUND), figures, strict=False
    ):
        outcome = Outcome(
            organisation_id=submission.organisation_id,
            submission_id=submission.id,
            kind=kind,
            occurred_on=date(2026, 11, 10),
            premium=figure,
            source=OutcomeSource.PERSON,
            recorded_by_user_id=user.id,
        )
        db.add(outcome)
        db.flush()
        db.add(
            OutcomeLinePremium(
                organisation_id=submission.organisation_id,
                outcome_id=outcome.id,
                line=Line.COMMERCIAL_AUTO,
                premium=figure - 1,
                source=OutcomeSource.PERSON,
                recorded_by_user_id=user.id,
            )
        )
        ids.append(outcome.id)
    db.flush()
    return ids


def test_no_tool_returns_a_recorded_outcome(db: Session) -> None:
    underwriter = person(db, RoleKey.UNDERWRITER)
    submission = replay_submission(db, lines=("commercial_auto",))
    earlier = replay_submission(db, lines=("commercial_auto",))
    earlier.insured_id = submission.insured_id
    db.add(
        SubmissionLink(
            organisation_id=submission.organisation_id,
            submission_id=submission.id,
            earlier_submission_id=earlier.id,
            relation=LinkRelation.SAME_INSURED,
        )
    )
    figures = [Decimal("987654.31"), Decimal("876543.29"), Decimal("765432.17")]
    ids = _outcomes(db, submission, figures, underwriter) + _outcomes(
        db, earlier, [Decimal("654321.83")], underwriter
    )
    run = run_row(db, submission, underwriter)
    ctx = context(db, run)
    answers = []
    for name in READING:
        if name == "get_facts":
            for topic in tools.reading.TOPICS:
                answers += every_page(ctx, name, {"topic": topic})
        else:
            answers += every_page(ctx, name)
    answers += every_page(ctx, "read_page", {"document": "D1"})
    said = "\n".join(answers)
    for figure in [*figures, Decimal("654321.83")]:
        for shown in (str(figure), str(figure - 1), f"{figure:,}"):
            assert shown not in said
    for outcome_id in ids:
        assert str(outcome_id) not in said
    for kind in ("indicated", "quoted", "bound"):
        assert f'"kind": "{kind}"' not in said
    for path in AGENT_CODE:
        for _module, names in _imports(path):
            assert "Outcome" not in names and "OutcomeLinePremium" not in names, path.name


def test_sanctions_never_reach_the_agent(db: Session) -> None:
    underwriter = person(db, RoleKey.UNDERWRITER)
    submission = replay_submission(db)
    result = OutsideDataResult(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        insured_id=submission.insured_id,
        source=OutsideSource.SANCTIONS,
        connector="sanctions-stand-in",
        status=OutsideStatus.RETURNED,
        payload={},
        synthetic=True,
    )
    db.add(result)
    db.flush()
    db.add(
        OutsideFinding(
            organisation_id=submission.organisation_id,
            result_id=result.id,
            kind="sanctions_match",
            summary="Screening list entry ZZ-SANCTIONS-MARKER",
            details={},
        )
    )
    db.flush()
    ctx = context(db, run_row(db, submission, underwriter))
    said = "\n".join(
        every_page(ctx, "get_outside_findings")
        + every_page(ctx, "get_earlier_submissions")
        + every_page(ctx, "get_standing")
        + every_page(ctx, "get_conflicts")
    )
    assert "ZZ-SANCTIONS-MARKER" not in said and "sanctions" not in said.lower()


ARGS: dict[str, dict[str, Any]] = {
    "read_skill": {"skill": "recording-findings"},
    "read_page": {"document": "D1", "page": 1},
    "get_facts": {"topic": "insured"},
    "record_finding": {
        "kind": "other",
        "sides": [{"label": "a"}, {"label": "b"}],
        "statement": "x",
    },
    "record_web_finding": {"outcome": "nothing_found", "question": "q"},
}


@pytest.mark.parametrize("name", sorted(SECTION_17))
def test_every_tool_checks_the_person_who_started_the_run(db: Session, name: str) -> None:
    underwriter = person(db, RoleKey.UNDERWRITER)
    submission = replay_submission(db)
    run = run_row(db, submission, underwriter)
    # A person of another organisation: the submission and its skill files are not found.
    other = Organisation(name="Elsewhere", slug=f"elsewhere-{uuid.uuid4().hex[:6]}")
    db.add(other)
    db.flush()
    outsider = User(
        organisation_id=other.id,
        email=f"o-{uuid.uuid4().hex[:6]}@elsewhere.example",
        name="Odile Outsider",
    )
    db.add(outsider)
    db.flush()
    # Every role in its own organisation, so no permission stands in the way: what
    # refuses it is the organisation, and it is told "not found".
    for key in RoleKey:
        role = Role(organisation_id=other.id, key=key, name=key.value, description="")
        db.add(role)
        db.flush()
        db.add(UserRole(organisation_id=other.id, user_id=outsider.id, role_id=role.id))
    db.flush()
    db.refresh(outsider)
    ctx = context(db, run, outsider, organisation_id=other.id)
    ctx.ledger.issue("document", "x", "A page")  # so a reference resolves before the check
    answer = tools.call(ctx, name, ARGS.get(name, {}))
    assert answer.is_error
    assert "not found" in answer.text.lower(), answer.text
    # A person whose role lacks the route's permission.
    lead = person(db, RoleKey.TECHNICAL_LEAD)
    lead.organisation_id = submission.organisation_id
    answer = tools.call(context(db, run, lead), name, ARGS.get(name, {}))
    assert answer.is_error and answer.text.startswith(
        "Not available to the person who started this run"
    )


def test_a_finding_moves_no_score_tier_or_summary(db: Session) -> None:
    submission = db.scalars(
        select(Submission).join(Score, Score.submission_id == Submission.id).limit(1)
    ).first()
    assert submission is not None
    underwriter = person(db, RoleKey.UNDERWRITER)

    def held() -> Any:
        db.expire_all()
        # The version rises with any logged action (DP18); the stage, scores, rule results
        # and summary may not move.
        return _rows(db, {"score", "rule_evaluation", "rule_result", "submission_summary"}), str(
            submission.stage
        )

    before = held()
    findings_before = spotting.findings(db, submission)
    run = run_row(db, submission, underwriter)
    ctx = context(db, run)
    tools.call(ctx, "list_documents", {})
    for n in range(2):
        tools.call(
            ctx,
            "record_finding",
            {
                "kind": "other",
                "sides": [{"label": "a", "value": n}, {"label": "b", "value": n + 1}],
                "statement": "Differs.",
            },
        )
    db.flush()
    assert held() == before
    read = spotting.findings(db, submission)
    assert [f.id for f in read] == [f.id for f in findings_before]
    assert all(isinstance(f, OutsideFinding) for f in read)


def test_a_premium_finding_says_as_the_submission_reports_it(db: Session) -> None:
    underwriter = person(db, RoleKey.UNDERWRITER)
    submission = replay_submission(db, lines=("excess", "commercial_auto"))
    policy = UnderlyingPolicy(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        line=UnderlyingLine.COMMERCIAL_AUTO,
        premium=Decimal("48000.00"),
    )
    db.add(policy)
    db.flush()
    db.add(
        Fact(
            organisation_id=submission.organisation_id,
            submission_id=submission.id,
            subject_type="underlying_policy",
            subject_id=policy.id,
            field="premium",
            value="48000.00",
            source_type=FactSource.USER,
            source_user_id=underwriter.id,
            confidence=Decimal("1"),
            status=FactStatus.PROPOSED,
        )
    )
    db.flush()
    run = run_row(db, submission, underwriter)
    ctx = context(db, run)
    facts = json.loads(tools.call(ctx, "get_facts", {"topic": "excess_policies"}).text)
    [premium] = [f for f in facts["items"] if f["field"] == "underlying_policy.premium"]
    assert premium["premium"] == "as the submission reports it"
    tools.call(ctx, "read_page", {"document": "D1", "page": 1})
    answer = tools.call(
        ctx,
        "record_finding",
        {
            "kind": "disagreement",
            "sides": [
                {"label": "Held", "reference": premium["fact"], "value": "52500"},
                {
                    "label": "Application",
                    "value": 14,
                    "document": "D1",
                    "page": 1,
                    "quote": "Number of power units: 14",
                },
            ],
            "statement": "The premiums disagree.",
        },
    )
    assert json.loads(answer.text)["premium"] == "shown as the submission reports it"
    from app.agent import shapes
    from app.models import AgentFinding

    finding = db.scalars(select(AgentFinding).where(AgentFinding.run_id == run.id)).one()
    # The premium came from the fact, not from the model's "52500".
    assert finding.sides[0]["value"] == "48000.00"
    shown = shapes.finding_out(finding, {}, {})
    assert shown.as_reported and "as the submission reports them" in shown.worded


CLAIM_FLAG = "ZZ-CLAIM-FLAG: the paid amount is negative on the page"
PERIOD_FLAG = "ZZ-PERIOD-FLAG: the carrier is printed twice"


def _claim_and_period(db: Session, submission: Submission, user: User) -> tuple[Loss, LossPeriod]:
    """A loss run period and a claim in it, each with a fact behind a value; the claim's
    paid amount is proposed and flagged, its carrier confirmed and not flagged."""
    period = LossPeriod(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        line=Line.COMMERCIAL_AUTO,
        period_start=date(2025, 1, 1),
        period_end=date(2026, 1, 1),
        carrier="Northwind Mutual",
        valuation_date=date(2026, 9, 30),
    )
    claim = Loss(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        line=Line.COMMERCIAL_AUTO,
        policy_year=2025,
        policy_period_start=date(2025, 1, 1),
        policy_period_end=date(2026, 1, 1),
        carrier="Harbor Casualty",
        claim_number="CA-0001",
        date_of_loss=date(2025, 6, 2),
        date_reported=date(2025, 6, 9),
        paid=Decimal("12500.00"),
        reserved=Decimal("0.00"),
        valuation_date=date(2026, 8, 31),
    )
    db.add_all([period, claim])
    db.flush()
    for subject_type, subject_id, field, value, status, flags in (
        (
            "loss_period",
            period.id,
            "carrier",
            "Northwind Mutual",
            FactStatus.CONFIRMED,
            [PERIOD_FLAG],
        ),
        ("loss", claim.id, "carrier", "Harbor Casualty", FactStatus.CONFIRMED, []),
        ("loss", claim.id, "paid", "12500.00", FactStatus.PROPOSED, [CLAIM_FLAG]),
    ):
        db.add(
            Fact(
                organisation_id=submission.organisation_id,
                submission_id=submission.id,
                subject_type=subject_type,
                subject_id=subject_id,
                field=field,
                value=value,
                source_type=FactSource.USER,
                source_user_id=user.id,
                confidence=Decimal("1"),
                status=status,
                reviewed_by_user_id=user.id if status == FactStatus.CONFIRMED else None,
                reviewed_at=datetime.now(UTC) if status == FactStatus.CONFIRMED else None,
                flags=flags,
            )
        )
    db.flush()
    db.refresh(submission)
    return claim, period


def test_get_facts_serves_no_value_of_a_claim_or_a_loss_run_period(db: Session) -> None:
    """Amendment point 21: under no topic, and the topic for losses is refused in words
    that send the agent to `get_losses`."""
    underwriter = person(db, RoleKey.UNDERWRITER)
    submission = replay_submission(db)
    _claim_and_period(db, submission, underwriter)
    db.add(
        Fact(
            organisation_id=submission.organisation_id,
            submission_id=submission.id,
            subject_type="insured",
            subject_id=submission.insured_id,
            field="state",
            value="TX",
            source_type=FactSource.USER,
            source_user_id=underwriter.id,
            confidence=Decimal("1"),
            status=FactStatus.PROPOSED,
        )
    )
    db.flush()
    ctx = context(db, run_row(db, submission, underwriter))
    served = []
    for topic in (*tools.reading.TOPICS, "other"):
        for answer in every_page(ctx, "get_facts", {"topic": topic}):
            served += json.loads(answer)["items"]
    assert [f["field"] for f in served] == ["insured.state"]
    assert not [f for f in served if f["field"].startswith(("loss.", "loss_period."))]
    said = json.dumps(served)
    assert CLAIM_FLAG not in said and PERIOD_FLAG not in said
    refused = tools.call(ctx, "get_facts", {"topic": "losses"})
    assert refused.is_error and "get_losses" in refused.text
    [get_facts] = [t for t in platform_tools(True)[1:] if t.get("name") == "get_facts"]
    assert "losses" not in get_facts["input_schema"]["properties"]["topic"]["enum"]
    assert "losses" not in get_facts["description"]


def test_get_losses_gives_the_periods_and_each_claim_whole(db: Session) -> None:
    underwriter = person(db, RoleKey.UNDERWRITER)
    submission = replay_submission(db)
    _claim_and_period(db, submission, underwriter)
    run = run_row(db, submission, underwriter)
    ctx = context(db, run)
    losses = json.loads(tools.call(ctx, "get_losses", {}).text)
    [period] = losses["loss_run_periods"]
    assert {k: period[k] for k in ("line", "period_start", "period_end", "carrier")} == {
        "line": "commercial_auto",
        "period_start": "2025-01-01",
        "period_end": "2026-01-01",
        "carrier": "Northwind Mutual",
    }
    assert period["valuation_date"] == "2026-09-30"
    assert ctx.ledger.get(period["period"]).label == (  # type: ignore[union-attr]
        "Loss run period, commercial_auto 2025-01-01 to 2026-01-01"
    )
    [claim] = losses["items"]
    assert claim["carrier"] == "Harbor Casualty"
    assert (claim["policy_period_start"], claim["policy_period_end"]) == (
        "2025-01-01",
        "2026-01-01",
    )
    assert (claim["valuation_date"], claim["date_reported"]) == ("2026-08-31", "2025-06-09")
    assert claim["description"] == "unknown"
    assert claim["proposed"] == ["paid"]
    assert claim["flags"] == {"paid": [CLAIM_FLAG]}
    assert period["flags"] == {"carrier": [PERIOD_FLAG]}
    served = ctx.ledger.get(claim["claim"])
    assert served is not None and "flags" not in served.value

    answer = tools.call(
        ctx,
        "record_finding",
        {
            "kind": "disagreement",
            "line": "commercial_auto",
            "sides": [
                {"label": "Loss run period", "reference": period["period"], "part": "carrier"},
                {"label": "Claim", "reference": claim["claim"], "part": "carrier"},
            ],
            "statement": "The loss run's period names one carrier; the claim names another.",
        },
    )
    assert not answer.is_error, answer.text
    from app.models import AgentFinding

    finding = db.scalars(select(AgentFinding).where(AgentFinding.run_id == run.id)).one()
    assert finding.evidence == "verified"
    assert [s["value"] for s in finding.sides] == ["Northwind Mutual", "Harbor Casualty"]
    dated = tools.call(
        ctx,
        "record_finding",
        {
            "kind": "disagreement",
            "line": "commercial_auto",
            "sides": [
                {"label": "Period", "reference": period["period"], "part": "valuation_date"},
                {"label": "Claim", "reference": claim["claim"], "part": "valuation_date"},
            ],
            "statement": "The period and the claim are valued at different dates.",
        },
    )
    assert not dated.is_error, dated.text


@pytest.mark.parametrize(
    ("subject", "field"), [("loss", "reserved"), ("loss_period", "valuation_date")]
)
def test_a_finding_on_a_claim_or_a_period_goes_out_of_date_when_it_changes(
    db: Session, subject: str, field: str
) -> None:
    """A16: any value of the claim or the period changed, not only the part cited (a
    claim's policy year and incurred are worked out from its other values)."""
    from app.agent import findings, shapes
    from app.decisions import FactChange
    from app.models import AgentFinding

    underwriter = person(db, RoleKey.UNDERWRITER)
    submission = replay_submission(db)
    claim, period = _claim_and_period(db, submission, underwriter)
    run = run_row(db, submission, underwriter)
    ctx = context(db, run)
    losses = json.loads(tools.call(ctx, "get_losses", {}).text)
    answer = tools.call(
        ctx,
        "record_finding",
        {
            "kind": "disagreement",
            "line": "commercial_auto",
            "sides": [
                {
                    "label": "Period",
                    "reference": losses["loss_run_periods"][0]["period"],
                    "part": "carrier",
                },
                {"label": "Claim", "reference": losses["items"][0]["claim"], "part": "carrier"},
            ],
            "statement": "The period names one carrier; the claim names another.",
        },
    )
    assert not answer.is_error, answer.text
    finding = db.scalars(select(AgentFinding).where(AgentFinding.run_id == run.id)).one()
    assert [(s["source"]["subject_type"], s["source"]["record_id"]) for s in finding.sides] == [
        ("loss_period", str(period.id)),
        ("loss", str(claim.id)),
    ]
    shown = shapes.finding_out(finding, {}, {})
    assert all("record_id" not in s.source for s in shown.sides)
    assert [s.source["link"] for s in shown.sides] == [{"topic": "loss_runs"}] * 2
    assert "the loss history (Claim CA-0001)" in shown.worded

    other = uuid.uuid4()
    findings.on_facts(db, submission, [FactChange(subject, other, field, 1, 2, "confirmed", True)])
    assert finding.stale_since is None
    subject_id = claim.id if subject == "loss" else period.id
    findings.on_facts(
        db, submission, [FactChange(subject, subject_id, field, 1, 2, "confirmed", True)]
    )
    assert finding.stale_since is not None


def _cite_both(ctx: ToolContext, losses: dict[str, Any]) -> Any:
    return tools.call(
        ctx,
        "record_finding",
        {
            "kind": "disagreement",
            "line": "commercial_auto",
            "sides": [
                {
                    "label": "Period",
                    "reference": losses["loss_run_periods"][0]["period"],
                    "part": "carrier",
                },
                {"label": "Claim", "reference": losses["items"][0]["claim"], "part": "carrier"},
            ],
            "statement": "The period names one carrier; the claim names another.",
        },
    )


def test_a_claim_changed_since_it_was_served_is_out_of_date_from_the_start(
    db: Session,
) -> None:
    """As for a fact (A16): the value the run was given is recorded, the change is said,
    and the finding is out of date as soon as it is written."""
    from app.models import AgentFinding

    underwriter = person(db, RoleKey.UNDERWRITER)
    submission = replay_submission(db)
    claim, _period = _claim_and_period(db, submission, underwriter)
    run = run_row(db, submission, underwriter)
    ctx = context(db, run)
    losses = json.loads(tools.call(ctx, "get_losses", {}).text)
    claim.paid = Decimal("13000.00")  # a value not cited: the claim's values are compared
    db.flush()
    answer = _cite_both(ctx, losses)
    assert not answer.is_error, answer.text
    finding = db.scalars(select(AgentFinding).where(AgentFinding.run_id == run.id)).one()
    period_side, claim_side = finding.sides
    assert claim_side["source"].get("changed_since_read") is True
    assert "changed_since_read" not in period_side["source"]
    assert claim_side["value"] == "Harbor Casualty"
    assert finding.stale_since is not None


def test_a_claim_or_period_served_unchanged_is_current(db: Session) -> None:
    from app.models import AgentFinding

    underwriter = person(db, RoleKey.UNDERWRITER)
    submission = replay_submission(db)
    _claim_and_period(db, submission, underwriter)
    run = run_row(db, submission, underwriter)
    ctx = context(db, run)
    losses = json.loads(tools.call(ctx, "get_losses", {}).text)
    assert not _cite_both(ctx, losses).is_error
    finding = db.scalars(select(AgentFinding).where(AgentFinding.run_id == run.id)).one()
    assert finding.stale_since is None
    assert not [s for s in finding.sides if s["source"].get("changed_since_read")]


@pytest.mark.parametrize(
    ("gone", "side", "words"), [("period", 0, "loss run period"), ("claim", 1, "claim")]
)
def test_a_claim_or_period_no_longer_held_is_not_found(
    db: Session, gone: str, side: int, words: str
) -> None:
    from app.models import AgentFinding

    underwriter = person(db, RoleKey.UNDERWRITER)
    submission = replay_submission(db)
    claim, period = _claim_and_period(db, submission, underwriter)
    run = run_row(db, submission, underwriter)
    ctx = context(db, run)
    losses = json.loads(tools.call(ctx, "get_losses", {}).text)
    reference = (
        losses["loss_run_periods"][0]["period"] if gone == "period" else losses["items"][0]["claim"]
    )
    db.delete(period if gone == "period" else claim)
    db.flush()
    _cite_both(ctx, losses)
    finding = db.scalars(select(AgentFinding).where(AgentFinding.run_id == run.id)).one()
    held = finding.sides[side]
    assert held["evidence"] == "not_found" and held["value"] is None
    assert held["why"] == f"The {words} {reference} is no longer held"
    assert finding.evidence == "not_found"


def test_a_claim_excluded_since_it_was_served_is_out_of_date_from_the_start(
    db: Session,
) -> None:
    """A person excluding the claim between the reading and the finding: the finding is
    written out of date, on the values the run was given."""
    from app.models import AgentFinding

    underwriter = person(db, RoleKey.UNDERWRITER)
    submission = replay_submission(db)
    claim, _period = _claim_and_period(db, submission, underwriter)
    run = run_row(db, submission, underwriter)
    ctx = context(db, run)
    losses = json.loads(tools.call(ctx, "get_losses", {}).text)
    assert losses["items"][0]["excluded"] is False
    claim.excluded = True
    db.flush()
    assert not _cite_both(ctx, losses).is_error
    finding = db.scalars(select(AgentFinding).where(AgentFinding.run_id == run.id)).one()
    assert finding.sides[1]["source"].get("changed_since_read") is True
    assert finding.stale_since is not None


def test_a_claims_source_says_what_kind_it_is(db: Session) -> None:
    """A claim a person entered has no document, page or quote: its kind and label say
    where it came from."""
    underwriter = person(db, RoleKey.UNDERWRITER)
    submission = replay_submission(db)
    _claim_and_period(db, submission, underwriter)
    ctx = context(db, run_row(db, submission, underwriter))
    [claim] = json.loads(tools.call(ctx, "get_losses", {}).text)["items"]
    assert claim["source"] == {
        "kind": "person",
        "label": f"Added by {underwriter.name}",
        "document": None,
        "page": None,
        "quote": None,
        "cell": None,
    }


def test_get_losses_pages_the_loss_run_periods(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    underwriter = person(db, RoleKey.UNDERWRITER)
    submission = replay_submission(db)
    _claim_and_period(db, submission, underwriter)
    for year in (2023, 2024):
        db.add(
            LossPeriod(
                organisation_id=submission.organisation_id,
                submission_id=submission.id,
                line=Line.COMMERCIAL_AUTO,
                period_start=date(year, 1, 1),
                period_end=date(year + 1, 1, 1),
            )
        )
    db.flush()
    db.refresh(submission)
    monkeypatch.setattr(tools.reading, "PERIODS_PER_PAGE", 2)
    ctx = context(db, run_row(db, submission, underwriter))
    first = json.loads(tools.call(ctx, "get_losses", {}).text)
    assert (first["pages"], first["loss_run_periods_in_all"]) == (2, 3)
    assert [p["period_start"] for p in first["loss_run_periods"]] == ["2023-01-01", "2024-01-01"]
    assert len(first["items"]) == 1
    second = json.loads(tools.call(ctx, "get_losses", {"page": 2}).text)
    assert [p["period_start"] for p in second["loss_run_periods"]] == ["2025-01-01"]
    assert second["items"] == [] and "grid_as_reported" not in second
    past = tools.call(ctx, "get_losses", {"page": 3})
    assert past.is_error and "There are 2 pages" in past.text


def test_get_losses_reads_only_the_loss_records(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Not every fact of the submission with its labels, nor the whole submission's
    detail, on every page."""

    def whole(*_: Any) -> Any:
        raise AssertionError("get_losses read the whole submission")

    underwriter = person(db, RoleKey.UNDERWRITER)
    submission = replay_submission(db)
    _claim_and_period(db, submission, underwriter)
    ctx = context(db, run_row(db, submission, underwriter))
    monkeypatch.setattr(tools.reading, "fact_list", whole)
    monkeypatch.setattr(tools.reading, "submission_detail", whole)
    losses = json.loads(tools.call(ctx, "get_losses", {}).text)
    assert losses["items"][0]["flags"] == {"paid": [CLAIM_FLAG]}
    assert losses["loss_run_periods"][0]["flags"] == {"carrier": [PERIOD_FLAG]}


def test_the_flags_are_read_without_the_facts_values(db: Session) -> None:
    """The flags' query takes the subject, the field and the flags, not whole rows."""
    from sqlalchemy import event

    underwriter = person(db, RoleKey.UNDERWRITER)
    submission = replay_submission(db)
    _claim_and_period(db, submission, underwriter)
    ctx = context(db, run_row(db, submission, underwriter))
    statements: list[str] = []

    def seen(_conn: Any, _cursor: Any, statement: str, *_: Any) -> None:
        statements.append(statement)

    bind = db.connection()
    event.listen(bind, "before_cursor_execute", seen)
    try:
        tools.call(ctx, "get_losses", {})
    finally:
        event.remove(bind, "before_cursor_execute", seen)
    [flags] = [s for s in statements if "fact.subject_type IN" in s]
    assert "fact.flags" in flags and "fact.value" not in flags


def test_placeholder_steps_do_nothing() -> None:
    now = datetime.now(UTC)
    every = [Call(t.name, t.step, None, now) for t in tools.REGISTRY.values()]
    for calls, working, finished in (
        (every, True, False),
        (every, False, True),
        ([], False, False),
    ):
        out = steps.steps(calls, working=working, finished=finished, counts={"findings": 3})
        for n in steps.NOT_AVAILABLE:
            assert out[str(n)] == {"title": steps.TITLES[n], "state": "not_available"}
    assert all(t.step not in steps.NOT_AVAILABLE for t in tools.REGISTRY.values())


def test_no_test_reaches_the_platform() -> None:
    from app.config import get_settings

    assert get_settings().anthropic_api_key == ""
    with pytest.raises(llm.ModelUnavailable):
        llm.agent_platform()
    with pytest.raises(llm.ModelUnavailable):
        work.get_runner()


def test_the_cap_in_cents_both_ways() -> None:
    from app.agent.runner import cents, dollars

    assert cents(Decimal("3.00")) == "300"
    assert cents(Decimal("0.10")) == "10"
    assert dollars("300") == Decimal("3.00")
    assert dollars("11") == Decimal("0.11")
    assert dollars(cents(Decimal("25.00"))) == Decimal("25.00")
    with pytest.raises(ValueError):
        cents(Decimal("0.105"))
    with pytest.raises(ValueError):
        dollars("2.5")


def test_the_definition_version_names_its_instructions_and_tools() -> None:
    """A change to the instructions or the tool definitions without a new
    `DEFINITION_VERSION` fails here: give the new version its hash."""
    from app.agent import definition

    held = {
        "agent-definition-1": "205b61fc443756f992c8be0cb7deb524e5510473fbc1f861bf49546db7cdd89f",
        "agent-definition-2": "099b091bbe116cc6f119e30f4528187bd0ab2af49c59f8d69a6a3061fd0cde62",
        "agent-definition-3": "baae07f082dd9738e299ef5de970a542c3c39cfb3fcf2a623f11f8cd915c6ce1",
        "agent-definition-4": "f92d56112c93c0cd35cbdd32eec80c740f98adb4b075c0f1cdfad67b2795897d",
        "agent-definition-5": "2fdc5b98494937f1695166c930ad32d9c320ed4a192260b377d49fbad02d499e",
        "agent-definition-6": "81cf203e14b618a1784e119ba415ed764199da5e7898c4d298382360098db5dc",
    }
    assert definition.fingerprint() == held[definition.DEFINITION_VERSION]


def test_with_the_web_off_no_web_tool_is_on() -> None:
    off = platform_tools(False)
    assert not [c for c in off[0]["configs"] if c["enabled"]]
    assert "record_web_finding" not in {t.get("name") for t in off[1:]}


def test_a_sanctions_attention_item_never_reaches_the_agent(db: Session) -> None:
    underwriter = person(db, RoleKey.UNDERWRITER)
    submission = replay_submission(db)
    submission.attention = [
        {"code": "sanctions_match", "message": "Possible match: ZZ-SANCTIONS-NAME"},
        {"code": "value_conflict", "message": "Power units: 14 against 19"},
    ]
    db.flush()
    ctx = context(db, run_row(db, submission, underwriter))
    said = "\n".join(every_page(ctx, "get_standing") + every_page(ctx, "get_conflicts"))
    assert "ZZ-SANCTIONS-NAME" not in said
    conflicts = json.loads(tools.call(ctx, "get_conflicts", {}).text)
    assert [i["code"] for i in conflicts["items"]] == ["value_conflict"]


@pytest.mark.parametrize(
    "label",
    ["Decline immediately", "Decline suggested", "Recommendation", "Should be declined"],
)
def test_a_side_label_never_words_a_decision(db: Session, label: str) -> None:
    """a decline is suggested only by the appetite guide's
    rules, never by an agent; a label names its source and what it holds."""
    from app.agent import findings
    from app.models import AgentFinding

    underwriter = person(db, RoleKey.UNDERWRITER)
    submission = replay_submission(db)
    run = run_row(db, submission, underwriter)
    ctx = context(db, run)
    answer = tools.call(
        ctx,
        "record_finding",
        {
            "kind": "other",
            "sides": [{"label": label}, {"label": "Application, power units"}],
            "statement": "The two differ.",
        },
    )
    assert answer.is_error and answer.text == findings.LABEL_REFUSED
    assert not db.scalars(select(AgentFinding).where(AgentFinding.run_id == run.id)).all()


def test_a_label_of_the_files_history_is_kept(db: Session) -> None:
    from app.agent import findings

    for label in ("Prior carrier declined to renew", "Binder, premium", "Reference F7"):
        assert not findings.DECIDING.search(label), label


def _hold_premium(db: Session, submission: Submission, line: str, amount: str, user: User) -> None:
    """Give a line an expiring premium of a known amount, as a person gives it."""
    from app import facts
    from app.models import Fact

    field = f"requested_coverage.{line}.expiring_premium"
    found = db.scalar(
        select(Fact).where(
            Fact.submission_id == submission.id,
            Fact.subject_type == "submission",
            Fact.field == field,
        )
    )
    if found is None:
        facts.person_fact(db, submission, "submission", submission.id, field, Decimal(amount), user)
    else:
        found.value = amount
    coverage = dict(submission.requested_coverage or {})
    coverage[line] = {**(coverage.get(line) or {}), "expiring_premium": amount}
    submission.requested_coverage = coverage
    db.flush()


def test_no_tool_returns_a_lines_expiring_premium(db: Session) -> None:
    """Depth contract T7: a line's expiring premium weighs its tier and nothing else; no
    tool of an underwriter agent returns it, on the file or on the earlier one it renews."""
    from app.agent.tools.reading import TOPICS

    later = db.scalars(
        select(Submission)
        .where(Submission.renewal_of_submission_id.is_not(None))
        .order_by(Submission.reference)
    ).first()
    assert later is not None, "the seeded book holds a renewal"
    earlier = db.get_one(Submission, later.renewal_of_submission_id)
    line = next(x for x in later.lines if x in earlier.lines)
    underwriter = next(u for u in db.scalars(select(User)) if RoleKey.UNDERWRITER in u.role_keys)
    _hold_premium(db, later, line, "987654.32", underwriter)
    _hold_premium(db, earlier, line, "876543.21", underwriter)
    ctx = context(db, run_row(db, later, underwriter))
    said = "\n".join(
        [
            *(
                p
                for topic in (*TOPICS, "other")
                for p in every_page(ctx, "get_facts", {"topic": topic})
            ),
            *every_page(ctx, "get_earlier_submissions"),
            *every_page(ctx, "get_standing"),
        ]
    )
    assert "Annual revenue" in said or "annual_revenue" in said, "the tools answered"
    for amount in ("987654", "987,654", "876543", "876,543"):
        assert amount not in said, amount
