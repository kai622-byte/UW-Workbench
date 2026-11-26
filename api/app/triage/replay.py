"""Replays: a chosen version of the appetite rules, the playbook, the
score settings or the likelihood model, run over the open book or the closed history, to
see how tiers and order would differ. A replay is never current and changes no score: it
runs the evaluator's own rules in memory (`app.rules.evaluate.run_rule`) and keeps only
`replay_run` and `replay_result`.

Each submission is scored twice, on the same day: under the current approved versions,
and under the versions chosen, the rest current.
Each result keeps both, with the rank each gives. On the closed history a submission is
scored as of the day it arrived, so a broker's record does not count its own outcome.

The chosen side is always worked out under score settings of structure 2 (depth contract
20.4). While the approved settings are still of the earlier structure, the other side is
each open submission's score as kept, set beside the new one by order and never by number;
the closed history holds no kept score, so there the chosen side stands alone.
"""

from __future__ import annotations

import logging
import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Any

from fastapi import BackgroundTasks, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import activity, clock
from app.background import after_response
from app.db import get_sessionmaker
from app.enums import (
    ActorType,
    ConfigKind,
    Decision,
    OutcomeKind,
    ReplayScope,
    ReplayStatus,
    ScoreState,
    Stage,
    VersionStatus,
)
from app.models import (
    BindModel,
    ConfigVersion,
    Outcome,
    ReplayResult,
    ReplayRun,
    Rule,
    RuleResult,
    Submission,
    User,
)
from app.rules.evaluate import RUNNABLE, run_rule
from app.rules.loader import current_version
from app.rules.values import Reader
from app.rules.vocabulary import vocabulary
from app.triage import bind_model as models
from app.triage import hit_ratio as hr
from app.triage import score as scoring
from app.triage import settings as score_settings
from app.triage import tiers
from app.triage.settings import Settings
from app.workflow.core import ENDED_STAGES

log = logging.getLogger(__name__)

RAN = "replay.ran"
SETTINGS_DIGEST = "settings_digest"
KINDS = (
    ConfigKind.APPETITE_RULES,
    ConfigKind.PLAYBOOK,
    ConfigKind.SCORE_SETTINGS,
    ConfigKind.BIND_MODEL,
)
KIND_WORDS = {
    ConfigKind.APPETITE_RULES: "appetite rules",
    ConfigKind.PLAYBOOK: "playbook",
    ConfigKind.SCORE_SETTINGS: "score settings",
    ConfigKind.BIND_MODEL: "likelihood model",
}
_STATE_ORDER = {
    ScoreState.SCORED: 0,
    ScoreState.NEEDS_INFORMATION: 1,
    ScoreState.DECLINE_SUGGESTED: 2,
}
# The open book: every open stage a score is kept for, a file handed off included.
OPEN_SCORED = (Stage.TRIAGED, Stage.IN_REVIEW, Stage.READY_FOR_RATING)


class Refused(ValueError):
    """Why a replay cannot run, in words."""


@dataclass
class Versions:
    """The versions one side of a replay runs under."""

    appetite: ConfigVersion
    settings: Settings
    playbook: ConfigVersion | None
    bind_model: tuple[ConfigVersion, BindModel] | None


# What the chosen side is set beside: the approved versions worked out the same way, the
# scores as kept under the earlier structure, or nothing (the closed history then).
APPROVED = "approved"
KEPT = "kept"
NOTHING = "nothing"


def _owned(db: Session, organisation_id: uuid.UUID, version_id: uuid.UUID) -> ConfigVersion:
    found = db.scalar(
        select(ConfigVersion).where(
            ConfigVersion.id == version_id, ConfigVersion.organisation_id == organisation_id
        )
    )
    if found is None:
        raise Refused("No such version")
    return found


def current_versions(db: Session, organisation_id: uuid.UUID) -> Versions:
    appetite = current_version(db, organisation_id, ConfigKind.APPETITE_RULES)
    settings = score_settings.current(db, organisation_id)
    if appetite is None or settings is None:
        raise Refused("A replay needs approved appetite rules and score settings to compare with")
    return Versions(
        appetite,
        settings,
        current_version(db, organisation_id, ConfigKind.PLAYBOOK),
        models.current(db, organisation_id),
    )


