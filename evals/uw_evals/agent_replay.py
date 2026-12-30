"""The stand-in for the underwriter agents' platform, for tests only (depth contract 17,
A18): it replays a file of `evals/recordings/agent/` through the runner interface.

Each recorded custom tool call is answered by the real tools, through the work's own
`answer`; the recorded tool results are not used. The events are read by the same
`Follower` the live implementation uses, so a recording exercises the code that reads the
platform's events. It is installed by a fixture in `api/tests/conftest.py`, as the
answer-key stand-in is, and is never wired into the product: outside tests there is the
live implementation or the refusal.
"""

from __future__ import annotations

import base64
import copy
import hashlib
import json
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.agent.definition import Definition
from app.agent.managed import Answers, Follower
from app.agent.runner import Ending, Event, Remote, RunnerError, SessionOpened, ToolAnswer, ToolCall
from app.enums import AgentKind, ConfigKind, DocumentType, Stage, VersionOrigin, VersionStatus
from app.models import (
    Broker,
    ConfigVersion,
    Document,
    DocumentPage,
    Insured,
    SkillFile,
    Submission,
)
from sqlalchemy import func, select
from sqlalchemy.orm import Session

RECORDINGS = Path(__file__).resolve().parents[1] / "recordings" / "agent"
MARKS = ("recorded", "edited", "scripted")


def load(name: str) -> dict[str, Any]:
    recording: dict[str, Any] = json.loads((RECORDINGS / name).read_text())
    return recording


@dataclass
class ReplayRunner:
    """Answers as the platform did in a recording. `define_fails` makes defining fail with
    those words; `send_failures` makes that many sends of tool results fail first;
    `on_platform` is called at every step where the live runner would await the
    platform (a test checks no database session is open there)."""

    recording: str
    define_fails: str | None = None
    send_failures: int = 0
    forget_fails: bool = False
    on_platform: Callable[[], None] = lambda: None
    model: str = "claude-opus-5-5"
    defined: list[tuple[Definition, Remote | None]] = field(default_factory=list)
    sent: list[list[dict[str, Any]]] = field(default_factory=list)
    calls_run: list[str] = field(default_factory=list)
    forgotten: list[str] = field(default_factory=list)
    caps: list[Decimal] = field(default_factory=list)

    def define(
        self, definition: Definition, known: Remote | None, environment_id: str | None = None
    ) -> Remote:
        self.on_platform()
        self.defined.append((definition, known))
        if self.define_fails:
            raise RunnerError(self.define_fails)
        recorded = load(self.recording).get("platform", {})
        version = (known.agent_version + 1) if known else 1
        return Remote(
            known.agent_id if known else recorded.get("agent_id", "agent_replay"),
            version,
            known.environment_id
            if known
            else environment_id or recorded.get("environment_id", "env_replay"),
        )

    def run(
        self,
        *,
        definition: Definition | None = None,
        remote: Remote,
        title: str,
        first_message: str,
        cap: Decimal,
        answer: Callable[[ToolCall], ToolAnswer],
        take: Callable[[Event], None],
        deadline: float,
    ) -> Ending:
        recording = load(self.recording)
        self.caps.append(cap)
        session_id = recording.get("platform", {}).get("session_id", "sesn_replay")
        self.on_platform()
        take(SessionOpened(session_id))

        def counted(call: ToolCall) -> ToolAnswer:
            self.calls_run.append(call.id)
            return answer(call)

        follower = Follower(take)
        answers = Answers(counted)
        for event in recording["events"]:
            self.on_platform()
            follower.feed([event])
            due = answers.due(follower.waiting_on())
            while due:
                self.on_platform()
                if self.send_failures:
                    self.send_failures -= 1  # the send failed: tried again, never run again
                    due = answers.due(follower.waiting_on())
                    continue
                self.sent.append(due)
                answers.mark_sent(due)
                due = []
        ending = follower.ended() or Ending("failed", "The recording ended before the session did")
        ending.session_id = session_id
        return ending

    def forget(self, session_id: str) -> None:
        self.forgotten.append(session_id)
        if self.forget_fails:
            raise RunnerError("The platform did not answer")


# -- what the recordings are written for ------------------------------------------------

APPLICATION = """Commercial auto application
Applicant: Harbor Line Freight LLC
Mailing address: 400 Pier Road, Galveston, TX
Number of power units: 14
Radius of operation: 200 miles"""

SCHEDULE = (
    "Vehicle schedule\n"
    + "\n".join(f"{n}. 2022 Tractor  VIN 00TEST{n:05d}" for n in range(1, 20))
    + "\nTotal vehicles scheduled: 19"
)


def pdf_of(*pages: list[str]) -> bytes:
    """A PDF with these lines on its pages, the same bytes every time. A page given no
    lines carries no text."""
    from uw_synth.documents.pdf import PdfWriter

    pdf = PdfWriter("Page read")
    for n, lines in enumerate(pages):
        if n:
            pdf.new_page()
        for line in lines:
            pdf.line(line)
    return pdf.finish()


def as_pdf_reading(recording: dict[str, Any], pdf: bytes) -> dict[str, Any]:
    """The recording with every page reading answered as the platform answers with a
    PDF: one document block, its source the file in base64."""
    played = copy.deepcopy(recording)
    fetches = {
        e["id"]
        for e in played["events"]
        if e["type"] == "agent.tool_use" and e.get("name") == "web_fetch"
    }
    for event in played["events"]:
        if event["type"] == "agent.tool_result" and event.get("tool_use_id") in fetches:
            event["is_error"] = False
            event["content"] = [
                {
                    "type": "document",
                    "source": {
                        "type": "base64",
                        "media_type": "application/pdf",
                        "data": base64.b64encode(pdf).decode(),
                    },
                    "title": None,
                    "context": None,
                }
            ]
    return played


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
    stage: Stage = Stage.IN_REVIEW,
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


class InlineCheck:
    """Runs an agent at once, on the test's session, instead of after the response."""

    def __init__(self, sessions: Sessions) -> None:
        self.sessions = sessions

    def run(self, check_id: uuid.UUID, run_ids: list[uuid.UUID]) -> None:
        from app.agent import work
        from app.ai_check import check

        for run_id in run_ids:
            work.execute(run_id, work.get_runner(), self.sessions)
        check.finish(check_id, self.sessions)
