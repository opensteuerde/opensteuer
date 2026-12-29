"""Agriculture and forestry (§ 13 EStG, Anlage L): profit, split of the financial year, disposal, allowance.

One source of kind `agriculture` per farm. The profit is typed (accounts or a finding), an average-rate profit
(§ 13a) or the result of `cash_profit`. `farm_years` items hold the financial years that touch the calendar
year: item 1 ends in it (or is the calendar year), item 2 begins in it. See docs/engine/e3l-agriculture.md.
"""

from __future__ import annotations

from decimal import Decimal

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, geteilt_durch, kaufmaennisch_cent
from steuerkern.nodes._common import (
    MONTHS_PER_YEAR,
    ZERO,
    fraction_of,
    joint_scaled,
    table,
    total,
    whole_number,
)
from steuerkern.nodes.assets import money
from steuerkern.nodes.disposal import disposals_of_kind
from steuerkern.nodes.participations import participation_income

KIND = "agriculture"
MAX_YEARS = 3
MAX_MONTHS = 24
OTHER_YEAR = "other"
ROUNDING = kaufmaennisch_cent("§§ 4a, 13a EStG: no rounding prescribed, commercial rounding to the cent")


def average_rate(c: Calc, sid: str) -> bool:
    chosen = c.flag(f"src.{sid}.farm_average_rate", False)
    if chosen and c.flag(f"src.{sid}.cash_accounting", False):
        raise c.unsupported(
            "farm_average_rate_and_cash",
            f"Source {sid}: average rates and cash accounting cannot be combined",
            f"src.{sid}.farm_average_rate",
        )
    return chosen


def financial_years(c: Calc, sid: str) -> list[tuple[int, int, int]]:
    """(item, months of the financial year, months of it in this calendar year), § 4a Abs. 2 Nr. 1 EStG."""
    kind = c.text(f"src.{sid}.farm_financial_year")
    if c.flag(f"src.{sid}.cash_accounting", False):
        if kind != "calendar":
            raise c.unsupported(
                "farm_cash_other_year",
                f"Source {sid}: cash accounting covers one calendar year here; with another financial year "
                "type the profits of both financial years instead (farm_year_{n}_profit)",
                f"src.{sid}.farm_financial_year",
            )
        return [(1, MONTHS_PER_YEAR, MONTHS_PER_YEAR)]
    if kind == OTHER_YEAR:
        if not c.flag(f"src.{sid}.farm_whole_months"):
            raise c.unsupported(
                "farm_year_mid_month",
                f"Source {sid}: financial years that do not begin on the first of a month: the law asks "
                "for a split by time and does not say whether days or months count",
                f"src.{sid}.farm_whole_months",
            )
        years = []
        for n in range(1, whole_number(c, f"src.{sid}.farm_years", MAX_YEARS, required=True) + 1):
            months = whole_number(c, f"src.{sid}.farm_year_{n}_months", MAX_MONTHS, required=True)
            inside = whole_number(
                c, f"src.{sid}.farm_year_{n}_months_in_year", MONTHS_PER_YEAR, required=True
            )
            if months == 0 or inside > months:
                raise c.unsupported(
                    "farm_months_contradict",
                    f"Source {sid}: the months of financial year {n} do not fit together",
                    f"src.{sid}.farm_year_{n}_months_in_year",
                )
            years.append((n, months, inside))
        if sum(inside for _, _, inside in years) > MONTHS_PER_YEAR:
            raise c.unsupported(
                "farm_months_contradict",
                f"Source {sid}: the financial years cover more than twelve months of the year",
                f"src.{sid}.farm_years",
            )
        return years
    ending = table(c, "agriculture.financial_year_months").get(kind)
    if ending is None:
        raise c.unsupported(
            "unknown_choice", f"Source {sid}: unknown financial year", f"src.{sid}.farm_financial_year"
        )
    first = (1, MONTHS_PER_YEAR, int(ending))
    second = (2, MONTHS_PER_YEAR, MONTHS_PER_YEAR - int(ending))
    years = [first] if second[2] == 0 else [first, second]
    if whole_number(c, f"src.{sid}.farm_years", MAX_YEARS, required=True) != len(years):
        raise c.unsupported(
            "farm_year_count_wrong",
            f"Source {sid}: this financial year needs {len(years)} entries; for a farm that began or ended "
            "in the year, or a changed financial year, choose the other financial year and state the "
            "months",
            f"src.{sid}.farm_years",
        )
    return years


def flat_wood_income(c: Calc, sid: str, n: int) -> Euro:
    """§ 51 EStDV: wood receipts minus 55 % (felled) or 20 % (sold standing), minus replanting costs and the
    reduction of the book value of the trees."""
    result = ZERO
    for field, percent in (
        ("wood_felled", "agriculture.wood_felled_expense_percent"),
        ("wood_standing", "agriculture.wood_standing_expense_percent"),
    ):
        receipts = money(c, f"src.{sid}.farm_year_{n}_{field}")
        result = result + receipts - fraction_of(receipts, c.param_number(percent), 100, ROUNDING)
    return result - money(c, f"src.{sid}.farm_year_{n}_wood_costs")


