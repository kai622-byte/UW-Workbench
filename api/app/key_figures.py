"""A submission's key figures (depth contract 19, K1 to K9).

The figures that matter to triage and to the decision, set apart in a card of their own on
the overview: the submission's three (the days to the effective date, counted from today;
the years in business; the insured's annual revenue), then, for each line asked for, what
was asked for, the exposure and the losses over five policy years.

The list is fixed here (K1, K2). Each figure is read from the code that owns it, and this
module works out nothing of its own (K3): no ratio, no loss against exposure, no sum across
lines or measures. The requested coverage is read as the rules read it; each measure's total,
the power units, the underlying limits and the insured value from the Exposure topic's own
view (`app.risk.exposure.view`); the losses from the loss grid (`app.risk.grid`); the years
in business as the rules work it out (`app.rules.values`). No premium of any kind is read
(K4). A figure not supplied is unknown and counted, never zero (K5).

A figure is out of line (K9, depth contract 20.5) when an appetite rule that fired
Undesirable, or a playbook rule that fired a red flag, on the current evaluations read a
value the figure rests on (`rule_result.facts_read`). It carries the outcome, the rule and
the rule's own words from the rule evaluator. Nothing here
evaluates a rule: it reads the results.
"""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock, measures
from app.enums import (
    EvaluationKind,
    ExposureMeasure,
    Line,
    RuleOutcome,
    RuleResultKind,
    RuleSubject,
)
from app.fact_reads import SubmissionFacts
from app.models import ConfigVersion, Rule, RuleResult, Submission
from app.property import values as property_values
from app.risk import exposure
from app.risk.grid import loss_grid
from app.risk.schemas import AmountOut, MeasureTotalOut
from app.rules.evaluate import current_evaluation
from app.rules.values import LINE_LABELS, Reader, Subject
from app.rules.vocabulary import vocabulary
from app.rules.wording import outcome_label, word_rule

Unit = Literal["money", "count", "area", "distance", "days", "years"]

# Losses as the loss runs report them (the words of `docs/screens.md`).
LOSSES_BASIS = "losses as reported: undeveloped, untrended"

# What the broker asks for on each line (K2), as the rules read it: the field of the
# requested coverage and its words. Property asks no limit, so its deductible.
ASKED_FOR: dict[Line, list[tuple[str, str]]] = {
    Line.GENERAL_LIABILITY: [
        ("each_occurrence", "each occurrence"), ("general_aggregate", "aggregate"),
    ],
    Line.COMMERCIAL_AUTO: [("liability_limit", "liability limit")],
    Line.WORKERS_COMPENSATION: [("employers_liability_limit", "employers liability")],
    Line.EXCESS: [("limit", "excess limit")],
    Line.PROPERTY: [("deductible", "deductible")],
}  # fmt: skip

# Where each figure lives, by the key of its topic in the submission file (K6).
TOPIC_COVERAGES = "coverages"
TOPIC_NAMED_INSUREDS = "named_insureds"  # the first named insured is in it
TOPIC_EXPOSURE = "liability_classes"  # Casualty exposures (`EXPOSURE_TOPIC`)
TOPIC_INSURED_VALUES = "insured_values"  # a part of Property exposures
TOPIC_LOSS_RUNS = "loss_runs"

# What puts a figure out of line (K9, depth contract 20.5): an appetite rule that fired
# Undesirable, then a playbook rule that fired a red flag.
_OUT_OF_LINE = (
    (EvaluationKind.APPETITE_RULES, RuleOutcome.DECLINE),
    (EvaluationKind.PLAYBOOK_RULES, RuleOutcome.FLAG),
)

FactKey = tuple[str, str, str]


# -- the answer ------------------------------------------------------------------------------


