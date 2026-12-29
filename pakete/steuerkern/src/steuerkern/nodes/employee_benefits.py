"""Tax-free wages after the standard retirement age, mobility premium and employee savings bonus (E3j).

Spec: docs/engine/e3j-small-gaps.md.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, ab_cent, auf_euro, prozent
from steuerkern.nodes._actual_travel import counted_family_trips, trip_details
from steuerkern.nodes._common import (
    MONTHS_PER_YEAR,
    ZERO,
    days_in_year,
    joint_scaled,
    table,
    total,
    whole_number,
)
from steuerkern.nodes._home_office import KINDS, cash_accounting_sources, uses_flat_expenses
from steuerkern.nodes.cash_profit import _commute, _commute_amount, _commute_distance
from steuerkern.nodes.employment import (
    _routes,
    _sources,
    actual_work_expenses,
    km_tiers,
    tiered_km_amount,
)
from steuerkern.nodes.work_expenses import MAX_KM

COMMUTE = "§ 9 Abs. 1 Satz 3 Nr. 4 EStG: rate per full km (exact)"


# -- tax-free wages after the standard retirement age --------------------------------------------------------


def _months_after_retirement_age(c: Calc, birth: date) -> int:
    """Calendar months of the year that begin after the month in which the standard age is reached.

    The age is complete at the end of the day before the birthday (§ 187 Abs. 2, § 188 Abs. 2 BGB).
    """
    increase = table(c, "employment.standard_retirement_age_months").get(str(birth.year))
    if increase is None:
        first_year = min(int(year) for year in table(c, "employment.standard_retirement_age_months"))
        if birth.year < first_year:
            return MONTHS_PER_YEAR
        increase = c.param_number("employment.standard_retirement_age_months_default")
    last_day = birth - timedelta(days=1)
    reached = last_day.year * MONTHS_PER_YEAR + last_day.month - 1 + int(increase)
    return max(0, min(MONTHS_PER_YEAR, c.year * MONTHS_PER_YEAR + MONTHS_PER_YEAR - 1 - reached))


@node("active_pension_wages", entity="taxpayer", citation="§ 3 Nr. 21 EStG, §§ 35, 235 SGB VI")
def active_pension_wages(c: Calc) -> Euro:
    """Wages the employer left tax-free after the standard retirement age (Aktivrente, from 2026).

    The amount is not part of the gross wage of the certificate; it is only checked here (2,000 EUR for each
    month that meets the conditions, months after the standard age) and splits the work expenses.
    """
    tid = c.entity_id
    sources = _sources(c)
    for sid in sources:
        if c.flag(f"src.{sid}.active_pension_missed", False):
            raise c.unsupported(
                "active_pension_taxed",
                f"Source {sid}: wages that are tax-free under § 3 Nr. 21 EStG but were taxed; "
                "the split of the contributions on the certificate is not supported yet",
                f"src.{sid}.active_pension_missed",
            )
    amount = total(c.amount(f"src.{sid}.active_pension_tax_free", ZERO) for sid in sources)
    if amount == ZERO:
        return ZERO
    months = whole_number(c, f"tp.{tid}.active_pension_months", MONTHS_PER_YEAR, required=True)
    if months > _months_after_retirement_age(c, c.day(f"tp.{tid}.birth_date")):
        raise c.unsupported(
            "active_pension_too_much",
            f"tp.{tid}: more months with tax-free wages than months after the standard retirement age",
            f"tp.{tid}.active_pension_months",
        )
    limit = c.param_amount("employment.active_pension_monthly").mal(
        Decimal(months), ab_cent("§ 3 Nr. 21 Satz 3 EStG: one twelfth per month (exact)")
    )
    if amount > limit:
        raise c.unsupported(
            "active_pension_too_much",
            f"tp.{tid}: tax-free wages above 2,000 EUR per month (§ 3 Nr. 21 EStG)",
            f"tp.{tid}.active_pension_months",
        )
    if any(c.flag(f"src.{sid}.active_pension_full_health", False) for sid in sources):
        raise c.unsupported(
            "active_pension_private_health",
            "Voluntary or private health insurance next to tax-free wages: the certificate shows the full "
            "contributions, their split (§ 10 Abs. 2 Satz 1 Nr. 1 EStG) is not supported yet",
        )
    return amount


# -- mobility premium ----------------------------------------------------------------------------------------


def _basic_allowance(c: Calc) -> Euro:
    """End of the zero zone of the tariff (§ 32a Abs. 1 Satz 2 Nr. 1 EStG)."""
    end = c.tariff.einkommensteuer.zonen[0].bis
    if end is None:
        raise ValueError("The tariff has no zero zone")
    return Euro(end)


def _long_part(c: Calc, tiers: list[tuple[int, Euro]], km: int, times: int) -> Euro:
    """The part of a distance allowance from the 21st full kilometre."""
    short = min(km, int(c.param_number("employment.mobility_premium_first_km")) - 1)
    return tiered_km_amount(tiers, km, times, COMMUTE) - tiered_km_amount(tiers, short, times, COMMUTE)


def _family_trips(c: Calc, sid: str) -> Euro:
    """Family trips of a double household from the 21st kilometre (§ 9 Abs. 1 Satz 3 Nr. 5 Satz 6)."""
    if not c.flag(f"src.{sid}.double_household", False) or not c.flag(f"src.{sid}.dhh_own_household"):
        return ZERO
    if c.flag(f"src.{sid}.second_home_commute_instead", False):
        return ZERO
    km = whole_number(c, f"src.{sid}.dhh_trip_km", MAX_KM)
    trips = counted_family_trips(c, sid, whole_number(c, f"src.{sid}.dhh_family_trips", days_in_year(c.year)))
    part = _long_part(c, km_tiers(c, "employment.double_household_trip_tiers"), km, trips)
    replaced = trip_details(c, sid) or c.amount(f"src.{sid}.dhh_reimbursement", ZERO) > ZERO
    if part > ZERO and replaced:
        raise c.unsupported(
            "mobility_premium_combined",
            f"Source {sid}: mobility premium for family trips with a reimbursement by the employer, tickets "
            "or actual costs",
            "hh.mobility_premium_request",
        )
    return part


def _job_trips(c: Calc) -> Euro:
    tiers = km_tiers(c, "employment.commuting_allowance_tiers")
    routes = [route for sid in _sources(c) for route in _routes(c, sid)]
    part = total(_long_part(c, tiers, km, days) for km, days, _ in routes)
    if part > ZERO:
        whole = total(tiered_km_amount(tiers, km, days, COMMUTE) for km, days, _ in routes)
        if c.get("commuting_allowance") != whole:
            raise c.unsupported(
                "mobility_premium_combined",
                "Mobility premium where the commuting allowance is capped, reimbursed or replaced "
                "by ticket costs: the law does not say which kilometres are left",
                "hh.mobility_premium_request",
            )
    return part + total(_family_trips(c, sid) for sid in _sources(c))


def _business_trips(c: Calc) -> Euro:
    tid = c.entity_id
    cash = cash_accounting_sources(c, tid)
    if any(sid not in cash for kind in KINDS for sid in c.assessment.sources_of(tid, kind)):
        raise c.unsupported(
            "mobility_premium_combined",
            "Mobility premium with a business whose profit was entered as a result: its trips are not known",
            "hh.mobility_premium_request",
        )
    result = ZERO
    for sid in cash:
        km, days = _commute_distance(c, sid)
        part = _long_part(c, km_tiers(c, "employment.commuting_allowance_tiers"), km, days)
        trips = part + _family_trips(c, sid)
        if trips > ZERO and uses_flat_expenses(c, sid):
            raise c.unsupported(
                "mobility_premium_combined",
                f"Source {sid}: mobility premium with flat expenses; the distance allowance is not deducted "
                "on its own then",
                "hh.mobility_premium_request",
            )
        if part > ZERO and _commute(c, sid) != _commute_amount(c, km, days):
            raise c.unsupported(
                "mobility_premium_combined",
                f"Source {sid}: mobility premium where the allowance is capped or replaced by ticket costs",
                "hh.mobility_premium_request",
            )
        result = result + trips
    return result


@node("mobility_premium_basis", entity="taxpayer", citation="§ 101 Satz 1 und 3 EStG")
def mobility_premium_basis(c: Calc) -> Euro:
    """Distance allowances from the 21st kilometre that count for the premium, before the income limit.

    Employees: only as far as they exceed the employee lump sum together with the other work expenses.
    From 2026 union fees are deducted beside the lump sum and do not use it up.
    """
    if c.get("active_pension_wages") > ZERO:
        raise c.unsupported(
            "mobility_premium_combined",
            "Mobility premium together with tax-free wages under § 3 Nr. 21 EStG",
            "hh.mobility_premium_request",
        )
    job = _job_trips(c)
    if job > ZERO:
        expenses = actual_work_expenses(c)
        if c.param_number("employment.union_fees_beside_lump_sum") != 1:
            expenses = expenses + c.get("union_fees")
        job = min(job, max(ZERO, expenses - c.param_amount("employment.employee_lump_sum")))
    return job + _business_trips(c)


@node("mobility_premium", citation="§§ 101, 104, 105 Abs. 1 EStG")
def mobility_premium(c: Calc) -> Euro:
    """14 percent of the basis, limited to the gap between taxable income and basic allowance (joint: twice).

    Only on application, and only from 10 EUR on. It is credited against the assessed tax (`balance`).
    """
    if not c.flag("hh.mobility_premium_request", False):
        return ZERO
    gap = joint_scaled(c, _basic_allowance(c)) - c.get("taxable_income")
    basis = min(
        total(c.get("mobility_premium_basis", t) for t in c.assessment.taxpayer_ids()), max(ZERO, gap)
    )
    premium = basis.mal(
        prozent(c.param_number("employment.mobility_premium_rate")),
        ab_cent("§ 101 Satz 4 EStG (no rounding stated, cents kept)"),
    )
    return premium if premium >= c.param_amount("employment.mobility_premium_minimum") else ZERO


# -- employee savings bonus ----------------------------------------------------------------------------------


@node("employee_savings_bonus", citation="§ 13 Abs. 1 und 2, § 14 Abs. 4 5. VermBG")
def employee_savings_bonus(c: Calc) -> Euro:
    """Arbeitnehmer-Sparzulage of the year: 20 percent (shares, funds) and 9 percent (building savings).

    Taxable income with all child allowances (context `surcharge`, BMF letter on the 5. VermBG, Rn. 82), at
    most the limit of the kind (40,000 EUR, until 2023 20,000 for funds and 17,900 for building savings;
    doubled for joint assessment). The office sets it with the tax assessment but pays it at the end of the
    blocking period, so it is no part of `balance`.
    """
    bonus = {"funds": ZERO, "building": ZERO}
    for tid in c.assessment.taxpayer_ids():
        if c.flag(f"tp.{tid}.savings_several_contracts", False):
            raise c.unsupported(
                "savings_bonus_several_contracts",
                "Savings bonus for several contracts of the same kind (rounded per contract)",
                f"tp.{tid}.savings_several_contracts",
            )
        saved_amounts = {
            "funds": c.amount(f"tp.{tid}.savings_funds", ZERO),
            "building": c.amount(f"tp.{tid}.savings_building", ZERO),
        }
        for kind, amount in saved_amounts.items():
            saved = min(
                Euro.gerundet(amount.betrag, auf_euro("Data transmission in full euros")),
                c.param_amount(f"employment.savings_bonus_{kind}_max"),
            )
            bonus[kind] = bonus[kind] + saved.mal(
                prozent(c.param_number(f"employment.savings_bonus_{kind}_rate")),
                auf_euro("§ 6 Abs. 1 VermBDV: full euros per contract, rounded up"),
            )
    if total(bonus.values()) == ZERO:
        return ZERO
    limits = {
        "funds": joint_scaled(c, c.param_amount("employment.savings_bonus_income_limit")),
        "building": joint_scaled(c, c.param_amount("employment.savings_bonus_building_income_limit")),
    }
    taxable = c.get("taxable_income", context="surcharge")
    bonus = {kind: amount for kind, amount in bonus.items() if amount > ZERO and taxable <= limits[kind]}
    outside = c.get("partial_income_adjustment")
    if c.get("capital_flat_tax", context="surcharge") > ZERO:
        outside = outside + c.get("capital_taxable")
    if any(taxable + outside > limits[kind] for kind in bonus):
        raise c.unsupported(
            "savings_bonus_income_limit",
            "Savings bonus where only capital income at the flat rate or tax-free parts of income exceed the "
            "limit: whether § 2 Abs. 5a EStG applies here is not stated",
        )
    return total(bonus.values())
