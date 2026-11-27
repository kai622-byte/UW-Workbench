"""The underwriter agents' contract code (depth contract section 17): the records and
their constraints, the permission, approval of the skill files, the refusal of `web` as a
source a person asks, feedback on an agent's finding, and a simulated submission (A20)."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from alembic import command
from app import approval, llm, storage
from app.auth.permissions import GRANTS, Permission
from app.enums import (
    AgentDefinitionStatus,
    AgentFindingKind,
    AgentKind,
    AgentRunStatus,
    ConfigKind,
    EmailSource,
    Evidence,
    OutsideSource,
    OutsideStatus,
    RoleKey,
    VersionOrigin,
    VersionStatus,
)
from app.intake import pipeline
from app.intake.emails import SIMULATED_HEADER, parse_eml
from app.main import app
from app.models import (
    AgentDefinition,
    AgentFinding,
    AgentRun,
    AgentSettings,
    Approval,
    ConfigVersion,
    InboundEmail,
    Organisation,
    OutsideDataResult,
    OutsideFinding,
    SkillFile,
    Submission,
    User,
)
from app.risk import outside
from app.seed import _alembic_config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from uw_evals.answer_key_model import AnswerKeyModel
from uw_evals.dataset import SampleInbox as Inbox
from uw_synth import Dataset
from uw_synth.cases import load_cases, render_cases
from uw_synth.documents.package import SIMULATED_HEADER as RENDERED_HEADER

Upload = Callable[..., dict[str, Any]]
SignIn = Callable[[str], dict[str, str]]
Person = Callable[[RoleKey], User]


# -- helpers ---------------------------------------------------------------------------


def _org(db: Session) -> uuid.UUID:
    return db.scalars(select(Organisation.id)).one()


def _submission(db: Session) -> Submission:
    return db.scalars(select(Submission).order_by(Submission.reference).limit(1)).one()


def _version(db: Session, status: VersionStatus = VersionStatus.DRAFT) -> ConfigVersion:
    org = _org(db)
    number = (
        db.scalar(
            select(func.max(ConfigVersion.number)).where(
                ConfigVersion.organisation_id == org, ConfigVersion.kind == ConfigKind.SKILL_FILES
            )
        )
        or 0
    ) + 1
    version = ConfigVersion(
        organisation_id=org,
        kind=ConfigKind.SKILL_FILES,
        number=number,
        status=status,
        origin=VersionOrigin.UPLOAD,
        approved_at=datetime.now(UTC) if status == VersionStatus.APPROVED else None,
    )
    db.add(version)
    db.flush()
    return version


def _file(
    db: Session,
    version: ConfigVersion,
    skill: str = "loss-history",
    path: str = "SKILL.md",
    content: str = "---\nname: loss-history\ndescription: Read the loss runs.\n---\n",
    agent: AgentKind = AgentKind.CASUALTY,
) -> SkillFile:
    found = SkillFile(
        organisation_id=version.organisation_id,
        version_id=version.id,
        agent=agent,
        skill=skill,
        path=path,
        content=content,
        sha256="0" * 64,
    )
    db.add(found)
    return found


def _definition(
    db: Session,
    agent: AgentKind = AgentKind.CASUALTY,
    status: AgentDefinitionStatus = AgentDefinitionStatus.CURRENT,
) -> AgentDefinition:
    defined = AgentDefinition(
        organisation_id=_org(db),
        agent=agent,
        definition_version="agent-1",
        model="claude-opus-5-5",
        effort="high",
        web_enabled=True,
        remote_agent_id=None if status == AgentDefinitionStatus.FAILED else "agent_x",
        remote_agent_version=None if status == AgentDefinitionStatus.FAILED else 1,
        remote_environment_id=None if status == AgentDefinitionStatus.FAILED else "env_x",
        status=status,
        failure="The platform refused it" if status == AgentDefinitionStatus.FAILED else None,
    )
    db.add(defined)
    db.flush()
    return defined


def _run(
    db: Session,
    submission: Submission,
    user: User,
    agent: AgentKind = AgentKind.CASUALTY,
    status: AgentRunStatus = AgentRunStatus.WORKING,
    defined: bool = True,
) -> AgentRun:
    skills = db.scalar(
        select(ConfigVersion).where(
            ConfigVersion.kind == ConfigKind.SKILL_FILES,
            ConfigVersion.status == VersionStatus.APPROVED,
        )
    ) or _version(db, VersionStatus.APPROVED)
    definition = (
        db.scalar(
            select(AgentDefinition).where(
                AgentDefinition.agent == agent,
                AgentDefinition.status == AgentDefinitionStatus.CURRENT,
            )
        )
        or _definition(db, agent)
        if defined
        else None
    )
    run = AgentRun(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        agent=agent,
        skill_version_id=skills.id,
        definition_id=definition.id if definition else None,
        requested_by_user_id=user.id,
        status=status,
        run_cap=Decimal("3.00"),
        finished_at=None if status == AgentRunStatus.WORKING else datetime.now(UTC),
        failure="It stopped" if status == AgentRunStatus.FAILED else None,
    )
    db.add(run)
    db.flush()
    return run


def _refused(db: Session, add: Callable[[], object]) -> None:
    """The database refuses what `add` writes; the test's session carries on after it."""
    with db.begin_nested(), pytest.raises(IntegrityError):
        add()
        db.flush()


