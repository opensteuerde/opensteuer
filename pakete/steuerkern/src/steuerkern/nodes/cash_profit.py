"""Profit by cash accounting (§ 4 Abs. 3 EStG, the groups of Anlage EÜR) for business and self-employed
sources with `src.<id>.cash_accounting`. See docs/engine/e3g-business.md.

Amounts count in the year in which they are paid (§ 11 EStG). With regular VAT the groups are entered net,
VAT received, paid and settled with the tax office separately; a small business (§ 19 UStG) enters what it
received and paid.
"""

from __future__ import annotations

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, ab_cent
from steuerkern.nodes._business_cars import MAX_CARS
from steuerkern.nodes._common import MONTHS_PER_YEAR, ZERO, days_in_year, fraction_of, total, whole_number
from steuerkern.nodes._home_office import (
    cash_accounting_sources,
    day_rate_days,
    room_months,
    uses_flat_expenses,
)
from steuerkern.nodes.assets import asset_years, money, percent_of
from steuerkern.nodes.business_cars import MAX_FAMILY_TRIPS, commutes_by_car, family_trips_by_car
from steuerkern.nodes.employment import _routes, km_tiers, tiered_km_amount
from steuerkern.nodes.work_expenses import MAX_KM, _business_trips, _double_household

MAX_GIFT_RECIPIENTS = 100
INCOME_GROUPS = (
    "eur_revenue",
    "eur_revenue_tax_free",
    "eur_vat_collected",
    "eur_vat_refunded",
    "eur_private_use",
    "eur_other_income",
)
EXPENSE_GROUPS = (
    "eur_goods",
    "eur_services",
    "eur_staff",
    "eur_rent",
    "eur_insurance",
    "eur_office",
    "eur_advertising",
    "eur_consulting",
    "eur_training",
    "eur_repairs",
    "eur_other_costs",
    "eur_input_vat",
    "eur_vat_paid",
    "eur_interest_investment",
    "eur_interest_other",
)
# A small business has no VAT to collect, get back or deduct (§ 19 Abs. 1 UStG); VAT paid to the office
# stays possible (reverse charge).
REGULAR_VAT_ONLY = ("eur_vat_collected", "eur_vat_refunded", "eur_input_vat")


def _group(c: Calc, sid: str, name: str) -> Euro:
    return money(c, f"src.{sid}.{name}")


def _meals_and_gifts(c: Calc, sid: str) -> Euro:
    """§ 4 Abs. 5 Satz 1 Nr. 2: 70 percent of business meals. Nr. 1: gifts per recipient and year only up
    to the limit (cost without deductible VAT), otherwise nothing of them."""
    result = percent_of(_group(c, sid, "eur_meals"), c.param_number("business.meals_deductible_percent"))
    limit = c.param_amount("business.gift_limit")
    for n in range(1, whole_number(c, f"src.{sid}.eur_gift_items", MAX_GIFT_RECIPIENTS) + 1):
        gift = money(c, f"src.{sid}.eur_gift_{n}_amount", None)
        if gift <= limit:
            result = result + gift
    return result


def _phone(c: Calc, sid: str) -> Euro:
    costs = _group(c, sid, "eur_phone_costs")
    if costs == ZERO:
        return ZERO
    share = whole_number(c, f"src.{sid}.eur_phone_business_percent", 100, required=True)
    return percent_of(costs, share)