def chosen_versions(db: Session, organisation_id: uuid.UUID, chosen: dict[str, Any]) -> Versions:
    """The current versions with the chosen ones in their place."""
    versions = current_versions(db, organisation_id)
    for kind, version_id in chosen.items():
        version = _owned(db, organisation_id, uuid.UUID(str(version_id)))
        if version.kind != kind:
            raise Refused(
                f"Version {version.number} is not a {KIND_WORDS[ConfigKind(kind)]} version"
            )
        if kind == ConfigKind.APPETITE_RULES:
            versions.appetite = version
        elif kind == ConfigKind.PLAYBOOK:
            versions.playbook = version
        elif kind == ConfigKind.SCORE_SETTINGS:
            found = score_settings.settings_of(db, version)
            if found is None:
                raise Refused(f"Score settings version {version.number} holds no settings")
            if not found.scorable:
                raise Refused(
                    f"Score settings version {version.number} is of the earlier structure, "
                    "which nothing is worked out under now"
                )
            versions.settings = found
        elif kind == ConfigKind.BIND_MODEL:
            model = models.model_of(db, version)
            if model is None:
                raise Refused(f"Likelihood model version {version.number} holds no model")
            versions.bind_model = (version, model)
    if not versions.settings.scorable:
        raise Refused(
            f"The approved score settings (version {versions.settings.number}) are of the "
            "earlier structure: choose a score settings version of the new structure to replay"
        )
    return versions


def compared_with(baseline: Versions, scope: ReplayScope) -> str:
    """What a replay's chosen side is set beside (20.4)."""
    if baseline.settings.scorable:
        return APPROVED
    return KEPT if scope == ReplayScope.OPEN_BOOK else NOTHING


def rules_results(db: Session, submission: Submission, version: ConfigVersion) -> list[RuleResult]:
    """Run a version's rules on a submission in memory, as the evaluator runs them. An
    approved version runs its confirmed rules; a version not yet approved runs every
    rule not rejected, so a draft can be seen before each rule is decided."""
    vocab = scoring._cached(
        ("vocab", version.id), lambda: vocabulary(db, submission.organisation_id, version)
    )
    reader = Reader(db, submission, version if version.kind == ConfigKind.APPETITE_RULES else None)
    decided = (
        [Decision.CONFIRMED]
        if version.status in RUNNABLE
        else [Decision.CONFIRMED, Decision.UNDECIDED]
    )
    rules = scoring._cached(
        ("run-rules", version.id),
        lambda: list(
            db.scalars(
                select(Rule)
                .where(
                    Rule.version_id == version.id,
                    Rule.organisation_id == version.organisation_id,
                    Rule.decision.in_(decided),
                )
                .order_by(Rule.ordinal)
            )
        ),
    )
    found = []
    for rule in rules:
        outcome = run_rule(rule, reader, vocab)
        found.append(
            RuleResult(
                organisation_id=submission.organisation_id,
                rule_id=rule.id,
                result=outcome.result,
                subjects=outcome.subjects,
                missing_fields=outcome.missing,
                facts_read=outcome.facts,
            )
        )
    return found


def work_out(
    db: Session, submission: Submission, versions: Versions, as_of: date
) -> scoring.Worked:
    """The score the versions would give, worked out in memory. Writes nothing."""
    playbook = (
        scoring.Playbook(versions.playbook, rules_results(db, submission, versions.playbook))
        if versions.playbook is not None
        else None
    )
    return scoring.work_out_from(
        db,
        submission,
        versions.appetite,
        rules_results(db, submission, versions.appetite),
        versions.settings,
        as_of=as_of,
        playbook=playbook,
        bind_model=versions.bind_model,
    )


def _ids(versions: Versions) -> tuple[Any, ...]:
    return (
        versions.appetite.id,
        versions.settings.version_id,
        versions.playbook.id if versions.playbook else None,
        versions.bind_model[0].id if versions.bind_model else None,
    )


# A replay still running after this long was stopped (a restart): it is shown as failed.
STALE_AFTER = timedelta(hours=1)


def shown_status(run: ReplayRun) -> str:
    if run.status == ReplayStatus.RUNNING and datetime.now(UTC) - run.ran_at > STALE_AFTER:
        return ReplayStatus.FAILED.value
    return str(run.status)


def _summary(state: Any, value: Any, tier: Any) -> dict[str, Any]:
    return {
        "state": str(state),
        "value": str(value) if value is not None else None,
        "tier": str(tier),
    }


