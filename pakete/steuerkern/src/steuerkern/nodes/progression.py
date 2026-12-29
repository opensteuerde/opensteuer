"""Progression clause (§ 32b EStG): wage-replacement benefits raise the tax rate without being taxed.

Facts per taxpayer (gross amounts of the year, 0 if missing): `tp.<id>.benefit_unemployment` (§ 32b Abs. 1
Satz 1 Nr. 1 Buchst. a, Arbeitslosengeld), `benefit_sickness` (Buchst. b, Krankengeld), `benefit_parental`
(Buchst. j, Elterngeld), `benefit_other` (other benefits of the list, entered as a sum) and `benefit_foreign`
(Buchst. k, comparable benefits from the EU, the EEA or Switzerland). Per employment source
`benefit_employer`: short-time work benefit and the other benefits the employer pays (Buchst. a, c, e, g,
Nr. 15 of the wage tax certificate). See docs/engine/e1b-business-and-calibration.md, part B, and
docs/engine/e3o-employment.md.
"""

from __future__ import annotations

from collections.abc import Callable

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, ab_euro
from steuerkern.nodes._common import ZERO, fraction_of, total
from steuerkern.nodes._residence import limited_liability, lump_sum_in_months
from steuerkern.nodes.assets import money

KINDS = ("unemployment", "sickness", "parental", "other", "foreign")


@node("benefits_gross", entity="taxpayer", citation="§ 32b Abs. 1 Satz 1 Nr. 1 EStG")
def benefits_gross(c: Calc) -> Euro:
    """Benefits of the taxpayer subject to the progression clause (gross, not taxed)."""
    keys = [f"tp.{c.entity_id}.benefit_{kind}" for kind in KINDS]
    keys += [f"src.{sid}.benefit_employer" for sid in c.assessment.sources_of(c.entity_id, "employment")]
    return total(money(c, key) for key in keys)


@node("progression_amount", citation="§ 32b Abs. 2 Satz 1 Nr. 2 EStG")
def progression_amount(c: Calc) -> Euro:
    """Amount added to the taxable income to find the special rate.

    Benefits minus the employee lump sum as far as it was not used against wages (that is, the part of the
    lump sum above the work expenses of the taxpayer). Never negative.
    """
    result = ZERO
    for tid in c.assessment.taxpayer_ids():
        if limited_liability(c) and not c.assessment.sources_of(tid, "employment"):
            continue  # § 32b Abs. 1 Satz 1 EStG: only employees who are assessed
        gross = c.get("benefits_gross", tid)
        if gross == ZERO:
            continue
        used = c.get("work_expenses", tid) + c.get("foreign_wage_deduction", tid)
        lump_sum = lump_sum_in_months(c, tid, c.param_amount("employment.employee_lump_sum"))
        unused = max(ZERO, lump_sum - used)
        result = result + max(ZERO, gross - unused)
    return result + c.get("foreign_progression_income")


def tax_at_special_rate(
    c: Calc, taxable: Euro, tariff: Callable[[Euro], Euro], progression: Euro | None = None
) -> Euro:
    """Tax on `taxable` at the special rate of § 32b Abs. 2 Satz 1 Nr. 2 EStG, in full euros.

    The rate is tariff(taxable + progression amount) / (taxable + progression amount), in percent cut to four
    decimals; the tax is `taxable` times that rate, cut to full euros (§ 32a Abs. 1 Satz 6; EStH H 32b and
    H 34.2, examples). The increased amount is cut to full euros like every taxable income (§ 32a Abs. 1
    Satz 1). Without a progression amount this is the plain tariff. `progression` replaces the node
    `progression_amount` (§ 34 Abs. 1 Satz 3 nets it with a negative remaining income).
    """
    extra = c.get("progression_amount") if progression is None else progression
    if extra == ZERO:
        return tariff(taxable)
    if taxable == ZERO:
        return ZERO
    increased = Euro.gerundet((taxable + extra).betrag, ab_euro("§ 32a Abs. 1 Satz 1 EStG"))
    if increased <= ZERO:
        return ZERO
    unit = 10000  # rate as whole ten-thousandths of a percent
    rate = tariff(increased).betrag * 100 * unit // increased.betrag
    return fraction_of(taxable, rate, 100 * unit, ab_euro("§ 32a Abs. 1 Satz 6 EStG (tax cut to full euros)"))
