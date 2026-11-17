from collections import Counter
from datetime import date, timedelta

import pytest
from uw_synth import Dataset, generate, vocab

AS_OF = date(2026, 11, 16)


def test_same_seed_gives_identical_output() -> None:
    first = generate(seed=7, as_of=AS_OF, count=20).model_dump_json()
    second = generate(seed=7, as_of=AS_OF, count=20).model_dump_json()
    assert first == second


def test_different_seed_gives_different_output() -> None:
    assert generate(seed=7, as_of=AS_OF, count=5) != generate(seed=8, as_of=AS_OF, count=5)


def test_round_trips_through_json() -> None:
    dataset = generate(seed=7, as_of=AS_OF, count=10)
    assert Dataset.model_validate_json(dataset.model_dump_json()) == dataset


def test_dataset_is_internally_consistent() -> None:
    dataset = generate(as_of=AS_OF, count=50)
    assert len(dataset.submissions) == 50
    insured_ids = {i.id for i in dataset.insureds}
    producers = {p.id: b.id for b in dataset.brokers for p in b.producers}
    assert len({s.reference for s in dataset.submissions}) == 50
    # Every insured has its own name: clearance finds only the repeats planted on purpose.
    assert len({i.legal_name for i in dataset.insureds}) == len(dataset.insureds)

    lines_seen: set[str] = set()
    for s in dataset.submissions:
        lines_seen.update(s.lines)
        assert s.insured_id in insured_ids
        assert producers[s.producer_id] == s.broker_id
        assert s.effective_date > dataset.as_of
        assert s.email.received_at.date() < dataset.as_of
        assert s.locations
        assert all(loc.buildings for loc in s.locations) == ("property" in s.lines)
        cover = s.requested_coverage
        for line in ("general_liability", "commercial_auto", "workers_compensation", "excess",
                     "property"):  # fmt: skip
            block = getattr(cover, line)
            assert (block is not None) == (line in s.lines)
            assert block is None or len(block.governing_state) == 2
        assert bool(s.liability_exposures) == ("general_liability" in s.lines)
        assert bool(s.vehicle_groups) == ("commercial_auto" in s.lines)
        for group in s.vehicle_groups:
            assert group.count > 0
            assert (group.truck_size is not None) == (
                group.vehicle_type == "trucks_tractors_trailers"
            )
        assert {p.line for p in s.loss_periods} <= set(s.lines)
        covered = {(p.line, p.period_start) for p in s.loss_periods}
        for loc in s.locations:
            for b in loc.buildings:
                assert 1 <= b.protection_class <= 10
                assert b.building_value > 0
        for loss in s.losses:
            assert loss.line in s.lines and loss.line != "excess"
            # A claim is known only for a year a loss run covers.
            assert (loss.line, loss.policy_period_start) in covered
            assert loss.date_of_loss < dataset.as_of
            assert (loss.reserved == 0) == (loss.status == "closed") or loss.status == "open"
    assert lines_seen == {
        "general_liability", "commercial_auto", "workers_compensation", "excess", "property"
    }  # fmt: skip


def test_sic_codes_come_from_the_owners_mapping() -> None:
    dataset = generate(as_of=AS_OF, count=50)
    codes = {code for sub in vocab.SUB_INDUSTRIES for code in sub.sic_codes}
    assert len(codes) == 40 and len(vocab.SUB_INDUSTRIES) == 15
    given = [i.sic_code for i in dataset.insureds]
    assert all(code in codes or code in (None, vocab.UNMAPPED_SIC) for code in given)
    # A few need information: no code, or one the guide does not map.
    assert None in given and vocab.UNMAPPED_SIC in given


@pytest.mark.parametrize("seed", [20261114, 3, 9, 18])
def test_clearance_cases_are_planted(seed: int) -> None:
    dataset = generate(seed=seed, as_of=AS_OF, count=50)
    by_id = {s.id: s for s in dataset.submissions}
    history = {h.id: h for h in dataset.history}
    planted = [s for s in dataset.submissions if s.planted]
    assert sorted(str(s.planted) for s in planted) == [
        "competing_broker", "duplicate", "renewal", "renewal"
    ]  # fmt: skip
    for s in planted:
        if s.planted == "renewal":
            assert s.planted_with is not None
            earlier = history[s.planted_with]
            assert earlier.ending == "bound" and earlier.insured_id == s.insured_id
            assert s.effective_date == earlier.effective_date.replace(
                year=earlier.effective_date.year + 1
            )
        else:
            assert s.planted_with is not None
            other = by_id[s.planted_with]
            assert other.insured_id == s.insured_id
            assert (other.broker_id == s.broker_id) == (s.planted == "duplicate")
            # What clearance looks for: overlapping lines, effective dates within 60 days.
            assert set(other.lines) & set(s.lines)
            assert abs((s.effective_date - other.effective_date).days) <= 60


@pytest.mark.parametrize("seed", [20261114, 2, 4, 14])
def test_the_history_gives_three_or_four_brokers_enough_quotes(seed: int) -> None:
    """About 600 closed submissions over 36 months across 8 brokers of uneven size, so that
    3 or 4 brokers pass ten quotes in 24 months and the rest do not (contract section 8)."""
    dataset = generate(seed=seed, as_of=AS_OF, count=50)
    assert len(dataset.history) == 600
    assert all(AS_OF - timedelta(days=36 * 31) <= h.received_on < AS_OF for h in dataset.history)
    since = AS_OF - timedelta(days=730)
    quotes = Counter(h.broker_id for h in dataset.history if h.quoted_on and h.quoted_on >= since)
    assert len(quotes) <= 8
    assert sum(1 for n in quotes.values() if n >= 10) in (3, 4)
    for h in dataset.history:
        assert (h.quoted_on is not None) == (h.ending in ("bound", "lost")) or (
            h.ending == "withdrawn"
        )
        assert h.ending != "declined" or h.quoted_on is None
    quoted = sum(1 for h in dataset.history if h.quoted_on)
    bound = sum(1 for h in dataset.history if h.ending == "bound")
    assert 0.15 < quoted / 600 < 0.3 and 0.3 < bound / quoted < 0.5


def test_invented_identifiers_cannot_be_real() -> None:
    dataset = generate(as_of=AS_OF, count=50)
    assert all(i.tax_id.startswith("00-") for i in dataset.insureds)
    assert all(b.email_domain.endswith(".example") for b in dataset.brokers)


def test_the_sub_industries_are_the_owners() -> None:
    """The generator's classes and codes are the ones in the owner's workbook."""
    from uw_synth.inputs import industry_key
    from uw_synth.inputs.derive import read_mapping

    mapping = {m.sic_code: m.industry.key for m in read_mapping()}
    generated = {code: sub.key for sub in vocab.SUB_INDUSTRIES for code in sub.sic_codes}
    assert generated == mapping
    assert all(sub.key == industry_key(sub.name) for sub in vocab.SUB_INDUSTRIES)


@pytest.mark.parametrize("seed", range(1, 25))
def test_any_seed_generates(seed: int) -> None:
    """Leap days and every other date the generator draws stay valid for any seed."""
    dataset = generate(seed=seed, as_of=AS_OF, count=50)
    assert all(s.expiration_date > s.effective_date for s in dataset.submissions)
