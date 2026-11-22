"""Generator 0.6.0, Part 3 of the depth contract (section 8): what the synthetic world adds.

Offices under every broker and two wholesalers; exposures for every line, with earlier
years; vehicle groups' unit, use, garaging state and value, and a schedule of vehicles;
underlying policies under every excess; named insureds; valuation dates on loss runs;
roof years; and the world's own tables: our class tables, the synthetic factor table, the
sanctions stand-in list and the outcome import of the closed history.

Every value here is drawn from a generator of its own, `random.Random(f"{seed}:<purpose>:
<id>")`, never from the generator's main sequence, so the book as it was before (the
submissions, references, insureds, locations, losses and the history) is unchanged for the
same arguments. Nothing reads the clock or the global random state.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from uuid import UUID

from uw_synth import vocab
from uw_synth.models import (
    LINE_ORDER,
    Broker,
    BrokerOffice,
    BusinessUse,
    ClassRow,
    ClosedSubmission,
    Exposure,
    ExposurePeriod,
    FactorRow,
    Insured,
    Line,
    Location,
    Measure,
    NamedInsured,
    OutcomeRow,
    PeriodKind,
    Relation,
    SanctionsEntry,
    Submission,
    UnderlyingPolicy,
    Vehicle,
    VehicleGroup,
    VehicleUnit,
)
from uw_synth.vocab import SubIndustry

Uid = Callable[[str, int], UUID]

# Two of the eight brokers place business for retailers (whole-path 10.3, B4): mid-sized
# and appointed, so the wholesale cases are not mixed up with an unappointed broker.
WHOLESALERS = (5, 6)
# What the excess sits on and what each line is measured by, for the earlier years.
MONEY_MEASURES: frozenset[str] = frozenset(
    {"payroll", "sales", "subcontracted_cost", "operating_expenditures", "cost_of_hire",
     "insured_value"}
)  # fmt: skip
# Carriers whose loss runs print a year's exposure beside each policy period.
EXPOSURE_ON_LOSS_RUN = frozenset(
    {"Larkmoor Casualty", "Greyfriars Indemnity", "Stonechat Assurance"}
)
# The loss run is valued a few days before the broker forwards it.
VALUATION_LAG = timedelta(days=5)


def _rng(seed: int, purpose: str, key: object) -> random.Random:
    return random.Random(f"{seed}:{purpose}:{key}")


def _money(value: float, nearest: int = 1000) -> Decimal:
    return Decimal(round(value / nearest) * nearest)


def _blank(rng: random.Random, amount: Decimal, chance: float = 0.08) -> Decimal | None:
    """Now and then an amount the application leaves blank, so "unknown" is seen."""
    return None if rng.random() < chance else amount


# -- brokers ------------------------------------------------------------------------------


def brokers(seed: int, uid: Uid, given: list[Broker]) -> list[Broker]:
    """Every broker with one to three offices (the first where the broker is), each producer
    placed in one, and two of them wholesalers."""
    out = []
    for i, broker in enumerate(given):
        rng = _rng(seed, "offices", i)
        count = rng.choices([1, 2, 3], weights=[3, 2, 1])[0]
        places = [(broker.address.city, broker.address.state)]
        while len(places) < count:
            city = rng.choice(vocab.CITIES)
            if (city[0], city[1]) not in places:
                places.append((city[0], city[1]))
        offices = [
            BrokerOffice(id=uid("office", i * 10 + j), name=city, city=city, state=state)
            for j, (city, state) in enumerate(places)
        ]
        weights = [3] + [1] * (len(offices) - 1)
        producers = [
            p.model_copy(update={"office_id": rng.choices(offices, weights=weights)[0].id})
            for p in broker.producers
        ]
        out.append(
            broker.model_copy(
                update={
                    "offices": offices,
                    "producers": producers,
                    "kind": "wholesaler" if i in WHOLESALERS else "retailer",
                }
            )
        )
    return out


def retailers(seed: int, submissions: list[Submission], brokers: list[Broker]) -> list[Submission]:
    """The retailer behind each wholesaler's submission. A repeat of an insured from the
    same wholesaler (a planted duplicate) names the same retailer; any other submission for
    the same insured keeps a retailer of its own, so only the planted cases clash."""
    kinds = {b.id: b.kind for b in brokers}
    stem = {b.id: b.name.split(" ")[0] for b in brokers}
    retail = [b.id for b in brokers if b.kind == "retailer"]
    by_id = {s.id: s for s in submissions}
    out: dict[UUID, Submission] = {}
    for s in submissions:
        if kinds.get(s.broker_id) != "wholesaler" or s.retail_broker_id is not None:
            out[s.id] = s
            continue
        partner = by_id.get(s.planted_with) if s.planted_with else None
        if s.planted == "duplicate" and partner is not None and partner.id in out:
            out[s.id] = s.model_copy(update={"retail_broker_id": out[partner.id].retail_broker_id})
            continue
        taken: set[UUID] = set()
        for other in submissions:
            if other.id != s.id and other.insured_id == s.insured_id:
                taken.add(other.broker_id)
                settled = out.get(other.id, other)
                if settled.retail_broker_id is not None:
                    taken.add(settled.retail_broker_id)
        # Never a retailer that shares the wholesaler's name: they would read as one firm.
        choices = [b for b in retail if b not in taken and stem[b] != stem[s.broker_id]]
        retailer = _rng(seed, "retailer", s.id).choice(choices)
        out[s.id] = s.model_copy(update={"retail_broker_id": retailer})
    return [out[s.id] for s in submissions]


# -- one submission -------------------------------------------------------------------------


def enrich(
    seed: int, submission: Submission, insured: Insured, sub: SubIndustry, broker: Broker
) -> Submission:
    """Everything 0.6.0 adds to one open submission, from generators keyed by its id."""
    producer = next(p for p in broker.producers if p.id == submission.producer_id)
    key = submission.id
    valued = submission.email.received_at.date() - VALUATION_LAG
    locations = _roofs(seed, submission)
    groups = _groups(seed, submission, insured)
    exposures = [
        *submission.exposures,
        *_more_liability(seed, submission, insured, sub),
        *_auto(seed, submission, groups),
        *_workers_compensation(seed, submission, insured, sub),
    ]
    underlying, attachment, more = _underlying(seed, submission, insured, groups, exposures)
    exposures += more
    coverage = submission.requested_coverage
    if coverage.excess is not None:
        coverage = coverage.model_copy(
            update={"excess": coverage.excess.model_copy(update={"attachment_point": attachment})}
        )
    named, scheduled = _named_insureds(seed, submission, insured)
    updated = submission.model_copy(
        update={
            "office_id": producer.office_id,
            "requested_coverage": coverage,
            "locations": locations,
            "exposures": exposures,
            "vehicle_groups": groups,
            "loss_periods": [
                p.model_copy(update={"valuation_date": valued}) for p in submission.loss_periods
            ],
            "underlying": underlying,
            "named_insureds": named,
            "named_insured_schedule": scheduled,
        }
    )
    return updated.model_copy(
        update={
            "exposure_periods": _periods(seed, updated),
            "vehicles": _vehicles(updated, _rng(seed, "vehicles", key)),
        }
    )


def _roofs(seed: int, submission: Submission) -> list[Location]:
    """The year each roof was laid or last replaced; now and then the statement gives none."""
    year = submission.effective_date.year
    out = []
    for loc in submission.locations:
        buildings = []
        for b in loc.buildings:
            rng = _rng(seed, "roof", f"{submission.id}:{loc.number}:{b.number}")
            roof = None
            if rng.random() < 0.85:
                roof = max(b.year_built, year - rng.randint(0, 28))
            buildings.append(b.model_copy(update={"roof_year": roof}))
        out.append(loc.model_copy(update={"buildings": buildings}))
    return out


_VALUE_EACH: dict[tuple[str, str | None], tuple[int, int]] = {
    ("private_passenger", None): (28_000, 52_000),
    ("public", None): (70_000, 160_000),
    ("special", None): (45_000, 140_000),
    ("dealers_garages", None): (22_000, 45_000),
}
_VALUE_TRUCK: dict[str, tuple[int, int]] = {
    "light": (38_000, 62_000),
    "medium": (60_000, 95_000),
    "heavy": (90_000, 150_000),
    "extra_heavy": (120_000, 190_000),
}


def _groups(seed: int, submission: Submission, insured: Insured) -> list[VehicleGroup]:
    """Each group's unit and business use (trucks, tractors and trailers only), where its
    vehicles are garaged and their total value as given (now and then not given)."""
    home = insured.mailing_address.state
    out = []
    for i, g in enumerate(submission.vehicle_groups):
        rng = _rng(seed, "vehicle-group", f"{submission.id}:{i}")
        unit: VehicleUnit | None = None
        use: BusinessUse | None = None
        if g.vehicle_type == "trucks_tractors_trailers":
            if g.truck_size in ("light", "medium"):
                unit = "truck"
            else:
                unit = rng.choices(["truck", "tractor", "trailer"], weights=[4, 4, 2])[0]  # type: ignore[assignment]
            use = rng.choices(["service", "retail", "commercial"], weights=[5, 2, 3])[0]  # type: ignore[assignment]
        state = home if rng.random() < 0.85 else rng.choice(vocab.CITIES)[1]
        if unit == "trailer":
            band = (25_000, 60_000)
        elif g.truck_size is not None:
            band = _VALUE_TRUCK[g.truck_size]
        else:
            band = _VALUE_EACH[(g.vehicle_type, None)]
        value = _money(g.count * rng.uniform(*band))
        out.append(
            g.model_copy(
                update={
                    "unit": unit,
                    "business_use": use,
                    "garaging_state": state,
                    "total_value": _blank(rng, value, 0.1),
                }
            )
        )
    return out


def _more_liability(
    seed: int, submission: Submission, insured: Insured, sub: SubIndustry
) -> list[Exposure]:
    """General liability measures beside the classes, where they are natural: the cost of
    work let out on a contractor, living units on a habitational risk, holes on a golf
    course, admissions at an event venue. No class: each is a total for the line."""
    if "general_liability" not in submission.lines:
        return []
    rng = _rng(seed, "gl-measures", submission.id)
    revenue = float(insured.annual_revenue)
    rows: list[Exposure] = []

    def row(measure: Measure, amount: Decimal, unit: str | None = None) -> None:
        rows.append(
            Exposure(
                line="general_liability",
                measure=measure,
                unit_label=unit,
                amount=_blank(rng, amount),
            )
        )

    if sub.segment == "Construction" and rng.random() < 0.85:
        row("subcontracted_cost", _money(revenue * rng.uniform(0.08, 0.35)))
    if sub.key == "habitational":
        area = next((e.amount for e in submission.exposures if e.measure == "area"), None)
        units = float(area) / rng.uniform(850, 1100) if area else revenue / 14_000
        row("units", Decimal(max(4, round(units))))
    if sub.key == "golf_courses_golf_facilities_eagle_3sm":
        row("each", Decimal(rng.choice([9, 18, 18, 27, 36])), "holes")
    if sub.key == "hospitality_non_hotel_restaurant" and rng.random() < 0.7:
        row("admissions", _money(revenue / rng.uniform(25, 60), 100))
    return rows


def _auto(seed: int, submission: Submission, groups: list[VehicleGroup]) -> list[Exposure]:
    """Drivers, the cost of hire and, for trucks that go far, miles."""
    if "commercial_auto" not in submission.lines:
        return []
    rng = _rng(seed, "auto-measures", submission.id)
    power = sum(g.count for g in groups if g.unit != "trailer")
    rows = [
        Exposure(
            line="commercial_auto",
            measure="drivers",
            amount=_blank(rng, Decimal(max(1, round(power * rng.uniform(1.0, 1.5))))),
        )
    ]
    if rng.random() < 0.4:
        rows.append(
            Exposure(
                line="commercial_auto",
                measure="cost_of_hire",
                amount=_blank(rng, _money(rng.uniform(5_000, 120_000), 500)),
            )
        )
    far = any(g.vehicle_type == "trucks_tractors_trailers" and g.radius != "local" for g in groups)
    if far and rng.random() < 0.5:
        rows.append(
            Exposure(
                line="commercial_auto",
                measure="miles",
                amount=_blank(rng, _money(power * rng.uniform(25_000, 80_000))),
            )
        )
    return rows


_WC = {c.code: c for c in vocab.WC_CLASSES}


def _workers_compensation(
    seed: int, submission: Submission, insured: Insured, sub: SubIndustry
) -> list[Exposure]:
    """Payroll and employees by class and state, from our own `WC-nnnn` classes."""
    if "workers_compensation" not in submission.lines:
        return []
    rng = _rng(seed, "wc-measures", submission.id)
    codes = [*vocab.WC_OPERATIONS[sub.key]]
    if not codes or rng.random() < 0.3:
        codes.append(vocab.WC_SALES)
    if "commercial_auto" in submission.lines and rng.random() < 0.5:
        codes.append(vocab.WC_DRIVERS)
    codes.append(vocab.WC_CLERICAL)
    weights = [rng.uniform(1, 4) for _ in codes]
    weights[-1] = sum(weights[:-1]) * rng.uniform(0.1, 0.3) if len(codes) > 1 else 1.0
    total = float(insured.annual_payroll) * rng.uniform(0.9, 1.0)
    home = insured.mailing_address.state
    states = [home]
    if rng.random() < 0.2:
        other = rng.choice([c[1] for c in vocab.CITIES if c[1] != home])
        states.append(other)
    rows = []
    for code, weight in zip(codes, weights, strict=True):
        wc = _WC[code]
        payroll = total * weight / sum(weights)
        share = rng.uniform(0.7, 0.9) if len(states) > 1 else 1.0
        for state, part in zip(states, (share, 1 - share), strict=False):
            amount = payroll * part
            if amount < 1000:
                continue
            employees = max(1, round(amount / rng.uniform(*wc.wage)))
            for measure, value in (
                ("payroll", _money(amount, 100)),
                ("employees", _blank(rng, Decimal(employees))),
            ):
                rows.append(
                    Exposure(
                        line="workers_compensation",
                        class_code=wc.code,
                        class_description=wc.description,
                        state=state,
                        measure=measure,
                        amount=value,
                    )
                )
    return rows


def _underlying(
    seed: int,
    submission: Submission,
    insured: Insured,
    groups: list[VehicleGroup],
    exposures: list[Exposure],
) -> tuple[list[UnderlyingPolicy], Decimal | None, list[Exposure]]:
    """The policies under the excess asked for, with their premium as the submission
    reports it (now and then not given), and the point the excess attaches at. An auto
    policy elsewhere brings its drivers as an exposure row of its own."""
    cover = submission.requested_coverage
    if cover.excess is None:
        return [], None, []
    rng = _rng(seed, "underlying", submission.id)
    start, end = submission.effective_date, submission.expiration_date
    if rng.random() < 0.2:
        # The underlying renews on its own date, a few months off the excess.
        start = start - timedelta(days=rng.choice([31, 61, 92]))
        end = _year_after(start)
    carriers = [c for c in vocab.PRIOR_CARRIERS if c != submission.prior_carrier]

    def premium(amount: float) -> Decimal | None:
        return None if rng.random() < 0.25 else _money(amount, 100)

    policies = []
    more: list[Exposure] = []
    gl = cover.general_liability
    each = gl.each_occurrence if gl is not None else Decimal(1_000_000)
    revenue = float(insured.annual_revenue)
    policies.append(
        UnderlyingPolicy(
            line="general_liability",
            carrier=submission.prior_carrier,
            period_start=start,
            period_end=end,
            limit_each=each,
            limit_aggregate=gl.general_aggregate if gl is not None else each * 2,
            premium=premium(revenue * rng.uniform(0.002, 0.007)),
        )
    )
    auto = cover.commercial_auto
    if auto is not None or rng.random() < 0.4:
        power = sum(g.count for g in groups if g.unit != "trailer") or rng.randint(2, 12)
        policies.append(
            UnderlyingPolicy(
                line="commercial_auto",
                carrier=submission.prior_carrier if auto is not None else rng.choice(carriers),
                period_start=start,
                period_end=end,
                limit_each=auto.liability_limit if auto is not None else Decimal(1_000_000),
                premium=premium(power * rng.uniform(1_800, 4_200)),
            )
        )
        if auto is None:
            more.append(
                Exposure(
                    line="commercial_auto",
                    measure="drivers",
                    amount=Decimal(max(1, round(power * rng.uniform(1.0, 1.4)))),
                )
            )
    wc = cover.workers_compensation
    if wc is not None:
        payroll = sum(
            (e.amount or Decimal(0))
            for e in exposures
            if e.line == "workers_compensation" and e.measure == "payroll"
        )
        policies.append(
            UnderlyingPolicy(
                line="employers_liability",
                carrier=submission.prior_carrier,
                period_start=start,
                period_end=end,
                limit_each=wc.employers_liability_limit,
                limit_aggregate=wc.employers_liability_limit,
                premium=premium(float(payroll) * rng.uniform(0.008, 0.03)),
            )
        )
    attachment = each
    if cover.excess.limit >= 10_000_000 and rng.random() < 0.4:
        layer = Decimal(5_000_000)
        policies.append(
            UnderlyingPolicy(
                line="excess",
                description=f"Lead excess layer of {_dollars(layer)} over the policies above",
                carrier=rng.choice(carriers),
                period_start=start,
                period_end=end,
                limit_each=layer,
                limit_aggregate=layer,
                premium=premium(rng.uniform(8_000, 40_000)),
            )
        )
        attachment = each + layer
    return policies, attachment, more


def _year_after(day: date) -> date:
    try:
        return day.replace(year=day.year + 1)
    except ValueError:
        return day.replace(year=day.year + 1, day=28)


def _dollars(value: Decimal) -> str:
    return f"${value:,.0f}"


_ENTITY = sorted(vocab.ENTITY_SUFFIXES, key=len, reverse=True)
_RELATIONS: list[tuple[Relation, int]] = [
    ("subsidiary", 10),
    ("affiliate", 5),
    ("trading_name", 3),
    ("joint_venture", 1),
    ("other", 1),
]


def base_name(legal_name: str) -> str:
    """The insured's name without its entity suffix: "Copperleaf Grill"."""
    for suffix in _ENTITY:
        if legal_name.endswith(" " + suffix):
            return legal_name[: -len(suffix) - 1]
    return legal_name


