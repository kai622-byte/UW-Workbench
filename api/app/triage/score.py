"""The three readings of triage (depth contract section 20), worked out from one run of
the appetite rules, the playbook and the broker's record, each by itself.

- **The appetite tier** (`app.triage.tiers`): each line's tier from the appetite rules
  that fired on it, and the submission's tier as their average.
- **The score**: the weighted average of the components the score settings tick. The
  flag score starts at 50 for every submission and moves only by the playbook's red and
  green flags, once per passage, held between 0 and 100. A ticked component that cannot
  be worked out counts as 50 and says why (T16).
- **The likelihood to bind**: the broker's record (and the likelihood model, when one is
  approved), shown beside the score and part of it only when the hit ratio is ticked.

Three states. **Decline suggested** when every requested line that is not N/A is
Undesirable (`tiers.every_line_undesirable`), or a rule suggests declining the submission
itself; **needs information** when a rule that could suggest a decline could not be
evaluated; otherwise **scored**. Nothing here declines anything, and no score reads the
profitability table (T19).

Everything a person needs to see why is kept with the score (`score.factors`, 20.3). A
score is a snapshot: a later change of the settings does not rewrite it. A score kept from
the earlier structure (whole-path section 6) is never worked out again (20.2).
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app import clock
from app.auth import cases
from app.enums import (
    BrokerKind,
    Decision,
    FactSource,
    FactStatus,
    FlagColour,
    Line,
    RuleOutcome,
    RuleResultKind,
    RuleSubject,
    ScoreComponent,
    ScoreState,
    SpottedFlagStatus,
    Tier,
)
from app.fact_reads import SubmissionFacts
from app.models import (
    BindModel,
    BrokerOffice,
    ConfigVersion,
    GuideNote,
    GuidePassage,
    Rule,
    RuleEvaluation,
    RuleResult,
    Score,
    SpottedFlag,
    Submission,
)
from app.people import names as people_names
from app.rules.industry import MISSING_WORDS, Industry, Missing, industry_of
from app.rules.values import LINE_LABELS, Read, Reader, Subject
from app.rules.vocabulary import Vocabulary, vocabulary
from app.rules.wording import outcome_label, word_rule
from app.triage import hit_ratio as hr
from app.triage import tiers
from app.triage.settings import Settings

STRUCTURE = 2

# What a version holds, read once while many submissions are scored at once (a replay):
# its rules, passages, notes and vocabulary.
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


FLAG_START = Decimal(50)
COUNTS_AS = Decimal(50)
# The appetite rules that set a tier: one that could not be evaluated leaves a line's tier
# in doubt, so it is listed with what it missed.
TIER_RULES = (RuleOutcome.PREFER, RuleOutcome.CONSIDER, RuleOutcome.NA, RuleOutcome.DECLINE)
# A playbook rule's outcome as its flag's colour (T13).
FLAG_COLOURS = {RuleOutcome.FLAG: FlagColour.RED, RuleOutcome.PREFER: FlagColour.GREEN}
COLOUR_WORDS = {FlagColour.RED: "Red flag", FlagColour.GREEN: "Green flag"}
EARLIER_STRUCTURE = (
    "Worked out under the earlier structure, where the worst line set the tier and the "
    "appetite guide, the profitability table and the hit ratio made the score. Kept as it "
    "was; it is not worked out again."
)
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


def _q(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _s(value: Decimal | None) -> str | None:
    return None if value is None else str(_q(value))


def whole(value: Decimal | None) -> str:
    """A score or component as people read it: a whole number."""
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


class EarlierStructure(ValueError):
    """Score settings of the earlier structure: no submission is scored under them."""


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
    """The readings of `submission` from `evaluation` (a run of appetite rules) and
    `settings`, with everything behind them. Writes nothing."""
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


def _amount(held: Any) -> Decimal | None:
    """An amount as held, or None when it cannot be read as a finite amount."""
    try:
        read = Decimal(str(held))
        return read.quantize(Decimal("0.01")) if read.is_finite() else None
    except ArithmeticError:
        return None


def premiums_of(
    db: Session, submission: Submission, *, source: SubmissionFacts | None = None
) -> dict[str, tiers.Premium]:
    """Each requested line's expiring premium as held (depth contract T7), with where it
    came from, whether a person gave it as their estimate and whether a person has
    confirmed it; a line with none is left out. The facts are read once. Used as a weight
    for the line's tier and for nothing else. A value that cannot be read as an amount is
    missing, with its reason: never zero."""
    from app.facts import provider_words
    from app.models import Fact

    facts: dict[str, Fact] = {}
    if source is None:
        candidates = db.scalars(
            select(Fact).where(
                Fact.organisation_id == submission.organisation_id,
                Fact.submission_id == submission.id,
                Fact.subject_type == "submission",
                Fact.subject_id == submission.id,
                Fact.field.like("requested_coverage.%.expiring_premium"),
            )
        ).all()
    else:
        candidates = source.for_submission(submission)
    for fact in candidates:
        if (
            fact.subject_type != "submission"
            or fact.subject_id != submission.id
            or not fact.field.endswith(".expiring_premium")
        ):
            continue
        held = facts.get(fact.field)
        # A person's word over a proposal, then the latest.
        key = (fact.status != FactStatus.PROPOSED, fact.updated_at or fact.created_at)
        if held is None or key > (
            held.status != FactStatus.PROPOSED,
            held.updated_at or held.created_at,
        ):
            facts[fact.field] = fact
    found: dict[str, tiers.Premium] = {}
    for line, block in (submission.requested_coverage or {}).items():
        held = (block or {}).get("expiring_premium")
        if held is None or held == "":
            continue
        given = facts.get(f"requested_coverage.{line}.expiring_premium")
        if given is None:
            label = None
        elif given.source_type == FactSource.USER or given.status == FactStatus.OVERRIDDEN:
            label = "given by a person"
        else:
            label = provider_words(given.provider)
        confirmed = given is None or given.status != FactStatus.PROPOSED
        amount = _amount(held)
        found[line] = tiers.Premium(
            amount,
            label,
            bool(given and given.estimated),
            str(given.id) if given else None,
            confirmed=confirmed,
            unreadable=amount is None,
        )
    return found


@dataclass(frozen=True)
class PlaybookRead:
    """What the playbook's flags are worked out from: its rules and passages, what its rules
    came to on the submission, and the flags spotted there under it."""

    version: ConfigVersion
    rules: dict[uuid.UUID, Rule]
    passages: dict[uuid.UUID, GuidePassage]
    results: list[RuleResult]
    spotted: Sequence[SpottedFlag]
    # The names of the people who decided a spotted flag.
    names: dict[uuid.UUID, str]
    # When the file was last read for it, if it was (`_reading`).
    read: dict[str, Any] | None


@dataclass(frozen=True)
class ModelRead:
    """The approved likelihood model, with what its inputs are worked out from."""

    version: ConfigVersion
    model: BindModel
    # By input: "broker" or "office", which of them the submission's is (None when it has
    # none), and the counts of every one in the model's own window.
    counts: dict[str, tuple[str, uuid.UUID | None, dict[Any, hr.Counts]]]
    days: Read
    is_renewal: bool
    broker_kind: str | None


@dataclass(frozen=True)
class Group:
    """A record shown beside the broker's: the office's or the industry type's."""

    by: str
    key: Any
    name: str | None
    # None when the submission has no such group.
    counts: hr.Counts | None


