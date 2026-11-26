"""The priority score (contract section 6, plan section 9b), worked out from one run of
the appetite rules, the profitability table and the broker's record.

Three states. **Decline suggested** when every requested line is Adverse, or a rule
suggests declining the submission itself. **Needs information** when a rule that could
suggest a decline could not be evaluated. Otherwise **scored**: 0 to 100, the weighted
average of the factors that could be worked out (appetite fit, profitability, hit
ratio), the weights of those left out shared among the rest. The tier comes from the
rules that applied, never from the number (P22). Nothing here declines anything.

Everything a person needs to see why is kept with the score (`score.factors`): each
factor with its value, weight, the weight used and, when left out, why; each requested
line with its tier, the rules that applied, their passages and the facts they read; the
broker's record; the reasons, worded by code. A score is a snapshot: a later change of
the table or the settings does not rewrite it.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from functools import partial
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app import clock
from app.enums import (
    Decision,
    Evidence,
    Line,
    RuleOutcome,
    RuleResultKind,
    RuleSubject,
    ScoreState,
    SpottedFlagStatus,
    Tier,
)
from app.models import (
    BindModel,
    ConfigVersion,
    GuideNote,
    GuidePassage,
    Rule,
    RuleEvaluation,
    RuleResult,
    Score,
    Submission,
)
from app.people import names as people_names
from app.rules.industry import MISSING_WORDS, Industry, Missing, industry_of
from app.rules.values import LINE_LABELS, Reader, Subject
from app.rules.vocabulary import Vocabulary, vocabulary
from app.rules.wording import OUTCOME_WORDS, outcome_label, word_rule
from app.triage import hit_ratio as hr
from app.triage import profitability
from app.triage.settings import Settings

# What a version holds, read once while many submissions are scored at once (a replay):
# its rules, passages, notes and vocabulary, and the profitability table.
_CACHE: ContextVar[dict[Any, Any] | None] = ContextVar("triage_cache", default=None)


@contextmanager
def caching() -> Iterator[None]:
    """Keep what a version holds for the duration of the block (a replay)."""
    token = _CACHE.set({})
    try:
        yield
    finally:
        _CACHE.reset(token)


def _cached(key: Any, make: Callable[[], Any]) -> Any:
    found = _CACHE.get()
    if found is None:
        return make()
    if key not in found:
        found[key] = make()
    return found[key]


APPETITE_START = Decimal(50)
SCORED_RULES = (RuleOutcome.PREFER, RuleOutcome.FLAG, RuleOutcome.DECLINE)
FACTOR_LABELS = {
    "appetite": "Appetite fit",
    "profitability": "Profitability",
    "hit_ratio": "Hit ratio",
}
# What a missing record is called when a rule needs it (`RECORDS_MISSING`).
_RECORD_WORDS = {
    "vehicles": "Vehicles",
    "vehicle_list": "The list of vehicles",
    "exposures": "Exposures",
    "underlying": "Underlying policies",
    "named_insureds": "Named insureds",
    "locations": "Premises",
    "buildings": "Buildings",
    "loss_runs": "Loss runs",
}
_TIER_RANK = {"adverse": 4, "caution": 3, "attractive": 2, "note": 1, "none": 0}
_OUTCOME_TIER = {
    RuleOutcome.DECLINE: "adverse",
    RuleOutcome.FLAG: "caution",
    RuleOutcome.PREFER: "attractive",
    # Structure 1 reads the guide's Considered and N/A as the notes they were before.
    RuleOutcome.CONSIDER: "note",
    RuleOutcome.NA: "note",
    RuleOutcome.COMMENT: "note",
}


def _q(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _s(value: Decimal | None) -> str | None:
    return None if value is None else str(_q(value))


def whole(value: Decimal | None) -> str:
    """A score or factor as people read it: a whole number."""
    if value is None:
        return "unknown"
    return str(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


@dataclass
class Worked:
    """What `work_out` found, before it is stored."""

    state: ScoreState
    value: Decimal | None
    tier: Tier
    factors: dict[str, Any]
    # The values it rested on: (subject type, subject id, field), for `decision_basis`.
    reads: list[tuple[str, uuid.UUID, str]]
    # The playbook and likelihood model versions it used, if any (depth contract 4.1).
    playbook_version_id: uuid.UUID | None = None
    bind_model_version_id: uuid.UUID | None = None


def _missing_label(vocab: Vocabulary, key: str, industry: Industry | Missing) -> str:
    if key in ("industry_type", "industry_segment") and isinstance(industry, str):
        words = MISSING_WORDS[industry]
        return f"{vocab.fields[key].label} ({words[:1].lower()}{words[1:]})"
    if key in _RECORD_WORDS:
        return _RECORD_WORDS[key]
    found = vocab.fields.get(key)
    return found.label if found else key.replace("_", " ").capitalize()


def _facts(results: list[RuleResult]) -> dict[tuple[str, str, str], dict[str, Any]]:
    seen: dict[tuple[str, str, str], dict[str, Any]] = {}
    for result in results:
        for fact in result.facts_read or []:
            seen.setdefault((fact["subject_type"], fact["subject_id"], fact["field"]), fact)
    return seen


@dataclass
class Playbook:
    """The playbook a score reads (depth contract D4): its approved version, a run of its
    rules on the submission, and the submission's spotted flags read under it."""

    version: ConfigVersion
    results: list[RuleResult]