class OutOfLineOut(BaseModel):
    """A fired Undesirable appetite rule, or a red flag of the playbook, that read a value
    the figure rests on."""

    tier: str  # the rule's outcome: decline or flag
    word: str  # its word on screen: Undesirable (or Decline suggested), Red flag
    # An appetite rule, or the playbook's red flag (whose passage the figure links to).
    kind: Literal["appetite", "playbook"]
    # The rule applies to the submission itself: a decline there is "Decline suggested".
    on_submission: bool = False
    rule_id: uuid.UUID
    rule_name: str
    passage_id: uuid.UUID | None
    # The rule in plain words, from `app.rules.wording`.
    words: str


class KeyFigureOut(BaseModel):
    """One key figure. `amounts` holds one amount, or two drawn "a / b" (each occurrence
    over aggregate, an underlying policy's each and aggregate limits), all of one unit."""

    key: str
    label: str
    unit: Unit
    amounts: list[AmountOut]
    # A line of counts under the figure, worded by code ("3 claims, 1 open").
    note: str | None = None
    topic: str
    # Rests on a value a reader or a model gave that no person has confirmed.
    unconfirmed: bool = False
    out_of_line: OutOfLineOut | None = None

    @property
    def unknown(self) -> int:
        """How many times the figure reads "unknown" (K5): once when nothing of it is
        known (a pair drawn as one "unknown"), else once for each amount unknown."""
        missing = [a for a in self.amounts if a.value is None and a.known is None]
        return 1 if missing and len(missing) == len(self.amounts) else len(missing)


class KeyLineOut(BaseModel):
    line: Line
    label: str
    asked_for: list[KeyFigureOut]
    exposure: list[KeyFigureOut]
    losses: KeyFigureOut


class KeyFiguresOut(BaseModel):
    as_of: date
    submission: list[KeyFigureOut]
    lines: list[KeyLineOut]
    # How many times the card reads "unknown" (K5).
    unknown: int
    losses_basis: str = LOSSES_BASIS


# -- the days to the effective date, counted from today (K3a) ---------------------------------


def days_to_effective(db: Session, submission: Submission, as_of: date | None = None) -> int | None:
    """Days from `as_of` (today by `app.clock`) to the effective date: negative once it has
    passed, None when it is not given. The brief's "effective in N days" and the key figure
    both count this way. The figure the rules and the likelihood to bind read
    (`days_to_effective_date`) counts from the day of receipt instead, and does not move."""
    if submission.effective_date is None:
        return None
    today = as_of if as_of is not None else clock.today(db, submission.organisation_id)
    return (submission.effective_date - today).days


# -- reading -------------------------------------------------------------------------------


def _nothing() -> AmountOut:
    """Nothing held: no rows, so nothing known (an empty line, no underlying policy)."""
    return AmountOut(value=None, known=None, unknown=0, rows=0)


def _one(value: Decimal | int | None) -> AmountOut:
    """A single value as an amount: given or unknown."""
    if value is None:
        return AmountOut(value=None, known=None, unknown=1, rows=1)
    return AmountOut(value=Decimal(value), known=Decimal(value), unknown=0, rows=1)


def _plural(n: int, word: str, many: str | None = None) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {many or word + 's'}"


