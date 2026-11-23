"""The underwriter agents' run (depth contract 17; lane m5l-agent, second pull request).

Every test runs on recordings (`evals/recordings/agent/`, through the replay stand-in) or
with no model. None reaches the platform. The helpers here are used by the other
`test_agent_*` files.
"""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from app.agent import work
from app.enums import (
    AgentDefinitionStatus,
    AgentKind,
    AgentRunStatus,
    ConfigKind,
    DocumentType,
    Evidence,
    OutsideSource,
    RoleKey,
    Stage,
    VersionOrigin,
    VersionStatus,
)
from app.main import app
from app.models import (
    ActivityEvent,
    AgentDefinition,
    AgentFinding,
    AgentRun,
    Broker,
    ConfigVersion,
    Document,
    DocumentPage,
    Insured,
    OutsideDataResult,
    OutsideFinding,
    SkillFile,
    Submission,
    User,
)
from app.storage import get_store
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

APPLICATION = """Commercial auto application
Applicant: Harbor Line Freight LLC
Mailing address: 400 Pier Road, Galveston, TX
Number of power units: 14
Radius of operation: 200 miles"""

SCHEDULE = "Vehicle schedule\n" + "\n".join(
    f"{n}. 2022 Tractor  VIN 00TEST{n:05d}" for n in range(1, 20)
) + "\nTotal vehicles scheduled: 19"


# -- helpers ----------------------------------------------------------------------------------


def org_of(db: Session) -> uuid.UUID:
    return db.scalars(select(Broker.organisation_id).limit(1)).one()


def skill_files(db: Session, *, number: int | None = None) -> ConfigVersion:
    """An approved version of the skill files with one skill for each agent; the one
    approved already where there is one, unless a fresh one is asked for."""
    org = org_of(db)
    held = db.scalar(
        select(ConfigVersion).where(
            ConfigVersion.organisation_id == org,
            ConfigVersion.kind == ConfigKind.SKILL_FILES,
            ConfigVersion.status == VersionStatus.APPROVED,
        )
    )
    if held is not None and number is None:
        return held
    if held is not None:
        held.status = VersionStatus.SUPERSEDED
        db.flush()
    last = db.scalar(
        select(func.max(ConfigVersion.number)).where(
            ConfigVersion.organisation_id == org, ConfigVersion.kind == ConfigKind.SKILL_FILES
        )
    )
    version = ConfigVersion(
        organisation_id=org,
        kind=ConfigKind.SKILL_FILES,
        number=(last or 0) + 1,
        status=VersionStatus.APPROVED,
        origin=VersionOrigin.UPLOAD,
        approved_at=datetime.now(UTC),
    )
    db.add(version)
    db.flush()
    for agent in AgentKind:
        for path, content in (
            (
                "SKILL.md",
                "---\nname: recording-findings\ndescription: Open before the first "
                "record_finding.\n---\n\n# Recording findings\n\nSet two sources side by side.\n",
            ),
        ):
            db.add(
                SkillFile(
                    organisation_id=org,
                    version_id=version.id,
                    agent=agent,
                    skill="recording-findings",
                    path=path,
                    content=content,
                    sha256=hashlib.sha256(content.encode()).hexdigest(),
                )
            )
    db.flush()
    return version


def replay_submission(
    db: Session,
    *,
    lines: tuple[str, ...] = ("general_liability", "commercial_auto"),
    stage: Stage = Stage.TRIAGED,
) -> Submission:
    """The two-page submission the recordings are written for: D1 the application (14
    power units), D2 the vehicle schedule (19)."""
    broker = db.scalars(select(Broker).order_by(Broker.name).limit(1)).one()
    insured = Insured(
        organisation_id=broker.organisation_id,
        legal_name=f"Harbor Line Freight LLC {uuid.uuid4().hex[:4]}",
        sic_code="4213",
        state="TX",
    )
    db.add(insured)
    db.flush()
    submission = Submission(
        organisation_id=broker.organisation_id,
        reference=f"T-{uuid.uuid4().hex[:8]}",
        insured_id=insured.id,
        broker_id=broker.id,
        lines=list(lines),
        effective_date=date(2027, 1, 1),
        stage=stage,
        received_at=datetime(2026, 11, 1, tzinfo=UTC),
        requested_coverage={},
    )
    db.add(submission)
    db.flush()
    for n, (name, kind, text) in enumerate(
        (
            ("application.pdf", DocumentType.APPLICATION, APPLICATION),
            ("vehicle-schedule.pdf", DocumentType.VEHICLE_SCHEDULE, SCHEDULE),
        )
    ):
        document = Document(
            organisation_id=submission.organisation_id,
            submission_id=submission.id,
            type=kind,
            filename=name,
            content_type="application/pdf",
            storage_key=f"test/{uuid.uuid4()}/{name}",
            size_bytes=len(text),
            sha256=hashlib.sha256(text.encode()).hexdigest(),
            page_count=1,
            created_at=datetime(2026, 11, 1, 10, n, tzinfo=UTC),
        )
        db.add(document)
        db.flush()
        db.add(
            DocumentPage(
                organisation_id=submission.organisation_id,
                document_id=document.id,
                page_number=1,
                text=text,
            )
        )
    db.flush()
    db.refresh(submission)
    return submission


