"""Values as the official forms of the income tax return ask for them.

The forms often want something else than the answer of the user or a result of the calculation: a sum over
several jobs, a share, an amount split over two lines. These conversions are nodes in a registry of their
own (`FORM_LINES`), so that missing answers and refusals work as everywhere else, but no tax result can
depend on them. Which node belongs to which line is said by the register of the app
(`catalogue/forms/<year>.yaml`), see docs/app/e2c-form-lines.md.

A node with several lines returns a dict from field to value. The value None means: the amount exists, but
the entries do not say how it is divided, so the person has to take it from their own records.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from steuerkern.engine import Calc, Engine, Registry, node, registry
from steuerkern.geld import Euro, ab_cent, geteilt_durch, kaufmaennisch_cent, prozent
from steuerkern.model import Assessment
from steuerkern.nodes._actual_travel import (
    commute_car_costs,
    counted_family_trips,
    family_disability_costs,
    rate_times_km,
    trip_details,
)
from steuerkern.nodes._common import (
    MONTHS_PER_YEAR,
    ZERO,
    days_in_year,
    fraction_of,
    ticked,
    total,
    whole_number,
)
from steuerkern.nodes._country import meal_rates
from steuerkern.nodes._home_office import room_months, uses_flat_expenses
from steuerkern.nodes._residence import limited_liability
from steuerkern.nodes._wage_certificate import reduced_wages
from steuerkern.nodes.adult_children import training_periods
from steuerkern.nodes.agriculture import MAX_YEARS, _average_rate_profit, average_rate, financial_years
from steuerkern.nodes.assets import AssetYear, asset_years, money, percent_of
from steuerkern.nodes.business import current_profit
from steuerkern.nodes.business_cars import family_trips_by_car
from steuerkern.nodes.capital import CLAIM, FUND_TYPES, _option_requested, _other_of, _own, _shares_of
from steuerkern.nodes.capital_special import MAX_POLICIES, _policy
from steuerkern.nodes.cash_profit import _commute, _family_allowance, _phone
from steuerkern.nodes.children import birthday
from steuerkern.nodes.company_car import CarSheet, car_sheet
from steuerkern.nodes.disposal import taxable_disposal, taxable_share_disposal
from steuerkern.nodes.employment import _routes, _sources, commute_costs, km_tiers, tiered_km_amount
from steuerkern.nodes.foreign import abroad_items
from steuerkern.nodes.foreign_pensions import credited_pensions, treaty_method
from steuerkern.nodes.insurance import child_policy, has_claim
from steuerkern.nodes.monuments import OBSTACLES
from steuerkern.nodes.provisions import _has_health_cost_support
from steuerkern.nodes.recurring import recurring_costs
from steuerkern.nodes.rental import _area_share, _end_date, _near_acquisition, _rent_share, _time_share
from steuerkern.nodes.special_expenses import maintenance_payments
from steuerkern.nodes.work_expenses import _business_trips, _double_household, _monthly_accommodation, _times

FORM_LINES = Registry()
Fields = dict[str, "Euro | Decimal | int | str | None"]

EXACT = ab_cent("whole count times a cent amount (exact)")
SHARE = kaufmaennisch_cent("share of an amount for a line of a form (no rounding stated)")
_HUNDRED = Decimal(100)
_ROUTES_ON_FORM = 3
_CHURCHES = {"ev": "EV", "rk": "RK"}
_POOL_YEARS = 5


def form_engine(assessment: Assessment) -> Engine:
    """Engine that knows the calculation and the lines of the forms."""
    combined = Registry()
    for source in (registry, FORM_LINES):
        for versions in source._nodes.values():
            for definition in versions:
                combined.add(definition)
    return Engine(assessment, trace=False, nodes=combined)


# -- main form, provisions, burdens --------------------------------------------------------------------------


@node("form_religion", entity="taxpayer", citation="Hauptvordruck ESt 1 A", target=FORM_LINES)
def form_religion(c: Calc) -> str | None:
    """Key of the church as the form prints it; None for a church whose key stands in the instructions."""
    if not c.flag(f"tp.{c.entity_id}.church_member"):
        return "VD"
    return _CHURCHES.get(c.text(f"tp.{c.entity_id}.church_denomination"))


@node("form_provisions", entity="taxpayer", citation="Anlage Vorsorgeaufwand", target=FORM_LINES)
def form_provisions(c: Calc) -> Fields:
    """Contributions without a claim to sick pay, refunds by kind of insurance, cover without own costs."""
    tid = c.entity_id
    sources = _sources(c)
    statutory = total(c.amount(f"src.{sid}.health_employee", ZERO) for sid in sources)
    private = c.amount(f"tp.{tid}.private_basic_health", ZERO)
    refunds = c.amount(f"tp.{tid}.health_refunds", ZERO)
    without_sick_pay = total(
        c.amount(f"src.{sid}.health_employee", ZERO)
        for sid in sources
        if c.amount(f"src.{sid}.health_employee", ZERO) > ZERO and not c.flag(f"src.{sid}.health_sick_pay")
    )
    both = statutory > ZERO and private > ZERO
    return {
        "without_sick_pay": without_sick_pay,
        "refund_statutory": None if both and refunds > ZERO else refunds if statutory > ZERO else ZERO,
        "refund_private": ZERO if both or statutory > ZERO else refunds,
    }


@node("form_no_cost_support", entity="taxpayer", citation="Anlage Vorsorgeaufwand", target=FORM_LINES)
def form_no_cost_support(c: Calc) -> str:
    """The form asks for the opposite of the question: 2 = nobody takes over a part of the costs."""
    return "" if _has_health_cost_support(c, c.entity_id) else "2"


@node("form_own_insurance", entity="taxpayer", citation="Anlage Vorsorgeaufwand", target=FORM_LINES)
def form_own_insurance(c: Calc) -> Fields:
    """Self-paid statutory health insurance with a claim to sick pay, the refund of it, and the boxes for
    people without compulsory pension insurance."""
    tid = c.entity_id
    health = c.amount(f"tp.{tid}.statutory_health_paid", ZERO)
    claim = c.text(f"tp.{tid}.statutory_sick_pay") if health > ZERO else "none"
    with_sick_pay = {"all": health, "none": ZERO}.get(claim)
    if with_sick_pay is None:
        with_sick_pay = c.amount(f"tp.{tid}.statutory_health_with_sick_pay")
    refunds = c.amount(f"tp.{tid}.statutory_refunds_with_sick_pay", ZERO)
    exempt = c.text(f"tp.{tid}.pension_exempt", "none")
    return {
        "with_sick_pay": with_sick_pay,
        "refunds": ZERO if claim == "none" else refunds,
        "managing": "1" if exempt == "managing" else "",
        "other_reason": "1" if exempt == "other" else "",
    }


@node("form_maintenance", citation="Anlage Sonderausgaben", target=FORM_LINES)
def form_maintenance(c: Calc) -> Fields:
    """The form has room for two recipients of maintenance, whoever of the spouses pays."""
    payments = [p for p in maintenance_payments(c) if p.amount > ZERO]
    result: Fields = {}
    for place in range(2):
        for name in ("amount", "insurance", "with_sick_pay"):
            value = getattr(payments[place], name) if place < len(payments) else ZERO
            result[f"{name}_{place + 1}"] = None if len(payments) > 2 else value
    return result


_CHILD_LINES = {
    "health": "insurance_health",
    "care": "insurance_care",
    "refunds": "insurance_refunds",
    "extra": "insurance_extra",
}
_CHILD_OWN_LINES = {
    "own_health": "own_insurance_health",
    "own_sick_pay": "own_insurance_sick_pay",
    "own_care": "own_insurance_care",
    "own_refunds": "own_insurance_refunds",
    "own_refunds_sick_pay": "own_insurance_refunds_sick_pay",
    "own_subsidy": "own_insurance_subsidy",
}
_CHILD_FOREIGN_LINES = {
    "foreign_health": "foreign_insurance_health",
    "foreign_sick_pay": "foreign_insurance_sick_pay",
}


@node("form_child_insurance", entity="child", citation="Anlage Kind", target=FORM_LINES)
def form_child_insurance(c: Calc) -> Fields:
    """Insurance of a child with a claim to child allowance or child benefit; only the lines that count."""
    cid = c.entity_id
    policy = child_policy(c, cid) if has_claim(c, cid) else "none"
    used = {
        **(_CHILD_LINES if policy in ("mine", "other_parent", "mixed") else {}),
        **(_CHILD_OWN_LINES if policy in ("own", "mixed") else {}),
        **(_CHILD_FOREIGN_LINES if policy in ("foreign", "mixed") else {}),
    }
    if policy == "other_parent":
        del used["extra"]
    return {
        field: c.amount(f"child.{cid}.{used[field]}", ZERO) if field in used else ZERO
        for field in (*_CHILD_LINES, *_CHILD_OWN_LINES, *_CHILD_FOREIGN_LINES)
    }


@node("form_others_insurance", citation="Anlage Vorsorgeaufwand", target=FORM_LINES)
def form_others_insurance(c: Calc) -> Fields:
    """Other persons in the policy of the taxpayer, also children without a claim to child benefit."""
    children = [
        cid
        for cid in c.assessment.child_ids()
        if child_policy(c, cid) in ("mine", "mixed") and not has_claim(c, cid)
    ]
    return {
        field: c.amount(f"hh.others_{field}", ZERO)
        + total(c.amount(f"child.{cid}.{name}", ZERO) for cid in children)
        for field, name in _CHILD_LINES.items()
    }


@node("form_disability", entity="taxpayer", citation="Anlage Außergewöhnliche Belastungen", target=FORM_LINES)
def form_disability(c: Calc) -> Fields:
    """Marks of the card as the lines group them, and which travel lump sum can be claimed."""
    tid = c.entity_id
    degree = c.number(f"tp.{tid}.disability_degree", Decimal(0))
    severe = c.flag(f"tp.{tid}.disability_helpless_or_blind", False)
    mark_ag = c.flag(f"tp.{tid}.disability_mark_ag", False)
    mark_g = c.flag(f"tp.{tid}.disability_mark_g", False)
    large = severe or mark_ag
    small = degree >= c.param_number("burdens.disability_travel_min_degree") or (
        mark_g and degree >= c.param_number("burdens.disability_travel_min_degree_with_mark_g")
    )
    return {
        "walking": "1" if mark_ag or mark_g else "",
        "helpless": "1" if severe else "",
        "travel_small": "1" if small and not large else "",
        "travel_large": "1" if large else "",
    }


def _cares(c: Calc, tid: str) -> bool:
    return c.number(f"tp.{tid}.care_grade", Decimal(0)) > 0 or c.flag(f"tp.{tid}.care_mark_h", False)


@node("form_other_carers", citation="Anlage Außergewöhnliche Belastungen", target=FORM_LINES)
def form_other_carers(c: Calc) -> int | None:
    """The form asks for the persons besides the spouses, the question for all carers of one person."""
    carers = [tid for tid in c.assessment.taxpayer_ids() if _cares(c, tid)]
    if not carers:
        return 0
    counts = {whole_number(c, f"tp.{tid}.care_persons_sharing", 100, required=True) for tid in carers}
    # Different counts belong to two persons in need of care, and each of them has its own annex.
    if len(counts) > 1 or max(counts) < len(carers):
        return None
    return max(counts) - len(carers)


@node("form_claims", entity="taxpayer", citation="Anlagen KAP, Sonstiges", target=FORM_LINES)
def form_claims(c: Calc) -> Fields:
    """Requests and amounts carried into the year that are not questions of the catalogue."""
    pots = {
        item.pot for item in c.assessment.carryforwards if item.taxpayer_id == c.entity_id and item.amount
    }
    return {
        "tariff_check": "1" if c.assessment.claim(CLAIM) is not None else "",
        "no_carryback": "1" if c.assessment.claim("waive_loss_carryback") is not None else "",
        "donations_carried": "X" if "large_donation" in pots else "",
        "losses_carried": "X" if pots - {"large_donation"} else "",
    }


@node("form_savings_bonus", entity="taxpayer", citation="Hauptvordruck ESt 1 A", target=FORM_LINES)
def form_savings_bonus(c: Calc) -> str:
    """The bonus is applied for as soon as there are employer savings."""
    saved = total(
        c.amount(f"tp.{c.entity_id}.{name}", ZERO) for name in ("savings_funds", "savings_building")
    )
    return "1" if saved > ZERO else ""


@node("form_carer", citation="Anlage Außergewöhnliche Belastungen", target=FORM_LINES)
def form_carer(c: Calc) -> str:
    """Who cares: 1 = person A, 2 = person B, 3 = both."""
    caring = sum(place for place, tid in enumerate(c.assessment.taxpayer_ids(), start=1) if _cares(c, tid))
    return str(caring) if caring else ""


@node("form_burdens", citation="Anlage Außergewöhnliche Belastungen", target=FORM_LINES)
def form_burdens(c: Calc) -> Fields:
    """Care costs of all persons together, and the refunds with the household saving (lines 27 and 28).

    The own care costs of a person with the disability lump sum are left out, as in the calculation.
    """
    costs = less = ZERO
    for tid in c.assessment.taxpayer_ids():
        if c.get("disability_lump_sum", tid) == ZERO:
            costs = costs + c.amount(f"tp.{tid}.care_own_costs", ZERO)
            less = less + c.amount(f"tp.{tid}.care_own_refunds", ZERO) + c.get("household_saving", tid)
    if c.get("care_costs_for_others") > ZERO:
        costs = costs + c.amount("hh.care_others_costs")
        less = less + c.amount("hh.care_others_refunds", ZERO)
    return {"care": costs, "care_less": less}


@node("form_energy_share", citation="Anlage Energetische Maßnahmen", target=FORM_LINES)
def form_energy_share(c: Calc) -> Fields:
    """Share in the ownership of each object in percent."""
    result: Fields = {}
    for n in range(1, whole_number(c, "hh.energy_objects", 10) + 1):
        if c.has_fact(f"hh.energy_{n}_share_own"):
            own = c.number(f"hh.energy_{n}_share_own")
            whole = c.number(f"hh.energy_{n}_share_whole")
            result[str(n)] = Euro.gerundet(geteilt_durch(own * _HUNDRED, whole), SHARE).betrag
    return result


@node("form_own_monuments", citation="Anlagen FW, Sonstiges", target=FORM_LINES)
def form_own_monuments(c: Calc) -> Fields:
    """Yearly part of the costs of an own home that is a monument and of a cultural asset."""
    c.get("monument_deduction")  # checks the entries
    result = {"home": ZERO, "cultural_asset": ZERO}
    for n in range(1, whole_number(c, "hh.monuments", 10) + 1):
        completed = int(c.number(f"hh.monument_{n}_completion_year"))
        if c.year - completed >= c.param_number("rare-reductions.own_use_years"):
            continue
        if not ticked(c, f"hh.monument_{n}_obstacles", OBSTACLES):
            kind = c.text(f"hh.monument_{n}_kind")
            place = kind if kind == "cultural_asset" else "home"
            rate = c.param_number("rare-reductions.own_use_rate")
            part = fraction_of(c.amount(f"hh.monument_{n}_cost"), rate, _HUNDRED, SHARE)
            result[place] = result[place] + part
    return dict(result)


# -- employment ----------------------------------------------------------------------------------------------


@node("form_wage_certificate", entity="taxpayer", citation="Anlage N", target=FORM_LINES)
def form_wage_certificate(c: Calc) -> Fields:
    """Certificates with tax class 1 to 5 and those with class 6 stand in two columns. Foreign wages without
    German wage tax are contained in the answer, but have a line of their own on the form."""
    first = [s for s in _sources(c) if c.text(f"src.{s}.tax_class") != "6"]
    sixth = [s for s in _sources(c) if s not in first]
    result: Fields = {"class": "", "class_six": "6" if sixth else ""}
    if first:
        result["class"] = c.text(f"src.{first[0]}.tax_class")[:1]
    names = {
        "gross": "gross_wage",
        "tax": "wage_tax",
        "soli": "solidarity_withheld",
        "church": "church_tax_withheld",
    }
    for field, fact in names.items():
        result[field] = total(c.amount(f"src.{s}.{fact}", ZERO) for s in first)
        result[f"{field}_six"] = total(c.amount(f"src.{s}.{fact}", ZERO) for s in sixth)
    side_job = c.get("side_job_wages")
    if side_job < ZERO:  # the certificate contains tax-free pay; the gross wage is entered without it
        result["gross"] = result["gross"] + side_job if not sixth else None
        if sixth:
            result["gross_six"] = None
    untaxed = _wages_without_wage_tax(c)
    if untaxed > ZERO:
        gross = min(side_job, ZERO) + total(c.amount(f"src.{s}.gross_wage") for s in first)
        result["gross"] = gross - untaxed if gross >= untaxed and not sixth else None
        if sixth:
            result["gross_six"] = None
    # The guide to lines 4 to 20: the lower wage goes into line 5, and line 10 says so.
    reduction = c.get("company_car_reduction")
    result["company_car"] = reduction > ZERO
    if reduction > ZERO:
        lower = None if sixth or result["gross"] is None else result["gross"] - reduction
        result["gross"] = lower
        if sixth:
            result["gross_six"] = None
    # Severance and wages for several years beyond what the employer taxed at the reduced rate (until 2024).
    result["extraordinary_unreduced"] = total(
        c.amount(f"src.{s}.severance", ZERO)
        + c.amount(f"src.{s}.multi_year_wage", ZERO)
        - reduced_wages(c, s)
        for s in _sources(c)
    )
    result["without_wage_tax"] = untaxed + max(side_job, ZERO)
    apart = c.get("side_job_exempt") > ZERO and not c.flag(f"tp.{c.entity_id}.side_job_on_certificate")
    result["side_job_exempt"] = c.get("side_job_exempt") if apart else ZERO
    result["side_job_costs"] = c.get("side_job_costs") if side_job >= ZERO else ZERO
    return result


@node("form_company_car", entity="taxpayer", citation="BMF 03.03.2022, Rn. 13 Buchst. g", target=FORM_LINES)
def form_company_car(c: Calc) -> CarSheet:
    """The calculation the tax office asks for beside lines 5 and 10."""
    return car_sheet(c)


def _wages_without_wage_tax(c: Calc) -> Euro:
    return total(
        item.income
        for item in abroad_items(c, c.entity_id)
        if item.kind == "wages" and item.method == "credit" and not item.wage_tax_withheld
    )


def _car_answered(c: Calc, sid: str) -> list[bool]:
    """For every way of `_routes` whether somebody said if it was driven by car."""
    if not c.has_fact(f"src.{sid}.commuting_routes"):
        return [c.has_fact(f"src.{sid}.commuting_own_car")]
    return [c.has_fact(f"src.{sid}.route_{n}_own_car") for n in range(1, len(_routes(c, sid)) + 1)]


@node("form_commuting", entity="taxpayer", citation="Anlage N", target=FORM_LINES)
def form_commuting(c: Calc) -> Fields:
    """The first three ways to work of all jobs; the form has room for three on one annex."""
    actual = commute_costs(c).actual
    # Proven car costs of a person with a disability go to line 64 instead of the ways (guide to line 28).
    proven = {sid for sid in actual if c.has_fact(f"src.{sid}.commuting_car_rate")}
    ways = [
        (sid, *way, answered)
        for sid in _sources(c)
        if sid not in proven
        for way, answered in zip(_routes(c, sid), _car_answered(c, sid), strict=True)
        if way[0] and way[1]
    ]
    result: Fields = {}
    for n, (sid, km, days, own_car, answered) in enumerate(ways[:_ROUTES_ON_FORM], start=1):
        result[f"disability_{n}"] = sid in actual
        result[f"days_{n}"] = days
        result[f"km_{n}"] = km
        # The allowance does without the answer, but the form names the means: nothing is claimed unasked.
        result[f"km_car_{n}"] = (km if own_car else 0) if answered else None
        result[f"km_other_{n}"] = (0 if own_car else km) if answered else None
    tickets = total(
        c.amount(f"src.{sid}.public_transport_costs", ZERO) for sid in _sources(c) if sid not in proven
    )
    result["tickets"] = tickets if len(ways) < 2 or tickets == ZERO else None
    result["further_ways"] = max(0, len(ways) - _ROUTES_ON_FORM)
    return result


@node("form_work_expenses", entity="taxpayer", citation="Anlage N", target=FORM_LINES)
def form_work_expenses(c: Calc) -> Fields:
    """Lines of the work expenses that put several answers together."""
    days = 0
    car = other = lodging = ZERO
    for sid in _sources(c):
        whole = whole_number(c, f"src.{sid}.home_office_days", days_in_year(c.year))
        if whole and c.flag(f"src.{sid}.home_office_room", False):
            whole -= whole_number(c, f"src.{sid}.home_office_days_in_room_months", whole, required=True)
        days += whole
        if c.flag(f"src.{sid}.business_travel", False):
            km = c.number(f"src.{sid}.travel_car_km", Decimal(0))
            car = car + c.param_amount("employment.business_travel_car_rate").mal(km, EXACT)
            other = other + c.amount(f"src.{sid}.travel_other_costs", ZERO)
            lodging = lodging + c.amount(f"src.{sid}.travel_accommodation", ZERO)
    commute = commute_costs(c)
    return {
        "home_office_days": days,
        "other": c.get("minor_work_expenses")
        + c.get("moving_expenses")
        + c.get("side_job_costs")
        + commute.ferries
        + total(_commute_beside_the_ways(c, sid) for sid in commute.actual)
        + total(c.amount(f"src.{sid}.other_work_expenses", ZERO) for sid in _sources(c)),
        "travel": car + other,
        "travel_total": car + other + lodging,
    }


def _commute_beside_the_ways(c: Calc, sid: str) -> Euro:
    """Actual costs with a disability that the lines of the ways do not contain (guide to Anlage N, line 28):
    all costs at a proven rate, else parking and the trips of a driver who goes home in between."""
    car_km = sum(km * days for km, days, own_car in _routes(c, sid) if own_car)
    costs = commute_car_costs(c, sid, car_km) + c.amount(f"src.{sid}.commuting_other_costs", ZERO)
    if c.has_fact(f"src.{sid}.commuting_car_rate"):
        return costs + c.amount(f"src.{sid}.public_transport_costs", ZERO)
    return costs - rate_times_km(c.param_amount("employment.business_travel_car_rate"), car_km * 2)


def _driver_nights(c: Calc, sid: str) -> Euro:
    if not c.flag(f"src.{sid}.travel_driver", False):
        return ZERO
    days = int(c.number(f"src.{sid}.travel_driver_days"))
    return _times(c.param_amount("employment.driver_night_lump_sum"), days)


@node("form_travel_meals", entity="source", citation="Anlage N", target=FORM_LINES)
def form_travel_meals(c: Calc) -> Fields:
    """Cut for provided meals in Germany and the allowances abroad (§ 9 Abs. 4a Satz 8 EStG)."""
    sid = c.entity_id
    if not c.flag(f"src.{sid}.business_travel", False):
        return {"cut": ZERO, "abroad": ZERO}
    full_rate = c.param_amount("employment.meal_allowance_full_day")
    partial_rate = c.param_amount("employment.meal_allowance_partial_day")
    allowance = _times(full_rate, int(c.number(f"src.{sid}.travel_days_full", Decimal(0)))) + _times(
        partial_rate, int(c.number(f"src.{sid}.travel_days_partial", Decimal(0)))
    )
    trips = _business_trips(c, sid)  # checks the entries
    breakfast = full_rate.mal(prozent(c.param_number("employment.meal_reduction_breakfast")), EXACT)
    main = full_rate.mal(prozent(c.param_number("employment.meal_reduction_main_meal")), EXACT)
    cuts = (
        ("travel_full_breakfast_days", breakfast),
        ("travel_full_lunch_days", main),
        ("travel_full_dinner_days", main),
        ("travel_part_breakfast_only_days", min(partial_rate, breakfast)),
        ("travel_part_one_main_meal_days", min(partial_rate, main)),
        ("travel_part_two_meals_days", partial_rate),
    )
    cut = total(_times(rate, int(c.number(f"src.{sid}.{name}", Decimal(0)))) for name, rate in cuts)
    car = c.param_amount("employment.business_travel_car_rate").mal(
        c.number(f"src.{sid}.travel_car_km", Decimal(0)), EXACT
    )
    costs = (
        car
        + c.amount(f"src.{sid}.travel_other_costs", ZERO)
        + c.amount(f"src.{sid}.travel_accommodation", ZERO)
        + _driver_nights(c, sid)
    )
    abroad: Euro | None = ZERO
    if c.flag(f"src.{sid}.travel_abroad", False):
        reimbursed = c.amount(f"src.{sid}.travel_reimbursement", ZERO)
        # The sum of a trip never falls below zero, so with a reimbursement of all costs the part is lost.
        abroad = trips + reimbursed - costs - (allowance - cut) if trips > ZERO else None
    return {"cut": cut, "abroad": abroad}


@node(
    "form_double_household", entity="source", citation="Anlage N-Doppelte Haushaltsführung", target=FORM_LINES
)
def form_double_household(c: Calc) -> Fields:
    """Accommodation of the whole year and the trips of a double household."""
    sid = c.entity_id
    _double_household(c, sid)  # checks the entries
    abroad = c.flag(f"src.{sid}.dhh_abroad", False)
    months = whole_number(c, f"src.{sid}.dhh_months", MONTHS_PER_YEAR, required=True)
    km = int(c.number(f"src.{sid}.dhh_trip_km", Decimal(0)))
    first_last = int(c.number(f"src.{sid}.dhh_first_last_trips", Decimal(0)))
    meals: Euro = ZERO
    if abroad:
        full, partial = meal_rates(c, c.text(f"src.{sid}.dhh_state"), f"src.{sid}.dhh_state")
        meals = _times(Euro(full), int(c.number(f"src.{sid}.dhh_meal_days_28", Decimal(0)))) + _times(
            Euro(partial), int(c.number(f"src.{sid}.dhh_meal_days_14", Decimal(0)))
        )
    trips = whole_number(c, f"src.{sid}.dhh_family_trips", days_in_year(c.year) // 7 + 1)
    counted = counted_family_trips(c, sid, trips)
    company_car = 2
    if c.flag(f"src.{sid}.dhh_company_car", False):
        company_car = 3 if counted or first_last else 1
    details = trip_details(c, sid)
    actual = family_disability_costs(c, sid, km, counted)
    tickets = c.amount(f"src.{sid}.second_home_tickets", ZERO) if details else ZERO
    allowance = tiered_km_amount(
        km_tiers(c, "employment.double_household_trip_tiers"),
        km,
        counted,
        "§ 9 Abs. 1 Satz 3 Nr. 5 Satz 6 EStG: rate per full km (exact)",
    )
    disabled = actual is not None and actual > max(allowance, tickets)
    trip_km = km if counted else 0
    prior_trip = c.flag(f"src.{sid}.second_home_prior_trip", False)
    if c.flag(f"src.{sid}.second_home_commute_instead", False):
        return {"prior_trip": prior_trip}  # lines 13 to 32 stay empty
    return {
        "prior_trip": prior_trip,
        "company_car": company_car,
        "trip_km": 0 if disabled else trip_km,
        "trips": 0 if disabled else counted,
        "tickets": ZERO if disabled else tickets,
        "disability_km": trip_km if disabled else 0,
        "disability_car_km": int(c.number(f"src.{sid}.second_home_car_km")) if disabled else 0,
        "disability_trips": counted if disabled else 0,
        "disability_rate": c.amount(f"src.{sid}.second_home_car_rate", ZERO) if disabled else ZERO,
        "disability_tickets": tickets if disabled else ZERO,
        "flights": c.amount(f"src.{sid}.second_home_flight_costs", ZERO) if details else ZERO,
        "motorcycle_km": int(c.number(f"src.{sid}.second_home_motorcycle_km", Decimal(0))) if details else 0,
        "first_last_rate": c.amount(f"src.{sid}.second_home_car_rate", ZERO)
        if details and first_last
        else ZERO,
        "motorcycle_rate": c.amount(f"src.{sid}.second_home_motorcycle_rate", ZERO) if details else ZERO,
        "first_last_tickets": c.amount(f"src.{sid}.second_home_first_last_tickets", ZERO)
        if details
        else ZERO,
        "accommodation": _times(_monthly_accommodation(c, sid, abroad), months),
        "first_last_km": km * first_last,
        "partial_days": 0 if abroad else int(c.number(f"src.{sid}.dhh_meal_days_14", Decimal(0))),
        "full_days": 0 if abroad else int(c.number(f"src.{sid}.dhh_meal_days_28", Decimal(0))),
        "meals_abroad": meals,
    }


@node("form_foreign_income", entity="taxpayer", citation="Anlagen N-AUS, WA-ESt", target=FORM_LINES)
def form_foreign_income(c: Calc) -> Fields:
    """Wages that a treaty exempts with their costs, and income from the time without a home in Germany."""
    items = abroad_items(c, c.entity_id)
    exempt = [i for i in items if i.kind == "wages" and i.method == "exempt"]
    outside = [i for i in items if i.method == "outside"]
    all_year = c.flag(f"tp.{c.entity_id}.lives_abroad", False)
    net = total(i.income - i.costs for i in outside)
    special = total(i.extraordinary for i in outside)
    capital = ZERO
    asked = all_year and not limited_liability(c)
    if asked and c.flag(f"tp.{c.entity_id}.capital_income_while_abroad", False):
        capital = c.amount(f"tp.{c.entity_id}.capital_abroad_income")
    return {
        "exempt_wages": total(i.income for i in exempt),
        "exempt_costs": total(i.costs for i in exempt),
        "exempt_states": len(exempt),
        "outside_part_year": ZERO if all_year else net,
        "outside_part_year_special": ZERO if all_year else special,
        "outside_all_year": net + capital if all_year else ZERO,
        "capital_all_year": capital,
        "outside_all_year_special": special if all_year else ZERO,
    }


@node("form_abroad_net", entity="taxpayer", citation="Anlage AUS", target=FORM_LINES)
def form_abroad_net(c: Calc) -> Fields:
    """Income of every foreign item after its costs, by its number."""
    return {str(n): item.income - item.costs for n, item in enumerate(abroad_items(c, c.entity_id), start=1)}


@node("form_border_tax", entity="taxpayer", citation="Anlage N-Gre", target=FORM_LINES)
def form_border_tax(c: Calc) -> Fields:
    """Swiss tax of a border commuter that is credited, by the number of the foreign item."""
    return {str(n): item.border_tax for n, item in enumerate(abroad_items(c, c.entity_id), start=1)}


@node("form_foreign_pension", entity="source", citation="Anlage AUS", target=FORM_LINES)
def form_foreign_pension(c: Calc) -> Euro:
    """Income from one foreign pension after its costs or its share of the lump sum."""
    sid = c.entity_id
    owner = next(s.taxpayer_id for s in c.assessment.sources if s.id == sid)
    if treaty_method(c, sid) == "credit":
        return credited_pensions(c, owner)[sid].income
    part = c.get("pension_taxable_part")
    exempt = [
        c.get("pension_taxable_part", s)
        for s in c.assessment.sources_of(owner, "pension")
        if treaty_method(c, s) == "exempt"
    ]
    if total(exempt) == ZERO:
        return part
    return part - fraction_of(
        c.get("pension_expenses", owner).exempt, part.betrag, total(exempt).betrag, SHARE
    )


@node("form_mobility", entity="taxpayer", citation="Anlage Mobilitätsprämie", target=FORM_LINES)
def form_mobility(c: Calc) -> Fields:
    """Kinds of income the person commutes for: 1 = employment, and all others."""
    tid = c.entity_id
    far = any(km and days for sid in _sources(c) for km, days, _ in _routes(c, sid))
    others = any(
        c.number(f"src.{s.id}.eur_commute_days", Decimal(0)) > 0
        for s in c.assessment.sources
        if s.taxpayer_id == tid and s.kind != "employment"
    )
    return {"employee": "1" if far else "", "others": "1" if others else ""}


# -- children, support ---------------------------------------------------------------------------------------


@node("form_child", entity="child", citation="Anlage Kind", target=FORM_LINES)
def form_child(c: Calc) -> Fields:
    """Relation of the child to person A and B, and the lines whose place depends on it."""
    relations = {"own": "1", "foster": "2", "step_or_grandparent": "3"}
    links = c.assessment.links_of_child(c.entity_id)
    result: Fields = {"relation_a": "", "relation_b": ""}
    for tid, field in zip(c.assessment.taxpayer_ids(), ("relation_a", "relation_b"), strict=False):
        result[field] = next((relations[link.relation] for link in links if link.taxpayer_id == tid), "")
    transfers = {c.text(f"link.{k.child_id}.{k.taxpayer_id}.allowance_transfer", "none") for k in links}
    result["full_child_allowance"] = "1" if "received_maintenance" in transfers else ""
    result["full_care_allowance"] = "1" if "received_care" in transfers else ""
    result["agreed_to_relative"] = "1" if "given_relative" in transfers else ""
    step = [k for k in links if k.relation == "step_or_grandparent"]
    result["step_request"] = result["step_consents"] = ""
    if any(c.flag(f"link.{k.child_id}.{k.taxpayer_id}.transfer_agreed", False) for k in step):
        first = step[0]
        result["step_request"] = "1"
        result["step_consents"] = str(
            c.number(f"link.{first.child_id}.{first.taxpayer_id}.transfer_from_parents")
        )
    own = c.assessment.filing != "joint"
    fees = c.amount(f"child.{c.entity_id}.school_fees", ZERO)
    care = c.amount(f"child.{c.entity_id}.childcare_costs", ZERO)
    refund = c.amount(f"child.{c.entity_id}.childcare_refund", ZERO)
    shared = own and any(
        c.flag(f"link.{k.child_id}.{k.taxpayer_id}.costs_borne_by_both", False) for k in links
    )
    # The answer holds the own costs; what the other parent paid is not asked for.
    result["school_all"] = None if shared and fees > ZERO else fees
    result["school_own"] = fees if own else ZERO
    result["care_all"] = None if shared and care > ZERO else care
    result["care_own"] = care - refund if own else ZERO
    result["care_refund"] = None if shared and refund > ZERO else refund
    return result


def _span(periods: list[tuple[date, date]], place: int) -> str:
    if place >= len(periods):
        return ""
    start, end = periods[place]
    return f"{start:%d.%m.%Y} bis {end:%d.%m.%Y}"


@node("form_adult_child", entity="child", citation="Anlage Kind", target=FORM_LINES)
def form_adult_child(c: Calc) -> Fields:
    """The periods of a child from 18 on; sections with a short break between them are one period."""
    prefix = f"child.{c.entity_id}."
    result: Fields = {"training": "", "training_2": "", "seeking": "", "work": "", "work_2": ""}
    if not c.has_fact(prefix + "training_all_year"):
        return result
    periods = training_periods(c, c.entity_id)
    if c.flag(prefix + "training_all_year"):
        # The period starts with the birthday if the child turns 18 in the year.
        grown_up = birthday(
            c.day(prefix + "birth_date"), int(c.param_number("children.child_age_limit_general"))
        )
        periods = [(max(periods[0][0], grown_up), periods[0][1])]
    result["training"], result["training_2"] = _span(periods, 0), _span(periods, 1)
    if c.has_fact(prefix + "job_seeking_from"):
        result["seeking"] = _span([(c.day(prefix + "job_seeking_from"), c.day(prefix + "job_seeking_to"))], 0)
    if periods and c.flag(prefix + "first_training_done") and c.flag(prefix + "work_over_20"):
        result["work"] = _span([(c.day(prefix + "work_from"), c.day(prefix + "work_to"))], 0)
        if c.has_fact(prefix + "work_2_from"):
            result["work_2"] = _span([(c.day(prefix + "work_2_from"), c.day(prefix + "work_2_to"))], 0)
    return result


@node("form_child_disability", entity="child", citation="Anlage Kind", target=FORM_LINES)
def form_child_disability(c: Calc) -> Fields:
    """The marks of the child count on the form only where its lump sum is transferred to the parents."""
    cid = c.entity_id
    links = c.assessment.links_of_child(cid)
    wanted = any(
        c.flag(f"link.{k.child_id}.{k.taxpayer_id}.disability_allowance_transfer", False) for k in links
    )
    degree = c.number(f"child.{cid}.disability_degree", Decimal(0))
    severe = c.flag(f"child.{cid}.disability_helpless_or_blind", False)
    mark_ag = c.flag(f"child.{cid}.disability_mark_ag", False)
    mark_g = c.flag(f"child.{cid}.disability_mark_g", False)
    large = severe or mark_ag
    small = degree >= c.param_number("burdens.disability_travel_min_degree") or (
        mark_g and degree >= c.param_number("burdens.disability_travel_min_degree_with_mark_g")
    )
    return {
        "degree": degree if wanted else 0,
        "walking": "1" if wanted and (mark_ag or mark_g) else "",
        "helpless": "1" if wanted and severe else "",
        "travel_small": "1" if wanted and small and not large else "",
        "travel_large": "1" if wanted and large else "",
    }


@node("form_child_bonus", entity="child", citation="Anlage Kind", target=FORM_LINES)
def form_child_bonus(c: Calc) -> str:
    """Whose contract gets the child bonus: 1 = person A, 2 = person B."""
    for place, tid in enumerate(c.assessment.taxpayer_ids(), start=1):
        if any(link.taxpayer_id == tid for link in c.assessment.links_of_child(c.entity_id)) and c.flag(
            f"link.{c.entity_id}.{tid}.riester_child_allowance", False
        ):
            return str(place)
    return ""


# -- capital income, sales -----------------------------------------------------------------------------------


@node("form_capital", entity="taxpayer", citation="Anlagen KAP, KAP-BET, KAP-INV", target=FORM_LINES)
def form_capital(c: Calc) -> Fields:
    """Capital income with German tax withheld, after the partial exemption, netted like a bank does: other
    losses reduce gains from shares, losses from shares only reduce gains from shares. Fund holdings with an
    own advance lump sum and the shares in a community have annexes of their own."""
    tid = c.entity_id
    community_other = _own(c, tid, "cap_community_other")
    community_shares = _own(c, tid, "cap_community_shares")
    shares = _shares_of(c, tid) - community_shares
    other = (
        _other_of(c, tid)
        - community_other
        - _own(c, tid, "cap_late_interest")
        + c.get("old_fund_allowance_used")
    )
    if not _option_requested(c, tid):
        other = other - _own(c, tid, "cap_option_dividends")
    lump_sums = c.get("fund_advance_lump_sums")
    exemption = c.param("capital.fund_exemption")
    if not isinstance(exemption, dict):
        raise c.unsupported("rule_data_invalid", "capital.fund_exemption must be a table")
    for fund in FUND_TYPES:
        keep = prozent(_HUNDRED - Decimal(str(exemption[fund])))
        gross = _own(c, tid, f"cap_fund_{fund}")
        rounding = kaufmaennisch_cent("§ 20 InvStG (no rounding stated)")
        other = other - (gross + lump_sums[fund]).mal(keep, rounding) + gross.mal(keep, rounding)
    gains = max(ZERO, shares)
    whole = other + gains
    result: Fields = {
        "income": max(ZERO, whole),
        "shares_gain": min(gains, max(ZERO, whole)),
        "loss": max(ZERO, -whole),
        "shares_loss": max(ZERO, -shares),
        "community_income": max(ZERO, community_other + max(ZERO, community_shares)),
        "community_shares_gain": max(ZERO, community_shares),
        "community_loss": max(ZERO, -community_other),
        "community_shares_loss": max(ZERO, -community_shares),
    }
    if community_other < ZERO < community_shares:
        result["community_income"] = result["community_loss"] = None
    if c.flag(f"tp.{tid}.cap_without_withholding", False):
        # Which amounts a bank taxed is not asked for; only the sum of all of them is known.
        for field in ("income", "shares_gain", "loss", "shares_loss"):
            result[field] = None if result[field] != ZERO else ZERO
    result.update({f"advance_{fund}": lump_sums[fund] for fund in FUND_TYPES})
    result["option_dividends"] = _own(c, tid, "cap_option_dividends") if _option_requested(c, tid) else ZERO
    # The tax office halves the gain of a policy itself, so the form wants the whole gain.
    policies = whole_number(c, f"tp.{tid}.insurance_items", MAX_POLICIES)
    result["insurance_half"] = total(
        c.amount(f"tp.{tid}.insurance_{n}_payout") - c.amount(f"tp.{tid}.insurance_{n}_premiums")
        for n in range(1, policies + 1)
        if _policy(c, tid, n).tariff > ZERO
    )
    items = whole_number(c, f"tp.{tid}.foreign_tax_items", 50)
    result["foreign_tax"] = _own(c, tid, "cap_foreign_tax") + total(
        c.amount(f"tp.{tid}.foreign_tax_{n}_paid") for n in range(1, items + 1)
    )
    return result


@node("form_recurring_costs", entity="taxpayer", citation="Anlage SO", target=FORM_LINES)
def form_recurring_costs(c: Calc) -> Euro:
    """Costs of the maintenance, equalisation and other recurring payments received (line 11)."""
    return recurring_costs(c, c.entity_id)


@node("form_private_sales", entity="taxpayer", citation="Anlage SO", target=FORM_LINES)
def form_private_sales(c: Calc) -> Euro:
    """Result of private sales other than land: gains minus losses."""
    prefix = f"tp.{c.entity_id}."
    return c.amount(prefix + "private_sales_gains", ZERO) - c.amount(prefix + "private_sales_losses", ZERO)


@node("form_property_sale", entity="source", citation="Anlage SO", target=FORM_LINES)
def form_property_sale(c: Calc) -> Fields:
    """Sale of a rented property within ten years; None of the lines if it is not taxable."""
    sid = c.entity_id
    gain = c.get("rental_sale_gain")
    if gain == ZERO:
        return {}
    price = c.amount(f"src.{sid}.rental_sale_price")
    costs = c.amount(f"src.{sid}.rental_sale_costs", ZERO)
    cost = c.amount(f"src.{sid}.rental_cost_total")
    depreciation = ZERO
    if c.text(f"src.{sid}.rental_property_type") == "building":
        cost = cost + c.get("rental_near_acquisition_cost") + c.get("rental_monument_book_value")
        depreciation = (
            c.amount(f"src.{sid}.rental_depreciation_before")
            + c.get("rental_depreciation")
            + c.get("rental_special_depreciation")
        )
    return {
        "price": price,
        "cost": cost,
        "depreciation": depreciation,
        "sale_costs": costs,
        "whole": price - cost + depreciation - costs,
        "gain": gain,
    }


@node("form_land_sales", entity="taxpayer", citation="Anlage SO", target=FORM_LINES)
def form_land_sales(c: Calc) -> Euro:
    """Own part of the result of all taxable property sales."""
    return c.get("rental_sale_gains")


@node("form_land_letting", entity="taxpayer", citation="Anlage V-Sonstige", target=FORM_LINES)
def form_land_letting(c: Calc) -> Euro:
    """Own part of the income from land without a building."""
    return total(
        c.get("rental_property_income", sid)
        for sid in c.assessment.sources_of(c.entity_id, "rental")
        if c.text(f"src.{sid}.rental_property_type") == "land"
    )


# -- letting -------------------------------------------------------------------------------------------------


@node("form_rental", entity="source", citation="Anlage V", target=FORM_LINES)
def form_rental(c: Calc) -> Fields:
    """Receipts and costs of one property as Anlage V groups them, in full before the cut for a cheap rent,
    which the tax office makes itself. A cost that belongs only partly to the letting needs the whole amount
    and the percentage."""
    sid = c.entity_id
    if c.text(f"src.{sid}.rental_property_type") != "building":
        return {}

    def paid(name: str) -> Euro:
        return c.amount(f"src.{sid}.{name}", ZERO)

    shared = {
        "depreciation": c.get("rental_depreciation"),
        "special": c.get("rental_special_depreciation"),
        "monument": c.get("rental_monument_depreciation"),
        "furniture": c.get("rental_furniture_depreciation"),
        "interest": paid("rental_loan_interest"),
        "financing": paid("rental_financing_costs"),
        "repairs": paid("rental_repairs")
        + (ZERO if _near_acquisition(c) else paid("rental_modernisation_gross_year")),
        "charged": paid("rental_property_tax") + paid("rental_insurance"),
        "management": paid("rental_management"),
        "other": paid("rental_travel") + paid("rental_other_costs"),
    }
    spread = _spread_by_year(c)
    shared.update(spread)
    area, whole_area = _area_share(c)
    time, year = _time_share(c)
    own, all_of_it = area * time, whole_area * year
    result: Fields = {
        "rent": paid("rental_rent")
        + paid("rental_december_paid_in_january")
        - paid("rental_previous_december_paid_in_january")
        - paid("rental_january_paid_in_december"),
        "receipts": c.get("rental_receipts"),
        "other_area": whole_area - area if c.has_fact(f"src.{sid}.rental_area_total") else None,
    }
    percent = Euro.gerundet(geteilt_durch(own * _HUNDRED, all_of_it), SHARE).betrag
    costs = ZERO
    for name, amount in shared.items():
        part = fraction_of(amount, own, all_of_it, SHARE)
        costs = costs + part
        partly = own != all_of_it and amount != ZERO
        result[f"{name}_direct"] = ZERO if partly else amount
        result[f"{name}_whole"] = amount if partly else ZERO
        result[f"{name}_percent"] = percent if partly else ZERO
        result[f"{name}_part"] = part if partly else ZERO
        result[name] = part
    vat = c.flag(f"src.{sid}.rental_vat", False)
    direct = paid("rental_direct_costs") + (paid("rental_vat_input") if vat else ZERO)
    vat_paid = paid("rental_vat_paid") if vat else ZERO
    costs = costs + direct + vat_paid
    result["other_direct"] = (ZERO if own != all_of_it else shared["other"]) + direct
    result["other"] = fraction_of(shared["other"], own, all_of_it, SHARE) + direct
    result["costs"] = costs
    result["surplus"] = c.get("rental_receipts") - costs
    share = c.number(f"src.{sid}.rental_ownership_percent", _HUNDRED)
    result["own_surplus"] = percent_of(c.get("rental_receipts") - costs, share)
    rent, local = _rent_share(c)
    cut = _HUNDRED - geteilt_durch(rent * _HUNDRED, local)
    result["cheap_rent_cut"] = Euro.gerundet(cut, SHARE).betrag
    return result


def _spread_by_year(c: Calc) -> dict[str, Euro]:
    """Maintenance spread over years: this year's part by the year of payment."""
    sid = c.entity_id
    whole = c.get("rental_spread_maintenance")  # checks the entries
    end = _end_date(c)
    result = {f"spread_{age}": ZERO for age in range(_POOL_YEARS)}
    for n in range(1, whole_number(c, f"src.{sid}.rental_spread_count", 10) + 1):
        if c.flag(f"src.{sid}.rental_spread_{n}_near_acquisition", False) and _near_acquisition(c):
            continue
        amount = c.amount(f"src.{sid}.rental_spread_{n}_amount")
        years = int(c.number(f"src.{sid}.rental_spread_{n}_years"))
        age = c.year - int(c.number(f"src.{sid}.rental_spread_{n}_year"))
        if age >= years or (end is not None and end.year < c.year):
            continue
        part = fraction_of(amount, 1, years, kaufmaennisch_cent("§ 82b Abs. 1 EStDV (equal parts)"))
        last = age + 1 == years or (end is not None and end.year == c.year)
        name = f"spread_{age}"
        result[name] = result[name] + (amount - _times(part, age) if last else part)
    if total(result.values()) != whole:
        raise c.unsupported("rule_data_invalid", "The parts of the spread maintenance do not add up")
    return result


