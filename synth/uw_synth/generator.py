"""Generate a deterministic synthetic book of submissions.

`generate(seed, as_of, count)` always returns the same dataset for the same
arguments. Nothing reads the clock or the global random state.
"""

from __future__ import annotations

import math
import random
import re
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid5

from uw_synth import depth, vocab
from uw_synth.models import (
    LINE_ORDER,
    Address,
    AutoCoverage,
    Broker,
    BrokerOfRecordLetter,
    Building,
    ClosedSubmission,
    Dataset,
    Email,
    Ending,
    ExcessCoverage,
    Exposure,
    Insured,
    LiabilityCoverage,
    Line,
    Location,
    Loss,
    LossPeriod,
    LossStatus,
    Producer,
    PropertyCoverage,
    RequestedCoverage,
    Submission,
    VehicleGroup,
    WorkersCompensationCoverage,
    anniversary,
)
from uw_synth.vocab import IndustryProfile, SubIndustry

# 0.3.0: the owner's 15 sub-industries and SIC codes, five lines with their triage fields,
# vehicles, covered policy periods, planted clearance cases and a closed history.
# 0.4.0: the closed history also carries each line's governing state and limits, premises
# (with values on property) and vehicles, for the portfolio. The open book is unchanged.
# 0.5.0: loss runs give their policy periods by line in both PDF layouts (the one-block-
# per-claim layout gained "Policies covered"), and two in three loss runs are PDFs.
# 0.6.0: one claim in the seeded book carries planted text for the playbook's Habitational
# general liability "look for" (the first of the 0.6.0 changes of the depth contract's
# section 8). Then the rest, with the contract's Part 3 (`uw_synth.depth`): offices under
# every broker and two wholesalers, with the planted wholesale cases (a second wholesaler
# for the same retailer, a wholesaler for a different retailer) added after the book;
# exposures for every line (`exposures` replaces `liability_exposures`) and three to five
# earlier years of each line's main measure; vehicle groups' unit, use, garaging state and
# value, and a schedule of vehicles with one planted bad check digit; underlying policies
# and the attachment point on every excess; named insureds, with a schedule on a third of
# submissions and one planted near match to the sanctions stand-in list; valuation dates on
# loss periods; roof years; our class tables, the synthetic factor table, the outcome
# import of the closed history and times of day on it. Every addition is drawn from a
# generator of its own, so the book and the history of 0.5.0 are unchanged.
# 0.6.1 (contract amendment, 21 November 2026): the cases the clearance depth lane shows
# (whole-path 10.3, B1 and B2), added after the wholesale cases: a submission received more
# than 90 days before its effective date; one received 70 days ago with no reply since; and
# another broker's submission against each planted renewal, with a broker of record letter
# received 12 days ago on the first and yesterday on the second. A third letter, received a
# day after the competing broker's submission, goes on it. Drawn from generators of their
# own, so 0.6.0's book is unchanged.
# 0.6.2 (depth contract 14): a make and model on every listed vehicle, from a stream seeded
# by its number, so nothing else moves. (0.6.1 is the clearance plants of #81.)
# 0.7.0 (depth contract 20, T7): an expiring premium by line, invented, in the broker's
# email: every line of a renewal, every line of about a third of new business, all lines
# but one of about one in six, and none for the rest, so the plain average is exercised.
# Drawn from a stream of its own, seeded by the submission, so nothing else moves.
GENERATOR_VERSION = "0.7.0"
_NAMESPACE = UUID("6f0c8a52-3d1e-4c7b-9a40-5b1d2e7f9c11")
INBOX = "submissions@workbench.example"

# Which lines a submission asks for, and how often.
LINE_MIXES: list[tuple[list[Line], int]] = [
    (["general_liability"], 3),
    (["general_liability", "excess"], 3),
    (["general_liability", "property"], 3),
    (["property"], 2),
    (["general_liability", "commercial_auto"], 2),
    (["general_liability", "commercial_auto", "workers_compensation"], 2),
    (["workers_compensation"], 1),
    (["commercial_auto"], 1),
    (["general_liability", "workers_compensation", "excess"], 1),
    (["general_liability", "excess", "property"], 2),
]
LINE_WORDS: dict[Line, str] = {
    "general_liability": "general liability",
    "commercial_auto": "commercial auto",
    "workers_compensation": "workers compensation",
    "excess": "excess",
    "property": "property",
}
# Brokers send business unevenly: the first few send most of it (contract section 8).
BROKER_WEIGHTS = [30, 22, 15, 10, 8, 7, 5, 3]
HISTORY_COUNT = 600
QUOTES_IN_24_MONTHS = [24, 18, 13, 8, 6, 5, 3, 2]


def _money(value: float, nearest: int = 1000) -> Decimal:
    return Decimal(round(value / nearest) * nearest)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.lower())