# -- the migration ---------------------------------------------------------------------


def _rebuild(engine: Engine, dataset: Dataset) -> None:
    """Going down through 0033 takes the seeded book's scores and settings of structure 2,
    which the earlier schema cannot hold: rebuild and seed again, as `test_migrations`
    does, so the tests after this one see the seeded book."""
    from app.seed import seed

    config = _alembic_config()
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    with Session(engine) as session:
        seed(session, dataset)
        session.commit()


def test_0031_goes_down_with_rows_of_the_new_kinds_and_up_again(
    engine: Engine, dataset: Dataset
) -> None:
    """Rows of the kinds 0031 added are removed on the way down, so the narrower CHECKs
    take; on the way up the tables and the column come back, empty and false."""
    config = _alembic_config()

    def one(sql: str) -> object:
        with engine.connect() as connection:
            return connection.execute(text(sql)).scalar()

    try:
        command.upgrade(config, "head")
        with Session(engine) as db:
            version = _version(db)
            _file(db, version)
            db.flush()
            approval_row = Approval(
                organisation_id=version.organisation_id,
                version_id=version.id,
                round=1,
                submitted_by_user_id=db.scalars(select(User.id).limit(1)).one(),
                submitted_at=datetime.now(UTC),
            )
            db.add(approval_row)
            submission = _submission(db)
            db.add(
                OutsideDataResult(
                    organisation_id=submission.organisation_id,
                    submission_id=submission.id,
                    insured_id=submission.insured_id,
                    source=OutsideSource.WEB,
                    connector="managed-agents-web",
                    status=OutsideStatus.RETURNED,
                    synthetic=False,
                )
            )
            submission.simulated = True
            db.commit()
        command.downgrade(config, "0030")
        assert one("SELECT count(*) FROM config_version WHERE kind = 'skill_files'") == 0
        assert one("SELECT count(*) FROM outside_data_result WHERE source = 'web'") == 0
        assert one("SELECT to_regclass('agent_run')") is None
        assert (
            one(
                "SELECT count(*) FROM information_schema.columns"
                " WHERE table_name = 'submission' AND column_name = 'simulated'"
            )
            == 0
        )
        command.upgrade(config, "head")
        for table in ("skill_file", "agent_definition", "agent_settings", "agent_run"):
            assert one(f"SELECT count(*) FROM {table}") == 0, table
        assert one("SELECT count(*) FROM agent_finding") == 0
        assert one("SELECT count(*) FROM submission WHERE simulated") == 0
    finally:
        _rebuild(engine, dataset)


