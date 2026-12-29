"""Rental income (§ 21 EStG, Anlage V, V-FeWo and V-Sonstige).

One source of kind `rental` per property, facts `src.<id>.rental_*`. Amounts are those of the whole
property; `rental_ownership_percent` cuts the result (and a sale gain) to the taxpayer's share. A share
from a separate assessment notice (gesonderte und einheitliche Feststellung) is taken over unchanged.
The year of receipt and payment follows § 11; only rent has its own fields for the turn of the year.
See docs/engine/e3f-rental.md.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, kaufmaennisch_cent
from steuerkern.nodes._common import (
    MONTHS_PER_YEAR,
    ZERO,
    days_in_year,
    fraction_of,
    table,
    total,
    whole_number,
)
from steuerkern.nodes._country import listed_state

KIND = "rental"
BUILDING = "building"
LAND = "land"
NOTICE_SHARE = "notice_share"
MAX_ITEMS = 10
_HUNDRED = 100
_ROUNDING = kaufmaennisch_cent("§§ 7, 21 EStG (no rounding stated, nearest cent)")


def _money(c: Calc, key: str, default: Euro | None = ZERO) -> Euro:
    """An amount that must not be negative; without `default` a missing fact makes the node incomplete."""
    value = c.amount(key) if default is None else c.amount(key, default)
    if value < ZERO:
        raise c.unsupported("negative_amount", f"{key} must not be negative", key)
    return value


def _abroad(c: Calc) -> bool:
    return c.flag(f"src.{c.entity_id}.rental_abroad", False)


def _check_abroad(c: Calc, result: Euro) -> None:
    """Property abroad that Germany taxes: the loss of § 2a and reliefs bound to Germany or the EU."""
    sid = c.entity_id
    inside = c.flag(f"src.{sid}.rental_abroad_eu_eea")
    if result < ZERO and not inside:
        raise c.unsupported(
            "foreign_loss",
            "A loss from property outside the EU and the EEA is offset only within the state (§ 2a Abs. 1 "
            "Satz 1 Nr. 6 EStG) and carried forward by a separate finding",
            f"src.{sid}.rental_abroad_eu_eea",
        )
    monument = c.has_fact(f"src.{sid}.rental_monument_works") and c.get("rental_monument_depreciation") > ZERO
    completion = f"src.{sid}.rental_completion_date"
    declining = c.has_fact(completion) and _declining(c, c.day(completion))
    if monument or (not inside and (c.get("rental_special_depreciation") > ZERO or declining)):
        raise c.unsupported(
            "rental_abroad_relief",
            "§§ 7h, 7i EStG need a building in Germany, § 7 Abs. 5a and § 7b EStG one in the EU or the EEA",
            f"src.{sid}.rental_abroad",
        )
    if c.get("rental_sale_gain") != ZERO:
        raise c.unsupported(
            "rental_abroad_sale",
            "Sale of property abroad within ten years: which state taxes the gain depends on the treaty",
            f"src.{sid}.rental_sold",
        )


def _check_abroad_method(c: Calc) -> None:
    """Only rent that Germany taxes is computed here: without a treaty, or where the treaty leaves it to
    Germany and credits the foreign tax (§ 34c Abs. 1 and 6 EStG)."""
    key = f"src.{c.entity_id}.rental_abroad_method"
    home = f"src.{c.entity_id}.rental_abroad_state"
    method = c.text(key)
    state = listed_state(c, c.text(home), home)
    credited = state in table(c, "foreign.states_without_treaty")
    credited = credited or state in table(c, "foreign.states_with_rent_credited")
    if method == "exempt" and credited:
        raise c.unsupported(
            "rental_abroad_credited",
            "Rent from this state is taxed in Germany and its tax is credited: it is not exempt",
            key,
        )
    if method == "exempt":
        raise c.unsupported(
            "rental_abroad",
            "Rent from abroad that a treaty exempts is no rental income here: enter it as foreign income",
            key,
        )
    if method == "unknown" and not credited:
        raise c.unsupported(
            "foreign_method_unknown",
            "Whether the rent is exempt or the foreign tax is credited depends on the treaty with this state",
            key,
        )
    if method not in ("credit", "unknown"):
        raise c.unsupported("unknown_choice", f"{key}: unknown value", key)


def _kind(c: Calc) -> str:
    sid = c.entity_id
    if _abroad(c):
        _check_abroad_method(c)
    kind = c.text(f"src.{sid}.rental_property_type")
    if kind not in (BUILDING, LAND, NOTICE_SHARE):
        raise c.unsupported(
            "unknown_choice",
            f"Unknown rental property type of source {sid}",
            f"src.{sid}.rental_property_type",
        )
    return kind


def _percent(c: Calc, amount: Euro, percent: Decimal) -> Euro:
    return fraction_of(amount, percent, _HUNDRED, _ROUNDING)


def _ownership(c: Calc) -> Decimal:
    percent = c.number(f"src.{c.entity_id}.rental_ownership_percent", Decimal(_HUNDRED))
    if not 0 < percent <= _HUNDRED:
        raise c.unsupported(
            "number_out_of_range",
            "The ownership share must be above 0 and at most 100 percent",
            f"src.{c.entity_id}.rental_ownership_percent",
        )
    return percent


def _date_number(day: date) -> int:
    """A date as YYYYMMDD, the form of the date limits in the rule files."""
    return day.year * 10000 + day.month * 100 + day.day


def _end_date(c: Calc) -> date | None:
    key = f"src.{c.entity_id}.rental_end_date"
    return c.day(key) if c.has_fact(key) else None


def _months_used(year: int, start: date, end: date | None) -> int:
    """Months of `year` with depreciation: from the month of `start` to the month before `end`."""
    if start.year > year or (end is not None and end.year < year):
        return 0
    first = start.month if start.year == year else 1
    last = end.month - 1 if end is not None and end.year == year else MONTHS_PER_YEAR
    return max(0, last - first + 1)


def _vat(c: Calc, name: str) -> Euro:
    """Receipts and costs of a letting with VAT (§ 9 UStG): VAT counts like any payment (§ 11)."""
    sid = c.entity_id
    if not c.flag(f"src.{sid}.rental_vat", False):
        return ZERO
    return _money(c, f"src.{sid}.rental_vat_{name}")


# -- receipts ------------------------------------------------------------------------------------------


@node("rental_receipts", entity="source", citation="§ 21 Abs. 1, § 8 Abs. 1, § 11 Abs. 1 EStG")
def rental_receipts(c: Calc) -> Euro:
    """Rent, garages and advertising space, service charges, back payments, kept deposits, subsidies and VAT
    (collected from tenants or refunded by the tax office) received for the year.

    § 11 Abs. 1 Satz 2: recurring rent paid shortly before or after the turn of the year (ten days)
    belongs to the year it is for. `rental_rent` is what arrived in the calendar year; the three turn of
    year fields move single payments.
    """
    sid = c.entity_id
    rent = (
        _money(c, f"src.{sid}.rental_rent", None)
        + _money(c, f"src.{sid}.rental_december_paid_in_january")
        - _money(c, f"src.{sid}.rental_previous_december_paid_in_january")
        - _money(c, f"src.{sid}.rental_january_paid_in_december")
    )
    if rent < ZERO:
        raise c.unsupported(
            "rental_corrections_too_high",
            "The turn of year corrections are higher than the rent received",
            f"src.{sid}.rental_january_paid_in_december",
        )
    return total(
        (
            rent,
            _money(c, f"src.{sid}.rental_garages"),
            _vat(c, "collected") + _vat(c, "refunded"),
            _money(c, f"src.{sid}.rental_service_charges"),
            _money(c, f"src.{sid}.rental_back_payments"),
            _money(c, f"src.{sid}.rental_deposits_kept"),
            _money(c, f"src.{sid}.rental_subsidies"),
        )
    )


# -- maintenance ---------------------------------------------------------------------------------------


def _building_cost(c: Calc) -> Euro:
    """Acquisition or construction cost of the building: total cost minus the land (§ 7 Abs. 4)."""
    sid = c.entity_id
    cost = _money(c, f"src.{sid}.rental_cost_total", None) - _money(c, f"src.{sid}.rental_land_cost", None)
    if cost < ZERO:
        raise c.unsupported(
            "rental_land_cost_too_high",
            "The land cost is higher than the total cost",
            f"src.{sid}.rental_land_cost",
        )
    return cost


def _near_acquisition(c: Calc) -> bool:
    """§ 6 Abs. 1 Nr. 1a: works within three years above 15 % of the building cost, without VAT."""
    net = _money(c, f"src.{c.entity_id}.rental_modernisation_net_3y")
    if net == ZERO:
        return False
    limit = _percent(c, _building_cost(c), c.param_number("rental.near_acquisition_percent"))
    return net > limit


@node("rental_near_acquisition_cost", entity="source", citation="§ 6 Abs. 1 Nr. 1a, § 9 Abs. 5 EStG")
def rental_near_acquisition_cost(c: Calc) -> Euro:
    """Works near the acquisition that become building cost (gross, all three years); 0 below the limit."""
    if _kind(c) != BUILDING or not _near_acquisition(c):
        return ZERO
    return _money(c, f"src.{c.entity_id}.rental_modernisation_gross_3y", None)


@node("rental_spread_maintenance", entity="source", citation="§ 82b EStDV, § 11 Abs. 2, §§ 11a, 11b EStG")
def rental_spread_maintenance(c: Calc) -> Euro:
    """This year's part of larger maintenance spread over two to five years.

    Each part is amount / years, cents rounded down, the last year takes the rest. When the letting ends
    or the property is sold in the year, everything not yet deducted is deducted (Abs. 2).
    """
    sid = c.entity_id
    count = whole_number(c, f"src.{sid}.rental_spread_count", MAX_ITEMS)
    if count == 0:
        return ZERO
    certified = c.flag(
        f"src.{sid}.rental_spread_certified", False
    )  # §§ 11a, 11b EStG: any use of the building
    if not certified and not c.flag(f"src.{sid}.rental_mainly_residential"):
        raise c.unsupported(
            "rental_spread_not_allowed",
            "§ 82b EStDV needs a building used mainly for living",
            f"src.{sid}.rental_mainly_residential",
        )
    shortest = int(c.param_number("rental.spread_min_years"))
    longest = int(c.param_number("rental.spread_max_years"))
    end = _end_date(c)
    result = ZERO
    for n in range(1, count + 1):
        amount = _money(c, f"src.{sid}.rental_spread_{n}_amount", None)
        years = whole_number(c, f"src.{sid}.rental_spread_{n}_years", longest, required=True)
        paid = whole_number(c, f"src.{sid}.rental_spread_{n}_year", c.year, required=True)
        if years < shortest:
            raise c.unsupported(
                "rental_spread_not_allowed",
                f"§ 82b EStDV spreads over {shortest} to {longest} years",
                f"src.{sid}.rental_spread_{n}_years",
            )
        if c.flag(f"src.{sid}.rental_spread_{n}_near_acquisition", False) and _near_acquisition(c):
            continue  # building cost, depreciated instead
        number = c.year - paid + 1
        if number > years or (end is not None and end.year < c.year):
            continue
        part = fraction_of(amount, 1, years, kaufmaennisch_cent("§ 82b Abs. 1 EStDV (equal parts)"))
        rest = amount - total([part] * (number - 1))
        ending = end is not None and end.year == c.year
        result = result + (rest if ending or number == years else part)
    return result


# -- depreciation --------------------------------------------------------------------------------------


def _start_date(c: Calc) -> date:
    """Depreciation starts when the finished building is yours: the later of acquisition and completion."""
    sid = c.entity_id
    return max(c.day(f"src.{sid}.rental_acquired_date"), c.day(f"src.{sid}.rental_completion_date"))


def _own_start(c: Calc, start: date) -> date:
    """First day of the taxpayer's own depreciation.

    Who inherited the property or got it as a gift goes on with the depreciation of the previous owner (§ 11d
    EStDV): `rental_acquired_date` is then the date of the previous owner, `rental_own_since` the own one.
    """
    sid = c.entity_id
    if not c.flag(f"src.{sid}.rental_free_of_charge", False):
        return start
    own = c.day(f"src.{sid}.rental_own_since")
    if own < c.day(f"src.{sid}.rental_acquired_date"):
        raise c.unsupported(
            "rental_owner_dates",
            "The property was inherited or given before the previous owner had it",
            f"src.{sid}.rental_own_since",
        )
    return max(own, start)


def _life_months(c: Calc, completion: date) -> tuple[Decimal, Decimal]:
    """(numerator, denominator): the useful life in months under § 7 Abs. 4."""
    if completion.year >= c.param_number("rental.completion_new_from_year"):
        rate, limit = c.param_number("rental.rate_new"), "rental.short_life_limit_new"
    elif completion.year >= c.param_number("rental.completion_old_before_year"):
        rate, limit = c.param_number("rental.rate_standard"), "rental.short_life_limit_standard"
    else:
        rate, limit = c.param_number("rental.rate_old"), "rental.short_life_limit_old"
    key = f"src.{c.entity_id}.rental_useful_life_years"
    if c.has_fact(key):
        life = c.number(key)
        if life <= 0:
            raise c.unsupported("useful_life_invalid", "The useful life must be above 0", key)
        if life < c.param_number(limit):
            return life * MONTHS_PER_YEAR, Decimal(1)
    # 100 % / rate years
    return Decimal(_HUNDRED * MONTHS_PER_YEAR), rate


def _declining(c: Calc, completion: date) -> bool:
    sid = c.entity_id
    if not c.flag(f"src.{sid}.rental_declining", False):
        return False
    began = _date_number(c.day(f"src.{sid}.rental_declining_start_date"))
    if (
        completion.year < c.param_number("rental.completion_new_from_year")
        or c.day(f"src.{sid}.rental_acquired_date").year > completion.year
        or not c.param_number("rental.declining_start_after")
        < began
        < c.param_number("rental.declining_start_before")
    ):
        raise c.unsupported(
            "rental_declining_not_allowed",
            "§ 7 Abs. 5a EStG: declining depreciation needs a new residential building bought or built by "
            "the end of the completion year, started or contracted inside the statutory dates",
            f"src.{sid}.rental_declining",
        )
    return True


def _depreciation_of_year(c: Calc) -> tuple[Euro, Euro]:
    """(depreciation of the taxpayer, that of the previous owner in the months before the transfer)."""
    sid = c.entity_id
    completion = c.day(f"src.{sid}.rental_completion_date")
    start = _start_date(c)
    end = _end_date(c)
    own_months = _months_used(c.year, _own_start(c, start), end)
    base = _building_cost(c) + c.get("rental_near_acquisition_cost")
    if own_months == 0:
        return ZERO, ZERO
    months = _months_used(c.year, start, end)
    numerator, denominator = _life_months(c, completion)
    elapsed = max(0, (c.year - start.year) * MONTHS_PER_YEAR - (start.month - 1))
    declining = _declining(c, completion)
    switched = declining and c.flag(f"src.{sid}.rental_declining_switched", False)
    after_special = c.flag(f"src.{sid}.rental_special", False) and c.year > start.year + int(
        c.param_number("rental.special_years_after")
    )
    key = f"src.{sid}.rental_depreciation_before"
    if elapsed == 0:
        before = ZERO
    elif declining or after_special:
        before = _money(c, key, None)
    else:
        scheduled = fraction_of(base, elapsed * denominator, numerator, _ROUNDING)
        before = _money(c, key, min(base, scheduled))
    rest = max(ZERO, base - before)

    def used(count: int) -> Euro:
        """Depreciation of the first `count` months of the year, at most the rest."""
        if count == 0:
            return ZERO
        if declining and not switched:
            rate = c.param_number("rental.declining_rate")
            return min(rest, fraction_of(rest, rate * count, _HUNDRED * MONTHS_PER_YEAR, _ROUNDING))
        if switched or after_special:
            remaining = numerator - elapsed * denominator
            if remaining <= 0:
                return rest
            return min(rest, fraction_of(rest, count * denominator, remaining, _ROUNDING))
        return min(rest, fraction_of(base, count * denominator, numerator, _ROUNDING))

    previous = used(months - own_months)
    return used(months) - previous, previous


@node(
    "rental_depreciation",
    entity="source",
    citation="§ 7 Abs. 1 Satz 4, Abs. 4 und 5a, § 7a Abs. 9 EStG, § 11d EStDV",
)
def rental_depreciation(c: Calc) -> Euro:
    """Depreciation of the building: straight-line (2, 2.5, 3 % or a shorter useful life) or declining 5 %.

    First year by months (from the month of acquisition), last year up to the month before the letting
    ends. After the switch from declining, or after the special depreciation period, the remaining value
    is spread over the remaining useful life (§ 7 Abs. 5a Satz 8, § 7a Abs. 9). An heir or a person who got
    the property as a gift goes on where the previous owner stopped (§ 11d EStDV).
    """
    return _depreciation_of_year(c)[0] if _kind(c) == BUILDING else ZERO


@node("rental_special_depreciation", entity="source", citation="§ 7b EStG, § 52 Abs. 15a EStG")
def rental_special_depreciation(c: Calc) -> Euro:
    """Special depreciation for new rental flats: up to 5 % a year in the first four years.

    Zero when the flat costs more per square metre than the limit, when the other conditions are not met,
    outside the four years, or after 2026 for building applications of the first window.
    """
    sid = c.entity_id
    if not c.flag(f"src.{sid}.rental_special", False):
        return ZERO
    if _kind(c) != BUILDING:
        raise c.unsupported(
            "rental_special_not_allowed", "§ 7b EStG applies to new flats only", f"src.{sid}.rental_special"
        )
    applied = _date_number(c.day(f"src.{sid}.rental_special_application_date"))
    for window in ("old", "new"):
        after = c.param_number(f"rental.special_{window}_application_after")
        if after < applied < c.param_number(f"rental.special_{window}_application_before"):
            break
    else:
        raise c.unsupported(
            "rental_special_not_allowed",
            "§ 7b EStG: the building application is outside the statutory periods",
            f"src.{sid}.rental_special_application_date",
        )
    start = _start_date(c)
    end = _end_date(c)
    if c.day(f"src.{sid}.rental_acquired_date").year > c.day(f"src.{sid}.rental_completion_date").year:
        raise c.unsupported(
            "rental_special_not_allowed",
            "§ 7b Abs. 1 Satz 2 EStG: a bought flat is new only in its completion year",
            f"src.{sid}.rental_special",
        )
    if _own_start(c, start).year == c.year and c.flag(f"src.{sid}.rental_free_of_charge", False):
        raise c.unsupported(
            "rental_special_transfer_year",
            "§ 7b EStG in the year of an inheritance or a gift: the split between both owners is not settled",
            f"src.{sid}.rental_own_since",
        )
    last = start.year + int(c.param_number("rental.special_years_after"))
    if window == "old":
        last = min(last, int(c.param_number("rental.special_old_last_year")))
    if not start.year <= c.year <= last or (end is not None and end.year <= c.year):
        return ZERO
    if not c.flag(f"src.{sid}.rental_special_conditions_met"):
        return ZERO
    area = c.number(f"src.{sid}.rental_special_living_area")
    if area <= 0:
        raise c.unsupported(
            "number_out_of_range", "The living area must be above 0", f"src.{sid}.rental_special_living_area"
        )
    base = _building_cost(c) + c.get("rental_near_acquisition_cost")
    limit = c.param_amount(f"rental.special_{window}_cost_limit_sqm")
    if base > limit.mal(area, _ROUNDING):
        return ZERO
    capped = min(base, c.param_amount(f"rental.special_{window}_base_cap_sqm").mal(area, _ROUNDING))
    return _percent(c, capped, c.param_number("rental.special_rate"))


@node("rental_furniture_depreciation", entity="source", citation="§ 7 Abs. 1 EStG, § 9 Abs. 1 Nr. 7 EStG")
def rental_furniture_depreciation(c: Calc) -> Euro:
    """Furniture and fitted kitchens: straight-line over their useful life, first and last year by months."""
    sid = c.entity_id
    count = whole_number(c, f"src.{sid}.rental_furniture_count", MAX_ITEMS)
    end = _end_date(c)
    result = ZERO
    for n in range(1, count + 1):
        cost = _money(c, f"src.{sid}.rental_furniture_{n}_cost", None)
        years = whole_number(c, f"src.{sid}.rental_furniture_{n}_years", 50, required=True)
        bought = c.day(f"src.{sid}.rental_furniture_{n}_date")
        if years == 0:
            raise c.unsupported(
                "useful_life_invalid",
                "The useful life must be at least one year",
                f"src.{sid}.rental_furniture_{n}_years",
            )
        months = _months_used(c.year, bought, end)
        if months == 0:
            continue
        before = max(0, (c.year - bought.year) * MONTHS_PER_YEAR - (bought.month - 1))
        life = years * MONTHS_PER_YEAR
        upto = min(cost, fraction_of(cost, before + months, life, _ROUNDING))
        result = result + upto - min(cost, fraction_of(cost, before, life, _ROUNDING))
    return result


# -- deductible part and result ------------------------------------------------------------------------


@node("rental_shared_costs", entity="source", citation="§ 9 Abs. 1 EStG")
def rental_shared_costs(c: Calc) -> Euro:
    """Costs of the whole property before the split into rented and private use: interest and financing
    costs (never repayment), property tax, insurance, management, repairs, travel, other costs, works near
    the acquisition that stay below the 15 % limit, spread maintenance and all depreciation."""
    if _kind(c) == NOTICE_SHARE:
        return ZERO
    sid = c.entity_id
    works = ZERO if _near_acquisition(c) else _money(c, f"src.{sid}.rental_modernisation_gross_year")
    return total(
        (
            _money(c, f"src.{sid}.rental_loan_interest"),
            _money(c, f"src.{sid}.rental_financing_costs"),
            _money(c, f"src.{sid}.rental_property_tax"),
            _money(c, f"src.{sid}.rental_insurance"),
            _money(c, f"src.{sid}.rental_management"),
            _money(c, f"src.{sid}.rental_repairs"),
            _money(c, f"src.{sid}.rental_travel"),
            _money(c, f"src.{sid}.rental_other_costs"),
            works,
            c.get("rental_spread_maintenance"),
            c.get("rental_depreciation"),
            c.get("rental_special_depreciation"),
            c.get("rental_monument_depreciation"),
            c.get("rental_furniture_depreciation"),
        )
    )


def _area_share(c: Calc) -> tuple[Decimal, Decimal]:
    sid = c.entity_id
    if not c.has_fact(f"src.{sid}.rental_area_total"):
        return Decimal(1), Decimal(1)
    whole = c.number(f"src.{sid}.rental_area_total")
    rented = c.number(f"src.{sid}.rental_area_rented")
    if whole <= 0 or not 0 <= rented <= whole:
        raise c.unsupported(
            "rental_area_contradicts",
            "The rented area must lie between 0 and the whole area",
            f"src.{sid}.rental_area_rented",
        )
    return rented, whole


def _time_share(c: Calc) -> tuple[Decimal, Decimal]:
    """Share of the year that counts as letting.

    With private use, vacancy is split in the ratio of letting to private use (BFH, 6 November 2001,
    IX R 97/00): rented / (rented + own). Without private use, vacancy counts as letting while you intend
    to let, else only the rented days count.
    """
    sid = c.entity_id
    days = days_in_year(c.year)
    rented = whole_number(c, f"src.{sid}.rental_days_rented", days)
    own = whole_number(c, f"src.{sid}.rental_days_own_use", days)
    vacant = whole_number(c, f"src.{sid}.rental_days_vacant", days)
    if rented + own + vacant > days:
        raise c.unsupported(
            "rental_days_too_many",
            "Rented, own use and vacant days are more than the year has",
            f"src.{sid}.rental_days_rented",
        )
    if own > 0:
        if c.flag(f"src.{sid}.rental_holiday_flat", False) and not c.flag(
            f"src.{sid}.rental_holiday_surplus_forecast"
        ):
            raise c.unsupported(
                "holiday_flat_without_forecast",
                "Holiday flat with own use and no positive surplus forecast (hobby, Liebhaberei)",
                f"src.{sid}.rental_holiday_surplus_forecast",
            )
        return Decimal(rented), Decimal(rented + own)
    if vacant > 0 and not c.flag(f"src.{sid}.rental_intention_to_let"):
        return Decimal(rented), Decimal(rented + vacant)
    return Decimal(1), Decimal(1)


def _rent_share(c: Calc) -> tuple[Decimal, Decimal]:
    """§ 21 Abs. 2: share of the costs that belongs to the paid part of a cheap letting."""
    sid = c.entity_id
    if not c.flag(f"src.{sid}.rental_reduced_rent", False):
        return Decimal(1), Decimal(1)
    agreed = _money(c, f"src.{sid}.rental_rent_monthly", None).betrag
    local = _money(c, f"src.{sid}.rental_local_rent_monthly", None).betrag
    if local == 0:
        raise c.unsupported(
            "rental_local_rent_missing",
            "The local market rent must be above 0",
            f"src.{sid}.rental_local_rent_monthly",
        )
    if agreed * _HUNDRED >= local * c.param_number("rental.reduced_rent_full_from"):
        return Decimal(1), Decimal(1)
    if agreed * _HUNDRED >= local * c.param_number("rental.reduced_rent_split_below") and c.flag(
        f"src.{sid}.rental_surplus_forecast"
    ):
        return Decimal(1), Decimal(1)
    return agreed, local


@node("rental_deductible_costs", entity="source", citation="§ 9 Abs. 1, § 21 Abs. 2 EStG")
def rental_deductible_costs(c: Calc) -> Euro:
    """Werbungskosten: the shared costs times area, time and rent share, plus costs of the rented part
    alone (which only the rent share cuts; VAT is paid only for a rented part). Rounded once to the
    cent."""
    if _kind(c) == NOTICE_SHARE:
        return ZERO
    shared = c.get("rental_shared_costs")
    direct = _money(c, f"src.{c.entity_id}.rental_direct_costs") + _vat(c, "paid") + _vat(c, "input")
    area, whole = _area_share(c)
    time, year = _time_share(c)
    rent, local = _rent_share(c)
    return fraction_of(shared, area * time * rent, whole * year * local, _ROUNDING) + fraction_of(
        direct, rent, local, _ROUNDING
    )


def _check_photovoltaics(c: Calc) -> None:
    """§ 3 Nr. 72: an exempt system is left out entirely (§ 3c Abs. 1); a larger one is a trade business."""
    sid = c.entity_id
    if not c.flag(f"src.{sid}.rental_pv", False):
        return
    size = c.number(f"src.{sid}.rental_pv_kwp")
    units = whole_number(c, f"src.{sid}.rental_pv_units", 1000, required=True)
    limit = c.param_number("rental.pv_limit_per_unit")
    before_2025 = c.year < c.param_number("rental.pv_new_rules_from_year") or c.flag(
        f"src.{sid}.rental_pv_before_2025"
    )
    if before_2025 and not c.flag(f"src.{sid}.rental_pv_single_family"):
        limit = c.param_number("rental.pv_old_limit_per_unit")
    owner = next(s.taxpayer_id for s in c.assessment.sources if s.id == sid)
    whole = sum(
        (
            c.number(f"src.{other}.rental_pv_kwp")
            for other in c.assessment.sources_of(owner, KIND)
            if c.flag(f"src.{other}.rental_pv", False)
        ),
        Decimal(0),
    )
    if size > limit * units or whole > c.param_number("rental.pv_limit_total"):
        raise c.unsupported(
            "photovoltaics_too_large",
            "Photovoltaic system above the limits of § 3 Nr. 72 EStG: taxable as a trade business, not "
            "as rental income",
            f"src.{sid}.rental_pv_kwp",
        )


@node("rental_property_income", entity="source", citation="§ 21 Abs. 1, § 2 Abs. 2 Satz 1 Nr. 2 EStG")
def rental_property_income(c: Calc) -> Euro:
    """Income of one property (may be negative): receipts minus deductible costs, times the own share."""
    if _kind(c) == NOTICE_SHARE:
        result = c.amount(f"src.{c.entity_id}.rental_notice_share")
    else:
        _check_photovoltaics(c)
        result = c.get("rental_receipts") - c.get("rental_deductible_costs")
        result = _percent(c, result, _ownership(c))
    if _abroad(c):
        _check_abroad(c, result)
    return result


@node("rental_income", entity="taxpayer", citation="§ 2 Abs. 1 Satz 1 Nr. 6, § 21 EStG")
def rental_income(c: Calc) -> Euro:
    """Income from letting of all properties of the taxpayer; losses offset other income (§ 2 Abs. 3)."""
    return total(c.get("rental_property_income", sid) for sid in c.assessment.sources_of(c.entity_id, KIND))


# -- sale within ten years -----------------------------------------------------------------------------


@node("rental_sale_gain", entity="source", citation="§ 23 Abs. 1 Satz 1 Nr. 1, Abs. 3 Satz 1 und 4 EStG")
def rental_sale_gain(c: Calc) -> Euro:
    """Gain or loss of a sale within ten years: price minus sale costs minus the cost less depreciation."""
    sid = c.entity_id
    if not c.flag(f"src.{sid}.rental_sold", False):
        return ZERO
    kind = _kind(c)
    if kind == NOTICE_SHARE:
        raise c.unsupported(
            "rental_sale_in_partnership",
            "A sale inside a partnership or fund is part of its separate assessment",
            f"src.{sid}.rental_sold",
        )
    sold = c.day(f"src.{sid}.rental_sale_contract_date")
    if sold.year != c.year:
        raise c.unsupported(
            "rental_sale_outside_year",
            "The sale contract must be dated in the assessment year (§ 23, § 11 EStG)",
            f"src.{sid}.rental_sale_contract_date",
        )
    bought = c.day(f"src.{sid}.rental_purchase_contract_date")
    years = int(c.param_number("rental.private_sale_years"))
    if (sold.year - bought.year, sold.month, sold.day) > (years, bought.month, bought.day):
        return ZERO
    area, whole = _area_share(c)
    if area != whole or whole_number(c, f"src.{sid}.rental_days_own_use", days_in_year(c.year)) > 0:
        raise c.unsupported(
            "rental_sale_own_use",
            "Sale within ten years of a property you also used yourself (§ 23 Abs. 1 Satz 3)",
            f"src.{sid}.rental_sold",
        )
    cost = _money(c, f"src.{sid}.rental_cost_total", None)
    if kind == BUILDING:
        if _end_date(c) is None:
            raise c.unsupported(
                "rental_end_date_missing",
                "A sold building needs the date the letting ended (handover)",
                f"src.{sid}.rental_end_date",
            )
        deducted = (
            _money(c, f"src.{sid}.rental_depreciation_before", None)
            + c.get("rental_depreciation")
            + _depreciation_of_year(c)[1]
            + c.get("rental_special_depreciation")
        )
        cost = cost + c.get("rental_near_acquisition_cost") - deducted
        cost = cost + c.get("rental_monument_book_value")
    gain = _money(c, f"src.{sid}.rental_sale_price", None) - _money(c, f"src.{sid}.rental_sale_costs") - cost
    return _percent(c, gain, _ownership(c))


@node("rental_sale_gains", entity="taxpayer", citation="§ 23 Abs. 3 EStG")
def rental_sale_gains(c: Calc) -> Euro:
    """Sum of the sale gains and losses of the taxpayer's rental properties, part of the private sales."""
    return total(c.get("rental_sale_gain", sid) for sid in c.assessment.sources_of(c.entity_id, KIND))
