"""Reading each catalogue field from a submission, with the facts behind it (contract 4.4).

A rule reads values only through here. Each read gives the value, or None when it is
missing (never zero), and the facts it came from, each with whether it is proposed or
confirmed. The calculated values of contract section 5 are worked out here too, and are
unknown whenever something they need is missing.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import measures
from app.enums import ExposureMeasure, Line, RuleSubject
from app.fact_reads import SubmissionFacts
from app.measures import present
from app.models import (
    Building,
    ConfigVersion,
    Exposure,
    Fact,
    Location,
    LocationGrade,
    Loss,
    Submission,
    UnderlyingPolicy,
    VehicleGroup,
)
from app.rules.catalogue import LIMIT_REQUESTED
from app.rules.industry import industry_of
from app.rules.vocabulary import ADDED_PREFIX

LINE_LABELS: dict[str, str] = {
    "general_liability": "General liability",
    "commercial_auto": "Commercial auto",
    "workers_compensation": "Workers compensation",
    "excess": "Excess",
    "property": "Property",
}

# A person's value outranks a document's when a field has more than one fact.
_RANK = {"overridden": 3, "confirmed": 2, "proposed": 1}


@dataclass(frozen=True)
class Subject:
    """One record a rule is tested on."""

    kind: RuleSubject
    record: Any  # the model, or the line's key for a line, or the submission
    line: Line | None
    label: str
    id: uuid.UUID | None = None

    def as_json(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "id": str(self.id) if self.id else None,
            "label": self.label,
            "line": self.line.value if self.line else None,
        }


@dataclass
class Read:
    value: Any
    facts: list[dict[str, Any]] = field(default_factory=list)

    @property
    def missing(self) -> bool:
        return self.value is None or (isinstance(self.value, str) and not self.value.strip())


# A rule on an exposure tests these keys (exposure research 6.5); the record's own names.
_EXPOSURE_FIELDS = {
    "class_code": "class_code",
    "class_description": "class_description",
    "state": "state",
    "measure": "measure",
    "amount": "amount",
    "unit_label": "unit_label",
}
# A line's total of one measure, and the lines each exists on (exposure research 6.5).
_LINE_TOTALS: dict[str, tuple[Line, ...]] = {
    "sales": (Line.GENERAL_LIABILITY,),
    "payroll": (Line.GENERAL_LIABILITY, Line.WORKERS_COMPENSATION),
    "area": (Line.GENERAL_LIABILITY,),
    "drivers": (Line.COMMERCIAL_AUTO,),
}


def _latest_grades(
    db: Session, submission: Submission
) -> dict[uuid.UUID, dict[str, tuple[str, uuid.UUID]]]:
    """Each premises' grades by subject, with the grade's own record, from the latest
    grades fetched."""
    from app.property.grades import latest  # the property lane's; imported late

    result = latest(db, submission)
    if result is None:
        return {}
    out: dict[uuid.UUID, dict[str, tuple[str, uuid.UUID]]] = {}
    for row in db.scalars(select(LocationGrade).where(LocationGrade.result_id == result.id)):
        out.setdefault(row.location_id, {})[str(row.subject)] = (str(row.grade), row.id)
    return out


def five_years_before(day: date) -> date:
    try:
        return day.replace(year=day.year - 5)
    except ValueError:  # 29 February
        return day.replace(year=day.year - 5, day=28)


def periods_cover(periods: list[tuple[date, date]], start: date, end: date) -> bool:
    """Whether the periods, joined end to start (a day's gap allowed), cover start to end.

    The one test of coverage: the rules use it for the loss-run years, and the loss grid
    (`app.risk.grid`) uses it to tell a year with no loss run from a year with no losses."""
    reached = start
    for period_start, period_end in sorted(periods):
        if period_start > reached + timedelta(days=1):
            return False
        reached = max(reached, period_end)
        if reached >= end - timedelta(days=1):
            return True
    return reached >= end - timedelta(days=1)


class Reader:
    """Reads values off one submission. Facts are loaded once."""

    def __init__(
        self,
        db: Session,
        submission: Submission,
        version: ConfigVersion | None,
        *,
        facts: SubmissionFacts | None = None,
    ):
        self.db = db
        self.submission = submission
        self.version = version
        self._facts: dict[tuple[str, uuid.UUID, str], Fact] = {}
        for fact in (facts or SubmissionFacts.load(db, submission)).for_submission(submission):
            key = (fact.subject_type, fact.subject_id, fact.field)
            known = self._facts.get(key)
            if known is None or _RANK[fact.status] >= _RANK[known.status]:
                self._facts[key] = fact
        self._industry: Any = None
        self._cache: dict[tuple[Any, ...], Read] = {}
        self._grades: dict[uuid.UUID, dict[str, tuple[str, uuid.UUID]]] | None = None

    # -- facts -----------------------------------------------------------------

    def fact(self, subject_type: str, subject_id: uuid.UUID, name: str) -> list[dict[str, Any]]:
        found = self._facts.get((subject_type, subject_id, name))
        if found is None:
            return []
        return [
            {
                "fact_id": str(found.id),
                "subject_type": subject_type,
                "subject_id": str(subject_id),
                "field": name,
                "status": found.status.value if hasattr(found.status, "value") else found.status,
            }
        ]

    # -- the records a rule runs on --------------------------------------------

    def lines(self) -> list[Line]:
        return [Line(x) for x in self.submission.lines]

    def subjects(self, kind: RuleSubject, line: Line | None) -> list[Subject]:
        s = self.submission
        if kind == RuleSubject.SUBMISSION:
            return [Subject(kind, s, None, "The submission", s.id)]
        if kind == RuleSubject.LINE:
            lines = [line] if line is not None else self.lines()
            return [Subject(kind, x.value, x, LINE_LABELS[x.value]) for x in lines]
        if kind == RuleSubject.VEHICLE_GROUP:
            return [
                Subject(kind, v, Line.COMMERCIAL_AUTO, vehicle_label(v), v.id)
                for v in present(s.vehicle_groups)
            ]
        if kind == RuleSubject.VEHICLE:
            return [
                Subject(kind, v, Line.COMMERCIAL_AUTO, f"Vehicle {v.vin}", v.id)
                for v in present(s.vehicles)
            ]
        if kind == RuleSubject.EXPOSURE:
            of = line or Line.GENERAL_LIABILITY
            return [
                Subject(kind, e, of, exposure_label(e), e.id) for e in measures.exposures_of(s, of)
            ]
        if kind == RuleSubject.UNDERLYING_POLICY:
            return [
                Subject(kind, u, Line.EXCESS, underlying_label(u), u.id)
                for u in present(s.underlying_policies)
            ]
        if kind == RuleSubject.NAMED_INSURED:
            return [
                Subject(kind, n, None, f"Named insured {n.name}", n.id)
                for n in present(s.named_insureds)
            ]
        if kind == RuleSubject.LOCATION:
            return [
                Subject(kind, x, line or Line.PROPERTY, f"Location {x.number}", x.id)
                for x in present(s.locations)
            ]
        if kind == RuleSubject.BUILDING:
            return [
                Subject(kind, b, Line.PROPERTY, building_label(x, b), b.id)
                for x in present(s.locations)
                for b in present(x.buildings)
            ]
        claims = [c for c in s.losses if not c.excluded and (line is None or c.line == line)]
        return [
            Subject(kind, c, Line(c.line) if c.line else None, claim_label(c), c.id) for c in claims
        ]

    def has_loss_runs(self, line: Line | None) -> bool:
        return any(line is None or p.line == line for p in self.submission.loss_periods)

    # -- one field on one record -----------------------------------------------

    def read(self, subject: Subject, key: str) -> Read:
        cache_key = (subject.kind, subject.id, subject.line, key)
        if cache_key not in self._cache:
            self._cache[cache_key] = self._read(subject, key)
        return self._cache[cache_key]

    def _read(self, subject: Subject, key: str) -> Read:
        kind, record = subject.kind, subject.record
        if key.startswith(ADDED_PREFIX):
            return self._added(subject, key.removeprefix(ADDED_PREFIX))
        if kind == RuleSubject.LINE and subject.line is not None:
            found = self._line(subject.line, key)
            if found is not None:
                return found
        if kind == RuleSubject.VEHICLE_GROUP and key in (
            "vehicle_type",
            "truck_size",
            "radius",
            "count",
        ):
            return self._attribute(record, "vehicle_group", key)
        if kind == RuleSubject.VEHICLE_GROUP and key in (
            "unit",
            "business_use",
            "garaging_state",
            "total_value",
        ):
            return self._attribute(record, "vehicle_group", key)
        if kind == RuleSubject.VEHICLE:
            if key in ("vin", "model_year"):
                return self._attribute(record, "vehicle", key)
            if key == "vehicle_age":
                return self._age(record, "vehicle", "model_year", measures.vehicle_age)
        if kind == RuleSubject.EXPOSURE and key in _EXPOSURE_FIELDS:
            return self._attribute(record, "exposure", _EXPOSURE_FIELDS[key])
        if kind == RuleSubject.UNDERLYING_POLICY and key in (
            "line",
            "carrier",
            "description",
            "period_start",
            "period_end",
            "limit_each",
            "limit_aggregate",
        ):
            return self._attribute(record, "underlying_policy", key)
        if kind == RuleSubject.NAMED_INSURED and key in (
            "name",
            "relation",
            "operations",
            "state",
            "tax_id",
        ):
            return self._attribute(record, "named_insured", key)
        if kind in (RuleSubject.LOCATION, RuleSubject.BUILDING):
            location = record if kind == RuleSubject.LOCATION else record.location
            if key in ("state", "city", "county", "postal_code"):
                return self._attribute(location, "location", key)
            if key.startswith("grade_"):
                return self._grade(location, key.removeprefix("grade_"))
        if kind == RuleSubject.BUILDING:
            if key == "total_insured_value":
                return self._building_total(record)
            if key == "roof_age":
                return self._age(record, "building", "roof_year", measures.roof_age)
            if hasattr(Building, key):
                return self._attribute(record, "building", key)
        if kind == RuleSubject.CLAIM and key in (
            "line",
            "status",
            "date_of_loss",
            "date_reported",
            "policy_year",
            "paid",
            "reserved",
            "incurred",
        ):
            if key == "incurred":
                paid = self._attribute(record, "loss", "paid")
                reserved = self._attribute(record, "loss", "reserved")
                return Read(record.incurred, paid.facts + reserved.facts)
            return self._attribute(record, "loss", key)
        return self._submission(key)

    def _attribute(self, record: Any, subject_type: str, key: str) -> Read:
        value = getattr(record, key)
        if hasattr(value, "value"):  # an enum
            value = value.value
        if isinstance(value, str) and not value.strip():
            value = None
        return Read(value, self.fact(subject_type, record.id, key))

    def _line(self, line: Line, key: str) -> Read | None:
        coverage = (self.submission.requested_coverage or {}).get(line.value) or {}
        if key == "governing_state":
            path = f"requested_coverage.{line.value}.governing_state"
        elif key == "limit_requested" and line in LIMIT_REQUESTED:
            path = LIMIT_REQUESTED[line]
        elif key == "general_aggregate" and line == Line.GENERAL_LIABILITY:
            path = "requested_coverage.general_liability.general_aggregate"
        elif key in ("claims_5y_count", "incurred_5y_total"):
            return self._five_years([line], key)
        elif key == "attachment_point" and line == Line.EXCESS:
            path = "requested_coverage.excess.attachment_point"
        elif key in _LINE_TOTALS and line in _LINE_TOTALS[key]:
            return self._total(line, ExposureMeasure(key))
        elif key == "employees" and line == Line.WORKERS_COMPENSATION:
            return self._total(line, ExposureMeasure.EMPLOYEES)
        elif key in ("power_units", "trailers") and line == Line.COMMERCIAL_AUTO:
            return self._vehicles(key)
        else:
            return None
        raw = coverage.get(path.rsplit(".", 1)[1])
        value: Any = raw
        if key != "governing_state" and raw is not None:
            value = Decimal(str(raw))
        if isinstance(value, str) and not value.strip():
            value = None
        return Read(value, self.fact("submission", self.submission.id, path))

    def _added(self, subject: Subject, key: str) -> Read:
        values = self.submission.custom_values or {}
        if subject.kind == RuleSubject.LINE and subject.line is not None:
            raw = (values.get(subject.line.value) or {}).get(key)
            path = f"custom.{subject.line.value}.{key}"
        else:
            raw = values.get(key)
            path = f"custom.{key}"
        if isinstance(raw, str) and not raw.strip():
            raw = None
        return Read(raw, self.fact("submission", self.submission.id, path))

    def _submission(self, key: str) -> Read:
        s, insured = self.submission, self.submission.insured
        if key in ("industry_type", "industry_segment"):
            return self._industry_read(key)
        if key == "sic_code":
            return self._attribute(insured, "insured", "sic_code")
        if key == "insured_state":
            return self._attribute(insured, "insured", "state")
        if key in ("year_established", "annual_revenue", "annual_payroll", "employees"):
            return self._attribute(insured, "insured", key)
        if key == "is_renewal":
            return Read(bool(s.is_renewal), self.fact("submission", s.id, "is_renewal"))
        if key == "broker":
            return Read(s.broker.name if s.broker else None)
        if key == "producer":
            return Read(s.producer.name if s.producer else None)
        if key == "office":
            name = s.office.name if s.office else None
            return Read(name, self.fact("submission", s.id, "broker.office"))
        if key == "broker_kind":
            return Read(s.broker.kind.value if s.broker and s.broker.kind else None)
        if key == "named_insured_count":
            worked = measures.named_insured_count(s)
            facts = [f for n in worked.records for f in self.fact("named_insured", n.id, "name")]
            return Read(worked.value, facts)
        if key == "years_in_business":
            year = self._attribute(insured, "insured", "year_established")
            effective = self._attribute(s, "submission", "effective_date")
            value = None
            if not year.missing and not effective.missing:
                value = effective.value.year - int(year.value)
            return Read(value, year.facts + effective.facts)
        if key == "days_to_effective_date":
            effective = self._attribute(s, "submission", "effective_date")
            value = None
            if not effective.missing:
                value = (effective.value - s.received_at.astimezone(UTC).date()).days
            return Read(value, effective.facts)
        if key == "total_insured_value":
            return self._submission_total()
        if key in ("claims_5y_count", "incurred_5y_total"):
            return self._five_years(self.lines(), key)
        raise KeyError(key)

    def _industry_read(self, key: str) -> Read:
        if self._industry is None:
            self._industry = industry_of(self.db, self.submission, self.version)
        facts = self.fact("insured", self.submission.insured.id, "sic_code")
        if isinstance(self._industry, str):  # why there is none
            return Read(None, facts)
        return Read(self._industry.key if key == "industry_type" else self._industry.segment, facts)

    # -- worked-out values (`app.measures`) --------------------------------------

    def _total(self, line: Line, measure: ExposureMeasure) -> Read:
        worked = measures.line_total(self.submission, line, measure)
        # Every row's amount, and what made it one of the line's rows of that measure.
        facts = [
            f
            for e in worked.records
            for name in ("amount", "line", "measure")
            for f in self.fact("exposure", e.id, name)
        ]
        return Read(worked.value, facts)

    def _vehicles(self, key: str) -> Read:
        worked = (measures.power_units if key == "power_units" else measures.trailers)(
            self.submission
        )
        facts = [
            f
            for g in worked.records
            for name in ("count", "vehicle_type", "unit")
            for f in self.fact("vehicle_group", g.id, name)
        ]
        return Read(worked.value, facts)

    def _age(self, record: Any, subject_type: str, year_field: str, how: Any) -> Read:
        effective = self._attribute(self.submission, "submission", "effective_date")
        year = self._attribute(record, subject_type, year_field)
        worked = how(record, None if effective.missing else effective.value)
        return Read(worked.value, year.facts + effective.facts)

    def _grade(self, location: Location, subject: str) -> Read:
        if self._grades is None:
            self._grades = _latest_grades(self.db, self.submission)
        found = self._grades.get(location.id, {}).get(subject)
        worked = measures.grade({subject: found[0]} if found else {}, subject)
        # A grade is outside data, not a fact: it is cited by its own record, so the
        # result says what it read and where from.
        cited = (
            [
                {
                    "fact_id": None,
                    "subject_type": "location_grade",
                    "subject_id": str(found[1]),
                    "field": f"grade_{subject}",
                    "status": "from an outside source",
                }
            ]
            if found
            else []
        )
        return Read(worked.value, cited)

    # -- calculated values (contract section 5) --------------------------------

    def _building_total(self, building: Building) -> Read:
        facts = [
            f
            for part in ("building_value", "contents_value", "business_income_value")
            for f in self.fact("building", building.id, part)
        ]
        return Read(building.total_insured_value, facts)

    def _submission_total(self) -> Read:
        buildings = [b for x in present(self.submission.locations) for b in present(x.buildings)]
        reads = [self._building_total(b) for b in buildings]
        facts = [f for r in reads for f in r.facts]
        if not reads or any(r.missing for r in reads):
            return Read(None, facts)
        return Read(sum((r.value for r in reads), Decimal(0)), facts)

    def _five_years(self, lines: list[Line], key: str) -> Read:
        """Claims with a date of loss in the five policy years before the effective date,
        over `lines`: known only when loss runs cover all five years of every line, and
        for the total only when every counted claim has its paid and reserved amounts."""
        s = self.submission
        effective = self._attribute(s, "submission", "effective_date")
        if effective.missing:
            return Read(None, effective.facts)
        end: date = effective.value
        start = five_years_before(end)
        facts = list(effective.facts)
        for line in lines:
            covering = [p for p in s.loss_periods if p.line == line]
            for period in covering:
                facts += self.fact("loss_period", period.id, "period_start")
                facts += self.fact("loss_period", period.id, "period_end")
            periods = [(p.period_start, p.period_end) for p in covering]
            if not periods_cover(periods, start, end):
                return Read(None, facts)
        count = 0
        total = Decimal(0)
        total_known = True
        for claim in s.losses:
            if claim.excluded:
                continue
            claim_line = self._attribute(claim, "loss", "line")
            if not claim_line.missing and Line(claim_line.value) not in lines:
                continue  # another line's claim
            day = self._attribute(claim, "loss", "date_of_loss")
            facts += day.facts + claim_line.facts
            if day.missing:
                return Read(None, facts)  # cannot tell whether it falls in the period
            if not start <= day.value < end:
                continue
            if claim_line.missing and set(lines) != set(self.lines()):
                return Read(None, facts)  # cannot tell which line
            count += 1
            incurred = claim.incurred
            facts += self.fact("loss", claim.id, "paid") + self.fact("loss", claim.id, "reserved")
            if incurred is None:
                total_known = False
            else:
                total += incurred
        if key == "claims_5y_count":
            return Read(count, facts)
        return Read(total if total_known else None, facts)


# -- how a record is named in a reason ------------------------------------------------

_WORDS = {
    "trucks_tractors_trailers": "trucks, tractors and trailers",
    "private_passenger": "private passenger",
    "dealers_garages": "dealers and garages",
    "extra_heavy": "extra heavy",
    "long_distance": "long distance",
}


def words(value: str) -> str:
    return _WORDS.get(value, value.replace("_", " "))


def vehicle_label(group: VehicleGroup) -> str:
    parts = [words(str(group.vehicle_type))]
    detail = [words(str(x)) for x in (group.truck_size, group.radius) if x]
    if detail:
        parts.append(f"({', '.join(detail)})")
    return f"Vehicles: {' '.join(parts)}, {group.count}"


def exposure_label(exposure: Exposure) -> str:
    line = LINE_LABELS.get(str(exposure.line), str(exposure.line))
    measure = words(str(exposure.measure))
    where = f", {exposure.state}" if exposure.state else ""
    if exposure.class_code:
        described = f": {exposure.class_description}" if exposure.class_description else ""
        return f"{line} class {exposure.class_code}{described}{where} ({measure})"
    return f"{line} {measure}{where}"


def underlying_label(policy: UnderlyingPolicy) -> str:
    label = f"Underlying {words(str(policy.line))}"
    return f"{label} with {policy.carrier}" if policy.carrier else label


def building_label(location: Location, building: Building) -> str:
    label = f"Location {location.number}, building {building.number}"
    if building.description:
        label += f": {building.description}"
    return label


def claim_label(claim: Loss) -> str:
    label = f"Claim {claim.claim_number}" if claim.claim_number else "A claim with no number"
    if claim.date_of_loss:
        label += f" of {claim.date_of_loss.isoformat()}"
    return label
