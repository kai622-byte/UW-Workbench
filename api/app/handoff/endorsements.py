"""Endorsement recommendations and the underwriter's selection (contract P12).

On entering in review the approved endorsement rules run through `m2b-rules`' evaluator,
and each `recommend` rule that fired gives one `endorsement_selection` row on its line,
selected as recommended and pointing at its rule result. A recommendation is advice: a
person adds or removes an endorsement on a line with a reason, logged. A person may ask
for the recommendations to run again under the current version; that keeps their own
changes and says what differs.

The values the recommendations read are recorded (`decision_basis`), so a later change
raises an attention item naming the endorsement selection (contract P19). Nothing here
re-runs by itself.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import activity, decisions
from app.enums import (
    ActorType,
    ConfigKind,
    DecisionKind,
    EvaluationKind,
    EvaluationTrigger,
    Line,
    RuleResultKind,
    Stage,
)
from app.models import (
    ConfigVersion,
    Endorsement,
    EndorsementSelection,
    Rule,
    RuleEvaluation,
    RuleResult,
    Submission,
    User,
)
from app.rules.evaluate import current_evaluation, evaluate
from app.rules.loader import current_version
from app.rules.values import LINE_LABELS

ACTOR = "Endorsements"
WAITING = "endorsements_waiting"
WAITING_WORDS = "Endorsement recommendations wait for approved endorsement rules"
UNPLACED = "endorsement_unplaced"


class Refused(ValueError):
    """Why an endorsement change cannot be made, in words for the person who tried."""


def name(endorsement: Endorsement) -> str:
    """How an endorsement is shown: its title once loaded, else "Endorsement 4" (C8)."""
    return endorsement.title or f"Endorsement {endorsement.code}"


def code_order(code: str) -> tuple[int, str]:
    """Codes in their natural order: 2 before 10."""
    return (int(code), "") if code.isdigit() else (10**9, code)


def line_label(line: str) -> str:
    return LINE_LABELS.get(str(line), str(line))


@dataclass
class Change:
    line: str
    code: str

    def words(self) -> str:
        return f"Endorsement {self.code} on {line_label(self.line).lower()}"


@dataclass
class Rerun:
    """What a run of the recommendations changed, for the person who asked."""

    version_number: int
    newly_recommended: list[Change] = field(default_factory=list)
    no_longer_recommended: list[Change] = field(default_factory=list)
    # A person's own additions and removals, kept as they were.
    kept: list[Change] = field(default_factory=list)


def lock(db: Session, submission: Submission) -> None:
    db.execute(
        select(Submission.id)
        .where(
            Submission.id == submission.id,
            Submission.organisation_id == submission.organisation_id,
        )
        .with_for_update()
    )
    db.refresh(submission)


def _set_waiting(submission: Submission, waiting: bool) -> None:
    kept = [a for a in (submission.attention or []) if a.get("code") != WAITING]
    if waiting:
        kept.append(
            {"code": WAITING, "severity": "warning", "message": WAITING_WORDS, "fields": []}
        )
    if kept != (submission.attention or []):
        submission.attention = kept


def _set_unplaced(submission: Submission, names: list[str]) -> None:
    """A recommendation that names no line is never dropped silently: a person is told."""
    kept = [a for a in (submission.attention or []) if a.get("code") != UNPLACED]
    if names:
        kept.append(
            {
                "code": UNPLACED,
                "severity": "warning",
                "message": (
                    "An endorsement rule recommended an endorsement without naming a line ("
                    + ", ".join(names)
                    + "): a person decides where it applies"
                ),
                "fields": [],
            }
        )
    if kept != (submission.attention or []):
        submission.attention = kept


def _clear_stale(submission: Submission) -> None:
    """The recommendations have run again: an attention item saying the endorsement
    selection may no longer hold has been answered."""
    kept = [
        a
        for a in (submission.attention or [])
        if not (
            a.get("code") == "decision_may_not_hold"
            and a.get("decision") == DecisionKind.ENDORSEMENT_SELECTION.value
        )
    ]
    if kept != (submission.attention or []):
        submission.attention = kept


def fired(
    db: Session, evaluation: RuleEvaluation, unplaced: list[str] | None = None
) -> dict[tuple[str, uuid.UUID], uuid.UUID]:
    """(line, endorsement) → the rule result that recommends it, for one run. A rule that
    fired on no line (one on the submission itself) cannot be placed: its name goes in
    `unplaced`, for a person to decide."""
    found: dict[tuple[str, uuid.UUID], uuid.UUID] = {}
    rows = db.execute(
        select(RuleResult, Rule)
        .join(Rule, Rule.id == RuleResult.rule_id)
        .where(
            RuleResult.organisation_id == evaluation.organisation_id,
            Rule.organisation_id == evaluation.organisation_id,
            RuleResult.evaluation_id == evaluation.id,
            RuleResult.result == RuleResultKind.FIRED,
            Rule.endorsement_id.is_not(None),
        )
        .order_by(Rule.ordinal)
    ).all()
    for result, rule in rows:
        assert rule.endorsement_id is not None
        lines = [s.get("line") or rule.line for s in result.subjects or []] or [rule.line]
        placed = [line for line in lines if line is not None]
        if not placed and unplaced is not None:
            unplaced.append(rule.name or f"rule {rule.ordinal}")
        for line in placed:
            found.setdefault((str(line), rule.endorsement_id), result.id)
    return found


def reads(
    db: Session, submission: Submission, evaluation: RuleEvaluation | None
) -> list[tuple[str, uuid.UUID, str]]:
    """The values the recommendations rest on: every fact their rules read, and the
    requested lines and SIC code, which decide what applies even when no rule read them."""
    found: set[tuple[str, uuid.UUID, str]] = {
        ("insured", submission.insured_id, "sic_code"),
        ("submission", submission.id, "lines"),
    }
    if evaluation is not None:
        for facts_read in db.scalars(
            select(RuleResult.facts_read).where(
                RuleResult.organisation_id == submission.organisation_id,
                RuleResult.evaluation_id == evaluation.id,
            )
        ):
            for fact in facts_read or []:
                found.add((fact["subject_type"], uuid.UUID(fact["subject_id"]), fact["field"]))
    return sorted(found, key=lambda r: (r[0], str(r[1]), r[2]))


def selections(db: Session, submission: Submission) -> list[EndorsementSelection]:
    return list(
        db.scalars(
            select(EndorsementSelection).where(
                EndorsementSelection.organisation_id == submission.organisation_id,
                EndorsementSelection.submission_id == submission.id,
            )
        )
    )


def catalogue_of(db: Session, organisation_id: uuid.UUID) -> dict[uuid.UUID, Endorsement]:
    return {
        e.id: e
        for e in db.scalars(
            select(Endorsement).where(Endorsement.organisation_id == organisation_id)
        )
    }


def recommend(
    db: Session,
    submission: Submission,
    *,
    trigger: EvaluationTrigger,
    user: User | None = None,
    version: ConfigVersion | None = None,
) -> Rerun | None:
    """Run the endorsement rules (the current approved version unless one is given) and
    bring the submission's selections in line, keeping every change a person made.
    Without approved endorsement rules it says so on the submission and waits."""
    org = submission.organisation_id
    version = version or current_version(db, org, ConfigKind.ENDORSEMENT_RULES)
    if version is None:
        if not any(a.get("code") == WAITING for a in submission.attention or []):
            activity.record(
                db,
                organisation_id=org,
                action="handoff.waiting",
                subject_type="submission",
                subject_id=submission.id,
                submission_id=submission.id,
                summary=WAITING_WORDS,
                actor_type=ActorType.SYSTEM,
                actor_label=ACTOR,
            )
        _set_waiting(submission, True)
        db.flush()
        return None
    _set_waiting(submission, False)
    evaluation = evaluate(db, submission, version, trigger, user)
    unplaced: list[str] = []
    now_recommended = fired(db, evaluation, unplaced)
    _set_unplaced(submission, unplaced)
    catalogue = catalogue_of(db, org)
    existing = {(str(s.line), s.endorsement_id): s for s in selections(db, submission)}
    outcome = Rerun(version.number)

    def change(key: tuple[str, uuid.UUID]) -> Change:
        return Change(key[0], catalogue[key[1]].code)

    for key, result_id in now_recommended.items():
        row = existing.get(key)
        if row is None:
            db.add(
                EndorsementSelection(
                    organisation_id=org,
                    submission_id=submission.id,
                    line=Line(key[0]),
                    endorsement_id=key[1],
                    recommended=True,
                    rule_result_id=result_id,
                    selected=True,
                )
            )
            outcome.newly_recommended.append(change(key))
            continue
        if not row.recommended:
            outcome.newly_recommended.append(change(key))
        row.recommended = True
        row.rule_result_id = result_id
    for key, row in existing.items():
        if key in now_recommended:
            continue
        if row.recommended:
            outcome.no_longer_recommended.append(change(key))
            row.recommended = False
            row.rule_result_id = None
            if row.changed_by_user_id is None:
                db.delete(row)  # only ever a recommendation, and no longer one
                continue
    # A row a person changed is never deleted above: it is theirs, kept as it is.
    outcome.kept = [change(k) for k, row in existing.items() if row.changed_by_user_id]
    for items in (outcome.newly_recommended, outcome.no_longer_recommended, outcome.kept):
        items.sort(key=lambda c: (c.line, code_order(c.code)))
    db.flush()

    decisions.record_basis(
        db, submission, DecisionKind.ENDORSEMENT_SELECTION, reads(db, submission, evaluation), user
    )
    _clear_stale(submission)
    count = len(now_recommended)
    lines = len({line for line, _ in now_recommended})
    summary = (
        f"Recommended {count} endorsement{'s' if count != 1 else ''} on {lines} "
        f"line{'s' if lines != 1 else ''} under endorsement rules version {version.number}"
    )
    if trigger != EvaluationTrigger.REVIEW_STARTED:
        summary += (
            f" (run again: {len(outcome.newly_recommended)} newly recommended, "
            f"{len(outcome.no_longer_recommended)} no longer recommended, "
            f"{len(outcome.kept)} of a person's changes kept)"
        )
    activity.record(
        db,
        organisation_id=org,
        action="handoff.recommended",
        subject_type="rule_evaluation",
        subject_id=evaluation.id,
        submission_id=submission.id,
        summary=summary,
        user=user,
        actor_type=None if user else ActorType.SYSTEM,
        actor_label=None if user else ACTOR,
        details={
            "version_id": str(version.id),
            "trigger": trigger.value,
            "newly_recommended": [c.words() for c in outcome.newly_recommended],
            "no_longer_recommended": [c.words() for c in outcome.no_longer_recommended],
            "kept": [c.words() for c in outcome.kept],
        },
    )
    db.flush()
    return outcome


def recommend_on_review(db: Session, submission: Submission) -> Rerun | None:
    """The first recommendations, on entering in review. Does only what is missing: a
    submission that already has a run keeps it."""
    lock(db, submission)
    if submission.stage != Stage.IN_REVIEW:
        return None
    if current_evaluation(db, submission, EvaluationKind.ENDORSEMENT_RULES) is not None:
        return None
    return recommend(db, submission, trigger=EvaluationTrigger.REVIEW_STARTED)


def run_again(db: Session, submission: Submission, user: User) -> Rerun:
    """A person asks for the recommendations to run again under the current version."""
    lock(db, submission)
    if submission.stage != Stage.IN_REVIEW:
        raise Refused("The recommendations run while the submission is in review")
    if current_version(db, submission.organisation_id, ConfigKind.ENDORSEMENT_RULES) is None:
        raise Refused(WAITING_WORDS)
    found = recommend(db, submission, trigger=EvaluationTrigger.RESCORE, user=user)
    assert found is not None
    return found


def _reason(reason: str | None) -> str:
    text = (reason or "").strip()
    if not text:
        raise Refused("A reason is required")
    return text


def adjust(
    db: Session,
    submission: Submission,
    user: User,
    *,
    line: Line,
    code: str,
    selected: bool,
    reason: str | None,
) -> EndorsementSelection:
    """Add (`selected`) or remove an endorsement on a requested line, with a reason."""
    text = _reason(reason)
    lock(db, submission)
    if submission.stage != Stage.IN_REVIEW:
        raise Refused("Endorsements are changed while the submission is in review")
    if line.value not in (submission.lines or []):
        raise Refused(f"{line_label(line.value)} is not requested on this submission")
    if line.value in submission.dropped:
        raise Refused(f"{line_label(line.value)} was dropped: restore it first")
    code = code.strip()
    endorsement = db.scalar(
        select(Endorsement).where(
            Endorsement.organisation_id == submission.organisation_id, Endorsement.code == code
        )
    )
    if endorsement is None:
        raise Refused(f"There is no endorsement numbered {code}")
    row = db.scalar(
        select(EndorsementSelection).where(
            EndorsementSelection.organisation_id == submission.organisation_id,
            EndorsementSelection.submission_id == submission.id,
            EndorsementSelection.line == line,
            EndorsementSelection.endorsement_id == endorsement.id,
        )
    )
    where = f"{name(endorsement)} on {line_label(line.value).lower()}"
    if row is None:
        if not selected:
            raise Refused(f"{where} is not in the selection")
        row = EndorsementSelection(
            organisation_id=submission.organisation_id,
            submission_id=submission.id,
            line=line,
            endorsement_id=endorsement.id,
            recommended=False,
            rule_result_id=None,
            selected=True,
        )
        db.add(row)
    elif row.selected == selected:
        raise Refused(f"{where} is already {'selected' if selected else 'removed'}")
    row.selected = selected
    row.change_reason = text
    row.changed_by_user_id = user.id
    row.changed_at = datetime.now(UTC)
    db.flush()
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="handoff.endorsement_added" if selected else "handoff.endorsement_removed",
        subject_type="endorsement_selection",
        subject_id=row.id,
        submission_id=submission.id,
        summary=f"{'Added' if selected else 'Removed'} {where}: {text}",
        user=user,
        details={
            "line": line.value,
            "endorsement_code": endorsement.code,
            "selected": selected,
            "recommended": row.recommended,
            "reason": text,
        },
    )
    return row


def selected_set(db: Session, submission: Submission) -> dict[str, list[str]]:
    """The endorsement set as it stands: line → codes selected, in order."""
    catalogue = catalogue_of(db, submission.organisation_id)
    result: dict[str, list[str]] = {}
    for row in selections(db, submission):
        if row.selected:
            result.setdefault(str(row.line), []).append(catalogue[row.endorsement_id].code)
    return {
        line: sorted(codes, key=code_order)
        for line, codes in sorted(result.items())
        # A dropped line leaves the endorsement set and the hand-off (DP10, m5c-triage).
        if line in (submission.lines or []) and line not in submission.dropped
    }


def unevaluated(db: Session, evaluation: RuleEvaluation | None) -> dict[str, list[str]]:
    """Line → the fields missing for rules that could not be evaluated on it."""
    if evaluation is None:
        return {}
    result: dict[str, list[str]] = {}
    for result_row, rule in db.execute(
        select(RuleResult, Rule)
        .join(Rule, Rule.id == RuleResult.rule_id)
        .where(
            RuleResult.organisation_id == evaluation.organisation_id,
            Rule.organisation_id == evaluation.organisation_id,
            RuleResult.evaluation_id == evaluation.id,
            RuleResult.result == RuleResultKind.COULD_NOT_EVALUATE,
        )
    ).all():
        if rule.line is None:
            continue
        missing = result.setdefault(str(rule.line), [])
        for item in result_row.missing_fields or []:
            if item not in missing:
                missing.append(item)
    return result


def on_stage(db: Session, submission: Submission, move: Any) -> None:
    """Listener (`STAGE_LISTENERS`): recommend endorsements on entering in review."""
    if move.moved_to == Stage.IN_REVIEW:
        recommend_on_review(db, submission)
