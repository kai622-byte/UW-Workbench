"""The hand-off's answers built from its records: a submission's endorsements by line with
the rule or person behind each, the hand-off and the outcomes; the endorsement catalogue;
and an endorsement rules version as a grid of industry type by line."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import ConfigKind, DecisionKind, EvaluationKind, Line
from app.handoff import endorsements, outcomes
from app.handoff.schemas import (
    ChangeWords,
    EndorsementGridOut,
    GridCell,
    GridRow,
    HandedOff,
    HandoffOut,
    LineEndorsements,
    RecommendedBy,
    SelectionView,
)
from app.models import (
    ActivityEvent,
    ConfigVersion,
    Endorsement,
    EndorsementSelection,
    IndustryType,
    Rule,
    RuleResult,
    Submission,
)
from app.people import user_summary
from app.rules.catalogue import BY_KEY as CATALOGUE
from app.rules.evaluate import current_evaluation
from app.rules.industry import current_appetite_version
from app.rules.loader import current_version
from app.rules.values import LINE_LABELS
from app.rules.vocabulary import vocabulary
from app.rules.wording import word_rule
from app.schemas import EndorsementOut, EndorsementSelectionOut, OutcomeOut

LINES = list(Line)


def _version(db: Session, org: uuid.UUID, version_id: uuid.UUID) -> ConfigVersion | None:
    """A version of the organisation's own, by id."""
    found: ConfigVersion | None = db.scalar(
        select(ConfigVersion).where(
            ConfigVersion.id == version_id, ConfigVersion.organisation_id == org
        )
    )
    return found


def endorsement_catalogue(db: Session, org: uuid.UUID) -> list[Endorsement]:
    """The organisation's endorsement catalogue, in code order."""
    found = endorsements.catalogue_of(db, org).values()
    return sorted(found, key=lambda e: endorsements.code_order(e.code))


def _missing_label(key: str) -> str:
    """A missing field's label, from the field catalogue or made from its key."""
    found = CATALOGUE.get(key)
    return found.label if found else key.replace("_", " ").capitalize()


def _outcome_out(db: Session, outcome: Any, org: uuid.UUID) -> OutcomeOut:
    """An outcome, naming the person who recorded it."""
    out = OutcomeOut.model_validate(outcome)
    out.recorded_by = user_summary(db, outcome.recorded_by_user_id, org)
    return out


def handoff_out(db: Session, submission: Submission) -> HandoffOut:
    """The endorsements by line, the hand-off and the outcomes of a submission."""
    org = submission.organisation_id
    catalogue = endorsement_catalogue(db, org)
    by_id = {e.id: e for e in catalogue}
    evaluation = current_evaluation(db, submission, EvaluationKind.ENDORSEMENT_RULES)
    version = _version(db, org, evaluation.version_id) if evaluation else None
    current = current_version(db, org, ConfigKind.ENDORSEMENT_RULES)
    vocab = vocabulary(db, org, version) if version else None

    rows = endorsements.selections(db, submission)
    result_ids = [r.rule_result_id for r in rows if r.rule_result_id]
    rules: dict[uuid.UUID, tuple[Rule, int]] = {}
    if result_ids:
        for result_id, rule, number in db.execute(
            select(RuleResult.id, Rule, ConfigVersion.number)
            .join(Rule, Rule.id == RuleResult.rule_id)
            .join(ConfigVersion, ConfigVersion.id == Rule.version_id)
            .where(
                RuleResult.id.in_(result_ids),
                RuleResult.organisation_id == org,
                Rule.organisation_id == org,
                ConfigVersion.organisation_id == org,
            )
        ).all():
            rules[result_id] = (rule, number)

    def view(row: EndorsementSelection) -> SelectionView:
        found = rules.get(row.rule_result_id) if row.rule_result_id else None
        recommended_by = None
        if found is not None:
            rule, number = found
            rule_vocab = vocab if vocab is not None and number == version.number else None  # type: ignore[union-attr]
            if rule_vocab is None:
                rule_vocab = vocabulary(db, org, _version(db, org, rule.version_id))
            recommended_by = RecommendedBy(
                rule_id=rule.id,
                name=rule.name or "",
                wording=word_rule(rule_vocab, rule),
                message=rule.message,
                version_number=number,
            )
        endorsement = by_id[row.endorsement_id]
        return SelectionView(
            selection=EndorsementSelectionOut(
                id=row.id,
                line=row.line,
                endorsement=EndorsementOut.model_validate(endorsement),
                recommended=row.recommended,
                rule_result_id=row.rule_result_id,
                selected=row.selected,
                change_reason=row.change_reason,
                changed_at=row.changed_at,
            ),
            name=endorsements.name(endorsement),
            rule=recommended_by,
            changed_by=user_summary(db, row.changed_by_user_id, org),
        )

    missing = endorsements.unevaluated(db, evaluation)
    lines = []
    for line in submission.lines or []:
        if line in submission.dropped:
            continue  # a dropped line leaves the recommendations (DP10, m5c-triage)
        mine = [r for r in rows if str(r.line) == line and (r.selected or r.recommended)]
        mine.sort(
            key=lambda r: (not r.selected, endorsements.code_order(by_id[r.endorsement_id].code))
        )
        lacking = missing.get(line, [])
        lines.append(
            LineEndorsements(
                line=Line(line),
                label=LINE_LABELS.get(line, line),
                selections=[view(r) for r in mine],
                could_not_evaluate=lacking,
                could_not_evaluate_labels=[_missing_label(m) for m in lacking],
            )
        )

    # Waiting only while there is still no approved version: one approved since leaves the
    # item on the submission until the recommendations run, but nothing waits any more.
    waiting = (
        next(
            (
                a["message"]
                for a in submission.attention or []
                if a.get("code") == endorsements.WAITING
            ),
            None,
        )
        if current is None
        else None
    )
    unplaced = [
        a["message"] for a in submission.attention or [] if a.get("code") == endorsements.UNPLACED
    ]
    stale = [
        a["message"]
        for a in submission.attention or []
        if a.get("code") == "decision_may_not_hold"
        and a.get("decision")
        in (DecisionKind.ENDORSEMENT_SELECTION.value, DecisionKind.HAND_OFF.value)
    ]
    event = db.scalar(
        select(ActivityEvent)
        .where(
            ActivityEvent.organisation_id == org,
            ActivityEvent.submission_id == submission.id,
            ActivityEvent.action == "handoff.handed_off",
        )
        .order_by(ActivityEvent.occurred_at.desc())
        .limit(1)
    )
    handed_off = (
        HandedOff(
            by=user_summary(db, event.actor_user_id, org),
            at=event.occurred_at,
            note=(event.details or {}).get("note"),
            endorsements=(event.details or {}).get("endorsements", {}),
        )
        if event is not None
        else None
    )
    return HandoffOut(
        version_number=version.number if version else None,
        version_is_current=bool(version and current and version.id == current.id),
        current_version_number=current.number if current else None,
        ran_at=evaluation.ran_at if evaluation else None,
        waiting=waiting,
        stale=stale + unplaced,
        lines=lines,
        catalogue=[EndorsementOut.model_validate(e) for e in catalogue],
        handed_off=handed_off,
        outcomes=[_outcome_out(db, o, org) for o in outcomes.of(db, submission)],
    )