def _quantity(c: Calc, sid: str, n: int, field: str, *, required: bool = False) -> Decimal:
    key = f"src.{sid}.farm_year_{n}_{field}"
    value = c.number(key) if required else c.number(key, Decimal(0))
    if value < 0:
        raise c.unsupported("negative_amount", f"{key} must not be negative", key)
    return value


def _special_uses(c: Calc, sid: str, n: int) -> tuple[int, bool]:
    """(uses above the profit limit, whether there is any listed special use), Anlage 1a Nr. 2."""
    above, found = 0, False
    for use, limits in table(c, "agriculture.special_use_limits").items():
        size = _quantity(c, sid, n, f"use_{use}")
        if size > limits["access"]:
            raise c.unsupported(
                "farm_average_rate_not_allowed",
                f"Source {sid}: special use {use} is above the limit of § 13a Abs. 1 EStG",
                f"src.{sid}.farm_year_{n}_use_{use}",
            )
        above += size > limits["profit"]
        found = found or size > 0
    return above, found


def _average_rate_profit(c: Calc, sid: str, n: int, months: int) -> Euro:
    """§ 13a Abs. 3 to 7 EStG for one financial year.

    Hectares, animals and special uses are fixed amounts, cut to the months of a short financial year (BMF
    10.11.2015 in the version of 04.01.2023, Rn. 29); the other parts are receipts and results. Rent paid,
    interest and other expenses are covered (Rn. 27).
    """
    area = _quantity(c, sid, n, "area", required=True)
    animals = _quantity(c, sid, n, "animal_units", required=True)
    for size, limit in (
        (area, "average_rate_area_limit"),
        (animals, "average_rate_animal_limit"),
        (_quantity(c, sid, n, "forest_area"), "average_rate_forest_limit"),
    ):
        if size > c.param_number(f"agriculture.{limit}"):
            raise c.unsupported(
                "farm_average_rate_not_allowed",
                f"Source {sid}: above the limits of § 13a Abs. 1 EStG no average rates; use the cash "
                "accounting or type the profit",
                f"src.{sid}.farm_average_rate",
            )
    above, special = _special_uses(c, sid, n)
    other_special = c.amount(f"src.{sid}.farm_year_{n}_other_use_profit", ZERO)
    if area == 0 and not special and other_special == ZERO:
        raise c.unsupported(
            "farm_average_rate_not_allowed",
            f"Source {sid}: no average rates for a farm that only has forest (§ 13a Abs. 1)",
            f"src.{sid}.farm_average_rate",
        )
    extra_animals = max(Decimal(0), animals - c.param_number("agriculture.average_rate_free_animal_units"))
    fixed = (
        c.param_amount("agriculture.average_rate_per_hectare").betrag * area
        + c.param_amount("agriculture.average_rate_per_animal_unit").betrag * extra_animals
        + c.param_amount("agriculture.special_use_profit").betrag * above
    )
    commercial = money(c, f"src.{sid}.farm_year_{n}_commercial_receipts")
    expenses = c.param_number("agriculture.commercial_receipts_expense_percent")
    return total(
        (
            Euro.gerundet(geteilt_durch(fixed * months, MONTHS_PER_YEAR), ROUNDING),
            flat_wood_income(c, sid, n),
            c.amount(f"src.{sid}.farm_year_{n}_forest_other", ZERO),
            other_special,
            c.amount(f"src.{sid}.farm_year_{n}_special_gains", ZERO),
            commercial - fraction_of(commercial, expenses, 100, ROUNDING),
            money(c, f"src.{sid}.farm_year_{n}_rent_receipts"),
            money(c, f"src.{sid}.farm_year_{n}_capital_receipts"),
        )
    )


def _check_one_method(c: Calc, sid: str, average: bool, cash: bool) -> None:
    """Entries of a method that is not chosen are refused, never ignored."""
    keys = [fact.key for fact in c.assessment.facts]
    typed = f"src.{sid}.profit"
    if typed in keys:
        raise c.unsupported(
            "profit_method_mixed",
            f"{typed}: the profit of a farm belongs to its financial years (farm_year_1_profit)",
            f"src.{sid}.cash_accounting",
        )
    profits = [f"src.{sid}.farm_year_{n}_profit" for n in range(1, MAX_YEARS + 1)]
    shared = ("months", "months_in_year", "wood_income", "wood_volume", "wood_volume_damage")
    allowed = {f"src.{sid}.farm_year_{n}_{field}" for n in range(1, MAX_YEARS + 1) for field in shared}
    inputs = [k for k in keys if k.startswith(f"src.{sid}.farm_year_") and k not in allowed]
    if average:
        wrong = [k for k in inputs if k in profits]
    elif cash:
        wrong = inputs
    else:
        wrong = [k for k in inputs if k not in profits]
    if wrong:
        raise c.unsupported(
            "profit_method_mixed",
            f"{wrong[0]} does not belong to the chosen way to determine the profit of source {sid}",
            wrong[0],
        )


