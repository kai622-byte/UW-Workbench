"""Rehearse both agent contexts without registering an agent tool or calling a model."""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from app.agent import checks, package, tools, work
from app.agent.intelligence import Rehearsal, lookup
from app.agent.tools.base import ToolContext
from app.config import get_settings
from app.enums import AgentKind, AgentRunStatus, Evidence, Line, RoleKey
from app.models import AgentRun, User
from sqlalchemy.orm import Session
from uw_evals.agent_replay import ReplayRunner, Sessions, replay_submission, skill_files

BUNDLE = Path(__file__).resolve().parent / "fixtures" / "intelligence-demo.json"
DIGEST = "a037d70162317796cc821cd75c0cf219d858fc681878f49ec819cc1139de4c63"


@pytest.fixture
def mixed_contexts(
    db: Session,
    person: Callable[[RoleKey], User],
    agent_replay: Callable[[str], ReplayRunner],
) -> dict[AgentKind, ToolContext]:
    skill_files(db)
    agent_replay("main.json")
    submission = replay_submission(db, lines=tuple(Line))
    started = work.start(db, submission, person(RoleKey.UNDERWRITER))
    assert not started.refused
    contexts = {}
    for run in started.runs:
        state, *_ = work._prepare(run.id, Sessions(db))
        assert isinstance(state, work._Run)
        contexts[run.agent] = work._context(db, state)
    assert contexts.keys() == set(AgentKind)
    return contexts


@pytest.fixture
def mixed_context(mixed_contexts: dict[AgentKind, ToolContext]) -> ToolContext:
    return mixed_contexts[AgentKind.CASUALTY]


@pytest.fixture
def configured(mixed_context: ToolContext) -> Iterator[pytest.MonkeyPatch]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("INTELLIGENCE_DEMO_ENABLED", "true")
        patch.setenv("INTELLIGENCE_DEMO_ORGANISATION_ID", str(mixed_context.organisation_id))
        patch.setenv("INTELLIGENCE_DEMO_BUNDLE", str(BUNDLE))
        patch.setenv("INTELLIGENCE_DEMO_BUNDLE_SHA256", DIGEST)
        get_settings.cache_clear()
        yield patch
    get_settings.cache_clear()


@pytest.mark.parametrize(
    ("agent", "line", "topic", "locator"),
    [
        (AgentKind.PROPERTY, Line.PROPERTY, "repairs", "property-repairs"),
        (AgentKind.CASUALTY, Line.GENERAL_LIABILITY, "event-operations", "gl-event-operations"),
        (AgentKind.CASUALTY, Line.COMMERCIAL_AUTO, "fleet", "auto-fleet"),
        (AgentKind.CASUALTY, Line.WORKERS_COMPENSATION, "temporary-crew", "wc-temporary-crew"),
        (AgentKind.CASUALTY, Line.EXCESS, "underlying-limits", "excess-underlying-limits"),
    ],
)
def test_a_scoped_lookup_returns_a_citation(
    mixed_contexts: dict[AgentKind, ToolContext],
    configured: pytest.MonkeyPatch,
    agent: AgentKind,
    line: Line,
    topic: str,
    locator: str,
) -> None:
    ctx = mixed_contexts[agent]
    pin = Rehearsal().prepare(ctx)
    result = lookup(ctx, line, topic, pin=pin)
    assert result.status == "found"
    assert result.citation is not None
    assert result.citation.synthetic
    assert result.citation.release == "synthetic-reference-1"
    assert result.citation.release_sha256 == DIGEST
    assert result.citation.reference.line == line
    assert result.citation.reference.source == "synthetic-review-notes"
    assert result.citation.reference.source_version == "1"
    assert result.citation.reference.locator == locator
    assert ctx.ledger.calls == [] and not ctx.ledger.refs
    assert result.citation.approval.status == "simulated"
    assert result.citation.reference.rights.use == "offline-reference"
    assert (
        result.citation.catalog_sha256
        == hashlib.sha256(BUNDLE.with_name("intelligence-catalog.json").read_bytes()).hexdigest()
    )
    side = checks.check_side(
        ctx.db,
        ctx.organisation_id,
        ctx.ledger,
        {"document": locator, "page": 1, "quote": result.citation.reference.note},
    )
    assert side.evidence == Evidence.NOT_FOUND


def test_default_off_and_no_agent_tool(mixed_context: ToolContext) -> None:
    assert get_settings().intelligence_demo_enabled is False
    pin = Rehearsal().prepare(mixed_context)
    assert lookup(mixed_context, Line.COMMERCIAL_AUTO, "fleet", pin=pin).status == "disabled"
    assert tools.call(mixed_context, "lookup_intelligence", {}).is_error


def test_miss_and_denial_are_distinct(
    mixed_context: ToolContext, configured: pytest.MonkeyPatch
) -> None:
    pin = Rehearsal().prepare(mixed_context)
    assert lookup(mixed_context, Line.COMMERCIAL_AUTO, "repairs", pin=pin).status == "no_match"
    configured.setenv("INTELLIGENCE_DEMO_ORGANISATION_ID", str(uuid.uuid4()))
    get_settings.cache_clear()
    result = lookup(mixed_context, Line.COMMERCIAL_AUTO, "fleet", pin=pin)
    assert result.status == "denied" and result.citation is None


