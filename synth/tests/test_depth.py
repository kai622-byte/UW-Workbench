"""Generator 0.6.0, Part 3 of the depth contract: what the synthetic world adds, and that
the world it adds to has not moved."""

from __future__ import annotations

import hashlib
import io
import json
import re
from collections import Counter
from datetime import date, timedelta
from difflib import SequenceMatcher
from typing import Any

import pytest
from pypdf import PdfReader
from uw_synth import Dataset, generate
from uw_synth.depth import (
    MONEY_MEASURES,
    WHOLESALERS,
    YEAR_CODES,
    base_name,
    check_digit,
    vin_is_valid,
    year_code,
)
from uw_synth.documents import render_broker_of_record_letter
from uw_synth.models import LINE_ORDER, Submission

AS_OF = date(2026, 11, 16)
BOOK = generate(as_of=AS_OF, count=50)


# -- the world before 0.6.0's Part 3 is unchanged -------------------------------------------


def _as_before(dataset: Dataset, count: int) -> dict[str, str]:
    """A digest of what generator 0.5.0 (and the planted claim of early 0.6.0) produced,
    leaving out only the fields Part 3 added."""

    def h(value: Any) -> str:
        return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()[:16]

    def coverage(block: dict[str, Any]) -> dict[str, Any]:
        if block.get("excess"):
            block["excess"].pop("attachment_point", None)
        # 0.7.0's expiring premium by line (depth contract T7).
        for line in block.values():
            if isinstance(line, dict):
                line.pop("expiring_premium", None)
        return block

    def email(said: dict[str, Any]) -> dict[str, Any]:
        said["body"] = re.sub(r"The expiring premium is [^\n]*\.\n\n", "", said["body"])
        return said

    def premises(locations: list[dict[str, Any]]) -> list[dict[str, Any]]:
        for loc in locations:
            for b in loc["buildings"]:
                b.pop("roof_year", None)
        return locations

    def groups(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [{k: g[k] for k in ("vehicle_type", "truck_size", "radius", "count")} for g in rows]

    keep = (
        "id", "reference", "insured_id", "broker_id", "producer_id", "lines", "effective_date",
        "expiration_date", "prior_carrier", "email", "losses", "planted", "planted_with",
        "planted_claim", "planted_claim_passage",
    )  # fmt: skip
    submissions = []
    liability = []
    for s in dataset.submissions[:count]:
        d = s.model_dump(mode="json")
        view = {k: d[k] for k in keep}
        view["email"] = email(view["email"])
        if view["planted"] == "sanctions_near_match":
            view["planted"] = None  # a plant of Part 3 on a submission otherwise as it was
        view["requested_coverage"] = coverage(d["requested_coverage"])
        view["locations"] = premises(d["locations"])
        view["vehicle_groups"] = groups(d["vehicle_groups"])
        view["loss_periods"] = [
            {k: p[k] for k in ("line", "period_start", "period_end", "carrier")}
            for p in d["loss_periods"]
        ]
        view["gl"] = []
        submissions.append(view)
        liability.append(
            [
                [e["class_code"], e["class_description"], e["measure"], e["amount"]]
                for e in d["exposures"]
                if e["line"] == "general_liability" and e["class_code"]
            ]
        )
    brokers = [
        {
            **{k: b[k] for k in ("id", "name", "appointed", "address", "email_domain")},
            "producers": [
                {k: p[k] for k in ("id", "name", "email", "phone")} for p in b["producers"]
            ],
        }
        for b in (x.model_dump(mode="json") for x in dataset.brokers[:8])
    ]
    planted_insureds = {
        s.insured_id for s in dataset.submissions if s.planted in ("too_early", "clearance_lapse")
    }
    history = []
    for x in dataset.history:
        d = x.model_dump(mode="json")
        view = {
            k: d[k]
            for k in (
                "id", "reference", "insured_id", "broker_id", "producer_id", "lines",
                "received_on", "effective_date", "quoted_on", "ending", "ended_on",
            )
        }  # fmt: skip
        view["requested_coverage"] = coverage(d["requested_coverage"])
        view["locations"] = premises(d["locations"])
        view["vehicle_groups"] = groups(d["vehicle_groups"])
        history.append(view)
    return {
        "submissions": h(submissions),
        "gl": h(liability),
        # The new insureds of generator 0.6.1's clearance cases are added after the rest.
        "insureds": h(
            [i.model_dump(mode="json") for i in dataset.insureds if i.id not in planted_insureds]
        ),
        "brokers": h(brokers),
        "history": h(history),
    }


# Taken from the generator as it was before Part 3 (commit e9c91d1), for the same arguments.
_BEFORE: dict[tuple[int, int], dict[str, str]] = {
    (20261114, 50): {
        "submissions": "594de5a5fdc14168",
        "gl": "95bd67e7f8fb6825",
        "insureds": "f8f1224ab004a34d",
        "brokers": "a8b1685e1dcea1f7",
        "history": "ae8d75344616b8a1",
    },
    (20261114, 91): {
        "submissions": "c30a57daba7c2059",
        "gl": "2607ae5fd194ba70",
        "insureds": "8f0d208253370907",
        "brokers": "a8b1685e1dcea1f7",
        "history": "ae8d75344616b8a1",
    },
    (7, 20): {
        "submissions": "8dc36fbf88fb2c6f",
        "gl": "185fb7ecb286cc3c",
        "insureds": "1142bcad1a57ef4d",
        "brokers": "f32b94e2235cba65",
        "history": "bc1a11977d5d9df0",
    },
    (3, 50): {
        "submissions": "c3e706440660512e",
        "gl": "cba3e77011283729",
        "insureds": "bf33afa72bb616b1",
        "brokers": "bc077b617d68f7a1",
        "history": "558970a4f4d615a0",
    },
}


@pytest.mark.parametrize(("seed", "count"), list(_BEFORE))
def test_the_book_and_history_of_before_are_unchanged(seed: int, count: int) -> None:
    """Every addition is drawn from a generator of its own: the submissions, references,
    insureds, locations, losses, brokers and history are what they were."""
    assert (
        _as_before(generate(seed=seed, as_of=AS_OF, count=count), count) == _BEFORE[(seed, count)]
    )


def test_a_few_values_of_before_by_name() -> None:
    """The same, readably: values seen in the book before Part 3."""
    s = BOOK.submissions
    assert [x.reference for x in s[:3]] == ["SUB-2026-00001", "SUB-2026-00002", "SUB-2026-00003"]
    assert s[40].planted_claim == "GRE-24-23017"
    assert [x.planted for x in s[:18] if x.planted] == [
        "renewal", "duplicate", "competing_broker", "renewal"
    ]  # fmt: skip
    assert len(BOOK.history) == 600


def test_a_book_and_a_longer_book_agree_where_they_overlap() -> None:
    longer = generate(as_of=AS_OF, count=91)
    assert [x.model_dump() for x in longer.submissions[:50]] == [
        x.model_dump() for x in BOOK.submissions[:50]
    ]
    assert longer.brokers == BOOK.brokers


# -- brokers and wholesale ------------------------------------------------------------------


def test_every_broker_has_offices_and_two_are_wholesalers() -> None:
    assert [i for i, b in enumerate(BOOK.brokers) if b.kind == "wholesaler"] == list(WHOLESALERS)
    for broker in BOOK.brokers:
        assert 1 <= len(broker.offices) <= 3
        assert (broker.offices[0].city, broker.offices[0].state) == (
            broker.address.city,
            broker.address.state,
        )
        assert len({o.name for o in broker.offices}) == len(broker.offices)
        offices = {o.id for o in broker.offices}
        assert all(p.office_id in offices for p in broker.producers)
    producers = {p.id: p for b in BOOK.brokers for p in b.producers}
    for s in BOOK.submissions:
        assert s.office_id == producers[s.producer_id].office_id


def test_a_wholesalers_submission_names_its_retailer() -> None:
    kinds = {b.id: b.kind for b in BOOK.brokers}
    for s in BOOK.submissions:
        if kinds[s.broker_id] == "wholesaler":
            assert s.retail_broker_id is not None and kinds[s.retail_broker_id] == "retailer"
        else:
            assert s.retail_broker_id is None


@pytest.mark.parametrize("seed", [20261114, 3, 9, 18])
def test_the_wholesale_cases_are_planted(seed: int) -> None:
    dataset = generate(seed=seed, as_of=AS_OF, count=50)
    kinds = {b.id: b.kind for b in dataset.brokers}
    by_id = {s.id: s for s in dataset.submissions}
    planted = {s.planted: s for s in dataset.submissions[50:52]}
    assert set(planted) == {"second_wholesaler", "other_retailer"}
    second = planted["second_wholesaler"]
    first = by_id[second.planted_with]  # type: ignore[index]
    assert kinds[second.broker_id] == kinds[first.broker_id] == "wholesaler"
    assert second.broker_id != first.broker_id
    assert second.retail_broker_id == first.retail_broker_id is not None
    other = planted["other_retailer"]
    direct = by_id[other.planted_with]  # type: ignore[index]
    assert kinds[other.broker_id] == "wholesaler" and kinds[direct.broker_id] == "retailer"
    assert other.retail_broker_id not in (None, direct.broker_id)
    for later, earlier in ((second, first), (other, direct)):
        assert later.insured_id == earlier.insured_id
        assert set(later.lines) == set(earlier.lines)
        assert 0 <= (later.effective_date - earlier.effective_date).days <= 20
        assert 24 <= dataset.submissions.index(earlier) < 50
    # Only the planted repeats share an insured with another open submission.
    repeats = Counter(s.insured_id for s in dataset.submissions)
    shared = {s.planted for s in dataset.submissions if repeats[s.insured_id] > 1}
    assert shared <= {
        None, "duplicate", "competing_broker", "second_wholesaler", "other_retailer",
        "renewal", "broker_of_record_letter",
    }  # fmt: skip


def test_a_short_book_has_no_wholesale_plants() -> None:
    """The evaluation's 24 submissions carry none of the 0.6.0 or 0.6.1 plants."""
    short = generate(as_of=AS_OF, count=24)
    assert len(short.submissions) == 24
    assert {s.planted for s in short.submissions} <= {
        None, "renewal", "duplicate", "competing_broker"
    }  # fmt: skip
    assert not any(s.letter for s in short.submissions)


# -- the clearance cases (generator 0.6.1) ---------------------------------------------------


def _business_days_after(day: date, count: int) -> date:
    while count:
        day += timedelta(days=1)
        if day.weekday() < 5:
            count -= 1
    return day


@pytest.mark.parametrize("seed", [20261114, 3, 9, 18])
def test_the_clearance_cases_are_planted(seed: int) -> None:
    dataset = generate(seed=seed, as_of=AS_OF, count=50)
    by_id = {s.id: s for s in dataset.submissions}
    kinds = {b.id: b.kind for b in dataset.brokers}
    insureds = {i.id: i for i in dataset.insureds}
    tail = dataset.submissions[52:]
    assert [s.planted for s in tail] == [
        "too_early", "clearance_lapse", "broker_of_record_letter", "broker_of_record_letter"
    ]  # fmt: skip
    too_early, lapse, *lettered = tail
    for s in tail:
        assert kinds[s.broker_id] == "retailer" and s.retail_broker_id is None
        assert s.insured_id in insureds
    # More than the 90-day window before its effective date.
    assert (too_early.effective_date - too_early.email.received_at.date()).days > 90
    # Inside the window when it came, 70 days ago: a clearance then has run out (60 days).
    received = lapse.email.received_at.date()
    assert (AS_OF - received).days == 70
    assert (lapse.effective_date - received).days <= 90
    # Another broker's submission against each planted renewal, with a letter appointing
    # it in the incumbent's place for the renewal's lines.
    for s, days in zip(lettered, (12, 1), strict=True):
        renewal = by_id[s.planted_with]  # type: ignore[index]
        assert renewal.planted == "renewal"
        assert s.insured_id == renewal.insured_id and s.broker_id != renewal.broker_id
        assert s.lines == renewal.lines and s.effective_date == renewal.effective_date
        letter = s.letter
        assert letter is not None
        assert (letter.from_broker_id, letter.to_broker_id) == (renewal.broker_id, s.broker_id)
        assert letter.lines == s.lines
        assert letter.received_at == s.email.received_at
        assert (AS_OF - letter.received_at.date()).days == days
        assert letter.letter_date < letter.received_at.date()
        assert letter.signed_by and letter.signer_title
    # The first is past five business days of rescission; the second is inside them.
    first, second = (s.letter for s in lettered)
    assert first and _business_days_after(first.received_at.date(), 5) <= AS_OF
    assert second and _business_days_after(second.received_at.date(), 5) > AS_OF
    # The third letter: on the planted competing broker's submission, the day after it.
    competing = next(s for s in dataset.submissions if s.planted == "competing_broker")
    other = by_id[competing.planted_with]  # type: ignore[index]
    assert competing.letter is not None
    assert competing.letter.from_broker_id == other.broker_id
    assert competing.letter.to_broker_id == competing.broker_id
    assert competing.letter.received_at == competing.email.received_at + timedelta(days=1)
    assert [s for s in dataset.submissions if s.letter] == [competing, *lettered]


def test_a_letter_renders_on_letterhead_and_signed() -> None:
    dataset = generate(as_of=AS_OF, count=50)
    s = next(s for s in dataset.submissions if s.planted == "broker_of_record_letter")
    assert s.letter is not None
    rendered = render_broker_of_record_letter(dataset, s)
    assert rendered.kind == "broker_of_record_letter" and rendered.labels == []
    text = PdfReader(io.BytesIO(rendered.data)).pages[0].extract_text()
    insured = next(i for i in dataset.insureds if i.id == s.insured_id)
    brokers = {b.id: b.name for b in dataset.brokers}
    assert text.startswith(insured.legal_name)
    for words in (
        brokers[s.letter.to_broker_id],
        brokers[s.letter.from_broker_id],
        s.letter.signed_by,
        s.letter.signer_title,
        f"{s.letter.letter_date:%B %-d, %Y}",
    ):
        assert words in text


# -- exposures ------------------------------------------------------------------------------


def test_every_line_has_its_exposures_from_our_own_classes() -> None:
    table = {(r.line, r.code): r for r in BOOK.class_rows}
    seen: Counter[str] = Counter()
    for s in BOOK.submissions:
        for e in s.exposures:
            seen[f"{e.line}:{e.measure}"] += 1
            if e.class_code:
                row = table[(e.line, e.class_code)]
                assert (row.description == e.class_description and row.measure == e.measure) or (
                    e.line == "workers_compensation" and e.measure == "employees"
                )
            assert e.measure != "each" or e.unit_label
        if "workers_compensation" in s.lines:
            wc = [e for e in s.exposures if e.line == "workers_compensation"]
            assert {e.measure for e in wc} == {"payroll", "employees"}
            assert all(e.state and e.class_code and e.class_code.startswith("WC-") for e in wc)
            assert any(e.class_code == "WC-0110" for e in wc)  # the office staff
        if "commercial_auto" in s.lines:
            assert any(e.line == "commercial_auto" and e.measure == "drivers" for e in s.exposures)
    assert {"workers_compensation:payroll", "commercial_auto:drivers",
            "general_liability:subcontracted_cost"} <= set(seen)  # fmt: skip
    # Now and then an amount is left blank, so "unknown" is seen; never a class's own row.
    blank = [e for s in BOOK.submissions for e in s.exposures if e.amount is None]
    assert blank and all(e.measure != "payroll" for e in blank)


def test_the_class_tables_are_ours() -> None:
    lines = Counter(r.line for r in BOOK.class_rows)
    assert lines["general_liability"] == 15 and lines["workers_compensation"] >= 10
    assert all(r.code.startswith(("GL-", "WC-")) for r in BOOK.class_rows)
    assert len({(r.line, r.code) for r in BOOK.class_rows}) == len(BOOK.class_rows)
    for r in BOOK.class_rows:
        assert r.group
        assert (r.hazard_group is not None) == (r.line == "workers_compensation")
        assert r.line != "workers_compensation" or r.measure == "payroll"


def test_earlier_years_follow_the_loss_runs_periods() -> None:
    kinds: Counter[str] = Counter()
    short = 0
    for s in BOOK.submissions:
        e = s.effective_date
        standard = {date(e.year - back, e.month, min(e.day, 28)) for back in range(1, 6)}
        for line in s.lines:
            years = [p for p in s.exposure_periods if p.line == line]
            if line == "excess":
                assert not years
                continue
            assert 2 <= len(years) <= 5, (s.reference, line)
            short += len(years) < 3
            assert len({p.measure for p in years}) == 1
            for p in years:
                kinds[p.kind] += 1
                assert p.period_start in standard
                assert p.period_end == p.period_start.replace(year=p.period_start.year + 1)
                assert p.amount > 0
            measure = years[0].measure
            if line == "property":
                assert measure == "insured_value"
            if line == "commercial_auto":
                assert measure == "power_units"
            if line == "workers_compensation":
                assert measure == "payroll"
            # The expiring term, where given, is still an estimate.
            expiring = date(e.year - 1, e.month, min(e.day, 28))
            assert all(p.kind != "audited" for p in years if p.period_start == expiring)
    assert set(kinds) == {"audited", "estimated", "not_stated"}
    assert short  # some years were not given


def test_loss_periods_carry_a_valuation_date_shortly_before_the_email() -> None:
    for s in BOOK.submissions:
        received = s.email.received_at.date()
        for p in s.loss_periods:
            assert p.valuation_date is not None
            assert 0 < (received - p.valuation_date).days <= 10


def test_roof_years_are_after_the_building_and_not_always_given() -> None:
    roofs = [(b, s) for s in BOOK.submissions for loc in s.locations for b in loc.buildings]
    assert any(b.roof_year is None for b, _ in roofs)
    for b, s in roofs:
        assert b.roof_year is None or b.year_built <= b.roof_year <= s.effective_date.year


# -- vehicles -------------------------------------------------------------------------------


def test_the_check_digit_follows_the_standard() -> None:
    # The worked example of the North American check digit.
    assert check_digit("1M8GDM9AXKP042788") == "X"
    assert vin_is_valid("1M8GDM9AXKP042788")
    assert [year_code(y) for y in (1980, 2000, 2001, 2009, 2010, 2026, 2027)] == list("AY19ATV")
    assert len(YEAR_CODES) == 30 and not set("IOQUZ0") & set(YEAR_CODES)


def test_every_vin_is_well_formed_and_one_is_planted_wrong() -> None:
    vehicles = [(s, v) for s in BOOK.submissions for v in s.vehicles]
    assert vehicles
    wrong = [(s.reference, v.vin) for s, v in vehicles if not vin_is_valid(v.vin)]
    assert len(wrong) == 1
    ((reference, vin),) = wrong
    assert vin[8] != check_digit(vin) and len(vin) == 17
    assert 24 <= int(reference.rsplit("-", 1)[1]) - 1 < 50
    for s, v in vehicles:
        assert len(v.vin) == 17 and v.vin[:1] == "0"  # our own manufacturer codes
        assert v.vin[9] == year_code(v.model_year)
        assert v.model_year <= s.effective_date.year
    assert len({v.vin for _, v in vehicles}) == len(vehicles)
    ages = {s.effective_date.year - v.model_year for s, v in vehicles}
    assert min(ages) <= 1 and max(ages) >= 8


def test_a_schedule_of_vehicles_matches_its_groups() -> None:
    complete = shorter = 0
    for s in BOOK.submissions:
        if "commercial_auto" not in s.lines:
            assert not s.vehicles and not s.vehicle_groups
            continue
        for g in s.vehicle_groups:
            truck = g.vehicle_type == "trucks_tractors_trailers"
            assert (g.unit is not None) == truck and (g.business_use is not None) == truck
            assert g.garaging_state and len(g.garaging_state) == 2
        if not s.vehicles:
            continue
        listed = Counter((v.vehicle_type, v.truck_size, v.unit) for v in s.vehicles)
        stated: Counter[tuple[str, str | None, str | None]] = Counter()
        for g in s.vehicle_groups:
            stated[(g.vehicle_type, g.truck_size, g.unit)] += g.count
        assert all(listed[k] <= stated[k] for k in listed)
        if listed == stated:
            complete += 1
        else:
            shorter += 1
    assert complete and shorter


# -- underlying -----------------------------------------------------------------------------


def test_every_excess_has_its_underlying_and_attachment_point() -> None:
    lower = 0
    for s in BOOK.submissions:
        cover = s.requested_coverage
        if cover.excess is None:
            assert not s.underlying
            continue
        lines = [u.line for u in s.underlying]
        assert lines[0] == "general_liability"
        assert ("employers_liability" in lines) == ("workers_compensation" in s.lines)
        if "commercial_auto" in s.lines:
            assert "commercial_auto" in lines
        gl = s.underlying[0]
        assert cover.general_liability is not None
        assert gl.limit_each == cover.general_liability.each_occurrence
        layer = next((u for u in s.underlying if u.line == "excess"), None)
        lower += layer is not None
        assert cover.excess.attachment_point == gl.limit_each + (layer.limit_each if layer else 0)
        for u in s.underlying:
            assert u.period_end > u.period_start
            assert u.carrier
    premiums = [u.premium for s in BOOK.submissions for u in s.underlying]
    assert None in premiums and any(p for p in premiums)
    assert lower


# -- named insureds -------------------------------------------------------------------------


def test_every_submission_names_its_first_named_insured() -> None:
    insureds = {i.id: i for i in BOOK.insureds}
    names = {i.legal_name for i in BOOK.insureds}
    scheduled = 0
    relations: Counter[str] = Counter()
    for s in BOOK.submissions:
        first, *more = s.named_insureds
        insured = insureds[s.insured_id]
        assert (first.name, first.relation, first.tax_id) == (
            insured.legal_name,
            "first_named",
            insured.tax_id,
        )
        assert first.under is None
        assert bool(more) == s.named_insured_schedule
        if s.named_insured_schedule:
            scheduled += 1
            assert 2 <= len(more) <= 12
        assert len({n.name for n in s.named_insureds}) == len(s.named_insureds)
        for n in more:
            relations[n.relation] += 1
            assert n.relation != "first_named"
            assert n.name not in names  # no named insured is another insured
            assert n.tax_id is None or n.tax_id.startswith("00-")
            assert n.relation == "parent" or n.under is not None
    assert 0.2 < scheduled / len(BOOK.submissions) < 0.45
    assert {"subsidiary", "affiliate", "trading_name"} <= set(relations)


def test_the_base_name_drops_the_entity_suffix() -> None:
    assert base_name("Copperleaf Grill Group LLC") == "Copperleaf Grill"
    assert base_name("Copperleaf Grill Inc.") == "Copperleaf Grill"


# -- sanctions ------------------------------------------------------------------------------


def _close(a: str, b: str) -> float:
    return SequenceMatcher(None, a.casefold(), b.casefold()).ratio()


def test_one_named_insured_is_close_to_the_sanctions_list() -> None:
    assert 25 <= len(BOOK.sanctions) <= 35
    assert len({e.name for e in BOOK.sanctions}) == len(BOOK.sanctions)
    assert all(e.program.startswith("STL-") for e in BOOK.sanctions)
    near = [
        (s.reference, n.name)
        for s in BOOK.submissions
        for n in s.named_insureds
        for e in BOOK.sanctions
        if _close(n.name, e.name) > 0.8
    ]
    assert len(near) == 1
    ((reference, _),) = near
    (planted,) = [s for s in BOOK.submissions if s.planted == "sanctions_near_match"]
    assert planted.reference == reference and planted.named_insured_schedule
    assert not any(
        _close(n.name, e.name) == 1 for e in BOOK.sanctions for n in planted.named_insureds
    )


# -- the world's tables ---------------------------------------------------------------------


def test_the_factor_table_has_every_line_and_maturity() -> None:
    rows = BOOK.factor_rows
    for line in LINE_ORDER:
        development = sorted(
            (r for r in rows if r.line == line and r.kind == "development"),
            key=lambda r: r.maturity_months or 0,
        )
        assert [r.maturity_months for r in development] == list(range(12, 121, 12))
        factors = [r.factor for r in development]
        assert all(f is not None and f >= 1 for f in factors)
        assert factors == sorted(factors, reverse=True)  # type: ignore[type-var]
        (trend,) = [r for r in rows if r.line == line and r.kind == "loss_trend"]
        assert trend.annual_rate is not None and 0 < trend.annual_rate < 0.2
    exposure = [r for r in rows if r.kind == "exposure_trend"]
    assert exposure and all(r.measure in MONEY_MEASURES and r.annual_rate for r in exposure)


def test_the_outcome_import_covers_the_history() -> None:
    names = {i.id: i.legal_name for i in BOOK.insureds}
    rows: dict[str, list[Any]] = {}
    for row in BOOK.outcome_import:
        rows.setdefault(row.reference, []).append(row)
    quoted = [h for h in BOOK.history if h.quoted_on is not None]
    assert set(rows) == {h.reference for h in quoted}
    split = 0
    for h in quoted:
        quote, ending = rows[h.reference]
        assert (quote.kind, quote.occurred_on) == ("quoted", h.quoted_on)
        assert (ending.kind, ending.occurred_on) == (h.ending, h.ended_on)
        for row in (quote, ending):
            assert row.insured_name == names[h.insured_id]
            assert row.effective_date == h.effective_date
            assert set(row.line_premiums) <= set(h.lines)
        assert quote.premium is not None and quote.premium > 0
        assert (ending.premium is not None) == (h.ending == "bound")
        assert quote.occurred_at == h.quoted_at.time()  # type: ignore[union-attr]
        if quote.line_premiums:
            split += 1
            assert sum(quote.line_premiums.values()) == quote.premium
    assert 0 < split < len(quoted)


def test_the_history_carries_times_of_day() -> None:
    for h in BOOK.history:
        assert h.received_at is not None and h.received_at.date() == h.received_on
        assert (h.quoted_at is None) == (h.quoted_on is None)
        assert h.quoted_at is None or h.quoted_at.date() == h.quoted_on


def _submission(reference: str) -> Submission:
    return next(s for s in BOOK.submissions if s.reference == reference)


def test_the_planted_cases_are_where_the_report_says() -> None:
    """The references the seed and the clearance lane can rely on, for the default seed."""
    planted = {s.planted: s.reference for s in BOOK.submissions if s.planted}
    assert planted["second_wholesaler"] == "SUB-2026-00051"
    assert planted["other_retailer"] == "SUB-2026-00052"
    assert planted["sanctions_near_match"] == "SUB-2026-00032"
    bad = [
        s.reference for s in BOOK.submissions if any(not vin_is_valid(v.vin) for v in s.vehicles)
    ]
    assert bad == ["SUB-2026-00027"]
    assert _submission("SUB-2026-00051").planted_with == _submission("SUB-2026-00025").id
    assert _submission("SUB-2026-00052").planted_with == _submission("SUB-2026-00026").id


def test_no_retailer_shares_its_wholesalers_name() -> None:
    names = {b.id: b.name for b in BOOK.brokers}
    for s in BOOK.submissions:
        if s.retail_broker_id is not None:
            assert names[s.retail_broker_id].split(" ")[0] != names[s.broker_id].split(" ")[0]


def test_every_listed_vehicle_has_a_make_and_its_number_stays_invented() -> None:
    vehicles = [v for s in BOOK.submissions for v in s.vehicles]
    assert all(v.make for v in vehicles)
    assert any(v.model is None for v in vehicles) and any(v.model for v in vehicles)
    trailers = {v.make for v in vehicles if v.unit == "trailer"}
    tractors = {v.make for v in vehicles if v.unit == "tractor"}
    assert not trailers & tractors  # drawn by the kind of vehicle
    assert all(v.vin[:1] == "0" for v in vehicles)  # our own manufacturer codes, as before
    again = generate(as_of=AS_OF, count=50)  # as BOOK
    assert [(v.vin, v.make, v.model) for s in again.submissions for v in s.vehicles] == [
        (v.vin, v.make, v.model) for v in vehicles
    ]


def test_renewals_say_an_expiring_premium_for_every_line_in_the_email() -> None:
    """0.7.0 (depth contract T7): every line of a renewal has its expiring premium, said in
    the broker's email; some new business has none, so the plain average is exercised."""
    renewals = [s for s in BOOK.submissions if s.planted == "renewal"]
    assert renewals
    for s in renewals:
        for line in s.lines:
            block = getattr(s.requested_coverage, line)
            assert block is not None and block.expiring_premium is not None, (s.reference, line)
            assert f"${block.expiring_premium:,.0f}" in s.email.body
        assert "The expiring premium is" in s.email.body
    without = [
        s
        for s in BOOK.submissions
        if not any(
            (b := getattr(s.requested_coverage, x)) is not None and b.expiring_premium
            for x in s.lines
        )
    ]
    assert without and all("expiring premium" not in s.email.body for s in without)