class Sessions:
    """The test's own session, handed to the work as if it were new each time, counting
    how many are open (none may be while the platform is awaited)."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.open = 0

    @contextmanager
    def __call__(self) -> Iterator[Session]:
        self.open += 1
        try:
            yield self.db
        except Exception:
            self.db.rollback()
            raise
        finally:
            self.open -= 1

    def closed(self) -> None:
        assert self.open == 0, "a database session is open while the platform is awaited"


class InlineAgents:
    """Runs an agent at once, on the test's session, instead of after the response."""

    def __init__(self, sessions: Sessions) -> None:
        self.sessions = sessions

    def run(self, run_id: uuid.UUID) -> None:
        work.execute(run_id, work.get_runner(), self.sessions)


@pytest.fixture
def sessions(db: Session) -> Iterator[Sessions]:
    found = Sessions(db)
    app.dependency_overrides[work.get_scheduler] = lambda: InlineAgents(found)
    yield found
    app.dependency_overrides.pop(work.get_scheduler, None)


def person(db: Session, role: RoleKey) -> User:
    return next(u for u in db.scalars(select(User)) if role in u.role_keys)


def start(
    client: TestClient,
    sign_in: Callable[[str], dict[str, str]],
    submission: Submission,
    who: str = "priya",
    agent: str | None = None,
) -> Any:
    return client.post(
        f"/api/submissions/{submission.id}/agent/runs",
        headers=sign_in(who),
        json={"agent": agent} if agent else {},
    )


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
    sessions: Sessions,
    agent_replay: Callable[..., Any],
) -> None:
    skill_files(db)
    submission = replay_submission(db, lines=("commercial_auto",))
    runner = agent_replay("main.json", on_platform=sessions.closed)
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
        db.scalars(select(AgentFinding).where(AgentFinding.run_id == run.id).order_by(AgentFinding.created_at))
    )
    assert [f.evidence for f in found] == [Evidence.VERIFIED, Evidence.NOT_FOUND, Evidence.VERIFIED]
    assert [side["value"] for side in found[0].sides] == [14, 19]
    assert "not on page 1" in found[1].sides[1]["why"]

    result = db.get_one(OutsideDataResult, run.web_result_id)
    assert result.source == OutsideSource.WEB and not result.synthetic
    [web_finding] = db.scalars(select(OutsideFinding).where(OutsideFinding.result_id == result.id))
    assert web_finding.kind == "web" and web_finding.details["evidence"] == "verified"
    assert web_finding.details["title"] == "Harbor Line Freight LLC - Carrier registry"
    assert [a["outcome"] for a in result.payload["answers"]] == ["nothing_found"]
    # The third finding read the web finding's words from the record, not the model.
    assert found[2].sides[0]["value"] == web_finding.summary

    # Three calls at once were answered in one request.
    assert sorted(len(batch) for batch in runner.sent)[-2:] == [3, 4]
    assert run.steps["2"]["counts"] == {"findings": 3, "web": 1, "source_not_found": 1}

    stored = get_store().get(run.record_key)
    assert b"agent.custom_tool_use" in stored and b"Power units: 19" in stored

    actions = set(
        db.scalars(
            select(ActivityEvent.action).where(ActivityEvent.submission_id == submission.id)
        )
    )
    assert {"agent.run_started", "agent.finding_recorded", "agent.run_finished"} <= actions