def results_of(db: Session, evaluation: RuleEvaluation) -> list[RuleResult]:
    """The results of one rule run, as kept."""
    return list(
        db.scalars(
            select(RuleResult).where(
                RuleResult.evaluation_id == evaluation.id,
                RuleResult.organisation_id == evaluation.organisation_id,
            )
        )
    )


def work_out(
    db: Session,
    submission: Submission,
    evaluation: RuleEvaluation,
    settings: Settings,
    *,
    as_of: date | None = None,
    playbook: Playbook | None = None,
    bind_model: tuple[ConfigVersion, BindModel] | None = None,
) -> Worked:
    """The score of `submission` from `evaluation` (a run of appetite rules) and
    `settings`, with everything behind it. Writes nothing."""
    org = submission.organisation_id
    if evaluation.organisation_id != org:
        raise ValueError("The evaluation belongs to another organisation")
    version = db.scalars(
        select(ConfigVersion).where(
            ConfigVersion.id == evaluation.version_id, ConfigVersion.organisation_id == org
        )
    ).one()
    return work_out_from(
        db,
        submission,
        version,
        results_of(db, evaluation),
        settings,
        as_of=as_of,
        playbook=playbook,
        bind_model=bind_model,
    )


def work_out_from(
    db: Session,
    submission: Submission,
    version: ConfigVersion,
    results: list[RuleResult],
    settings: Settings,
    *,
    as_of: date | None = None,
    playbook: Playbook | None = None,
    bind_model: tuple[ConfigVersion, BindModel] | None = None,
) -> Worked:
    """The score from the results of `version`'s appetite rules, kept or worked out in
    memory (a replay). Writes nothing."""
    as_of = as_of or clock.today(db, submission.organisation_id)
    org = submission.organisation_id
    vocab = _cached(("vocab", version.id), lambda: vocabulary(db, org, version))
    reader = Reader(db, submission, version)
    # The industry type follows from the SIC code under the version: read once per pair.
    industry: Industry | Missing = _cached(
        ("industry", version.id, submission.insured.sic_code),
        lambda: industry_of(db, submission, version),
    )
    # A line a person dropped (DP10) stays on the file but leaves the tier, the score and
    # the missing list: its rule results, profitability and governing state are not read.
    dropped = submission.dropped
    lines = [Line(x) for x in submission.lines if x not in dropped]
    rules = _rules_of(db, org, version.id)
    results = list(results)
    passages = _passages_of(db, org, version.id)
    results.sort(key=lambda r: rules[r.rule_id].ordinal)

    def passage_of(rule: Rule) -> dict[str, Any] | None:
        p = passages.get(rule.passage_id) if rule.passage_id else None
        if p is None:
            return None
        return {"id": str(p.id), "locator": p.locator, "text": p.text, "context": p.context}

    # -- each rule that applied, by line --------------------------------------------
    by_line: dict[str, list[dict[str, Any]]] = {x.value: [] for x in lines}
    on_submission: list[dict[str, Any]] = []
    unevaluated: list[dict[str, Any]] = []
    declined_lines: set[str] = set()
    whole_decline = False
    decline_unknown = False
    evaluable = False
    counted: dict[str, Decimal] = {}  # passage (or rule) -> signed points
    appetite_rules: list[dict[str, Any]] = []
    for result in results:
        rule = rules[result.rule_id]
        outcome = RuleOutcome(rule.outcome)
        if outcome == RuleOutcome.RECOMMEND:
            continue
        kind = RuleResultKind(result.result)
        if _only_dropped(rule, result, dropped):
            continue
        if kind == RuleResultKind.COULD_NOT_EVALUATE and _unknown_only_on_dropped(
            rule, result, dropped, lines, reader
        ):
            continue
        # Any appetite rule with a known result, a Note included: the guide was read for
        # this submission, and appetite fit starts from 50 (contract section 6).
        if kind in (RuleResultKind.FIRED, RuleResultKind.DID_NOT_FIRE):
            evaluable = True
        if kind == RuleResultKind.COULD_NOT_EVALUATE:
            if outcome == RuleOutcome.DECLINE:
                decline_unknown = True
            if outcome in SCORED_RULES:
                unevaluated.append(
                    {
                        "rule_id": str(rule.id),
                        "name": rule.name,
                        "outcome": outcome.value,
                        "word": outcome_label(outcome, rule.applies_to),
                        "line": rule.line.value if rule.line else None,
                        "missing_fields": list(result.missing_fields or []),
                    }
                )
            continue
        if kind != RuleResultKind.FIRED:
            continue
        subjects = list(result.subjects or [])
        subject_lines = sorted(
            {s["line"] for s in subjects if s.get("line") in by_line},
            key=lambda x: [y.value for y in Line].index(x),
        )
        on_whole = not subject_lines
        entry_points: Decimal | None = None
        is_counted = False
        if outcome in SCORED_RULES and not (outcome == RuleOutcome.DECLINE and on_whole):
            magnitude = (
                Decimal(rule.points)
                if rule.points is not None
                else (
                    settings.points_prefer
                    if outcome == RuleOutcome.PREFER
                    else settings.points_flag
                )
            )
            signed = magnitude if outcome == RuleOutcome.PREFER else -magnitude
            key = f"passage:{rule.passage_id}" if rule.passage_id else f"rule:{rule.id}"
            if key not in counted:
                counted[key] = signed
                is_counted = True
            entry_points = signed
        if outcome == RuleOutcome.DECLINE:
            if on_whole:
                whole_decline = True
            declined_lines.update(subject_lines)
        entry = {
            "rule_id": str(rule.id),
            "name": rule.name,
            "rule_set": rule.rule_set,
            "outcome": outcome.value,
            "tier": _OUTCOME_TIER.get(outcome, "none"),
            "word": outcome_label(outcome, rule.applies_to),
            "message": rule.message,
            "wording": word_rule(vocab, rule),
            "passage": passage_of(rule),
            "subjects": [s.get("label") for s in subjects],
            "facts": [
                {"field": f["field"], "status": f.get("status"), "fact_id": f.get("fact_id")}
                for f in (result.facts_read or [])
            ],
            "points": _s(entry_points),
            "counted": is_counted,
        }
        appetite_rules.append(entry)
        if on_whole:
            on_submission.append(entry)
        for line in subject_lines:
            by_line[line].append(entry)

    # -- the playbook's flags, once per passage (D4, contract section 6) ------------------
    playbook_flags = _playbook_flags(db, submission, playbook, settings, dropped)
    for flag in playbook_flags:
        if flag["counted"]:
            counted[flag["key"]] = Decimal(flag["points"])

    # -- the tier, from the rules that applied (P22) ------------------------------------
    def tier_of(entries: list[dict[str, Any]]) -> str:
        return max((e["tier"] for e in entries), key=lambda t: _TIER_RANK[t], default="none")

    fired_outcomes = {e["outcome"] for e in appetite_rules}
    tier = (
        Tier.ADVERSE
        if RuleOutcome.DECLINE.value in fired_outcomes
        else Tier.CAUTION
        if RuleOutcome.FLAG.value in fired_outcomes
        else Tier.ATTRACTIVE
        if RuleOutcome.PREFER.value in fired_outcomes
        else Tier.NONE
    )

    # -- appetite fit -------------------------------------------------------------------
    appetite_value: Decimal | None = None
    appetite_why: str | None = None
    if evaluable:
        appetite_value = _q(
            min(max(APPETITE_START + sum(counted.values(), Decimal(0)), Decimal(0)), Decimal(100))
        )
    else:
        appetite_why = "no appetite rule could be evaluated"

    # -- profitability, per line ----------------------------------------------------------
    load = _cached(("load", org), lambda: profitability.current_load(db, org))
    line_rows: list[dict[str, Any]] = []
    profitable: list[tuple[Decimal, str]] = []
    reads: list[tuple[str, uuid.UUID, str]] = []
    for line in lines:
        subject = Subject(RuleSubject.LINE, line.value, line, LINE_LABELS[line.value])
        state_read = reader.read(subject, "governing_state")
        reads.append(
            ("submission", submission.id, f"requested_coverage.{line.value}.governing_state")
        )
        state = None if state_read.missing else str(state_read.value).strip().upper()
        row = None
        why: str | None = None
        points: Decimal | None = None
        if isinstance(industry, str):
            why = "industry type missing"
        elif state is None:
            why = "governing state missing"
        elif load is None:
            why = "no profitability table loaded"
        else:
            row = _cached(
                ("profitability", load.id, line, state, industry.key),
                partial(profitability.lookup, db, load, line, state, industry.key),
            )
            if row is None:
                why = "no tier"
            elif row.tier not in settings.tier_points:
                why = f"tier {row.tier} has no points in the score settings"
            else:
                points = settings.tier_points[row.tier]
                profitable.append((points, line.value))
        line_rows.append(
            {
                "line": line.value,
                "label": LINE_LABELS[line.value],
                "tier": tier_of(by_line[line.value]),
                "decline_suggested": line.value in declined_lines,
                "rules": by_line[line.value],
                "governing_state": state,
                "governing_state_facts": [
                    {"field": f["field"], "status": f.get("status")} for f in state_read.facts
                ],
                "profitability": {
                    "tier": row.tier if row else None,
                    "points": _s(points),
                    "note": row.note if row else None,
                    "row": (
                        {
                            "line": row.line.value if hasattr(row.line, "value") else row.line,
                            "state": row.state,
                            "industry_type": row.industry_type_key,
                            "tier": row.tier,
                            "note": row.note,
                        }
                        if row
                        else None
                    ),
                    "why_none": why,
                    "lowest": False,
                },
            }
        )
    profitability_value: Decimal | None = None
    profitability_why: str | None = None
    if profitable:
        lowest_points, lowest_line = min(profitable)
        profitability_value = _q(lowest_points)
        for row_out in line_rows:
            if row_out["line"] == lowest_line:
                row_out["profitability"]["lowest"] = True
    else:
        profitability_why = (
            "no profitability table loaded"
            if load is None
            else "the industry type is missing"
            if isinstance(industry, str)
            else "no requested line has a tier"
        )

    # -- the broker's record ----------------------------------------------------------------
    record = hr.hit_ratio(
        db,
        submission.organisation_id,
        submission.broker_id,
        as_of=as_of,
        k=settings.hit_ratio_k,
        min_quotes=settings.hit_ratio_min_quotes,
    )
    hit_value = record.factor
    hit_why = None
    if hit_value is None:
        hit_why = (
            "no quotes in the book to compare with"
            if record.book_average is None
            else (f"not enough history: {record.quotes} of the {record.min_quotes} quotes needed")
        )
    broker_name = submission.broker.name if submission.broker else "This broker"

    # -- the likelihood model, when one is approved (D6) ---------------------------------
    model_part: dict[str, Any] | None = None
    if bind_model is not None:
        model_part = _model_part(
            db, submission, bind_model, reader, industry, lines, as_of, record.book_average
        )
        if model_part["evaluated"]:
            hit_value = Decimal(model_part["factor"])
            hit_why = None

    # -- the weighted average ------------------------------------------------------------------
    raw = [
        ("appetite", appetite_value, settings.weight_appetite, appetite_why),
        ("profitability", profitability_value, settings.weight_profitability, profitability_why),
        ("hit_ratio", hit_value, settings.weight_hit_ratio, hit_why),
    ]
    all_weight = sum((w for _, _, w, _ in raw), Decimal(0))
    present_weight = sum((w for _, v, w, _ in raw if v is not None), Decimal(0))
    value: Decimal | None = None
    if present_weight > 0:
        value = _q(sum((w * v for _, v, w, _ in raw if v is not None), Decimal(0)) / present_weight)
    factors: list[dict[str, Any]] = []
    for key, v, w, why in raw:
        used = (
            _q(w * all_weight / present_weight)
            if v is not None and present_weight > 0
            else Decimal(0)
        )
        factors.append(
            {
                "key": key,
                "label": FACTOR_LABELS[key],
                "value": _s(v),
                "weight": _s(w),
                "weight_used": _s(used),
                "left_out_because": why,
            }
        )
    factors[0]["evidence"] = {
        "playbook_flags": [f["key"] for f in playbook_flags if f["counted"]],
        "start": _s(APPETITE_START),
        "passages_counted": len(counted),
        "points": {k: _s(v) for k, v in counted.items()},
        "rules": [e["rule_id"] for e in appetite_rules if e["counted"]],
    }
    factors[1]["evidence"] = {
        "lines": [
            {
                "line": r["line"],
                **{k: r["profitability"][k] for k in ("tier", "points", "why_none")},
                "state": r["governing_state"],
            }
            for r in line_rows
        ],
        "table": (
            {"id": str(load.id), "filename": load.filename, "synthetic": load.synthetic}
            if load
            else None
        ),
    }
    if model_part is not None and model_part["evaluated"]:
        factors[2]["label"] = "Likelihood model"
    factors[2]["evidence"] = {
        "model": model_part,
        "broker_id": str(submission.broker_id),
        "broker": broker_name,
        "binds": record.binds,
        "quotes": record.quotes,
        "ratio": _s(record.ratio),
        "adjusted_ratio": _s(record.adjusted_ratio),
        "book_average": _s(record.book_average),
        "level": record.level,
        "enough_history": record.enough_history,
        "synthetic_quotes": record.book_synthetic,
    }

    # -- the state -----------------------------------------------------------------------------
    every_line = bool(lines) and declined_lines >= {x.value for x in lines}
    missing: list[dict[str, Any]] = []
    for item in unevaluated:
        for key in item["missing_fields"]:
            found = next((m for m in missing if m["field"] == key), None)
            if found is None:
                found = {
                    "field": key,
                    "label": _missing_label(vocab, key, industry),
                    "rules": 0,
                    "blocks_decline": False,
                }
                missing.append(found)
            found["rules"] += 1
            if item["outcome"] == RuleOutcome.DECLINE.value:
                found["blocks_decline"] = True
    # Contract section 6: a decline rule that could not be evaluated means needs
    # information, whatever else applied; only then is a decline suggested.
    if decline_unknown:
        state = ScoreState.NEEDS_INFORMATION
    elif whole_decline or every_line:
        state = ScoreState.DECLINE_SUGGESTED
    elif value is None:
        state = ScoreState.NEEDS_INFORMATION
        missing.append(
            {
                "field": "score",
                "label": "No factor could be worked out",
                "rules": 0,
                "blocks_decline": False,
            }
        )
    else:
        state = ScoreState.SCORED

    # -- the likelihood to bind and the days to the effective date (P23) ------------------------
    days = reader.read(
        Subject(RuleSubject.SUBMISSION, submission, None, "The submission", submission.id),
        "days_to_effective_date",
    )
    level = hr.level(hit_value) if model_part and model_part["evaluated"] else record.level
    likelihood = {
        "level": level,
        "level_words": hr.LEVEL_WORDS[level] if level else "Not enough history",
        "words": _model_words(model_part) or _not_evaluated(model_part, broker_name, record),
        "model": model_part,
        "helps": None if hit_value is None or hit_value == 50 else hit_value > 50,
        "since": record.since.isoformat(),
        "until": record.until.isoformat(),
        "book_binds": record.book_binds,
        "book_quotes": record.book_quotes,
        "k": _s(record.k),
        "min_quotes": record.min_quotes,
        "days_to_effective_date": days.value,
        "records": _records(db, submission, industry, version, settings, as_of, record),
    }

    # -- the reasons, worded by code -------------------------------------------------------------
    reasons = _reasons(
        playbook_flags,
        line_rows,
        on_submission,
        unevaluated,
        missing,
        profitability_value,
        likelihood,
        hit_value,
        submission.broker_id,
    )

    # -- the facts read, and what needs a person -----------------------------------------------
    facts = _facts(results)
    status_counts: dict[str, int] = {}
    for fact in facts.values():
        status = str(fact.get("status") or "proposed")
        status_counts[status] = status_counts.get(status, 0) + 1
    confirmed_notes = _cached(
        ("notes", version.id),
        lambda: list(
            db.scalars(
                select(GuideNote)
                .where(
                    GuideNote.version_id == version.id,
                    GuideNote.organisation_id == org,
                    GuideNote.decision == Decision.CONFIRMED,
                )
                .order_by(GuideNote.created_at)
            )
        ),
    )
    notes = [{"text": n.text, "passage": passage_of_note(passages, n)} for n in confirmed_notes]
    reads += [(f["subject_type"], uuid.UUID(f["subject_id"]), f["field"]) for f in facts.values()]
    # The values triage watches although no rule result lists them (`run._relevant`).
    reads += [
        ("insured", submission.insured_id, "sic_code"),
        ("submission", submission.id, "lines"),
        ("submission", submission.id, "effective_date"),
    ]

    return Worked(
        state=state,
        value=value if state == ScoreState.SCORED else None,
        tier=tier,
        factors={
            "factors": factors,
            "reasons": reasons,
            "lines": line_rows,
            "submission_rules": on_submission,
            "unevaluated": unevaluated,
            "missing": missing,
            "notes": notes,
            "likelihood": likelihood,
            "facts_read": status_counts,
            "playbook": (
                {"id": str(playbook.version.id), "number": playbook.version.number}
                if playbook
                else None
            ),
            "playbook_flags": playbook_flags,
            "dropped": [
                {**item, "label": LINE_LABELS.get(item["line"], item["line"])}
                for item in submission.dropped_lines or []
            ],
            "industry": (
                {"missing": industry, "words": MISSING_WORDS[industry]}
                if isinstance(industry, str)
                else {"key": industry.key, "name": industry.name, "segment": industry.segment}
            ),
            "appetite_version": {"id": str(version.id), "number": version.number},
            "settings_version": {"id": str(settings.version_id), "number": settings.number},
            "worked_value": _s(value),
            "as_of": as_of.isoformat(),
        },
        reads=sorted(set(reads), key=lambda r: (r[0], str(r[1]), r[2])),
        playbook_version_id=playbook.version.id if playbook else None,
        bind_model_version_id=(
            uuid.UUID(model_part["version_id"])
            if model_part is not None and model_part["evaluated"]
            else None
        ),
    )


