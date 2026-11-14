from datetime import date

from uw_synth import Dataset, generate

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
    assert len({i.legal_name for i in dataset.insureds}) == 50

    lines_seen: set[str] = set()
    for s in dataset.submissions:
        lines_seen.update(s.lines)
        assert s.insured_id in insured_ids
        assert producers[s.producer_id] == s.broker_id
        assert s.effective_date > dataset.as_of
        assert s.email.received_at.date() < dataset.as_of
        assert s.locations and all(loc.buildings for loc in s.locations)
        assert (s.requested_coverage.property is not None) == ("property" in s.lines)
        assert bool(s.liability_exposures) == ("general_liability" in s.lines)
        for loc in s.locations:
            for b in loc.buildings:
                assert 1 <= b.protection_class <= 10
                assert b.building_value > 0
        for loss in s.losses:
            assert loss.line in s.lines
            assert loss.date_of_loss < dataset.as_of
            assert (loss.reserved == 0) == (loss.status == "closed") or loss.status == "open"
    assert lines_seen == {"property", "general_liability"}


def test_invented_identifiers_cannot_be_real() -> None:
    dataset = generate(as_of=AS_OF, count=50)
    assert all(i.tax_id.startswith("00-") for i in dataset.insureds)
    assert all(b.email_domain.endswith(".example") for b in dataset.brokers)
