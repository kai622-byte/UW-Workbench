"""The hand-off (`m2e-handoff`): a submission's endorsements and outcomes, adjusting the
endorsements, the hand-off ready for rating, recording outcomes, the endorsement
catalogue and the endorsement rules as a grid for the CUO view.

Loading, deciding, submitting and approving an endorsement rules version go through
`m2b-rules`' routes (`/api/config/versions/...`), with `kind=endorsement_rules`."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import workflow
from app.auth.deps import DbSession, require
from app.auth.permissions import Permission
from app.enums import ConfigKind, DecisionKind, EvaluationKind, Line
from app.handoff import endorsements, outcomes
from app.handoff.schemas import (
    ChangeWords,
    EndorsementGridOut,
    GridCell,
    GridRow,
    HandedOff,
    HandOffIn,
    HandoffOut,
    LineEndorsements,
    RecommendedBy,
    RerunOut,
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
    User,
)
from app.routers.submissions import get_submission_or_404, submission_detail
from app.rules.catalogue import BY_KEY as CATALOGUE
from app.rules.evaluate import current_evaluation
from app.rules.industry import current_appetite_version
from app.rules.loader import current_version
from app.rules.values import LINE_LABELS
from app.rules.vocabulary import vocabulary
from app.rules.wording import word_rule
from app.schemas import (
    EndorsementChangeIn,
    EndorsementOut,
    EndorsementSelectionOut,
    OutcomeIn,
    OutcomeOut,
    SubmissionDetail,
    UserSummary,
)
from app.workflow import handoff as actions

router = APIRouter(tags=["handoff"])

Reader = Annotated[User, Depends(require(Permission.SUBMISSION_READ))]
Decider = Annotated[User, Depends(require(Permission.HANDOFF_DECIDE))]
Recorder = Annotated[User, Depends(require(Permission.OUTCOME_RECORD))]
ConfigReader = Annotated[User, Depends(require(Permission.CONFIG_READ))]

LINES = list(Line)


def _summary(db: Session, user_id: uuid.UUID | None, org: uuid.UUID) -> UserSummary | None:
    if user_id is None:
        return None
    found = db.scalar(select(User).where(User.id == user_id, User.organisation_id == org))
    return UserSummary.model_validate(found) if found else None


def _version(db: Session, org: uuid.UUID, version_id: uuid.UUID) -> ConfigVersion | None:
    """A version of the organisation's own, by id."""
    found: ConfigVersion | None = db.scalar(
        select(ConfigVersion).where(
            ConfigVersion.id == version_id, ConfigVersion.organisation_id == org
        )
    )
    return found


def _catalogue(db: Session, org: uuid.UUID) -> list[Endorsement]:
    found = db.scalars(select(Endorsement).where(Endorsement.organisation_id == org)).all()
    return sorted(found, key=lambda e: endorsements.code_order(e.code))


def _missing_label(key: str) -> str:
    found = CATALOGUE.get(key)
    return found.label if found else key.replace("_", " ").capitalize()


def _outcome_out(db: Session, outcome: Any, org: uuid.UUID) -> OutcomeOut:
    out = OutcomeOut.model_validate(outcome)
    out.recorded_by = _summary(db, outcome.recorded_by_user_id, org)
    return out


def handoff_out(db: Session, submission: Submission) -> HandoffOut:
    org = submission.organisation_id
    catalogue = _catalogue(db, org)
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
            changed_by=_summary(db, row.changed_by_user_id, org),
        )

    missing = endorsements.unevaluated(db, evaluation)
    lines = []
    for line in submission.lines or []:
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
            by=_summary(db, event.actor_user_id, org),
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


@router.get("/submissions/{submission_id}/handoff")
def get_handoff(db: DbSession, user: Reader, submission_id: uuid.UUID) -> HandoffOut:
    """The endorsements by line, each with the rule that recommended it or the person who
    added it; the hand-off; the outcomes."""
    return handoff_out(db, get_submission_or_404(db, user, submission_id))


def _do(db: Session, user: User, submission_id: uuid.UUID, action: workflow.Action) -> Submission:
    submission = get_submission_or_404(db, user, submission_id)
    reason = workflow.ensure_allowed(submission, user, action)
    if reason is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, reason)
    return submission


