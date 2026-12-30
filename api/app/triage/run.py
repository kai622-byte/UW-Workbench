"""The triage run (contract section 3): on entering cleared, the current appetite rules
run through the rule evaluator, the three readings are worked out and kept, the values
they rested on are recorded (`decision_basis`), and the submission moves to triaged.
Triage waits, saying so, while the approved score settings are of the earlier structure.

- When a fact a rule read changes, triage runs again under the versions the submission
  was triaged under (plan section 10), and a new score is kept. A confirmation that
  leaves the value as it was runs it too, so reasons show "confirmed" (P19).
- A manager or the CUO re-scores one submission, or every open one, against the
  current versions.

Every run is safe to repeat and does only what is missing. Nothing here declines,
moves a submission on to review or sends anything: a person does.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import activity, decisions, listeners
from app.enums import (
    ActorType,
    ConfigKind,
    DecisionKind,
    EvaluationKind,
    EvaluationTrigger,
    ScoreState,
    Stage,
    Tier,
)
from app.fact_reads import SubmissionFacts
from app.models import BindModel, ConfigVersion, Fact, RuleResult, Score, Submission, User
from app.rules.evaluate import current_evaluation, evaluate_with_results
from app.rules.loader import current_version
from app.triage import assignment, tiers
from app.triage import bind_model as models
from app.triage import score as scoring
from app.triage import settings as score_settings
from app.triage.settings import Settings
from app.workflow import moves

ACTOR = "Triage"
WAITING = "triage_waiting"
# Stages where a score is kept up to date and can be worked out again.
SCORED_STAGES = (Stage.TRIAGED, Stage.IN_REVIEW)
STATE_WORDS = {
    ScoreState.SCORED: "scored",
    ScoreState.NEEDS_INFORMATION: "needs information",
    ScoreState.DECLINE_SUGGESTED: "decline suggested",
}


class NotReady(ValueError):
    """Triage cannot run yet: no approved appetite rules or score settings."""


def _lock(db: Session, submission: Submission) -> None:
    db.execute(select(Submission.id).where(Submission.id == submission.id).with_for_update())
    db.refresh(submission)


def _version(db: Session, organisation_id: uuid.UUID, version_id: uuid.UUID) -> ConfigVersion:
    """A version of this organisation's own, by id."""
    return db.scalars(
        select(ConfigVersion).where(
            ConfigVersion.id == version_id, ConfigVersion.organisation_id == organisation_id
        )
    ).one()


def current_versions(db: Session, organisation_id: uuid.UUID) -> tuple[ConfigVersion, Settings]:
    """The approved appetite rules and score settings; `NotReady` naming what is missing."""
    appetite = current_version(db, organisation_id, ConfigKind.APPETITE_RULES)
    settings = score_settings.current(db, organisation_id)
    missing = []
    if appetite is None:
        missing.append("approved appetite rules")
    if settings is None:
        missing.append("approved score settings")
    elif not settings.scorable:
        missing.append(
            f"approved score settings of the new structure (version {settings.number}, the one "
            "approved, is of the earlier structure)"
        )
    if missing:
        raise NotReady("Triage waits for " + " and ".join(missing))
    assert appetite is not None and settings is not None
    return appetite, settings


def describe(score: Score) -> str:
    """A score in a few words, for the log: "Scored 63, Preferred"."""
    if score.state == ScoreState.SCORED:
        head = f"Scored {scoring.whole(score.value)}"
    elif score.state == ScoreState.DECLINE_SUGGESTED:
        head = "Decline suggested"
    else:
        missing = [m["label"] for m in (score.factors or {}).get("missing", [])][:3]
        head = "Needs information" + (f": {', '.join(missing)}" if missing else "")
    return head if score.tier == Tier.NONE else f"{head}, {tiers.word(score.tier)}"


