"""Structured work expenses of employees (Anlage N): equipment, home office room, training, business trips,
double household and small items. Spec: docs/engine/e3b-work-expenses.md."""

from __future__ import annotations

from decimal import Decimal

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, ab_cent, kaufmaennisch_cent, prozent
from steuerkern.nodes._actual_travel import (
    MAX_KM,
    counted_family_trips,
    driver_nights,
    family_trip_costs,
    first_last_costs,
    meal_days_used,
)
from steuerkern.nodes._common import MONTHS_PER_YEAR, ZERO, days_in_year, fraction_of, table, whole_number
from steuerkern.nodes._country import meal_rates
from steuerkern.nodes._home_office import business_room_months
from steuerkern.nodes.employment import _sources, km_tiers, tiered_km_amount

MAX_EQUIPMENT_ITEMS = 30
MAX_ASSET_AGE_YEARS = 50
MAX_TRIPS = 30
EXACT = ab_cent("whole count times a cent amount (exact)")


def _times(amount: Euro, count: int) -> Euro:
    return amount.mal(Decimal(count), EXACT)


def _floored(amount: Euro) -> Euro:
    return max(ZERO, amount)


# -- work equipment ----------------------------------------------------------------------------------------


def _equipment_item(c: Calc, sid: str, n: int) -> Euro:
    """Deduction of one item in the tax year: immediately or depreciated monthly."""
    price = c.amount(f"src.{sid}.equipment_{n}_price")
    if price < ZERO:
        raise c.unsupported(
            "negative_amount",
            f"Source {sid}, equipment item {n}: the price must not be negative",
            f"src.{sid}.equipment_{n}_price",
        )
    month = whole_number(c, f"src.{sid}.equipment_{n}_month", MONTHS_PER_YEAR, required=True)
    if month < 1:
        raise c.unsupported(
            "equipment_date_invalid",
            f"Source {sid}, equipment item {n}: the purchase month must be 1 to 12",
            f"src.{sid}.equipment_{n}_month",
        )
    year = whole_number(c, f"src.{sid}.equipment_{n}_year", c.year, default=c.year)
    if year < c.year - MAX_ASSET_AGE_YEARS:
        raise c.unsupported(
            "equipment_date_invalid",
            f"Source {sid}, equipment item {n}: purchase year is too far back",
            f"src.{sid}.equipment_{n}_year",
        )
    private_percent = whole_number(c, f"src.{sid}.equipment_{n}_private_share", 100)
    business_percent = 100 - private_percent
    rounding = kaufmaennisch_cent("§ 7 Abs. 1 EStG: no rounding prescribed, commercial rounding to the cent")

    rates = table(c, "employment.vat_rates")
    vat_kind = c.text(f"src.{sid}.equipment_{n}_vat", "standard")
    if vat_kind not in rates:
        raise c.unsupported(
            "unknown_choice",
            f"Source {sid}, equipment item {n}: unknown VAT kind",
            f"src.{sid}.equipment_{n}_vat",
        )
    gross_limit = c.param_amount("employment.low_value_asset_limit_net").mal(
        Decimal(1) + prozent(rates[vat_kind]),
        ab_cent("§ 6 Abs. 2 Satz 1 EStG: net limit plus VAT; prices in whole cents compare exactly"),
    )
    life_years = Decimal(0)
    if c.flag(f"src.{sid}.equipment_{n}_computer", False):
        life_years = c.param_number("employment.computer_useful_life_years")
    immediate = price <= gross_limit or (life_years != 0 and life_years <= 1)
    if immediate:
        return fraction_of(price, business_percent, 100, rounding) if year == c.year else ZERO

    if life_years == 0:
        life_years = c.number(f"src.{sid}.equipment_{n}_life_years")
    if life_years != life_years.to_integral_value() or not 1 <= life_years <= MAX_ASSET_AGE_YEARS:
        raise c.unsupported(
            "useful_life_invalid",
            f"Source {sid}, equipment item {n}: the useful life must be 1 to 50 whole years",
            f"src.{sid}.equipment_{n}_life_years",
        )
    life_months = int(life_years) * MONTHS_PER_YEAR
    first = year * MONTHS_PER_YEAR + month - 1  # § 7 Abs. 1 Satz 4: the purchase month counts in full
    last = first + life_months - 1
    start_of_year = c.year * MONTHS_PER_YEAR
    months_in_year = max(0, min(last, start_of_year + MONTHS_PER_YEAR - 1) - max(first, start_of_year) + 1)
    return fraction_of(price, months_in_year * business_percent, life_months * 100, rounding)


