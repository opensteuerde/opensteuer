"""Business cars that are also driven privately or to the business (§ 6 Abs. 1 Nr. 4 Satz 1 to 3, § 4 Abs. 5
Satz 1 Nr. 6 EStG) and the VAT on the private use (§ 3 Abs. 9a UStG, UStAE 15.23).

All running costs, the depreciation and the interest are deducted in full elsewhere. This module gives what is
added again: the value of the private use, the part of the costs that falls on commuting and family trips (the
commuting allowance is deducted instead) and the VAT on the private use. See
docs/engine/e3k-business-leftovers.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, ab_euro, geteilt_durch, kaufmaennisch_cent
from steuerkern.nodes._business_cars import (
    MAX_CAR_KM,
    car_asset,
    car_count,
    car_kilometres,
    car_method,
    has_business_vehicle,
)
from steuerkern.nodes._common import MONTHS_PER_YEAR, ZERO, fraction_of, table, total, whole_number
from steuerkern.nodes.assets import AssetYear, asset_years, money

FUELS = ("combustion", "electric", "plugin")
MAX_FAMILY_TRIPS = 366
ROUNDING = kaufmaennisch_cent(
    "§ 6 Abs. 1 Nr. 4 EStG: no rounding prescribed, commercial rounding to the cent"
)


@dataclass(frozen=True, slots=True)
class CarValue:
    """What one car adds to the profit."""

    private: Euro
    cut: Euro  # costs of commuting and family trips
    capped: bool = False


@dataclass(frozen=True, slots=True)
class Car:
    number: int
    method: str
    list_price: Euro
    reduced_price: Euro  # list price that counts, before it is cut to full 100 EUR
    share: tuple[Decimal, Decimal]  # part of depreciation and lease that counts (numerator, denominator)
    private_months: int
    commute_months: int
    commute_km: int  # distance
    family_trips: int
    family_km: int  # distance
    running: Euro  # running costs and interest
    lease: Euro
    asset: AssetYear | None
    asset_number: int


def commutes_by_car(c: Calc, sid: str) -> bool:
    """Trips between home and business with a business vehicle; asked as soon as both exist."""
    days = f"src.{sid}.eur_commute_days"
    if not c.has_fact(days) or c.number(days) == 0 or not has_business_vehicle(c, sid):
        return False
    return c.flag(f"src.{sid}.eur_commute_business_car")


def family_trips_by_car(c: Calc, sid: str) -> bool:
    if not c.flag(f"src.{sid}.double_household", False) or not has_business_vehicle(c, sid):
        return False
    return c.flag(f"src.{sid}.eur_family_business_car")


def _latest(rows: dict[str, str], key: int) -> Decimal | None:
    """Value of the last row that starts at or before `key`."""
    first = max((int(row) for row in rows if int(row) <= key), default=None)
    return None if first is None else Decimal(rows[str(first)])


def _reduced_price(c: Calc, sid: str, n: int, price: Euro) -> Euro:
    """List price that counts for an electric or plug-in hybrid car (§ 6 Abs. 1 Nr. 4 Satz 2 Nr. 1 to 5)."""
    fuel = c.text(f"src.{sid}.eur_car_{n}_fuel")
    if fuel not in FUELS:
        raise c.unsupported(
            "unknown_choice", f"Source {sid}, car {n}: unknown fuel", f"src.{sid}.eur_car_{n}_fuel"
        )
    if fuel == "combustion":
        return price
    day = c.day(f"src.{sid}.eur_car_{n}_acquired")
    if day.year > c.year:
        raise c.unsupported(
            "car_dates_contradict",
            f"Source {sid}, car {n}: bought or leased after the assessment year",
            f"src.{sid}.eur_car_{n}_acquired",
        )
    bought = day.year * 100 + day.month
    if bought >= int(c.param_number("business.car_reduced_from")):
        half = c.param_number("business.car_half_divisor")
        if fuel == "electric":
            limit = _latest(table(c, "business.car_quarter_price_limits"), bought)
            quarter = c.param_number("business.car_quarter_divisor")
            divisor = quarter if limit is not None and price <= Euro(limit) else half
            return fraction_of(price, 1, divisor, ROUNDING)
        # Bought in this window: CO2 limit or electric range, one of them is enough.
        distance = _latest(table(c, "business.car_plugin_min_range"), bought)
        emission = c.number(f"src.{sid}.eur_car_{n}_co2")
        far_enough = distance is not None and c.number(f"src.{sid}.eur_car_{n}_electric_range") >= distance
        if emission <= c.param_number("business.car_plugin_max_co2") or far_enough:
            return fraction_of(price, 1, half, ROUNDING)
    if bought > int(c.param_number("business.car_battery_reduction_until")):
        return price
    capacity = c.number(f"src.{sid}.eur_car_{n}_battery_kwh")
    if capacity < 0:
        raise c.unsupported(
            "negative_amount",
            f"Source {sid}, car {n}: the battery capacity must not be negative",
            f"src.{sid}.eur_car_{n}_battery_kwh",
        )
    if capacity == 0:
        return price  # rented battery, not part of the list price
    rates = table(c, "business.car_battery_per_kwh")
    registered = whole_number(c, f"src.{sid}.eur_car_{n}_registration_year", c.year, required=True)
    if registered > day.year:
        raise c.unsupported(
            "car_dates_contradict",
            f"Source {sid}, car {n}: registered for the first time after the purchase",
            f"src.{sid}.eur_car_{n}_registration_year",
        )
    year = str(max(registered, min(int(row) for row in rates)))
    per_kwh = Euro(rates[year]).mal(capacity, ROUNDING)
    return max(ZERO, price - min(per_kwh, Euro(table(c, "business.car_battery_cap")[year])))


def _full_hundreds(c: Calc, price: Euro) -> Euro:
    step = c.param_number("business.car_list_price_step")
    cut = ab_euro("§ 6 Abs. 1 Nr. 4 Satz 2 EStG, list price cut to full 100 EUR (BMF 18.11.2009, Rn. 10)")
    return Euro.gerundet(geteilt_durch(price.betrag, step), cut).mal(step, cut)


def _car(c: Calc, sid: str, n: int, assets: list[AssetYear], commute: bool, family: bool) -> Car:
    where = f"Source {sid}, car {n}"
    months = whole_number(c, f"src.{sid}.eur_car_{n}_private_months", MONTHS_PER_YEAR, required=True)
    if months and not c.flag(f"src.{sid}.eur_vehicle_private_use"):
        raise c.unsupported(
            "car_private_use_contradicts",
            f"{where}: private months, but no private use of business vehicles was stated",
            f"src.{sid}.eur_car_{n}_private_months",
        )
    price = money(c, f"src.{sid}.eur_car_{n}_list_price", None)
    if price == ZERO:
        raise c.unsupported(
            "car_list_price_missing",
            f"{where}: the list price must be above 0",
            f"src.{sid}.eur_car_{n}_list_price",
        )
    reduced = _reduced_price(c, sid, n, price)
    number = car_asset(c, sid, n)
    if number > len(assets) or (number and c.text(f"src.{sid}.eur_asset_{number}_kind") != "vehicle"):
        raise c.unsupported(
            "car_asset_link_wrong",
            f"{where}: the linked asset is not a vehicle of the asset register",
            f"src.{sid}.eur_car_{n}_asset",
        )
    commute_months = family_trips = 0
    if commute:
        commute_months = whole_number(
            c, f"src.{sid}.eur_car_{n}_commute_months", MONTHS_PER_YEAR, required=True
        )
    if family:
        family_trips = whole_number(c, f"src.{sid}.eur_car_{n}_family_trips", MAX_FAMILY_TRIPS, required=True)
    running = money(c, f"src.{sid}.eur_car_{n}_running_costs", None)
    return Car(
        number=n,
        method=car_method(c, sid, n),
        list_price=price,
        reduced_price=reduced,
        share=(reduced.betrag, price.betrag),
        private_months=months,
        commute_months=commute_months,
        commute_km=whole_number(c, f"src.{sid}.eur_commute_km", MAX_CAR_KM, required=True) if commute else 0,
        family_trips=family_trips,
        family_km=whole_number(c, f"src.{sid}.dhh_trip_km", MAX_CAR_KM, required=True) if family else 0,
        running=running + money(c, f"src.{sid}.eur_car_{n}_interest"),
        lease=money(c, f"src.{sid}.eur_car_{n}_lease_costs"),
        asset=assets[number - 1] if number else None,
        asset_number=number,
    )


def _cars(c: Calc, sid: str) -> list[Car]:
    if not has_business_vehicle(c, sid):
        if car_count(c, sid):
            raise c.unsupported(
                "car_without_business_vehicle",
                f"Source {sid}: cars are entered, but there is no business vehicle",
                f"src.{sid}.eur_vehicle",
            )
        return []
    commute, family = commutes_by_car(c, sid), family_trips_by_car(c, sid)
    private = c.flag(f"src.{sid}.eur_vehicle_private_use")
    count = car_count(c, sid, required=private or commute or family)
    if (private or commute or family) and count == 0:
        raise c.unsupported(
            "car_missing",
            f"Source {sid}: enter every business car that is driven privately or to the business",
            f"src.{sid}.eur_cars",
        )
    if count == 0:
        return []
    assets = asset_years(c, sid, c.flag(f"src.{sid}.eur_small_business"))
    cars = [_car(c, sid, n, assets, commute, family) for n in range(1, count + 1)]
    linked = [car.asset_number for car in cars if car.asset_number]
    if len(set(linked)) != len(linked):
        raise c.unsupported(
            "car_asset_link_wrong", f"Source {sid}: two cars point to the same asset", f"src.{sid}.eur_cars"
        )
    if private and not any(car.private_months for car in cars):
        raise c.unsupported(
            "car_private_use_contradicts",
            f"Source {sid}: private use was stated, but no car has private months",
            f"src.{sid}.eur_vehicle_private_use",
        )
    if commute and not 1 <= sum(car.commute_months for car in cars) <= MONTHS_PER_YEAR:
        raise c.unsupported(
            "car_commute_months_wrong",
            f"Source {sid}: the months of commuting of all cars together must be 1 to 12; with two cars "
            "in one month the car used on most days counts (BMF 18.11.2009, Rn. 9)",
            f"src.{sid}.eur_car_{cars[0].number}_commute_months",
        )
    trips = whole_number(c, f"src.{sid}.dhh_family_trips", MAX_FAMILY_TRIPS) if family else 0
    if sum(car.family_trips for car in cars) > trips:
        raise c.unsupported(
            "car_family_trips_too_many",
            f"Source {sid}: more family trips with business cars than family trips",
            f"src.{sid}.dhh_family_trips",
        )
    running = total(money(c, f"src.{sid}.eur_car_{car.number}_running_costs") for car in cars)
    if running > money(c, f"src.{sid}.eur_vehicle_costs"):
        raise c.unsupported(
            "car_costs_not_included",
            f"Source {sid}: the running costs of the cars exceed the vehicle costs of the business; the "
            "costs of each car have to be part of them",
            f"src.{sid}.eur_vehicle_costs",
        )
    interest = total(money(c, f"src.{sid}.eur_car_{car.number}_interest") for car in cars)
    if interest > money(c, f"src.{sid}.eur_interest_investment") + money(c, f"src.{sid}.eur_interest_other"):
        raise c.unsupported(
            "car_costs_not_included",
            f"Source {sid}: the interest of the cars is not part of the interest entered",
            f"src.{sid}.eur_interest_investment",
        )
    return cars


def _total_costs(c: Calc, sid: str, car: Car) -> Euro:
    """Costs of the car without special depreciation; for electric cars depreciation and lease at the share
    of Satz 3 Nr. 1 to 5 (BMF 05.11.2021)."""
    regular: Euro | None = car.asset.regular if car.asset else ZERO
    if regular is None:
        raise c.unsupported(
            "electric_car_sold",
            f"Source {sid}, car {car.number}: the depreciation of the year of the sale of a car written off "
            "under § 7 Abs. 2a EStG is not stated apart from the remaining value, but the method needs it",
            f"src.{sid}.eur_car_{car.number}_method",
        )
    return car.running + fraction_of(regular + car.lease, *car.share, ROUNDING)


def _flat(c: Calc, sid: str, car: Car) -> CarValue:
    """1 percent per month, 0.03 percent per month and km, 0.002 percent per trip and km, at most the total
    costs of the car (BMF 18.11.2009, Rn. 18 to 20)."""
    price = _full_hundreds(c, car.reduced_price)

    def part(key: str, times: int) -> Euro:
        return fraction_of(price, c.param_number(f"business.{key}") * times, 100, ROUNDING)

    private = part("car_private_percent", car.private_months)
    cut = part("car_commute_percent", car.commute_km * car.commute_months)
    cut = cut + part("car_family_percent", car.family_km * car.family_trips)
    if private + cut <= car.running:
        return CarValue(private, cut)
    costs = _total_costs(c, sid, car)
    cut = min(cut, costs)
    return CarValue(min(private, costs - cut), cut, capped=private + cut > costs)


def _kilometre_facts(car: Car) -> list[str]:
    names = ["total_km", "private_km"]
    return (
        names
        + (["commute_driven_km"] if car.commute_months else [])
        + (["family_driven_km"] if car.family_trips else [])
    )


def _actual(c: Calc, sid: str, car: Car) -> CarValue:
    """Share of the actual costs by kilometres (Satz 3 with a logbook, Satz 1 without)."""
    driven, private = car_kilometres(c, sid, car.number)
    other = 0
    if car.commute_months:
        key = f"src.{sid}.eur_car_{car.number}_commute_driven_km"
        other += whole_number(c, key, MAX_CAR_KM, required=True)
    if car.family_trips:
        key = f"src.{sid}.eur_car_{car.number}_family_driven_km"
        other += whole_number(c, key, MAX_CAR_KM, required=True)
    if private + other > driven:
        raise c.unsupported(
            "car_kilometres_contradict",
            f"Source {sid}, car {car.number}: more kilometres by purpose than in total",
            f"src.{sid}.eur_car_{car.number}_total_km",
        )
    if (private > 0) != (car.private_months > 0):
        raise c.unsupported(
            "car_private_use_contradicts",
            f"Source {sid}, car {car.number}: private kilometres and private months do not match",
            f"src.{sid}.eur_car_{car.number}_private_km",
        )
    costs = _total_costs(c, sid, car)
    return CarValue(
        fraction_of(costs, private, driven, ROUNDING), fraction_of(costs, other, driven, ROUNDING)
    )


def _mostly_business(c: Calc, sid: str, car: Car) -> bool:
    """More than 50 percent business use; commuting and family trips are business use (BMF Rn. 1)."""
    stated = c.flag(f"src.{sid}.eur_car_{car.number}_mostly_business")
    if c.has_fact(f"src.{sid}.eur_car_{car.number}_total_km"):
        driven, private = car_kilometres(c, sid, car.number)
        limit = c.param_number("business.car_min_business_percent")
        if ((driven - private) * 100 > limit * driven) != stated:
            raise c.unsupported(
                "car_business_share_contradicts",
                f"Source {sid}, car {car.number}: the kilometres and the answer on more than 50 percent "
                "business use contradict each other",
                f"src.{sid}.eur_car_{car.number}_mostly_business",
            )
    return stated


def _value(c: Calc, sid: str, car: Car) -> CarValue:
    mostly = _mostly_business(c, sid, car)
    if car.method == "flat" and not mostly:
        raise c.unsupported(
            "car_method_not_allowed",
            f"Source {sid}, car {car.number}: the 1 percent rule needs more than 50 percent business use "
            "(§ 6 Abs. 1 Nr. 4 Satz 2 EStG); use the logbook or the estimated share",
            f"src.{sid}.eur_car_{car.number}_method",
        )
    if car.method == "estimate" and mostly:
        raise c.unsupported(
            "car_method_not_allowed",
            f"Source {sid}, car {car.number}: with more than 50 percent business use only the 1 percent "
            "rule or a logbook is allowed (§ 6 Abs. 1 Nr. 4 Satz 2 und 3 EStG)",
            f"src.{sid}.eur_car_{car.number}_method",
        )
    return _flat(c, sid, car) if car.method == "flat" else _actual(c, sid, car)


def _purchase_share(c: Calc, sid: str, car: Car) -> Euro:
    """Purchase cost of the year for VAT: spread over five years from the purchase month if it was at least
    500 EUR and carried deductible VAT (§ 10 Abs. 4 Satz 1 Nr. 2 UStG)."""
    if not car.asset_number:
        return ZERO
    prefix = f"src.{sid}.eur_asset_{car.asset_number}"
    if money(c, f"{prefix}_vat") == ZERO:
        return ZERO
    net = money(c, f"{prefix}_net_price", None)
    year = whole_number(c, f"{prefix}_year", c.year, required=True)
    month = whole_number(c, f"{prefix}_month", MONTHS_PER_YEAR, required=True)
    if net < c.param_amount("business.car_vat_spread_minimum"):
        return net if year == c.year else ZERO
    period = int(c.param_number("business.car_vat_spread_years")) * MONTHS_PER_YEAR
    before = max(0, (c.year - year) * MONTHS_PER_YEAR - (month - 1))  # months before this year
    sold = whole_number(c, f"{prefix}_disposal_month", MONTHS_PER_YEAR)
    last = sold or MONTHS_PER_YEAR
    used = last - (month if year == c.year else 1) + 1
    return fraction_of(net, max(0, min(used, period - before)), period, ROUNDING)


def _vat(c: Calc, sid: str, car: Car) -> Euro:
    """UStAE 15.23 Abs. 5. After the 1 percent rule: 80 percent of the value without the reductions for
    electric cars. After a logbook, an estimate, the cost cap or a purchase without VAT: the private share of
    the costs that carried deductible VAT."""
    if car.private_months == 0:
        return ZERO
    rate = c.param_number("business.vat_standard_rate")
    bought_without_vat = (
        car.asset_number > 0 and money(c, f"src.{sid}.eur_asset_{car.asset_number}_vat") == ZERO
    )
    if car.method == "flat" and not bought_without_vat and not _flat(c, sid, car).capped:
        price = _full_hundreds(c, car.list_price)
        percent = c.param_number("business.car_private_percent") * car.private_months
        base = fraction_of(price, percent, 100, ROUNDING)
        base = fraction_of(base, 100 - c.param_number("business.car_vat_flat_cut"), 100, ROUNDING)
        return fraction_of(base, rate, 100, ROUNDING)
    driven, private = car_kilometres(c, sid, car.number)
    costs = money(c, f"src.{sid}.eur_car_{car.number}_costs_with_vat", None) + _purchase_share(c, sid, car)
    base = fraction_of(costs, private, driven, ROUNDING)
    return fraction_of(base, rate, 100, ROUNDING)


@node("business_car_private_use", entity="source", citation="§ 6 Abs. 1 Nr. 4 Satz 1 bis 3 EStG")
def business_car_private_use(c: Calc) -> Euro:
    """Value of the private use of all business cars, a receipt of the business, without VAT."""
    return total(_value(c, c.entity_id, car).private for car in _cars(c, c.entity_id))


@node("business_car_commuting_cut", entity="source", citation="§ 4 Abs. 5 Satz 1 Nr. 6 EStG")
def business_car_commuting_cut(c: Calc) -> Euro:
    """Costs of trips between home and business and of family trips with business cars that are taken out of
    the expenses. The commuting allowance is deducted in full beside it (Anlage EÜR, lines of the vehicle
    costs)."""
    return total(_value(c, c.entity_id, car).cut for car in _cars(c, c.entity_id))


@node("business_car_vat", entity="source", citation="§ 12 Nr. 3, § 4 Abs. 3 EStG")
def business_car_vat(c: Calc) -> Euro:
    """VAT on the private use, a receipt because it must not reduce the profit (§ 12 Nr. 3 EStG); 0 for a
    small business."""
    sid = c.entity_id
    if c.flag(f"src.{sid}.eur_small_business"):
        return ZERO
    return total(_vat(c, sid, car) for car in _cars(c, sid))


@node("business_car_other_method", entity="source", citation="§ 6 Abs. 1 Nr. 4 Satz 2 und 3 EStG")
def business_car_other_method(c: Calc) -> Euro:
    """Comparison: how much lower the profit would be with the other method (1 percent rule or logbook),
    summed over the cars whose facts allow both; negative: the chosen method is better. VAT is not part of it.

    The method is chosen per car and for the whole year (BMF 18.11.2009, Rn. 8). The logbook has to be kept in
    due form; the kilometres alone do not replace it.
    """
    sid = c.entity_id
    result = ZERO
    for car in _cars(c, sid):
        known = all(c.has_fact(f"src.{sid}.eur_car_{car.number}_{name}") for name in _kilometre_facts(car))
        known = known and (car.asset is None or car.asset.regular is not None)
        if car.method == "estimate" or not known or not _mostly_business(c, sid, car):
            continue
        flat, actual = _flat(c, sid, car), _actual(c, sid, car)
        chosen, other = (flat, actual) if car.method == "flat" else (actual, flat)
        result = result + (chosen.private + chosen.cut) - (other.private + other.cut)
    return result


__all__ = [
    "business_car_commuting_cut",
    "business_car_other_method",
    "business_car_private_use",
    "business_car_vat",
    "commutes_by_car",
    "family_trips_by_car",
]
