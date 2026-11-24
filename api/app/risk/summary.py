"""The summary a model writes (plan section 9, contract P29, design decision 13).

The model is given the submission's sources, each with an identifier: its values (the
facts), the rule results and score, the loss grid, the claims, the outside findings and
what is missing. It returns sentences, each citing the identifiers it rests on. Code
keeps a sentence only if every citation resolves and every figure in it equals a value
in a cited source; anything else is dropped and counted. The model decides nothing and
is never asked for a recommendation.

It is written when a submission enters review (`on_stage`) and when a person asks
(`write_summary`). When a value it cites changes (`on_facts`), it is marked as written
before the change; it is never rewritten by itself.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import activity, llm
from app.config import get_settings
from app.decisions import FactChange
from app.enums import ActorType, FactStatus, Line, OutsideSource, Stage
from app.extraction import fields
from app.models import Fact, OutsideFinding, Submission, SubmissionSummary, User
from app.money_words import in_millions
from app.risk import findings as risk_findings
from app.risk import outside
from app.risk.grid import loss_grid
from app.risk.prompts import PROMPT_VERSION, SCHEMA, SYSTEM, TASK
from app.rules.values import LINE_LABELS
from app.triage.score import current_score
from app.workflow.moves import Move

ACTOR = "summary"
SECTIONS = ("exposure", "financials", "claims", "flags")
# How many sentences each part keeps (depth contract 19, K12): the opening three, a line's
# exposure and financials two each, its claims three. Flags and what is missing have no
# limit: each is a thing to look at. A sentence past its part's limit is dropped after the
# checks, in order, and counted as a dropped sentence is. Starting numbers, for the owner
# to judge on the example file.
LIMITS: dict[str, int | None] = {
    "opening": 3,
    "exposure": 2,
    "financials": 2,
    "claims": 3,
    "flags": None,
    "missing": None,
}
# The limits came with summary-4. A summary kept under an earlier prompt stays until a
# person writes it again (K12) and was kept under no limit: the screen must not say it was.
BEFORE_LIMITS = frozenset({"summary-1", "summary-2", "summary-3"})


def kept_within_limits(prompt_version: str) -> bool:
    """Whether a summary written under this prompt was kept within `LIMITS`."""
    return prompt_version not in BEFORE_LIMITS


# -- how values are written in the sources -----------------------------------------------


def money(value: Decimal | str | int | float | None) -> str:
    if value is None:
        return "unknown"
    amount = Decimal(str(value))
    sign, amount = ("-", -amount) if amount < 0 else ("", amount)
    if amount == amount.to_integral_value():
        return f"{sign}${amount:,.0f}"
    return f"{sign}${amount:,.2f}"


def day(value: date | str | None) -> str:
    if value is None:
        return "unknown"
    found = value if isinstance(value, date) else date.fromisoformat(str(value)[:10])
    return f"{found.day} {found:%B %Y}"


def _line(line: Line | str) -> str:
    return LINE_LABELS[Line(line).value]


_GROUPS: dict[str, fields.Group] = {
    "insured": fields.INSURED,
    "submission": fields.SUBMISSION,
    "location": fields.LOCATIONS,
    "building": fields.BUILDINGS,
    "exposure": fields.EXPOSURES,
    "vehicle_group": fields.VEHICLES,
}


def _spec(subject_type: str, name: str) -> fields.FieldSpec | None:
    if name.startswith("requested_coverage."):
        _, line, key = name.split(".", 2)
        group = fields.GROUPS.get(f"coverage.{line}")
        return group.field(key) if group else None
    group = _GROUPS.get(subject_type)
    return group.field(name) if group else None


def _value_words(spec: fields.FieldSpec | None, value: Any) -> str:
    if value is None or value == "" or value == []:
        return "unknown"
    kind = spec.type if spec else "text"
    if isinstance(value, list):
        return ", ".join(str(v).replace("_", " ") for v in value)
    if isinstance(value, bool):
        return "yes" if value else "no"
    if kind == "money":
        try:
            return money(value)
        except InvalidOperation:
            return str(value)
    if kind == "date":
        try:
            return day(str(value))
        except ValueError:
            return str(value)
    if kind == "choice":
        return str(value).replace("_", " ")
    return str(value)


# -- the sources -----------------------------------------------------------------------------


@dataclass
class Source:
    id: str
    kind: str  # fact, score, rule, note, grid, claim, finding, missing
    label: str
    text: str
    # What the screen opens for it, and what tells a later change apart.
    ref: dict[str, Any] = field(default_factory=dict)

    def line(self) -> str:
        return f"[{self.id}] {self.label}: {self.text}"

    def as_json(self) -> dict[str, Any]:
        return {"kind": self.kind, "label": self.label, "text": self.text, "ref": self.ref}


@dataclass
class Sources:
    items: dict[str, Source] = field(default_factory=dict)
    _counts: dict[str, int] = field(default_factory=dict)

    def add(self, prefix: str, kind: str, label: str, text: str, **ref: Any) -> Source:
        n = self._counts.get(prefix, 0) + 1
        self._counts[prefix] = n
        source = Source(f"{prefix}{n}", kind, label, text, ref)
        self.items[source.id] = source
        return source


def _subject_labels(submission: Submission) -> dict[uuid.UUID, str]:
    labels: dict[uuid.UUID, str] = {}
    for location in submission.locations:
        labels[location.id] = f"Location {location.number}"
        for building in location.buildings:
            labels[building.id] = f"Location {location.number}, building {building.number}"
    for i, exposure in enumerate(submission.exposures, start=1):
        # Worded as before the depth contract for general liability, so recorded summaries
        # of those submissions still match.
        kind = (
            "Liability"
            if exposure.line == Line.GENERAL_LIABILITY
            else LINE_LABELS.get(str(exposure.line), str(exposure.line))
        )
        labels[exposure.id] = f"{kind} class {exposure.class_code or i}"
    for i, group in enumerate(submission.vehicle_groups, start=1):
        labels[group.id] = f"Vehicle group {i}"
    # By its number, so each vehicle's values are cited as its own and sort the same way
    # on every run (depth contract 14).
    for vehicle in submission.vehicles:
        labels[vehicle.id] = f"Vehicle {vehicle.vin}"
    for named in submission.named_insureds:  # m5d-risk
        labels[named.id] = f"Named insured {named.name}"
    return labels


def _removed_rows(submission: Submission) -> set[uuid.UUID]:
    """The ids of the rows a person removed (DP12), whose values leave every source."""
    rows: list[Any] = [
        *submission.exposures,
        *submission.exposure_periods,
        *submission.underlying_policies,
        *submission.named_insureds,
        *submission.vehicles,
        *submission.vehicle_groups,
        *submission.locations,
        *(b for loc in submission.locations for b in loc.buildings),
    ]
    removed = {r.id for r in rows if r.removed_at is not None}
    # A removed premises takes its buildings with it.
    removed |= {
        b.id for loc in submission.locations if loc.removed_at is not None for b in loc.buildings
    }
    return removed


def _depth_sources(db: Session, submission: Submission, found: Sources) -> None:
    """m5d-risk: each line's total of each measure (never added across measures), and the
    flags a model spotted for the playbook that a person has not dismissed."""
    from app.models import SpottedFlag
    from app.risk import exposure

    view = exposure.view(db, submission)
    for line in view.lines:
        for total in line.totals:
            words = total.measure.replace("_", " ")
            if total.class_code:
                words = f"{total.unit_label or words} in class {total.class_code}"
            amount = total.total
            unit = "money" if total.kind == "money" else total.kind
            if amount.value is not None:
                text = _amount_words(amount.value, unit)
            elif amount.known is not None:
                text = (
                    f"at least {_amount_words(amount.known, unit)}; "
                    f"{amount.unknown} amount(s) unknown"
                )
            else:
                text = "unknown"
            found.add(
                "E",
                "exposure",
                f"{_line(line.line)}: {words}, the term asked for",
                text,
                line=line.line,
                measure=total.measure,
                class_code=total.class_code,
                unit_label=total.unit_label,
            )
    flags = db.scalars(
        select(SpottedFlag)
        .where(
            SpottedFlag.organisation_id == submission.organisation_id,
            SpottedFlag.submission_id == submission.id,
            SpottedFlag.is_current.is_(True),
            SpottedFlag.status != "dismissed",
            SpottedFlag.evidence != "not_found",
        )
        .order_by(SpottedFlag.created_at)
    ).all()
    for flag in flags:
        state = "confirmed by a person" if flag.status == "confirmed" else "not yet confirmed"
        found.add(
            "P",
            "flag",
            f"Playbook flag a model spotted ({state})",
            flag.statement,
            spotted_flag_id=str(flag.id),
        )


def _amount_words(value: Decimal, unit: str) -> str:
    if unit == "money":
        return money(value)
    if unit == "area":
        return f"{int(value):,} sq ft"
    if unit == "distance":
        return f"{int(value):,} miles"
    return f"{int(value):,}"


def gather(db: Session, submission: Submission) -> Sources:
    """Everything the summary may rest on, each with an identifier. No identifier holds
    a time of day or a database id, so the same submission gives the same sources."""
    found = Sources()
    org = submission.organisation_id
    found.add(
        "F",
        "fact",
        "Lines requested",
        ", ".join(_line(x) for x in submission.lines) or "none",
        subject_type="submission",
        subject_id=str(submission.id),
        field="lines",
    )
    labels = _subject_labels(submission)
    facts = db.scalars(
        select(Fact)
        .where(
            Fact.organisation_id == org,
            Fact.submission_id == submission.id,
            Fact.subject_type.not_in(("loss", "loss_period")),
            Fact.field != "lines",
            # A vehicle's make and model are shown, never summarised (depth contract 14, V3).
            ~((Fact.subject_type == "vehicle") & Fact.field.in_(("make", "model"))),
        )
        .order_by(Fact.subject_type, Fact.field)
    ).all()
    # One fact per value: a person's word over a proposal, then the latest.
    latest: dict[tuple[str, uuid.UUID, str], Fact] = {}
    for fact in sorted(
        facts, key=lambda f: (f.status != FactStatus.PROPOSED, f.updated_at or f.created_at)
    ):
        latest[(fact.subject_type, fact.subject_id, fact.field)] = fact
    # A removed row (DP12) leaves the sources, so a summary that cited it reads as changed.
    removed = _removed_rows(submission)
    facts = [f for f in latest.values() if f.subject_id not in removed]
    order = {"insured": 0, "submission": 1}
    for fact in sorted(
        facts,
        key=lambda f: (order.get(f.subject_type, 2), labels.get(f.subject_id, ""), f.field),
    ):
        spec = _spec(fact.subject_type, fact.field)
        name = risk_findings.field_label(fact.subject_type, fact.field)
        if fact.subject_id in labels:
            name = f"{labels[fact.subject_id]}: {name.lower()}"
        status = "confirmed" if fact.status != FactStatus.PROPOSED else "proposed"
        found.add(
            "F",
            "fact",
            name,
            f"{_value_words(spec, fact.value)} ({status})",
            subject_type=fact.subject_type,
            subject_id=str(fact.subject_id),
            field=fact.field,
            fact_id=str(fact.id),
        )

    score = current_score(db, submission)
    if score is not None:
        factors = score.factors or {}
        state = str(score.state).replace("_", " ")
        value = f"score {round(score.value)}" if score.value is not None else state
        tier = str(score.tier).replace("_", " ")
        found.add("S", "score", "Triage", f"{value}, tier {tier}", score_id=str(score.id))
        industry = factors.get("industry") or {}
        if industry.get("name"):
            found.add(
                "S",
                "score",
                "Industry type",
                f"{industry['name']} (segment {industry.get('segment') or 'unknown'})",
            )
        elif industry.get("words"):
            found.add("S", "score", "Industry type", f"unknown: {industry['words']}")
        for row in factors.get("lines", []):
            p = row.get("profitability") or {}
            words = f"tier {p['tier']}" if p.get("tier") else (p.get("why_none") or "no tier")
            found.add("S", "score", f"{row['label']}: profitability", str(words), line=row["line"])
        likelihood = factors.get("likelihood") or {}
        if likelihood.get("words"):
            found.add("S", "score", "Likelihood to bind", str(likelihood["words"]))
        seen: set[tuple[str, str]] = set()
        entries = [(e, "") for e in factors.get("submission_rules", [])] + [
            (e, row["label"]) for row in factors.get("lines", []) for e in row.get("rules", [])
        ]
        for entry, on in entries:
            # One source per rule and line it fired on, so each line's finding has one.
            if (entry["rule_id"], on) in seen:
                continue
            seen.add((entry["rule_id"], on))
            where = f" on {on.lower()}" if on else ""
            found.add(
                "R",
                "rule",
                f"Appetite rule {entry['name']}{where}",
                f"{entry['word']}: {entry.get('message') or ''}".strip(": "),
                rule_id=entry["rule_id"],
            )
        for item in factors.get("unevaluated", []):
            found.add(
                "R",
                "rule",
                f"Appetite rule {item['name']}",
                f"could not be evaluated; missing {', '.join(item['missing_fields'])}",
                rule_id=item["rule_id"],
            )
        for note in factors.get("notes", []):
            found.add("R", "note", "Appetite guide note, needs a person", note["text"])

    grid = loss_grid(submission)
    if grid is not None:
        for line in grid.out.lines:
            for year in grid.years:
                cell = grid.out.cells[line.value][str(year.label)]
                found.add(
                    "L",
                    "grid",
                    f"{_line(line)}, policy year from {day(year.start)}",
                    _cell_words(cell.state, cell.count, cell.paid, cell.reserved, cell.incurred),
                    line=line.value,
                    year=year.label,
                )
            total = grid.totals[line.value]
            found.add(
                "L",
                "grid",
                f"{_line(line)}, the five policy years before {day(submission.effective_date)}",
                _cell_words(total.state, total.count, total.paid, total.reserved, total.incurred),
                line=line.value,
            )
    for claim in submission.losses:
        parts = [
            _line(claim.line).lower() if claim.line else "line unknown",
            f"date of loss {day(claim.date_of_loss)}",
            str(claim.status.value) if claim.status else "status unknown",
            f"paid {money(claim.paid)}",
            f"reserved {money(claim.reserved)}",
            f"incurred {money(claim.incurred)}",
        ]
        text = ", ".join(parts)
        if claim.description:
            text += f": {claim.description}"
        if claim.excluded:
            text += f" (excluded from the loss history by a person: {claim.excluded_reason})"
        found.add(
            "C",
            "claim",
            f"Claim {claim.claim_number or '(no number)'}",
            text,
            loss_id=str(claim.id),
        )

    result = outside.latest(db, submission, OutsideSource.WORKPLACE_SAFETY)
    if result is not None:
        shown: list[OutsideFinding] = [
            f for f in outside.results_findings(db, result) if not f.hidden
        ]
        synthetic = " (synthetic)" if result.synthetic else ""
        if not shown:
            found.add(
                "O",
                "finding",
                f"Workplace safety inspections{synthetic}",
                "no match for the insured"
                if result.status == "no_match"
                else "no inspection listed",
            )
        for finding in shown:
            match = "" if finding.matched_is_insured else ", a similar name"
            found.add(
                "O",
                "finding",
                f"Workplace safety inspection{synthetic} on {day(finding.occurred_on)}",
                f"{finding.summary}; matched to {finding.matched_name}{match}",
                finding_id=str(finding.id),
            )

    _depth_sources(db, submission, found)
    gaps = risk_findings.findings(db, submission, score, grid)
    for item in [*gaps.missing, *gaps.documents]:
        prefix = "Not received" if item.kind == "document" else "Missing"
        found.add("M", "missing", item.label, prefix.lower())
    return found


def _cell_words(state: str, count: int | None, paid: Decimal | None,
                reserved: Decimal | None, incurred: Decimal | None) -> str:  # fmt: skip
    if state == "no_loss_run":
        listed = f"; {count} claim{'s' if count != 1 else ''} listed" if count else ""
        return f"no loss run covers it{listed}"
    if count is None:
        return "number of claims and amounts unknown: a claim has no date of loss or no line"
    claims = f"{count} claim{'s' if count != 1 else ''}"
    if count == 0:
        return "0 claims"
    return f"{claims}, paid {money(paid)}, reserved {money(reserved)}, incurred {money(incurred)}"


def prompt(submission: Submission, sources: Sources) -> str:
    head = [
        f"Submission {submission.reference} for {submission.insured.legal_name}.",
        f"Lines requested: {', '.join(_line(x) for x in submission.lines) or 'none'}.",
        "",
        "Sources:",
    ]
    return "\n".join(head + [s.line() for s in sources.items.values()])


# -- the checks ------------------------------------------------------------------------------

_IDS = re.compile(r"\[[A-Z]\d+\]")
_FIGURE = re.compile(
    r"(?<![A-Za-z0-9.])\$?(\d[\d,]*(?:\.\d+)?)"
    r"(?:\s*(million|thousand|billion|bn|[kKmM])(?![A-Za-z]))?(?![A-Za-z\d])"
)
_SCALE = {
    "k": Decimal(1000),
    "thousand": Decimal(1000),
    "m": Decimal(1000000),
    "million": Decimal(1000000),
    "bn": Decimal(1000000000),
    "billion": Decimal(1000000000),
}
_MONTHS = (
    "January", "February", "March", "April", "May", "June", "July", "August", "September",
    "October", "November", "December",
)  # fmt: skip
# A month by name or short name, in any case ("March", "mar", "Sept.").
_MONTH = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
    r"|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
)
_DATE_DMY = re.compile(rf"\b(\d{{1,2}})\s+({_MONTH})\s+(\d{{4}})\b", re.IGNORECASE)
_DATE_MDY = re.compile(rf"\b({_MONTH})\s+(\d{{1,2}}),?\s+(\d{{4}})\b", re.IGNORECASE)
_DATE_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_MONTH_YEAR = re.compile(rf"\b({_MONTH})\s+(\d{{4}})\b", re.IGNORECASE)
# A reference such as a claim number, a class code or a tax ID: hyphenated, with a
# digit. It must be, whole, a reference in a cited source.
_REFERENCE = re.compile(r"(?<![\w-])[A-Za-z0-9]+(?:-[A-Za-z0-9]+)+(?![\w-])")
# A record named by its number in a source's label ("Vehicle group 1", "Location 2,
# building 3"): a name, not a figure, when the label cited says so.
_NAMED = re.compile(r"\b(?:vehicle group|location|building)\s+\d+\b", re.IGNORECASE)
# The grid's fixed period, which is not a figure.
_PERIOD = re.compile(r"\b(?:five|5)[ -](?:policy[ -])?years?\b", re.IGNORECASE)
_NUMBER_WORDS = {
    word: Decimal(n)
    for n, word in enumerate(
        [
            "zero",
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
            "eleven",
            "twelve",
            "thirteen",
            "fourteen",
            "fifteen",
            "sixteen",
            "seventeen",
            "eighteen",
            "nineteen",
            "twenty",
        ]
    )
}
_WORD = re.compile(rf"\b({'|'.join(_NUMBER_WORDS)})\b", re.IGNORECASE)


@dataclass(frozen=True)
class Figure:
    value: Decimal  # negative when written with a minus sign
    # Always zero: a figure must equal its source. Kept so a rounding rule is one place.
    tolerance: Decimal


def _blank(match: re.Match[str]) -> str:
    """What a match is taken out with: spaces of its own length, so every position in the
    rest is its position in the sentence (K11)."""
    return " " * len(match.group(0))


def _figure_matches(text: str) -> list[tuple[Figure, int, int]]:
    """Each figure in `text` with where it starts and ends: from its minus sign or dollar
    sign to its last digit or its scale word ("million", "M")."""
    found = []
    clean = _IDS.sub(_blank, text)
    for match in _FIGURE.finditer(clean):
        digits = match.group(1).rstrip(",").replace(",", "")
        try:
            value = Decimal(digits)
        except InvalidOperation:
            continue
        suffix = (match.group(2) or "").lower()
        value *= _SCALE.get(suffix, Decimal(1))
        # "-$1,234" or the same with U+2212: a minus sign at the start of a word, not a hyphen in a
        # range or a reference.
        at = match.start()
        before = clean[at - 1] if at > 0 else ""
        if before in ("-", "\u2212") and (
            at < 2 or clean[at - 2].isspace() or clean[at - 2] == "("
        ):
            value = -value
            at -= 1
        # A comma after the digits ends the clause, not the figure.
        end = match.end() if match.group(2) else match.start(1) + len(match.group(1).rstrip(","))
        found.append((Figure(value, Decimal(0)), at, end))
    return found


def figures(text: str) -> list[Figure]:
    return [figure for figure, _, _ in _figure_matches(text)]


def _month(name: str) -> int:
    return [m[:3].lower() for m in _MONTHS].index(name[:3].lower()) + 1


def _dates(text: str) -> tuple[set[date], str]:
    """The whole dates written in `text`, and the text with them taken out."""
    found: set[date] = set()

    def take(match: re.Match[str], y: int, m: int, d: int) -> str:
        try:
            found.add(date(y, m, d))
        except ValueError:
            return match.group(0)  # not a date after all: left for the figure check
        return _blank(match)

    text = _DATE_ISO.sub(lambda m: take(m, int(m[1]), int(m[2]), int(m[3])), text)
    text = _DATE_DMY.sub(lambda m: take(m, int(m[3]), _month(m[2]), int(m[1])), text)
    text = _DATE_MDY.sub(lambda m: take(m, int(m[3]), _month(m[1]), int(m[2])), text)
    return found, text


# A code of letters and digits together, six or more: a vehicle's identification number
# (depth contract 14), which a sentence may name only as a source it cites names it.
_CODE = re.compile(r"(?<![\w-])(?=[A-Za-z0-9]*[A-Za-z])(?=[A-Za-z0-9]*\d)[A-Za-z0-9]{6,}(?![\w-])")


def _references(text: str) -> tuple[set[str], str]:
    """The references written in `text` (hyphenated with a digit, or a code of letters and
    digits), and the rest."""
    found: set[str] = set()

    def take(match: re.Match[str]) -> str:
        if not any(ch.isdigit() for ch in match.group(0)):
            return match.group(0)
        found.add(match.group(0).lower())
        return _blank(match)

    return found, _CODE.sub(take, _REFERENCE.sub(take, text))


@dataclass
class _Cited:
    dates: set[date]
    references: set[str]  # every reference in a cited label or text, lower case
    names: set[str]  # records named by number in a cited label, lower case
    values: list[Decimal]
    counts: set[Decimal]


def _cited(sources: Sources, cites: list[str]) -> _Cited:
    dates: set[date] = set()
    values: list[Decimal] = []
    references: set[str] = set()
    for c in cites:
        source = sources.items[c]
        label_dates, label_rest = _dates(source.label)
        text_dates, rest = _dates(source.text)
        dates |= label_dates | text_dates
        references |= _references(label_rest)[0]
        # Only a source's value vouches for a figure; its label names it (a policy year,
        # a building) and holds no value.
        found, rest = _references(rest)
        references |= found
        values += [f.value for f in figures(rest)]
    claims = sum(1 for c in cites if sources.items[c].kind == "claim")
    counts = {Decimal(claims)} if claims else set()
    names = _names(sources.items[c].label for c in cites)
    return _Cited(dates, references, names, values, counts)


def _names(labels: Iterable[str]) -> set[str]:
    """The records named by number in the labels of the sources a sentence cites."""
    return {" ".join(m[0].lower().split()) for label in labels for m in _NAMED.finditer(label)}


@dataclass
class _Reading:
    """A sentence as the check reads it. `rest` is the sentence with every date, month,
    the fixed period, reference and record named by number blanked out, at the same
    length, so what is left are its numbers, each where it stands in the sentence."""

    dates: set[date]
    months: list[re.Match[str]]
    references: set[str]
    rest: str


def _read(text: str, names: set[str]) -> _Reading:
    rest = _IDS.sub(_blank, text)
    written, rest = _dates(rest)
    months = list(_MONTH_YEAR.finditer(rest))
    rest = _MONTH_YEAR.sub(_blank, rest)
    rest = _PERIOD.sub(_blank, rest)
    references, rest = _references(rest)
    rest = _NAMED.sub(
        lambda m: _blank(m) if " ".join(m[0].lower().split()) in names else m[0], rest
    )
    return _Reading(written, months, references, rest)


# A cited value that is a code, not a quantity (a class, NAICS or SIC code, a ZIP code, a
# street number): written in digits alone, it is a reference to K10 and stays plain.
_CODE_LABEL = re.compile(r"\b(?:code|zip|postal|street)\b", re.IGNORECASE)


def numbers(text: str, cited: Iterable[tuple[str, str]]) -> list[dict[str, int]]:
    """Where each number the check reads stands in a kept sentence as shown (K10, K11):
    its figures in digits and its numbers in words, each as the start and end of its
    characters in `text`, counted in code points (Python's own indices). `cited` is the
    label and text of each source it cites: the labels say which records it names by
    number, and a cited code written in digits alone stays plain. Dates, months, the
    fixed period, references and named records are not numbers to the check, so are not
    here. Every number in a kept sentence passed the check; a sentence with one that did
    not was dropped."""
    cited = list(cited)
    codes = {
        digits
        for label, value in cited
        if _CODE_LABEL.search(label)
        for digits in re.findall(r"\d+", value)
    }
    held = Sources()
    ids = [held.add("S", "fact", label, value).id for label, value in cited]
    vouched = _cited(held, ids)
    years = {Decimal(d.year) for d in vouched.dates}
    rest = _read(text, vouched.names).rest
    found = [
        (start, end)
        for figure, start, end in _figure_matches(rest)
        if text[start:end] not in codes
        # A year the check let through only as a cited date's year is a date: plain.
        and (figure.value in vouched.values or figure.value not in years)
    ]
    found += [m.span(1) for m in _WORD.finditer(rest)]
    return [{"start": start, "end": end} for start, end in sorted(found)]


_MONEY = re.compile(r"([-\u2212]?)\$(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?")


def in_millions_text(text: str, cited: Iterable[tuple[str, str]]) -> str:
    """`text` with each amount of a million or more that the check reads as a figure
    written in millions ("$1,250,000" as "$1.25M"; the owner, 23 November 2026), as the
    screens write money. Only an exact shortening, so the sentence says the same figure
    as its source; one that would round, or with a scale word already, is left as it is.
    The check reads "$1.25M" as the same value, so the sentence stays a kept one."""
    out, at = [], 0
    for span in numbers(text, cited):
        start, end = span["start"], span["end"]
        found = _MONEY.fullmatch(text, start, end)
        if found is None:
            continue
        amount = Decimal(found[2].replace(",", "") + (f".{found[3]}" if found[3] else ""))
        # Under a billion only (`in_millions`): the check reads no "B" ("$1.2B"), and a
        # figure it cannot read back is not one to write.
        short = in_millions(amount)
        if short is None:
            continue
        out += [text[at:start], found[1], short]
        at = end
    return "".join(out) + text[at:] if out else text


def with_numbers(sections: dict[str, Any]) -> dict[str, Any]:
    """A summary's sections with the numbers of every sentence: as kept, or worked out
    on reading for a summary kept before they were held (K11), and each amount of a
    million or more written in millions (`in_millions_text`). A copy; the stored
    sections are left as they are."""
    sources = sections.get("sources") or {}

    def marked(sentences: Any) -> list[dict[str, Any]]:
        out = []
        for sentence in sentences or []:
            cited = [
                (str(sources[c]["label"]), str(sources[c]["text"]))
                for c in sentence.get("cites") or []
                if c in sources
            ]
            text = str(sentence.get("text") or "")
            short = in_millions_text(text, cited)
            if short != text or "numbers" not in sentence:
                sentence = {**sentence, "text": short, "numbers": numbers(short, cited)}
            out.append(sentence)
        return out

    return {
        **sections,
        "opening": marked(sections.get("opening")),
        "lines": [
            {**line, **{s: marked(line.get(s)) for s in SECTIONS}}
            for line in sections.get("lines") or []
        ],
        "missing": marked(sections.get("missing")),
    }


def why_dropped(sentence: dict[str, Any], sources: Sources) -> str | None:
    """Why a sentence cannot be kept, or None if it can. Every date, month, reference
    and figure in it must be in a source it cites, exactly; a count may also be the
    number of claims it cites."""
    # Checked as it will be shown: identifiers the model wrote into it taken out.
    text = clean_text(str(sentence.get("text") or ""))
    cites = [str(c).strip().strip("[]") for c in sentence.get("cites") or []]
    if not text:
        return "empty"
    if not cites:
        return "cites nothing"
    unresolved = [c for c in cites if c not in sources.items]
    if unresolved:
        return f"cites {', '.join(unresolved)}, which is not a source"
    cited = _cited(sources, cites)
    reading = _read(text, cited.names)
    for day_ in sorted(reading.dates - cited.dates):
        return f"the date {day_.isoformat()} is not in a cited source"
    for match in reading.months:
        month = _month(match[1])
        if not any(d.month == month and d.year == int(match[2]) for d in cited.dates):
            return f"the month {match[0]} is not in a cited source"
    for reference in sorted(reading.references - cited.references):
        return f"the reference {reference.upper()} is not in a cited source"
    rest = reading.rest
    years = {Decimal(d.year) for d in cited.dates}
    for figure in figures(rest):
        if figure.value in cited.values or figure.value in years or figure.value in cited.counts:
            continue
        return f"the figure {figure.value.normalize():f} is not in a cited source"
    for match in _WORD.finditer(rest):
        value = _NUMBER_WORDS[match[1].lower()]
        if value not in cited.values and value not in cited.counts:
            return f"the number {match[1].lower()} is not in a cited source"
    return None


def clean_text(text: str) -> str:
    """A kept sentence as shown: any identifier the model wrote into it taken out."""
    return re.sub(r"\s+([.,;:])", r"\1", _IDS.sub("", text)).strip()


@dataclass
class Checked:
    sections: dict[str, Any]
    kept: int
    dropped: int


def check(data: dict[str, Any], submission: Submission, sources: Sources) -> Checked:
    kept = 0
    reasons: list[str] = []
    cited: set[str] = set()

    def keep(
        sentences: Any, part: str, result: list[dict[str, Any]] | None = None, on: str = ""
    ) -> list[dict[str, Any]]:
        """The sentences of one part that pass their checks, up to the part's limit, added
        to `result` (a line's part may come in more than one entry; it keeps one limit)."""
        nonlocal kept
        result = [] if result is None else result
        limit = LIMITS[part]
        for sentence in sentences or []:
            reason = why_dropped(sentence, sources)
            if reason is not None:
                reasons.append(reason)
                continue
            if limit is not None and len(result) >= limit:
                # Passed its checks, but its part already holds as many as it may (K12).
                where = f"the {part}" + (f" of {on}" if on else "")
                reasons.append(f"past the limit of {limit} sentences for {where}")
                continue
            cites = list(dict.fromkeys(str(c).strip().strip("[]") for c in sentence["cites"]))
            cited.update(cites)
            shown = clean_text(str(sentence["text"]))
            cited_sources = [(sources.items[c].label, sources.items[c].text) for c in cites]
            # Where each number stands in the sentence as shown, for the screen (K10, K11).
            result.append({"text": shown, "cites": cites, "numbers": numbers(shown, cited_sources)})
            kept += 1
        return result

    opening = keep(data.get("opening"), "opening")
    by_line: dict[str, dict[str, Any]] = {}
    requested = set(submission.lines)
    for entry in data.get("lines") or []:
        line = str(entry.get("line") or "").strip().lower().replace(" ", "_")
        line = next(
            (x for x in requested if x == line or _line(x).lower() == line.replace("_", " ")), ""
        )
        if not line:
            count = sum(len(entry.get(s) or []) for s in SECTIONS)
            reasons += ["names a line that was not requested"] * count
            continue
        # A line named twice is one line, under one limit for each of its parts (K12).
        held = by_line.setdefault(line, {"line": line, **{s: [] for s in SECTIONS}})
        for s in SECTIONS:
            keep(entry.get(s), s, held[s], _line(line).lower())
    lines = list(by_line.values())
    missing = keep(data.get("missing"), "missing")
    order = [x.value for x in Line]
    lines.sort(key=lambda e: order.index(str(e["line"])))
    return Checked(
        sections={
            "opening": opening,
            "lines": lines,
            "missing": missing,
            "sources": {k: sources.items[k].as_json() for k in sorted(cited, key=_id_order)},
            "dropped": len(reasons),
            "dropped_reasons": reasons,
        },
        kept=kept,
        dropped=len(reasons),
    )


def _id_order(source_id: str) -> tuple[str, int]:
    return (source_id[0], int(source_id[1:]))


# -- writing it ------------------------------------------------------------------------------


class NothingKept(ValueError):
    """The model answered, but no opening sentence passed the checks."""


def current(db: Session, submission: Submission) -> SubmissionSummary | None:
    found: SubmissionSummary | None = db.scalar(
        select(SubmissionSummary).where(
            SubmissionSummary.organisation_id == submission.organisation_id,
            SubmissionSummary.submission_id == submission.id,
            SubmissionSummary.is_current.is_(True),
        )
    )
    return found


def write(
    db: Session,
    submission: Submission,
    user: User | None = None,
    client: llm.ModelClient | None = None,
    requested_by: str = "entering review",
) -> SubmissionSummary:
    """Ask the model for the summary, keep what passes the checks, and store it as the
    current summary. Raises `llm.ModelUnavailable` with no model, `llm.ModelError` when
    the answer is unusable, `NothingKept` when no sentence passed."""
    client = client or llm.get_client()
    sources = gather(db, submission)
    reply = client.structured(
        task=TASK,
        prompt_version=PROMPT_VERSION,
        system=SYSTEM,
        parts=[llm.Part.of_text(prompt(submission, sources))],
        schema=SCHEMA,
        max_tokens=16000,
    )
    checked = check(reply.data, submission, sources)
    if not checked.sections["opening"]:
        raise NothingKept(
            "No opening sentence of the summary passed the checks"
            f" ({checked.kept} other sentences kept, {checked.dropped} dropped)"
        )
    earlier = current(db, submission)
    if earlier is not None:
        earlier.is_current = False
        db.flush()
    summary = SubmissionSummary(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        sections=checked.sections,
        model=reply.model,
        prompt_version=PROMPT_VERSION,
        written_at=datetime.now(UTC),
        requested_by_user_id=user.id if user else None,
        is_current=True,
    )
    db.add(summary)
    db.flush()
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="summary.written",
        subject_type="submission_summary",
        subject_id=summary.id,
        submission_id=submission.id,
        summary=(
            f"Summary written by {reply.model}: {checked.kept} sentences kept,"
            f" {checked.dropped} dropped by the checks or past a part's limit"
        ),
        user=user,
        actor_type=None if user else ActorType.MODEL,
        actor_label=None if user else reply.model,
        details={
            "requested_by": "a person" if user else requested_by,
            "model": reply.model,
            "prompt_version": PROMPT_VERSION,
            "kept": checked.kept,
            "dropped": checked.dropped,
            "reasons": checked.sections["dropped_reasons"],
        },
    )
    return summary


# -- when it is written, and when it goes stale ----------------------------------------------


def on_stage(db: Session, submission: Submission, move: Move) -> None:
    """Listener (`STAGE_LISTENERS`): written when a submission enters review, unless a
    current summary is already there. With no model configured, nothing is written; when
    the model's answer is unusable, the log says so and a person can ask again."""
    if move.moved_to != Stage.IN_REVIEW or current(db, submission) is not None:
        return
    try:
        write(db, submission)
    except llm.ModelUnavailable:
        return
    except (llm.ModelError, NothingKept) as exc:
        activity.record(
            db,
            organisation_id=submission.organisation_id,
            action="summary.not_written",
            subject_type="submission",
            subject_id=submission.id,
            submission_id=submission.id,
            summary=f"The summary was not written: {exc}",
            actor_type=ActorType.SYSTEM,
            actor_label=ACTOR,
        )


def _source_key(source: dict[str, Any] | Source) -> tuple[Any, ...]:
    """What a source is about, the same however the identifiers are numbered."""
    kind, label, ref = (
        (source.kind, source.label, source.ref)
        if isinstance(source, Source)
        else (source["kind"], source["label"], source.get("ref") or {})
    )
    if kind == "fact":
        return (kind, ref.get("subject_type"), ref.get("subject_id"), ref.get("field"))
    if kind == "claim":
        return (kind, ref.get("loss_id"))
    if kind == "finding" and ref.get("finding_id"):
        return (kind, ref.get("finding_id"))
    if kind == "exposure":
        return (
            kind,
            ref.get("line"),
            ref.get("measure"),
            ref.get("class_code"),
            ref.get("unit_label"),
        )
    if kind == "flag":
        return (kind, ref.get("spotted_flag_id"))
    return (kind, label)


def changed_sources(db: Session, submission: Submission, summary: SubmissionSummary) -> list[str]:
    """The cited sources that no longer say what they said when the summary was written:
    a value, a rule result or score, the loss history, a finding hidden or fetched again,
    or something missing that has since arrived."""
    now = {_source_key(s): (s.label, s.text) for s in gather(db, submission).items.values()}
    cited = (summary.sections or {}).get("sources", {})
    return [
        source_id
        for source_id, source in cited.items()
        if now.get(_source_key(source)) != (source["label"], source["text"])
    ]


def mark_if_changed(db: Session, submission: Submission) -> bool:
    """Mark the current summary as written before a change, once. Never rewrites it."""
    summary = current(db, submission)
    if summary is None or summary.stale_since is not None:
        return False
    moved = changed_sources(db, submission, summary)
    if not moved:
        return False
    summary.stale_since = datetime.now(UTC)
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="summary.stale",
        subject_type="submission_summary",
        subject_id=summary.id,
        submission_id=submission.id,
        summary="A source the summary cites has changed since it was written",
        actor_type=ActorType.SYSTEM,
        actor_label=ACTOR,
        details={"sources": moved},
    )
    return True