# -- business ------------------------------------------------------------------------------------------------


def _business_lines(c: Calc) -> Fields:
    """Tax free share of the profit and the gain or loss from a sale of the business, before the allowance."""
    sid = c.entity_id
    owner = next(s.taxpayer_id for s in c.assessment.sources if s.id == sid)
    exempt = c.amount(f"src.{sid}.partial_income_exempt", ZERO)
    gain = c.get("disposal_gain")
    allowance = c.flag(f"src.{sid}.disposal_allowance_request", False)
    reduced = c.flag(f"src.{sid}.disposal_reduced_rate", False)
    taxed = max(ZERO, taxable_disposal(c, owner, sid))
    positive = max(ZERO, gain)
    return {
        "exempt": exempt - c.amount(f"src.{sid}.partial_income_nondeductible", ZERO),
        "gain_with_allowance": positive if allowance else ZERO,
        "gain_without_allowance": ZERO if allowance else positive,
        "reduced_with_allowance": taxed if allowance and reduced else ZERO,
        "reduced_without_allowance": taxed if reduced and not allowance else ZERO,
        "loss": max(ZERO, -gain),
    }


@node("form_business_profit", entity="source", citation="Anlagen G, S", target=FORM_LINES)
def form_business_profit(c: Calc) -> Fields:
    """Profit of the year without the sale of the business; the tax free share and the gain have own lines."""
    return {"profit": current_profit(c, c.entity_id), **_business_lines(c)}