class _Generator:
    def __init__(self, seed: int, as_of: date) -> None:
        self.seed = seed
        self.as_of = as_of
        self.rng = random.Random(seed)
        self._used_names: set[str] = set()

    def uid(self, kind: str, index: int) -> UUID:
        return uuid5(_NAMESPACE, f"{self.seed}:{kind}:{index}")

    # -- people and places -------------------------------------------------

    def person(self) -> str:
        return f"{self.rng.choice(vocab.FIRST_NAMES)} {self.rng.choice(vocab.LAST_NAMES)}"

    def phone(self) -> str:
        # 555-01xx numbers are reserved for fiction.
        return f"({self.rng.randint(201, 989)}) 555-01{self.rng.randint(0, 99):02d}"

    def address(self, city: tuple[str, str, str, str, float, float, int]) -> Address:
        street = (
            f"{self.rng.randint(100, 9800)} {self.rng.choice(vocab.STREET_NAMES)} "
            f"{self.rng.choice(vocab.STREET_TYPES)}"
        )
        return Address(
            street=street, city=city[0], state=city[1], postal_code=city[3], county=city[2]
        )

    def unique_name(self, stems: list[str], tails: tuple[str, ...] | list[str]) -> str:
        for _ in range(200):
            name = f"{self.rng.choice(stems)} {self.rng.choice(list(tails))}"
            if name not in self._used_names:
                self._used_names.add(name)
                return name
        raise RuntimeError("ran out of unique names; add more vocabulary")

    # -- brokers -----------------------------------------------------------

    def brokers(self, count: int) -> list[Broker]:
        brokers = []
        for i in range(count):
            name = self.unique_name(vocab.BROKER_STEMS, vocab.BROKER_SUFFIXES)
            domain = f"{_slug(name.split(' ')[0])}-brokers.example"
            producers = []
            for j in range(self.rng.randint(2, 4)):
                person = self.person()
                first, last = person.lower().split(" ")
                producers.append(
                    Producer(
                        id=self.uid("producer", i * 10 + j),
                        name=person,
                        email=f"{first}.{last}@{domain}",
                        phone=self.phone(),
                    )
                )
            brokers.append(
                Broker(
                    id=self.uid("broker", i),
                    name=name,
                    # Most brokers are appointed; a couple are not, for the M2 clearance check.
                    appointed=i % 5 != 4,
                    address=self.address(self.rng.choice(vocab.CITIES)),
                    email_domain=domain,
                    producers=producers,
                )
            )
        return brokers

    # -- one submission ----------------------------------------------------

    def building(
        self, profile: IndustryProfile, number: int, protection_class: int, revenue_share: float
    ) -> tuple[Building, float]:
        rng = self.rng
        sqft = int(round(rng.uniform(*profile.sqft) / 100) * 100)
        construction = rng.choices(
            profile.constructions, weights=[4, 2, 1, 1][: len(profile.constructions)]
        )[0]
        stories = (
            1
            if sqft < 20_000 or profile.key in {"warehouse", "self_storage"}
            else rng.randint(1, 4)
        )
        building_value = sqft * rng.uniform(*profile.building_cost_per_sqft)
        contents = building_value * rng.uniform(*profile.contents_ratio)
        revenue = sqft * rng.uniform(*profile.revenue_per_sqft) * revenue_share
        business_income = revenue * rng.uniform(0.2, 0.45)
        building = Building(
            number=number,
            description="Main building" if number == 1 else f"Building {number}",
            construction_type=construction,
            occupancy=rng.choice(profile.occupancies),
            year_built=rng.randint(1948, self.as_of.year - 2),
            stories=stories,
            square_feet=sqft,
            protection_class=protection_class,
            sprinklered=rng.random() < profile.sprinkler_chance,
            building_value=_money(building_value),
            contents_value=_money(contents),
            business_income_value=_money(business_income),
        )
        return building, revenue

    def locations(self, profile: IndustryProfile, home: int) -> tuple[list[Location], float]:
        rng = self.rng
        count = min(profile.max_locations, 1 + int(rng.expovariate(0.8)))
        locations: list[Location] = []
        total_revenue = 0.0
        for n in range(1, count + 1):
            # Extra locations are usually in the home city, sometimes elsewhere.
            city = vocab.CITIES[home] if n == 1 or rng.random() < 0.7 else rng.choice(vocab.CITIES)
            protection = city[6] if rng.random() < 0.85 else rng.choice([5, 6, 8, 9, 10])
            buildings = []
            for b in range(1, (2 if rng.random() < 0.15 else 1) + 1):
                building, revenue = self.building(profile, b, protection, 1.0 if b == 1 else 0.3)
                buildings.append(building)
                total_revenue += revenue
            locations.append(
                Location(
                    number=n,
                    address=self.address(city),
                    latitude=round(city[4] + rng.uniform(-0.06, 0.06), 5),
                    longitude=round(city[5] + rng.uniform(-0.06, 0.06), 5),
                    buildings=buildings,
                )
            )
        return locations, total_revenue

    def exposures(
        self, profile: IndustryProfile, revenue: float, payroll: float, sqft: int
    ) -> list[Exposure]:
        """The general liability classes, each on its one measure. The other lines' rows
        come from `uw_synth.depth`."""
        classes = profile.gl_classes
        shares = [1.0] if len(classes) == 1 else [0.75, 0.25]
        exposures = []
        for gl_class, share in zip(classes, shares, strict=False):
            amount = {
                "sales": _money(revenue * share),
                "payroll": _money(payroll * share),
                "area": Decimal(sqft),
            }[gl_class.basis]
            exposures.append(
                Exposure(
                    line="general_liability",
                    class_code=gl_class.code,
                    class_description=gl_class.description,
                    measure=gl_class.basis,
                    amount=amount,
                )
            )
        return exposures

    def loss_periods(self, lines: list[Line], effective: date, carrier: str) -> list[LossPeriod]:
        """The five policy years before `effective` the prior carrier's loss runs cover, per
        line. Now and then one year of one line is missing: no loss run came for it."""
        rng = self.rng
        periods = []
        for line in lines:
            for back in range(5, 0, -1):
                start = date(effective.year - back, effective.month, min(effective.day, 28))
                periods.append(
                    LossPeriod(
                        line=line,
                        period_start=start,
                        period_end=start.replace(year=start.year + 1),
                        carrier=carrier,
                    )
                )
        if rng.random() < 0.12:
            periods.pop(rng.randrange(len(periods)))
        return periods

    def losses(
        self,
        profile: IndustryProfile,
        periods: list[LossPeriod],
        tiv: float,
        carrier: str,
    ) -> list[Loss]:
        rng = self.rng
        losses: list[Loss] = []
        # A fifth of accounts run noticeably worse than their class.
        tendency = 2.5 if rng.random() < 0.2 else rng.uniform(0.3, 1.2)
        # Claims are reported against the primary lines; excess claims come from them.
        claim_lines = sorted({p.line for p in periods if p.line != "excess"}, key=LINE_ORDER.index)
        if not claim_lines:
            return losses
        covered = {(p.line, p.period_start) for p in periods}
        starts = sorted({p.period_start for p in periods})
        for year_start in starts:
            policy_year = year_start.year
            expected = profile.claim_frequency * tendency
            count = min(6, sum(1 for _ in range(12) if rng.random() < expected / 12))
            for _ in range(count):
                line: Line = rng.choice(claim_lines)
                if (line, year_start) not in covered:
                    continue  # no loss run for that year: its claims are not known
                descriptions = {
                    "property": profile.property_claims,
                    "general_liability": profile.liability_claims,
                    "commercial_auto": vocab.AUTO_CLAIMS,
                    "workers_compensation": vocab.WORKERS_COMPENSATION_CLAIMS,
                }[line]
                loss_date = year_start + timedelta(days=rng.randint(0, 364))
                if loss_date >= self.as_of:
                    continue
                if line == "property":
                    incurred = min(tiv * 0.6, math.exp(rng.gauss(9.6, 1.3))) if tiv else 5000.0
                elif line == "workers_compensation":
                    incurred = math.exp(rng.gauss(8.8, 1.2))
                else:
                    incurred = math.exp(rng.gauss(9.2, 1.5))
                still_open = (self.as_of - loss_date).days < 540 and rng.random() < 0.6
                if still_open:
                    paid = incurred * rng.uniform(0.0, 0.5)
                    reserved = incurred - paid
                else:
                    paid, reserved = incurred, 0.0
                prefix = f"{_slug(carrier)[:3].upper()}-{policy_year % 100:02d}"
                claim_number = f"{prefix}-{rng.randint(10000, 99999)}"
                extra = random.Random(f"{self.seed}:claim:{claim_number}")
                reported = min(
                    loss_date + timedelta(days=int(extra.expovariate(1 / 12))),
                    self.as_of - timedelta(days=1),
                )
                status: LossStatus = "open" if still_open else "closed"
                if status == "closed" and extra.random() < 0.08:
                    status = "reopened"
                    reserved = max(incurred * extra.uniform(0.1, 0.4), 100.0)
                losses.append(
                    Loss(
                        line=line,
                        policy_year=policy_year,
                        carrier=carrier,
                        claim_number=claim_number,
                        policy_period_start=year_start,
                        policy_period_end=year_start.replace(year=policy_year + 1),
                        date_of_loss=loss_date,
                        date_reported=reported,
                        description=rng.choice(descriptions),
                        paid=_money(paid, 100),
                        reserved=_money(reserved, 100),
                        status=status,
                    )
                )
        return losses

    def vehicles(self, sub: SubIndustry) -> list[VehicleGroup]:
        rng = self.rng
        groups: dict[tuple[str, str | None, str], int] = {}
        for _ in range(rng.randint(1, 3)):
            kind = rng.choice(sub.vehicles)
            size = (
                rng.choice(["light", "medium", "heavy", "extra_heavy"])
                if kind == "trucks_tractors_trailers"
                else None
            )
            radius = rng.choices(["local", "intermediate", "long_distance"], weights=[6, 3, 1])[0]
            key = (kind, size, radius)
            groups[key] = groups.get(key, 0) + rng.randint(1, 12)
        return [
            VehicleGroup(vehicle_type=k, truck_size=s, radius=r, count=n)
            for (k, s, r), n in groups.items()
        ]

    def sic(self, sub: SubIndustry, index: int) -> str | None:
        """The insured's SIC code. Two insureds of the open book need information: one
        gave no code, one gave a code the appetite guide does not map."""
        if index == _NO_SIC:
            return None
        if index == _UNMAPPED_SIC:
            return vocab.UNMAPPED_SIC
        return self.rng.choice(sub.sic_codes)

    def state_for(self, home_state: str) -> str:
        if self.rng.random() < 0.9:
            return home_state
        return self.rng.choice(vocab.CITIES)[1]

    def coverage(self, lines: list[Line], home_state: str) -> RequestedCoverage:
        rng = self.rng
        occurrence = Decimal(rng.choice([1_000_000, 1_000_000, 2_000_000]))
        return RequestedCoverage(
            general_liability=LiabilityCoverage(
                governing_state=self.state_for(home_state),
                each_occurrence=occurrence,
                general_aggregate=occurrence * 2,
                products_aggregate=occurrence * 2,
                deductible=Decimal(rng.choice([0, 0, 1_000, 2_500])),
            )
            if "general_liability" in lines
            else None,
            commercial_auto=AutoCoverage(
                governing_state=self.state_for(home_state),
                liability_limit=Decimal(rng.choice([1_000_000, 1_000_000, 2_000_000])),
            )
            if "commercial_auto" in lines
            else None,
            workers_compensation=WorkersCompensationCoverage(
                governing_state=self.state_for(home_state),
                employers_liability_limit=Decimal(rng.choice([500_000, 1_000_000, 1_000_000])),
            )
            if "workers_compensation" in lines
            else None,
            excess=ExcessCoverage(
                governing_state=self.state_for(home_state),
                limit=Decimal(
                    rng.choice(
                        [
                            1_000_000,
                            2_000_000,
                            5_000_000,
                            5_000_000,
                            10_000_000,
                            15_000_000,
                            25_000_000,
                        ]
                    )
                ),
            )
            if "excess" in lines
            else None,
            property=PropertyCoverage(
                governing_state=self.state_for(home_state),
                deductible=Decimal(rng.choice([2_500, 5_000, 10_000, 25_000])),
                valuation="replacement_cost" if rng.random() < 0.85 else "actual_cash_value",
            )
            if "property" in lines
            else None,
        )

    def email(
        self,
        index: int,
        insured: Insured,
        producer: Producer,
        broker: Broker,
        lines: list[Line],
        effective: date,
        locations: list[Location],
        received_at: datetime,
        excess_limit: Decimal | None,
    ) -> Email:
        words = [LINE_WORDS[x] for x in lines]
        line_text = words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]
        tiv = sum(
            b.building_value + b.contents_value + b.business_income_value
            for loc in locations
            for b in loc.buildings
        )
        first = producer.name.split(" ")[0]
        schedule = f"The account has {len(locations)} location{'s' if len(locations) != 1 else ''}"
        schedule += f" with total insured values of ${tiv:,.0f}. " if "property" in lines else ". "
        if excess_limit is not None:
            schedule += f"They would like an excess limit of ${excess_limit:,.0f}. "
        attached = (
            "The application, statement of values and five years of loss runs are attached."
            if "property" in lines
            else "The application and five years of loss runs are attached."
        )
        body = (
            f"Hello,\n\n"
            f"Please find attached a new business submission for {insured.legal_name}, "
            f"a {insured.industry_description.lower()} account based in "
            f"{insured.mailing_address.city}, {insured.mailing_address.state}. "
            f"We are looking for {line_text} terms effective {effective:%B %-d, %Y}.\n\n"
            f"{schedule}"
            f"{attached}\n\n"
            f"Let me know if you need anything else to get this in front of an underwriter.\n\n"
            f"Thanks,\n{first}\n\n{producer.name}\n{broker.name}\n{producer.phone}"
        )
        return Email(
            message_id=f"<{self.uid('email', index).hex}@{broker.email_domain}>",
            sender=producer.email,
            recipient=INBOX,
            subject=(
                f"New submission: {insured.legal_name} - {line_text}, eff. {effective:%m/%d/%Y}"
            ),
            body=body,
            received_at=received_at,
        )

    def submission(
        self,
        index: int,
        brokers: list[Broker],
        *,
        insured: Insured | None = None,
        sub: SubIndustry | None = None,
        broker: Broker | None = None,
        effective: date | None = None,
        lines: list[Line] | None = None,
    ) -> tuple[Insured, Submission]:
        """One open submission. Given an insured (and its sub-industry), it is another
        submission for that insured: a renewal, a duplicate or a competing broker's."""
        rng = self.rng
        sub = sub or rng.choice(vocab.SUB_INDUSTRIES)
        profile = sub.profile
        home = rng.randrange(len(vocab.CITIES))
        drawn = rng.choices([m for m, _ in LINE_MIXES], [w for _, w in LINE_MIXES])[0]
        lines = sorted(lines or drawn, key=LINE_ORDER.index)

        # Received between yesterday and two weeks ago, for cover starting in 3 to 10 weeks.
        received_day = self.as_of - timedelta(days=rng.randint(1, 14))
        received_at = datetime.combine(
            received_day, time(rng.randint(7, 17), rng.randint(0, 59)), tzinfo=UTC
        )
        if effective is None:
            effective = self.as_of + timedelta(days=rng.randint(21, 70))
            effective = effective.replace(day=1 if rng.random() < 0.6 else min(effective.day, 28))

        locations, revenue = self.locations(profile, home)
        if insured is not None:
            # The same insured: its address leads the schedule.
            first = locations[0]
            locations[0] = first.model_copy(update={"address": insured.mailing_address})
        payroll = revenue * rng.uniform(*profile.payroll_ratio)
        sqft = sum(b.square_feet for loc in locations for b in loc.buildings)
        tiv = float(
            sum(
                b.building_value + b.contents_value + b.business_income_value
                for loc in locations
                for b in loc.buildings
            )
        )
        if insured is None:
            legal_name = (
                f"{self.unique_name(vocab.NAME_STEMS, profile.name_words)} "
                f"{rng.choice(vocab.ENTITY_SUFFIXES)}"
            )
            insured = Insured(
                id=self.uid("insured", index),
                legal_name=legal_name,
                dba=None
                if rng.random() < 0.8
                else legal_name.rsplit(" ", 1)[0].split(" ")[0] + "'s",
                # The 00 prefix is never issued by the IRS, so these cannot be real EINs.
                tax_id=f"00-{rng.randint(1000000, 9999999)}",
                industry_code=profile.naics,
                industry_description=profile.naics_description,
                sic_code=self.sic(sub, index),
                year_established=rng.randint(1962, self.as_of.year - 2),
                mailing_address=locations[0].address,
                annual_revenue=_money(revenue),
                annual_payroll=_money(payroll),
                employees=max(2, int(payroll / rng.uniform(38_000, 62_000))),
            )

        broker = broker or rng.choice(brokers)
        producer = rng.choice(broker.producers)
        carrier = rng.choice(vocab.PRIOR_CARRIERS)
        coverage = self.coverage(lines, insured.mailing_address.state)
        periods = self.loss_periods(lines, effective, carrier)
        has_property = "property" in lines

        submission = Submission(
            id=self.uid("submission", index),
            reference=f"SUB-{self.as_of.year}-{index + 1:05d}",
            insured_id=insured.id,
            broker_id=broker.id,
            producer_id=producer.id,
            lines=lines,
            effective_date=effective,
            expiration_date=anniversary(effective),
            prior_carrier=carrier,
            email=self.email(
                index,
                insured,
                producer,
                broker,
                lines,
                effective,
                locations,
                received_at,
                coverage.excess.limit if coverage.excess else None,
            ),
            requested_coverage=coverage,
            # Premises are kept for every submission: the insured's places of business.
            # Only a property submission schedules their values.
            locations=locations
            if has_property
            else [loc.model_copy(update={"buildings": []}) for loc in locations[:1]],
            exposures=self.exposures(profile, revenue, payroll, sqft)
            if "general_liability" in lines
            else [],
            losses=self.losses(profile, periods, tiv if has_property else 0.0, carrier),
            vehicle_groups=self.vehicles(sub) if "commercial_auto" in lines else [],
            loss_periods=periods,
        )
        return insured, submission

    # -- the closed history ---------------------------------------------------

    def history(self, brokers: list[Broker]) -> tuple[list[Insured], list[ClosedSubmission]]:
        """About 600 closed submissions over the 36 months before `as_of`, from 8 brokers of
        uneven size: about 1 in 5 quoted, about 2 in 5 quotes bound. Synthetic, standing in
        for the outcome import. Drawn from a generator of its own, so the open book's
        sequence does not depend on it."""
        rng = random.Random(f"{self.seed}:history")
        insureds: list[Insured] = []
        closed: list[ClosedSubmission] = []
        # Quotes in the last 24 months per broker, largest first: three pass ten, so three
        # brokers have enough history for a hit ratio and the rest do not (contract 8).
        quota = dict(zip((b.id for b in brokers), QUOTES_IN_24_MONTHS, strict=False))
        for i in range(HISTORY_COUNT):
            broker = rng.choices(brokers, weights=BROKER_WEIGHTS[: len(brokers)])[0]
            sub = rng.choice(vocab.SUB_INDUSTRIES)
            city = rng.choice(vocab.CITIES)
            revenue = rng.uniform(1_000_000, 30_000_000)
            payroll = revenue * rng.uniform(*sub.profile.payroll_ratio)
            # A name no other insured has, in the history or the open book, so clearance
            # finds only the repeats planted on purpose.
            for _ in range(500):
                base = f"{rng.choice(vocab.NAME_STEMS)} {rng.choice(sub.profile.name_words)}"
                if base not in self._used_names:
                    break
            else:
                raise RuntimeError("ran out of unique names; add more vocabulary")
            self._used_names.add(base)
            insured = Insured(
                id=self.uid("history-insured", i),
                legal_name=f"{base} {rng.choice(vocab.ENTITY_SUFFIXES)}",
                dba=None,
                tax_id=f"00-{rng.randint(1000000, 9999999)}",
                industry_code=sub.profile.naics,
                industry_description=sub.profile.naics_description,
                sic_code=rng.choice(sub.sic_codes),
                year_established=rng.randint(1962, self.as_of.year - 4),
                mailing_address=Address(
                    street=f"{rng.randint(100, 9800)} {rng.choice(vocab.STREET_NAMES)} "
                    f"{rng.choice(vocab.STREET_TYPES)}",
                    city=city[0],
                    state=city[1],
                    postal_code=city[3],
                    county=city[2],
                ),
                annual_revenue=_money(revenue),
                annual_payroll=_money(payroll),
                employees=max(2, int(payroll / rng.uniform(38_000, 62_000))),
            )
            insureds.append(insured)
            received = self.as_of - timedelta(days=rng.randint(45, 36 * 30))
            effective = received + timedelta(days=rng.randint(30, 75))
            lines = sorted(rng.choices([m for m, _ in LINE_MIXES], [w for _, w in LINE_MIXES])[0],
                           key=LINE_ORDER.index)  # fmt: skip
            quoted_on: date | None = None
            ending: Ending
            # Within the last 24 months, quotes follow the broker's quota (below); before
            # then, about 1 in 5 is quoted.
            if received >= self.as_of - timedelta(days=730):
                quoted_wanted = quota.get(broker.id, 0) > 0
                if quoted_wanted:
                    quota[broker.id] -= 1
            else:
                quoted_wanted = rng.random() < 0.2
            if quoted_wanted:
                quoted_on = received + timedelta(days=rng.randint(10, 40))
                roll = rng.random()
                ending = "bound" if roll < 0.4 else "lost" if roll < 0.9 else "withdrawn"
                ended_on = quoted_on + timedelta(days=rng.randint(5, 40))
            else:
                ending = "declined" if rng.random() < 0.85 else "withdrawn"
                ended_on = received + timedelta(days=rng.randint(3, 30))
            ended_on = min(ended_on, self.as_of - timedelta(days=1))
            if quoted_on is not None:
                quoted_on = min(quoted_on, ended_on)
            coverage, locations, vehicles = self.history_details(
                i, insured, sub, vocab.CITIES.index(city), lines
            )
            closed.append(
                ClosedSubmission(
                    id=self.uid("history", i),
                    reference=f"HIS-{received.year}-{i + 1:05d}",
                    insured_id=insured.id,
                    broker_id=broker.id,
                    producer_id=rng.choice(broker.producers).id,
                    lines=lines,
                    received_on=received,
                    effective_date=effective,
                    quoted_on=quoted_on,
                    ending=ending,
                    ended_on=ended_on,
                    requested_coverage=coverage,
                    locations=locations,
                    vehicle_groups=vehicles,
                )
            )
        return insureds, closed

    def history_details(
        self, index: int, insured: Insured, sub: SubIndustry, home: int, lines: list[Line]
    ) -> tuple[RequestedCoverage, list[Location], list[VehicleGroup]]:
        """A closed submission's governing states and limits, premises and vehicles, made
        the way the open book's are. Each is drawn from a generator of its own, so neither
        the history's sequence nor the open book's depends on them."""
        kept = self.rng
        self.rng = random.Random(f"{self.seed}:history-details:{index}")
        try:
            coverage = self.coverage(lines, insured.mailing_address.state)
            locations, _ = self.locations(sub.profile, home)
            first = locations[0]
            locations[0] = first.model_copy(update={"address": insured.mailing_address})
            if "property" not in lines:
                locations = [loc.model_copy(update={"buildings": []}) for loc in locations[:1]]
            vehicles = self.vehicles(sub) if "commercial_auto" in lines else []
        finally:
            self.rng = kept
        return coverage, locations, vehicles

    def renewable(self, closed: list[ClosedSubmission]) -> list[ClosedSubmission]:
        """Two bound history submissions whose cover ends 4 and 7 weeks from now, made from
        the two oldest declined ones (outside the 24-month window, so the brokers' quote
        counts are unchanged), so every dataset has renewals to find."""
        window = self.as_of - timedelta(days=730)
        declined = sorted(
            (i for i, h in enumerate(closed) if h.ending == "declined" and h.received_on < window),
            key=lambda i: closed[i].received_on,
        )
        made = []
        for weeks, index in zip((4, 7), declined, strict=False):
            renews_on = self.as_of + timedelta(weeks=weeks)
            effective = anniversary(renews_on, -1)
            received = effective - timedelta(days=50)
            quoted = received + timedelta(days=15)
            closed[index] = closed[index].model_copy(
                update={
                    "received_on": received,
                    "effective_date": effective,
                    "quoted_on": quoted,
                    "ending": "bound",
                    "ended_on": quoted + timedelta(days=10),
                }
            )
            made.append(closed[index])
        return made