def _named_insureds(
    seed: int, submission: Submission, insured: Insured
) -> tuple[list[NamedInsured], bool]:
    """The first named insured is the insured. A third of submissions schedule 2 to 12
    more: subsidiaries, affiliates, trading names, now and then a joint venture."""
    first = NamedInsured(
        name=insured.legal_name,
        relation="first_named",
        operations=insured.industry_description,
        state=insured.mailing_address.state,
        tax_id=insured.tax_id,
    )
    rng = _rng(seed, "named-insureds", submission.id)
    if rng.random() >= 1 / 3:
        return [first], False
    base = base_name(insured.legal_name)
    home = insured.mailing_address.state
    named = [first]
    seen = {first.name}
    tails = list(vocab.SUBSIDIARY_TAILS)
    parent_given = False
    for _ in range(rng.randint(2, 12)):
        relation = rng.choices([r for r, _ in _RELATIONS], [w for _, w in _RELATIONS])[0]
        if relation == "subsidiary" and not parent_given and rng.random() < 0.06:
            relation, parent_given = "parent", True
        suffix = rng.choice(["LLC", "LLC", "Inc.", "Co."])
        note: str | None = None
        under: str | None = first.name
        tax: str | None = f"00-{rng.randint(1000000, 9999999)}"
        state = home if rng.random() < 0.8 else rng.choice(vocab.CITIES)[1]
        if relation == "subsidiary":
            if rng.random() < 0.25 or not tails:
                name = f"{base} of {rng.choice(vocab.CITIES)[0]} {suffix}"
            else:
                name = f"{base} {tails.pop(rng.randrange(len(tails)))} {suffix}"
            operations = rng.choice(vocab.SUBSIDIARY_OPERATIONS)
            subsidiaries = [n.name for n in named if n.relation == "subsidiary"]
            if subsidiaries and rng.random() < 0.2:
                under = rng.choice(subsidiaries)
                note = "a subsidiary of a subsidiary"
        elif relation == "parent":
            name = f"{base} Group Holdings Inc."
            operations = "Owns the first named insured"
            under = None
            note = "parent company"
        elif relation == "affiliate":
            name = f"{rng.choice(vocab.LAST_NAMES)} {rng.choice(vocab.AFFILIATE_WORDS)} {suffix}"
            operations = rng.choice(vocab.AFFILIATE_OPERATIONS)
        elif relation == "trading_name":
            name = f"{base.split(' ')[0]} {rng.choice(vocab.TRADING_WORDS)}"
            operations = "Trades under this name"
            note = "a name the first named insured trades under"
            tax = None
        elif relation == "joint_venture":
            other = rng.choice([s for s in vocab.NAME_STEMS if s not in base])
            name = f"{base} and {other} Joint Venture"
            operations = "A joint venture for one project"
            note = f"{rng.choice([50, 50, 60, 40])}% owned"
        else:
            name = f"{base} Employee Benefit Trust"
            operations = "Holds the employees' benefit plan"
            note = "employee benefit trust"
        if name in seen:
            continue
        seen.add(name)
        if tax is not None and rng.random() < 0.15:
            tax = None
        named.append(
            NamedInsured(
                name=name,
                relation=relation,
                relation_note=note,
                operations=operations,
                state=state,
                tax_id=tax,
                under=under,
            )
        )
    return named, True