def words(changes: list[endorsements.Change]) -> list[ChangeWords]:
    """Each change of a run again, in words."""
    return [ChangeWords(line=Line(c.line), code=c.code, words=c.words()) for c in changes]


def _grid_cell(rule: Rule) -> str | None:
    """The industry type a rule is one cell of the grid for, or None."""
    conditions = list(rule.conditions or [])
    if rule.line is None or len(conditions) != 1:
        return None
    only = conditions[0]
    if only.get("field") != "industry_type" or only.get("is") != "equals":
        return None
    return str(only.get("value"))


def endorsement_rules_version(
    db: Session, org: uuid.UUID, version_id: uuid.UUID
) -> ConfigVersion | None:
    """An endorsement rules version of the organisation's own, by id; None when there is
    none."""
    found: ConfigVersion | None = db.scalar(
        select(ConfigVersion).where(
            ConfigVersion.id == version_id,
            ConfigVersion.organisation_id == org,
            ConfigVersion.kind == ConfigKind.ENDORSEMENT_RULES,
        )
    )
    return found


def endorsement_grid(
    db: Session, org: uuid.UUID, version: ConfigVersion | None
) -> EndorsementGridOut:
    """An endorsement rules version as a grid of industry type by line, each cell the
    endorsements recommended there; empty when there is no version."""
    catalogue = endorsement_catalogue(db, org)
    empty = EndorsementGridOut(
        version_id=None,
        version_number=None,
        version_status=None,
        lines=LINES,
        line_labels=LINE_LABELS,
        rows=[],
        other_rules=0,
        catalogue=[EndorsementOut.model_validate(e) for e in catalogue],
    )
    if version is None:
        return empty
    codes = {e.id: e.code for e in catalogue}
    cells: dict[str, dict[str, list[str]]] = {}
    other = 0
    rejected = ("rejected",)
    for rule in db.scalars(
        select(Rule).where(Rule.version_id == version.id, Rule.organisation_id == org)
    ):
        if str(rule.decision) in rejected:
            continue
        industry = _grid_cell(rule)
        if industry is None or rule.endorsement_id is None:
            other += 1
            continue
        line_codes = cells.setdefault(industry, {}).setdefault(str(rule.line), [])
        line_codes.append(codes.get(rule.endorsement_id, "?"))
    appetite = current_appetite_version(db, org)
    names: dict[str, IndustryType] = {}
    if appetite is not None:
        names = {
            t.key: t
            for t in db.scalars(
                select(IndustryType).where(
                    IndustryType.organisation_id == org, IndustryType.version_id == appetite.id
                )
            )
        }
    rows = []
    for key in sorted(
        cells, key=lambda k: (names[k].segment, names[k].name) if k in names else ("~", k)
    ):
        found = names.get(key)
        rows.append(
            GridRow(
                industry_type=key,
                name=found.name if found else key.replace("_", " ").capitalize(),
                segment=found.segment if found else None,
                cells=[
                    GridCell(
                        line=line,
                        codes=sorted(cells[key].get(line.value, []), key=endorsements.code_order),
                    )
                    for line in LINES
                ],
            )
        )
    return empty.model_copy(
        update={
            "version_id": version.id,
            "version_number": version.number,
            "version_status": str(version.status),
            "rows": rows,
            "other_rules": other,
        }
    )
