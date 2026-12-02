"""Why a vehicle needs a look: its group's truck size and a high-value make or model."""

from __future__ import annotations

import pytest
from app.enums import TruckSize, VehicleType
from app.models import Vehicle, VehicleGroup
from app.risk import vehicle_attention
from app.risk.vehicle_attention import EXTRA_HEAVY, HEAVY, HIGH_VALUE, high_value, reasons


@pytest.mark.parametrize(
    ("make", "model"),
    [
        ("FERRARI", None),
        ("Ferrari", "Roma"),
        ("Rolls Royce", "Ghost"),
        ("rolls-royce", "Cullinan"),
        ("Aston Martin", "DB12"),
        ("Porsche", "Cayenne"),
        ("Mercedes-Benz", "S 580"),
        ("Mercedes-Benz", "S580 4MATIC"),
        ("Mercedes", "S-Class"),
        ("Mercedes Benz", "S Class"),
        ("Benz", "S550"),
        ("Mercedes-Benz", "Maybach S 680"),
        ("Mercedes-Benz", "AMG GT 63"),
        ("Mercedes-Benz", "G 550"),
        ("Mercedes-Benz", "G-Class"),
        ("Mercedes-Benz", "SL 55"),
        ("BMW", "750i xDrive"),
        ("BMW", "7 Series"),
        ("BMW", "M850i"),
        ("BMW", "i7"),
        ("BMW", "M8"),
        ("Audi", "A8 L"),
        ("Audi", "RS 6 Avant"),
        ("Audi", "e-tron GT"),
        ("Audi", "R8"),
        ("Land Rover", "Range Rover Sport"),
        ("Land Rover", "Range Rover"),
        ("Lexus", "LX 600"),
        ("Lexus", "LS 500"),
        ("Tesla", "Model S"),
        ("Tesla", "Model X Plaid"),
        ("Chevrolet", "Corvette Stingray"),
        ("Nissan", "GT-R"),
        ("Acura", "NSX"),
        ("Ford", "GT"),
        ("Ford", "gt"),
        ("Dodge", "Viper"),
        ("Cadillac", "Escalade ESV"),
    ],
)
def test_a_high_value_make_or_model_is_on_the_list(make: str, model: str | None) -> None:
    assert high_value(make, model)


@pytest.mark.parametrize(
    ("make", "model"),
    [
        (None, "S 580"),
        ("", "Roma"),
        ("Mercedes-Benz", "Sprinter 2500"),
        ("Mercedes-Benz", "C 300"),
        ("Mercedes-Benz", "GLE 350"),
        ("Mercedes-Benz", "SLK 250"),
        ("Mercedes-Benz", None),
        ("BMW", "330i"),
        ("BMW", "X5"),
        ("Audi", "A4"),
        ("Audi", "Q5"),
        ("Land Rover", "Discovery"),
        ("Land Rover", "Range Rover Evoque"),
        ("Lexus", "RX 350"),
        ("Tesla", "Model 3"),
        ("Tesla", "Model Y"),
        ("Chevrolet", "Silverado 1500"),
        ("Ford", "Mustang"),
        ("Ford", "Mustang GT"),
        ("Ford", "F-150"),
        ("Ford", "GT500"),
        ("Dodge", "Ram 2500"),
        ("Cadillac", "CT5"),
        ("Toyota", "Camry"),
        ("Kenworth", "T680"),
    ],
)
def test_an_ordinary_make_or_model_is_not(make: str | None, model: str | None) -> None:
    assert not high_value(make, model)


def _vehicle(make: str | None = None, model: str | None = None) -> Vehicle:
    return Vehicle(vin="0" * 17, make=make, model=model)


def _trucks(size: TruckSize | None) -> VehicleGroup:
    return VehicleGroup(vehicle_type=VehicleType.TRUCKS_TRACTORS_TRAILERS, truck_size=size)


def test_a_trucks_size_comes_only_from_its_group() -> None:
    assert reasons(_vehicle("Kenworth"), _trucks(TruckSize.EXTRA_HEAVY)) == [EXTRA_HEAVY]
    assert reasons(_vehicle("Kenworth"), _trucks(TruckSize.HEAVY)) == [HEAVY]
    assert reasons(_vehicle("Kenworth"), _trucks(TruckSize.MEDIUM)) == []
    assert reasons(_vehicle("Kenworth"), _trucks(None)) == []
    assert reasons(_vehicle("Kenworth"), None) == []


def test_a_high_value_make_counts_in_any_group_and_reasons_keep_their_order() -> None:
    assert reasons(_vehicle("Ferrari"), None) == [HIGH_VALUE]
    passenger = VehicleGroup(vehicle_type=VehicleType.PRIVATE_PASSENGER)
    assert reasons(_vehicle("Bentley", "Bentayga"), passenger) == [HIGH_VALUE]
    both = reasons(_vehicle("Mercedes-Benz", "G 63"), _trucks(TruckSize.EXTRA_HEAVY))
    assert both == [EXTRA_HEAVY, HIGH_VALUE]


def test_a_row_ranks_by_its_best_reason_then_by_its_checks() -> None:
    rank = vehicle_attention.rank
    assert rank([EXTRA_HEAVY], []) < rank([HEAVY], []) < rank([HIGH_VALUE], ["flag"])
    assert rank([HEAVY, HIGH_VALUE], []) == rank([HEAVY], [])
    assert rank([HIGH_VALUE], []) < rank([], ["flag"]) < rank([], [])
