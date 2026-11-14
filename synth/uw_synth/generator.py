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
from uuid import UUID, uuid5

from uw_synth import vocab
from uw_synth.models import (
    Address,
    Broker,
    Building,
    Dataset,
    Email,
    Insured,
    LiabilityCoverage,
    LiabilityExposure,
    Line,
    Location,
    Loss,
    LossStatus,
    Producer,
    PropertyCoverage,
    RequestedCoverage,
    Submission,
)
from uw_synth.vocab import IndustryProfile

GENERATOR_VERSION = "0.2.0"
_NAMESPACE = UUID("6f0c8a52-3d1e-4c7b-9a40-5b1d2e7f9c11")
INBOX = "submissions@workbench.example"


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
    ) -> list[LiabilityExposure]:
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
                LiabilityExposure(
                    class_code=gl_class.code,
                    class_description=gl_class.description,
                    exposure_basis=gl_class.basis,
                    exposure_amount=amount,
                )
            )
        return exposures

    def losses(
        self, profile: IndustryProfile, lines: list[Line], effective: date, tiv: float, carrier: str
    ) -> list[Loss]:
        rng = self.rng
        losses: list[Loss] = []
        # A fifth of accounts run noticeably worse than their class.
        tendency = 2.5 if rng.random() < 0.2 else rng.uniform(0.3, 1.2)
        for back in range(5, 0, -1):
            policy_year = effective.year - back
            year_start = date(policy_year, effective.month, min(effective.day, 28))
            expected = profile.claim_frequency * tendency
            count = min(6, sum(1 for _ in range(12) if rng.random() < expected / 12))
            for _ in range(count):
                line: Line = rng.choice(lines)
                descriptions = (
                    profile.property_claims if line == "property" else profile.liability_claims
                )
                loss_date = year_start + timedelta(days=rng.randint(0, 364))
                if loss_date >= self.as_of:
                    continue
                if line == "property":
                    incurred = min(tiv * 0.6, math.exp(rng.gauss(9.6, 1.3)))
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
                # Details added for milestone 1 come from a generator of their own, keyed by
                # the claim, so the main sequence (and everything seeded from it) is unchanged.
                extra = random.Random(f"{self.seed}:claim:{claim_number}")
                reported = min(
                    loss_date + timedelta(days=int(extra.expovariate(1 / 12))),
                    self.as_of - timedelta(days=1),
                )
                status: LossStatus = "open" if still_open else "closed"
                if status == "closed" and extra.random() < 0.08:
                    status = "reopened"
                    reserved = incurred * extra.uniform(0.1, 0.4)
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
    ) -> Email:
        line_text = " and ".join(
            {"property": "property", "general_liability": "general liability"}[x] for x in lines
        )
        tiv = sum(
            b.building_value + b.contents_value + b.business_income_value
            for loc in locations
            for b in loc.buildings
        )
        first = producer.name.split(" ")[0]
        schedule = f"The account has {len(locations)} location{'s' if len(locations) != 1 else ''}"
        schedule += f" with total insured values of ${tiv:,.0f}. " if "property" in lines else ". "
        body = (
            f"Hello,\n\n"
            f"Please find attached a new business submission for {insured.legal_name}, "
            f"a {insured.industry_description.lower()} account based in "
            f"{insured.mailing_address.city}, {insured.mailing_address.state}. "
            f"We are looking for {line_text} terms effective {effective:%B %-d, %Y}.\n\n"
            f"{schedule}"
            f"The application, statement of values and five years of loss runs are attached.\n\n"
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

    def submission(self, index: int, brokers: list[Broker]) -> tuple[Insured, Submission]:
        rng = self.rng
        profile = rng.choice(vocab.PROFILES)
        home = rng.randrange(len(vocab.CITIES))
        legal_name = (
            f"{self.unique_name(vocab.NAME_STEMS, profile.name_words)} "
            f"{rng.choice(vocab.ENTITY_SUFFIXES)}"
        )
        line_options: list[list[Line]] = [
            ["property", "general_liability"],
            ["property"],
            ["general_liability"],
        ]
        lines = rng.choices(line_options, weights=[5, 3, 2])[0]

        # Received between yesterday and two weeks ago, for cover starting in 3 to 10 weeks.
        received_day = self.as_of - timedelta(days=rng.randint(1, 14))
        received_at = datetime.combine(
            received_day, time(rng.randint(7, 17), rng.randint(0, 59)), tzinfo=UTC
        )
        effective = self.as_of + timedelta(days=rng.randint(21, 70))
        effective = effective.replace(day=1 if rng.random() < 0.6 else min(effective.day, 28))

        locations, revenue = self.locations(profile, home)
        payroll = revenue * rng.uniform(*profile.payroll_ratio)
        sqft = sum(b.square_feet for loc in locations for b in loc.buildings)
        tiv = float(
            sum(
                b.building_value + b.contents_value + b.business_income_value
                for loc in locations
                for b in loc.buildings
            )
        )

        insured = Insured(
            id=self.uid("insured", index),
            legal_name=legal_name,
            dba=None if rng.random() < 0.8 else legal_name.rsplit(" ", 1)[0].split(" ")[0] + "'s",
            # The 00 prefix is never issued by the IRS, so these cannot be real EINs.
            tax_id=f"00-{rng.randint(1000000, 9999999)}",
            industry_code=profile.naics,
            industry_description=profile.naics_description,
            year_established=rng.randint(1962, self.as_of.year - 2),
            mailing_address=locations[0].address,
            annual_revenue=_money(revenue),
            annual_payroll=_money(payroll),
            employees=max(2, int(payroll / rng.uniform(38_000, 62_000))),
        )

        broker = rng.choice(brokers)
        producer = rng.choice(broker.producers)
        carrier = rng.choice(vocab.PRIOR_CARRIERS)
        has_property = "property" in lines
        has_gl = "general_liability" in lines
        occurrence = Decimal(rng.choice([1_000_000, 1_000_000, 2_000_000]))
        coverage = RequestedCoverage(
            property=PropertyCoverage(
                deductible=Decimal(rng.choice([2_500, 5_000, 10_000, 25_000])),
                valuation="replacement_cost" if rng.random() < 0.85 else "actual_cash_value",
            )
            if has_property
            else None,
            general_liability=LiabilityCoverage(
                each_occurrence=occurrence,
                general_aggregate=occurrence * 2,
                products_aggregate=occurrence * 2,
                deductible=Decimal(rng.choice([0, 0, 1_000, 2_500])),
            )
            if has_gl
            else None,
        )

        submission = Submission(
            id=self.uid("submission", index),
            reference=f"SUB-{self.as_of.year}-{index + 1:05d}",
            insured_id=insured.id,
            broker_id=broker.id,
            producer_id=producer.id,
            lines=lines,
            effective_date=effective,
            expiration_date=effective.replace(year=effective.year + 1),
            prior_carrier=carrier,
            email=self.email(
                index, insured, producer, broker, lines, effective, locations, received_at
            ),
            requested_coverage=coverage,
            # A liability-only submission still names its premises, without values schedules
            # mattering to pricing; keep the locations either way.
            locations=locations,
            liability_exposures=self.exposures(profile, revenue, payroll, sqft) if has_gl else [],
            losses=self.losses(profile, lines, effective, tiv, carrier),
        )
        return insured, submission


def generate(seed: int = 20261114, as_of: date | None = None, count: int = 50) -> Dataset:
    """Build `count` submissions. `as_of` is "today" for the generated book."""
    as_of = as_of or date(2026, 11, 16)
    gen = _Generator(seed, as_of)
    brokers = gen.brokers(8)
    insureds: list[Insured] = []
    submissions: list[Submission] = []
    for index in range(count):
        insured, submission = gen.submission(index, brokers)
        insureds.append(insured)
        submissions.append(submission)
    return Dataset(
        generator_version=GENERATOR_VERSION,
        seed=seed,
        as_of=as_of,
        brokers=brokers,
        insureds=insureds,
        submissions=submissions,
    )
