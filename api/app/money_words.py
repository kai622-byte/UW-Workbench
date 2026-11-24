"""An amount of money in words a person reads (the owner, 23 November 2026): a million or
more in millions ("$5M", "$1.25M", "$14.375M"), not with all the zeros, the same as the
screens' `formatMoney`. Only an exact shortening is written: an amount that needs more
than three places of millions keeps its digits, since a sentence worded from it must
still say exactly what its source says. A premium as reported is never written here.
"""

from __future__ import annotations

from decimal import Decimal

MILLION = Decimal(1_000_000)
BILLION = 1000 * MILLION
_PLACES = Decimal("0.001")


def _scaled(amount: Decimal, scale: Decimal, word: str) -> str | None:
    scaled = amount / scale
    if scaled != scaled.quantize(_PLACES):
        return None
    return f"${scaled.normalize():,f}{word}"


def in_millions(amount: Decimal) -> str | None:
    """`amount` (a million or more and under a billion, unsigned) as "$X.XXXM", or None if
    it is outside that or the shortening would not be exact."""
    if not MILLION <= amount < BILLION:
        return None
    return _scaled(amount, MILLION, "M")


def dollars(value: Decimal | int | str) -> str:
    """ "$1,250", "$1,250.50", "$5M", "$1.25M", "-$2M", "$2.5B"."""
    amount = Decimal(str(value))
    sign, amount = ("-", -amount) if amount < 0 else ("", amount)
    short = _scaled(amount, BILLION, "B") if amount >= BILLION else in_millions(amount)
    if short is not None:
        return sign + short
    if amount == amount.to_integral_value():
        return f"{sign}${amount:,.0f}"
    return f"{sign}${amount:,.2f}"
