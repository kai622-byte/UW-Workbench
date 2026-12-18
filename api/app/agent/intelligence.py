"""A run-scoped, offline reference rehearsal. No caller in the live tool registry."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Literal
from uuid import UUID

from sqlalchemy import select

from app import assurance
from app.agent import package
from app.agent.kinds import lines_for
from app.agent.tools.base import Refused, ToolContext
from app.config import get_settings
from app.enums import AgentKind, Line
from app.installation.base import Refused as ApprovalRefused
from app.models import AgentRun

Kind = Literal["synthetic", "reviewed"]
Failure = Literal["disabled", "unavailable", "denied", "invalid", "stale"]


@dataclass(frozen=True)
class Citation:
    release: str
    release_sha256: str
    review_by: date
    reference: package.Reference
    synthetic: bool
    catalog_version: str
    catalog_sha256: str
    approval: package.Approval


@dataclass(frozen=True)
class Lookup:
    status: Failure | Literal["no_match", "found"]
    citation: Citation | None = None


@dataclass(frozen=True)
class _Scope:
    run_id: UUID
    organisation_id: UUID
    submission_id: UUID
    user_id: UUID
    agent: AgentKind
    skill_version_id: UUID
    lines: tuple[Line, ...]


def _scope(ctx: ToolContext) -> _Scope | None:
    run = ctx.db.scalar(
        select(AgentRun).where(
            AgentRun.organisation_id == ctx.organisation_id, AgentRun.id == ctx.run_id
        )
    )
    try:
        submission = ctx.active_submission(run)
    except Refused:
        return None
    return _Scope(
        ctx.run_id,
        ctx.organisation_id,
        ctx.submission_id,
        ctx.user_id,
        ctx.agent,
        ctx.skill_version_id,
        tuple(lines_for(ctx.agent, submission.lines)),
    )


@dataclass(frozen=True)
class Pin:
    scope: _Scope | None
    kind: Kind
    failure: Failure | None
    release: str | None = None
    release_sha256: str | None = None


def _read(scope: _Scope | None, kind: Kind) -> tuple[Pin, package.Bundle | None]:
    if scope is None:
        return Pin(scope, kind, "denied"), None
    settings = get_settings()
    if not settings.intelligence_demo_enabled:
        return Pin(scope, kind, "disabled"), None
    if settings.intelligence_demo_organisation_id != str(scope.organisation_id):
        return Pin(scope, kind, "denied"), None
    path = Path(settings.intelligence_demo_bundle)
    digest = settings.intelligence_demo_bundle_sha256
    if not digest or not settings.intelligence_demo_bundle:
        return Pin(scope, kind, "unavailable"), None
    if not path.is_absolute():
        return Pin(scope, kind, "invalid"), None
    try:
        bundle = package.verify(package.read(path), digest, datetime.now(UTC).date())
    except OSError:
        return Pin(scope, kind, "unavailable"), None
    except package.Stale:
        return Pin(scope, kind, "stale"), None
    except package.Denied:
        return Pin(scope, kind, "denied"), None
    except ValueError:
        return Pin(scope, kind, "invalid"), None
    if bundle.kind != kind or (
        kind == "reviewed" and bundle.organisation_id != scope.organisation_id
    ):
        return Pin(scope, kind, "denied"), None
    if kind == "reviewed":
        try:
            assurance.verify(
                entitlement(scope, digest),
                trust=os.environ.get("REFERENCE_TRUST", ""),
                approval=path.with_suffix(".approval").read_text(),
            )
        except (OSError, ApprovalRefused):
            return Pin(scope, kind, "denied"), None
    return Pin(scope, kind, None, bundle.release, digest), bundle


def entitlement(scope: _Scope, digest: str) -> dict[str, str]:
    return {
        "purpose": "offline-reference",
        "release": digest,
        "tenant": str(scope.organisation_id),
        "person": str(scope.user_id),
        "case": str(scope.submission_id),
        "run": str(scope.run_id),
        "skill": str(scope.skill_version_id),
        "agent": str(scope.agent),
        "lines": ",".join(map(str, scope.lines)),
    }


class Rehearsal:
    """One offline exercise. Even an absent release stays absent for a run already started."""

    def __init__(self, kind: Kind = "synthetic") -> None:
        self._kind = kind
        self._pins: dict[UUID, Pin] = {}

    def prepare(self, ctx: ToolContext) -> Pin:
        scope = _scope(ctx)
        if ctx.run_id not in self._pins:
            pin, _ = _read(scope, self._kind)
            self._pins.setdefault(ctx.run_id, pin)
        current = self._pins[ctx.run_id]
        if scope is None or scope != current.scope:
            return Pin(None, self._kind, "denied")
        return current


def lookup(ctx: ToolContext, line: Line, topic: str, *, pin: Pin) -> Lookup:
    """Recheck both access and the original release. A replacement needs a new run."""
    scope = _scope(ctx)
    if scope is None or scope != pin.scope or line not in scope.lines:
        return Lookup("denied")
    if not isinstance(topic, str) or re.fullmatch(package.TOPIC, topic) is None:
        return Lookup("invalid")
    if pin.failure:
        return Lookup(pin.failure)
    current, bundle = _read(scope, pin.kind)
    if current.failure:
        return Lookup(current.failure)
    if bundle is None or pin != current or not pin.release_sha256:
        return Lookup("stale")
    for reference in bundle.references:
        if reference.line == line and reference.topic == topic:
            return Lookup(
                "found",
                Citation(
                    bundle.release,
                    pin.release_sha256,
                    bundle.review_by,
                    reference,
                    bundle.kind == "synthetic",
                    bundle.catalog_version,
                    bundle.catalog_sha256,
                    bundle.approval,
                ),
            )
    return Lookup("no_match")