@dataclass(frozen=True)
class Inputs:
    """What one scoring reads, before anything is worked out from it. Plain values and rows
    already loaded, never the session, the reader or the submission, whose records load when
    they are first used. A test can write one by hand."""

    submission_id: uuid.UUID
    insured_id: uuid.UUID
    version: ConfigVersion
    settings: Settings
    as_of: date
    vocab: Vocabulary
    industry: Industry | Missing
    # The lines requested and not dropped, and the dropped ones as the submission holds them.
    lines: list[Line]
    dropped_lines: list[dict[str, Any]]
    # The appetite version's rules and passages, and its results in the order of the rules.
    rules: dict[uuid.UUID, Rule]
    passages: dict[uuid.UUID, GuidePassage]
    results: list[RuleResult]
    # The rules that lacked only a dropped line's value (`_unknown_only_on_dropped`).
    only_dropped_lacked: set[uuid.UUID]
    # By line.
    premiums: dict[str, tiers.Premium]
    governing_states: dict[str, Read]
    playbook: PlaybookRead | None
    # The broker's record: its counts and the book's, with what they come to.
    record: hr.HitRatio
    broker_name: str | None
    model: ModelRead | None
    # The days to the effective date.
    days: Read
    groups: list[Group]
    # The appetite guide's notes that its owner confirmed.
    notes: list[GuideNote]

    @property
    def dropped(self) -> set[str]:
        return {item["line"] for item in self.dropped_lines}


@dataclass(frozen=True)
class Fired:
    """What the appetite rules came to: each entry a rule that fired, as it is kept."""

    by_line: dict[str, list[dict[str, Any]]]
    # On the submission itself, or on records that give no requested line a tier.
    on_submission: list[dict[str, Any]]
    unevaluated: list[dict[str, Any]]
    # Every line the rules suggest declining, all of them when the submission is.
    declined_lines: set[str]
    whole_decline: bool
    decline_unknown: bool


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
    source: SubmissionFacts | None = None,
) -> Worked:
    """The readings from the results of `version`'s appetite rules, kept or worked out in
    memory (a replay). Writes nothing. Refused under settings of the earlier structure."""
    if not settings.scorable:
        raise EarlierStructure(
            f"score settings version {settings.number} is of the earlier structure, which no "
            "submission is scored under"
        )
    # The hit ratios count every file, whoever's click began this (depth contract 20.3).
    with cases.whole_office(db, writes=False) as book:
        given = _read_inputs(
            db, book, submission, version, results, settings, as_of, playbook, bind_model, source
        )
    return _calculate(given)