def _term(submission: Submission, line: Line) -> tuple[Measure, Decimal] | None:
    """A line's main measure and its amount for the term asked for."""
    if line == "general_liability":
        classed = [e for e in submission.exposures if e.line == line and e.class_code]
        if not classed:
            return None
        measure = classed[0].measure
        total = sum((e.amount or Decimal(0)) for e in classed if e.measure == measure)
        return measure, Decimal(total)
    if line == "workers_compensation":
        rows = [e for e in submission.exposures if e.line == line and e.measure == "payroll"]
        return ("payroll", sum((e.amount or Decimal(0)) for e in rows)) if rows else None  # type: ignore[return-value]
    if line == "commercial_auto":
        power = sum(g.count for g in submission.vehicle_groups if g.unit != "trailer")
        return ("power_units", Decimal(power)) if power else None
    if line == "property":
        tiv = sum(
            (b.building_value + b.contents_value + b.business_income_value)
            for loc in submission.locations
            for b in loc.buildings
        )
        return ("insured_value", Decimal(tiv)) if tiv else None
    return None  # excess has no measure of its own


def _periods(seed: int, submission: Submission) -> list[ExposurePeriod]:
    """Three to five earlier policy years of each line's main measure, on the loss runs'
    policy periods; the latest estimated, older ones mostly audited; some years missing."""
    effective = submission.effective_date
    out = []
    for line in submission.lines:
        term = _term(submission, line)
        if term is None:
            continue
        measure, amount = term
        rng = _rng(seed, "exposure-periods", f"{submission.id}:{line}")
        money = measure in MONEY_MEASURES
        growth = rng.uniform(-0.03, 0.09) if measure != "area" else 0.0
        years = rng.randint(3, 5)
        skipped = False
        for back in range(years, 0, -1):
            if back < years and not skipped and rng.random() < 0.15:
                skipped = True
                continue  # no figure given for that year (one year at most)
            start = date(effective.year - back, effective.month, min(effective.day, 28))
            value = float(amount) / (1 + growth) ** back * rng.uniform(0.97, 1.03)
            if measure == "power_units":
                figure = Decimal(max(1, round(float(amount) * rng.uniform(0.75, 1.1))))
            elif measure == "area":
                figure = amount
            elif money:
                figure = _money(value)
            else:
                figure = Decimal(max(1, round(value)))
            kind: PeriodKind
            if back == 1:
                kind = "estimated"
            elif money:
                kind = "audited" if rng.random() < 0.85 else "estimated"
            else:
                kind = "not_stated" if rng.random() < 0.6 else "estimated"
            if rng.random() < 0.05:
                kind = "not_stated"
            out.append(
                ExposurePeriod(
                    line=line,
                    measure=measure,
                    period_start=start,
                    period_end=start.replace(year=start.year + 1),
                    amount=figure,
                    kind=kind,
                )
            )
    return out