@node(
    "work_equipment_expenses",
    entity="taxpayer",
    citation="§ 9 Abs. 1 Satz 3 Nr. 6 und 7, § 6 Abs. 2 Satz 1, § 7 Abs. 1 Satz 4 EStG",
)
def work_equipment_expenses(c: Calc) -> Euro:
    """Work equipment of all sources, item by item (price as paid, no input VAT for employees).

    An item up to the gross equivalent of 800 EUR net (952 EUR at 19 percent VAT) is deducted in the year
    of purchase (low-value asset, § 6 Abs. 2 Satz 1 via § 9 Abs. 1 Satz 3 Nr. 7 Satz 2). Computer hardware
    and software count as written off over one year (BMF 22.02.2022), so also in full in that year. Other
    items are depreciated evenly over the useful life the user gives, 1/12 per month from the purchase month
    (§ 7 Abs. 1 Satz 1, 4); later years continue, an earlier purchase year is given per item. The private
    share reduces the amount. The collective item (§ 6 Abs. 2a) does not apply to work expenses.
    """
    result = ZERO
    for sid in _sources(c):
        count = whole_number(c, f"src.{sid}.equipment_items", MAX_EQUIPMENT_ITEMS)
        for n in range(1, count + 1):
            result = result + _equipment_item(c, sid, n)
    return result


# -- home office room --------------------------------------------------------------------------------------


@node(
    "home_office_room_expenses",
    entity="taxpayer",
    citation="§ 4 Abs. 5 Satz 1 Nr. 6b, § 9 Abs. 5 EStG",
)
def home_office_room_expenses(c: Calc) -> Euro:
    """Home office room: only in months in which it is the centre of the whole activity.

    The user names those months and the actual costs of exactly those months. The result is the larger
    of the actual costs and the annual lump sum (1,260 EUR) reduced by 1/12 for each month without the
    condition, i.e. 105 EUR per month with it (Nr. 6b Satz 3 and 4). Outside those months nothing is
    deductible (Satz 1, 2). The daily flat rate is excluded for the days of those months
    (see `home_office_allowance`).
    """
    months = 0
    actual = ZERO
    for sid in _sources(c):
        if not c.flag(f"src.{sid}.home_office_room", False):
            continue
        source_months = whole_number(c, f"src.{sid}.home_office_room_months", MONTHS_PER_YEAR, required=True)
        months += source_months
        if source_months > 0:  # without a month in which the room is the centre, its costs do not count
            actual = actual + c.amount(f"src.{sid}.home_office_room_costs", ZERO)
    if months + business_room_months(c, c.entity_id) > MONTHS_PER_YEAR:
        raise c.unsupported(
            "room_months_too_many",
            "The home office room months of all sources add up to more than 12",
            f"src.{sid}.home_office_room_months",
        )
    lump_sum = fraction_of(
        c.param_amount("employment.home_office_room_lump_sum"),
        months,
        MONTHS_PER_YEAR,
        ab_cent("§ 4 Abs. 5 Satz 1 Nr. 6b Satz 4 EStG: 1/12 of the lump sum, exact cents"),
    )
    return max(actual, lump_sum)


# -- training ----------------------------------------------------------------------------------------------


@node("training_expenses", entity="taxpayer", citation="§ 9 Abs. 1 Satz 1 EStG")
def training_expenses(c: Calc) -> Euro:
    """Training costs of all sources minus tax-free employer reimbursements (per source, not below 0).

    Costs of a first vocational training or first degree are not covered (§ 9 Abs. 6, start check).
    """
    result = ZERO
    for sid in _sources(c):
        costs = c.amount(f"src.{sid}.training_costs", ZERO)
        reimbursed = c.amount(f"src.{sid}.training_reimbursement", ZERO)
        result = result + _floored(costs - reimbursed)
    return result