def _read_inputs(
    db: Session,
    book: Session,
    submission: Submission,
    version: ConfigVersion,
    results: list[RuleResult],
    settings: Settings,
    as_of: date | None,
    playbook: Playbook | None,
    bind_model: tuple[ConfigVersion, BindModel] | None,
    source: SubmissionFacts | None,
) -> Inputs:
    """Everything one scoring reads, in the order written here: the counts of the hit ratios
    through `book`, all else through `db`. Nothing is asked of the database after it returns."""
    as_of = as_of or clock.today(db, submission.organisation_id)
    org = submission.organisation_id
    vocab = _cached(("vocab", version.id), lambda: vocabulary(db, org, version))
    reader = Reader(db, submission, version, facts=source)
    # The industry type follows from the SIC code under the version: read once per pair.
    industry: Industry | Missing = _cached(
        ("industry", version.id, submission.insured.sic_code),
        lambda: industry_of(db, submission, version),
    )
    # A line a person dropped (DP10) stays on the file but leaves the tier, the score and
    # the missing list: its rule results and governing state are not read.
    dropped = submission.dropped
    lines = [Line(x) for x in submission.lines if x not in dropped]
    rules = _rules_of(db, org, version.id)
    results = list(results)
    passages = _passages_of(db, org, version.id)
    results.sort(key=lambda r: rules[r.rule_id].ordinal)

    return Inputs(
        submission_id=submission.id,
        insured_id=submission.insured_id,
        version=version,
        settings=settings,
        as_of=as_of,
        vocab=vocab,
        industry=industry,
        lines=lines,
        dropped_lines=submission.dropped_lines or [],
        rules=rules,
        passages=passages,
        results=results,
        # Asked before the premiums are read: it reads each line still requested.
        only_dropped_lacked={
            r.rule_id
            for r in results
            if r.result == RuleResultKind.COULD_NOT_EVALUATE
            and rules[r.rule_id].outcome != RuleOutcome.RECOMMEND
            and _unknown_only_on_dropped(rules[r.rule_id], r, dropped, lines, reader)
        },
        premiums=premiums_of(db, submission, source=source),
        governing_states={
            x.value: reader.read(
                Subject(RuleSubject.LINE, x.value, x, LINE_LABELS[x.value]), "governing_state"
            )
            for x in lines
        },
        playbook=_read_playbook(db, submission, playbook),
        record=hr.hit_ratio(
            book,
            submission.organisation_id,
            submission.broker_id,
            as_of=as_of,
            k=settings.hit_ratio_k,
            min_quotes=settings.hit_ratio_min_quotes,
        ),
        broker_name=submission.broker.name if submission.broker else None,
        model=_read_model(book, submission, bind_model, reader, as_of),
        days=_days_to_effective_date(submission, reader),
        groups=_read_groups(db, book, submission, industry, version, as_of),
        notes=_cached(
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
        ),
    )


def _calculate(given: Inputs) -> Worked:
    """The readings, worked out step by step from what was read and nothing else."""
    fired = _rules_that_fired(given)
    line_rows, averaged, average = _line_tiers(given, fired)
    playbook_flags = _playbook_flags(given)
    flag_value, flags = _flag_score(given, playbook_flags)
    components = _components(given, flag_value)
    score_value = _weighted_score(components)
    missing = _missing_values(given, fired.unevaluated)
    state = _state(given, fired, averaged, score_value)
    likelihood_to_bind = _likelihood_to_bind(given, components)
    model_part = likelihood_to_bind["model"]
    reasons = _reasons(
        playbook_flags,
        line_rows,
        fired.on_submission,
        fired.unevaluated,
        missing,
        average,
        components,
        likelihood_to_bind,
        given.record.broker_id,
    )
    facts = _facts(given.results)
    status_counts: dict[str, int] = {}
    for fact in facts.values():
        status = str(fact.get("status") or "proposed")
        status_counts[status] = status_counts.get(status, 0) + 1
    industry, version, settings = given.industry, given.version, given.settings
    return Worked(
        state=state,
        value=score_value if state == ScoreState.SCORED else None,
        tier=average.tier,
        factors={
            "structure": STRUCTURE,
            "tier": average.as_dict(),
            "components": components,
            "flags": flags,
            "likelihood_to_bind": likelihood_to_bind,
            "reasons": reasons,
            "lines": line_rows,
            "submission_rules": fired.on_submission,
            "unevaluated": fired.unevaluated,
            "missing": missing,
            "notes": [
                {"text": n.text, "passage": passage_of_note(given.passages, n)} for n in given.notes
            ],
            "facts_read": status_counts,
            "playbook": flags["playbook"],
            "playbook_flags": playbook_flags,
            "dropped": [
                {**item, "label": LINE_LABELS.get(item["line"], item["line"])}
                for item in given.dropped_lines
            ],
            "industry": (
                {"missing": industry, "words": MISSING_WORDS[industry]}
                if isinstance(industry, str)
                else {"key": industry.key, "name": industry.name, "segment": industry.segment}
            ),
            "appetite_version": {"id": str(version.id), "number": version.number},
            "settings_version": {"id": str(settings.version_id), "number": settings.number},
            "worked_value": _s(score_value),
            "as_of": given.as_of.isoformat(),
        },
        reads=_values_read(given, facts),
        playbook_version_id=given.playbook.version.id if given.playbook else None,
        bind_model_version_id=(
            uuid.UUID(model_part["version_id"])
            if model_part is not None and model_part["evaluated"]
            else None
        ),
    )


def _values_read(
    given: Inputs, facts: dict[tuple[str, str, str], dict[str, Any]]
) -> list[tuple[str, uuid.UUID, str]]:
    """The values the score rests on (`Worked.reads`), those of every rule's result among
    them: a rule that gave no tier, or was on a dropped line, was still read."""
    reads: list[tuple[str, uuid.UUID, str]] = [
        ("submission", given.submission_id, f"requested_coverage.{line.value}.{held}")
        for line in given.lines
        for held in ("governing_state", "expiring_premium")
    ]
    reads += [(f["subject_type"], uuid.UUID(f["subject_id"]), f["field"]) for f in facts.values()]
    # The values triage watches although no rule result lists them (`run._relevant`).
    reads += [
        ("insured", given.insured_id, "sic_code"),
        ("submission", given.submission_id, "lines"),
        ("submission", given.submission_id, "effective_date"),
    ]
    return sorted(set(reads), key=lambda r: (r[0], str(r[1]), r[2]))


