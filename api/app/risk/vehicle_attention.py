"""Why a vehicle on the list needs a look: a heavy or extra heavy truck by its group's size,
or a high-value make or model.

The makes and models below are a starting list held in code. They say only "look at
this": they price nothing, grade nothing, and no rule or score reads them. A make or model
is compared in lower case with punctuation and spaces left out; a model pattern is a
regular expression matched from the start of the model so written.
"""

from __future__ import annotations

import re

from app.enums import TruckSize
from app.models import Vehicle, VehicleGroup

EXTRA_HEAVY = "Extra heavy truck"
HEAVY = "Heavy truck"
HIGH_VALUE = "High-value make or model"

ORDER = (EXTRA_HEAVY, HEAVY, HIGH_VALUE)
"""The reasons in the order they are listed, and the order the vehicle list ranks by."""

EVERY_MODEL = (
    "Ferrari",
    "Lamborghini",
    "McLaren",
    "Bentley",
    "Rolls-Royce",
    "Aston Martin",
    "Maserati",
    "Bugatti",
    "Lotus",
    "Maybach",
    "Porsche",
    "Lucid",
)

NAMED_MODELS: dict[str, tuple[str, ...]] = {
    "Mercedes-Benz": (
        r"sclass",
        r"s\d{2,3}",
        r".*maybach",
        r".*amggt",
        r"gclass",
        r"g\d{2,3}",
        r"sl(\d|class|$)",
    ),
    "BMW": (r"7series", r"7\d{2}", r"8series", r"8\d{2}", r"i7", r"m8"),
    "Audi": (r"a8", r"s8", r"r8", r"rs", r".*etrongt"),
    "Land Rover": (r"rangerover(?!evoque)",),
    "Lexus": (r"ls(\d|$)", r"lc(\d|$)", r"lx(\d|$)"),
    "Tesla": (r"models", r"modelx", r"[sx]$"),
    "Chevrolet": (r".*corvette",),
    "Nissan": (r"gtr",),
    "Acura": (r"nsx",),
    "Ford": (r"gt$",),
    "Dodge": (r".*viper",),
    "Cadillac": (r".*escalade",),
}

MAKE_ALSO_WRITTEN = {
    "Mercedes": "Mercedes-Benz",
    "Benz": "Mercedes-Benz",
}


def _plain(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


_EVERY = {_plain(make) for make in EVERY_MODEL}
_NAMED = {
    _plain(make): [re.compile(pattern) for pattern in patterns]
    for make, patterns in NAMED_MODELS.items()
}
_ALSO = {_plain(written): _plain(make) for written, make in MAKE_ALSO_WRITTEN.items()}


def high_value(make: str | None, model: str | None) -> bool:
    """Whether the make, or the make and model, is on the list. No make, no match."""
    if not make:
        return False
    plain = _plain(make)
    plain = _ALSO.get(plain, plain)
    if plain in _EVERY:
        return True
    if not model or plain not in _NAMED:
        return False
    written = _plain(model)
    return any(pattern.match(written) for pattern in _NAMED[plain])


def reasons(vehicle: Vehicle, group: VehicleGroup | None) -> list[str]:
    """Why the vehicle needs a look, in the order of `ORDER`. A vehicle in no group has no
    known size, so it is never taken for a truck of either size."""
    found: list[str] = []
    size = group.truck_size if group is not None else None
    if size == TruckSize.EXTRA_HEAVY:
        found.append(EXTRA_HEAVY)
    elif size == TruckSize.HEAVY:
        found.append(HEAVY)
    if high_value(vehicle.make, vehicle.model):
        found.append(HIGH_VALUE)
    return found


def rank(attention: list[str], checks: list[str]) -> int:
    """Where a row stands in the list: its best reason, then a row with a flagged value,
    then the rest."""
    if attention:
        return min(ORDER.index(reason) for reason in attention)
    return len(ORDER) if checks else len(ORDER) + 1