@router.post("/submissions/{submission_id}/endorsements")
def adjust_endorsements(
    db: DbSession, user: Decider, submission_id: uuid.UUID, body: EndorsementChangeIn
) -> HandoffOut:
    """Add or remove an endorsement on a requested line, with a reason."""
    submission = _do(db, user, submission_id, actions.ADJUST_ENDORSEMENTS)
    try:
        actions.adjust_endorsements(
            db,
            submission,
            user,
            line=body.line,
            code=body.endorsement_code,
            selected=body.selected,
            reason=body.reason,
        )
    except endorsements.Refused as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    db.flush()
    return handoff_out(db, submission)


def _words(changes: list[endorsements.Change]) -> list[ChangeWords]:
    return [ChangeWords(line=Line(c.line), code=c.code, words=c.words()) for c in changes]


@router.post("/submissions/{submission_id}/endorsements/run-again")
def run_again(db: DbSession, user: Decider, submission_id: uuid.UUID) -> RerunOut:
    """Run the current endorsement rules again, keeping every change a person made, and
    say what differs."""
    submission = _do(db, user, submission_id, actions.ADJUST_ENDORSEMENTS)
    try:
        rerun = endorsements.run_again(db, submission, user)
    except endorsements.Refused as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    db.flush()
    return RerunOut(
        version_number=rerun.version_number,
        newly_recommended=_words(rerun.newly_recommended),
        no_longer_recommended=_words(rerun.no_longer_recommended),
        kept=_words(rerun.kept),
        handoff=handoff_out(db, submission),
    )


@router.post("/submissions/{submission_id}/hand-off")
def hand_off(
    db: DbSession, user: Decider, submission_id: uuid.UUID, body: HandOffIn
) -> SubmissionDetail:
    """Hand the submission off as ready for rating, with its endorsement set."""
    submission = _do(db, user, submission_id, actions.HAND_OFF)
    try:
        actions.hand_off(db, submission, user, body.note)
    except endorsements.Refused as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    db.flush()
    return submission_detail(db, user, submission)


@router.post("/submissions/{submission_id}/outcomes")
def record_outcome(
    db: DbSession, user: Recorder, submission_id: uuid.UUID, body: OutcomeIn
) -> SubmissionDetail:
    """Record quoted, bound, lost or withdrawn, with the premium as reported if given."""
    submission = _do(db, user, submission_id, actions.RECORD_OUTCOME)
    try:
        actions.record_outcome(
            db,
            submission,
            user,
            kind=body.kind,
            occurred_on=body.occurred_on,
            premium=body.premium,
            note=body.note,
        )
    except outcomes.Refused as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    db.flush()
    return submission_detail(db, user, submission)


@router.get("/handoff/endorsements")
def endorsement_catalogue(db: DbSession, user: Reader) -> list[EndorsementOut]:
    """The endorsement catalogue, by code; with its title once one has been loaded."""
    return [EndorsementOut.model_validate(e) for e in _catalogue(db, user.organisation_id)]


def _grid_cell(rule: Rule) -> str | None:
    """The industry type a rule is one cell of the grid for, or None."""
    conditions = list(rule.conditions or [])
    if rule.line is None or len(conditions) != 1:
        return None
    only = conditions[0]
    if only.get("field") != "industry_type" or only.get("is") != "equals":
        return None
    return str(only.get("value"))


@router.get("/handoff/endorsement-rules")
def endorsement_grid(
    db: DbSession, user: ConfigReader, version_id: Annotated[uuid.UUID | None, Query()] = None
) -> EndorsementGridOut:
    """An endorsement rules version (the current one unless named) as a grid of industry
    type by line, each cell the endorsements recommended there."""
    org = user.organisation_id
    catalogue = _catalogue(db, org)
    if version_id is not None:
        version = db.scalar(
            select(ConfigVersion).where(
                ConfigVersion.id == version_id,
                ConfigVersion.organisation_id == org,
                ConfigVersion.kind == ConfigKind.ENDORSEMENT_RULES,
            )
        )
        if version is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "No such version")
    else:
        version = current_version(db, org, ConfigKind.ENDORSEMENT_RULES)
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