def on_facts(db: Session, submission: Submission, changes: list[FactChange]) -> None:
    """Listener (`FACT_LISTENERS`): when a cited source has changed, the summary is
    marked as written before the change. It is not rewritten. (Triage may re-score in
    its own listener after this one: the summary card checks again when it is read.)"""
    if any(c.value_changed for c in changes):
        mark_if_changed(db, submission)


def write_for_seed(db: Session, submission: Submission) -> SubmissionSummary | None:
    """The seed writes summaries only from recorded responses, never by calling a model."""
    settings = get_settings()
    client = llm.RecordedModelClient(Path(settings.model_recordings_dir), settings.model_name)
    try:
        return write(db, submission, client=client)
    except (llm.ModelUnavailable, llm.ModelError, NothingKept):
        return None


# -- the tick: summaries a changed value made stale (m5d-risk) -----------------------------


def rewrite_stale(db: Session, organisation: Any, as_of: Any) -> dict[str, int]:
    """Tick job (`JOBS`): each summary in review that a changed value made stale is written
    again, and marked as rewritten, so it never changes silently. With no model configured,
    nothing is written and the summary stays marked."""
    client = llm.get_client()
    rewritten = failed = 0
    # A rewrite on a day with no brief (a weekend) is told in the next brief there is.
    for submission in db.scalars(
        select(Submission).where(
            Submission.organisation_id == organisation.id, Submission.stage == Stage.IN_REVIEW
        )
    ):
        done = current(db, submission)
        if done is not None and (done.sections or {}).get("rewritten"):
            _tell_rewritten(db, submission, as_of, done)
    for submission in db.scalars(
        select(Submission).where(
            Submission.organisation_id == organisation.id, Submission.stage == Stage.IN_REVIEW
        )
    ):
        earlier = current(db, submission)
        if earlier is None or earlier.stale_since is None:
            continue
        stale_since = earlier.stale_since
        try:
            summary = write(
                db, submission, client=client, requested_by="the scheduled work, after a change"
            )
        except llm.ModelUnavailable:
            return {"rewritten": rewritten, "failed": failed, "no_model": 1}
        except (llm.ModelError, NothingKept):
            failed += 1
            continue
        summary.sections = {
            **summary.sections,
            "rewritten": {"after": stale_since.isoformat(), "by": "the scheduled work"},
        }
        rewritten += 1
        _tell_rewritten(db, submission, as_of, summary)
    db.flush()
    return {"rewritten": rewritten, "failed": failed}


def _tell_rewritten(
    db: Session, submission: Submission, as_of: Any, summary: SubmissionSummary
) -> None:
    """A line in the assignee's brief: the file's summary was written again. Once per
    summary, in the first brief there is (a weekend has none)."""
    from app.models import Brief

    user_id = submission.assigned_underwriter_id
    if user_id is None:
        return
    told = db.scalar(
        select(Brief.id)
        .where(Brief.user_id == user_id, Brief.items.contains([{"summary_id": str(summary.id)}]))
        .limit(1)
    )
    brief = db.scalar(select(Brief).where(Brief.user_id == user_id, Brief.for_date == as_of))
    if told is not None or brief is None:
        return
    brief.items = [
        *(brief.items or []),
        {
            "kind": "summary_rewritten",
            "text": "The summary was written again: a value it cited had changed",
            "source": "summary",
            "summary_id": str(summary.id),
            "submission_id": str(submission.id),
            "reference": submission.reference,
            "insured": submission.insured.legal_name,
        },
    ]