def _rules_that_fired(given: Inputs) -> Fired:
    """Which appetite rules count on which line, and which could not be answered."""
    lines, dropped, passages = given.lines, given.dropped, given.passages

    def passage_of(rule: Rule) -> dict[str, Any] | None:
        p = passages.get(rule.passage_id) if rule.passage_id else None
        if p is None:
            return None
        return {"id": str(p.id), "locator": p.locator, "text": p.text, "context": p.context}

    by_line: dict[str, list[dict[str, Any]]] = {x.value: [] for x in lines}
    on_submission: list[dict[str, Any]] = []
    unevaluated: list[dict[str, Any]] = []
    declined_lines: set[str] = set()
    whole_decline = False
    decline_unknown = False
    for result in given.results:
        rule = given.rules[result.rule_id]
        outcome = RuleOutcome(rule.outcome)
        if outcome == RuleOutcome.RECOMMEND:
            continue
        kind = RuleResultKind(result.result)
        if _only_dropped(rule, result, dropped):
            continue
        if kind == RuleResultKind.COULD_NOT_EVALUATE and rule.id in given.only_dropped_lacked:
            continue
        if kind == RuleResultKind.COULD_NOT_EVALUATE:
            if outcome == RuleOutcome.DECLINE:
                decline_unknown = True
            if outcome in TIER_RULES:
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
            key=tiers.line_order,
        )
        # Only a rule on the submission itself counts on every requested line (T4). One
        # that fired on records with no line (a named insured), or only on records of a
        # line not requested, is listed with the submission's rules, as the evaluator kept
        # it, and gives no line a tier.
        on_whole = RuleSubject(rule.applies_to) == RuleSubject.SUBMISSION
        if outcome == RuleOutcome.DECLINE:
            if on_whole:
                whole_decline = True
            declined_lines.update(subject_lines)
        entry = {
            "rule_id": str(rule.id),
            "name": rule.name,
            "rule_set": rule.rule_set,
            "outcome": outcome.value,
            "tier": tiers.of_outcome(outcome).value,
            "word": outcome_label(outcome, rule.applies_to),
            "message": rule.message,
            "wording": word_rule(given.vocab, rule),
            "passage": passage_of(rule),
            "on_submission": on_whole,
            "subjects": [s.get("label") for s in subjects],
            "facts": [
                {"field": f["field"], "status": f.get("status"), "fact_id": f.get("fact_id")}
                for f in (result.facts_read or [])
            ],
        }
        if on_whole or not subject_lines:
            on_submission.append(entry)
        for line in subject_lines:
            by_line[line].append(entry)
    if whole_decline:
        declined_lines.update(x.value for x in lines)
    return Fired(
        by_line, on_submission, unevaluated, declined_lines, whole_decline, decline_unknown
    )


def _line_tiers(
    given: Inputs, fired: Fired
) -> tuple[list[dict[str, Any]], list[tiers.LineIn], tiers.Average]:
    """Each line's tier, the lines that are averaged, and the submission's tier as their
    average (T4 to T6)."""
    by_line, on_submission = fired.by_line, fired.on_submission
    line_rows: list[dict[str, Any]] = []
    averaged: list[tiers.LineIn] = []
    for line in given.lines:
        state_read = given.governing_states[line.value]
        state = None if state_read.missing else str(state_read.value).strip().upper()
        line_tier = tiers.worst(
            [
                *(e["tier"] for e in by_line[line.value]),
                *(e["tier"] for e in on_submission if e["on_submission"]),
            ]
        )
        premium = given.premiums.get(line.value)
        averaged.append(tiers.LineIn(line.value, LINE_LABELS[line.value], line_tier, premium))
        line_rows.append(
            {
                "line": line.value,
                "label": LINE_LABELS[line.value],
                "tier": line_tier.value,
                "word": tiers.word(line_tier),
                "decline_suggested": line.value in fired.declined_lines,
                "rules": by_line[line.value],
                "governing_state": state,
                "governing_state_facts": [
                    {"field": f["field"], "status": f.get("status")} for f in state_read.facts
                ],
                "premium": _premium_out(premium),
            }
        )
    for item in given.dropped_lines:
        line_value = item["line"]
        averaged.append(
            tiers.LineIn(line_value, LINE_LABELS.get(line_value, line_value), Tier.NONE)
        )
    average = tiers.average(averaged, given.settings.tier_values, given.dropped)
    for row in line_rows:
        found = next((x for x in average.lines if x["line"] == row["line"]), None)
        row["value"] = found["value"] if found else None
        row["weight"] = found["weight"] if found else None
        row["left_out"] = next(
            (x["why"] for x in average.left_out if x["line"] == row["line"]), None
        )
    return line_rows, averaged, average


def _flag_score(
    given: Inputs, playbook_flags: list[dict[str, Any]]
) -> tuple[Decimal, dict[str, Any]]:
    """The flag score: 50 moved by the points of the flags that count, held between 0 and
    100 (T12 to T14), and what it rests on."""
    playbook = given.playbook
    flag_points = sum((Decimal(f["points"]) for f in playbook_flags if f["counted"]), Decimal(0))
    flag_value = _q(min(max(FLAG_START + flag_points, Decimal(0)), Decimal(100)))
    flags = {
        "start": _s(FLAG_START),
        "value": _s(flag_value),
        "playbook": (
            {"id": str(playbook.version.id), "number": playbook.version.number}
            if playbook
            else None
        ),
        "passages_counted": sum(1 for f in playbook_flags if f["counted"]),
        "red": sum(1 for f in playbook_flags if f["counted"] and f["colour"] == "red"),
        "green": sum(1 for f in playbook_flags if f["counted"] and f["colour"] == "green"),
        "read": playbook.read if playbook else None,
    }
    flags["words"] = _flag_words(flags)
    return flag_value, flags