# -- the records -----------------------------------------------------------------------


def test_one_run_works_at_a_time_for_a_submission_and_an_agent(db: Session, person: Person) -> None:
    submission = _submission(db)
    user = person(RoleKey.UNDERWRITER)
    first = _run(db, submission, user)
    _refused(db, lambda: _run(db, submission, user))
    # The other agent may work beside it.
    _run(db, submission, user, AgentKind.PROPERTY)
    # Once the first has ended, another may start.
    first.status = AgentRunStatus.FINISHED
    first.finished_at = datetime.now(UTC)
    db.flush()
    second = _run(db, submission, user)
    # A run stopped at its cap has ended too, with no failure to give.
    second.status = AgentRunStatus.STOPPED_AT_CAP
    second.finished_at = datetime.now(UTC)
    db.flush()
    _run(db, submission, user)


def test_a_run_says_why_it_failed_and_when_it_ended(db: Session, person: Person) -> None:
    submission = _submission(db)
    run = _run(db, submission, person(RoleKey.UNDERWRITER))
    with db.begin_nested():
        run.status = AgentRunStatus.FAILED
        run.finished_at = datetime.now(UTC)
        with pytest.raises(IntegrityError):
            db.flush()  # no failure given
    db.refresh(run)
    with db.begin_nested():
        run.finished_at = datetime.now(UTC)  # still working
        with pytest.raises(IntegrityError):
            db.flush()


def test_a_run_names_its_definition_once_it_ran_unless_it_failed_before(
    db: Session, person: Person
) -> None:
    """Amendment point 11: the endpoint commits the run before the work gives the platform
    the definition, so a working run may name none; one that failed there names none
    either; one that ended otherwise must."""
    submission = _submission(db)
    run = _run(db, submission, person(RoleKey.UNDERWRITER), defined=False)
    assert run.definition_id is None
    with db.begin_nested():
        run.status = AgentRunStatus.FINISHED
        run.finished_at = datetime.now(UTC)
        with pytest.raises(IntegrityError):
            db.flush()  # finished, and no definition named
    db.refresh(run)
    run.status = AgentRunStatus.FAILED
    run.finished_at = datetime.now(UTC)
    run.failure = "The platform could not be given the definition"
    db.flush()


def test_one_definition_is_current_for_an_agent_and_earlier_ones_are_kept(db: Session) -> None:
    first = _definition(db)
    _refused(db, lambda: _definition(db))
    first.status = AgentDefinitionStatus.SUPERSEDED
    db.flush()
    _definition(db)
    _definition(db, AgentKind.PROPERTY)
    # A failed definition holds no remote agent and says why; one that is not failed
    # holds its agent and environment.
    _definition(db, status=AgentDefinitionStatus.FAILED)

    def failed_without_words() -> None:
        db.add(
            AgentDefinition(
                organisation_id=_org(db),
                agent=AgentKind.CASUALTY,
                definition_version="agent-1",
                model="claude-opus-5-5",
                effort="high",
                web_enabled=True,
                status=AgentDefinitionStatus.FAILED,
            )
        )

    def superseded_without_agent() -> None:
        db.add(
            AgentDefinition(
                organisation_id=_org(db),
                agent=AgentKind.CASUALTY,
                definition_version="agent-1",
                model="claude-opus-5-5",
                effort="high",
                web_enabled=True,
                status=AgentDefinitionStatus.SUPERSEDED,
            )
        )

    _refused(db, failed_without_words)
    _refused(db, superseded_without_agent)


def test_a_skill_file_is_markdown_under_its_size_once_per_path(db: Session) -> None:
    version = _version(db)
    _file(db, version)
    db.flush()
    _refused(db, lambda: _file(db, version))
    _refused(db, lambda: _file(db, version, path="references/rates.xlsx"))
    _refused(db, lambda: _file(db, version, path="references/long.md", content="x" * 100_001))
    _file(db, version, path="references/long.md", content="x" * 100_000)
    _file(db, version, agent=AgentKind.PROPERTY)
    db.flush()