def score_submission(
    db: Session,
    submission: Submission,
    *,
    trigger: EvaluationTrigger,
    appetite: ConfigVersion,
    settings: Settings,
    user: User | None = None,
    as_of: date | None = None,
    playbook: ConfigVersion | None = None,
    bind_model: tuple[ConfigVersion, BindModel] | None = None,
) -> Score:
    """Run `appetite`'s rules on `submission`, and `playbook`'s when there is one, work
    out the score under `settings`, keep it and record the values it rested on. Logged
    as `user`, or as triage."""
    # Share only the input rows. The playbook and appetite guide resolve industry
    # under their own versions, and each reader keeps its own calculated values.
    facts = SubmissionFacts.load(
        db,
        submission,
        Fact.value,
        Fact.source_type,
        Fact.provider,
        Fact.estimated,
        Fact.updated_at,
        Fact.created_at,
    )
    evaluation, results = evaluate_with_results(
        db, submission, appetite, trigger, user, facts=facts
    )
    read_playbook = None
    if playbook is not None:
        _, flags = evaluate_with_results(db, submission, playbook, trigger, user, facts=facts)
        read_playbook = scoring.Playbook(playbook, flags)
    worked = scoring.work_out_from(
        db,
        submission,
        appetite,
        results,
        settings,
        as_of=as_of,
        playbook=read_playbook,
        bind_model=bind_model,
        source=facts,
    )
    score = scoring.store(db, submission, evaluation, settings, worked)
    decisions.record_basis(db, submission, DecisionKind.TRIAGE, worked.reads, user, source=facts)
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="triage.scored",
        subject_type="score",
        subject_id=score.id,
        submission_id=submission.id,
        summary=(
            f"{describe(score)} under appetite rules version {appetite.number}, score "
            f"settings version {settings.number}"
            + (f" and playbook version {playbook.number}" if playbook else "")
        ),
        user=user,
        actor_type=None if user else ActorType.SYSTEM,
        actor_label=None if user else ACTOR,
        details={
            "trigger": trigger.value,
            "state": score.state,
            "value": str(score.value) if score.value is not None else None,
            "tier": score.tier,
            "appetite_version_id": str(appetite.id),
            "settings_version_id": str(settings.version_id),
            "playbook_version_id": str(playbook.id) if playbook else None,
            "bind_model_version_id": (
                str(score.bind_model_version_id) if score.bind_model_version_id else None
            ),
        },
    )
    db.flush()
    return score


def _set_waiting(submission: Submission, message: str | None) -> None:
    kept = [a for a in (submission.attention or []) if a.get("code") != WAITING]
    if message:
        kept.append({"code": WAITING, "severity": "warning", "message": message, "fields": []})
    if kept != (submission.attention or []):
        submission.attention = kept


def triage(
    db: Session, submission: Submission, user: User | None = None, as_of: date | None = None
) -> Score | None:
    """Triage a cleared submission and move it to triaged. Does nothing unless it is
    cleared. Without approved rules and settings it says so on the submission and waits."""
    _lock(db, submission)
    if submission.stage != Stage.CLEARED:
        return None
    try:
        appetite, settings = current_versions(db, submission.organisation_id)
    except NotReady as exc:
        if not any(a.get("code") == WAITING for a in submission.attention or []):
            activity.record(
                db,
                organisation_id=submission.organisation_id,
                action="triage.waiting",
                subject_type="submission",
                subject_id=submission.id,
                submission_id=submission.id,
                summary=str(exc),
                actor_type=ActorType.SYSTEM,
                actor_label=ACTOR,
            )
        _set_waiting(submission, str(exc))
        db.flush()
        return None
    _set_waiting(submission, None)
    score = score_submission(
        db,
        submission,
        trigger=EvaluationTrigger.TRIAGE,
        appetite=appetite,
        settings=settings,
        user=user,
        as_of=as_of,
        playbook=current_version(db, submission.organisation_id, ConfigKind.PLAYBOOK),
        bind_model=models.current(db, submission.organisation_id),
    )
    moves.move_stage(
        db, submission, Stage.TRIAGED, user=user, actor_label=ACTOR, reason=describe(score)
    )
    # An unassigned submission is assigned by the first matching assignment rule (DP7).
    assignment.assign_by_rules(db, submission, score.factors or {})
    db.flush()
    return score