@node("form_farm_disposal", entity="source", citation="Anlage L", target=FORM_LINES)
def form_farm_disposal(c: Calc) -> Fields:
    return _business_lines(c)


@node("form_cash_kind", entity="source", citation="Anlage EÜR", target=FORM_LINES)
def form_cash_kind(c: Calc) -> Fields:
    """Kind of income and owner of the business as the form numbers them."""
    source = next(s for s in c.assessment.sources if s.id == c.entity_id)
    kinds = {"agriculture": "1", "business": "2", "self_employed": "3"}
    return {
        "kind": kinds[source.kind],
        "owner": str(c.assessment.taxpayer_ids().index(source.taxpayer_id) + 1),
    }


@node("form_withdrawals", entity="source", citation="Anlage EÜR", target=FORM_LINES)
def form_withdrawals(c: Calc) -> Fields:
    """Withdrawals of the year with goods and private trips by business car, and contributions."""
    sid = c.entity_id
    return {
        "withdrawals": money(c, f"src.{sid}.eur_withdrawals", None)
        + money(c, f"src.{sid}.eur_private_use")
        + c.get("business_car_private_use")
        + c.get("business_car_vat"),
        "contributions": money(c, f"src.{sid}.eur_contributions", None),
    }


def _assets(c: Calc) -> list[AssetYear]:
    sid = c.entity_id
    return asset_years(c, sid, c.flag(f"src.{sid}.eur_small_business"))