def test_one_version_of_the_skill_files_is_approved_at_a_time(db: Session) -> None:
    existing = db.scalar(
        select(ConfigVersion).where(
            ConfigVersion.kind == ConfigKind.SKILL_FILES,
            ConfigVersion.status == VersionStatus.APPROVED,
        )
    )
    if existing is None:
        _version(db, VersionStatus.APPROVED)
    _refused(db, lambda: _version(db, VersionStatus.APPROVED))


def test_the_agent_settings_default_to_a_three_dollar_cap_and_the_web_on(db: Session) -> None:
    org = _org(db)
    assert db.scalar(select(AgentSettings).where(AgentSettings.organisation_id == org)) is None
    settings = AgentSettings(organisation_id=org)
    db.add(settings)
    db.flush()
    db.refresh(settings)
    assert (settings.run_cap, settings.web_enabled) == (Decimal("3.00"), True)
    _refused(db, lambda: db.add(AgentSettings(organisation_id=org)))
    with db.begin_nested():
        settings.run_cap = Decimal("0")
        with pytest.raises(IntegrityError):
            db.flush()


def test_a_hidden_finding_says_why(db: Session, person: Person) -> None:
    submission = _submission(db)
    run = _run(db, submission, person(RoleKey.UNDERWRITER))

    def finding(**given: Any) -> AgentFinding:
        found = AgentFinding(
            organisation_id=submission.organisation_id,
            run_id=run.id,
            submission_id=submission.id,
            kind=AgentFindingKind.DISAGREEMENT,
            sides=[],
            statement="The application and the loss run give different years.",
            evidence=Evidence.VERIFIED,
            **given,
        )
        db.add(found)
        return found

    kept = finding()
    db.flush()
    db.refresh(kept)
    assert (kept.hidden, kept.is_current, kept.stale_since) == (False, True, None)
    _refused(db, lambda: finding(hidden=True))


def test_a_finding_is_on_the_submission_its_run_worked_on(db: Session, person: Person) -> None:
    submission, elsewhere = db.scalars(select(Submission).order_by(Submission.reference).limit(2))
    run = _run(db, submission, person(RoleKey.UNDERWRITER))

    def on(target: Submission) -> None:
        db.add(
            AgentFinding(
                organisation_id=target.organisation_id,
                run_id=run.id,
                submission_id=target.id,
                kind=AgentFindingKind.OTHER,
                sides=[],
                statement="A finding.",
                evidence=Evidence.UNEVIDENCED,
            )
        )

    _refused(db, lambda: on(elsewhere))
    on(submission)
    db.flush()


# -- the permission and approval -------------------------------------------------------


def test_agent_run_is_held_by_the_underwriter_the_assistant_and_the_manager() -> None:
    assert GRANTS[Permission.AGENT_RUN] == {
        RoleKey.UNDERWRITER,
        RoleKey.UNDERWRITING_ASSISTANT,
        RoleKey.UNDERWRITING_MANAGER,
    }


def test_skill_files_are_ready_for_approval_only_with_every_skill_s_main_file(
    db: Session, person: Person
) -> None:
    owner = person(RoleKey.CONFIGURATION_OWNER)
    version = _version(db)
    assert approval.name(version) == f"skill files version {version.number}"
    with pytest.raises(approval.ApprovalRefused) as empty:
        approval.submit(db, owner, version)
    assert empty.value.reasons == ["it holds no skill"]

    _file(db, version)
    _file(db, version, skill="exposure", path="references/payroll.md")
    _file(db, version, skill="exposure", path="references/vehicles.md")
    db.flush()
    with pytest.raises(approval.ApprovalRefused) as missing:
        approval.submit(db, owner, version)
    # One version holds both agents' skills, since it replaces the last for both (A7).
    assert missing.value.reasons == [
        "it holds no skill for the property agent",
        "the casualty skill exposure has no SKILL.md",
    ]

    _file(db, version, skill="exposure")
    _file(db, version, skill="occupancy", agent=AgentKind.PROPERTY)
    db.flush()
    submitted = approval.submit(db, owner, version)
    assert submitted.version_id == version.id