# -- vehicles -------------------------------------------------------------------------------

# ISO 3779 with the North American check digit (position 9). Letters I, O and Q are never
# used; the model year (position 10) never uses U, Z or 0 either.
_VIN_CHARS = "ABCDEFGHJKLMNPRSTUVWXYZ0123456789"
_VIN_VALUES = {
    **{str(d): d for d in range(10)},
    **dict(zip("ABCDEFGH", range(1, 9), strict=True)),
    **dict(zip("JKLMN", range(1, 6), strict=True)),
    "P": 7,
    "R": 9,
    **dict(zip("STUVWXYZ", range(2, 10), strict=True)),
}
_VIN_WEIGHTS = (8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2)
# The model year code: 1980 is A, 2000 is Y, 2001 to 2009 are 1 to 9, and 2010 is A again.
YEAR_CODES = "ABCDEFGHJKLMNPRSTVWXY123456789"
# World manufacturer identifiers of our own invention, beginning with 0: the region tables
# give no region to a first character of 0, so these name no real manufacturer.
_WMI = {"trucks_tractors_trailers": "0SY", "trailer": "0ST", "default": "0SW"}


def year_code(year: int) -> str:
    return YEAR_CODES[(year - 1980) % 30]


def check_digit(vin: str) -> str:
    """The check digit of a 17-character identification number (its 9th character)."""
    total = sum(_VIN_VALUES[c] * w for c, w in zip(vin.upper(), _VIN_WEIGHTS, strict=True))
    remainder = total % 11
    return "X" if remainder == 10 else str(remainder)


