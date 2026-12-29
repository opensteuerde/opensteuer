"""Employment income nodes (Anlage N): commuting, home office, work expenses, wages."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, ab_cent
from steuerkern.nodes._actual_travel import (
    commute_car_costs,
    commute_extras,
    commute_subsidies,
    disability_costs,
)
from steuerkern.nodes._common import (
    MONTHS_PER_YEAR,
    ZERO,
    days_in_year,
    fraction_of,
    is_joint,
    table,
    total,
    whole_number,
)
from steuerkern.nodes._home_office import business_days
from steuerkern.nodes._residence import lump_sum_in_months
from steuerkern.nodes._wage_certificate import gross_wage
from steuerkern.nodes.agriculture import farm_allowance_share
from steuerkern.nodes.assets import money


def _sources(c: Calc) -> list[str]:
    return c.assessment.sources_of(c.entity_id, "employment")


def _routes(c: Calc, sid: str) -> list[tuple[int, int, bool]]:
    """Commuting routes of an employment source as (full km, days, own or provided car).

    Several routes: `src.<id>.commuting_routes` = N (whole number) and, for n = 1..N, the facts
    `src.<id>.route_<n>_km`, `route_<n>_days` and optional `route_<n>_own_car`. The single-route keys
    `commuting_km`, `commuting_days`, `commuting_own_car` stay valid and mean one route; mixing both
    forms for one source is NotSupported.
    """
    count_key = f"src.{sid}.commuting_routes"
    legacy = any(
        c.has_fact(f"src.{sid}.{name}") for name in ("commuting_km", "commuting_days", "commuting_own_car")
    )
    if not c.has_fact(count_key):
        return [
            (
                whole_number(c, f"src.{sid}.commuting_km", 1000),  # only full km count
                whole_number(c, f"src.{sid}.commuting_days", days_in_year(c.year)),
                c.flag(f"src.{sid}.commuting_own_car", False),
            )
        ]
    if legacy:
        raise c.unsupported(
            "commuting_routes_mixed",
            f"Source {sid}: commuting_routes and the single-route keys are mixed",
            f"src.{sid}.commuting_routes",
        )
    count = whole_number(c, count_key, 20, required=True)
    return [
        (
            whole_number(c, f"src.{sid}.route_{n}_km", 1000, required=True),
            whole_number(c, f"src.{sid}.route_{n}_days", days_in_year(c.year), required=True),
            c.flag(f"src.{sid}.route_{n}_own_car", False),
        )
        for n in range(1, count + 1)
    ]


def km_tiers(c: Calc, name: str) -> list[tuple[int, Euro]]:
    """A rate table `first km -> rate per full km` from the rules, sorted by its first kilometre."""
    return sorted(
        ((int(first), Euro(str(rate))) for first, rate in table(c, name).items()), key=lambda tier: tier[0]
    )


def tiered_km_amount(tiers: list[tuple[int, Euro]], km: int, times: int, citation: str) -> Euro:
    """Distance `km` driven `times` times, each kilometre at the rate of its tier (exact for whole km)."""
    amount = ZERO
    for index, (first, rate) in enumerate(tiers):
        last = tiers[index + 1][0] - 1 if index + 1 < len(tiers) else km
        in_tier = max(0, min(km, last) - first + 1)
        amount = amount + rate.mal(Decimal(in_tier * times), ab_cent(citation))
    return amount


@dataclass(frozen=True)
class CommuteCosts:
    """Commuting of a taxpayer before subsidies. `actual` are the sources that count with actual costs."""

    amount: Euro
    ferries: Euro
    actual: frozenset[str]


def commute_costs(c: Calc) -> CommuteCosts:
    """Distance allowance or higher ticket costs of all jobs; with a disability actual costs if higher."""
    tiers = km_tiers(c, "employment.commuting_allowance_tiers")
    cap = c.param_amount("employment.commuting_allowance_cap")
    citation = "§ 9 Abs. 1 Satz 3 Nr. 4 EStG (exact for whole km and days)"

    def allowance(sids: list[str]) -> Euro:
        limited = unlimited = tickets = ZERO
        for sid in sids:
            for km, days, own_car in _routes(c, sid):
                amount = tiered_km_amount(tiers, km, days, citation)
                if own_car:
                    unlimited = unlimited + amount
                else:
                    limited = limited + amount
            tickets = tickets + c.amount(f"src.{sid}.public_transport_costs", ZERO)
        return max(min(limited, cap) + unlimited, tickets)

    sources = _sources(c)
    plain = allowance(sources)
    extras = [sid for sid in sources if commute_extras(c, sid)]
    ferries = total(money(c, f"src.{sid}.commuting_ferry_costs") for sid in extras)
    actual = [
        sid
        for sid in extras
        if disability_costs(c, sid, "commuting_disability_costs", "commuting_disability_all_year")
    ]
    if actual:
        costs = allowance([sid for sid in sources if sid not in actual])
        for sid in actual:
            car_km = sum(km * days for km, days, own_car in _routes(c, sid) if own_car)
            costs = costs + commute_car_costs(c, sid, car_km)
            costs = costs + c.amount(f"src.{sid}.public_transport_costs", ZERO)
            costs = costs + money(c, f"src.{sid}.commuting_other_costs")
        if costs > plain:
            return CommuteCosts(costs, ferries, frozenset(actual))
    return CommuteCosts(plain, ferries, frozenset())


@node("commuting_allowance", entity="taxpayer", citation="§ 9 Abs. 1 Satz 3 Nr. 4, Abs. 2 EStG")
def commuting_allowance(c: Calc) -> Euro:
    """Entfernungspauschale of the taxpayer: per route km x days x rate (tiers by km of the route).

    The cap (4,500 EUR) applies per taxpayer and calendar year, not per employer or route, and only to
    the sum of the routes without an own or provided car (Satz 2). § 9 Abs. 2 Satz 2: ticket costs of public
    transport count where their sum exceeds the allowance of all routes. § 9 Abs. 2 Satz 3: with a severe
    disability the actual costs of a job count if they are higher. Ferries and flights come on top (Nr. 4
    Satz 3). Tax-free benefits, employer allowances taxed at a flat rate (§ 40 Abs. 2 Satz 3) and subsidies
    of the employment agency reduce the sum, not below zero.
    """
    costs = commute_costs(c)
    subsidies = total(commute_subsidies(c, sid) for sid in _sources(c))
    return max(ZERO, costs.amount + costs.ferries - subsidies)


@node("home_office_allowance", entity="taxpayer", citation="§ 4 Abs. 5 Satz 1 Nr. 6c EStG")
def home_office_allowance(c: Calc) -> Euro:
    """Home office day rate: days of all sources x rate, at most the maximum days (1,260 EUR per year).

    Nr. 6c Satz 3: no day rate where a home office room is deducted (Nr. 6b). The days in the months of
    the room (`home_office_days_in_room_months`, only read if the room is claimed) are therefore left out.
    """
    days = 0
    excluded = 0
    for sid in _sources(c):
        source_days = whole_number(c, f"src.{sid}.home_office_days", days_in_year(c.year))
        days += source_days
        if c.flag(f"src.{sid}.home_office_room", False):
            in_room_months = whole_number(c, f"src.{sid}.home_office_days_in_room_months", source_days)
            if in_room_months > 0 and c.get("home_office_room_expenses") == ZERO:
                raise c.unsupported(
                    "home_office_room_contradicts",
                    f"Source {sid}: days in months with a home office room but no room months",
                    f"src.{sid}.home_office_room_months",
                )
            excluded += in_room_months
    used = business_days(c, c.entity_id)
    if days - excluded + used > days_in_year(c.year):
        raise c.unsupported(
            "home_office_days_too_many",
            "The home office days of all activities exceed the days of the year",
            next((f"src.{s}.home_office_days" for s in _sources(c)), None),
        )
    cap = int(c.param_number("employment.home_office_max_days"))
    days = min(days - excluded, cap - min(used, cap))
    rate = c.param_amount("employment.home_office_daily_rate")
    return rate.mal(Decimal(days), ab_cent("§ 4 Abs. 5 Satz 1 Nr. 6c EStG (exact)"))


@node("wages", entity="taxpayer", citation="§ 19 Abs. 1 EStG; Lohnsteuerbescheinigung line 3")
def wages(c: Calc) -> Euro:
    """Gross wages of all wage tax certificates, without the Versorgungsbezuege (§ 19 Abs. 2) and the pay for
    a side job that is tax-free under § 3 Nr. 26 or 26a, plus the taxed pay of a side job without wage tax.
    The benefit of a company car counts as corrected in the return (`company_car_reduction`)."""
    sources = c.assessment.sources_of(c.entity_id, "employment")
    certificates = total(gross_wage(c, s) for s in sources)
    taxed = certificates - c.get("company_car_reduction")
    return taxed - c.get("service_pension_gross") + c.get("side_job_wages")


def actual_work_expenses(c: Calc) -> Euro:
    """All work expenses of the certificates' jobs except the union fees, before the lump sum."""
    sources = _sources(c)
    return (
        c.get("commuting_allowance")
        + c.get("home_office_allowance")
        + c.get("home_office_room_expenses")
        + c.get("work_equipment_expenses")
        + c.get("training_expenses")
        + c.get("business_travel_expenses")
        + c.get("double_household_expenses")
        + c.get("moving_expenses")
        + c.get("minor_work_expenses")
        + c.get("side_job_costs")
        + total(c.amount(f"src.{s}.other_work_expenses", ZERO) for s in sources)
        + total(c.amount(f"src.{s}.extraordinary_costs", ZERO) for s in sources)
    )


