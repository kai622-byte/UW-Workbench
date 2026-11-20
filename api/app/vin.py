"""A vehicle identification number: whether it is well formed, and the model year its tenth
character gives (exposure research 6.2).

The check digit and the year code follow the published North American standard for the
17-character number. Nothing else of the vehicle is read from it.
"""

from __future__ import annotations

import re

_VALID = re.compile(r"^[A-HJ-NPR-Z0-9]{17}$")  # I, O and Q are never used
_VALUES = {
    **{str(d): d for d in range(10)},
    **dict(zip("ABCDEFGH", range(1, 9), strict=True)),
    **dict(zip("JKLMN", range(1, 6), strict=True)),
    "P": 7,
    "R": 9,
    **dict(zip("STUVWXYZ", range(2, 10), strict=True)),
}
_WEIGHTS = (8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2)
# The tenth character's years from 1980; each repeats thirty years later.
_YEAR_CODES = "ABCDEFGHJKLMNPRSTVWXY123456789"


def normalise(vin: str) -> str:
    return re.sub(r"[\s-]+", "", vin).upper()


def check_digit(vin: str) -> str:
    total = sum(_VALUES[c] * w for c, w in zip(vin, _WEIGHTS, strict=True))
    remainder = total % 11
    return "X" if remainder == 10 else str(remainder)


def is_well_formed(vin: str) -> bool:
    """17 allowed characters and a ninth character that matches the check digit."""
    vin = normalise(vin)
    return bool(_VALID.match(vin)) and vin[8] == check_digit(vin)


def model_year(vin: str, not_after: int) -> int | None:
    """The model year the tenth character gives, or None when the number is not well
    formed. Where the character allows two years, the later one that is not after
    `not_after` (the year after the effective date's, so next year's models read right:
    exposure research 6.2 as the owner changed it on 20 November 2026)."""
    vin = normalise(vin)
    if not is_well_formed(vin) or vin[9] not in _YEAR_CODES:
        return None
    first = 1980 + _YEAR_CODES.index(vin[9])
    later = first + 30
    return later if later <= not_after else first