def vin_is_valid(vin: str) -> bool:
    return (
        len(vin) == 17
        and all(c in _VIN_CHARS for c in vin)
        and vin[9] in YEAR_CODES
        and vin[8] == check_digit(vin)
    )


def make_vin(rng: random.Random, wmi: str, model_year: int) -> str:
    descriptor = "".join(rng.choice(_VIN_CHARS) for _ in range(5))
    plant = rng.choice(_VIN_CHARS)
    serial = f"{rng.randint(0, 999999):06d}"
    draft = f"{wmi}{descriptor}0{year_code(model_year)}{plant}{serial}"
    return draft[:8] + check_digit(draft) + draft[9:]


def _vehicles(submission: Submission, rng: random.Random) -> list[Vehicle]:
    """A schedule of vehicles on most commercial auto submissions, one row per vehicle of
    each group; now and then the schedule lists only some of them."""
    if "commercial_auto" not in submission.lines or not submission.vehicle_groups:
        return []
    if rng.random() >= 0.75:
        return []
    complete = rng.random() < 0.75
    newest = submission.effective_date.year
    vehicles: list[Vehicle] = []
    seen: set[str] = set()
    for group in submission.vehicle_groups:
        listed = group.count if complete else max(1, round(group.count * rng.uniform(0.4, 0.9)))
        wmi = (
            _WMI["trailer"]
            if group.unit == "trailer"
            else _WMI.get(group.vehicle_type, _WMI["default"])
        )
        for _ in range(listed):
            # Ages spread from new to about eighteen years old; never after the effective year.
            age = min(18, int(rng.expovariate(1 / 6)))
            year = newest - age
            vin = make_vin(rng, wmi, year)
            while vin in seen:
                vin = make_vin(rng, wmi, year)
            seen.add(vin)
            make, model = _make_and_model(vin, group.vehicle_type, group.unit)
            vehicles.append(
                Vehicle(
                    vin=vin,
                    model_year=year,
                    make=make,
                    model=model,
                    vehicle_type=group.vehicle_type,
                    truck_size=group.truck_size,
                    unit=group.unit,
                )
            )
    return vehicles