def _components(given: Inputs, flag_value: Decimal) -> list[dict[str, Any]]:
    """What each component of the score counts as: a ticked one that cannot be worked out
    counts as 50 and says why (T15, T16)."""
    record = given.record
    hit_why = None
    if record.factor is None:
        hit_why = (
            "no quotes in the book to compare with"
            if record.book_average is None
            else (f"not enough history: {record.quotes} of the {record.min_quotes} quotes needed")
        )
    components: list[dict[str, Any]] = []
    for component in given.settings.components:
        value: Decimal | None = None
        why: str | None = None
        if component.key == ScoreComponent.FLAGS:
            value = flag_value
        elif component.key == ScoreComponent.HIT_RATIO:
            value, why = record.factor, hit_why
        else:
            why = "not available yet"
        components.append(
            {
                "key": component.key.value,
                "label": component.label,
                "on": component.on,
                "available": component.available,
                "always_on": component.always_on,
                "weight": _s(component.weight),
                "value": _s(value),
                "counts_as": _s(value if value is not None else COUNTS_AS)
                if component.on
                else None,
                "counts_as_50_because": why if component.on and value is None else None,
                "why_not_worked_out": why if value is None else None,
            }
        )
    return components


def _weighted_score(components: list[dict[str, Any]]) -> Decimal | None:
    """The average of the ticked components by weight, each taken to two places first; none
    when nothing ticked has a weight."""
    ticked = [(c, Decimal(c["counts_as"]), Decimal(c["weight"])) for c in components if c["on"]]
    weight_sum = sum((w for _, _, w in ticked), Decimal(0))
    return (
        _q(sum((v * w for _, v, w in ticked), Decimal(0)) / weight_sum) if weight_sum > 0 else None
    )