def _ready(db: Session) -> ConfigVersion:
    """A draft of the skill files holding one skill for each agent."""
    version = _version(db)
    _file(db, version)
    _file(db, version, skill="occupancy", agent=AgentKind.PROPERTY)
    db.flush()
    return version


def test_approving_skill_files_supersedes_the_last_and_returning_keeps_the_files(
    db: Session, person: Person
) -> None:
    owner = person(RoleKey.CONFIGURATION_OWNER)
    approver = person(RoleKey.CONFIGURATION_APPROVER)
    first, second, third = _ready(db), _ready(db), _ready(db)
    for version in (first, second):
        approval.submit(db, owner, version)
        approval.approve(db, approver, version)
    db.flush()
    db.refresh(first)
    assert (first.status, second.status) == (VersionStatus.SUPERSEDED, VersionStatus.APPROVED)

    approval.submit(db, owner, third)
    approval.return_version(db, approver, third, "Name the property skill more plainly")
    db.flush()
    assert third.status == VersionStatus.DRAFT
    kept = db.scalar(select(func.count()).where(SkillFile.version_id == third.id))
    assert kept == 2


# -- the web is the agent's ------------------------------------------------------------


def test_the_web_cannot_be_asked_for_as_an_outside_source(db: Session, person: Person) -> None:
    submission = _submission(db)
    with pytest.raises(outside.Refused) as refused:
        outside.request(db, submission, person(RoleKey.UNDERWRITER), OutsideSource.WEB)
    assert str(refused.value) == (
        "The web is searched by the underwriter agent; it cannot be asked for here"
    )


def test_feedback_on_an_agent_finding_resolves_through_the_finding(
    client: TestClient, sign_in: SignIn, db: Session, person: Person
) -> None:
    submission = _submission(db)
    run = _run(db, submission, person(RoleKey.UNDERWRITER))
    finding = AgentFinding(
        organisation_id=submission.organisation_id,
        run_id=run.id,
        submission_id=submission.id,
        kind=AgentFindingKind.LEFT_OUT,
        sides=[],
        statement="The schedule lists a vehicle the application does not count.",
        evidence=Evidence.VERIFIED,
    )
    db.add(finding)
    db.flush()
    body = {"subject_type": "agent_finding", "subject_id": str(finding.id), "verdict": "up"}
    given = client.put("/api/feedback", headers=sign_in("priya"), json=body)
    assert given.status_code == 200, given.text
    assert given.json()["submission_id"] == str(submission.id)

    # An outside finding's id is not an agent's finding.
    other = db.scalars(select(OutsideFinding.id).limit(1)).one()
    wrong = client.put(
        "/api/feedback", headers=sign_in("priya"), json={**body, "subject_id": str(other)}
    )
    assert wrong.status_code == 404

    # Another organisation's finding answers as if it were not there.
    tenant = Organisation(name="Elsewhere", slug=f"elsewhere-{uuid.uuid4().hex[:6]}")
    db.add(tenant)
    db.flush()
    finding.organisation_id = tenant.id
    db.flush()
    hidden = client.put("/api/feedback", headers=sign_in("priya"), json=body)
    assert hidden.status_code == 404


# -- a simulated submission (A20) ------------------------------------------------------


def test_the_header_is_one_name_on_both_sides() -> None:
    assert SIMULATED_HEADER == RENDERED_HEADER


def _email(**headers: str) -> bytes:
    lines = [
        "From: Darius <darius@lodestar-brokers.example>",
        "To: submissions@carrier.example",
        "Subject: New submission",
        "Date: Mon, 16 Nov 2026 09:00:00 +0000",
        *(f"{name}: {value}" for name, value in headers.items()),
        "",
        "Attached.",
    ]
    return "\r\n".join(lines).encode()