# Where the clearance cases are planted in the open book: the submission at the first
# index repeats the insured of the submission at the second (contract).
_DUPLICATE = (9, 2)  # same broker
_COMPETING = (13, 6)  # another broker
_RENEWALS = (4, 17)  # renewals of bound history submissions
_NO_SIC = 7  # an insured that gave no SIC code
_UNMAPPED_SIC = 12  # one that gave a code the appetite guide does not map

# The planted claim (0.6.0): text that the playbook's Habitational general liability "look
# for" (an earlier violent incident, or security equipment reported broken) should find. It
# goes on the first general liability claim of the first Habitational submission asking for
# general liability among these: past the 24 the accuracy evaluation renders
# (evals/uw_evals/dataset.py), so no recorded model response changes, and within the seeded
# book of 50.
_PLANTED_CLAIM_AMONG = range(24, 50)
_PLANTED_CLAIM_INDUSTRY = "habitational"
_PLANTED_CLAIM_PASSAGE = "Synthetic Playbook!D21"
_PLANTED_CLAIM_TEXT = "Visitor assaulted in parking lot; gate broken"


def _plant_claim(submissions: list[Submission], industry_of: dict[UUID, str]) -> None:
    """Rewrite one claim's description in place; nothing is drawn, so the rest of the
    book is unchanged."""
    for index in _PLANTED_CLAIM_AMONG:
        if index >= len(submissions):
            return
        submission = submissions[index]
        if industry_of[submission.insured_id] != _PLANTED_CLAIM_INDUSTRY:
            continue
        if "general_liability" not in submission.lines:
            continue
        losses = list(submission.losses)
        claim = next((n for n, loss in enumerate(losses) if loss.line == "general_liability"), None)
        if claim is None:
            continue
        losses[claim] = losses[claim].model_copy(update={"description": _PLANTED_CLAIM_TEXT})
        submissions[index] = submission.model_copy(
            update={
                "losses": losses,
                "planted_claim": losses[claim].claim_number,
                "planted_claim_passage": _PLANTED_CLAIM_PASSAGE,
            }
        )
        return