def _taxable_share(c: Calc, costs: Euro, tax_free: Euro) -> Euro:
    """Part of the costs that belongs to the taxed wages (§ 3c Abs. 1 EStG), by the ratio of the wages."""
    months = whole_number(c, f"tp.{c.entity_id}.active_pension_months", MONTHS_PER_YEAR, required=True)
    if len(_sources(c)) != 1 or months != MONTHS_PER_YEAR:
        raise c.unsupported(
            "active_pension_work_expenses",
            "Work expenses above the lump sum with tax-free wages (§ 3 Nr. 21 EStG) of part of the year or "
            "of one of several jobs: which costs belong to them is not asked yet",
            f"tp.{c.entity_id}.active_pension_months",
        )
    taxed = c.get("wages")
    return fraction_of(
        costs, taxed.betrag, (taxed + tax_free).betrag, ab_cent("§ 3c Abs. 1 EStG (cents kept)")
    )


@node("work_expenses", entity="taxpayer", citation="§ 9, § 9a Satz 1 Nr. 1 Buchst. a, Satz 2 und 3 EStG")
def work_expenses(c: Calc) -> Euro:
    """The larger of the actual work expenses and the employee lump sum (at most the wages).

    Actual: commuting, home office day rate and room, equipment, training, business trips, double household,
    moving costs, small items and the free sum `other_work_expenses`. Union fees count with the actual costs;
    from 2026 they are deducted in addition to the lump sum (§ 9a Satz 3, `union_fees_beside_lump_sum`). With
    tax-free wages under § 3 Nr. 21 only the share of the taxed wages counts; the lump sum stays whole.
    """
    return work_expenses_with(c, ZERO, ZERO)