@node("form_cash_receipts", entity="source", citation="Anlage EÜR", target=FORM_LINES)
def form_cash_receipts(c: Calc) -> Fields:
    """Receipts of the cash accounting; the VAT on private use and on sold assets counts as collected."""
    sid = c.entity_id
    small = c.flag(f"src.{sid}.eur_small_business")
    count = len(_assets(c))
    sale_vat = total(money(c, f"src.{sid}.eur_asset_{n}_sale_vat") for n in range(1, count + 1))
    revenue = money(c, f"src.{sid}.eur_revenue")
    exempt = money(c, f"src.{sid}.eur_revenue_tax_free") + money(c, f"src.{sid}.eur_other_income")
    receipts = (
        revenue
        + exempt
        + money(c, f"src.{sid}.eur_vat_collected")
        + money(c, f"src.{sid}.eur_vat_refunded")
        + money(c, f"src.{sid}.eur_private_use")
        + total(a.receipts for a in _assets(c))
        + c.get("business_car_private_use")
        + c.get("business_car_vat")
    )
    return {
        "small": revenue + exempt if small else ZERO,
        "small_exempt": exempt if small else ZERO,
        "taxed": ZERO if small else revenue,
        "exempt": ZERO if small else exempt,
        "vat": money(c, f"src.{sid}.eur_vat_collected") + c.get("business_car_vat") + sale_vat,
        "sales": total(a.receipts for a in _assets(c)) - sale_vat,
        "sum": receipts,
        "expenses": receipts - c.get("cash_surplus"),
        "profit": current_profit(c, sid),
    }


