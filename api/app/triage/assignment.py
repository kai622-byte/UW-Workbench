"""Assignment rules (depth contract DP7): the underwriting manager's ordered list.

Each rule names any of a line, an industry segment, an industry type, a state and a
broker (each may be left open, meaning any), and gives one underwriter or a team taken
in turn. When a submission with no underwriter is triaged, the first active rule that
matches assigns it, and the log names the rule. A manager can always reassign by hand.
Assigning moves no stage, and a change to the list needs no approval: it is logged.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import delete, func, null, select
from sqlalchemy.orm import Session

from app import activity
from app.enums import ActorType, Line
from app.models import ActivityEvent, AssignmentRule, Broker, IndustryType, Submission, User
from app.queue.shapes import underwriters
from app.rules.values import LINE_LABELS

ACTOR = "Assignment rules"
ASSIGNED = "submission.assigned"
RULES_CHANGED = "assignment.rules_changed"
MAX_RULES = 50


class Refused(ValueError):
    """Why a list of assignment rules cannot be kept, in words for the manager."""


@dataclass
class RuleIn:
    line: Line | None = None
    industry_segment: str | None = None
    industry_type_key: str | None = None
    state: str | None = None
    broker_id: uuid.UUID | None = None
    assign_to_user_id: uuid.UUID | None = None
    team: list[uuid.UUID] | None = None
    active: bool = True


def rules(db: Session, organisation_id: uuid.UUID) -> list[AssignmentRule]:
    """The list in order."""
    return list(
        db.scalars(
            select(AssignmentRule)
            .where(AssignmentRule.organisation_id == organisation_id)
            .order_by(AssignmentRule.ordinal)
        )
    )


def _clean(text: str | None) -> str | None:
    value = (text or "").strip()
    return value or None


def replace(db: Session, user: User, wanted: list[RuleIn]) -> list[AssignmentRule]:
    """Keep `wanted` as the organisation's list, in that order. Logged with the list
    before and after. Refuses a rule with no underwriter, or one who is not an active
    underwriter of this organisation."""
    org = user.organisation_id
    if len(wanted) > MAX_RULES:
        raise Refused(f"At most {MAX_RULES} assignment rules")
    active_ids = {u.id for u in underwriters(db, org)}
    brokers = set(db.scalars(select(Broker.id).where(Broker.organisation_id == org)))
    types = set(db.scalars(select(IndustryType.key).where(IndustryType.organisation_id == org)))
    for n, item in enumerate(wanted, start=1):
        team = list(dict.fromkeys(item.team or []))
        if bool(item.assign_to_user_id) == bool(team):
            raise Refused(f"Rule {n}: give one underwriter or a team")
        for person in [item.assign_to_user_id, *team]:
            if person is not None and person not in active_ids:
                raise Refused(f"Rule {n}: everyone assigned must be an active underwriter")
        if item.broker_id is not None and item.broker_id not in brokers:
            raise Refused(f"Rule {n}: unknown broker")
        key = _clean(item.industry_type_key)
        if key is not None and key not in types:
            raise Refused(f"Rule {n}: unknown industry type")
        state = _clean(item.state)
        if state is not None and (len(state) != 2 or not state.isalpha()):
            raise Refused(f"Rule {n}: a state is two letters")
    before = [describe(db, r) for r in rules(db, org)]
    db.execute(delete(AssignmentRule).where(AssignmentRule.organisation_id == org))
    db.flush()
    kept: list[AssignmentRule] = []
    for n, item in enumerate(wanted, start=1):
        members = [str(x) for x in dict.fromkeys(item.team or [])]
        rule = AssignmentRule(
            id=uuid.uuid4(),
            organisation_id=org,
            ordinal=n,
            line=item.line,
            industry_segment=_clean(item.industry_segment),
            industry_type_key=_clean(item.industry_type_key),
            state=(_clean(item.state) or "").upper() or None,
            broker_id=item.broker_id,
            assign_to_user_id=item.assign_to_user_id if not members else None,
            # SQL NULL, not JSON null: the check wants one underwriter or a team.
            team=members or null(),
            active=item.active,
            changed_by_user_id=user.id,
        )
        db.add(rule)
        kept.append(rule)
    db.flush()
    after = [describe(db, r) for r in kept]
    activity.record(
        db,
        organisation_id=org,
        action=RULES_CHANGED,
        subject_type="organisation",
        subject_id=org,
        summary=f"Changed the assignment rules: {len(after)} in the list",
        user=user,
        details={"before": before, "after": after},
    )
    return kept


# -- in words ------------------------------------------------------------------------------


def _names(db: Session, ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not ids:
        return {}
    return {u.id: u.name for u in db.scalars(select(User).where(User.id.in_(ids)))}


def describe(db: Session, rule: AssignmentRule) -> str:
    """A rule in plain words, written by code: "Rule 2: Commercial auto, broker Lakeside
    Risk, in TX → a team taken in turn: A, B"."""
    parts: list[str] = []
    if rule.line:
        parts.append(LINE_LABELS[Line(rule.line).value])
    if rule.industry_segment:
        parts.append(f"segment {rule.industry_segment}")
    if rule.industry_type_key:
        name = db.scalar(
            select(IndustryType.name).where(
                IndustryType.organisation_id == rule.organisation_id,
                IndustryType.key == rule.industry_type_key,
            )
        )
        parts.append(f"industry type {name or rule.industry_type_key}")
    if rule.state:
        parts.append(f"in {rule.state}")
    if rule.broker_id:
        broker = db.get(Broker, rule.broker_id)
        parts.append(f"broker {broker.name if broker else 'unknown'}")
    when = ", ".join(parts) if parts else "Any submission"
    team = [uuid.UUID(x) for x in rule.team or []]
    names = _names(db, [*team, *([rule.assign_to_user_id] if rule.assign_to_user_id else [])])
    if team:
        to = "a team taken in turn: " + ", ".join(names.get(x, "unknown") for x in team)
    else:
        to = names.get(rule.assign_to_user_id, "unknown") if rule.assign_to_user_id else "nobody"
    off = "" if rule.active else " (off)"
    return f"Rule {rule.ordinal}: {when} → {to}{off}"