def _model_part(
    db: Session,
    submission: Submission,
    bind_model: tuple[ConfigVersion, BindModel],
    reader: Reader,
    industry: Industry | Missing,
    lines: list[Line],
    as_of: date,
    book_average: Decimal | None,
) -> dict[str, Any]:
    """Read the approved model's inputs and work out its likelihood (`bind_model`)."""
    from app.enums import BrokerKind
    from app.triage import bind_model as bm

    version, model = bind_model
    org = submission.organisation_id
    months, k = bm.window(model)
    reads: dict[str, bm.Read] = {}
    for by, name, key in (
        ("broker", "broker_hit_ratio_vs_book", submission.broker_id),
        (
            "office",
            "office_hit_ratio_vs_book",
            submission.office_id
            or (submission.producer.office_id if submission.producer else None),
        ),
    ):
        if name not in model.inputs:
            continue
        counts = hr.counts_by(db, org, as_of, by, months=months)
        book = hr.Counts(
            sum(c.binds for c in counts.values()), sum(c.quotes for c in counts.values())
        )
        if key is None:
            reads[name] = bm.Read(None, f"no {by} to look up")
            continue
        average = book.ratio
        if average is None:
            reads[name] = bm.Read(None, "no quotes in the book to compare with")
            continue
        mine = counts.get(key, hr.Counts(0, 0))
        adjusted = hr.adjusted_ratio(mine, average, k)
        if adjusted is None:
            reads[name] = bm.Read(None, "no quotes to work a ratio from")
            continue
        points = ((adjusted - average) * 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        reads[name] = bm.Read(
            float(points),
            behind={
                "binds": mine.binds,
                "quotes": mine.quotes,
                "ratio": _s(mine.ratio),
                "adjusted_ratio": str(adjusted.quantize(Decimal("0.0001"))),
                "book_average": str(average.quantize(Decimal("0.0001"))),
                "window_months": months,
                "k": str(k),
            },
        )
    days = reader.read(
        Subject(RuleSubject.SUBMISSION, submission, None, "The submission", submission.id),
        "days_to_effective_date",
    )
    reads["days_to_effective_date"] = (
        bm.Read(None, "no effective date") if days.missing else bm.Read(days.value)
    )
    reads["is_renewal"] = bm.Read("yes" if submission.is_renewal else "no")
    reads["line_count"] = bm.Read(len(lines))
    # A broker record's kind defaults to retailer (depth contract 4.1); no broker is missing.
    reads["broker_kind"] = (
        bm.Read(str(submission.broker.kind or BrokerKind.RETAILER.value))
        if submission.broker
        else bm.Read(None, "no broker")
    )
    if isinstance(industry, str):
        reads["industry_segment"] = bm.Read(None, MISSING_WORDS[industry])
        reads["industry_type"] = bm.Read(None, MISSING_WORDS[industry])
    else:
        reads["industry_segment"] = bm.Read(industry.segment)
        reads["industry_type"] = bm.Read(industry.key)
    return bm.score(version, model, reads, book_average, hr.factor)


def _model_words(model: dict[str, Any] | None) -> str | None:
    """The likelihood model's part in words, written by code."""
    if model is None:
        return None
    synthetic = ", fitted on synthetic outcomes" if model.get("synthetic") else ""
    if not model["evaluated"]:
        return None
    p = Decimal(model["probability"]) * 100
    return (
        f"The likelihood model (version {model['number']}{synthetic}) gives a "
        f"{p.quantize(Decimal('1'), rounding=ROUND_HALF_UP)}% chance that a quote binds, "
        f"against a book average of "
        f"{(Decimal(model['book_average']) * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP)}%."
    )


def _not_evaluated(model: dict[str, Any] | None, broker_name: str, record: hr.HitRatio) -> str:
    """Section 9b's words, and why the approved model could not be used, if one was."""
    words = hr.record_words(broker_name, record)
    if model is None:
        return words
    missing = "; ".join(f"{m['label']}: {m['why']}" for m in model.get("missing", []))
    return (
        f"{words} The likelihood model (version {model['number']}) could not be evaluated "
        f"({missing}), so the broker's adjusted ratio stands."
    )


GROUP_WORDS = {"broker": "Broker", "office": "Office", "industry_type": "Industry type"}


def _records(
    db: Session,
    submission: Submission,
    industry: Industry | Missing,
    version: ConfigVersion,
    settings: Settings,
    as_of: date,
    broker: hr.HitRatio,
) -> list[dict[str, Any]]:
    """The submission's broker's, office's and industry type's hit ratio, each with its
    own counts. Only the broker's reaches the score (plan section 9b) until
    a likelihood model is approved."""
    org = submission.organisation_id
    out: list[dict[str, Any]] = [
        {
            "by": "broker",
            "label": GROUP_WORDS["broker"],
            "name": submission.broker.name if submission.broker else None,
            "binds": broker.binds,
            "quotes": broker.quotes,
            "ratio": _s(broker.ratio),
            "adjusted_ratio": _s(broker.adjusted_ratio),
            "enough_history": broker.enough_history,
            "level": broker.level,
        }
    ]
    office_id = submission.office_id or (
        submission.producer.office_id if submission.producer else None
    )
    groups: list[tuple[str, Any, str | None]] = [
        ("office", office_id, submission.office.name if submission.office else None),
        (
            "industry_type",
            None if isinstance(industry, str) else industry.key,
            None if isinstance(industry, str) else industry.name,
        ),
    ]
    if office_id and not submission.office:
        from app.models import BrokerOffice

        office = db.get(BrokerOffice, office_id)
        groups[0] = ("office", office_id, office.name if office else None)
    whole = hr.Counts(broker.book_binds, broker.book_quotes)
    for by, key, name in groups:
        if key is None:
            out.append(
                {"by": by, "label": GROUP_WORDS[by], "name": None, "binds": 0, "quotes": 0,
                 "ratio": None, "adjusted_ratio": None, "enough_history": False, "level": None,
                 "unknown": True}
            )  # fmt: skip
            continue
        counts = hr.counts_by(db, org, as_of, by, version.id).get(key, hr.Counts(0, 0))
        group = hr.record_of(
            key, counts, whole, settings.hit_ratio_k, settings.hit_ratio_min_quotes
        )
        out.append(
            {
                "by": by,
                "label": GROUP_WORDS[by],
                "name": name,
                "binds": group.binds,
                "quotes": group.quotes,
                "ratio": _s(group.ratio),
                "adjusted_ratio": _s(group.adjusted_ratio),
                "enough_history": group.enough_history,
                "level": group.level,
            }
        )
    return out


def _rules_of(db: Session, org: uuid.UUID, version_id: uuid.UUID) -> dict[uuid.UUID, Rule]:
    def read() -> dict[uuid.UUID, Rule]:
        return {
            r.id: r
            for r in db.scalars(
                select(Rule).where(Rule.version_id == version_id, Rule.organisation_id == org)
            )
        }

    found: dict[uuid.UUID, Rule] = _cached(("rules", version_id), read)
    return found


def _passages_of(
    db: Session, org: uuid.UUID, version_id: uuid.UUID
) -> dict[uuid.UUID, GuidePassage]:
    def read() -> dict[uuid.UUID, GuidePassage]:
        return {
            p.id: p
            for p in db.scalars(
                select(GuidePassage).where(
                    GuidePassage.version_id == version_id, GuidePassage.organisation_id == org
                )
            )
        }

    found: dict[uuid.UUID, GuidePassage] = _cached(("passages", version_id), read)
    return found


def _signature(rule: Rule) -> str:
    """Two passages holding the same rule (the same record, line, conditions and
    outcome) count it once (contract section 6)."""
    import json

    return json.dumps(
        [str(rule.applies_to), str(rule.line or ""), rule.conditions, str(rule.outcome)],
        sort_keys=True,
        default=str,
    )


def _playbook_flags(
    db: Session,
    submission: Submission,
    playbook: Playbook | None,
    settings: Settings,
    dropped: set[str],
) -> list[dict[str, Any]]:
    """Each playbook passage with a fired flag rule or a recorded or confirmed spotted
    flag, taking the flag's points once (D4). A dismissed flag, or one whose quote was not
    found, moves nothing and is listed as such. Each says whether a person confirmed it."""
    from app.models import SpottedFlag

    if playbook is None:
        return []
    org = submission.organisation_id
    version = playbook.version
    rules = _rules_of(db, org, version.id)
    passages = _passages_of(db, org, version.id)
    by_passage: dict[str, dict[str, Any]] = {}

    def entry_for(passage_id: uuid.UUID | None, fallback: str) -> dict[str, Any]:
        key = f"playbook:{passage_id}" if passage_id else f"playbook-rule:{fallback}"
        if key not in by_passage:
            p = passages.get(passage_id) if passage_id else None
            by_passage[key] = {
                "key": key,
                "passage": ({"id": str(p.id), "locator": p.locator, "text": p.text} if p else None),
                "passage_words": f"playbook passage {p.locator}" if p and p.locator else "playbook",
                "rules": [],
                "spotted": [],
                "points": None,
                "counted": False,
                "also": [],
                "statement": "",
                "confirmation": "",
                "signatures": [],
            }
        return by_passage[key]

    for result in sorted(playbook.results, key=lambda r: rules[r.rule_id].ordinal):
        rule = rules[result.rule_id]
        if RuleOutcome(rule.outcome) != RuleOutcome.FLAG:
            continue
        if RuleResultKind(result.result) != RuleResultKind.FIRED:
            continue
        if _only_dropped(rule, result, dropped):
            continue
        entry = entry_for(rule.passage_id, str(rule.id))
        entry["rules"].append(
            {
                "rule_id": str(rule.id),
                "name": rule.name,
                "message": rule.message,
                "subjects": [s.get("label") for s in result.subjects or []],
                "points": str(rule.points) if rule.points is not None else None,
            }
        )
        entry["signatures"].append(_signature(rule))
        entry["statement"] = entry["statement"] or rule.message

    flags = db.scalars(
        select(SpottedFlag)
        .where(
            SpottedFlag.organisation_id == org,
            SpottedFlag.submission_id == submission.id,
            SpottedFlag.version_id == version.id,
            SpottedFlag.is_current.is_(True),
        )
        .order_by(SpottedFlag.created_at, SpottedFlag.id)
    ).all()
    names = people_names(db, (f.decided_by_user_id for f in flags), org)
    for flag in flags:
        counts = flag.status != SpottedFlagStatus.DISMISSED and flag.evidence != Evidence.NOT_FOUND
        entry = entry_for(flag.passage_id, str(flag.id))
        entry["spotted"].append(
            {
                "id": str(flag.id),
                "statement": flag.statement,
                "quote": flag.quote,
                "page": flag.page,
                "document_id": str(flag.document_id) if flag.document_id else None,
                "status": str(flag.status),
                "evidence": str(flag.evidence),
                "counts": counts,
                "confirmed_by": (
                    names.get(flag.decided_by_user_id)
                    if flag.decided_by_user_id and flag.status == SpottedFlagStatus.CONFIRMED
                    else None
                ),
                "reason": flag.reason,
            }
        )
        if counts and not entry["statement"]:
            entry["statement"] = flag.statement

    counted_signatures: dict[str, dict[str, Any]] = {}
    for entry in by_passage.values():
        live_flags = [f for f in entry["spotted"] if f["counts"]]
        if not entry["rules"] and not live_flags:
            entry["statement"] = entry["statement"] or (
                entry["spotted"][0]["statement"] if entry["spotted"] else ""
            )
            entry["confirmation"] = "moves nothing"
            continue
        # The same rule already counted under another passage: counted once, naming both.
        if entry["rules"] and not live_flags:
            earlier = next(
                (counted_signatures[s] for s in entry["signatures"] if s in counted_signatures),
                None,
            )
            if earlier is not None and all(s in counted_signatures for s in entry["signatures"]):
                earlier["also"].append(entry["passage_words"])
                entry["confirmation"] = f"counted once with {earlier['passage_words']}"
                continue
        magnitude = next(
            (Decimal(r["points"]) for r in entry["rules"] if r["points"] is not None),
            settings.points_flag,
        )
        entry["points"] = str(_q(-magnitude))
        entry["counted"] = True
        for signature in entry["signatures"]:
            counted_signatures.setdefault(signature, entry)
        confirmed = [f for f in live_flags if f["status"] == SpottedFlagStatus.CONFIRMED.value]
        if confirmed:
            entry["confirmation"] = f"confirmed by {confirmed[0]['confirmed_by'] or 'a person'}"
        elif live_flags:
            entry["confirmation"] = "not yet confirmed"
        else:
            entry["confirmation"] = "from a rule on the record"
    for entry in by_passage.values():
        if entry["also"]:
            entry["passage_words"] += " and " + " and ".join(entry["also"])
        entry.pop("signatures", None)
    return list(by_passage.values())


def _only_dropped(rule: Rule, result: RuleResult, dropped: set[str]) -> bool:
    """Whether a rule result is about dropped lines only, and so leaves the score."""
    if not dropped:
        return False
    if rule.line is not None and Line(rule.line).value in dropped:
        return True
    lines = {s.get("line") for s in result.subjects or [] if s.get("line")}
    return bool(lines) and lines <= dropped


def _unknown_only_on_dropped(
    rule: Rule, result: RuleResult, dropped: set[str], lines: list[Line], reader: Reader
) -> bool:
    """A rule on every requested line that could not be evaluated names no line: it is
    left out when each line still requested has every value it missed, so only a dropped
    line lacked one (DP10). A missing record (no vehicles, say) is not judged here."""
    if not dropped or not lines or RuleSubject(rule.applies_to) != RuleSubject.LINE:
        return False
    if rule.line is not None or any(s.get("line") for s in result.subjects or []):
        return False
    for line in lines:
        subject = Subject(RuleSubject.LINE, line.value, line, LINE_LABELS[line.value])
        for field in result.missing_fields or []:
            try:
                if reader.read(subject, field).missing:
                    return False
            except (KeyError, ValueError):
                return False  # not a value a line holds: keep the result
    return True


def passage_of_note(
    passages: dict[uuid.UUID, GuidePassage], note: GuideNote
) -> dict[str, Any] | None:
    p = passages.get(note.passage_id) if note.passage_id else None
    return {"id": str(p.id), "locator": p.locator, "text": p.text} if p else None


def _reasons(
    playbook_flags: list[dict[str, Any]],
    line_rows: list[dict[str, Any]],
    on_submission: list[dict[str, Any]],
    unevaluated: list[dict[str, Any]],
    missing: list[dict[str, Any]],
    profitability_value: Decimal | None,
    likelihood: dict[str, Any],
    hit_value: Decimal | None,
    broker_id: uuid.UUID,
) -> list[dict[str, Any]]:
    """Each reason behind the score, in words written by code, most telling first. The
    first three are what the queue shows on hover: two about appetite and book fit and
    one about the likelihood to bind, when there are."""
    hurts: list[dict[str, Any]] = []
    helps: list[dict[str, Any]] = []
    other: list[dict[str, Any]] = []
    for entry in on_submission:
        if entry["outcome"] == RuleOutcome.DECLINE.value:
            hurts.insert(
                0,
                {
                    "text": f"Decline suggested: {entry['message']} ({entry['name']})",
                    "helps": False,
                    "factor": "appetite",
                    "link": f"rule:{entry['rule_id']}",
                },
            )
        elif entry["outcome"] in (RuleOutcome.FLAG.value, RuleOutcome.PREFER.value):
            target = helps if entry["outcome"] == RuleOutcome.PREFER.value else hurts
            target.append(
                {
                    "text": f"{OUTCOME_WORDS[RuleOutcome(entry['outcome'])]}: "
                    f"{entry['message']} ({entry['name']})",
                    "helps": entry["outcome"] == RuleOutcome.PREFER.value,
                    "factor": "appetite",
                    "link": f"rule:{entry['rule_id']}",
                }
            )
    for row in line_rows:
        for entry in row["rules"]:
            if entry["outcome"] == RuleOutcome.DECLINE.value:
                hurts.insert(
                    0,
                    {
                        "text": f"{row['label']}: Adverse, suggested: decline this line "
                        f"({entry['name']})",
                        "helps": False,
                        "factor": "appetite",
                        "link": f"rule:{entry['rule_id']}",
                    },
                )
            elif entry["outcome"] == RuleOutcome.FLAG.value:
                hurts.append(
                    {
                        "text": f"{row['label']}: Caution, {entry['message']} ({entry['name']})",
                        "helps": False,
                        "factor": "appetite",
                        "link": f"rule:{entry['rule_id']}",
                    }
                )
            elif entry["outcome"] == RuleOutcome.PREFER.value:
                helps.append(
                    {
                        "text": f"{row['label']}: Attractive ({entry['name']})",
                        "helps": True,
                        "factor": "appetite",
                        "link": f"rule:{entry['rule_id']}",
                    }
                )
    for flag in playbook_flags:
        if not flag["counted"]:
            continue
        hurts.append(
            {
                "text": f"Playbook flag: {flag['statement']} ({flag['passage_words']}), "
                f"{flag['confirmation']}",
                "helps": False,
                "factor": "appetite",
                "link": f"playbook:{flag['passage']['id'] if flag['passage'] else flag['key']}",
            }
        )
    if missing:
        words = ", ".join(m["label"] for m in missing[:3])
        other.append(
            {
                "text": f"Could not be evaluated: {len(unevaluated)} rule"
                f"{'' if len(unevaluated) == 1 else 's'} need {words}",
                "helps": None,
                "factor": "appetite",
                "link": "missing",
            }
        )
    lowest = next((r for r in line_rows if r["profitability"]["lowest"]), None)
    if lowest is not None and profitability_value is not None:
        p = lowest["profitability"]
        other.append(
            {
                "text": f"Profitability tier {p['tier']} on {lowest['label'].lower()} in "
                f"{lowest['governing_state']}: {whole(profitability_value)} points",
                "helps": profitability_value >= 50,
                "factor": "profitability",
                "link": f"profitability:{lowest['line']}",
            }
        )
    for row in line_rows:
        why = row["profitability"]["why_none"]
        if why and why != "industry type missing":
            other.append(
                {
                    "text": f"{row['label']}: {why}",
                    "helps": None,
                    "factor": "profitability",
                    "link": f"profitability:{row['line']}",
                }
            )
    bind = {
        "text": (
            f"Likelihood to bind {likelihood['level_words'].lower()}: {likelihood['words']}"
            if likelihood["level"]
            else likelihood["words"]
        ),
        "helps": likelihood["helps"],
        "factor": "hit_ratio",
        "link": f"broker:{broker_id}",
    }
    appetite = hurts + helps + other
    return [*appetite[:2], bind, *appetite[2:]]


def store(
    db: Session,
    submission: Submission,
    evaluation: RuleEvaluation,
    settings: Settings,
    worked: Worked,
) -> Score:
    """Keep `worked` as the submission's current score; earlier scores are kept."""
    db.execute(
        update(Score)
        .where(
            Score.organisation_id == submission.organisation_id,
            Score.submission_id == submission.id,
            Score.is_current.is_(True),
        )
        .values(is_current=False)
    )
    db.flush()
    score = Score(
        id=uuid.uuid4(),
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        evaluation_id=evaluation.id,
        settings_version_id=settings.version_id,
        playbook_version_id=worked.playbook_version_id,
        bind_model_version_id=worked.bind_model_version_id,
        state=worked.state,
        value=worked.value,
        tier=worked.tier,
        factors=worked.factors,
        computed_at=datetime.now(UTC),
        is_current=True,
    )
    db.add(score)
    db.flush()
    return score


def current_score(db: Session, submission: Submission) -> Score | None:
    found: Score | None = db.scalar(
        select(Score).where(
            Score.organisation_id == submission.organisation_id,
            Score.submission_id == submission.id,
            Score.is_current.is_(True),
        )
    )
    return found