def test_scope_is_checked_for_each_lookup(
    mixed_contexts: dict[AgentKind, ToolContext],
    configured: pytest.MonkeyPatch,
    person: Callable[[RoleKey], User],
) -> None:
    ctx = mixed_contexts[AgentKind.CASUALTY]
    pin = Rehearsal().prepare(ctx)

    def status(context: ToolContext) -> str:
        return lookup(context, Line.COMMERCIAL_AUTO, "fleet", pin=pin).status

    assert status(ctx) == "found"
    actor = person(RoleKey.UNDERWRITER)
    actor.is_active = False
    assert status(ctx) == "denied"
    actor.is_active = True
    assert status(replace(ctx, organisation_id=uuid.uuid4())) == "denied"
    assert status(replace(ctx, submission_id=uuid.uuid4())) == "denied"
    assert status(replace(ctx, skill_version_id=uuid.uuid4())) == "denied"
    assert status(replace(ctx, user_id=person(RoleKey.TECHNICAL_LEAD).id)) == "denied"
    assert status(replace(ctx, user_id=person(RoleKey.UNDERWRITING_MANAGER).id)) == "denied"
    assert (
        lookup(mixed_contexts[AgentKind.PROPERTY], Line.PROPERTY, "repairs", pin=pin).status
        == "denied"
    )
    assert lookup(ctx, Line.PROPERTY, "repairs", pin=pin).status == "denied"
    assert lookup(ctx, Line.GENERAL_LIABILITY, "../event-operations", pin=pin).status == "invalid"
    ctx.submission(actor).lines = [Line.GENERAL_LIABILITY, Line.PROPERTY]
    assert status(ctx) == "denied"


def test_not_working(mixed_context: ToolContext, configured: pytest.MonkeyPatch) -> None:
    ctx = mixed_context
    pin = Rehearsal().prepare(ctx)
    run = ctx.db.get_one(AgentRun, ctx.run_id)
    run.status = AgentRunStatus.FAILED
    run.failure = "Interrupted"
    run.finished_at = run.requested_at
    assert lookup(ctx, Line.COMMERCIAL_AUTO, "fleet", pin=pin).status == "denied"


@pytest.mark.parametrize(
    ("problem", "expected"),
    [
        ("schema", "invalid"),
        ("expired", "stale"),
        ("provenance", "invalid"),
        ("duplicate", "invalid"),
        ("digest", "invalid"),
        ("malformed", "invalid"),
        ("missing", "unavailable"),
        ("real", "denied"),
        ("revoked", "denied"),
        ("missing-scope", "denied"),
        ("oversized", "invalid"),
    ],
)
def test_rejected_releases(
    mixed_context: ToolContext,
    configured: pytest.MonkeyPatch,
    tmp_path: Path,
    problem: str,
    expected: str,
) -> None:
    bundle = json.loads(BUNDLE.read_bytes())
    match problem:
        case "schema":
            bundle["schema_version"] = "uw-intelligence-reference-v1"
        case "expired":
            bundle["review_by"] = "2026-12-02"
        case "provenance":
            del bundle["references"][0]["locator"]
        case "duplicate":
            bundle["references"].append(bundle["references"][0])
        case "real":
            bundle["kind"] = "reviewed"
        case "revoked":
            bundle["approval"]["status"] = "revoked"
        case "missing-scope":
            configured.setenv("INTELLIGENCE_DEMO_ORGANISATION_ID", "")
    path = tmp_path / "fixture.json"
    raw = b"{" if problem == "malformed" else json.dumps(bundle).encode()
    if problem == "oversized":
        raw += b" " * package.MAX_BYTES
    if problem != "missing":
        path.write_bytes(raw)
    configured.setenv("INTELLIGENCE_DEMO_BUNDLE", str(path))
    if problem != "digest":
        configured.setenv("INTELLIGENCE_DEMO_BUNDLE_SHA256", hashlib.sha256(raw).hexdigest())
    get_settings.cache_clear()
    pin = Rehearsal().prepare(mixed_context)
    result = lookup(mixed_context, Line.COMMERCIAL_AUTO, "fleet", pin=pin)
    assert result.status == expected and result.citation is None