def _vehicle(c: Calc, sid: str) -> Euro:
    """Business trips with a private car per kilometre, running costs of a business vehicle, or both."""
    kind = c.text(f"src.{sid}.eur_vehicle", "none")
    if c.has_fact(f"src.{sid}.travel_car_km") and c.number(f"src.{sid}.travel_car_km") != 0:
        raise c.unsupported(
            "car_trips_entered_twice",
            f"Source {sid}: enter business kilometres only once, as vehicle kilometres",
            f"src.{sid}.eur_vehicle_km",
        )
    if kind not in ("none", "private", "business"):
        raise c.unsupported(
            "unknown_choice", f"Source {sid}: unknown vehicle choice", f"src.{sid}.eur_vehicle"
        )
    km = whole_number(c, f"src.{sid}.eur_vehicle_km", MAX_KM, required=kind == "private")
    costs = _group(c, sid, "eur_vehicle_costs")
    if (kind == "none" and km) or (kind != "business" and costs != ZERO):
        raise c.unsupported(
            "vehicle_choice_contradicts",
            f"Source {sid}: vehicle kilometres or costs do not match the vehicle choice",
            f"src.{sid}.eur_vehicle",
        )
    if kind == "business":
        c.flag(f"src.{sid}.eur_vehicle_private_use")  # has to be answered, see `business_cars`
    return costs + c.param_amount("employment.business_travel_car_rate").mal(
        km, ab_cent("§ 9 Abs. 1 Satz 3 Nr. 4a Satz 2 EStG: rate per km times whole km (exact)")
    )


def _commute_amount(c: Calc, km: int, days: int) -> Euro:
    return tiered_km_amount(
        km_tiers(c, "employment.commuting_allowance_tiers"),
        km,
        days,
        "§ 9 Abs. 1 Satz 3 Nr. 4 EStG: rate per full km (exact)",
    )


def _commute_distance(c: Calc, sid: str) -> tuple[int, int]:
    """Kilometres and days; one without the other is asked for."""
    km_key, days_key = f"src.{sid}.eur_commute_km", f"src.{sid}.eur_commute_days"
    km = whole_number(c, km_key, MAX_KM, required=c.has_fact(days_key) and c.number(days_key) != 0)
    return km, whole_number(c, days_key, days_in_year(c.year), required=km > 0)


def _limited_elsewhere(c: Calc, sid: str) -> Euro:
    """Commuting without an own car for the other activities of the person."""
    owner = next(s.taxpayer_id for s in c.assessment.sources if s.id == sid)
    result = ZERO
    for other in cash_accounting_sources(c, owner):
        km, days = _commute_distance(c, other)
        if other == sid or not km or not days or uses_flat_expenses(c, other) or commutes_by_car(c, other):
            continue
        if not c.flag(f"src.{other}.eur_commute_own_car"):
            result = result + _commute_amount(c, km, days)
    for job in c.assessment.sources_of(owner, "employment"):
        result = result + total(_commute_amount(c, km, days) for km, days, own in _routes(c, job) if not own)
    return result


def _commute(c: Calc, sid: str) -> Euro:
    """§ 4 Abs. 5 Satz 1 Nr. 6: home to business premises at the commuting allowance; tickets for public
    transport instead where they cost more (§ 9 Abs. 2 Satz 2)."""
    tickets = _group(c, sid, "eur_commute_public_costs")
    km, days = _commute_distance(c, sid)
    if km == 0 or days == 0:
        return tickets
    amount = _commute_amount(c, km, days)
    if commutes_by_car(c, sid):  # the costs of these trips are taken out by `business_car_commuting_cut`
        if tickets != ZERO:
            raise c.unsupported(
                "commute_tickets_and_car",
                f"Source {sid}: tickets for public transport together with trips to the business by "
                "business car are not supported; only one of them can be entered",
                f"src.{sid}.eur_commute_public_costs",
            )
        return amount
    if not c.flag(f"src.{sid}.eur_commute_own_car"):
        cap = c.param_amount("employment.commuting_allowance_cap")
        elsewhere = _limited_elsewhere(c, sid)
        if elsewhere > ZERO and amount + elsewhere > cap:
            raise c.unsupported(
                "commute_cap_several_activities",
                f"Source {sid}: trips without an own car for several activities exceed 4,500 EUR together; "
                "how the limit is split between them is not stated (§ 9 Abs. 1 Satz 3 Nr. 4 Satz 2 EStG)",
                f"src.{sid}.eur_commute_own_car",
            )
        amount = min(amount, cap)
    return max(amount, tickets)


