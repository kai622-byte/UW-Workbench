import io
import re
from collections import Counter
from datetime import date, timedelta

import pytest
from openpyxl import load_workbook
from pypdf import PdfReader
from uw_synth import Dataset, generate, vocab
from uw_synth.documents import LOSS_RUN_LAYOUTS, cycled_variant, render_documents
from uw_synth.inputs.derive import read_playbook
from uw_synth.inputs.playbook_key import KEY, LookFor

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
    # The book, then the two planted wholesale cases (generator 0.6.0) and the four
    # clearance cases (0.6.1).
    assert len(dataset.submissions) == 56
    insured_ids = {i.id for i in dataset.insureds}
    producers = {p.id: b.id for b in dataset.brokers for p in b.producers}
    assert len({s.reference for s in dataset.submissions}) == 56
    assert len({s.id for s in dataset.submissions}) == 56
    assert len({s.email.message_id for s in dataset.submissions}) == 56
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
        classes = [e for e in s.exposures if e.line == "general_liability" and e.class_code]
        assert bool(classes) == ("general_liability" in s.lines)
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
        "broker_of_record_letter", "broker_of_record_letter", "clearance_lapse",
        "competing_broker", "duplicate", "other_retailer", "renewal", "renewal",
        "sanctions_near_match", "second_wholesaler", "too_early",
    ]  # fmt: skip
    for s in planted:
        if s.planted in ("sanctions_near_match", "too_early", "clearance_lapse"):
            assert s.planted_with is None
        elif s.planted == "renewal":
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


PLANTED_TEXT = "Visitor assaulted in parking lot; gate broken"


def _planted(dataset: Dataset) -> list[tuple[int, str]]:
    return [
        (index, s.planted_claim) for index, s in enumerate(dataset.submissions) if s.planted_claim
    ]


def test_one_claim_is_planted_for_the_habitational_look_for() -> None:
    dataset = generate(as_of=AS_OF, count=50)
    planted = _planted(dataset)
    assert len(planted) == 1
    index, number = planted[0]
    submission = dataset.submissions[index]
    insured = next(i for i in dataset.insureds if i.id == submission.insured_id)
    subs = {sub.profile.naics: sub.key for sub in vocab.SUB_INDUSTRIES}
    assert subs[insured.industry_code] == "habitational"
    assert "general_liability" in submission.lines
    claim = next(loss for loss in submission.losses if loss.claim_number == number)
    assert claim.line == "general_liability" and claim.description == PLANTED_TEXT
    assert submission.planted_claim_passage is not None
    assert isinstance(KEY[submission.planted_claim_passage], LookFor)
    (cell,) = [c for c in read_playbook() if c.locator == submission.planted_claim_passage]
    assert (cell.sub_industry, cell.column) == ("Habitational", "General Liability")
    # Past the 24 submissions the accuracy evaluation renders, so no recording changes.
    assert 24 <= index < 50
    assert _planted(generate(as_of=AS_OF, count=24)) == []
    # Only the planted text is new: the rest of the book is as before.
    assert sum(1 for s in dataset.submissions for loss in s.losses
               if loss.description == PLANTED_TEXT) == 1  # fmt: skip


@pytest.mark.parametrize("layout", LOSS_RUN_LAYOUTS)
def test_the_planted_claim_is_printed_on_the_loss_run(layout: str) -> None:
    dataset = generate(as_of=AS_OF, count=50)
    ((index, _),) = _planted(dataset)
    variant = cycled_variant(0).model_copy(update={"loss_run": layout})
    (loss_run,) = [
        d for d in render_documents(dataset, dataset.submissions[index], variant)
        if d.kind == "loss_run"
    ]  # fmt: skip
    if loss_run.content_type == "application/pdf":
        pages = PdfReader(io.BytesIO(loss_run.data)).pages
        text = re.sub(r"\s+", " ", " ".join(p.extract_text() for p in pages))
    else:
        workbook = load_workbook(io.BytesIO(loss_run.data))
        text = " ".join(str(c) for ws in workbook for row in ws.iter_rows(values_only=True)
                        for c in row)  # fmt: skip
    assert PLANTED_TEXT in text


def test_the_planted_claim_is_the_same_on_every_run() -> None:
    first, second = generate(as_of=AS_OF, count=50), generate(as_of=AS_OF, count=50)
    assert first.model_dump_json() == second.model_dump_json()
    assert _planted(first) == _planted(second) == _planted(generate(as_of=AS_OF, count=91))
