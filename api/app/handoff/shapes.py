"""The hand-off's answers built from its records: a submission's endorsements by line with
the rule or person behind each, the hand-off and the outcomes; the endorsement catalogue;
and an endorsement rules version as a grid of industry type by line."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import ConfigKind, DecisionKind, EvaluationKind, Line, Stage
from app.handoff import endorsements, outcomes, settled
from app.handoff.schemas import (
    ChangeWords,
    EndorsementGridOut,
    GridCell,
    GridRow,
    HandedOff,
    HandoffOut,
    ImportRowOut,
    LaterChange,
    LineEndorsements,
    OutcomeImportOut,
    OutcomeImportsOut,
    QuoteSnapshotOut,
    RecommendedBy,
    SelectionView,
)
from app.intake import notes
from app.models import (
    ConfigVersion,
    Endorsement,
    EndorsementSelection,
    IndustryType,
    OutcomeImport,
    Rule,
    RuleResult,
    Submission,
    User,
)
from app.people import names as people_names
from app.people import user_summary
from app.rules.catalogue import BY_KEY as CATALOGUE
from app.rules.evaluate import current_evaluation
from app.rules.industry import current_appetite_version
from app.rules.loader import current_version
from app.rules.values import LINE_LABELS
from app.rules.vocabulary import vocabulary
from app.rules.wording import word_rule
from app.schemas import EndorsementOut, EndorsementSelectionOut, LinePremiumOut, OutcomeOut
from app.tick.returned import changed_since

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


def _outcome_out(
    db: Session, submission: Submission, outcome: Any, by_line: dict[Any, list[Any]]
) -> OutcomeOut:
    """An outcome, naming the person who recorded it, with its premiums by line as
    reported and the count of lines that have none (unknown, never zero)."""
    out = OutcomeOut.model_validate(outcome)
    out.recorded_by = user_summary(db, outcome.recorded_by_user_id, submission.organisation_id)
    rows = by_line.get(outcome.id, [])
    out.line_premiums = [LinePremiumOut.model_validate(r) for r in rows]
    if outcome.kind in outcomes.WITH_LINE_PREMIUMS:
        dropped = submission.dropped
        lines = [line for line in submission.lines or [] if line not in dropped]
        out.lines_unknown = len(set(lines) - {str(r.line) for r in rows})
    return out


def outcomes_out(db: Session, submission: Submission) -> list[OutcomeOut]:
    found = outcomes.of(db, submission)
    by_line = outcomes.line_premiums_of(db, [o.id for o in found])
    return [_outcome_out(db, submission, o, by_line) for o in found]


def handoff_out(db: Session, submission: Submission, user: User) -> HandoffOut:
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
            continue  # a dropped line leaves the recommendations (DP10)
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
    event = notes.last_hand_off(db, submission)
    handed_off = (
        HandedOff(
            by=user_summary(db, event.actor_user_id, org),
            at=event.occurred_at,
            note=(event.details or {}).get("note"),
            endorsements=(event.details or {}).get("endorsements", {}),
            settled=[line["text"] for line in (event.details or {}).get("settled", [])],
            changed_since=[LaterChange(**c) for c in changed_since(submission, event.occurred_at)],
        )
        if event is not None
        else None
    )
    open_now = submission.stage == Stage.IN_REVIEW
    warnings = settled.warnings(db, submission, user) if open_now else []
    for warning in warnings:  # only here: the log knows one again by its stored words
        warning.text = notes.on_screen(warning.text)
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
        warnings=warnings,
        outcomes=outcomes_out(db, submission),
        quote_snapshot=_snapshot_out(db, submission),
    )


def _snapshot_out(db: Session, submission: Submission) -> QuoteSnapshotOut | None:
    from app.handoff import snapshot

    found = snapshot.of(db, submission)
    if found is None:
        return None
    return QuoteSnapshotOut(
        taken_at=found.taken_at, reconstructed=found.reconstructed, known=found.known or {}
    )


# -- the outcome import ---------------------------------------------------------------------

# The rows that wait, a page at a time; the latest settled rows; the latest imports.
IMPORT_PAGE = 50
SETTLED_SHOWN = 20
IMPORTS_SHOWN = 20


def import_out(db: Session, outcome_import: OutcomeImport, offset: int = 0) -> OutcomeImportOut:
    """An outcome import, with one page of the rows that wait for a person (from
    `offset`) and the latest rows a person settled: never every row of a large file."""
    from app.handoff import imports

    org = outcome_import.organisation_id
    entries = list(outcome_import.unmatched or [])
    waiting = [e for e in entries if e["state"] == imports.WAITING]
    settled = [e for e in entries if e["state"] != imports.WAITING]
    offset = max(0, min(offset, max(len(waiting) - 1, 0)))
    shown = waiting[offset : offset + IMPORT_PAGE] + settled[-SETTLED_SHOWN:]
    people = people_names(
        db,
        [
            outcome_import.loaded_by_user_id,
            *(uuid.UUID(e["settled_by_user_id"]) for e in shown if e.get("settled_by_user_id")),
        ],
        org,
    )
    return OutcomeImportOut(
        id=outcome_import.id,
        filename=outcome_import.filename,
        loaded_by=people.get(outcome_import.loaded_by_user_id)
        if outcome_import.loaded_by_user_id
        else None,
        loaded_at=outcome_import.created_at,
        status=str(outcome_import.status),
        row_count=outcome_import.row_count,
        matched=outcome_import.matched or 0,
        waiting=len(waiting),
        settled=len(settled),
        offset=offset,
        page_size=IMPORT_PAGE,
        rows=[
            ImportRowOut(
                line=e["line"],
                row=e.get("row", {}),
                problem=e["problem"],
                reason=e.get("reason", ""),
                candidates=e.get("candidates", []),
                state=e["state"],
                reference=e.get("reference"),
                dismiss_reason=e.get("dismiss_reason"),
                settled_by=people.get(uuid.UUID(e["settled_by_user_id"]))
                if e.get("settled_by_user_id")
                else None,
                settled_at=e.get("settled_at"),
            )
            for e in shown
        ],
    )


def imports_out(db: Session, organisation_id: uuid.UUID) -> OutcomeImportsOut:
    """The latest imports, newest first, each with its first page of waiting rows."""
    from app.handoff import imports

    return OutcomeImportsOut(
        imports=[import_out(db, i) for i in imports.imports_of(db, organisation_id, IMPORTS_SHOWN)],
        columns=list(imports.COLUMNS),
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