def _travel(c: Calc, sid: str) -> Euro:
    """Business trips and double household with the employee rules (§ 4 Abs. 5 Satz 1 Nr. 5 and 6a)."""
    for name in ("travel_reimbursement", "dhh_reimbursement"):
        if c.has_fact(f"src.{sid}.{name}") and c.amount(f"src.{sid}.{name}") != ZERO:
            raise c.unsupported(
                "reimbursement_as_revenue",
                f"Source {sid}: enter reimbursements by clients as revenue, not as {name}",
                f"src.{sid}.{name}",
            )
    result = ZERO
    if c.flag(f"src.{sid}.business_travel", False):
        result = result + _business_trips(c, sid)
    if c.flag(f"src.{sid}.double_household", False):
        if c.flag(f"src.{sid}.dhh_company_car", False):
            raise c.unsupported(
                "own_car_as_company_car",
                f"Source {sid}: a car of the own business is not a car of an employer; enter the family "
                "trips with the business car",
                f"src.{sid}.dhh_company_car",
            )
        if family_trips_by_car(c, sid):
            if not c.flag(f"src.{sid}.dhh_own_household"):
                raise c.unsupported(
                    "family_trips_without_household",
                    f"Source {sid}: without an own household there are no family trips, they are private "
                    "trips",
                    f"src.{sid}.dhh_own_household",
                )
            if whole_number(c, f"src.{sid}.dhh_first_last_trips", 2):
                raise c.unsupported(
                    "car_trips_entered_twice",
                    f"Source {sid}: the first and the last trip with a business car are already in its costs",
                    f"src.{sid}.dhh_first_last_trips",
                )
        result = result + _double_household(c, sid)
    return result


@node(
    "business_home_office",
    entity="source",
    citation="§ 4 Abs. 5 Satz 1 Nr. 6b und 6c EStG",
)
def business_home_office(c: Calc) -> Euro:
    """Home office of the source: the room (actual costs or 105 EUR per month) and the day rate. The cap of
    the day rate is shared by all business sources and the employment of the person."""
    sid = c.entity_id
    owner = next(s.taxpayer_id for s in c.assessment.sources if s.id == sid)
    sources = cash_accounting_sources(c, owner)
    if sum(room_months(c, other) for other in sources) > MONTHS_PER_YEAR:
        raise c.unsupported(
            "room_months_too_many",
            "The home office room months of all sources add up to more than 12",
            f"src.{sid}.home_office_room_months",
        )
    room = ZERO
    months = room_months(c, sid)
    if months:
        lump_sum = fraction_of(
            c.param_amount("employment.home_office_room_lump_sum"),
            months,
            MONTHS_PER_YEAR,
            ab_cent("§ 4 Abs. 5 Satz 1 Nr. 6b Satz 4 EStG: 1/12 of the lump sum, exact cents"),
        )
        room = max(money(c, f"src.{sid}.home_office_room_costs"), lump_sum)
    cap = int(c.param_number("employment.home_office_max_days"))
    before = sum(day_rate_days(c, other) for other in sources[: sources.index(sid)])
    days = min(day_rate_days(c, sid), cap - min(before, cap))
    rate = c.param_amount("employment.home_office_daily_rate")
    return room + rate.mal(days, ab_cent("§ 4 Abs. 5 Satz 1 Nr. 6c EStG: days times rate (exact)"))


def _family_allowance(c: Calc, sid: str) -> Euro:
    """Allowance for the family trips with business cars, part of `_double_household`."""
    count = whole_number(c, f"src.{sid}.eur_cars", MAX_CARS)
    trips = sum(
        whole_number(c, f"src.{sid}.eur_car_{n}_family_trips", MAX_FAMILY_TRIPS) for n in range(1, count + 1)
    )
    return tiered_km_amount(
        km_tiers(c, "employment.double_household_trip_tiers"),
        whole_number(c, f"src.{sid}.dhh_trip_km", MAX_KM),
        trips,
        "§ 9 Abs. 1 Satz 3 Nr. 5 Satz 6 EStG: rate per full km (exact)",
    )


