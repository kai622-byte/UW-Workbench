"""Revocable, version-bound authorization for stateless reviews."""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import assurance, storage
from app.auth import tokens
from app.config import get_settings
from app.enums import AgentRunStatus
from app.installation.base import Refused
from app.models import AgentRun, Document, DocumentPage, Fact, SkillFile, Submission, User

_lock = threading.Lock()
_sessions: dict[uuid.UUID, tuple[float, Callable[[User], bool]]] = {}
DAILY = Decimal("25")
CONCURRENT = 2


def generation(db: Session, submission: Submission, version: uuid.UUID) -> str:
    org, case = submission.organisation_id, submission.id
    values: list[Any] = [
        org,
        case,
        version,
        submission.lines,
        submission.dropped_lines,
        submission.stage,
        submission.assigned_underwriter_id,
        submission.originating_email,
        submission.insured_id,
        submission.requested_coverage,
    ]
    for row in db.execute(
        select(
            Document.id,
            Document.type,
            Document.filename,
            Document.storage_key,
            Document.page_count,
            Document.sha256,
        )
        .where(Document.organisation_id == org, Document.submission_id == case)
        .order_by(Document.id)
    ):
        if get_settings().installed_org:
            storage.verified(storage.get_store(), row.storage_key, row.sha256)
        values.append(tuple(row))
    for query in (
        select(DocumentPage.document_id, DocumentPage.page_number, DocumentPage.text)
        .join(Document, Document.id == DocumentPage.document_id)
        .where(
            DocumentPage.organisation_id == org,
            Document.organisation_id == org,
            Document.submission_id == case,
        )
        .order_by(DocumentPage.document_id, DocumentPage.page_number),
        select(Fact.id, Fact.field, Fact.value, Fact.status, Fact.updated_at)
        .where(Fact.organisation_id == org, Fact.submission_id == case)
        .order_by(Fact.id),
        select(SkillFile.id, SkillFile.path, SkillFile.content)
        .where(SkillFile.organisation_id == org, SkillFile.version_id == version)
        .order_by(SkillFile.id),
    ):
        values.extend(tuple(row) for row in db.execute(query))
    return hashlib.sha256(json.dumps(values, sort_keys=True, default=str).encode()).hexdigest()


def scope(run: AgentRun, user: User, route: str) -> dict[str, Any]:
    return {
        "operation": "file-review",
        "organisation": str(run.organisation_id),
        "case": str(run.submission_id),
        "user": str(user.id),
        "roles": sorted(user.role_keys),
        "agent": str(run.agent),
        "input": run.input_digest,
        "route": route,
        "cap": str(run.run_cap),
        "daily": str(DAILY),
        "concurrent": CONCURRENT,
        "attest": ["permitted-pages", "custody", "retention", "egress", "hard-quota"],
    }


def reserve(db: Session, org: uuid.UUID, cap: Decimal) -> None:
    # An organisation-wide total must include runs outside the caller's case list.
    db.execute(select(func.pg_advisory_xact_lock(func.hashtext("review-budget-" + str(org)))))
    table = AgentRun.__table__.alias()
    rows = db.execute(
        select(table.c.status, table.c.run_cap, table.c.list_cost).where(
            table.c.organisation_id == org,
            (table.c.requested_at >= datetime.now(UTC) - timedelta(days=1))
            | (table.c.status == AgentRunStatus.WORKING),
        )
    )
    held, active = cap, 0
    for status, limit, used in rows:
        active += status == AgentRunStatus.WORKING
        held += max(limit, used or Decimal(0))
    if active >= CONCURRENT or held > DAILY:
        raise Refused("The review allowance is reserved or exhausted")


def bind(db: Session, run: AgentRun, user: User, route: str) -> None:
    if not get_settings().installed_org:
        return
    token = db.info.get("caller_session")
    check = db.info.get("caller_check")
    approval = db.info.get("review_approval", "")
    expected = scope(run, user, route)
    if not token or (get_settings().auth_mode == "databricks" and not check):
        raise Refused("A current delegated session is required")
    subject = user.external_subject
    claims = assurance.verify(
        expected, trust=os.environ.get("WORKBENCH_TRUST", ""), approval=approval
    )
    expiry = min(time.time() + 600, claims["expires"])
    person = user.id
    org = user.organisation_id

    def current(caller: User) -> bool:
        return bool(
            subject
            and subject == caller.external_subject
            and sorted(caller.role_keys) == expected["roles"]
            and tokens.current(token)
            and tokens.read_token(token, touch=False) == (person, org)
            and (check is None or check())
            and assurance.verify(
                expected, trust=os.environ.get("WORKBENCH_TRUST", ""), approval=approval
            )
        )

    if not current(user):
        raise Refused("Review authority has ended")
    with _lock:
        for key in [key for key, grant in _sessions.items() if grant[0] <= time.time()]:
            del _sessions[key]
        _sessions[run.id] = (expiry, current)


def active(run: AgentRun, caller: User) -> bool:
    if not get_settings().installed_org:
        return True
    with _lock:
        grant = _sessions.get(run.id)
    try:
        return bool(grant and grant[0] > time.time() and grant[1](caller))
    except Exception:
        return False


def release(run_id: uuid.UUID) -> None:
    with _lock:
        _sessions.pop(run_id, None)