def rescore(
    db: Session, submission: Submission, user: User | None = None, as_of: date | None = None
) -> Score | None:
    """Score again against the current versions (re-score). A cleared submission that
    waited for approved versions is triaged."""
    if submission.stage == Stage.CLEARED:
        return triage(db, submission, user, as_of)
    _lock(db, submission)
    if submission.stage not in SCORED_STAGES:
        return None
    appetite, settings = current_versions(db, submission.organisation_id)
    return score_submission(
        db,
        submission,
        trigger=EvaluationTrigger.RESCORE,
        appetite=appetite,
        settings=settings,
        user=user,
        as_of=as_of,
        playbook=current_version(db, submission.organisation_id, ConfigKind.PLAYBOOK),
        bind_model=models.current(db, submission.organisation_id),
    )


def rescore_all(db: Session, organisation_id: uuid.UUID, user: User | None = None) -> int:
    """Re-score every open submission that has a score, and triage those that waited.
    Returns how many were scored."""
    current_versions(db, organisation_id)  # refuse at once, not submission by submission
    done = 0
    for submission in db.scalars(
        select(Submission)
        .where(
            Submission.organisation_id == organisation_id,
            Submission.stage.in_((Stage.CLEARED, *SCORED_STAGES)),
        )
        .order_by(Submission.received_at, Submission.id)
    ).all():
        if rescore(db, submission, user) is not None:
            done += 1
    return done


def read_since(
    db: Session, submission: Submission, kept: ConfigVersion | None
) -> ConfigVersion | None:
    """A reading retires the preceding flags. Never go back behind a later re-score."""
    from app.guide.spotting import last_reading

    last = last_reading(db, submission)
    if not last or not (key := last.details.get("version_id")):
        return None
    read = _version(db, submission.organisation_id, uuid.UUID(key))
    return read if kept is None or read.number > kept.number else None


def rerun_kept(
    db: Session, submission: Submission, user: User | None = None, as_of: date | None = None
) -> Score | None:
    """Score again under the versions of the current score: a fact changed, or a spotted
    flag was recorded, confirmed or dismissed (the playbook calls this once per decision)."""
    _lock(db, submission)
    if submission.stage not in SCORED_STAGES:
        return None
    current = scoring.current_score(db, submission)
    evaluation = current_evaluation(db, submission, EvaluationKind.APPETITE_RULES)
    if current is None or evaluation is None:
        return None
    org = submission.organisation_id
    appetite = _version(db, org, evaluation.version_id)
    settings = score_settings.settings_of(db, _version(db, org, current.settings_version_id))
    # A score kept from the earlier structure is never worked out again (20.2).
    if settings is None or not settings.scorable:
        return None
    # The playbook the score read. A score worked out before any playbook was approved
    # had none to keep: the approved one is read, so a flag spotted since counts (D4).
    playbook = (
        _version(db, org, current.playbook_version_id)
        if current.playbook_version_id
        else current_version(db, org, ConfigKind.PLAYBOOK)
    )
    playbook = read_since(db, submission, playbook) or playbook
    # The likelihood model the score used, or tried and could not evaluate.
    tried = (((current.factors or {}).get("likelihood_to_bind") or {}).get("model") or {}).get(
        "version_id"
    )
    kept_model = None
    if tried:
        model_version = _version(db, org, uuid.UUID(tried))
        model = models.model_of(db, model_version)
        kept_model = (model_version, model) if model is not None else None
    return score_submission(
        db,
        submission,
        trigger=EvaluationTrigger.FACT_CHANGED,
        appetite=appetite,
        settings=settings,
        user=user,
        as_of=as_of,
        playbook=playbook,
        bind_model=kept_model,
    )


# -- listeners ---------------------------------------------------------------------------


def on_stage(db: Session, submission: Submission, move: moves.Move) -> None:
    """Listener (`STAGE_LISTENERS`): triage runs when a submission enters cleared."""
    if move.moved_to == Stage.CLEARED:
        triage(db, submission)


def _key(subject_type: str, subject_id: Any, field: str) -> tuple[str, str, str]:
    return (subject_type, str(subject_id), field)