# Makes and models by the kind of vehicle: real makers' names (the owner, 22 November
# 2026), nothing read from or written into the invented identification number.
_MAKES: dict[str, tuple[tuple[str, str], ...]] = {
    "private_passenger": (
        ("Ford", "Explorer"), ("Toyota", "Camry"), ("Honda", "Accord"),
        ("Chevrolet", "Malibu"), ("Toyota", "RAV4"), ("Ford", "Escape"),
    ),
    "truck": (
        ("Ford", "F-750"), ("Isuzu", "NPR"), ("Freightliner", "M2 106"),
        ("International", "MV"), ("Hino", "268"),
    ),
    "tractor": (
        ("Freightliner", "Cascadia"), ("Kenworth", "T680"), ("Peterbilt", "579"),
        ("Volvo", "VNL"), ("Mack", "Anthem"),
    ),
    "trailer": (
        ("Great Dane", "Champion"), ("Utility", "4000D-X"), ("Wabash", "DuraPlate"),
        ("Hyundai Translead", "HT"),
    ),
    "public": (("Ford", "Transit"), ("Blue Bird", "Vision"), ("Toyota", "Sienna")),
    "special": (("Ford", "F-350"), ("Ram", "3500"), ("Chevrolet", "Silverado 3500HD")),
    "dealers_garages": (("Ford", "F-150"), ("Chevrolet", "Silverado 1500"), ("Toyota", "Tacoma")),
}  # fmt: skip