class _Figures:
    """Puts the figures together for one submission."""

    def __init__(self, db: Session, submission: Submission, facts: SubmissionFacts) -> None:
        self.db = db
        self.submission = submission
        self.reader = Reader(db, submission, None, facts=facts)
        self.rules = self._fired(db, submission)

    # -- facts -----------------------------------------------------------------------

    def facts(self, subject_type: str, subject_id: uuid.UUID, *names: str) -> list[dict[str, Any]]:
        return [f for name in names for f in self.reader.fact(subject_type, subject_id, name)]

    def figure(
        self,
        key: str,
        label: str,
        unit: Unit,
        amounts: list[AmountOut],
        topic: str,
        rests_on: list[dict[str, Any]],
        note: str | None = None,
        markable: bool = True,
    ) -> KeyFigureOut:
        """A figure, with whether it rests on an unconfirmed value and whether a fired
        Undesirable rule or red flag read one of its values. `markable` is False only for the
        days from today, which no rule reads (K3a)."""
        keys = {(f["subject_type"], f["subject_id"], f["field"]) for f in rests_on}
        return KeyFigureOut(
            key=key,
            label=label,
            unit=unit,
            amounts=amounts,
            note=note,
            topic=topic,
            unconfirmed=any(str(f.get("status")) == "proposed" for f in rests_on),
            out_of_line=self._out_of_line(keys) if markable else None,
        )

    # -- out of line (K9) ------------------------------------------------------------

    @staticmethod
    def _fired(db: Session, submission: Submission) -> list[tuple[Rule, set[FactKey], str, str]]:
        """The appetite rules that fired Undesirable and the playbook rules that fired a
        red flag on the current evaluations, in that order, each with the values it read,
        its plain words and its word."""
        rows = []
        for kind, outcome in _OUT_OF_LINE:
            evaluation = current_evaluation(db, submission, kind)
            if evaluation is None:
                continue
            found = db.execute(
                select(RuleResult, Rule)
                .join(Rule, Rule.id == RuleResult.rule_id)
                .where(
                    RuleResult.organisation_id == submission.organisation_id,
                    RuleResult.evaluation_id == evaluation.id,
                    RuleResult.result == RuleResultKind.FIRED,
                    Rule.outcome == outcome,
                )
            ).all()
            if not found:
                continue
            version = db.get(ConfigVersion, evaluation.version_id)
            vocab = vocabulary(db, submission.organisation_id, version)
            for result, rule in sorted(found, key=lambda r: r[1].ordinal):
                read = {
                    (str(f["subject_type"]), str(f["subject_id"]), str(f["field"]))
                    for f in result.facts_read or []
                }
                word = outcome_label(
                    rule.outcome, rule.applies_to, version.kind if version else None
                )
                rows.append((rule, read, word_rule(vocab, rule), word))
        return rows

    def _out_of_line(self, keys: set[FactKey]) -> OutOfLineOut | None:
        # The effective date frames every period (the five policy years, the years in
        # business, the days from receipt): it is not a value a figure rests on here, so a
        # rule on the days from receipt marks nothing of the card (K3a).
        keys = {k for k in keys if k[2] != "effective_date"}
        for rule, read, words, word in self.rules:
            if keys & read:
                return OutOfLineOut(
                    tier=RuleOutcome(rule.outcome).value,
                    word=word,
                    kind="playbook" if rule.outcome == RuleOutcome.FLAG else "appetite",
                    on_submission=rule.applies_to == RuleSubject.SUBMISSION,
                    rule_id=rule.id,
                    rule_name=rule.name,
                    passage_id=rule.passage_id,
                    words=words,
                )
        return None

    # -- the submission's three ------------------------------------------------------

    def submission_figures(self) -> list[KeyFigureOut]:
        s = self.submission
        effective = self.facts("submission", s.id, "effective_date")
        days = days_to_effective(self.db, s)
        if days is None:
            label = "to the effective date"
        elif days >= 0:
            label = "to the effective date" if days else "to the effective date: it is today"
        else:
            label = "since the effective date passed"
        figures = [
            self.figure(
                "days_to_effective",
                label,
                "days",
                [_one(abs(days) if days is not None else None)],
                TOPIC_COVERAGES,
                effective,
                markable=False,
            )
        ]
        years = self.reader.read(
            Subject(RuleSubject.SUBMISSION, s, None, "The submission", s.id), "years_in_business"
        )
        figures.append(
            self.figure(
                "years_in_business",
                "in business",
                "years",
                [_one(years.value)],
                TOPIC_NAMED_INSUREDS,
                years.facts,
            )
        )
        figures.append(
            self.figure(
                "annual_revenue",
                "annual revenue, the insured's own",
                "money",
                [_one(s.insured.annual_revenue)],
                TOPIC_NAMED_INSUREDS,
                self.facts("insured", s.insured.id, "annual_revenue"),
            )
        )
        return figures

    # -- each line -------------------------------------------------------------------

    def asked_for(self, line: Line) -> list[KeyFigureOut]:
        s = self.submission
        coverage = (s.requested_coverage or {}).get(line.value) or {}
        wanted = ASKED_FOR[line]
        amounts = []
        rests_on: list[dict[str, Any]] = []
        for name, _ in wanted:
            raw = coverage.get(name)
            amounts.append(_one(Decimal(str(raw)) if raw not in (None, "") else None))
            rests_on += self.facts("submission", s.id, f"requested_coverage.{line.value}.{name}")
        return [
            self.figure(
                f"{line.value}.asked_for",
                " / ".join(words for _, words in wanted),
                "money",
                amounts,
                TOPIC_COVERAGES,
                rests_on,
            )
        ]

    def _measure_rows(self, line: Line, total: MeasureTotalOut) -> list[dict[str, Any]]:
        """The facts behind one measure's total: every present row of it on the line."""
        rows = [
            e
            for e in measures.present(self.submission.exposures)
            if Line(e.line) == line
            and str(e.measure) == str(total.measure)
            and (
                ExposureMeasure(e.measure) != ExposureMeasure.EACH
                or (e.class_code == total.class_code and e.unit_label == total.unit_label)
            )
        ]
        # What puts a row in this total: its line and measure, and for `each` its class and
        # what it counts; then its amount.
        names = ["amount", "line", "measure"]
        if ExposureMeasure(total.measure) == ExposureMeasure.EACH:
            names += ["class_code", "unit_label"]
        return [f for e in rows for f in self.facts("exposure", e.id, *names)]

    def exposure_figures(self, line: Line, view: Any) -> list[KeyFigureOut]:
        s = self.submission
        found: list[KeyFigureOut] = []
        if line == Line.COMMERCIAL_AUTO and view.vehicles is not None:
            worked = measures.power_units(s)
            groups = [
                f
                for g in worked.records
                for f in self.facts("vehicle_group", g.id, "count", "vehicle_type", "unit")
            ]
            found.append(
                self.figure(
                    "commercial_auto.vehicles.power_units",
                    "power units",
                    "count",
                    [view.vehicles.power_units],
                    TOPIC_EXPOSURE,
                    groups,
                )
            )
        if line == Line.EXCESS:
            policies = [
                p for p in (view.tower.underlying if view.tower else []) if p.removed_at is None
            ]
            for policy in policies:
                what = LINE_LABELS.get(policy.line, policy.description or "underlying")
                found.append(
                    self.figure(
                        f"excess.underlying.{policy.id}",
                        f"{what.lower()} underlying, each / aggregate",
                        "money",
                        [_one(policy.limit_each), _one(policy.limit_aggregate)],
                        TOPIC_EXPOSURE,
                        self.facts("underlying_policy", policy.id, "limit_each", "limit_aggregate"),
                    )
                )
            if not policies:
                found.append(
                    self.figure(
                        "excess.underlying",
                        "underlying limits",
                        "money",
                        [_nothing()],
                        TOPIC_EXPOSURE,
                        [],
                    )
                )
            return found
        if line == Line.PROPERTY:
            held = view.property
            buildings = [
                (loc, b)
                for loc in measures.present(s.locations)
                for b in measures.present(loc.buildings)
            ]
            # As Insured values sums it, which the figure opens: a building with a
            # value missing still gives its known parts to "at least" (decision P31).
            total = property_values.sum_of((b for _, b in buildings), "total")
            rests_on = [
                f
                for _, b in buildings
                for f in self.facts(
                    "building", b.id, "building_value", "contents_value", "business_income_value"
                )
            ]
            found.append(
                self.figure(
                    "property.insured_value",
                    "insured value",
                    "money",
                    [
                        AmountOut(
                            value=total.value,
                            known=total.at_least if total.given else None,
                            unknown=total.unknown,
                            rows=len(buildings),
                        )
                    ],
                    TOPIC_INSURED_VALUES,
                    rests_on,
                    note=f"{_plural(held.premises if held else 0, 'premises', 'premises')}, "
                    f"{_plural(len(buildings), 'building')}",
                )
            )
            return found
        held_line = next((x for x in view.lines if x.line == line), None)
        totals = held_line.totals if held_line else []
        for total in totals:
            words = (
                total.unit_label
                if total.measure == ExposureMeasure.EACH and total.unit_label
                else str(total.measure).replace("_", " ")
            )
            if total.class_code:
                words = f"{words}, class {total.class_code}"
            unit: Unit = total.kind if total.kind in ("money", "area", "distance") else "count"
            # One key for each total: a measure, and for `each` its class and what it counts.
            parts = [line.value, "exposure", str(total.measure), total.class_code, total.unit_label]
            found.append(
                self.figure(
                    ".".join(x for x in parts if x),
                    words,
                    unit,
                    [total.total],
                    TOPIC_EXPOSURE,
                    self._measure_rows(line, total),
                )
            )
        if not found:
            # A line with nothing held still has its cell: it says what is missing (K7).
            found.append(
                self.figure(
                    f"{line.value}.exposure",
                    "exposure",
                    "count",
                    [_nothing()],
                    TOPIC_EXPOSURE,
                    [],
                )
            )
        return found

    def losses(self, line: Line, grid: Any) -> KeyFigureOut:
        s = self.submission
        key = f"{line.value}.losses"
        label = "losses, 5 policy years"
        if grid is None:
            return self.figure(
                key, label, "money", [_one(None)], TOPIC_LOSS_RUNS, [],
                note="no effective date, so no policy years",
            )  # fmt: skip
        total = grid.totals[line.value]
        cells = grid.out.cells[line.value]
        start, end = grid.years[0].start, grid.years[-1].end
        periods = [p for p in s.loss_periods if p.line == line]
        claims = [
            c
            for c in s.losses
            if not c.excluded
            and (c.line is None or c.line == line)
            and (c.date_of_loss is None or start <= c.date_of_loss < end)
        ]
        rests_on = [
            f
            for p in periods
            for f in self.facts("loss_period", p.id, "period_start", "period_end")
        ] + [
            f
            for c in claims
            for f in self.facts("loss", c.id, "paid", "reserved", "date_of_loss", "line", "status")
        ]
        # The effective date sets the five policy years: an unconfirmed one makes the figure
        # unconfirmed. (It marks nothing out of line; see `_out_of_line`.)
        rests_on += self.facts("submission", s.id, "effective_date")
        if total.state == "no_loss_run":
            missing = sum(1 for c in cells.values() if c.state == "no_loss_run")
            note = f"{_plural(missing, 'year')} with no loss run"
            if total.count:
                note += f"; {_plural(total.count, 'claim')} listed"
            amount = _one(None)
        elif total.count is None:
            note = "a claim has no date of loss or no line"
            amount = _one(None)
        else:
            open_words = "status unknown" if total.open is None else f"{total.open} open"
            note = f"{_plural(total.count, 'claim')}, {open_words}"
            if total.incurred is None:
                note += ", amount unknown"
            amount = _one(total.incurred)
        return self.figure(key, label, "money", [amount], TOPIC_LOSS_RUNS, rests_on, note=note)


def key_figures(db: Session, submission: Submission) -> KeyFiguresOut:
    """The submission's key figures, for the card on the overview."""
    facts = exposure.source_facts(db, submission)
    found = _Figures(db, submission, facts)
    view = exposure.view(db, submission, facts=facts)
    grid = loss_grid(submission)
    order = [x.value for x in Line]
    lines = []
    for value in sorted(submission.lines, key=order.index):
        line = Line(value)
        lines.append(
            KeyLineOut(
                line=line,
                label=LINE_LABELS[line.value],
                asked_for=found.asked_for(line),
                exposure=found.exposure_figures(line, view),
                losses=found.losses(line, grid),
            )
        )
    head = found.submission_figures()
    every = head + [f for x in lines for f in (*x.asked_for, *x.exposure, x.losses)]
    return KeyFiguresOut(
        as_of=clock.today(db, submission.organisation_id),
        submission=head,
        lines=lines,
        unknown=sum(f.unknown for f in every),
    )