# Where the 0.6.0 plants go: among submissions past the 24 the accuracy evaluation renders
# and within the seeded book of 50, so the evaluation set carries none of them.
_PLANTS_AMONG = range(24, 50)


def _plant_wholesale(
    gen: _Generator,
    submissions: list[Submission],
    insureds: list[Insured],
    brokers: list[Broker],
    subs: dict[str, SubIndustry],
) -> list[Submission]:
    """The two planted wholesale cases (whole-path 10.3, B4), as new submissions after the
    book: the insured of the first wholesaler's first submission among the plants' range,
    sent again by the second wholesaler for the same retailer; and the insured of the first
    retailer's submission there (one whose name the wholesaler's does not share), sent by
    the second wholesaler for a different retailer. Each is
    drawn from a generator of its own, so the book before them is unchanged."""
    first_wholesaler, second_wholesaler = (brokers[i] for i in depth.WHOLESALERS)
    index_of = {b.id: n for n, b in enumerate(brokers)}
    partners = {s.planted_with for s in submissions if s.planted_with}

    def free(s: Submission) -> bool:
        return s.planted is None and s.id not in partners

    among = [submissions[i] for i in _PLANTS_AMONG if i < len(submissions)]
    same = next((s for s in among if s.broker_id == first_wholesaler.id and free(s)), None)
    stem = second_wholesaler.name.split(" ")[0]
    other = next(
        (
            s
            for s in among
            if brokers[index_of[s.broker_id]].kind == "retailer"
            and brokers[index_of[s.broker_id]].name.split(" ")[0] != stem
            and free(s)
            and s is not same
        ),
        None,
    )
    planted: list[Submission] = []
    for k, (earlier, wholesaler, kind) in enumerate(
        (
            (same, second_wholesaler, "second_wholesaler"),
            (other, second_wholesaler, "other_retailer"),
        )
    ):
        if earlier is None:
            continue
        insured = next(i for i in insureds if i.id == earlier.insured_id)
        kept = gen.rng
        gen.rng = random.Random(f"{gen.seed}:wholesale:{k}")
        try:
            effective = earlier.effective_date + timedelta(days=gen.rng.randint(0, 20))
            _, submission = gen.submission(
                len(submissions) + len(planted),
                brokers,
                insured=insured,
                sub=subs[insured.industry_code],
                broker=wholesaler,
                effective=effective,
                lines=list(earlier.lines),
            )
        finally:
            gen.rng = kept
        email = submission.email.model_copy(
            update={
                "message_id": f"<{gen.uid('wholesale-email', k).hex}@{wholesaler.email_domain}>"
            }
        )
        planted.append(
            submission.model_copy(
                update={
                    "id": gen.uid("wholesale-submission", k),
                    "email": email,
                    "planted": kind,
                    "planted_with": earlier.id,
                }
            )
        )
    return planted