def _make_and_model(vin: str, vehicle_type: str, unit: str | None) -> tuple[str, str | None]:
    """A make and model for one vehicle, from a stream of its own (seeded by its number),
    so adding them moves no other generated value."""
    rng = random.Random(f"make-and-model:{vin}")
    kind = (unit or "truck") if vehicle_type == "trucks_tractors_trailers" else vehicle_type
    make, model = rng.choice(_MAKES.get(kind, _MAKES["private_passenger"]))
    return make, (model if rng.random() >= 0.08 else None)


def plant_bad_vin(submissions: list[Submission], among: range) -> list[Submission]:
    """One identification number with a wrong check digit, kept for the check to find: the
    first vehicle of the first submission among `among` that has a schedule."""
    out = list(submissions)
    for index in among:
        if index >= len(out) or not out[index].vehicles:
            continue
        vehicles = list(out[index].vehicles)
        vin = vehicles[0].vin
        wrong = "X" if vin[8] != "X" else "0"
        wrong = str((int(vin[8]) + 3) % 10) if vin[8].isdigit() else wrong
        vehicles[0] = vehicles[0].model_copy(update={"vin": vin[:8] + wrong + vin[9:]})
        out[index] = out[index].model_copy(update={"vehicles": vehicles})
        return out
    return out


# -- sanctions ------------------------------------------------------------------------------


def sanctions() -> list[SanctionsEntry]:
    """The synthetic stand-in list: invented names, countries and programme labels."""
    return [
        SanctionsEntry(
            name=name, country=country, program=program, listed_on=date.fromisoformat(day)
        )
        for name, country, program, day in vocab.SANCTIONS
    ]


def plant_near_match(submissions: list[Submission], among: range) -> list[Submission]:
    """One named insured whose name is close to an entry on the stand-in list, on the first
    submission among `among` with a schedule of named insureds and no other plant."""
    _, near = vocab.SANCTIONS_NEAR_MATCH
    out = list(submissions)
    partners = {s.planted_with for s in submissions if s.planted_with}
    for index in among:
        if index >= len(out):
            return out
        s = out[index]
        if not s.named_insured_schedule or s.planted or s.id in partners:
            continue
        named = list(s.named_insureds)
        named[-1] = named[-1].model_copy(
            update={
                "name": near,
                "relation": "affiliate",
                "relation_note": None,
                "operations": "Ships the group's imported stock",
                "under": named[0].name,
            }
        )
        out[index] = s.model_copy(
            update={"named_insureds": named, "planted": "sanctions_near_match"}
        )
        return out
    return out


# -- tables of the world --------------------------------------------------------------------


def class_rows() -> list[ClassRow]:
    """Our own general liability and workers compensation class tables (exposure research
    section 5): never a bureau's code or wording."""
    rows = []
    seen: set[str] = set()
    for sub in vocab.SUB_INDUSTRIES:
        for c in sub.profile.gl_classes:
            if c.code in seen:
                continue
            seen.add(c.code)
            rows.append(
                ClassRow(
                    line="general_liability",
                    code=c.code,
                    description=c.description,
                    measure=c.basis,
                    group=vocab.GL_GROUPS[sub.segment],
                )
            )
    rows.sort(key=lambda r: r.code)
    rows += [
        ClassRow(
            line="workers_compensation",
            code=c.code,
            description=c.description,
            measure="payroll",
            group=c.group,
            hazard_group=c.hazard_group,
        )
        for c in vocab.WC_CLASSES
    ]
    return rows


# Age-to-ultimate development factors at 12 to 120 months, by line: invented, plausible
# shapes (short for property, long for excess). Synthetic, never a premium.
_DEVELOPMENT: dict[Line, str] = {
    "general_liability": "3.150 1.920 1.460 1.240 1.130 1.075 1.045 1.025 1.010 1.000",
    "commercial_auto": "1.880 1.330 1.150 1.070 1.035 1.015 1.007 1.003 1.001 1.000",
    "workers_compensation": "2.600 1.580 1.270 1.150 1.090 1.060 1.040 1.025 1.012 1.000",
    "excess": "6.200 3.050 2.050 1.620 1.380 1.240 1.150 1.090 1.050 1.020",
    "property": "1.090 1.020 1.005 1.000 1.000 1.000 1.000 1.000 1.000 1.000",
}
_LOSS_TREND: dict[Line, str] = {
    "general_liability": "0.060",
    "commercial_auto": "0.085",
    "workers_compensation": "0.035",
    "excess": "0.095",
    "property": "0.070",
}
_EXPOSURE_TREND: tuple[tuple[Line, Measure, str], ...] = (
    ("general_liability", "sales", "0.035"),
    ("general_liability", "payroll", "0.040"),
    ("general_liability", "subcontracted_cost", "0.035"),
    ("general_liability", "operating_expenditures", "0.030"),
    ("commercial_auto", "cost_of_hire", "0.030"),
    ("workers_compensation", "payroll", "0.040"),
    ("property", "insured_value", "0.060"),
)


