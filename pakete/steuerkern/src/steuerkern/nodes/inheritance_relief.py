"""Reduction where income also bore inheritance tax (§ 35b EStG).

Not a node module; the node `inheritance_tax_relief` is in `tax.py`. See docs/engine/e3l-agriculture.md.
"""

from __future__ import annotations

from decimal import Decimal

from steuerkern.engine import Calc
from steuerkern.geld import Euro, ab_cent, geteilt_durch
from steuerkern.nodes._common import ZERO, fraction_of
from steuerkern.nodes.assets import money
from steuerkern.nodes.energy import energy_claim


def relief(
    tax: Euro, income: Euro, sum_of_income: Euro, assessed: Euro, acquired: Euro, allowances: Euro
) -> Euro:
    """Tax on the inherited income times the percentage of Satz 2 (BFH 13.03.2018, IX R 23/17).

    The personal allowances lower the inherited income in proportion. The percentage is inheritance tax /
    (taxable acquisition + allowances), raised to two decimals as in the judgment.
    """
    rounding = ab_cent("§ 35b EStG (no rounding stated, cents kept)")
    gross = acquired + allowances
    favoured = fraction_of(income, acquired.betrag, gross.betrag, rounding)
    part = fraction_of(tax, min(favoured, sum_of_income).betrag, sum_of_income.betrag, rounding)
    hundredths, remainder = divmod(assessed.betrag * 10000, gross.betrag)
    hundredths += remainder > 0
    return Euro.gerundet(geteilt_durch(part.betrag * hundredths, Decimal(10000)), rounding)


def inheritance_relief_amount(c: Calc, tariff_tax_left: Euro) -> Euro:
    """§ 35b on the tariff tax left after all other reductions; 0 without an application."""
    if not c.flag("hh.inheritance_relief", False):
        return ZERO
    died = c.day("hh.inheritance_death_date")
    if not c.year - int(c.param_number("rare-reductions.inheritance_previous_years")) <= died.year <= c.year:
        return ZERO  # the period begins with the death (BFH 28.11.2023, X R 20/21)
    if c.flag("hh.inheritance_prior_gifts"):
        raise c.unsupported(
            "inheritance_prior_gifts",
            "§ 35b EStG with earlier gifts in the inheritance tax assessment: the allowance and the tax "
            "have to be split between gifts and inheritance, and the amounts for it are not asked for",
            "hh.inheritance_prior_gifts",
        )
    if energy_claim(c) != ZERO:
        raise c.unsupported(
            "inheritance_relief_combined",
            "§ 35b together with § 35c EStG: each is computed from the tax after the other reductions and no "
            "order is published",
            "hh.inheritance_relief",
        )
    special = (
        "extraordinary_income",
        "reduced_rate_income",
        "wood_income_within_yield",
        "wood_income_above_yield",
    )
    if any(c.get(name) != ZERO for name in special):
        raise c.unsupported(
            "inheritance_relief_combined",
            "§ 35b EStG together with income at the rates of §§ 34 and 34b: how the reduced tax is "
            "assigned to the inherited income is not published",
            "hh.inheritance_relief",
        )
    assessed = money(c, "hh.inheritance_tax", None)
    acquired = money(c, "hh.inheritance_taxable", None)
    allowances = money(c, "hh.inheritance_allowances", None)
    income = money(c, "hh.inheritance_income", None)
    if assessed > acquired:
        raise c.unsupported(
            "inheritance_tax_too_high",
            "The inheritance tax is higher than the taxable acquisition",
            "hh.inheritance_tax",
        )
    whole = c.get("sum_of_income")
    if assessed == ZERO or whole <= ZERO or tariff_tax_left <= ZERO:
        return ZERO
    return relief(tariff_tax_left, income, whole, assessed, acquired, allowances)
