"""Costs of commuting and family trips beside the plain distance allowance (§ 9 Abs. 2 Satz 2 and 3 EStG):
tickets, ferries and flights, actual costs with a disability, subsidies. Also the lump sum of drivers.

Spec: docs/engine/e3o-employment.md."""

from __future__ import annotations

from decimal import Decimal

from steuerkern.engine import Calc
from steuerkern.geld import Euro, ab_cent
from steuerkern.nodes._common import ZERO, days_in_year, whole_number
from steuerkern.nodes.assets import money

MAX_KM = 200_000
MAX_PRIOR_DAYS = 3650


def rate_times_km(rate: Euro, km: int) -> Euro:
    return rate.mal(Decimal(km), ab_cent("§ 9 Abs. 1 Satz 3 Nr. 4a Satz 2 EStG: rate per km (exact)"))


def owner_of(c: Calc, sid: str) -> str:
    return next(s.taxpayer_id for s in c.assessment.sources if s.id == sid)


def vehicle_rate(c: Calc, key: str, parameter: str) -> Euro:
    """The proven rate per kilometre driven, else the flat rate of the Federal Travel Expenses Act."""
    if not c.has_fact(key):
        return c.param_amount(parameter)
    return money(c, key)


def disability_costs(c: Calc, sid: str, wanted: str, all_year: str) -> bool:
    """Whether actual costs replace the allowance (§ 9 Abs. 2 Satz 3): degree 70, or 50 with mark G.

    `wanted` and `all_year` are the facts for the choice and for a disability in the whole year.
    """
    key = f"src.{sid}.{wanted}"
    if not c.flag(key, False):
        return False
    tid = owner_of(c, sid)
    degree = c.number(f"tp.{tid}.disability_degree")
    enough = degree >= c.param_number("employment.actual_travel_costs_disability_degree")
    with_mark = degree >= c.param_number("employment.actual_travel_costs_disability_degree_mark_g")
    if not enough and not (with_mark and c.flag(f"tp.{tid}.disability_mark_g", False)):
        raise c.unsupported(
            "disability_costs_not_met",
            f"Source {sid}: actual travel costs need a degree of disability of 70, or 50 with mark G",
            key,
        )
    if not c.flag(f"src.{sid}.{all_year}"):
        raise c.unsupported(
            "disability_costs_part_of_year",
            f"Source {sid}: actual costs count only from the day of the disability (H 9.10 LStH); a change "
            "within the year is not supported yet",
            f"src.{sid}.{all_year}",
        )
    return True


# -- way to work -------------------------------------------------------------------------------------------


def commute_extras(c: Calc, sid: str) -> bool:
    return c.flag(f"src.{sid}.commuting_special", False)


def commute_car_costs(c: Calc, sid: str, car_km: int) -> Euro:
    """Car costs of the kilometres driven there and back; twice that if somebody else drives (R 9.10 Abs. 3).

    `car_km` is the sum of distance times days of the ways by car.
    """
    ways = 4 if c.flag(f"src.{sid}.commuting_empty_trips", False) else 2
    rate = vehicle_rate(c, f"src.{sid}.commuting_car_rate", "employment.business_travel_car_rate")
    return rate_times_km(rate, car_km * ways)


def commute_subsidies(c: Calc, sid: str) -> Euro:
    """Everything that reduces the allowance: tax-free (Nr. 17 of the certificate), taxed at a flat rate
    (Nr. 18, § 40 Abs. 2 Satz 3) and subsidies of the employment agency (§ 3c Abs. 1)."""
    result = money(c, f"src.{sid}.commuting_tax_free_reimbursement") + money(
        c, f"src.{sid}.commuting_flat_taxed_reimbursement"
    )
    if commute_extras(c, sid):
        result = result + money(c, f"src.{sid}.commuting_agency_subsidy")
    return result


# -- double household --------------------------------------------------------------------------------------