def work_expenses_with(c: Calc, extra_costs: Euro, extra_wages: Euro) -> Euro:
    """Work expenses if further costs and wages (foreign, for the progression clause) are added."""
    actual = actual_work_expenses(c) + extra_costs
    unions = c.get("union_fees")
    full = lump_sum_in_months(c, c.entity_id, c.param_amount("employment.employee_lump_sum"))
    lump_sum = min(full, max(ZERO, c.get("wages") + extra_wages))
    tax_free = c.get("active_pension_wages")
    if tax_free > ZERO and (actual + unions > lump_sum or unions > ZERO):
        actual = _taxable_share(c, actual, tax_free)
        unions = _taxable_share(c, unions, tax_free)
    if c.param_number("employment.union_fees_beside_lump_sum") == 1:
        return max(actual, lump_sum) + unions
    return max(actual + unions, lump_sum)


@node("employment_income", entity="taxpayer", citation="§ 19, § 2 Abs. 2 Satz 1 Nr. 2 EStG")
def employment_income(c: Calc) -> Euro:
    """Income from employment: wages minus work expenses (may be negative), plus the income from
    Versorgungsbezuege (after their own relief and lump sum)."""
    return c.get("wages") - c.get("work_expenses") + c.get("service_pension_income")


@node("side_income", entity="taxpayer", citation="§ 46 Abs. 2 Nr. 1 EStG")
def side_income(c: Calc) -> Euro:
    """Income without wage tax of an employee (§ 46 Abs. 2 Nr. 1, Abs. 3 EStG).

    The sum of business profit, farm income after the allowance of § 13 Abs. 3, rental income, other income
    (pensions, § 22 Nr. 3, § 23), capital income taxed at the tariff under § 32d Abs. 2 and foreign wages
    without German wage tax. It keeps its sign: spouses assessed jointly net a loss of one against the
    income of the other (§ 26b).

    Other capital income is left out: it is settled by the withholding tax (§ 43 Abs. 5 EStG, open point).

    Only an assessment with wage tax falls under § 46: a single taxpayer needs an employment source, for
    spouses assessed jointly one of them is enough (§ 26b).
    """
    ids = c.assessment.taxpayer_ids() if is_joint(c) else (c.entity_id,)
    if not any(c.assessment.sources_of(tid, "employment") for tid in ids):
        return ZERO
    return (
        c.get("business_profit")
        + c.get("agriculture_income")
        - farm_allowance_share(c, c.entity_id)
        + c.get("rental_income")
        + c.get("other_income")
        + c.get("capital_tariff_income")
        + c.get("foreign_wages_without_wage_tax")
        - c.get("foreign_tax_deduction")
    )