def test_release_is_pinned_once_per_run(
    mixed_contexts: dict[AgentKind, ToolContext], configured: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    ctx = mixed_contexts[AgentKind.CASUALTY]
    path = tmp_path / "release.json"
    path.write_bytes(BUNDLE.read_bytes())
    configured.setenv("INTELLIGENCE_DEMO_BUNDLE", str(path))
    get_settings.cache_clear()
    library = Rehearsal()
    pin = library.prepare(ctx)
    assert pin.release_sha256 == DIGEST

    def status() -> str:
        return lookup(ctx, Line.COMMERCIAL_AUTO, "fleet", pin=pin).status

    assert status() == "found"
    path.unlink()
    assert status() == "unavailable"
    next_release = json.loads(BUNDLE.read_bytes())
    next_release["release"] = "synthetic-reference-2"
    raw = json.dumps(next_release).encode()
    path.write_bytes(raw)
    assert status() == "invalid"
    configured.setenv("INTELLIGENCE_DEMO_BUNDLE_SHA256", hashlib.sha256(raw).hexdigest())
    get_settings.cache_clear()
    assert library.prepare(ctx) == pin and status() == "stale"
    other = mixed_contexts[AgentKind.PROPERTY]
    other_pin = library.prepare(other)
    current = lookup(other, Line.PROPERTY, "repairs", pin=other_pin)
    assert current.citation and current.citation.release == "synthetic-reference-2"
    configured.setenv("INTELLIGENCE_DEMO_ENABLED", "false")
    get_settings.cache_clear()
    assert lookup(other, Line.PROPERTY, "repairs", pin=other_pin).status == "disabled"


def test_generated_example_is_the_pinned_release() -> None:
    from datetime import date

    raw = package.build(
        BUNDLE.with_name("intelligence-catalog.json").read_bytes(),
        BUNDLE.with_name("intelligence-selection.json").read_bytes(),
        date(2026, 12, 15),
    )
    assert raw == BUNDLE.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == DIGEST


def test_reviewed_material_needs_explicit_mode_and_matching_carrier(
    mixed_context: ToolContext, configured: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    ctx = mixed_context
    bundle = json.loads(BUNDLE.read_bytes())
    bundle.update(kind="reviewed", organisation_id=str(uuid.uuid4()))
    bundle["approval"]["status"] = "approved"
    for item in bundle["references"]:
        item["rights"]["status"] = "cleared"

    def load_fixture() -> None:
        raw = json.dumps(bundle).encode()
        path = tmp_path / "synthetic-scope-test.json"
        path.write_bytes(raw)
        configured.setenv("INTELLIGENCE_DEMO_BUNDLE", str(path))
        configured.setenv("INTELLIGENCE_DEMO_BUNDLE_SHA256", hashlib.sha256(raw).hexdigest())
        get_settings.cache_clear()

    load_fixture()
    assert Rehearsal("reviewed").prepare(ctx).failure == "denied"
    bundle["organisation_id"] = str(ctx.organisation_id)
    load_fixture()
    assert Rehearsal().prepare(ctx).failure == "denied"
    assert Rehearsal("reviewed").prepare(ctx).failure == "denied"
    import time

    from app.agent.intelligence import _scope, entitlement
    from app.assurance import canonical
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    scope = _scope(ctx)
    assert scope
    keys = {name: Ed25519PrivateKey.generate() for name in ("rights", "publisher")}
    configured.setenv(
        "REFERENCE_TRUST",
        json.dumps({n: k.public_key().public_bytes_raw().hex() for n, k in keys.items()}),
    )
    proof: dict[str, object] = {
        "purpose": "uw-workbench-v1",
        "expires": int(time.time()) + 60,
        "owners": list(keys),
        "scope": entitlement(scope, get_settings().intelligence_demo_bundle_sha256),
    }
    proof["signatures"] = {n: k.sign(canonical(proof)).hex() for n, k in keys.items()}
    receipt = tmp_path / "synthetic-scope-test.approval"
    receipt.write_text(json.dumps(proof))
    pin = Rehearsal("reviewed").prepare(ctx)
    assert lookup(ctx, Line.COMMERCIAL_AUTO, "fleet", pin=pin).status == "found"
    receipt.unlink()
    assert lookup(ctx, Line.COMMERCIAL_AUTO, "fleet", pin=pin).status == "denied"


def test_no_late_placement_of_a_release(
    mixed_context: ToolContext, configured: pytest.MonkeyPatch
) -> None:
    ctx = mixed_context
    configured.setenv("INTELLIGENCE_DEMO_BUNDLE", "")
    get_settings.cache_clear()
    library = Rehearsal()
    pin = library.prepare(ctx)
    configured.setenv("INTELLIGENCE_DEMO_BUNDLE", str(BUNDLE))
    get_settings.cache_clear()
    assert library.prepare(ctx) == pin
    assert lookup(ctx, Line.COMMERCIAL_AUTO, "fleet", pin=pin).status == "unavailable"


def test_preparing_again_with_another_actor_discloses_no_release_identity(
    mixed_context: ToolContext,
    configured: pytest.MonkeyPatch,
    person: Callable[[RoleKey], User],
) -> None:
    library = Rehearsal()
    original = library.prepare(mixed_context)
    assert original.release_sha256 == DIGEST
    other = replace(mixed_context, user_id=person(RoleKey.UNDERWRITING_MANAGER).id)
    denied = library.prepare(other)
    assert denied.failure == "denied" and denied.release is None and denied.release_sha256 is None
    assert library.prepare(mixed_context) == original