# -- business trips ----------------------------------------------------------------------------------------


def _business_trips(c: Calc, sid: str) -> Euro:
    abroad_meals = _abroad_meals(c, sid)
    km = whole_number(c, f"src.{sid}.travel_car_km", MAX_KM)
    car = c.param_amount("employment.business_travel_car_rate").mal(
        Decimal(km), ab_cent("§ 9 Abs. 1 Satz 3 Nr. 4a Satz 2 EStG: rate per km times whole km (exact)")
    )
    full = whole_number(c, f"src.{sid}.travel_days_full", days_in_year(c.year))
    partial = whole_number(c, f"src.{sid}.travel_days_partial", days_in_year(c.year))
    if full + partial > 0 and not c.flag(f"src.{sid}.travel_three_month_limit_ok"):
        raise c.unsupported(
            "travel_over_three_months",
            f"Source {sid}: meal allowances only count for the first three months at the same place "
            "(§ 9 Abs. 4a Satz 6); longer stays are not supported yet",
            f"src.{sid}.travel_three_month_limit_ok",
        )
    full_breakfast = whole_number(c, f"src.{sid}.travel_full_breakfast_days", full)
    full_lunch = whole_number(c, f"src.{sid}.travel_full_lunch_days", full)
    full_dinner = whole_number(c, f"src.{sid}.travel_full_dinner_days", full)
    part_breakfast = whole_number(c, f"src.{sid}.travel_part_breakfast_only_days", partial)
    part_one_main = whole_number(c, f"src.{sid}.travel_part_one_main_meal_days", partial)
    part_two_meals = whole_number(c, f"src.{sid}.travel_part_two_meals_days", partial)
    if part_breakfast + part_one_main + part_two_meals > partial:
        raise c.unsupported(
            "travel_meal_days_too_many",
            f"Source {sid}: more half-day trips with provided meals than half days",
            f"src.{sid}.travel_part_breakfast_only_days",
        )

    full_rate = c.param_amount("employment.meal_allowance_full_day")
    partial_rate = c.param_amount("employment.meal_allowance_partial_day")
    reduce_breakfast, reduce_main = _reductions(c, full_rate)
    allowance = _times(full_rate, full) + _times(partial_rate, partial)
    # Satz 8: the reduction never exceeds the allowance of that day. A full day is reduced by at most 100
    # percent of 28 EUR, so no cap is needed there. On a 14 EUR day a single breakfast or main meal stays
    # below the allowance, two meals (the smallest pair is breakfast plus a main meal) always exceed it.
    reduction = (
        _times(reduce_breakfast, full_breakfast)
        + _times(reduce_main, full_lunch + full_dinner)
        + _times(min(partial_rate, reduce_breakfast), part_breakfast)
        + _times(min(partial_rate, reduce_main), part_one_main)
        + _times(partial_rate, part_two_meals)
    )
    meals = _floored(allowance - reduction) + abroad_meals
    costs = (
        driver_nights(c, sid, full + partial + _abroad_days(c, sid))
        + car
        + c.amount(f"src.{sid}.travel_other_costs", ZERO)
        + meals
        + c.amount(f"src.{sid}.travel_accommodation", ZERO)
    )
    return _floored(costs - c.amount(f"src.{sid}.travel_reimbursement", ZERO))


def _abroad_days(c: Calc, sid: str) -> int:
    """Days of the trips abroad that `_abroad_meals` has checked."""
    if not c.flag(f"src.{sid}.travel_abroad", False):
        return 0
    return sum(
        int(c.number(f"src.{sid}.trip_abroad_{n}_days_{kind}", Decimal(0)))
        for n in range(1, int(c.number(f"src.{sid}.trip_abroad_items")) + 1)
        for kind in ("full", "partial")
    )


