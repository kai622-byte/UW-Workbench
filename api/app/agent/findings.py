"""An agent's findings: written after the checks, retired by a later finished run, marked
out of date when a fact they cite changes, hidden and shown by a person (depth contract
17, A12, A16, A17). Read by no rule, no score and no summary."""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app import activity
from app.agent import checks
from app.agent.ledger import Ledger
from app.enums import ActorType, AgentFindingKind, AgentRunStatus, Line
from app.models import AgentFinding, AgentRun, Fact, Submission, User

# A side's label names its source and what it holds; it never words a decision or a
# step to take: a decline is suggested only by the appetite
# guide's rules. "Declined" in the past, as a fact about the file's history, is allowed.
MAX_LABEL = 120
DECIDING = re.compile(
    r"\b(?:recommend\w*|suggest\w*|decline|accept|reject|approve|refer|"
    r"do not (?:write|quote|bind|accept|renew)|"
    r"should (?:not )?(?:be )?(?:declined|accepted|written|referred|bound|renewed))\b",
    re.IGNORECASE,
)
LABEL_REFUSED = (
    "A side's label names its source and what it holds, in a few plain words, never a "
    "decision or a step to take: a decline is suggested only by the appetite guide's rules"
)


class Refused(ValueError):
    """A finding that cannot be recorded or changed, in words."""


def record(
    db: Session,
    run: AgentRun,
    ledger: Ledger,
    given: dict[str, Any],
    model: str,
) -> tuple[AgentFinding, list[checks.Side]]:
    """`record_finding`: every side checked against what the run was given; the finding
    is the weakest of its sides and is kept whatever it is."""
    try:
        kind = AgentFindingKind(str(given.get("kind") or ""))
    except ValueError:
        raise Refused(
            f"The kind is one of {', '.join(k.value for k in AgentFindingKind)}"
        ) from None
    line: Line | None = None
    if given.get("line"):
        try:
            line = Line(str(given["line"]))
        except ValueError:
            raise Refused(f"No line {given['line']!r}") from None
    statement = str(given.get("statement") or "").strip()
    raw_sides = given.get("sides") or []
    if not statement:
        raise Refused("A finding needs one sentence")
    if not isinstance(raw_sides, list) or len(raw_sides) < 2:
        raise Refused("A finding sets two or more sides against each other")
    for side in raw_sides:
        label = str((side.get("label") if isinstance(side, dict) else "") or "")
        if len(label) > MAX_LABEL or DECIDING.search(label):
            raise Refused(LABEL_REFUSED)
    sides = [
        checks.check_side(db, run.organisation_id, ledger, side if isinstance(side, dict) else {})
        for side in raw_sides
    ]
    field = str(given.get("field") or "").strip()[:200] or None
    finding = AgentFinding(
        organisation_id=run.organisation_id,
        run_id=run.id,
        submission_id=run.submission_id,
        kind=kind,
        is_current=run.input_digest is None,
        line=line,
        field=field,
        sides=[side.stored() for side in sides],
        statement=statement,
        evidence=checks.weakest([side.evidence for side in sides]),
        stale_since=datetime.now(UTC)
        if any(side.source.get("changed_since_read") for side in sides)
        else None,
    )
    if ledger.pending is not None:
        ledger.pending.append(finding)
    else:
        save(db, run, finding, model)
    return finding, sides


def save(db: Session, run: AgentRun, finding: AgentFinding, model: str) -> None:
    db.add(finding)
    db.flush()
    activity.record(
        db,
        organisation_id=run.organisation_id,
        action="agent.finding_recorded",
        subject_type="agent_finding",
        subject_id=finding.id,
        submission_id=run.submission_id,
        summary=(
            f"The {run.agent} agent recorded a finding "
            f"({finding.kind.value}, {finding.evidence.value})"
        ),
        actor_type=ActorType.MODEL,
        actor_label=model[:100],
        details={"run_id": str(run.id), "started_by": str(run.requested_by_user_id)},
    )


