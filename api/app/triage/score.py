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
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app import clock
from app.enums import (
    Decision,
    Line,
    RuleOutcome,
    RuleResultKind,
    RuleSubject,
    ScoreState,
    Tier,
)
from app.models import (
    ConfigVersion,
    GuideNote,
    GuidePassage,
    Rule,
    RuleEvaluation,
    RuleResult,
    Score,
    Submission,
)
from app.rules.industry import MISSING_WORDS, Industry, industry_of
from app.rules.values import LINE_LABELS, Reader, Subject
from app.rules.vocabulary import Vocabulary, vocabulary
from app.rules.wording import OUTCOME_WORDS, outcome_label, word_rule
from app.triage import hit_ratio as hr
from app.triage import profitability
from app.triage.settings import Settings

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


def _missing_label(vocab: Vocabulary, key: str, industry: Industry | str) -> str:
    if key in ("industry_type", "industry_segment") and isinstance(industry, str):
        words = MISSING_WORDS[industry]  # type: ignore[index]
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


def work_out(
    db: Session,
    submission: Submission,
    evaluation: RuleEvaluation,
    settings: Settings,
    *,
    as_of: date | None = None,
) -> Worked:
    """The score of `submission` from `evaluation` (a run of appetite rules) and
    `settings`, with everything behind it. Writes nothing."""
    as_of = as_of or clock.today(db, submission.organisation_id)
    org = submission.organisation_id
    if evaluation.organisation_id != org:
        raise ValueError("The evaluation belongs to another organisation")
    version = db.scalars(
        select(ConfigVersion).where(
            ConfigVersion.id == evaluation.version_id, ConfigVersion.organisation_id == org
        )
    ).one()
    vocab = vocabulary(db, submission.organisation_id, version)
    reader = Reader(db, submission, version)
    industry = industry_of(db, submission, version)
    lines = [Line(x) for x in submission.lines]
    rules = {
        r.id: r
        for r in db.scalars(
            select(Rule).where(Rule.version_id == version.id, Rule.organisation_id == org)
        )
    }
    results = list(
        db.scalars(
            select(RuleResult).where(
                RuleResult.evaluation_id == evaluation.id, RuleResult.organisation_id == org
            )
        )
    )
    passages = {
        p.id: p
        for p in db.scalars(
            select(GuidePassage).where(
                GuidePassage.version_id == version.id, GuidePassage.organisation_id == org
            )
        )
    }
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
    load = profitability.current_load(db, submission.organisation_id)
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
            row = profitability.lookup(db, load, line, state, industry.key)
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
    factors[2]["evidence"] = {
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
    likelihood = {
        "level": record.level,
        "level_words": hr.LEVEL_WORDS[record.level] if record.level else "Not enough history",
        "words": hr.record_words(broker_name, record),
        "helps": None if hit_value is None or hit_value == 50 else hit_value > 50,
        "since": record.since.isoformat(),
        "until": record.until.isoformat(),
        "book_binds": record.book_binds,
        "book_quotes": record.book_quotes,
        "k": _s(record.k),
        "min_quotes": record.min_quotes,
        "days_to_effective_date": days.value,
    }

    # -- the reasons, worded by code -------------------------------------------------------------
    reasons = _reasons(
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
    notes = [
        {"text": n.text, "passage": passage_of_note(passages, n)}
        for n in db.scalars(
            select(GuideNote)
            .where(
                GuideNote.version_id == version.id,
                GuideNote.organisation_id == org,
                GuideNote.decision == Decision.CONFIRMED,
            )
            .order_by(GuideNote.created_at)
        )
    ]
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
    )


def passage_of_note(
    passages: dict[uuid.UUID, GuidePassage], note: GuideNote
) -> dict[str, Any] | None:
    p = passages.get(note.passage_id) if note.passage_id else None
    return {"id": str(p.id), "locator": p.locator, "text": p.text} if p else None


def _reasons(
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