# -- assigning -----------------------------------------------------------------------------


def _facts_of(factors: dict[str, Any]) -> tuple[str | None, str | None, dict[str, str | None]]:
    """The industry type, segment and each scored line's governing state, from a score."""
    industry = factors.get("industry") or {}
    states = {row["line"]: row.get("governing_state") for row in factors.get("lines", [])}
    return industry.get("key"), industry.get("segment"), states


def matches(rule: AssignmentRule, submission: Submission, factors: dict[str, Any]) -> bool:
    """Whether every criterion the rule names holds. A value the submission lacks does not
    match a rule that names it (missing is not a match)."""
    if rule.broker_id and rule.broker_id != submission.broker_id:
        return False
    type_key, segment, states = _facts_of(factors)
    if rule.industry_type_key and rule.industry_type_key != type_key:
        return False
    if rule.industry_segment and (segment or "").lower() != rule.industry_segment.lower():
        return False
    lines = [x for x in states if x not in submission.dropped]
    if rule.line:
        lines = [x for x in lines if x == Line(rule.line).value]
        if not lines:
            return False
    if rule.state:
        return any((states.get(x) or "").upper() == rule.state for x in lines)
    return True


def team_key(rule: AssignmentRule) -> str:
    """The team, whatever rule names it: saving the list again keeps its turn."""
    return ",".join(sorted(rule.team or []))


def _turns_taken(db: Session, rule: AssignmentRule) -> int:
    """How many submissions rules have assigned to this team, so it is taken in turn."""
    return int(
        db.scalar(
            select(func.count())
            .select_from(ActivityEvent)
            .where(
                ActivityEvent.organisation_id == rule.organisation_id,
                ActivityEvent.action == ASSIGNED,
                ActivityEvent.details["team"].astext == team_key(rule),
            )
        )
        or 0
    )


def _assignee(db: Session, rule: AssignmentRule, active: dict[uuid.UUID, User]) -> User | None:
    if rule.assign_to_user_id:
        return active.get(rule.assign_to_user_id)
    team = [active[uuid.UUID(x)] for x in rule.team or [] if uuid.UUID(x) in active]
    if not team:
        return None
    return team[_turns_taken(db, rule) % len(team)]


def assign_by_rules(
    db: Session, submission: Submission, factors: dict[str, Any]
) -> AssignmentRule | None:
    """Assign an unassigned submission by the first active rule that matches, logged with
    the rule. A submission already assigned is left alone. Returns the rule used."""
    if submission.assigned_underwriter_id is not None:
        return None
    org = submission.organisation_id
    active = {u.id: u for u in underwriters(db, org)}
    # One assignment at a time per organisation, so two triages cannot take the same turn.
    db.execute(select(func.pg_advisory_xact_lock(func.hashtext(f"assignment:{org}"))))
    for rule in rules(db, org):
        if not rule.active or not matches(rule, submission, factors):
            continue
        person = _assignee(db, rule, active)
        if person is None:
            continue  # nobody in it can take work now: the next rule may
        submission.assigned_underwriter_id = person.id
        activity.record(
            db,
            organisation_id=org,
            action=ASSIGNED,
            subject_type="submission",
            subject_id=submission.id,
            submission_id=submission.id,
            summary=f"Assigned to {person.name} by assignment rule {rule.ordinal}",
            actor_type=ActorType.SYSTEM,
            actor_label=ACTOR,
            details={
                "from_user_id": None,
                "to_user_id": str(person.id),
                "rule_id": str(rule.id),
                "rule_ordinal": rule.ordinal,
                "rule": describe(db, rule),
                "team": team_key(rule) if rule.team else None,
            },
        )
        db.flush()
        return rule
    return None


def assigned_by(db: Session, submission: Submission) -> dict[str, Any] | None:
    """The rule that assigned the submission to its current underwriter, if one did."""
    if submission.assigned_underwriter_id is None:
        return None
    entry = db.scalar(
        select(ActivityEvent)
        .where(
            ActivityEvent.organisation_id == submission.organisation_id,
            ActivityEvent.submission_id == submission.id,
            ActivityEvent.action.in_((ASSIGNED, "submission.unassigned")),
        )
        .order_by(ActivityEvent.occurred_at.desc(), ActivityEvent.id.desc())
        .limit(1)
    )
    if entry is None or not (entry.details or {}).get("rule_id"):
        return None
    if entry.details.get("to_user_id") != str(submission.assigned_underwriter_id):
        return None
    return {
        "rule_ordinal": entry.details.get("rule_ordinal"),
        "rule": entry.details.get("rule"),
        "at": entry.occurred_at.isoformat(),
    }
