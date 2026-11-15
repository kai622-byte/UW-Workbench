"""How sure a reading was of the values it read, as one figure.

Each value carries a confidence from 0 to 1: the provider's own, lowered by the
checks where they found a problem (`checks.check_result`, `reading.judge`). A
reading's confidence is the average over its values, shown with how many fell
below `LOW`, because an average can hide a few doubtful values.

This is the reading's own estimate, not measured accuracy; the accuracy report
(`make eval`) measures that against labelled documents.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

LOW = Decimal("0.700")


@dataclass(frozen=True)
class Summary:
    average: Decimal
    values: int
    low: int


def summarise(confidences: Iterable[Decimal | float]) -> Summary | None:
    """None when there is nothing to summarise."""
    items = [Decimal(str(c)) for c in confidences]
    if not items:
        return None
    average = (sum(items, Decimal(0)) / len(items)).quantize(Decimal("0.001"), ROUND_HALF_UP)
    return Summary(average=average, values=len(items), low=sum(1 for c in items if c < LOW))