@dataclass(frozen=True, slots=True)
class _Written:
    """Depreciation of one asset of the business, split for the lines of the form."""

    kind: str
    method: str
    ordinary: Euro | None
    special: Euro
    remaining: Euro | None


def _written(c: Calc, n: int, asset: AssetYear) -> _Written:
    sid = c.entity_id
    kind = c.text(f"src.{sid}.eur_asset_{n}_kind")
    fixed = {"non_depreciable": "none", "building": "building"}
    method = fixed.get(kind) or c.text(f"src.{sid}.eur_asset_{n}_method")
    disposed = c.has_fact(f"src.{sid}.eur_asset_{n}_disposal_month")
    if method == "none":
        return _Written(kind, method, ZERO, ZERO, asset.depreciation)
    if not disposed:
        special = money(c, f"src.{sid}.eur_asset_{n}_special")
        business = _HUNDRED - c.number(f"src.{sid}.eur_asset_{n}_private_share", Decimal(0))
        special = percent_of(special, business)
        return _Written(kind, method, asset.depreciation - special, special, ZERO)
    if asset.regular is None:
        return _Written(kind, method, None, ZERO, None)
    special = money(c, f"src.{sid}.eur_asset_{n}_special")
    business = _HUNDRED - c.number(f"src.{sid}.eur_asset_{n}_private_share", Decimal(0))
    if method in ("immediate", "digital", "pool"):
        return _Written(kind, method, asset.depreciation, ZERO, ZERO)
    used = percent_of(asset.regular + special, business)
    special = percent_of(special, business)
    return _Written(kind, method, used - special, special, asset.depreciation - used)