def retire_earlier(db: Session, run: AgentRun) -> int:
    """A run that finished retires the findings of the same agent's earlier runs on the
    submission; they are kept (A16, amendment point 2). A run that failed or stopped at
    its cap retires nothing."""
    if run.status != AgentRunStatus.FINISHED or (run.input_digest and not run.accepted_at):
        return 0
    earlier = select(AgentRun.id).where(
        AgentRun.submission_id == run.submission_id,
        AgentRun.agent == run.agent,
        AgentRun.requested_at < run.requested_at,
    )
    result = db.execute(
        update(AgentFinding)
        .where(
            AgentFinding.submission_id == run.submission_id,
            AgentFinding.run_id.in_(earlier),
            AgentFinding.is_current.is_(True),
        )
        .values(is_current=False)
    )
    return int(result.rowcount or 0)  # type: ignore[attr-defined]


def on_facts(db: Session, submission: Submission, changes: list[Any]) -> None:
    """A fact a current finding cites changed: the finding is out of date (A16). Never
    reversed by itself; a person reads it again."""
    changed = {(c.subject_type, c.subject_id, c.field) for c in changes if c.value_changed}
    if not changed:
        return
    changed_records = {(subject_type, subject_id) for subject_type, subject_id, _ in changed}
    facts = {
        fact.id: (fact.subject_type, fact.subject_id, fact.field)
        for fact in db.scalars(
            select(Fact).where(
                Fact.submission_id == submission.id,
                Fact.organisation_id == submission.organisation_id,
            )
        )
    }
    now = datetime.now(UTC)
    fields = {f"{c.subject_type}.{c.field}" for c in changes if c.value_changed}
    # A renewal comparison's value (an E side): the value now, on this submission, or the
    # earlier one, when this is the earlier submission another finding compares with.
    for finding in db.scalars(
        select(AgentFinding).where(
            AgentFinding.organisation_id == submission.organisation_id,
            AgentFinding.is_current.is_(True),
            AgentFinding.stale_since.is_(None),
            or_(
                AgentFinding.submission_id == submission.id,
                AgentFinding.sides.contains(
                    [{"source": {"earlier_submission_id": str(submission.id)}}]
                ),
            ),
        )
    ):
        if any(
            side.get("source", {}).get("kind") == "earlier"
            and side["source"].get("field") in fields
            for side in finding.sides
        ):
            finding.stale_since = now
    for finding in db.scalars(
        select(AgentFinding).where(
            AgentFinding.submission_id == submission.id,
            AgentFinding.is_current.is_(True),
            AgentFinding.stale_since.is_(None),
        )
    ):
        cited = {
            uuid.UUID(side["source"]["record_id"])
            for side in finding.sides
            if side.get("source", {}).get("kind") == "fact" and side["source"].get("record_id")
        }
        # A claim or a loss run period (`get_losses`) is stale when any of its values
        # changes, whatever the part cited: a claim's policy year and incurred are worked
        # out from its other values.
        records = {
            (side["source"].get("subject_type"), uuid.UUID(side["source"]["record_id"]))
            for side in finding.sides
            if side.get("source", {}).get("kind") == "loss" and side["source"].get("record_id")
        }
        if any(facts.get(fact_id) in changed for fact_id in cited) or records & changed_records:
            finding.stale_since = now


def finding_of(db: Session, submission: Submission, finding_id: uuid.UUID) -> AgentFinding | None:
    finding = db.get(AgentFinding, finding_id)
    if (
        finding is None
        or finding.submission_id != submission.id
        or finding.organisation_id != submission.organisation_id
    ):
        return None
    return finding


def set_hidden(
    db: Session,
    submission: Submission,
    finding: AgentFinding,
    user: User,
    hidden: bool,
    reason: str | None,
) -> None:
    """Hide a finding with a reason, or show it again (A17). Logged; the finding is kept."""
    words = (reason or "").strip()
    if hidden and not words:
        raise Refused("A reason is required")
    if finding.hidden == hidden:
        raise Refused("The finding is already hidden" if hidden else "The finding is shown")
    finding.hidden = hidden
    finding.hidden_reason = words if hidden else None
    finding.hidden_by_user_id = user.id if hidden else None
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="agent.finding_hidden" if hidden else "agent.finding_shown",
        subject_type="agent_finding",
        subject_id=finding.id,
        submission_id=submission.id,
        summary=f"Hid a finding of the agent's: {words}"
        if hidden
        else "Showed a finding of the agent's again",
        user=user,
        details={"run_id": str(finding.run_id), **({"reason": words} if words else {})},
    )