def _rank(rows: list[dict[str, Any]]) -> dict[str, int]:
    """The queue's order (T21): scored, then needs information, then decline suggested;
    within each the tier, then the score. A kept score's earlier tier word counts as
    unknown, so kept scores keep the order they had among themselves."""
    ordered = sorted(
        rows,
        key=lambda r: (
            _STATE_ORDER[ScoreState(r["state"])],
            tiers.rank(r["tier"]),
            -(Decimal(r["value"]) if r["value"] is not None else Decimal(0)),
            r["reference"],
        ),
    )
    return {r["id"]: n for n, r in enumerate(ordered, start=1)}


def _outcome_of(db: Session, submission: Submission) -> str:
    """What became of a closed submission: bound, quoted and not bound, or its stage.
    Within a replay the outcomes are read once for every submission (`_outcome_kinds`)."""
    kinds = scoring._cached(
        ("outcomes", submission.organisation_id),
        lambda: _outcome_kinds(db, submission.organisation_id),
    ).get(submission.id, set())
    if OutcomeKind.BOUND in kinds:
        return "bound"
    if OutcomeKind.QUOTED in kinds:
        return "quoted, not bound"
    return str(submission.stage)


def _outcome_kinds(db: Session, organisation_id: uuid.UUID) -> dict[uuid.UUID, set[Any]]:
    found: dict[uuid.UUID, set[Any]] = {}
    for sid, kind in db.execute(
        select(Outcome.submission_id, Outcome.kind).where(
            Outcome.organisation_id == organisation_id
        )
    ):
        found.setdefault(sid, set()).add(kind)
    return found


def _scope(db: Session, organisation_id: uuid.UUID, scope: ReplayScope) -> list[Submission]:
    stages = OPEN_SCORED if scope == ReplayScope.OPEN_BOOK else ENDED_STAGES
    return list(
        db.scalars(
            select(Submission)
            .where(Submission.organisation_id == organisation_id, Submission.stage.in_(stages))
            .order_by(Submission.reference)
        )
    )


def start(
    db: Session,
    user: User | None,
    organisation_id: uuid.UUID,
    chosen: dict[str, Any],
    scope: ReplayScope,
    quoted_only: bool = False,
) -> ReplayRun:
    """Record a replay to run. Refused at once when the versions do not fit.
    `quoted_only` keeps to submissions with a quote (what the calibration memo reads)."""
    if not chosen:
        raise Refused("Choose at least one version to replay")
    for kind in chosen:
        if kind not in {k.value for k in KINDS}:
            raise Refused(f"A {kind} version cannot be replayed")
    versions = chosen_versions(db, organisation_id, chosen)  # refuse now, not in the background
    kept: dict[str, Any] = {"quoted_only": True} if quoted_only else {}
    if ConfigKind.SCORE_SETTINGS.value in {str(k) for k in chosen}:
        # The numbers replayed, so submitting knows they are the numbers held (T15).
        kept[SETTINGS_DIGEST] = score_settings.digest(versions.settings)
    run = ReplayRun(
        id=uuid.uuid4(),
        organisation_id=organisation_id,
        requested_by_user_id=user.id if user else None,
        versions={str(k): str(v) for k, v in chosen.items()},
        scope=scope,
        status=ReplayStatus.RUNNING,
        counts=kept,
        structure=scoring.STRUCTURE,
        ran_at=datetime.now(UTC),
    )
    db.add(run)
    db.flush()
    return run


def execute(db: Session, run: ReplayRun) -> ReplayRun:
    """Work the replay out and keep its results. No score is written."""
    org = run.organisation_id
    chosen = chosen_versions(db, org, run.versions)
    baseline = current_versions(db, org)
    today = clock.today(db, org)
    # The weekly replay of today's own versions: one working out serves both sides.
    same = _ids(chosen) == _ids(baseline)
    beside = compared_with(baseline, ReplayScope(run.scope))
    with hr.reading(db, org), scoring.caching():
        rows = _rows(db, run, chosen, baseline, today, same, beside)
    _keep(db, run, rows, beside)
    return run


