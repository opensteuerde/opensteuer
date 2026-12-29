"""Facts about cars of a business that are also used privately or for commuting. Not a node module.

Kept free of node imports because the asset register needs `private_use_blocks_7g`.
Keys: `src.<id>.eur_cars` cars with the keys `src.<id>.eur_car_<n>_*`. See
docs/engine/e3k-business-leftovers.md.
"""

from __future__ import annotations

from steuerkern.engine import Calc
from steuerkern.nodes._common import whole_number

MAX_CARS = 20
MAX_CAR_ASSETS = 100
MAX_CAR_KM = 200_000
METHODS = ("flat", "logbook", "estimate")


def car_count(c: Calc, sid: str, *, required: bool = False) -> int:
    return whole_number(c, f"src.{sid}.eur_cars", MAX_CARS, required=required)


def has_business_vehicle(c: Calc, sid: str) -> bool:
    count = whole_number(c, f"src.{sid}.eur_assets", MAX_CAR_ASSETS)
    return c.text(f"src.{sid}.eur_vehicle", "none") == "business" or any(
        c.text(f"src.{sid}.eur_asset_{n}_kind") == "vehicle" for n in range(1, count + 1)
    )


def car_method(c: Calc, sid: str, n: int) -> str:
    method = c.text(f"src.{sid}.eur_car_{n}_method")
    if method not in METHODS:
        raise c.unsupported(
            "unknown_choice", f"Source {sid}, car {n}: unknown method", f"src.{sid}.eur_car_{n}_method"
        )
    return method


def car_asset(c: Calc, sid: str, n: int) -> int:
    """Number of the car in the asset register, 0 for a leased or rented car."""
    return whole_number(c, f"src.{sid}.eur_car_{n}_asset", MAX_CAR_ASSETS, required=True)


def car_kilometres(c: Calc, sid: str, n: int) -> tuple[int, int]:
    """All kilometres of the year and the private ones."""
    driven = whole_number(c, f"src.{sid}.eur_car_{n}_total_km", MAX_CAR_KM, required=True)
    private = whole_number(c, f"src.{sid}.eur_car_{n}_private_km", MAX_CAR_KM, required=True)
    if driven == 0 or private > driven:
        raise c.unsupported(
            "car_kilometres_contradict",
            f"Source {sid}, car {n}: the private kilometres exceed all kilometres",
            f"src.{sid}.eur_car_{n}_private_km",
        )
    return driven, private


def private_use_blocks_7g(c: Calc, sid: str, asset: int) -> bool:
    """§ 7g needs at least 90 percent business use; without a logbook it is not proven."""
    limit = c.param_number("business.investment_max_private_percent")
    for n in range(1, car_count(c, sid) + 1):
        if car_asset(c, sid, n) != asset:
            continue
        if whole_number(c, f"src.{sid}.eur_car_{n}_private_months", 12, required=True) == 0:
            continue
        if car_method(c, sid, n) != "logbook":
            return True
        driven, private = car_kilometres(c, sid, n)
        if private * 100 > limit * driven:
            return True
    return False