def _missing_values(given: Inputs, unevaluated: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The values the rules that could not be answered lacked, each once, with how many
    rules need it and whether one of them suggests a decline."""
    missing: list[dict[str, Any]] = []
    for item in unevaluated:
        for key in item["missing_fields"]:
            found_missing = next((m for m in missing if m["field"] == key), None)
            if found_missing is None:
                found_missing = {
                    "field": key,
                    "label": _missing_label(given.vocab, key, given.industry),
                    "rules": 0,
                    "blocks_decline": False,
                }
                missing.append(found_missing)
            found_missing["rules"] += 1
            if item["outcome"] == RuleOutcome.DECLINE.value:
                found_missing["blocks_decline"] = True
    return missing


def _state(
    given: Inputs, fired: Fired, averaged: list[tiers.LineIn], score_value: Decimal | None
) -> ScoreState:
    """Needs information, decline suggested or scored, in that order."""
    every_line = tiers.every_line_undesirable(averaged, given.dropped)
    # Contract section 6: a decline rule that could not be evaluated means needs
    # information, whatever else applied; only then is a decline suggested.
    if fired.decline_unknown:
        state = ScoreState.NEEDS_INFORMATION
    elif fired.whole_decline or every_line:
        state = ScoreState.DECLINE_SUGGESTED
    elif score_value is None:
        state = ScoreState.NEEDS_INFORMATION
    else:
        state = ScoreState.SCORED
    return state


def _premium_out(premium: tiers.Premium | None) -> dict[str, Any] | None:
    if premium is None or premium.amount is None:
        return None
    return {
        "amount": str(premium.amount),
        "source": premium.source,
        "estimated": premium.estimated,
        "confirmed": premium.confirmed,
        "fact_id": premium.fact_id,
    }


def _reading(
    db: Session, submission: Submission, playbook: Playbook | None
) -> dict[str, Any] | None:
    """When the file was last read for the playbook in force, if it was (T20)."""
    if playbook is None:
        return None
    from app.guide import spotting

    version_id = playbook.version.id
    if _CACHE.get() is None:
        found = spotting.last_reading(db, submission, version_id)
        at = found.occurred_at if found else None
    else:
        # A replay reads every submission's last reading once.
        at = _cached(
            ("readings", submission.organisation_id),
            lambda: _last_readings(db, submission.organisation_id),
        ).get((submission.id, str(version_id)))
    if at is None:
        return None
    return {"at": at.isoformat(), "version": playbook.version.number}


def _last_readings(db: Session, organisation_id: uuid.UUID) -> dict[tuple[uuid.UUID, str], Any]:
    """When each submission was last read under each playbook version."""
    from app.guide import spotting
    from app.models import ActivityEvent

    found: dict[tuple[uuid.UUID, str], Any] = {}
    for event in db.scalars(
        select(ActivityEvent)
        .where(
            ActivityEvent.organisation_id == organisation_id,
            ActivityEvent.action == spotting.READ,
            ActivityEvent.submission_id.is_not(None),
        )
        .order_by(ActivityEvent.occurred_at)
    ):
        version = (event.details or {}).get("version_id")
        if event.submission_id is not None and version:
            found[(event.submission_id, version)] = event.occurred_at
    return found


def _flag_words(flags: dict[str, Any]) -> str:
    """What the flag score rests on, in words written by code (T20)."""
    if flags["playbook"] is None:
        return "No playbook is approved, so no flag can be raised: the flag score is 50."
    number = flags["playbook"]["number"]
    read = flags["read"]
    if read is None:
        documents = "its documents not read yet"
    else:
        day = datetime.fromisoformat(read["at"]).date()
        documents = f"its documents read for it on {day.day} {day:%B %Y}"
    red, green = flags["red"], flags["green"]
    counted = (
        "no passage flagged"
        if not red and not green
        else ", ".join(
            x
            for x in (
                f"{red} red" if red else "",
                f"{green} green" if green else "",
            )
            if x
        )
        + f" passage{'' if red + green == 1 else 's'} flagged"
    )
    return f"Playbook version {number}: its rules run on the file's values, {documents}; {counted}."


def _likelihood_to_bind(given: Inputs, components: list[dict[str, Any]]) -> dict[str, Any]:
    """The likelihood to bind (T18): the approved model's when it could be worked out, and
    the broker's record's when not, or with no model (D6)."""
    record = given.record
    broker_name = given.broker_name if given.broker_name is not None else "This broker"
    model_part = _model_part(given)
    model_factor: Decimal | None = None
    if model_part is not None and model_part["evaluated"]:
        model_factor = Decimal(model_part["factor"])
    shown_factor = model_factor if model_factor is not None else record.factor
    level = hr.level(model_factor) if model_factor is not None else record.level
    return {
        "level": level,
        "level_words": hr.LEVEL_WORDS[level] if level else "Not enough history",
        "words": _model_words(model_part) or _not_evaluated(model_part, broker_name, record),
        "model": model_part,
        "helps": None if shown_factor is None or shown_factor == 50 else shown_factor > 50,
        "since": record.since.isoformat(),
        "until": record.until.isoformat(),
        "book_binds": record.book_binds,
        "book_quotes": record.book_quotes,
        "k": _s(record.k),
        "min_quotes": record.min_quotes,
        "days_to_effective_date": given.days.value,
        "records": _records(given),
        "hit_ratio": {
            "broker_id": str(record.broker_id),
            "broker": broker_name,
            "binds": record.binds,
            "quotes": record.quotes,
            "ratio": _s(record.ratio),
            "adjusted_ratio": _s(record.adjusted_ratio),
            "book_average": _s(record.book_average),
            "level": record.level,
            "enough_history": record.enough_history,
            "synthetic_quotes": record.book_synthetic,
            "factor": _s(record.factor),
        },
        "in_score": any(c["on"] for c in components if c["key"] == ScoreComponent.HIT_RATIO.value),
    }


def _office_of(submission: Submission) -> uuid.UUID | None:
    """The submission's own office, or else its producer's."""
    return submission.office_id or (submission.producer.office_id if submission.producer else None)


def _days_to_effective_date(submission: Submission, reader: Reader) -> Read:
    return reader.read(
        Subject(RuleSubject.SUBMISSION, submission, None, "The submission", submission.id),
        "days_to_effective_date",
    )


def _read_model(
    book: Session,
    submission: Submission,
    bind_model: tuple[ConfigVersion, BindModel] | None,
    reader: Reader,
    as_of: date,
) -> ModelRead | None:
    """What the approved model's inputs are worked out from. The office is found before any
    count is read, and counts are read only for an input the model has."""
    from app.triage import bind_model as bm

    if bind_model is None:
        return None
    version, model = bind_model
    org = submission.organisation_id
    months, _ = bm.window(model)
    asked = (
        ("broker", "broker_hit_ratio_vs_book", submission.broker_id),
        ("office", "office_hit_ratio_vs_book", _office_of(submission)),
    )
    return ModelRead(
        version=version,
        model=model,
        counts={
            name: (by, key, hr.counts_by(book, org, as_of, by, months=months))
            for by, name, key in asked
            if name in model.inputs
        },
        days=_days_to_effective_date(submission, reader),
        is_renewal=submission.is_renewal,
        # A broker record's kind defaults to retailer (depth contract 4.1); no broker is missing.
        broker_kind=(
            str(submission.broker.kind or BrokerKind.RETAILER.value) if submission.broker else None
        ),
    )


def _model_part(given: Inputs) -> dict[str, Any] | None:
    """The approved model's inputs, and the likelihood worked out from them (`bind_model`)."""
    from app.triage import bind_model as bm

    read = given.model
    if read is None:
        return None
    months, k = bm.window(read.model)
    reads: dict[str, bm.Read] = {}
    for name, (by, key, counts) in read.counts.items():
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
    reads["days_to_effective_date"] = (
        bm.Read(None, "no effective date") if read.days.missing else bm.Read(read.days.value)
    )
    reads["is_renewal"] = bm.Read("yes" if read.is_renewal else "no")
    reads["line_count"] = bm.Read(len(given.lines))
    reads["broker_kind"] = (
        bm.Read(None, "no broker") if read.broker_kind is None else bm.Read(read.broker_kind)
    )
    industry = given.industry
    if isinstance(industry, str):
        reads["industry_segment"] = bm.Read(None, MISSING_WORDS[industry])
        reads["industry_type"] = bm.Read(None, MISSING_WORDS[industry])
    else:
        reads["industry_segment"] = bm.Read(industry.segment)
        reads["industry_type"] = bm.Read(industry.key)
    return bm.score(read.version, read.model, reads, given.record.book_average, hr.factor)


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


def _read_groups(
    db: Session,
    book: Session,
    submission: Submission,
    industry: Industry | Missing,
    version: ConfigVersion,
    as_of: date,
) -> list[Group]:
    """The office's and the industry type's counts, with each one's name."""
    office_id = _office_of(submission)
    office_name = submission.office.name if submission.office else None
    if office_id and not submission.office:
        office = db.get(BrokerOffice, office_id)
        office_name = office.name if office else None
    known = None if isinstance(industry, str) else industry
    groups: list[tuple[str, Any, str | None]] = [
        ("office", office_id, office_name),
        ("industry_type", known.key if known else None, known.name if known else None),
    ]
    return [
        Group(
            by,
            key,
            name,
            None
            if key is None
            else hr.counts_by(book, submission.organisation_id, as_of, by, version.id).get(
                key, hr.Counts(0, 0)
            ),
        )
        for by, key, name in groups
    ]


def _records(given: Inputs) -> list[dict[str, Any]]:
    """The submission's broker's, office's and industry type's hit ratio, each with its
    own counts, shown with the likelihood to bind. Only the broker's is the hit ratio component,
    and only when the score settings tick it (depth contract T17)."""
    broker, settings = given.record, given.settings
    out: list[dict[str, Any]] = [
        {
            "by": "broker",
            "label": GROUP_WORDS["broker"],
            "name": given.broker_name,
            "binds": broker.binds,
            "quotes": broker.quotes,
            "ratio": _s(broker.ratio),
            "adjusted_ratio": _s(broker.adjusted_ratio),
            "enough_history": broker.enough_history,
            "level": broker.level,
        }
    ]
    whole = hr.Counts(broker.book_binds, broker.book_quotes)
    for shown in given.groups:
        by = shown.by
        if shown.counts is None:
            out.append(
                {"by": by, "label": GROUP_WORDS[by], "name": None, "binds": 0, "quotes": 0,
                 "ratio": None, "adjusted_ratio": None, "enough_history": False, "level": None,
                 "unknown": True}
            )  # fmt: skip
            continue
        group = hr.record_of(
            shown.key, shown.counts, whole, settings.hit_ratio_k, settings.hit_ratio_min_quotes
        )
        out.append(
            {
                "by": by,
                "label": GROUP_WORDS[by],
                "name": shown.name,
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


def _read_playbook(
    db: Session, submission: Submission, playbook: Playbook | None
) -> PlaybookRead | None:
    if playbook is None:
        return None
    org = submission.organisation_id
    version = playbook.version
    rules = _rules_of(db, org, version.id)
    passages = _passages_of(db, org, version.id)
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
    read = _reading(db, submission, playbook)
    return PlaybookRead(version, rules, passages, playbook.results, flags, names, read)


def _by_passage(playbook: PlaybookRead, dropped: set[str]) -> dict[str, dict[str, Any]]:
    """Each playbook passage with a fired flag rule, red or green, or a spotted flag, with
    every rule and flag it holds. A flag that does not count (`app.guide.flags.counts`)
    gives its passage no colour and is listed as such. No rule carries points of its own."""
    from app.guide.flags import counts as flag_counts

    rules, passages = playbook.rules, playbook.passages
    by_passage: dict[str, dict[str, Any]] = {}

    def entry_for(passage_id: uuid.UUID | None, fallback: str) -> dict[str, Any]:
        key = f"playbook:{passage_id}" if passage_id else f"playbook-rule:{fallback}"
        if key not in by_passage:
            p = passages.get(passage_id) if passage_id else None
            by_passage[key] = {
                "key": key,
                "colour": None,
                "colour_words": "Flag",
                "colours": set(),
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
        colour = FLAG_COLOURS.get(RuleOutcome(rule.outcome))
        if colour is None:
            continue
        if RuleResultKind(result.result) != RuleResultKind.FIRED:
            continue
        if _only_dropped(rule, result, dropped):
            continue
        entry = entry_for(rule.passage_id, str(rule.id))
        entry["colours"].add(colour)
        entry["rules"].append(
            {
                "rule_id": str(rule.id),
                "name": rule.name,
                "message": rule.message,
                "subjects": [s.get("label") for s in result.subjects or []],
            }
        )
        entry["signatures"].append(_signature(rule))
        entry["statement"] = entry["statement"] or rule.message

    for flag in playbook.spotted:
        counts = flag_counts(flag)
        entry = entry_for(flag.passage_id, str(flag.id))
        if counts:
            entry["colours"].add(FlagColour(flag.colour))
        entry["spotted"].append(
            {
                "id": str(flag.id),
                "colour": str(flag.colour),
                "statement": flag.statement,
                "quote": flag.quote,
                "page": flag.page,
                "document_id": str(flag.document_id) if flag.document_id else None,
                "status": str(flag.status),
                "evidence": str(flag.evidence),
                "counts": counts,
                "confirmed_by": (
                    playbook.names.get(flag.decided_by_user_id)
                    if flag.decided_by_user_id and flag.status == SpottedFlagStatus.CONFIRMED
                    else None
                ),
                "reason": flag.reason,
            }
        )
        if counts and not entry["statement"]:
            entry["statement"] = flag.statement
    return by_passage


def _playbook_flags(given: Inputs) -> list[dict[str, Any]]:
    """Each playbook passage's flag, taking the settings' points for its colour once
    (T12, T13). A rule held by two passages counts once, and a passage with nothing that
    counts moves nothing. Each says whether a person confirmed it."""
    if given.playbook is None:
        return []
    settings = given.settings
    by_passage = _by_passage(given.playbook, given.dropped)
    counted_signatures: dict[str, dict[str, Any]] = {}
    for entry in by_passage.values():
        # One colour per passage, from what counts alone; where a kept version holds both,
        # the red stands (depth contract T13).
        colours = entry.pop("colours")
        if colours:
            colour = FlagColour.RED if FlagColour.RED in colours else FlagColour.GREEN
            entry["colour"], entry["colour_words"] = colour.value, COLOUR_WORDS[colour]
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
        green = entry["colour"] == FlagColour.GREEN.value
        entry["points"] = str(_q(settings.points_prefer if green else -settings.points_flag))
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
    average: tiers.Average,
    components: list[dict[str, Any]],
    likelihood_to_bind: dict[str, Any],
    broker_id: uuid.UUID,
) -> list[dict[str, Any]]:
    """Each reason behind the readings, in words written by code, most telling first.
    Every suggested decline comes first, one for each line (T11), so the queue's hover can
    list them all; then the flags, what could not be evaluated and the tier; the
    likelihood_to_bind is third when there are more. A line's decline and the tier carry
    `marks`, where each tier stands in the words (`tiers.Mark`)."""
    declines: list[dict[str, Any]] = []
    for entry in on_submission:
        if entry["outcome"] == RuleOutcome.DECLINE.value and entry["on_submission"]:
            declines.append(
                {
                    "text": f"Decline suggested: {entry['message']} ({entry['name']})",
                    "helps": False,
                    "factor": "tier",
                    "link": f"rule:{entry['rule_id']}",
                    "decline": True,
                }
            )
    for row in line_rows:
        for entry in row["rules"]:
            if entry["outcome"] == RuleOutcome.DECLINE.value:
                said = (
                    tiers.Sentence()
                    .mark(
                        f"{row['label']}: {tiers.word(Tier.UNDESIRABLE)}",
                        Tier.UNDESIRABLE,
                        row["line"],
                    )
                    .add(f". The guide suggests declining this line ({entry['name']})")
                    .done()
                )
                declines.append(
                    {
                        "text": said.text,
                        "helps": False,
                        "factor": "tier",
                        "link": f"rule:{entry['rule_id']}",
                        "decline": True,
                        "marks": [m.as_dict() for m in said.marks],
                    }
                )
    red: list[dict[str, Any]] = []
    green: list[dict[str, Any]] = []
    for flag in playbook_flags:
        if not flag["counted"]:
            continue
        is_green = flag["colour"] == FlagColour.GREEN.value
        (green if is_green else red).append(
            {
                "text": f"{flag['colour_words']}: {flag['statement']} ({flag['passage_words']}), "
                f"{flag['confirmation']}",
                "helps": is_green,
                "factor": "flags",
                "link": f"playbook:{flag['passage']['id'] if flag['passage'] else flag['key']}",
            }
        )
    other: list[dict[str, Any]] = []
    if missing:
        words = ", ".join(m["label"] for m in missing[:3])
        other.append(
            {
                "text": f"Could not be evaluated: {len(unevaluated)} rule"
                f"{'' if len(unevaluated) == 1 else 's'} need {words}",
                "helps": None,
                "factor": "tier",
                "link": "missing",
            }
        )
    if average.lines or average.tier == Tier.NA:
        said = average.worded().after("Tier ")
        other.append(
            {
                "text": said.text,
                "helps": None,
                "factor": "tier",
                "link": "tier",
                "marks": [m.as_dict() for m in said.marks],
            }
        )
    for component in components:
        if component["counts_as_50_because"]:
            other.append(
                {
                    "text": f"{component['label']} counts as 50: "
                    f"{component['counts_as_50_because']}",
                    "helps": None,
                    "factor": component["key"],
                    "link": f"component:{component['key']}",
                }
            )
    text = likelihood_to_bind["words"]
    if likelihood_to_bind["level"]:
        text = f"Likelihood to bind {likelihood_to_bind['level_words'].lower()}: {text}"
    likelihood_reason = {
        "text": text,
        "helps": likelihood_to_bind["helps"],
        "factor": "likelihood_to_bind",
        "link": f"broker:{broker_id}",
    }
    rest = red + green + other
    if declines:
        return [*declines, likelihood_reason, *rest]
    return [*rest[:2], likelihood_reason, *rest[2:]]


def without_words_of(factors: dict[str, Any], documents: set[str]) -> dict[str, Any]:
    kept = deepcopy(factors)
    for flag in kept.get("playbook_flags", []):
        gone = [s for s in flag.get("spotted", []) if s.get("document_id") in documents]
        if not gone:
            continue
        flag["spotted"] = [s for s in flag["spotted"] if s not in gone]
        if not any(s["statement"] == flag["statement"] for s in gone):
            continue
        # As when scoring, a fired rule speaks first, then a finding that counted.
        rules = flag.get("rules", [])
        flag["statement"] = next((r["message"] for r in rules if r["message"]), "") or next(
            (s["statement"] for s in flag["spotted"] if s["counts"]), ""
        )
        if not flag["statement"]:
            flag["colour_words"] += " from a document that was deleted"
        words = f": {flag['statement']}" if flag["statement"] else ""
        for reason in kept.get("reasons", []):
            if reason.get("link") == flag["key"]:
                reason["text"] = (
                    f"{flag['colour_words']}{words} ({flag['passage_words']}), "
                    f"{flag['confirmation']}"
                )
    return kept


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
        structure=STRUCTURE,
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