def _rows(
    db: Session,
    run: ReplayRun,
    chosen: Versions,
    baseline: Versions,
    today: date,
    same: bool,
    beside: str,
) -> list[dict[str, Any]]:
    org = run.organisation_id
    rows: list[dict[str, Any]] = []
    quoted_only = bool((run.counts or {}).get("quoted_only"))
    for submission in _scope(db, org, ReplayScope(run.scope)):
        if quoted_only and _outcome_of(db, submission) not in ("bound", "quoted, not bound"):
            continue
        as_of = today if run.scope == ReplayScope.OPEN_BOOK else submission.received_at.date()
        kept = scoring.current_score(db, submission) if run.scope == ReplayScope.OPEN_BOOK else None
        if run.scope == ReplayScope.OPEN_BOOK and kept is None:
            continue
        current: dict[str, Any] | None
        if beside == APPROVED:
            # Both sides are worked out on the same day, so only the versions differ (a
            # kept score was worked out on its own day, under a hit-ratio window since
            # moved on).
            before = work_out(db, submission, baseline, as_of)
            current = _summary(before.state, before.value, before.tier)
            replayed = before if same else work_out(db, submission, chosen, as_of)
        else:
            current = _summary(kept.state, kept.value, kept.tier) if kept is not None else None
            replayed = work_out(db, submission, chosen, as_of)
        rows.append(
            {
                "id": str(submission.id),
                "submission": submission,
                "reference": submission.reference,
                "insured": submission.insured.legal_name,
                "current": current,
                "replayed": replayed,
                **_summary(replayed.state, replayed.value, replayed.tier),
                "outcome": _outcome_of(db, submission)
                if run.scope == ReplayScope.CLOSED_HISTORY
                else None,
            }
        )
    return rows


def _keep(db: Session, run: ReplayRun, rows: list[dict[str, Any]], beside: str) -> None:
    """Keep the rows, ranked both ways, and the counts; logged. No score is written."""
    org = run.organisation_id
    quoted_only = bool((run.counts or {}).get("quoted_only"))
    rank_now = (
        _rank([{**r["current"], "id": r["id"], "reference": r["reference"]} for r in rows])
        if beside != NOTHING
        else {}
    )
    rank_then = _rank(rows)
    for r in rows:
        after: scoring.Worked = r["replayed"]
        current = (
            {
                **r["current"],
                "rank": rank_now[r["id"]],
                # A kept score is set beside by its order only (20.4).
                **({"value": None, "kept": True} if beside == KEPT else {}),
            }
            if beside != NOTHING
            else None
        )
        db.add(
            ReplayResult(
                organisation_id=org,
                run_id=run.id,
                submission_id=uuid.UUID(r["id"]),
                state=after.state,
                value=after.value,
                tier=after.tier,
                factors={
                    "reference": r["reference"],
                    "insured": r["insured"],
                    "rank": rank_then[r["id"]],
                    "current": current,
                    "outcome": r["outcome"],
                    "reasons": (after.factors.get("reasons") or [])[:3],
                    "level": (after.factors.get("winnability") or {}).get("level"),
                },
            )
        )
    digest = (run.counts or {}).get(SETTINGS_DIGEST)
    run.counts = {
        **_counts(rows, rank_now, rank_then, ReplayScope(run.scope), beside),
        **({"quoted_only": True} if quoted_only else {}),
        **({SETTINGS_DIGEST: digest} if digest else {}),
    }
    run.status = ReplayStatus.DONE
    run.ran_at = datetime.now(UTC)
    words = ", ".join(
        f"{KIND_WORDS[ConfigKind(k)]} version {_owned(db, org, uuid.UUID(v)).number}"
        for k, v in run.versions.items()
    )
    activity.record(
        db,
        organisation_id=org,
        action=RAN,
        subject_type="replay_run",
        subject_id=run.id,
        summary=(
            f"Replayed {words} over the "
            f"{'open book' if run.scope == ReplayScope.OPEN_BOOK else 'closed history'}: "
            f"{run.counts['submissions']} submissions, "
            + (
                f"{run.counts['tier_changed']} change tier"
                if beside == APPROVED
                else f"{run.counts['moved_up']} move up and {run.counts['moved_down']} down "
                "against the scores kept from the earlier structure"
                if beside == KEPT
                else "with no kept score to set them beside"
            )
        ),
        user=db.get(User, run.requested_by_user_id) if run.requested_by_user_id else None,
        actor_type=None if run.requested_by_user_id else ActorType.SYSTEM,
        actor_label=None if run.requested_by_user_id else "Replay",
        details={"versions": run.versions, "scope": str(run.scope)},
    )
    db.flush()