def _sum_or_unknown(amounts: list[Euro | None]) -> Euro | None:
    known = [amount for amount in amounts if amount is not None]
    return total(known) if len(known) == len(amounts) else None


@node("form_cash_assets", entity="source", citation="Anlage EÜR", target=FORM_LINES)
def form_cash_assets(c: Calc) -> Fields:
    """Depreciation by kind of asset, special depreciation and remaining values of assets that left."""
    assets = _assets(c)
    written = [_written(c, n, asset) for n, asset in enumerate(assets, start=1)]
    usual = [w for w in written if w.method not in ("immediate", "pool")]
    return {
        "building": _sum_or_unknown([w.ordinary for w in usual if w.kind == "building"]),
        "intangible": _sum_or_unknown([w.ordinary for w in usual if w.kind == "intangible"]),
        "movable": _sum_or_unknown([w.ordinary for w in usual if w.kind in ("movable", "vehicle")]),
        "special": total(w.special for w in written),
        "reduction": total(a.reduction for a in assets),
        "low_value": _sum_or_unknown([w.ordinary for w in written if w.method == "immediate"]),
        "pool": _sum_or_unknown([w.ordinary for w in written if w.method == "pool"]),
        "remaining": _sum_or_unknown([w.remaining for w in written]),
        "input_vat": money(c, f"src.{c.entity_id}.eur_input_vat") + total(a.input_vat for a in assets),
        "addition": total(a.addition for a in assets),
    }


