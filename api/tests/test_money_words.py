"""Money in words (the owner, 23 November 2026): a million or more in millions, exactly."""

from decimal import Decimal
from typing import Any

from app.money_words import dollars, in_millions
from app.risk import summary


def test_a_million_or_more_is_written_in_millions_not_with_all_the_zeros() -> None:
    assert dollars(Decimal("5000000")) == "$5M"
    assert dollars("1250000.00") == "$1.25M"
    assert dollars(14_375_000) == "$14.375M"
    assert dollars(Decimal("-2000000")) == "-$2M"
    assert dollars(2_500_000_000) == "$2.5B"


def test_under_a_million_or_not_exact_keeps_its_digits() -> None:
    assert dollars(999_999) == "$999,999"
    assert dollars("1500.5") == "$1,500.50"
    # Three places of millions would round it: the digits stay, so nothing is rounded.
    assert dollars(1_234_567) == "$1,234,567"
    assert in_millions(Decimal(1_234_567)) is None
    assert in_millions(Decimal(2_000_000_000)) is None


def test_a_summary_sentence_is_shown_in_millions_and_still_reads_as_its_source() -> None:
    cited = [("Total insured value", "$14,375,000"), ("Annual revenue", "$1,234,567")]
    text = (
        "The total insured value is $14,375,000, revenue $1,234,567, a limit of $5 million,"
        " written 3 March 2024."
    )
    shown = summary.in_millions_text(text, cited)
    assert shown == (
        "The total insured value is $14.375M, revenue $1,234,567, a limit of $5 million,"
        " written 3 March 2024."
    )
    # The check reads the shortened figure as the same value as its source.
    sources = summary.Sources()
    tiv = sources.add("F", "fact", "Total insured value", "$14,375,000")
    assert summary.why_dropped({"text": "The TIV is $14.375M.", "cites": [tiv.id]}, sources) is None


def test_a_kept_summary_is_read_in_millions_with_its_numbers_where_they_now_stand() -> None:
    text = "Revenue is $4,600,000."
    sections: dict[str, Any] = {
        "sources": {"F1": {"label": "Annual revenue", "text": "$4,600,000"}},
        "opening": [{"text": text, "cites": ["F1"], "numbers": [{"start": 11, "end": 21}]}],
        "lines": [],
        "missing": [],
    }
    shown = summary.with_numbers(sections)["opening"][0]
    assert shown["text"] == "Revenue is $4.6M."
    assert shown["numbers"] == [{"start": 11, "end": 16}]
    # The stored sections are left as the model wrote them.
    assert sections["opening"][0]["text"] == text