def _plant_retailers(
    submissions: list[Submission], planted: list[Submission], seed: int, brokers: list[Broker]
) -> list[Submission]:
    """The retailer of each planted wholesale case: the same as its earlier submission's for
    a second wholesaler; another retailer than the earlier submission's broker otherwise."""
    by_id = {s.id: s for s in submissions}
    stem = {b.id: b.name.split(" ")[0] for b in brokers}
    out = []
    for s in planted:
        earlier = by_id[s.planted_with] if s.planted_with else None
        if s.planted == "second_wholesaler" and earlier is not None:
            retailer = earlier.retail_broker_id
        else:
            taken = {earlier.broker_id, earlier.retail_broker_id} if earlier else set()
            retailer = random.Random(f"{seed}:retailer:{s.id}").choice(
                [
                    b.id
                    for b in brokers
                    if b.kind == "retailer"
                    and b.id not in taken
                    and stem[b.id] != stem[s.broker_id]
                ]
            )
        out.append(s.model_copy(update={"retail_broker_id": retailer}))
    return out


# Generator 0.6.1: the clearance cases of the depth lane (whole-path 10.3, B1 and B2).
_TOO_EARLY_DAYS = 120  # effective this long after "today": past the 90-day window
_LAPSE_RECEIVED_DAYS = 70  # received this long ago; its clearance (60 days) has run out
_LAPSE_EFFECTIVE_DAYS = 15  # and its cover starts this long after "today"
# The letters against the planted renewals: how many days before "today" each arrived. The
# first is past its five business days of rescission, the second inside them.
_LETTER_DAYS = (12, 1)
_SIGNER_TITLES = ("President", "Chief Financial Officer", "Owner", "Managing Member")