def _counts(
    rows: list[dict[str, Any]],
    rank_now: dict[str, int],
    rank_then: dict[str, int],
    scope: ReplayScope,
    beside: str = APPROVED,
) -> dict[str, Any]:
    """What changed, every figure with what it counts. Against kept scores of the earlier
    structure only the order is compared; with nothing to compare, the chosen side alone."""
    tiers_then = Counter(r["tier"] for r in rows)
    states_then = Counter(r["state"] for r in rows)
    sides = [r for r in rows if r["current"] is not None] if beside != NOTHING else []
    tiers_now = Counter(r["current"]["tier"] for r in sides)
    states_now = Counter(r["current"]["state"] for r in sides)
    counts: dict[str, Any] = {
        "submissions": len(rows),
        "compared_with": beside,
        "tier_changed": (
            sum(r["tier"] != r["current"]["tier"] for r in sides) if beside == APPROVED else None
        ),
        "state_changed": sum(r["state"] != r["current"]["state"] for r in sides)
        if beside != NOTHING
        else None,
        "moved_up": sum(rank_then[r["id"]] < rank_now[r["id"]] for r in sides),
        "moved_down": sum(rank_then[r["id"]] > rank_now[r["id"]] for r in sides),
        "tiers": {"current": dict(tiers_now), "replayed": dict(tiers_then)},
        "states": {"current": dict(states_now), "replayed": dict(states_then)},
    }
    if scope == ReplayScope.CLOSED_HISTORY:
        # How the tiers met the recorded outcomes: bound of quoted, per tier, both ways.
        by_tier: dict[str, dict[str, dict[str, int]]] = {"current": {}, "replayed": {}}
        for r in rows:
            if r["outcome"] not in ("bound", "quoted, not bound"):
                continue
            pairs = [("replayed", r["tier"])]
            if beside != NOTHING and r["current"] is not None:
                pairs.append(("current", r["current"]["tier"]))
            for side, tier in pairs:
                cell = by_tier[side].setdefault(tier, {"quoted": 0, "bound": 0})
                cell["quoted"] += 1
                cell["bound"] += r["outcome"] == "bound"
        counts["outcomes_by_tier"] = by_tier
    return counts


def run_in_new_session(run_id: uuid.UUID) -> None:
    with get_sessionmaker()() as db:
        run = db.get(ReplayRun, run_id)
        if run is None:
            return
        try:
            execute(db, run)
            db.commit()
        except Exception:
            log.exception("replay %s failed", run_id)
            db.rollback()
            run = db.get(ReplayRun, run_id)
            if run is not None:
                run.status = ReplayStatus.FAILED
                db.commit()


class Scheduler:
    """Runs a replay after the response. Tests replace it to run at once."""

    def __init__(self, background: BackgroundTasks) -> None:
        self._background = background

    def replay(self, run_id: uuid.UUID) -> None:
        after_response(self._background, run_in_new_session, run_id)


def get_scheduler(background: BackgroundTasks) -> Scheduler:
    return Scheduler(background)


ReplayScheduler = Annotated[Scheduler, Depends(get_scheduler)]


def latest(db: Session, organisation_id: uuid.UUID, limit: int = 20) -> list[ReplayRun]:
    return list(
        db.scalars(
            select(ReplayRun)
            .where(ReplayRun.organisation_id == organisation_id)
            .order_by(ReplayRun.ran_at.desc())
            .limit(limit)
        )
    )


def replayable(db: Session, organisation_id: uuid.UUID) -> list[ConfigVersion]:
    """Versions a person may replay: any of the four kinds not discarded."""
    return list(
        db.scalars(
            select(ConfigVersion)
            .where(
                ConfigVersion.organisation_id == organisation_id,
                ConfigVersion.kind.in_(KINDS),
                ConfigVersion.status.in_(
                    (
                        VersionStatus.DRAFT,
                        VersionStatus.SUBMITTED,
                        VersionStatus.APPROVED,
                        VersionStatus.SUPERSEDED,
                    )
                ),
            )
            .order_by(ConfigVersion.kind, ConfigVersion.number.desc())
        )
    )


def replayed_as_held(db: Session, version: ConfigVersion, settings: Settings) -> bool:
    """Whether a finished replay named this settings version holding the numbers it holds
    now (depth contract T15)."""
    held = score_settings.digest(settings)
    for run in db.scalars(
        select(ReplayRun).where(
            ReplayRun.organisation_id == version.organisation_id,
            ReplayRun.status == ReplayStatus.DONE,
            ReplayRun.versions[ConfigKind.SCORE_SETTINGS.value].astext == str(version.id),
        )
    ):
        if (run.counts or {}).get(SETTINGS_DIGEST) == held:
            return True
    return False