def counted_family_trips(c: Calc, sid: str, trips: int) -> int:
    """Family trips without the ones by a car of the employer (§ 9 Abs. 1 Satz 3 Nr. 5 Satz 8)."""
    if not c.flag(f"src.{sid}.dhh_company_car", False):
        return trips
    return whole_number(c, f"src.{sid}.second_home_own_trips", trips)


def trip_details(c: Calc, sid: str) -> bool:
    return c.flag(f"src.{sid}.second_home_trip_details", False)


def family_disability_costs(c: Calc, sid: str, km: int, trips: int) -> Euro | None:
    """Actual costs of the family trips with a disability: car there and back plus tickets, else None."""
    if not trip_details(c, sid) or not disability_costs(
        c, sid, "second_home_disability_costs", "second_home_disability_all_year"
    ):
        return None
    car_km = whole_number(c, f"src.{sid}.second_home_car_km", km, required=True)
    rate = vehicle_rate(c, f"src.{sid}.second_home_car_rate", "employment.business_travel_car_rate")
    return rate_times_km(rate, car_km * 2 * trips) + money(c, f"src.{sid}.second_home_tickets")


def family_trip_costs(c: Calc, sid: str, km: int, trips: int, allowance: Euro) -> Euro:
    """The distance allowance, tickets or actual costs with a disability, whichever is highest, plus ferries
    and flights, whose route is not covered by the allowance (Nr. 4 Satz 3, Nr. 5 Satz 7)."""
    if not trip_details(c, sid):
        return allowance
    tickets = money(c, f"src.{sid}.second_home_tickets")
    actual = family_disability_costs(c, sid, km, trips)
    return max(allowance, tickets, actual or ZERO) + money(c, f"src.{sid}.second_home_flight_costs")


def first_last_costs(c: Calc, sid: str, car_km: int) -> Euro:
    """First and last trip of the double household like a work trip: car, motorcycle, tickets (R 9.11 (6))."""
    if not trip_details(c, sid):
        return rate_times_km(c.param_amount("employment.business_travel_car_rate"), car_km)
    car = vehicle_rate(c, f"src.{sid}.second_home_car_rate", "employment.business_travel_car_rate")
    motorcycle = vehicle_rate(
        c, f"src.{sid}.second_home_motorcycle_rate", "employment.motorcycle_travel_rate"
    )
    motorcycle_km = whole_number(c, f"src.{sid}.second_home_motorcycle_km", MAX_KM)
    return (
        rate_times_km(car, car_km)
        + rate_times_km(motorcycle, motorcycle_km)
        + money(c, f"src.{sid}.second_home_first_last_tickets")
    )


def driver_nights(c: Calc, sid: str, meal_days: int) -> Euro:
    """Lump sum of professional drivers for nights in the vehicle (§ 9 Abs. 1 Satz 3 Nr. 5b).

    One per calendar day that is a full day or an arrival or departure day of a trip; days without a night
    away do not count, so there are at most as many as days with a meal allowance.
    """
    if not c.flag(f"src.{sid}.travel_driver", False):
        return ZERO
    days = whole_number(c, f"src.{sid}.travel_driver_days", days_in_year(c.year), required=True)
    if days > meal_days:
        raise c.unsupported(
            "driver_days_too_many",
            f"Source {sid}: more days with the lump sum for drivers than days with a meal allowance",
            f"src.{sid}.travel_driver_days",
        )
    return c.param_amount("employment.driver_night_lump_sum").mal(
        Decimal(days), ab_cent("§ 9 Abs. 1 Satz 3 Nr. 5b EStG: whole days times the lump sum (exact)")
    )


def meal_days_used(c: Calc, sid: str, limit: int) -> int:
    """Days of a work trip to the same place right before: they use up the three months (Abs. 4a Satz 13)."""
    if not c.flag(f"src.{sid}.second_home_prior_trip", False):
        return 0
    return min(
        limit, whole_number(c, f"src.{sid}.second_home_prior_trip_days", MAX_PRIOR_DAYS, required=True)
    )