def _letter(
    gen: _Generator, submission: Submission, from_broker: UUID, received_at: datetime
) -> BrokerOfRecordLetter:
    """A broker of record letter appointing the submission's broker for its lines, dated a
    day or two before it was received."""
    return BrokerOfRecordLetter(
        from_broker_id=from_broker,
        to_broker_id=submission.broker_id,
        lines=list(submission.lines),
        letter_date=received_at.date() - timedelta(days=gen.rng.randint(1, 3)),
        received_at=received_at,
        signed_by=gen.person(),
        signer_title=gen.rng.choice(_SIGNER_TITLES),
    )


def _received(day: date, rng: random.Random) -> datetime:
    return datetime.combine(day, time(rng.randint(8, 16), rng.randint(0, 59)), tzinfo=UTC)


def _plant_clearance(
    gen: _Generator,
    submissions: list[Submission],
    insureds: dict[UUID, Insured],
    brokers: list[Broker],
    subs: dict[str, SubIndustry],
) -> tuple[list[Submission], list[Insured]]:
    """The clearance cases of generator 0.6.1, as new submissions after the book, from
    retailers only (a wholesaler's submission would need a retailer as well). Returns them
    with the new insureds of the first two. Each is drawn from a generator of its own."""
    retailers = [b for b in brokers if b.kind == "retailer"]
    planted: list[Submission] = []
    new_insureds: list[Insured] = []
    kept = gen.rng

    def index() -> int:
        return len(submissions) + len(planted)

    def fresh(k: int, kind: str, effective: date, received: datetime | None) -> None:
        broker = gen.rng.choice(retailers)
        insured, submission = gen.submission(index(), brokers, broker=broker, effective=effective)
        insured = insured.model_copy(update={"id": gen.uid("clearance-insured", k)})
        email = submission.email.model_copy(
            update={
                "message_id": f"<{gen.uid('clearance-email', k).hex}@{broker.email_domain}>",
                **({"received_at": received} if received else {}),
            }
        )
        planted.append(
            submission.model_copy(
                update={
                    "id": gen.uid("clearance-submission", k),
                    "insured_id": insured.id,
                    "email": email,
                    "planted": kind,
                }
            )
        )
        new_insureds.append(insured)

    try:
        gen.rng = random.Random(f"{gen.seed}:clearance:too-early")
        fresh(0, "too_early", (gen.as_of + timedelta(days=_TOO_EARLY_DAYS)).replace(day=1), None)
        gen.rng = random.Random(f"{gen.seed}:clearance:lapse")
        fresh(
            1,
            "clearance_lapse",
            gen.as_of + timedelta(days=_LAPSE_EFFECTIVE_DAYS),
            _received(gen.as_of - timedelta(days=_LAPSE_RECEIVED_DAYS), gen.rng),
        )
        renewals = [s for s in submissions if s.planted == "renewal"]
        for k, (earlier, days) in enumerate(zip(renewals, _LETTER_DAYS, strict=False)):
            gen.rng = random.Random(f"{gen.seed}:clearance:letter:{k}")
            insured = insureds[earlier.insured_id]
            stem = next(b for b in brokers if b.id == earlier.broker_id).name.split(" ")[0]
            broker = gen.rng.choice(
                [b for b in retailers if b.id != earlier.broker_id and b.name.split(" ")[0] != stem]
            )
            _, submission = gen.submission(
                index(),
                brokers,
                insured=insured,
                sub=subs[insured.industry_code],
                broker=broker,
                effective=earlier.effective_date,
                lines=list(earlier.lines),
            )
            received = _received(gen.as_of - timedelta(days=days), gen.rng)
            email = submission.email.model_copy(
                update={
                    "message_id": f"<{gen.uid('letter-email', k).hex}@{broker.email_domain}>",
                    "received_at": received,
                }
            )
            submission = submission.model_copy(
                update={
                    "id": gen.uid("letter-submission", k),
                    "email": email,
                    "planted": "broker_of_record_letter",
                    "planted_with": earlier.id,
                }
            )
            planted.append(
                submission.model_copy(
                    update={"letter": _letter(gen, submission, earlier.broker_id, received)}
                )
            )
    finally:
        gen.rng = kept
    return planted, new_insureds