@node("nondeductible_expenses", entity="source", citation="§ 4 Abs. 5 Satz 1 Nr. 1, 2 und 6 EStG")
def nondeductible_expenses(c: Calc) -> Euro:
    """Business expenses that do not reduce the profit but count for the withdrawal rule (Anlage SZ): 30
    percent of business meals, gifts above the limit and the costs of commuting and family trips with
    business cars minus the allowances for them."""
    sid = c.entity_id
    gifts = whole_number(c, f"src.{sid}.eur_gift_items", MAX_GIFT_RECIPIENTS)
    spent = _group(c, sid, "eur_meals") + total(
        money(c, f"src.{sid}.eur_gift_{n}_amount", None) for n in range(1, gifts + 1)
    )
    result = spent - _meals_and_gifts(c, sid) + c.get("business_car_commuting_cut")
    if commutes_by_car(c, sid):
        result = result - _commute_amount(c, *_commute_distance(c, sid))
    if family_trips_by_car(c, sid):
        result = result - _family_allowance(c, sid)
    return result


@node("actual_expenses", entity="source", citation="§ 4 Abs. 4, § 11 Abs. 2 EStG")
def actual_expenses(c: Calc) -> Euro:
    """All deductible expenses of the source from the entries, before a flat expense rate replaces them."""
    sid = c.entity_id
    assets = asset_years(c, sid, c.flag(f"src.{sid}.eur_small_business"))
    return (
        total(_group(c, sid, name) for name in EXPENSE_GROUPS)
        + total(a.input_vat + a.reduction for a in assets)
        + c.get("business_depreciation")
        + _meals_and_gifts(c, sid)
        + _phone(c, sid)
        + _vehicle(c, sid)
        + _commute(c, sid)
        + _travel(c, sid)
        + c.get("business_home_office")
        - c.get("business_car_commuting_cut")
    )


@node("flat_expenses_used", entity="source", citation="§ 4 Abs. 4, § 18 Abs. 1 Nr. 1 EStG")
def flat_expenses_used(c: Calc) -> bool:
    """Whether the flat expense rate replaces the actual expenses. It cannot be combined with sales of assets,
    § 7g or cars used privately."""
    sid = c.entity_id
    if not uses_flat_expenses(c, sid):
        return False
    if not c.flag(f"src.{sid}.eur_flat_conditions_met"):
        raise c.unsupported(
            "flat_expenses_not_allowed",
            f"Source {sid}: the conditions of the flat expense rate are not met",
            f"src.{sid}.eur_flat_conditions_met",
        )
    if (
        any(
            a.receipts != ZERO or a.addition != ZERO or a.reduction != ZERO
            for a in asset_years(c, sid, c.flag(f"src.{sid}.eur_small_business"))
        )
        or c.get("investment_deduction") != ZERO
        or whole_number(c, f"src.{sid}.eur_cars", MAX_CARS)
    ):
        raise c.unsupported(
            "flat_expenses_combined",
            f"Source {sid}: a flat expense rate together with the sale of an asset, § 7g EStG or a "
            "business car used privately is not described in the instructions of the tax administration",
            f"src.{sid}.eur_flat_activity",
        )
    return True


@node("flat_expense_advantage", entity="source", citation="§ 4 Abs. 4, § 18 Abs. 1 Nr. 1 EStG")
def flat_expense_advantage(c: Calc) -> Euro:
    """Comparison: flat expense rate minus actual expenses; positive if the flat rate lowers the profit more.
    0 without an activity that has such a rate, without its conditions or with regular VAT.
    With the flat rate chosen, home office days and the room are not part of the actual expenses here."""
    sid = c.entity_id
    if (
        c.text(f"src.{sid}.eur_flat_activity", "none") == "none"
        or not c.flag(f"src.{sid}.eur_flat_conditions_met")
        or not c.flag(f"src.{sid}.eur_small_business")
    ):
        return ZERO
    return c.get("flat_expenses") - c.get("actual_expenses")