def _abroad_meals(c: Calc, sid: str) -> Euro:
    """Meal allowances of the trips abroad, per state (§ 9 Abs. 4a Satz 5, 8)."""
    if not c.flag(f"src.{sid}.travel_abroad", False):
        return ZERO
    count = whole_number(c, f"src.{sid}.trip_abroad_items", MAX_TRIPS)
    if count == 0:
        raise c.unsupported(
            "travel_places_missing",
            f"Source {sid}: enter the trips abroad per state (trip_abroad_items)",
            f"src.{sid}.trip_abroad_items",
        )
    result = ZERO
    for n in range(1, count + 1):
        days = days_in_year(c.year)
        full = whole_number(c, f"src.{sid}.trip_abroad_{n}_days_full", days)
        partial = whole_number(c, f"src.{sid}.trip_abroad_{n}_days_partial", days)
        if full + partial > 0 and not c.flag(f"src.{sid}.travel_three_month_limit_ok"):
            raise c.unsupported(
                "travel_over_three_months",
                f"Source {sid}: meal allowances only count for the first three months at the same place "
                "(§ 9 Abs. 4a Satz 6); longer stays are not supported yet",
                f"src.{sid}.travel_three_month_limit_ok",
            )
        place = f"src.{sid}.trip_abroad_{n}_place"
        full_rate, partial_rate = meal_rates(c, c.text(place), place)
        full_day, partial_day = Euro(full_rate), Euro(partial_rate)
        breakfast, main = _reductions(c, full_day)
        breakfasts = whole_number(c, f"src.{sid}.trip_abroad_{n}_full_breakfast_days", full)
        lunches = whole_number(c, f"src.{sid}.trip_abroad_{n}_full_lunch_days", full)
        dinners = whole_number(c, f"src.{sid}.trip_abroad_{n}_full_dinner_days", full)
        only_breakfast = whole_number(c, f"src.{sid}.trip_abroad_{n}_part_breakfast_only_days", partial)
        one_main = whole_number(c, f"src.{sid}.trip_abroad_{n}_part_one_main_meal_days", partial)
        breakfast_main = whole_number(c, f"src.{sid}.trip_abroad_{n}_part_breakfast_main_days", partial)
        two_mains = whole_number(c, f"src.{sid}.trip_abroad_{n}_part_two_meals_days", partial)
        if only_breakfast + one_main + breakfast_main + two_mains > partial:
            raise c.unsupported(
                "travel_meal_days_too_many",
                f"Source {sid}: more half-day trips with provided meals than half days",
                f"src.{sid}.trip_abroad_{n}_part_breakfast_only_days",
            )
        allowance = _times(full_day, full) + _times(partial_day, partial)
        reduction = (
            _times(breakfast, breakfasts)
            + _times(main, lunches + dinners)
            + _times(min(partial_day, breakfast), only_breakfast)
            + _times(min(partial_day, main), one_main)
            + _times(min(partial_day, breakfast + main), breakfast_main)
            + _times(min(partial_day, main + main), two_mains)
        )
        result = result + _floored(allowance - reduction)
    return result


def _reductions(c: Calc, full_day: Euro) -> tuple[Euro, Euro]:
    """Cut for a provided breakfast and main meal: shares of the full-day rate (§ 9 Abs. 4a Satz 8)."""
    breakfast = full_day.mal(
        prozent(c.param_number("employment.meal_reduction_breakfast")),
        ab_cent("§ 9 Abs. 4a Satz 8 Nr. 1 EStG: share of the full-day rate (exact cents)"),
    )
    main = full_day.mal(
        prozent(c.param_number("employment.meal_reduction_main_meal")),
        ab_cent("§ 9 Abs. 4a Satz 8 Nr. 2 EStG: share of the full-day rate (exact cents)"),
    )
    return breakfast, main


@node(
    "business_travel_expenses",
    entity="taxpayer",
    citation="§ 9 Abs. 1 Satz 3 Nr. 4a, Nr. 5a, Nr. 5b, Abs. 4a EStG",
)
def business_travel_expenses(c: Calc) -> Euro:
    """Business trips of all sources: car km, other travel costs, meal allowances, accommodation.

    Own car: rate per km (30 cent, § 5 Abs. 2 BRKG). Meal allowance: 28 EUR per day of 24 hours, 14 EUR per
    arrival, departure or day over 8 hours (Abs. 4a Satz 3), reduced for meals the employer provided by 20
    percent (breakfast) or 40 percent (lunch, dinner) of 28 EUR, never below 0 for a day (Satz 8). Drivers who
    sleep in the vehicle get a lump sum per day (Nr. 5b). The three
    month limit (Satz 6, 7) is a confirmation of the user. Tax-free reimbursements of the employer reduce
    the sum per source (not below 0). Trips abroad use the BMF rates per state (node inputs `trip_abroad_*`).
    """
    result = ZERO
    for sid in _sources(c):
        if c.flag(f"src.{sid}.business_travel", False):
            result = result + _business_trips(c, sid)
    return result