def _letter_on_competing(gen: _Generator, submissions: list[Submission]) -> list[Submission]:
    """The third letter: on the planted competing broker's submission, received the day
    after it, displacing the broker of the submission it competes with. Left for a person
    to record."""
    out = list(submissions)
    later, other = _COMPETING
    if later >= len(out) or out[later].planted != "competing_broker":
        return out
    kept = gen.rng
    gen.rng = random.Random(f"{gen.seed}:clearance:letter:competing")
    try:
        competing = out[later]
        received = competing.email.received_at + timedelta(days=1)
        out[later] = competing.model_copy(
            update={"letter": _letter(gen, competing, out[other].broker_id, received)}
        )
    finally:
        gen.rng = kept
    return out


def generate(seed: int = 20261114, as_of: date | None = None, count: int = 50) -> Dataset:
    """Build `count` open submissions and the closed history. `as_of` is "today". When the
    book reaches past the 24 the accuracy evaluation renders, the planted wholesale cases
    follow it, and then the four clearance cases of 0.6.1, so the dataset then holds
    `count` + 6 open submissions."""
    as_of = as_of or date(2026, 11, 16)
    gen = _Generator(seed, as_of)
    brokers = gen.brokers(8)
    history_insureds, history = gen.history(brokers)
    insureds: list[Insured] = []
    submissions: list[Submission] = []
    by_id = {i.id: i for i in history_insureds}
    subs = {s.profile.naics: s for s in vocab.SUB_INDUSTRIES}
    renewable = gen.renewable(history)
    for index in range(count):
        planted: str | None = None
        planted_with = None
        insured = None
        sub = None
        broker = None
        effective = None
        lines: list[Line] | None = None
        if index in _RENEWALS and renewable:
            earlier = renewable.pop(0)
            insured = by_id[earlier.insured_id]
            sub = subs[insured.industry_code]
            broker = next(b for b in brokers if b.id == earlier.broker_id)
            effective = anniversary(earlier.effective_date)
            planted, planted_with = "renewal", earlier.id
        for later, other, kind in ((*_DUPLICATE, "duplicate"), (*_COMPETING, "competing_broker")):
            if index == later and other < len(submissions):
                first = submissions[other]
                insured = next(i for i in insureds if i.id == first.insured_id)
                sub = subs[insured.industry_code]
                same = next(b for b in brokers if b.id == first.broker_id)
                broker = (
                    same if kind == "duplicate" else next(b for b in brokers if b.id != same.id)
                )
                effective = first.effective_date + timedelta(days=gen.rng.randint(0, 20))
                # The same lines: a repeat that clearance must catch.
                lines = list(first.lines)
                planted, planted_with = kind, first.id
        new_insured, submission = gen.submission(
            index,
            brokers,
            insured=insured,
            sub=sub,
            broker=broker,
            effective=effective,
            lines=lines,
        )
        if planted:
            submission = submission.model_copy(
                update={"planted": planted, "planted_with": planted_with}
            )
        if insured is None:
            insureds.append(new_insured)
        submissions.append(submission)
    _plant_claim(
        submissions, {i.id: subs[i.industry_code].key for i in insureds + history_insureds}
    )

    # -- 0.6.0, the depth contract's Part 3 (`uw_synth.depth`) ---------------------------
    brokers = depth.brokers(seed, gen.uid, brokers)
    every_insured = {i.id: i for i in insureds + history_insureds}
    broker_of = {b.id: b for b in brokers}

    def enriched(s: Submission) -> Submission:
        insured = every_insured[s.insured_id]
        return depth.enrich(seed, s, insured, subs[insured.industry_code], broker_of[s.broker_id])

    submissions = depth.retailers(seed, [enriched(s) for s in submissions], brokers)
    planted_wholesale = _plant_wholesale(gen, submissions, insureds, brokers, subs)
    submissions += _plant_retailers(
        submissions, [enriched(s) for s in planted_wholesale], seed, brokers
    )
    if count > _PLANTS_AMONG.start:  # as the wholesale cases: never in the evaluation's 24
        clearance, clearance_insureds = _plant_clearance(
            gen, submissions, every_insured, brokers, subs
        )
        insureds += clearance_insureds
        every_insured.update({i.id: i for i in clearance_insureds})
        submissions += [enriched(s) for s in clearance]
        submissions = _letter_on_competing(gen, submissions)
    submissions = depth.plant_near_match(submissions, _PLANTS_AMONG)
    submissions = depth.plant_bad_vin(submissions, _PLANTS_AMONG)
    submissions = [_expiring_premiums(seed, s) for s in submissions]
    history = depth.history_times(seed, history)
    return Dataset(
        generator_version=GENERATOR_VERSION,
        seed=seed,
        as_of=as_of,
        brokers=brokers,
        insureds=insureds + history_insureds,
        submissions=submissions,
        history=history,
        class_rows=depth.class_rows(),
        factor_rows=depth.factor_rows(),
        sanctions=depth.sanctions(),
        outcome_import=depth.outcome_import(seed, history, insureds + history_insureds),
    )


