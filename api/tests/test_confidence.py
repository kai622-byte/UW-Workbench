"""A reading's confidence: the average over its values, with the doubtful ones counted."""

from decimal import Decimal

from app.extraction.confidence import summarise


def test_the_average_and_the_values_below_seventy_percent() -> None:
    summary = summarise([Decimal("0.95"), Decimal("0.9"), 0.4])
    assert summary is not None
    assert summary.average == Decimal("0.750")
    assert summary.values == 3
    assert summary.low == 1


def test_seventy_percent_itself_is_not_low() -> None:
    summary = summarise([Decimal("0.700")])
    assert summary is not None and summary.low == 0


def test_nothing_read_has_no_confidence() -> None:
    assert summarise([]) is None