@node("cash_surplus", entity="source", citation="§ 4 Abs. 3, § 11 EStG")
def cash_surplus(c: Calc) -> Euro:
    """Business receipts minus deductible business expenses, before the withdrawal rule of § 4 Abs. 4a and
    before the additions and deductions of § 7g."""
    sid = c.entity_id
    receipts = (
        total(_group(c, sid, name) for name in INCOME_GROUPS)
        + total(a.receipts for a in asset_years(c, sid, c.flag(f"src.{sid}.eur_small_business")))
        + c.get("business_car_private_use")
        + c.get("business_car_vat")
    )
    return receipts - c.get("flat_expenses" if c.get("flat_expenses_used") else "actual_expenses")


@node("cash_profit", entity="source", citation="§ 4 Abs. 3 bis 5, § 7g Abs. 1 und 2, § 11 EStG")
def cash_profit(c: Calc) -> Euro:
    """Business receipts minus business expenses of one source (negative: a loss), plus interest that is not
    deductible (§ 4 Abs. 4a) and the additions, minus the deductions of § 7g.

    Not supported: interest from 3,000,000 EUR (interest barrier § 4h) and the cases of `eur_special_items`.
    """
    sid = c.entity_id
    if c.flag(f"src.{sid}.eur_special_items"):
        raise c.unsupported(
            "business_special_items",
            f"Source {sid}: reserves (§§ 6b, 6c), extraordinary or output-based depreciation, "
            "increased depreciation for monuments (§§ 7h, 7i), a "
            "financial year other than the calendar year, change of the profit "
            "determination method, reversal of earlier § 7g deductions in this year, partnership "
            "supplementary accounts, limited loss offsets (§§ 15 Abs. 4, 15a, 15b) and commuting costs "
            "of severely disabled persons (§ 9 Abs. 2 Satz 3) are not supported yet",
            f"src.{sid}.eur_special_items",
        )
    small = c.flag(f"src.{sid}.eur_small_business")
    if small and any(_group(c, sid, name) != ZERO for name in REGULAR_VAT_ONLY):
        raise c.unsupported(
            "small_business_with_vat",
            f"Source {sid}: a small business (§ 19 UStG) has no VAT to collect or deduct",
            f"src.{sid}.eur_small_business",
        )
    interest = _group(c, sid, "eur_interest_other") + _group(c, sid, "eur_interest_investment")
    if interest >= c.param_amount("business.interest_barrier_limit"):
        raise c.unsupported(
            "interest_barrier",
            f"Source {sid}: interest barrier (§ 4h EStG) is not supported yet",
            f"src.{sid}.eur_interest_other",
        )

    additions = total(a.addition for a in asset_years(c, sid, small))
    if additions > money(c, f"src.{sid}.eur_iab_open_prior"):
        raise c.unsupported(
            "investment_deduction_amounts",
            f"Source {sid}: the additions exceed the open investment deductions",
            f"src.{sid}.eur_iab_open_prior",
        )
    # § 7g Abs. 1 Satz 2 Nr. 1: without deductions and additions
    profit = c.get("cash_surplus") + c.get("interest_add_back")
    deduction = c.get("investment_deduction")
    # BMF 15.06.2022 on § 7g: the profit that is taxed, so after § 3 Nr. 40 and § 3c Abs. 2.
    taxed = (
        profit
        - c.amount(f"src.{sid}.partial_income_exempt", ZERO)
        + c.amount(f"src.{sid}.partial_income_nondeductible", ZERO)
    )
    if deduction > ZERO and taxed > c.param_amount("business.investment_deduction_profit_limit"):
        raise c.unsupported(
            "investment_deduction_not_allowed",
            f"Source {sid}: the profit exceeds the limit of 200,000 EUR (§ 7g Abs. 1 EStG)",
            f"src.{sid}.eur_iab_deduction",
        )
    for hint in ("investment_deduction_reversal_hint", "business_car_other_method", "flat_expense_advantage"):
        c.get(hint)  # part of the derivation, without effect on the profit
    return profit + additions - deduction


__all__ = [
    "actual_expenses",
    "business_home_office",
    "cash_profit",
    "cash_surplus",
    "flat_expense_advantage",
    "flat_expenses_used",
    "nondeductible_expenses",
]