# A line's invented expiring premium, in whole hundreds of dollars (T7): never a rate,
# never worked out from anything.
_PREMIUM_RANGE: dict[Line, tuple[int, int]] = {
    "general_liability": (40, 900),
    "commercial_auto": (80, 1600),
    "workers_compensation": (60, 1300),
    "excess": (30, 700),
    "property": (40, 1100),
}


def _expiring_premiums(seed: int, submission: Submission) -> Submission:
    """The broker's expiring premium by line, said in the email: every line of a renewal,
    of about a third of new business, or all lines but the last of about one in six."""
    rng = random.Random(f"{seed}:expiring-premium:{submission.id}")
    draw = rng.random()
    lines = list(submission.lines)
    if submission.planted == "renewal" or draw < 0.33:
        given = lines
    elif draw < 0.5 and len(lines) > 1:
        given = lines[:-1]
    else:
        return submission
    coverage = submission.requested_coverage
    blocks: dict[str, Any] = {}
    amounts: list[tuple[Line, Decimal]] = []
    for line in given:
        block = getattr(coverage, line)
        if block is None:
            continue
        low, high = _PREMIUM_RANGE[line]
        amount = Decimal(rng.randint(low, high) * 100)
        blocks[line] = block.model_copy(update={"expiring_premium": amount})
        amounts.append((line, amount))
    if not amounts:
        return submission
    said = [f"${amount:,.0f} for {LINE_WORDS[line]}" for line, amount in amounts]
    sentence = (
        "The expiring premium is "
        + (said[0] if len(said) == 1 else ", ".join(said[:-1]) + " and " + said[-1])
        + ".\n\n"
    )
    body = submission.email.body
    marker = "Let me know if you need anything else"
    body = (
        body.replace(marker, sentence + marker, 1) if marker in body else body + "\n\n" + sentence
    )
    return submission.model_copy(
        update={
            "requested_coverage": coverage.model_copy(update=blocks),
            "email": submission.email.model_copy(update={"body": body}),
        }
    )