@node("form_cash_expenses", entity="source", citation="Anlage EÜR", target=FORM_LINES)
def form_cash_expenses(c: Calc) -> Fields:
    """Expenses with a limit, home office, cars, trips and double household, line by line."""
    sid = c.entity_id
    meals = money(c, f"src.{sid}.eur_meals")
    meals_part = percent_of(meals, c.param_number("business.meals_deductible_percent"))
    limit = c.param_amount("business.gift_limit")
    gifts = [
        money(c, f"src.{sid}.eur_gift_{n}_amount", None)
        for n in range(1, whole_number(c, f"src.{sid}.eur_gift_items", 100) + 1)
    ]
    office = c.get("business_home_office")
    months = room_months(c, sid)
    room = ZERO
    if months:
        lump_sum = fraction_of(
            c.param_amount("employment.home_office_room_lump_sum"), months, MONTHS_PER_YEAR, EXACT
        )
        room = max(money(c, f"src.{sid}.home_office_room_costs"), lump_sum)
    rate = c.param_amount("employment.business_travel_car_rate")
    contributed = rate.mal(c.number(f"src.{sid}.eur_vehicle_km", Decimal(0)), EXACT)
    fares = lodging = trip_meals = ZERO
    if c.flag(f"src.{sid}.business_travel", False):
        fares = c.amount(f"src.{sid}.travel_other_costs", ZERO)
        lodging = c.amount(f"src.{sid}.travel_accommodation", ZERO)
        fares = fares + _driver_nights(c, sid)
        trip_meals = _business_trips(c, sid) - fares - lodging
    second_home = family = ZERO
    if c.flag(f"src.{sid}.double_household", False) and c.flag(f"src.{sid}.dhh_own_household"):
        abroad = c.flag(f"src.{sid}.dhh_abroad", False)
        months_away = whole_number(c, f"src.{sid}.dhh_months", MONTHS_PER_YEAR, required=True)
        second_home = _times(_monthly_accommodation(c, sid, abroad), months_away)
        km = whole_number(c, f"src.{sid}.dhh_trip_km", 200_000)
        family = tiered_km_amount(
            km_tiers(c, "employment.double_household_trip_tiers"),
            km,
            whole_number(c, f"src.{sid}.dhh_family_trips", days_in_year(c.year) // 7 + 1),
            "§ 9 Abs. 1 Satz 3 Nr. 5 Satz 6 EStG: rate per full km (exact)",
        )
        first_last = rate.mal(Decimal(km) * c.number(f"src.{sid}.dhh_first_last_trips", Decimal(0)), EXACT)
        contributed = contributed + first_last
        trip_meals = trip_meals + _double_household(c, sid) - second_home - family - first_last
        if family_trips_by_car(c, sid):
            family = _family_allowance(c, sid)
    result: Fields = {
        "phone": _phone(c, sid),
        "gifts": total(gift for gift in gifts if gift <= limit),
        "gifts_not": total(gift for gift in gifts if gift > limit),
        "hospitality": meals_part,
        "hospitality_not": meals - meals_part,
        "meals": trip_meals,
        "room": room,
        "home_office": office - room,
        "home_work": office,  # the form of 2023 has one line for both
        "second_home": second_home,
        "lodging": lodging,
        "car_and_fares": money(c, f"src.{sid}.eur_vehicle_costs") + fares,
        "private_car": contributed,
        "commuting_cut": c.get("business_car_commuting_cut"),
        "commuting": _commute(c, sid) + family,
    }
    if uses_flat_expenses(c, sid):
        return {name: ZERO for name in result}
    return result


@node("form_withdrawal_rule", entity="source", citation="Anlage SZ", target=FORM_LINES)
def form_withdrawal_rule(c: Calc) -> Fields:
    """Lines of the interest that is not deductible; only above the exempt interest of § 4 Abs. 4a EStG."""
    sid = c.entity_id
    interest = money(c, f"src.{sid}.eur_interest_other")
    exempt = c.param_amount("business.interest_exempt_from_withdrawal_rule")
    if interest <= exempt or c.get("flat_expenses_used"):
        return {}
    added = c.get("interest_add_back")  # checks the entries
    transition = ZERO
    if c.flag(f"src.{sid}.disposal", False):
        transition = c.amount(f"src.{sid}.disposal_transition_result")
    sale = c.get("disposal_gain") + transition
    profit = c.get("cash_surplus") - c.get("nondeductible_expenses") + sale
    withdrawals = (
        money(c, f"src.{sid}.eur_withdrawals", None)
        + money(c, f"src.{sid}.eur_private_use")
        + c.get("business_car_private_use")
        + c.get("business_car_vat")
    )
    contributions = money(c, f"src.{sid}.eur_contributions", None)
    prior = c.amount(f"src.{sid}.eur_over_withdrawals_prior")
    all_withdrawals = withdrawals + money(c, f"src.{sid}.eur_withdrawals_prior", None)
    all_contributions = contributions + money(c, f"src.{sid}.eur_contributions_prior", None)
    year = withdrawals - profit - contributions
    lower = max(ZERO, min(year + prior, all_withdrawals - all_contributions))
    percent = c.param_number("business.withdrawal_interest_percent")
    return {
        "nondeductible": c.get("nondeductible_expenses"),
        "sale": sale,
        "profit": profit,
        "withdrawals": withdrawals,
        "contributions": contributions,
        "year": year,
        "all_years": year + prior,
        "all_withdrawals": all_withdrawals,
        "all_contributions": all_contributions,
        "surplus": all_withdrawals - all_contributions,
        "six_percent": fraction_of(lower, percent, _HUNDRED, SHARE),
        "interest": interest,
        "limit": interest - exempt,
        "added": added,
    }


@node("form_asset_register", entity="source", citation="Anlage AVEÜR", target=FORM_LINES)
def form_asset_register(c: Calc) -> Fields:
    """Assets by group: cost, value on 1 January, additions, depreciation, value on 31 December. No certain
    lines for a group with an asset used privately, contributed or sold with an unknown split."""
    sid = c.entity_id
    assets = _assets(c)
    groups = {"building": "building", "intangible": "intangible", "vehicle": "vehicle", "movable": "movable"}
    groups["non_depreciable"] = "land"
    columns = ("cost", "opening", "added", "special", "depreciation", "left", "closing")
    rows: dict[str, dict[str, list[Euro | None]]] = {
        group: {column: [] for column in columns} for group in groups.values()
    }
    pools: dict[int, list[Euro | None]] = {age: [] for age in range(_POOL_YEARS)}
    pool_parts: dict[int, list[Euro | None]] = {age: [] for age in range(_POOL_YEARS)}
    small = c.flag(f"src.{sid}.eur_small_business")
    for n, asset in enumerate(assets, start=1):
        prefix = f"src.{sid}.eur_asset_{n}_"
        written = _written(c, n, asset)
        age = c.year - int(c.number(prefix + "year"))
        cost = money(c, prefix + "net_price", None) - money(c, prefix + "iab_reduction")
        if small:
            cost = cost + money(c, prefix + "vat")
        unclear = (
            c.number(prefix + "private_share", Decimal(0)) != 0
            or c.flag(prefix + "from_private", False)
            or written.ordinary is None
        )
        if written.method == "immediate":
            continue  # low value assets have only their line in Anlage EÜR
        if written.method == "pool":
            if age < _POOL_YEARS:
                pools[age].append(None if unclear else cost)
                pool_parts[age].append(None if unclear else asset.depreciation)
            continue
        if written.method == "digital" and age > 0:
            continue  # written off in full in the year of purchase
        row = rows[groups[written.kind]]
        if age == 0:
            opening: Euro | None = ZERO
        elif written.method == "electric":
            opening = None
        else:
            opening = money(c, prefix + "book_value", None)
        # An asset written off in full leaves the opening value as the only trace.
        left = written.remaining
        if written.method == "none":
            disposed = c.has_fact(prefix + "disposal_month")
            left = (opening if age else cost) if disposed else ZERO
        added = cost if age == 0 else ZERO
        closing = (
            None
            if opening is None or left is None or written.ordinary is None
            else opening + added - written.special - written.ordinary - left
        )
        values = (cost, opening, added, written.special, written.ordinary, left, closing)
        for column, value in zip(columns, values, strict=True):
            row[column].append(None if unclear else value)
    result: Fields = {}
    for group, cells in rows.items():
        for column, amounts in cells.items():
            result[f"{group}_{column}"] = _sum_or_unknown(amounts)
    used = [rows["vehicle"]["special"], rows["movable"]["special"]]
    result["special"] = _sum_or_unknown([x for cell in used for x in cell])
    used = [rows["vehicle"]["depreciation"], rows["movable"]["depreciation"]]
    result["depreciation"] = _sum_or_unknown([x for cell in used for x in cell])
    for age, costs in pools.items():
        cost_sum, part = _sum_or_unknown(costs), _sum_or_unknown(pool_parts[age])
        result[f"pool_{age}_cost"] = cost_sum
        result[f"pool_{age}_part"] = part
        known = cost_sum is not None and part is not None
        result[f"pool_{age}_opening"] = _left(cost_sum, age) if known else None
        result[f"pool_{age}_closing"] = _left(cost_sum, age) - part if known else None  # type: ignore[operator]
    result["pool"] = _sum_or_unknown([x for parts in pool_parts.values() for x in parts])
    return result


def _left(cost: Euro | None, age: int) -> Euro:
    """Value of a collective item at the start of the year: one fifth less for every earlier year."""
    return ZERO if cost is None else fraction_of(cost, _POOL_YEARS - age, _POOL_YEARS, SHARE)


# -- agriculture ---------------------------------------------------------------------------------------------


@node("form_farm", entity="source", citation="Anlagen L, 13a", target=FORM_LINES)
def form_farm(c: Calc) -> Fields:
    """Kind of profit determination as the form numbers it, and the profit of each financial year with the
    part that falls on the calendar year. The profit is the one before the tax free part of partial income."""
    sid = c.entity_id
    c.get("farm_current_profit")  # checks the entries
    average = average_rate(c, sid)
    cash = c.flag(f"src.{sid}.cash_accounting", False)
    # A typed profit can come from accounts or from a cash accounting; the answer does not say which.
    result: Fields = {"method": "6" if average else "3" if cash else None}
    for n in range(1, MAX_YEARS + 1):
        for name in ("usual", "average"):
            result[f"{name}_{n}_whole"] = result[f"{name}_{n}_part"] = ZERO
    for n, months, inside in financial_years(c, sid):
        if cash:
            profit = c.get("cash_profit")
        elif average:
            profit = _average_rate_profit(c, sid, n, months)
        else:
            profit = c.amount(f"src.{sid}.farm_year_{n}_profit")
        name = "average" if average else "usual"
        result[f"{name}_{n}_whole"] = profit
        result[f"{name}_{n}_part"] = fraction_of(profit, inside, months, SHARE)
    third = result["usual_3_part"], result["average_3_part"]
    result["third_part"] = third[0] if third[1] == ZERO else third[1]
    return result


__all__ = ["FORM_LINES", "form_engine"]


# -- separate notices and sales of shares ----------------------------------------------------------------


@node("form_participations", entity="taxpayer", citation="Anlagen G, S, L", target=FORM_LINES)
def form_participations(c: Calc) -> Fields:
    """Every entry with a separate notice: current income, tax free share, sale of the share before the
    allowance. The names of the fields start with the number of the entry."""
    result: Fields = {}
    for n, entry in enumerate(c.get("participations"), start=1):
        result[f"{n}_profit"] = entry.current
        result[f"{n}_exempt"] = entry.exempt
        result[f"{n}_extraordinary"] = entry.extraordinary
        sold = entry.disposal is not None
        allowance = sold and c.flag(f"{entry.prefix}_disposal_allowance_request", False)
        reduced = sold and c.flag(f"{entry.prefix}_disposal_reduced_rate", False)
        gain = entry.disposal or ZERO
        positive = max(ZERO, gain)
        taxed = max(ZERO, taxable_share_disposal(c, c.entity_id, entry))
        result[f"{n}_gain_with_allowance"] = positive if allowance else ZERO
        result[f"{n}_gain_without_allowance"] = ZERO if allowance else positive
        result[f"{n}_reduced_with_allowance"] = taxed if allowance and reduced else ZERO
        result[f"{n}_reduced_without_allowance"] = taxed if reduced and not allowance else ZERO
        result[f"{n}_loss"] = max(ZERO, -gain)
    return result


@node("form_share_sales", entity="taxpayer", citation="Anlage G", target=FORM_LINES)
def form_share_sales(c: Calc) -> Fields:
    """Result of every sale of shares before and after the partial income method, without the allowance, which
    the tax office takes off itself; a loss that does not count is 0."""
    result: Fields = {}
    for n, sale in enumerate(c.get("share_sales"), start=1):
        counts = sale.gain >= ZERO or sale.taxable != ZERO
        result[f"{n}_gain"] = sale.gain
        partial = sale.partial if counts else ZERO
        result[f"{n}_partial"] = partial
        result[f"{n}_taxed_gain"] = max(
            ZERO, partial
        )  # the form of 2023 has a line for gains and one for losses
        result[f"{n}_taxed_loss"] = max(ZERO, -partial)
    return result