# Records a rule can test (contract 4.4): a value on one that no rule read yet may be a
# new record that now counts (a new exposure row in a line's total), so triage runs again.
_RULE_RECORDS = {
    "exposure", "vehicle_group", "vehicle", "underlying_policy", "named_insured", "location",
    "building", "loss", "loss_period",
}  # fmt: skip


def _relevant(field: str, subject_type: str = "") -> bool:
    return (
        field in ("lines", "sic_code", "effective_date")
        or (field.startswith("requested_coverage.") and field.endswith(".governing_state"))
        # A line's expiring premium weighs its tier (depth contract T6, T10).
        or (field.startswith("requested_coverage.") and field.endswith(".expiring_premium"))
        or subject_type in _RULE_RECORDS
    )


def up_to_date(db: Session, submission: Submission, changes: list[decisions.FactChange]) -> bool:
    """Whether the current score already rests on these changes: every changed value is
    the one triage recorded, and every changed status the one its rules read."""
    from app.models import DecisionBasis

    basis = db.scalar(
        select(DecisionBasis).where(
            DecisionBasis.organisation_id == submission.organisation_id,
            DecisionBasis.submission_id == submission.id,
            DecisionBasis.decision == DecisionKind.TRIAGE,
            DecisionBasis.current.is_(True),
        )
    )
    evaluation = current_evaluation(db, submission, EvaluationKind.APPETITE_RULES)
    if basis is None or evaluation is None:
        return False
    recorded = {
        _key(r["subject_type"], r["subject_id"], r["field"]): r["value"] for r in basis.facts
    }
    statuses: dict[tuple[str, str, str], str | None] = {}
    for result in db.scalars(
        select(RuleResult).where(
            RuleResult.organisation_id == submission.organisation_id,
            RuleResult.evaluation_id == evaluation.id,
        )
    ):
        for fact in result.facts_read or []:
            statuses[_key(fact["subject_type"], fact["subject_id"], fact["field"])] = fact.get(
                "status"
            )
    for change in changes:
        key = _key(change.subject_type, change.subject_id, change.field)
        if key not in recorded and not _relevant(change.field, change.subject_type):
            continue  # not something triage reads
        if key in recorded and recorded[key] != change.value:
            return False
        if key not in recorded:
            return False
        if key in statuses and statuses[key] != change.status:
            return False
        if key not in statuses and not change.value_changed:
            # Confirmed without a change, and no rule result says which status it was read
            # with (a governing state): score again so it shows as confirmed (P19).
            return False
    return True


def on_facts(db: Session, submission: Submission, changes: list[decisions.FactChange]) -> None:
    """Listener (`FACT_LISTENERS`): when a value triage read is entered, corrected or
    confirmed, score again under the versions it was triaged under."""
    if submission.stage not in SCORED_STAGES:
        return
    if up_to_date(db, submission, changes):
        return
    rerun_kept(db, submission)


def follow_review(
    db: Session, submission: Submission, facts: list[Fact], save: Callable[[], None]
) -> bool:
    """Keep the review and its queued retry even if scoring fails."""
    before = [f.value for f in facts]
    start = len(db.info.get(listeners._PENDING, ()))
    save()
    db.flush()
    changes = [
        decisions.FactChange(
            f.subject_type, f.subject_id, f.field, old, f.value, str(f.status), old != f.value
        )
        for old, f in zip(before, facts, strict=True)
    ]
    try:
        with db.begin_nested():
            on_facts(db, submission, changes)
    except Exception:
        logging.getLogger(__name__).exception("Scoring after review failed for %s", submission.id)
        return False

    # A rule result need not record the status of every value. Replaying this exact
    # batch could then score it twice and lose the previous score from the comparison.
    pending: list[listeners.Pending] = db.info.get(listeners._PENDING, [])
    reviewed = {_key(c.subject_type, c.subject_id, c.field): c for c in changes}
    pending[start:] = [
        job
        for job in pending[start:]
        if job.target != "app.triage.run:on_facts"
        or job.submission_id != submission.id
        or not all(
            reviewed.get(_key(c.subject_type, c.subject_id, c.field)) == c for c in job.payload
        )
    ]
    return True
