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

from app import activity, assurance, storage
from app.auth import tokens
from app.config import get_settings
from app.enums import ActorType, AgentRunStatus
from app.installation.base import Refused
from app.models import (
    ActivityEvent,
    AgentRun,
    Document,
    DocumentPage,
    Fact,
    Loss,
    LossPeriod,
    SkillFile,
    Submission,
    User,
)

_lock = threading.Lock()
_sessions: dict[uuid.UUID, tuple[float, Callable[[User], bool]]] = {}
_decisions: dict[uuid.UUID, tuple[float, str]] = {}
DAILY = Decimal("25")
CONCURRENT = 2


def generation(
    db: Session, submission: Submission, version: uuid.UUID, *, originals: bool = True
) -> str:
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
        submission.attention,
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
        if originals and get_settings().installed_org:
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
        select(Loss.__table__)
        .where(Loss.organisation_id == org, Loss.submission_id == case)
        .order_by(Loss.id),
        select(LossPeriod.__table__)
        .where(LossPeriod.organisation_id == org, LossPeriod.submission_id == case)
        .order_by(LossPeriod.id),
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


def _reference(value: object) -> str:
    return hashlib.sha256(assurance.canonical(value)).hexdigest()


def _consume(db: Session, run: AgentRun, claims: dict[str, Any]) -> None:
    # The receipt must survive removal of the case without retaining its contents.
    org = run.organisation_id
    receipt = uuid.UUID(hex=_reference(claims)[:32])
    ledger = ActivityEvent.__table__.alias()
    if db.scalar(
        select(ledger.c.id)
        .where(
            ledger.c.organisation_id == org,
            ledger.c.action == "review.reserved",
            ledger.c.subject_id == receipt,
        )
        .limit(1)
    ):
        raise Refused("This review approval was already used")
    activity.record(
        db,
        organisation_id=org,
        action="review.reserved",
        subject_type="review_authorization",
        subject_id=receipt,
        actor_type=ActorType.SYSTEM,
        actor_label="Review allowance",
        summary="Reserved the approved review allowance",
        details={
            "run": _reference(str(run.id)),
            "cap": str(run.run_cap),
            "route": _reference(claims["scope"]["route"]),
        },
    )
    db.flush()


def reserve(db: Session, org: uuid.UUID, cap: Decimal) -> None:
    # An organisation-wide total must include runs outside the caller's case list.
    db.execute(select(func.pg_advisory_xact_lock(func.hashtext("review-budget-" + str(org)))))
    table = AgentRun.__table__.alias()
    ledger = ActivityEvent.__table__.alias()
    since = datetime.now(UTC) - timedelta(days=1)
    amounts = {
        entry["run"]: Decimal(entry["cap"])
        for entry in db.scalars(
            select(ledger.c.details).where(
                ledger.c.organisation_id == org,
                ledger.c.action == "review.reserved",
                ledger.c.occurred_at >= since,
            )
        )
    }
    rows = db.execute(
        select(table.c.id, table.c.status, table.c.run_cap, table.c.list_cost).where(
            table.c.organisation_id == org,
            (table.c.requested_at >= since) | (table.c.status == AgentRunStatus.WORKING),
        )
    )
    active = 0
    for identifier, status, limit, used in rows:
        active += status == AgentRunStatus.WORKING
        ref = _reference(str(identifier))
        amounts[ref] = max(amounts.get(ref, Decimal(0)), limit, used or Decimal(0))
    if active >= CONCURRENT or sum(amounts.values(), cap) > DAILY:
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
            and caller.is_active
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
    _consume(db, run, claims)
    with _lock:
        for key in [key for key, grant in _sessions.items() if grant[0] <= time.time()]:
            del _sessions[key]
        _sessions[run.id] = (expiry, current)
        for key in [key for key, grant in _decisions.items() if grant[0] <= time.time()]:
            del _decisions[key]
        _decisions[run.id] = (expiry, _binding(user, token))


def _binding(user: User, token: str) -> str:
    # No credential survives the worker. Restart, trust rotation and re-login all
    # require a new signed review, even for a person with the same account.
    return _reference(
        [
            str(user.organisation_id),
            str(user.id),
            user.external_subject,
            sorted(user.role_keys),
            tokens.key(token).hex(),
            os.environ.get("WORKBENCH_TRUST", ""),
        ]
    )


def may_accept(db: Session, run: AgentRun, user: User) -> bool:
    if not get_settings().installed_org:
        return True
    from app.auth.deps import assigned

    token = db.info.get("caller_session")
    check = db.info.get("caller_check")
    with _lock:
        grant = _decisions.get(run.id)
    try:
        return bool(
            grant
            and token
            and user.is_active
            and user.id == run.requested_by_user_id
            and grant[1] == _binding(user, token)
            and assigned(db, user)
            and (check() if check is not None else get_settings().auth_mode == "gateway")
            and tokens.current(token)
            and tokens.read_token(token, touch=False) == (user.id, user.organisation_id)
            and grant[0] > time.time()
        )
    except Exception:
        return False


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