def factor_rows() -> list[FactorRow]:
    """The synthetic factor table (depth contract DP13): development by line and maturity,
    a loss trend by line, an exposure trend by line and money measure."""
    rows = [
        FactorRow(line=line, kind="development", maturity_months=12 * (n + 1), factor=Decimal(f))
        for line in LINE_ORDER
        for n, f in enumerate(_DEVELOPMENT[line].split())
    ]
    rows += [
        FactorRow(line=line, kind="loss_trend", annual_rate=Decimal(_LOSS_TREND[line]))
        for line in LINE_ORDER
    ]
    rows += [
        FactorRow(line=line, kind="exposure_trend", measure=measure, annual_rate=Decimal(rate))
        for line, measure, rate in _EXPOSURE_TREND
    ]
    return rows


# -- the closed history ---------------------------------------------------------------------


def _clock(rng: random.Random, day: date) -> datetime:
    """A time in working hours (UTC, as every time the generator writes)."""
    return datetime.combine(day, time(rng.randint(13, 21), rng.randint(0, 59)), tzinfo=UTC)


def history_times(seed: int, history: list[ClosedSubmission]) -> list[ClosedSubmission]:
    """The time of day each closed submission was received and quoted."""
    out = []
    for h in history:
        rng = _rng(seed, "history-times", h.id)
        received = _clock(rng, h.received_on)
        quoted = _clock(rng, h.quoted_on) if h.quoted_on is not None else None
        out.append(h.model_copy(update={"received_at": received, "quoted_at": quoted}))
    return out


def outcome_import(
    seed: int, history: list[ClosedSubmission], insureds: list[Insured]
) -> list[OutcomeRow]:
    """The closed history's outcomes as an outcome import in the workbench's own layout
    (depth contract DP8): for each quoted submission, the quote and how it ended. A premium
    on the quote and on a bound ending, exactly as the synthetic system reports it; a
    premium for each line on some. Synthetic: the figures stand for an outside system's
    report and are never worked out by the workbench."""
    names = {i.id: i for i in insureds}
    rows: list[OutcomeRow] = []
    for h in history:
        if h.quoted_on is None:
            continue  # declined, or withdrawn before a quote: no outcome
        rng = _rng(seed, "outcome", h.id)
        insured = names[h.insured_id]
        by_line = _line_premiums(rng, h, insured)
        total = sum(by_line.values(), Decimal(0))
        split = rng.random() < 0.6
        rows.append(
            OutcomeRow(
                reference=h.reference,
                insured_name=insured.legal_name,
                effective_date=h.effective_date,
                kind="quoted",
                occurred_on=h.quoted_on,
                occurred_at=h.quoted_at.time() if h.quoted_at is not None else None,
                premium=total,
                line_premiums=dict(by_line) if split else {},
            )
        )
        bound = h.ending == "bound"
        at = _clock(rng, h.ended_on).time() if rng.random() < 0.6 else None
        rows.append(
            OutcomeRow(
                reference=h.reference,
                insured_name=insured.legal_name,
                effective_date=h.effective_date,
                kind=h.ending,
                occurred_on=h.ended_on,
                occurred_at=at,
                premium=total if bound else None,
                line_premiums=dict(by_line) if bound and split else {},
            )
        )
    return rows


def _line_premiums(rng: random.Random, h: ClosedSubmission, insured: Insured) -> dict[str, Decimal]:
    """Invented figures standing for what the system of record reported, by line."""
    revenue, payroll = float(insured.annual_revenue), float(insured.annual_payroll)
    tiv = float(
        sum(
            b.building_value + b.contents_value + b.business_income_value
            for loc in h.locations
            for b in loc.buildings
        )
    )
    vehicles = sum(g.count for g in h.vehicle_groups)
    excess = h.requested_coverage.excess
    figures: dict[Line, float] = {
        "general_liability": revenue * rng.uniform(0.002, 0.006),
        "commercial_auto": max(vehicles, 1) * rng.uniform(1_800, 4_200),
        "workers_compensation": payroll * rng.uniform(0.008, 0.03),
        "excess": float(excess.limit if excess else 1_000_000) / 1e6 * rng.uniform(1_200, 4_500),
        "property": (tiv or revenue) * rng.uniform(0.0015, 0.005),
    }
    return {line: Decimal(round(figures[line])) for line in h.lines}