# -- double household --------------------------------------------------------------------------------------


def _double_household(c: Calc, sid: str) -> Euro:
    if c.flag(f"src.{sid}.dhh_employer_meals", False):
        raise c.unsupported(
            "double_household_employer_meals",
            f"Source {sid}: meals provided by the employer in a double household are not supported yet",
            f"src.{sid}.dhh_employer_meals",
        )
    # Nr. 5 Satz 2, 3: without an own household (a dwelling plus a financial share in the cost of living)
    # there is no double household, so no costs of it are deductible.
    if not c.flag(f"src.{sid}.dhh_own_household"):
        return ZERO
    if c.flag(f"src.{sid}.second_home_commute_instead", False):
        return ZERO  # R 9.11 Abs. 5 Satz 2 LStR: all trips home count as commuting, nothing else is deducted
    months = whole_number(c, f"src.{sid}.dhh_months", MONTHS_PER_YEAR, required=True)
    abroad = c.flag(f"src.{sid}.dhh_abroad", False)
    monthly = _monthly_accommodation(c, sid, abroad)
    meal_full = c.param_amount("employment.meal_allowance_full_day")
    meal_partial = c.param_amount("employment.meal_allowance_partial_day")
    if abroad:
        full_rate, partial_rate = meal_rates(c, c.text(f"src.{sid}.dhh_state"), f"src.{sid}.dhh_state")
        meal_full, meal_partial = Euro(full_rate), Euro(partial_rate)
    accommodation = _times(monthly, months)

    km = whole_number(c, f"src.{sid}.dhh_trip_km", MAX_KM)
    # One family trip per week: a calendar year touches at most 53 weeks.
    family_trips = whole_number(c, f"src.{sid}.dhh_family_trips", days_in_year(c.year) // 7 + 1)
    family_trips = counted_family_trips(c, sid, family_trips)
    allowance = tiered_km_amount(
        km_tiers(c, "employment.double_household_trip_tiers"),
        km,
        family_trips,
        "§ 9 Abs. 1 Satz 3 Nr. 5 Satz 6, 9 EStG: rate per full km (exact)",
    )
    first_last = whole_number(c, f"src.{sid}.dhh_first_last_trips", 2)
    trips = family_trip_costs(c, sid, km, family_trips, allowance) + first_last_costs(c, sid, km * first_last)

    max_days = int(c.param_number("employment.double_household_meal_max_days"))
    days_28 = whole_number(c, f"src.{sid}.dhh_meal_days_28", max_days)
    days_14 = whole_number(c, f"src.{sid}.dhh_meal_days_14", max_days)
    if days_28 + days_14 > 0 and days_28 + days_14 + meal_days_used(c, sid, max_days) > max_days:
        raise c.unsupported(
            "double_household_meal_days_too_many",
            f"Source {sid}: meal allowance days of the double household exceed the first three months",
            f"src.{sid}.dhh_meal_days_28",
        )
    meals = _times(meal_full, days_28) + _times(meal_partial, days_14)
    return _floored(accommodation + trips + meals - c.amount(f"src.{sid}.dhh_reimbursement", ZERO))


def _monthly_accommodation(c: Calc, sid: str, abroad: bool) -> Euro:
    """Accommodation per month: capped at home; abroad a cap from 2026, before only necessary costs."""
    rent = c.amount(f"src.{sid}.dhh_rent_monthly", ZERO)
    if not abroad:
        return min(rent, c.param_amount("employment.double_household_accommodation_cap"))
    if not c.text(f"src.{sid}.dhh_state", ""):
        raise c.unsupported(
            "country_missing",
            f"Source {sid}: name the state of the second home abroad (dhh_state)",
            f"src.{sid}.dhh_state",
        )
    if c.param_number("foreign.double_household_abroad_capped") == 1:
        if c.flag(f"src.{sid}.dhh_service_housing", False):
            return rent
        return min(rent, c.param_amount("foreign.double_household_abroad_cap"))
    if rent > ZERO and not c.flag(f"src.{sid}.dhh_rent_necessary"):
        raise c.unsupported(
            "double_household_rent_not_confirmed",
            f"Source {sid}: abroad only the necessary rent counts (about 60 square metres): enter that "
            "amount and confirm it",
            f"src.{sid}.dhh_rent_necessary",
        )
    return rent


@node(
    "double_household_expenses",
    entity="taxpayer",
    citation="§ 9 Abs. 1 Satz 3 Nr. 5, Abs. 4a Satz 12 und 13 EStG",
)
def double_household_expenses(c: Calc) -> Euro:
    """Double household of all sources: accommodation, family trips, first and last trip, meals.

    Requires an own household at another place with a financial share (Nr. 5 Satz 2, 3), otherwise 0.
    Accommodation: actual monthly costs, at most 1,000 EUR per month at home (abroad see the cap of the
    year). Family trips: one per week at the
    commuting rate per full km, without the 4,500 EUR cap (that cap belongs to Nr. 4). First and last trip:
    own car rate per km. Meal allowance: 14 or 28 EUR per day in the first three months, which a work trip to
    the same place right before uses up. Tickets, ferries, flights, a motorcycle, a proven rate per km and
    actual costs with a disability see `_actual_travel`. Who claims several trips home per week as commuting
    has no costs here. Tax-free
    reimbursements reduce the sum per source (not below 0).
    """
    result = ZERO
    for sid in _sources(c):
        if c.flag(f"src.{sid}.double_household", False):
            result = result + _double_household(c, sid)
    return result


# -- small items -------------------------------------------------------------------------------------------


@node("union_fees", entity="taxpayer", citation="§ 9 Abs. 1 Satz 3 Nr. 3, § 9a Satz 3 EStG")
def union_fees(c: Calc) -> Euro:
    """Contributions to unions (§ 9 Abs. 1 Satz 3 Nr. 3). Until 2025 professional associations are in the same
    fact; from 2026 they have their own, `association_fees`, as only unions count beside the lump sum."""
    result = ZERO
    for sid in _sources(c):
        result = result + c.amount(f"src.{sid}.union_fees", ZERO)
    return result


@node("minor_work_expenses", entity="taxpayer", citation="§ 9 Abs. 1 Satz 1 EStG")
def minor_work_expenses(c: Calc) -> Euro:
    """Application costs, fees of professional associations, account fee flat and work phone and internet.

    Application costs are taken as given. Associations and chambers that are no union (§ 9 Abs. 1 Satz 3
    Nr. 3) stay under the lump sum: § 9a Satz 3 names unions only. The account fee flat (16 EUR once per
    taxpayer) and the phone and internet flat (20 percent of the monthly costs, at most 20 EUR per month) are
    administrative practice, not statute.
    """
    result = ZERO
    account_fee = False
    for sid in _sources(c):
        result = result + c.amount(f"src.{sid}.application_costs", ZERO)
        result = result + c.amount(f"src.{sid}.association_fees", ZERO)
        account_fee = account_fee or c.flag(f"src.{sid}.account_fee_flat", False)
        monthly = c.amount(f"src.{sid}.work_phone_monthly_costs", ZERO)
        if monthly > ZERO:
            months = whole_number(c, f"src.{sid}.work_phone_months", MONTHS_PER_YEAR, required=True)
            share = monthly.mal(
                prozent(c.param_number("employment.work_phone_share")),
                ab_cent("R 9.1 Abs. 5 LStR (administrative practice): share rounded down to the cent"),
            )
            result = result + _times(min(share, c.param_amount("employment.work_phone_monthly_cap")), months)
    if account_fee:
        result = result + c.param_amount("employment.account_fee_flat")
    return result
