"""The evaluator: one run of a version's rules on a submission (contract section 5).

Rule evaluation has one owner, this module; every other lane calls `evaluate`. It
writes one `rule_evaluation` and a `rule_result` per rule:

- each condition is true, false or unknown (its field should be there and is not);
- on one record: any condition false, the rule did not fire; all true, it fired;
  otherwise it could not be evaluated, with its missing fields;
- over repeating records: fired if it fired on any (naming every one), otherwise could
  not be evaluated if it could not be on any, otherwise did not fire;
- a rule about a line the submission does not request is not applicable, and so is a
  rule on vehicles without commercial auto, on an exposure without its line, on an
  underlying policy without excess, and on a location (property, or the general liability
  it names) or building without its line; records that should be there and are not make
  it "could not be evaluated". A record a person removed is not tested.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app import activity
from app.enums import (
    ActorType,
    ConfigKind,
    Decision,
    EvaluationKind,
    EvaluationTrigger,
    Line,
    RuleResultKind,
    RuleSubject,
    VersionStatus,
)
from app.fact_reads import SubmissionFacts
from app.models import ConfigVersion, Rule, RuleEvaluation, RuleResult, Submission, User
from app.rules.catalogue import SUBJECT_LINE, CatalogueField
from app.rules.values import Read, Reader, Subject
from app.rules.vocabulary import Vocabulary, vocabulary

# The records a rule on each kind needs, named as a missing field when there are none.
RECORDS_MISSING: dict[RuleSubject, str] = {
    RuleSubject.VEHICLE_GROUP: "vehicles",
    RuleSubject.VEHICLE: "vehicle_list",
    RuleSubject.EXPOSURE: "exposures",
    RuleSubject.LOCATION: "locations",
    RuleSubject.BUILDING: "buildings",
    RuleSubject.CLAIM: "loss_runs",
    RuleSubject.UNDERLYING_POLICY: "underlying",
    RuleSubject.NAMED_INSURED: "named_insureds",
}

_KINDS = {
    ConfigKind.APPETITE_RULES: EvaluationKind.APPETITE_RULES,
    ConfigKind.ENDORSEMENT_RULES: EvaluationKind.ENDORSEMENT_RULES,
    ConfigKind.PLAYBOOK: EvaluationKind.PLAYBOOK_RULES,
}


RUNNABLE = (VersionStatus.APPROVED, VersionStatus.SUPERSEDED)


class NotRules(ValueError):
    """The version holds no rules to evaluate (score settings)."""


@dataclass
class Outcome:
    result: RuleResultKind
    subjects: list[dict[str, Any]] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    facts: list[dict[str, Any]] = field(default_factory=list)


def _typed(found: CatalogueField | None, value: Any) -> Any:
    """A value as the type the field compares in: text ignores case."""
    if value is None:
        return None
    kind = found.kind if found else "text"
    if kind in ("number", "money"):
        return Decimal(str(value))
    if kind == "date":
        return value if isinstance(value, date) else date.fromisoformat(str(value))
    if kind == "yes_no":
        return bool(value)
    return str(value).casefold()


def condition_holds(
    found: CatalogueField | None, comparison: str, expected: Any, read: Read
) -> bool | None:
    """True, false, or None for unknown (the value should be there and is not)."""
    if comparison == "is_missing":
        return read.missing
    if read.missing:
        return None
    actual = _typed(found, read.value)
    if comparison in ("is_one_of", "is_not_one_of"):
        options = [_typed(found, x) for x in (expected or [])]
        inside = actual in options
        return inside if comparison == "is_one_of" else not inside
    wanted = _typed(found, expected)
    if comparison == "equals":
        return bool(actual == wanted)
    if comparison == "is_not":
        return bool(actual != wanted)
    if comparison == "greater_than":
        return bool(actual > wanted)
    if comparison == "less_than":
        return bool(actual < wanted)
    raise ValueError(f"unknown comparison {comparison!r}")


def _on_record(rule: Rule, subject: Subject, reader: Reader, vocab: Vocabulary) -> Outcome:
    holds: list[bool | None] = []
    missing: list[str] = []
    facts: list[dict[str, Any]] = []
    for condition in rule.conditions:
        key = condition["field"]
        found = vocab.fields.get(key)
        if not vocab.is_active(key):
            # A field not yet active is never evaluated.
            holds.append(None)
            missing.append(key)
            continue
        read = reader.read(subject, key)
        facts += read.facts
        result = condition_holds(found, condition["is"], condition.get("value"), read)
        holds.append(result)
        if result is None:
            missing.append(key)
    if any(h is False for h in holds):
        return Outcome(RuleResultKind.DID_NOT_FIRE, facts=facts)
    if all(h is True for h in holds):
        return Outcome(RuleResultKind.FIRED, [subject.as_json()], facts=facts)
    return Outcome(RuleResultKind.COULD_NOT_EVALUATE, missing=missing, facts=facts)


def _requested(reader: Reader, line: Line) -> bool:
    return line in reader.lines()


def run_rule(rule: Rule, reader: Reader, vocab: Vocabulary) -> Outcome:
    """What one rule says about the submission `reader` reads."""
    kind = RuleSubject(rule.applies_to)
    line = Line(rule.line) if rule.line else SUBJECT_LINE.get(kind)
    if line is not None and not _requested(reader, line):
        return Outcome(RuleResultKind.NOT_APPLICABLE)
    subjects = reader.subjects(kind, line)
    if not subjects:
        if kind == RuleSubject.CLAIM and reader.has_loss_runs(line):
            return Outcome(RuleResultKind.DID_NOT_FIRE)  # loss runs with no claims
        return Outcome(RuleResultKind.COULD_NOT_EVALUATE, missing=[RECORDS_MISSING[kind]])
    outcomes = [_on_record(rule, subject, reader, vocab) for subject in subjects]
    facts = _unique([f for o in outcomes for f in o.facts])
    fired = [s for o in outcomes if o.result == RuleResultKind.FIRED for s in o.subjects]
    if fired:
        return Outcome(RuleResultKind.FIRED, fired, facts=facts)
    unknown = [o for o in outcomes if o.result == RuleResultKind.COULD_NOT_EVALUATE]
    if unknown:
        missing = list(dict.fromkeys(m for o in unknown for m in o.missing))
        return Outcome(RuleResultKind.COULD_NOT_EVALUATE, missing=missing, facts=facts)
    return Outcome(RuleResultKind.DID_NOT_FIRE, facts=facts)


def _unique(facts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: dict[tuple[str, str, str], dict[str, Any]] = {}
    for fact in facts:
        seen.setdefault((fact["subject_type"], fact["subject_id"], fact["field"]), fact)
    return list(seen.values())


def evaluate(
    db: Session,
    submission: Submission,
    version: ConfigVersion,
    trigger: EvaluationTrigger,
    user: User | None = None,
) -> RuleEvaluation:
    evaluation, _ = evaluate_with_results(db, submission, version, trigger, user)
    return evaluation


def evaluate_with_results(
    db: Session,
    submission: Submission,
    version: ConfigVersion,
    trigger: EvaluationTrigger,
    user: User | None = None,
    *,
    facts: SubmissionFacts | None = None,
) -> tuple[RuleEvaluation, list[RuleResult]]:
    """Run `version`'s confirmed rules on `submission` and keep the run as the current one
    of its kind; earlier runs are kept. Only an approved (or, for a re-run, superseded)
    version runs. Logged."""
    if version.kind not in _KINDS:
        raise NotRules(f"A {version.kind} version holds no rules")
    if version.organisation_id != submission.organisation_id:
        raise ValueError("The version belongs to another organisation")
    if version.status not in RUNNABLE:
        # Only an approved version applies; a re-run may keep the superseded one the
        # submission was triaged under (plan section 10). A draft never applies.
        raise NotRules(f"Version {version.number} is {version.status}; only an approved one runs")
    kind = _KINDS[ConfigKind(version.kind)]
    vocab = vocabulary(db, submission.organisation_id, version)
    reader = Reader(
        db, submission, version if version.kind == ConfigKind.APPETITE_RULES else None, facts=facts
    )
    rules = db.scalars(
        select(Rule)
        .where(
            Rule.organisation_id == submission.organisation_id,
            Rule.version_id == version.id,
            Rule.decision == Decision.CONFIRMED,
        )
        .order_by(Rule.ordinal)
    ).all()

    db.execute(
        update(RuleEvaluation)
        .where(
            RuleEvaluation.organisation_id == submission.organisation_id,
            RuleEvaluation.submission_id == submission.id,
            RuleEvaluation.kind == kind,
            RuleEvaluation.is_current.is_(True),
        )
        .values(is_current=False)
    )
    evaluation = RuleEvaluation(
        id=uuid.uuid4(),
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        version_id=version.id,
        kind=kind,
        trigger=trigger,
        triggered_by_user_id=user.id if user else None,
        is_current=True,
    )
    db.add(evaluation)
    db.flush()
    results: list[RuleResult] = []
    counts: dict[str, int] = {}
    for rule in rules:
        outcome = run_rule(rule, reader, vocab)
        counts[outcome.result.value] = counts.get(outcome.result.value, 0) + 1
        results.append(
            RuleResult(
                organisation_id=submission.organisation_id,
                evaluation_id=evaluation.id,
                rule_id=rule.id,
                result=outcome.result,
                subjects=outcome.subjects,
                missing_fields=outcome.missing,
                facts_read=outcome.facts,
            )
        )
    db.add_all(results)
    db.flush()
    what = {
        EvaluationKind.APPETITE_RULES: "appetite rules",
        EvaluationKind.ENDORSEMENT_RULES: "endorsement rules",
        EvaluationKind.PLAYBOOK_RULES: "playbook rules",
    }[kind]
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="rules.evaluated",
        subject_type="rule_evaluation",
        subject_id=evaluation.id,
        submission_id=submission.id,
        summary=(
            f"Ran the {what} of version {version.number}: {counts.get('fired', 0)} fired, "
            f"{counts.get('could_not_evaluate', 0)} could not be evaluated"
        ),
        user=user,
        actor_type=None if user else ActorType.SYSTEM,
        actor_label=None if user else "Rules",
        details={"version_id": str(version.id), "trigger": trigger.value, "counts": counts},
    )
    return evaluation, results


def current_evaluation(
    db: Session, submission: Submission, kind: EvaluationKind
) -> RuleEvaluation | None:
    found: RuleEvaluation | None = db.scalar(
        select(RuleEvaluation).where(
            RuleEvaluation.submission_id == submission.id,
            RuleEvaluation.kind == kind,
            RuleEvaluation.is_current.is_(True),
        )
    )
    return found