@node("farm_current_profit", entity="source", citation="§ 4a Abs. 2 Nr. 1, § 13 Abs. 1, § 13a EStG")
def farm_current_profit(c: Calc) -> Euro:
    """Current profit of one farm that falls on the calendar year, without the sale of the farm.

    Each financial year is split by its months; the tax free part of partial income is taken out.
    """
    sid = c.entity_id
    average = average_rate(c, sid)
    cash = c.flag(f"src.{sid}.cash_accounting", False)
    _check_one_method(c, sid, average, cash)
    if average and not c.flag(f"src.{sid}.farm_average_rate_allowed"):
        raise c.unsupported(
            "farm_average_rate_not_allowed",
            f"Source {sid}: no average rates with a legal duty to keep books or in the four years after "
            "choosing another method (§ 13a Abs. 1 and 2 EStG); use the cash accounting or type the profit",
            f"src.{sid}.farm_average_rate_allowed",
        )
    result = ZERO
    for n, months, inside in financial_years(c, sid):
        if cash:
            profit = c.get("cash_profit", sid)
        elif average:
            profit = _average_rate_profit(c, sid, n, months)
        else:
            profit = c.amount(f"src.{sid}.farm_year_{n}_profit")
        result = result + fraction_of(profit, inside, months, ROUNDING)
    if c.flag(f"src.{sid}.disposal", False):
        transition = c.amount(f"src.{sid}.disposal_transition_result")
        if transition != ZERO and c.text(f"src.{sid}.farm_financial_year") != "calendar":
            raise c.unsupported(
                "farm_transition_result",
                f"Source {sid}: the result of the change to a balance sheet belongs to the profit of its "
                "financial year; add it there and enter 0 for it",
                f"src.{sid}.disposal_transition_result",
            )
        result = result + transition
    exempt = money(c, f"src.{sid}.partial_income_exempt")
    return result - exempt + money(c, f"src.{sid}.partial_income_nondeductible")


@node(
    "farm_disposal_income",
    entity="taxpayer",
    citation="§ 14 Abs. 1, § 16 Abs. 1 und 4, § 4a Abs. 2 Nr. 1 EStG",
)
def farm_disposal_income(c: Calc) -> Euro:
    """Gain or loss from the sale or closure of farms, after the allowance; it counts in the year of the
    sale."""
    return total(disposals_of_kind(c, c.entity_id, KIND))


@node("agriculture_income", entity="taxpayer", citation="§ 2 Abs. 1 Satz 1 Nr. 1, § 13 EStG")
def agriculture_income(c: Calc) -> Euro:
    """Income from agriculture and forestry (may be negative), before the allowance of § 13 Abs. 3."""
    current = total(c.get("farm_current_profit", sid) for sid in c.assessment.sources_of(c.entity_id, KIND))
    return current + participation_income(c, c.entity_id, KIND) + c.get("farm_disposal_income")


@node("farm_allowance", citation="§ 13 Abs. 3 EStG")
def farm_allowance(c: Calc) -> Euro:
    """900 EUR (1,800 joint), at most the income from agriculture, up to a sum of income of 30,700 (61,400).

    Spouses' farm incomes are added first (BFH 25.02.1988, IV R 32/86; EStH H 13.1).
    """
    income = total(c.get("agriculture_income", tid) for tid in c.assessment.taxpayer_ids())
    if income <= ZERO:
        return ZERO
    if c.get("sum_of_income") > joint_scaled(c, c.param_amount("agriculture.allowance_income_limit")):
        return ZERO
    return min(income, joint_scaled(c, c.param_amount("agriculture.allowance")))


def farm_allowance_share(c: Calc, tid: str) -> Euro:
    """Part of the allowance that falls on one taxpayer, by the positive farm incomes (§ 46 Abs. 2 Nr. 1)."""
    if c.get("agriculture_income", tid) <= ZERO:
        return ZERO
    allowance = c.get("farm_allowance")
    if allowance == ZERO:
        return ZERO
    ids = c.assessment.taxpayer_ids()
    positive = {t: max(ZERO, c.get("agriculture_income", t)) for t in ids}
    whole = total(positive.values())
    first = fraction_of(allowance, positive[ids[0]].betrag, whole.betrag, ROUNDING)
    return first if tid == ids[0] else allowance - first


@node("tariff_smoothing", citation="§ 32c Abs. 1 und 5 EStG")
def tariff_smoothing(c: Calc) -> Euro:
    """Reduction for changing farm income over three years: 0 without an application or outside 2025 and
    2028."""
    if not c.flag("hh.tariff_smoothing", False) or c.param_number("agriculture.smoothing_assessment") == 0:
        return ZERO
    raise c.unsupported(
        "tariff_smoothing",
        "Tariff smoothing (§ 32c EStG, Anlage 32c): it needs the full tax computation of 2023, 2024 and "
        "2025 a second time with averaged farm income (BMF 04.09.2025); the program has no complete rules "
        "for 2023 and 2024",
        "hh.tariff_smoothing",
    )