@pytest.mark.parametrize(
    ("value", "read"),
    [("yes", True), ("Yes ", True), ("no", False), ("true", False), ("1", False), ("", False)],
)
def test_only_yes_marks_an_email_simulated(value: str, read: bool) -> None:
    assert parse_eml(_email(**{SIMULATED_HEADER: value})).simulated is read
    assert parse_eml(_email()).simulated is False


@pytest.mark.parametrize(
    ("source", "read"), [(EmailSource.UPLOAD, True), (EmailSource.MAILBOX, False)]
)
def test_the_header_counts_only_on_an_email_a_person_uploaded(
    db: Session, source: EmailSource, read: bool
) -> None:
    """A sender writes the header; the cases are only ever uploaded by a person."""
    key = f"test/simulated-{uuid.uuid4().hex}.eml"
    storage.get_store().put(key, _email(**{SIMULATED_HEADER: "yes"}), "message/rfc822")
    email = InboundEmail(
        organisation_id=_org(db),
        source=source,
        sender="darius@lodestar-brokers.example",
        subject="New submission",
        body="Attached.",
        received_at=datetime.now(UTC),
        storage_key=key,
        size_bytes=1,
        sha256="1" * 64,
    )
    assert pipeline._is_simulated(email) is read


@pytest.fixture
def case_model(monkeypatch: pytest.MonkeyPatch) -> Iterator[AnswerKeyModel]:
    """The answer-key stand-in built from the real-business cases' own dataset."""
    cases = load_cases()
    model = AnswerKeyModel(cases.dataset(), render_cases(cases))
    monkeypatch.setattr(llm, "get_client", lambda: model)
    yield model


def test_a_real_business_case_opens_a_simulated_submission(
    upload: Upload, case_model: AnswerKeyModel, db: Session
) -> None:
    rendered = render_cases()[0]
    email = upload(rendered)
    assert email["submissions"], email["attention"]
    submission = db.get_one(Submission, uuid.UUID(email["submissions"][0]["id"]))
    assert submission.simulated is True


def test_an_email_of_the_sample_inbox_opens_one_that_is_not(
    upload: Upload, model: AnswerKeyModel, inbox: Inbox, db: Session
) -> None:
    email = upload(inbox.standard)
    submission = db.get_one(Submission, uuid.UUID(email["submissions"][0]["id"]))
    assert submission.simulated is False


def test_the_queue_and_the_file_say_simulated_and_no_body_takes_it(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    submission = _submission(db)
    submission.simulated = True
    db.flush()
    headers = sign_in("priya")
    detail = client.get(f"/api/submissions/{submission.id}", headers=headers).json()
    assert detail["simulated"] is True
    page = client.get(
        "/api/submissions", headers=headers, params={"q": submission.reference}
    ).json()
    assert [row["simulated"] for row in page["items"] if row["id"] == str(submission.id)] == [True]

    # No route takes it: no request body anywhere holds the field.
    schemas = app.openapi()["components"]["schemas"]

    def fields(ref: str, seen: set[str]) -> set[str]:
        name = ref.rsplit("/", 1)[-1]
        if name in seen:
            return set()
        seen.add(name)
        schema = schemas[name]
        found = set(schema.get("properties", {}))
        for value in _refs(schema):
            found |= fields(value, seen)
        return found

    for path, methods in app.openapi()["paths"].items():
        for method, operation in methods.items():
            body = operation.get("requestBody", {}).get("content", {})
            for media in body.values():
                for ref in _refs(media.get("schema", {})):
                    assert "simulated" not in fields(ref, set()), f"{method.upper()} {path}"


def _refs(node: object) -> Iterator[str]:
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "$ref" and isinstance(value, str):
                yield value
            else:
                yield from _refs(value)
    elif isinstance(node, list):
        for item in node:
            yield from _refs(item)
