"""Reduced rate of § 34 Abs. 3 EStG, alone and together with the five-year rule of Abs. 1.

Not a node module."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal

from steuerkern.engine import Calc
from steuerkern.geld import Euro, ab_euro, geteilt_durch, prozent
from steuerkern.nodes._common import ZERO

FULL_EURO = ab_euro("§ 32a Abs. 1 Satz 1 und 6 EStG")


def tax_at_reduced_rate(c: Calc, part: Euro, tax: Euro, base: Euro) -> Euro:
    """§ 34 Abs. 3 Satz 2: `part` at 56 percent of the average rate `tax / base`, at least 14 percent; cut to
    full euros. The average rate in percent is cut to four decimals (EStR R 34.5 Abs. 1 Satz 2), the reduced
    rate too (EStH H 34.2, examples)."""
    unit = Decimal(10000)  # rates as whole ten-thousandths of a percent
    average = tax.betrag * 100 * unit // base.betrag if base > ZERO else Decimal(0)
    reduced = average * c.param_number("business.reduced_rate_percent_of_average") // 100
    rate = max(reduced, c.param_number("business.reduced_rate_minimum_percent") * unit)
    return part.mal(prozent(geteilt_durch(rate, unit)), FULL_EURO)


def both_rates_tax(
    c: Calc, taxable: Euro, five_year: Euro, reduced: Euro, tariff: Callable[[Euro], Euro]
) -> Euro:
    """Five-year income and a gain at the reduced rate in one year (EStR R 34.2 Abs. 2; EStH H 34.2, example
    5).

    1. The five-year difference is found with the reduced rate applied to the gain in both steps.
    2. The average rate for the gain is taken from the tariff tax without the five-year income plus that
       difference times five, over the whole taxable income.
    """
    if c.get("progression_amount") != ZERO:
        raise c.unsupported(
            "special_rates_combined",
            "Five-year rule (§ 34 Abs. 1 EStG), reduced rate (Abs. 3) and progression income (§ 32b) in "
            "one year: the instructions of the tax administration give no computation",
        )
    ordinary = taxable - five_year - reduced
    if ordinary < ZERO:
        raise c.unsupported(
            "special_rates_with_loss",
            "Five-year rule and reduced rate in one year with a negative rest of the income: the losses "
            "would have to be split between both in the most favourable order (EStR R 34.1 Abs. 1 Satz "
            "4), which is not supported",
        )

    def step(amount: Euro) -> Euro:
        return tariff(amount - reduced) + tax_at_reduced_rate(c, reduced, tariff(amount), amount)

    without = taxable - five_year
    years = c.param_number("extraordinary.spread_years")
    fifth = Euro.gerundet(without.betrag + geteilt_durch(five_year.betrag, years), FULL_EURO)
    on_five_year = (step(fifth) - step(without)).mal(years, FULL_EURO)
    average_tax = tariff(without) + on_five_year
    return tariff(ordinary) + on_five_year + tax_at_reduced_rate(c, reduced, average_tax, taxable)
